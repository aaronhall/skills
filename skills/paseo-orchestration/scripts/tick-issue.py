#!/usr/bin/env python3
"""Safely edit a GitHub issue body (tracking-issue checkbox ticks and similar).

Why this exists: hand-rolled slice-and-reassemble snippets truncated a tracking
issue twice (`body[:i] + seg.replace(...) + body[i:200+i]` appended the same
window again and dropped the rest of the document). This helper never slices by
hand: it does ONE `str.replace` on text it located by count, then proves the
result differs from the original by exactly the old->new delta before writing,
and re-reads the issue afterwards.

Usage:
  tick-issue.py tick  --repo OWNER/NAME --issue N (--old TEXT | --old-file F)
                      (--new TEXT | --new-file F) [--anchor TEXT [--end-regex RE]]
                      [--dry-run]
  tick-issue.py set   --repo OWNER/NAME --issue N --body-file F      (whole-body rewrite)
  tick-issue.py check --repo OWNER/NAME --issue N [--heading-regex RE] [--lane-regex RE]
                      [--expect-headings N] [--expect-lanes N]

tick (whole body):  OLD must occur exactly once in the whole body.
tick (lane-scoped): --anchor must occur exactly once in the whole body; the range
  runs from the anchor to the next line matching --end-regex (default: the next
  `#` heading or the next `**#<n>**` lane line after the anchor's own line), or
  the end of the body. OLD must occur exactly once inside that range.
  Shell newlines: use $'a\\nb' or --old-file/--new-file.

Safety sequence (tick and set): fetch body -> compute -> verify invariants ->
save /tmp/issue-<n>-pre-<ts>.md -> re-fetch and confirm nobody edited in between
-> write -> re-fetch and compare -> on mismatch restore the saved copy and exit
non-zero. Never retry blindly after a non-zero exit: stop and report.

Exit codes: 0 ok | 2 bad input / old text not unique / not found / invariant
failed (nothing written) | 3 post-write mismatch, original restored |
4 post-write mismatch AND restore failed (issue is damaged; saved copy path is
printed) | 5 body changed concurrently (nothing written) | 6 check mismatch |
7 gh failure, or `gh issue view` printed no JSON body.
"""
import argparse
import datetime
import os
import re
import subprocess
import sys
import tempfile

DEFAULT_HEADING_RE = r"^### Wave"
DEFAULT_LANE_RE = r"^\*\*#\d+\*\*"
DEFAULT_END_RE = r"^(#{1,6} |\*\*#\d+\*\*)"


class Refuse(Exception):
    """Input or invariant problem; nothing was written."""


# ---------------------------------------------------------------- gh plumbing

def gh(*args, check=True):
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    except FileNotFoundError:
        sys.exit("tick-issue: `gh` not found on PATH")
    if check and proc.returncode != 0:
        sys.stderr.write(f"tick-issue: gh {' '.join(args[:3])} failed: {proc.stderr.strip()}\n")
        sys.exit(7)
    return proc.stdout


def fetch_body(repo, issue):
    import json
    out = gh("--repo", repo, "issue", "view", str(issue), "--json", "body")
    try:
        body = json.loads(out)["body"]
    except (ValueError, KeyError, TypeError):
        body = None
    if not isinstance(body, str):
        sys.stderr.write(f"tick-issue: gh issue view printed no JSON body: {out.strip()[:120]!r}\n")
        sys.exit(7)
    return body


def write_body(repo, issue, path):
    gh("--repo", repo, "issue", "edit", str(issue), "--body-file", path)


# ----------------------------------------------------------------- pure logic

def match_eol(text, body):
    """If the body uses CRLF and the argument text has bare LF, convert it."""
    if "\r\n" in body and "\r" not in text:
        return text.replace("\n", "\r\n")
    return text


def locate_range(body, anchor, end_regex):
    if body.count(anchor) != 1:
        raise Refuse(f"anchor must occur exactly once in the whole body (found {body.count(anchor)}): {anchor!r}")
    start = body.index(anchor)
    nl = body.find("\n", start + len(anchor))
    search_from = len(body) if nl == -1 else nl + 1
    m = re.compile(end_regex, re.MULTILINE).search(body, search_from)
    end = m.start() if m else len(body)
    return start, end


def compute_tick(body, old, new, anchor=None, end_regex=DEFAULT_END_RE):
    """Return the new body. One replace, on text found by count; no hand slicing."""
    if not old:
        raise Refuse("old text is empty")
    if old == new:
        raise Refuse("old and new are identical; nothing to do")
    old, new = match_eol(old, body), match_eol(new, body)
    if anchor is None:
        n = body.count(old)
        if n != 1:
            raise Refuse(f"old text must occur exactly once in the whole body (found {n}); "
                         f"use --anchor to scope to one lane")
        return body.replace(old, new, 1)
    anchor = match_eol(anchor, body)
    start, end = locate_range(body, anchor, end_regex)
    rng = body[start:end]
    n = rng.count(old)
    if n != 1:
        raise Refuse(f"old text must occur exactly once inside the anchored range (found {n}; "
                     f"range is {len(rng)} chars from anchor to next lane/heading)")
    return body[:start] + rng.replace(old, new, 1) + body[end:]


def verify_tick(orig, result, old, new):
    """Whole-body invariants. Raises Refuse if the result isn't orig +/- (new-old)."""
    old, new = match_eol(old, orig), match_eol(new, orig)
    want_len = len(orig) + len(new) - len(old)
    want_lines = orig.count("\n") + new.count("\n") - old.count("\n")
    if len(result) != want_len:
        raise Refuse(f"length {len(result)} != expected {want_len} (orig {len(orig)}, old {len(old)}, new {len(new)})")
    if result.count("\n") != want_lines:
        raise Refuse(f"line count {result.count(chr(10))} != expected {want_lines}")
    # result must be exactly orig with ONE occurrence of old replaced by new:
    # find k where orig[:k] == result[:k], orig[k:k+len(old)] == old,
    # result[k:k+len(new)] == new, and the tails match. k <= first differing index.
    p = 0
    while p < len(orig) and p < len(result) and orig[p] == result[p]:
        p += 1
    for k in range(p, max(-1, p - len(old) - len(new) - 1), -1):
        if (orig.startswith(old, k) and result.startswith(new, k)
                and orig[k + len(old):] == result[k + len(new):]):
            return
    raise Refuse("result is not the original with a single old->new replacement; document was altered outside the edit")


def same_body(a, b):
    """Equality ignoring one trailing newline (gh may add or strip it)."""
    def trim(x):
        return x[:-1] if x.endswith("\n") else x
    return trim(a) == trim(b)


def counts(body, heading_re=DEFAULT_HEADING_RE, lane_re=DEFAULT_LANE_RE):
    return {
        "headings": len(re.findall(heading_re, body, re.MULTILINE)),
        "lanes": len(re.findall(lane_re, body, re.MULTILINE)),
        "lines": body.count("\n") + (0 if body.endswith("\n") or not body else 1),
        "bytes": len(body.encode("utf-8")),
    }


# ------------------------------------------------------------------- commands

def stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def save(path_prefix, text):
    """Write text to a new file; exclusive create, so a concurrent run's backup is never overwritten."""
    path, i = f"{path_prefix}.md", 1
    while True:
        try:
            fh = open(path, "x", encoding="utf-8", newline="")
        except FileExistsError:
            i += 1
            path = f"{path_prefix}-{i}.md"
            continue
        with fh:
            fh.write(text)
        return path


def guarded_write(repo, issue, orig, result, tmpdir):
    """Backup, race-check, write, verify, restore on mismatch. Returns exit code."""
    ts = stamp()
    pre = save(os.path.join(tmpdir, f"issue-{issue}-pre-{ts}"), orig)
    new_path = save(os.path.join(tmpdir, f"issue-{issue}-new-{ts}"), result)
    print(f"saved pre-edit body: {pre}")

    if not same_body(fetch_body(repo, issue), orig):
        print("REFUSED: issue body changed since it was read; nothing written. Re-run.", file=sys.stderr)
        return 5

    write_body(repo, issue, new_path)
    after = fetch_body(repo, issue)
    if same_body(after, result):
        print(f"OK: #{issue} updated and verified ({len(orig)} -> {len(after)} chars)")
        return 0

    print(f"!!! POST-WRITE MISMATCH on #{issue}: stored body ({len(after)} chars) != sent ({len(result)} chars). "
          f"Restoring {pre}", file=sys.stderr)
    write_body(repo, issue, pre)
    if same_body(fetch_body(repo, issue), orig):
        print(f"!!! Restored original body. STOP and report; do not retry. Saved copy: {pre}", file=sys.stderr)
        return 3
    print(f"!!! RESTORE FAILED: #{issue} is damaged. Original is saved at {pre}. STOP and report to the human.",
          file=sys.stderr)
    return 4


def read_arg(text, path, name):
    if path is not None:
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()
    if text is None:
        raise Refuse(f"--{name} or --{name}-file is required")
    return text


def cmd_tick(a):
    old = read_arg(a.old, a.old_file, "old")
    new = read_arg(a.new, a.new_file, "new")
    orig = fetch_body(a.repo, a.issue)
    result = compute_tick(orig, old, new, a.anchor, a.end_regex)
    verify_tick(orig, result, old, new)
    if a.dry_run:
        print(f"DRY-RUN ok: {len(orig)} -> {len(result)} chars; nothing written")
        return 0
    return guarded_write(a.repo, a.issue, orig, result, tempfile.gettempdir())


def cmd_set(a):
    with open(a.body_file, encoding="utf-8", newline="") as fh:
        result = fh.read()
    if not result.strip():
        raise Refuse("refusing to set an empty body")
    orig = fetch_body(a.repo, a.issue)
    if same_body(orig, result):
        print("body already identical; nothing to do")
        return 0
    print(f"set: {len(orig)} -> {len(result)} chars")
    return guarded_write(a.repo, a.issue, orig, result, tempfile.gettempdir())


def cmd_check(a):
    body = fetch_body(a.repo, a.issue)
    c = counts(body, a.heading_regex, a.lane_regex)
    print(f"headings={c['headings']} lanes={c['lanes']} lines={c['lines']} bytes={c['bytes']}")
    bad = []
    if a.expect_headings is not None and c["headings"] != a.expect_headings:
        bad.append(f"headings {c['headings']} != expected {a.expect_headings}")
    if a.expect_lanes is not None and c["lanes"] != a.expect_lanes:
        bad.append(f"lanes {c['lanes']} != expected {a.expect_lanes}")
    if bad:
        print("DRIFT: " + "; ".join(bad) + ". Report to the human; do not edit the body to 'fix' it.", file=sys.stderr)
        return 6
    return 0


def build_parser():
    ap = argparse.ArgumentParser(description="Safe GitHub issue body edits.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--repo", required=True, help="owner/name")
        p.add_argument("--issue", required=True, type=int)

    t = sub.add_parser("tick", help="replace one occurrence of OLD with NEW")
    common(t)
    t.add_argument("--old"); t.add_argument("--old-file")
    t.add_argument("--new"); t.add_argument("--new-file")
    t.add_argument("--anchor", help="unique text locating the lane; scopes the replace to that lane")
    t.add_argument("--end-regex", default=DEFAULT_END_RE, help="line regex ending the lane range")
    t.add_argument("--dry-run", action="store_true")
    t.set_defaults(fn=cmd_tick)

    s = sub.add_parser("set", help="replace the whole body from a file (backup + verify + restore)")
    common(s)
    s.add_argument("--body-file", required=True)
    s.set_defaults(fn=cmd_set)

    c = sub.add_parser("check", help="report structure counts; exit 6 on drift from expected")
    common(c)
    c.add_argument("--heading-regex", default=DEFAULT_HEADING_RE)
    c.add_argument("--lane-regex", default=DEFAULT_LANE_RE)
    c.add_argument("--expect-headings", type=int)
    c.add_argument("--expect-lanes", type=int)
    c.set_defaults(fn=cmd_check)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except Refuse as exc:
        print(f"REFUSED (nothing written): {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"tick-issue: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
