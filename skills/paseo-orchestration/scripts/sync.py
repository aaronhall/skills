#!/usr/bin/env python3
"""Bring a lane's branch up to date with the wave branch before merging (v2 R8).

Used by the merger. Syncs the lane checked out in --worktree onto the latest
--base, resolves add-only conflicts in an allowlist of files mechanically,
and stops on any other conflict with the worktree exactly as it was. Never
pushes, never runs gates: the merger does both, with the commands it prints.

Usage:
  sync.py --worktree <path> --base origin/<wave branch> [--branch <lane branch>]
          [--setup <setup.json>] [--expect-head <sha>]

  --branch       the lane's branch on origin. Required when HEAD is detached,
                 which is how the merger works: the lane's own worktree has the
                 branch checked out, so the merger's linked worktree can't.
                 Detached, HEAD must equal origin/<branch> after the fetch,
                 unless --expect-head names it. Defaults to the checked-out
                 branch.
  --setup        reads `repo.name` (owner/name) for gh; without it, the repo
                 comes from `git remote get-url origin`.
  --expect-head  refuse unless HEAD is this commit (the head SHA the merger
                 was handed).

Steps:
  1. Refuse a dirty worktree (untracked files count), or a rebase, merge,
     cherry-pick or revert in progress.
  2. Fetch the target branch (and, detached, the lane branch) with explicit
     refspecs. Record old head, target and old base (`git merge-base`).
  3. `git merge-tree --write-tree`: git's merge of the two sides, used as a
     prediction and as the check in step 5.
  4. Sync, headless (GIT_EDITOR=true, no rerere, no hooks):
     - method "rebase": `git rebase --onto <target> <old base>`, when the
       lane has no merge commits since the old base.
     - method "merge": `git merge --no-ff <target>`, when it has any: a
       rebase would flatten them and drop whatever the merge commits held.
     At each stop, every conflicted file must be an add-only conflict, or
     the script aborts its own rebase or merge and verifies the worktree is
     back at the old head, clean.
  5. Check: the new head's tree may differ from merge-tree's tree only in
     files resolved mechanically. Otherwise undo the sync and fail (exit 3):
     the sync lost or invented something.

Add-only, strictly. Only these files: prose docs (*.md, *.markdown, *.rst,
*.adoc, *.asciidoc), changelogs (CHANGELOG, CHANGES, HISTORY, NEWS,
RELEASE_NOTES, with no extension or .md/.txt/.rst/.adoc), and Cargo.lock.
The file must be a content conflict (all three stages, the same regular
mode, text, final newline, no conflict-marker lines). In every conflict hunk
of a diff3 merge, the base's lines are empty, or appear once and unchanged
as a contiguous block in both sides, which only add lines before or after
it. Resolution keeps the base block and puts the landed side's added lines
first, then this branch's, at each end. Then:
  - prose and changelogs: no line with a letter or digit added by both
    sides in the same hunk (that's a duplicate or a competing edit).
  - Cargo.lock: parses as TOML, no duplicate package, packages still sorted
    by name, and no package name added by both sides.
Everything else is a real conflict: source code, config, other lockfiles,
add/add, modify/delete, binaries, symlinks, submodules, mode changes, and a
file with a custom `merge` attribute. A rename on one side is followed (git's
rename detection), and the file is judged at its new path.

Output: one JSON object on stdout, always, with these fields:
  kind          current | clean | resolved | conflict | refused | error
  method        rebase | merge, or null if no sync was attempted
  branch        the lane branch; detached: whether HEAD was detached
  old_head, old_base, target
  new_head      null unless synced
  merge_tree    {"clean", "tree", "files"}: git's merge of the two sides
  resolved      files resolved mechanically, in order (on a conflict: those
                resolved at earlier commits, undone by the abort)
  conflicted    [{"file", "reason"}]: the real conflicts that stopped it
  stopped_at    {"commit", "subject"}: the lane commit whose replay hit
                them (rebase only)
  rebase_command / merge_command
                the command to redo this sync by hand after a conflict,
                matching `method` (the other is null)
  push_command  after a sync that changed the head, or a conflict (for
                after you redo it by hand): the exact push, with a lease on
                the old head
  landed        the landed-side context, for the merger and merge reviewer:
    prs           each first-parent change on the base since the old base,
                  oldest first: {"pr", "title", "issues", "commits",
                  "overlap"}. `pr` is null for a commit with no PR. `issues`
                  are the `Refs/Closes/Fixes/Resolves #N` in the PR body
                  (null if gh couldn't say). `overlap` is the files both
                  sides changed that this PR touched.
    overlap       files both sides changed since the old base
    diff_command  `git diff <old base> <target> -- <overlap>`, or null
    gh_error      null, or why gh stopped (auth, network, timeout, bad
                  output); the git-derived parts still stand. A 404 on one
                  lookup only affects that entry.
  error         on refused or error: what went wrong
  restored      on error: whether the worktree is back at old_head and clean

PRs come from first-parent history between the old base and the target:
merge commits ("Merge pull request #N ..."), squash merges ("Title (#N)"),
then anything else, or a number that 404s, through
`gh api repos/<repo>/commits/<sha>/pulls`, keeping merged PRs into the base
branch. Titles and bodies come from `gh api repos/<repo>/pulls/<N>`.

Exit codes:
  0  synced: kind current (nothing landed), clean or resolved
  1  real conflict: rebase or merge aborted, worktree verified back at
     old_head and clean
  2  refused or bad input; nothing changed (a fetch may have happened)
  3  error: git failed, the step 5 check failed, or the script crashed.
     `restored` says whether the worktree is back at old_head and clean;
     if false, `error` says what is left

Needs git >= 2.38 (`merge-tree --write-tree`) and Python 3.11+ (tomllib).
"""
import argparse
import collections
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib

MIN_GIT = (2, 38)
GH_TIMEOUT = 60  # seconds per gh call; a hung gh must not hang the merger
MARKER = 40  # conflict-marker size for our own merge-file run
MARKERS = tuple(c * MARKER for c in (b"<", b"|", b"=", b">"))  # start, base, separator, end
SYNC_CONFIG = (
    "-c", "rebase.backend=merge",
    "-c", "merge.conflictStyle=diff3",
    "-c", "rerere.enabled=false",
    "-c", "core.editor=true",
    "-c", "sequence.editor=true",
    "-c", "rebase.autoStash=false",
    "-c", "merge.autoStash=false",
    "-c", "rebase.updateRefs=false",
    "-c", "advice.mergeConflict=false",
)
PROSE_SUFFIXES = (".md", ".markdown", ".rst", ".adoc", ".asciidoc")
CHANGELOG_STEMS = {"CHANGELOG", "CHANGES", "HISTORY", "NEWS", "RELEASE_NOTES", "RELEASE-NOTES"}
CHANGELOG_EXTS = {"", ".md", ".txt", ".rst", ".adoc"}
MERGE_PR_RE = re.compile(r"^Merge pull request #(\d+) ")
SQUASH_PR_RE = re.compile(r"\s*\(#(\d+)\)$")
ISSUE_REF_RE = re.compile(
    r"\b(?:refs|close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b:?\s+#(\d+)", re.IGNORECASE)
GITHUB_URL_RE = re.compile(r"github\.com[:/]+([^/\s]+/[^/\s]+?)(?:\.git)?/?$")


class Refused(Exception):
    """Bad input or a worktree we won't touch. Exit 2."""


class GitFailed(Exception):
    """Git failed. Exit 3. `restored` says whether the worktree is as it was."""

    def __init__(self, msg, restored):
        super().__init__(msg)
        self.restored = restored


class Conflict(Exception):
    """A real conflict, sync aborted and worktree restored. Exit 1."""


class GhError(Exception):
    """A gh call failed. `missing`: a 404, local to one lookup."""

    def __init__(self, msg, missing=False):
        super().__init__(msg)
        self.missing = missing


# ---------------------------------------------------------------- plumbing

def git_env():
    env = dict(os.environ)
    env.update(GIT_EDITOR="true", GIT_SEQUENCE_EDITOR="true", GIT_MERGE_AUTOEDIT="no",
               GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    return env


def git(wt, *args, check=True, input=None):
    """Run git in `wt`; returns the CompletedProcess (bytes). check: raise GitFailed."""
    cmd = ["git"] + (["-C", wt] if wt else []) + list(args)
    proc = subprocess.run(cmd, capture_output=True, input=input, env=git_env(),
                          stdin=None if input is not None else subprocess.DEVNULL)
    if check and proc.returncode != 0:
        raise GitFailed(f"git {' '.join(args[:3])} failed: {tail(proc.stderr)}", True)
    return proc


def out(wt, *args):
    return git(wt, *args).stdout.decode("utf-8", "replace").strip()


def tail(data, n=400):
    text = data.decode("utf-8", "replace").strip() if isinstance(data, bytes) else data.strip()
    return text[-n:]


def gh_json(*args):
    """Run gh and parse its JSON output. Raises GhError (missing=True on a 404)."""
    what = f"gh {' '.join(args[:2])}"
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, env=git_env(), timeout=GH_TIMEOUT)
    except FileNotFoundError:
        raise GhError("gh not found on PATH")
    except subprocess.TimeoutExpired:
        raise GhError(f"{what} timed out after {GH_TIMEOUT}s")
    if proc.returncode != 0:
        raise GhError(f"{what} failed: {tail(proc.stderr, 200)}", "HTTP 404" in proc.stderr)
    try:
        return json.loads(proc.stdout)
    except ValueError:
        raise GhError(f"{what} printed non-JSON output")


# ------------------------------------------------------- add-only resolution

def parse_merge(text):
    """Split `git merge-file --diff3 --marker-size=MARKER` output into chunks.

    Returns a list of ("same", lines) and ("conflict", landed, base, branch).
    Raises ValueError on malformed markers.
    """
    start, mid, sep, end = MARKERS
    chunks, same, state = [], [], None
    for line in text.splitlines(keepends=True):
        bare = line.rstrip(b"\r\n")
        if state is None and bare.startswith(start + b" "):
            chunks.append(("same", same))
            ours, base, theirs, state = [], [], [], "ours"
        elif state == "ours" and bare.startswith(mid + b" "):
            state = "base"
        elif state == "base" and bare == sep:
            state = "theirs"
        elif state == "theirs" and bare.startswith(end + b" "):
            chunks.append(("conflict", ours, base, theirs))
            same, state = [], None
        elif state is None:
            same.append(line)
        else:
            {"ours": ours, "base": base, "theirs": theirs}[state].append(line)
    if state is not None:
        raise ValueError("unterminated conflict hunk")
    chunks.append(("same", same))
    return chunks


def split_around(side, base):
    """side == pre + base + post with base occurring exactly once: (pre, post), else None."""
    n = len(base)
    if n == 0:
        return side, []
    hits = [i for i in range(len(side) - n + 1) if side[i:i + n] == base]
    if len(hits) != 1:
        return None
    return side[:hits[0]], side[hits[0] + n:]


def significant(line):
    """The stripped line if it has a letter or digit, else None (blank or punctuation)."""
    text = line.decode("utf-8", "replace").strip()
    return text if any(c.isalnum() for c in text) else None


def resolve_hunks(chunks, no_shared_lines):
    """Resolve parsed chunks if every conflict is add-only. Returns (bytes, None) or (None, reason)."""
    result = []
    for chunk in chunks:
        if chunk[0] == "same":
            result += chunk[1]
            continue
        _, landed, base, mine = chunk
        lo, mo = split_around(landed, base), split_around(mine, base)
        if lo is None or mo is None:
            return None, "a side changed or removed lines from the base"
        if no_shared_lines:
            shared = ({significant(x) for x in lo[0] + lo[1]}
                      & {significant(x) for x in mo[0] + mo[1]}) - {None}
            if shared:
                return None, f"both sides added the line {sorted(shared)[0]!r}"
        result += lo[0] + mo[0] + base + lo[1] + mo[1]
    return b"".join(result), None


def file_kind(path):
    """'prose', 'cargo-lock', or None for files never resolved mechanically."""
    name = os.path.basename(path)
    if name == "Cargo.lock":
        return "cargo-lock"
    stem, ext = os.path.splitext(name)
    if name.lower().endswith(PROSE_SUFFIXES) or (
            stem.upper() in CHANGELOG_STEMS and ext.lower() in CHANGELOG_EXTS):
        return "prose"
    return None


def cargo_lock_reason(content, landed, base, mine):
    """None if a resolved Cargo.lock is acceptable, else why not."""
    try:
        docs = [tomllib.loads(blob.decode("utf-8")) for blob in (content, landed, base, mine)]
        ids = [[(str(p.get("name")), str(p.get("version")), str(p.get("source")))
                for p in doc.get("package", [])] for doc in docs]
    except (UnicodeDecodeError, ValueError, TypeError, AttributeError) as e:
        return f"Cargo.lock doesn't parse ({e})"
    result, landed_ids, base_ids, mine_ids = ids
    if len(result) != len(set(result)):
        return "Cargo.lock would list a package twice"
    names = [i[0] for i in result]
    if names != sorted(names):
        return "Cargo.lock packages would no longer be sorted"
    count = lambda xs: collections.Counter(i[0] for i in xs)  # noqa: E731
    both = set(count(landed_ids) - count(base_ids)) & set(count(mine_ids) - count(base_ids))
    if both:
        return f"both sides added package {sorted(both)[0]}"
    return None


def resolve_text(path, landed, base, mine, merge):
    """Add-only resolution of one file from its three versions (bytes).

    `merge(landed, base, mine)` returns git merge-file's diff3 output.
    Returns (content, None) or (None, reason).
    """
    kind = file_kind(path)
    if kind is None:
        return None, "not on the add-only allowlist (prose docs, changelogs, Cargo.lock)"
    for blob in (landed, base, mine):
        if b"\0" in blob:
            return None, "binary"
        if blob and not blob.endswith(b"\n"):
            return None, "no newline at end of file"
        if any(line.startswith(MARKERS) for line in blob.splitlines()):
            return None, "contains conflict-marker lines"
    chunks = parse_merge(merge(landed, base, mine))
    content, reason = resolve_hunks(chunks, no_shared_lines=kind == "prose")
    if reason:
        return None, reason
    if kind == "cargo-lock":
        reason = cargo_lock_reason(content, landed, base, mine)
    return (None, reason) if reason else (content, None)


# ------------------------------------------------------------------ worktree

def git_version_ok(text):
    m = re.search(r"(\d+)\.(\d+)", text)
    return bool(m) and (int(m.group(1)), int(m.group(2))) >= MIN_GIT


def in_progress(wt):
    """Names of operations in progress in the worktree (rebase, merge, ...)."""
    names = (("rebase-merge", "rebase"), ("rebase-apply", "rebase or am"), ("MERGE_HEAD", "merge"),
             ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"))
    args = [a for entry, _ in names for a in ("--git-path", entry)]
    paths = out(wt, "rev-parse", *args).splitlines()
    return [op for (_, op), path in zip(names, paths) if os.path.exists(os.path.join(wt, path))]


def head_ref(wt):
    """refs/heads/<branch>, or None when HEAD is detached."""
    return git(wt, "symbolic-ref", "-q", "HEAD", check=False).stdout.decode().strip() or None


def worktree_problems(wt, head, ref):
    """What differs from 'at head, on ref (None: detached), clean, nothing in progress'."""
    problems = [f"{op} in progress" for op in in_progress(wt)]
    actual = git(wt, "rev-parse", "HEAD", check=False).stdout.decode().strip()
    if actual != head:
        problems.append(f"HEAD is {actual[:12] or '?'}, not {head[:12]}")
    actual_ref = head_ref(wt)
    if actual_ref != ref:
        problems.append(f"HEAD is {actual_ref or 'detached'}, not {ref or 'detached'}")
    status = git(wt, "status", "--porcelain", "--untracked-files=all", check=False)
    if status.returncode != 0 or status.stdout.strip():
        problems.append("worktree not clean")
    return problems


def undo(wt, old_head, ref):
    """Abort our rebase or merge, or move a finished one back. Returns what's still wrong."""
    ops = in_progress(wt)
    if "rebase" in ops:
        git(wt, "rebase", "--abort", check=False)
    elif "merge" in ops:
        git(wt, "merge", "--abort", check=False)
    elif not ops and out(wt, "rev-parse", "HEAD") != old_head:
        git(wt, "reset", "-q", "--keep", old_head, check=False)
    return worktree_problems(wt, old_head, ref)


def abort(wt, old_head, ref):
    """Undo our own sync attempt and verify the worktree is as it was, else GitFailed."""
    problems = undo(wt, old_head, ref)
    if problems:
        raise GitFailed("undoing the sync didn't restore the worktree: " + "; ".join(problems), False)


def unmerged(wt):
    """{path: {stage: (mode, sha)}} for every unmerged index entry."""
    entries = {}
    for rec in git(wt, "ls-files", "-u", "-z").stdout.split(b"\0"):
        if rec:
            meta, path = rec.split(b"\t", 1)
            mode, sha, stage = meta.decode().split()
            entries.setdefault(path.decode("utf-8", "surrogateescape"), {})[int(stage)] = (mode, sha)
    return entries


def stage_reason(stages, landed, mine):
    """Why a file's stages can't be an add-only conflict, or None.

    `landed` and `mine` are the stage numbers of the landed side and this branch:
    2 and 3 in a rebase, 3 and 2 in a merge.
    """
    have = set(stages)
    if have == {2, 3}:
        return "added on both sides"
    if have == {1, landed}:
        return "this branch deleted it, the landed side changed it"
    if have == {1, mine}:
        return "the landed side deleted it, this branch changed it"
    if have != {1, 2, 3}:
        return "rename or other structural conflict"
    modes = {m for m, _ in stages.values()}
    if len(modes) != 1:
        return "file mode changed"
    if modes - {"100644", "100755"}:
        return "symlink or submodule"
    return None


def resolve_path(wt, path, stages, landed, mine):
    """(content, None) for an add-only conflict, else (None, reason)."""
    reason = stage_reason(stages, landed, mine)
    if reason:
        return None, reason
    attr = out(wt, "check-attr", "merge", "--", path).rsplit(": ", 1)[-1]
    if attr not in ("unspecified", "set", "text"):
        return None, f"merge attribute is {attr}"
    if file_kind(path) is None:  # don't read blobs we'd reject anyway
        return resolve_text(path, b"", b"", b"", merge=None)
    blobs = [git(wt, "cat-file", "blob", stages[s][1]).stdout for s in (landed, 1, mine)]
    return resolve_text(path, *blobs, merge=merge_file)


def merge_file(landed, base, mine):
    """git merge-file --diff3 on three blobs; returns its output bytes."""
    with tempfile.TemporaryDirectory(prefix="sync-merge-") as tmp:
        paths = []
        for name, data in (("landed", landed), ("base", base), ("branch", mine)):
            paths.append(os.path.join(tmp, name))
            with open(paths[-1], "wb") as f:
                f.write(data)
        proc = git(None, "merge-file", "-p", "--diff3", f"--marker-size={MARKER}",
                   "-L", "landed", "-L", "base", "-L", "branch", *paths, check=False)
    if proc.returncode > 127:
        raise GitFailed(f"git merge-file failed: {tail(proc.stderr)}", True)
    return proc.stdout


def stage_resolution(wt, path, mode, content):
    sha = git(wt, "hash-object", "-w", "--no-filters", "--stdin", input=content).stdout.decode().strip()
    git(wt, "update-index", "--cacheinfo", f"{mode},{sha},{path}")
    git(wt, "checkout-index", "-f", "--", path)


# ------------------------------------------------------------ landed context

def repo_name(wt, setup):
    name = ((setup or {}).get("repo") or {}).get("name")
    if name:
        return name, None
    url = git(wt, "remote", "get-url", "origin", check=False).stdout.decode().strip()
    m = GITHUB_URL_RE.search(url)
    if m:
        return m.group(1), None
    return None, f"no GitHub repo: no repo.name in the setup file and origin is {url or 'unset'}"


def issue_refs(body):
    seen = []
    for n in ISSUE_REF_RE.findall(body or ""):
        if int(n) not in seen:
            seen.append(int(n))
    return seen


def changed(wt, a, b):
    raw = git(wt, "diff", "--name-only", "-z", "--no-renames", a, b).stdout
    return {p.decode("utf-8", "surrogateescape") for p in raw.split(b"\0") if p}


def first_parent_commits(wt, old_base, target):
    raw = git(wt, "log", "--first-parent", "--reverse", "-z",
              "--format=%H%x1f%P%x1f%s%x1f%b", f"{old_base}..{target}").stdout
    commits = []
    for rec in raw.decode("utf-8", "replace").split("\0"):
        rec = rec.strip("\n")
        if rec:
            sha, parents, subject, body = rec.split("\x1f", 3)
            commits.append({"sha": sha, "parents": parents.split(), "subject": subject, "body": body})
    return commits


def pr_from_git(commit):
    """(number, title) from a GitHub merge or squash commit, or (None, subject)."""
    m = MERGE_PR_RE.match(commit["subject"])
    if m and len(commit["parents"]) > 1:
        lines = [ln for ln in commit["body"].splitlines() if ln.strip()]
        return int(m.group(1)), lines[0].strip() if lines else commit["subject"]
    m = SQUASH_PR_RE.search(commit["subject"])
    if m:
        return int(m.group(1)), commit["subject"][:m.start()]
    return None, commit["subject"]


def landed_context(wt, old_base, old_head, target, repo, repo_error, base_branch):
    overlap = sorted(changed(wt, old_base, old_head) & changed(wt, old_base, target))
    gh_error = repo_error

    def gh(path, shape):
        """('ok', data), ('missing', None) on a 404, or ('failed', None), sticky."""
        nonlocal gh_error
        if gh_error:
            return "failed", None
        try:
            data = gh_json("api", path)
        except GhError as e:
            if e.missing:
                return "missing", None
            gh_error = str(e)
            return "failed", None
        if not isinstance(data, shape) or (shape is list and not all(isinstance(p, dict) for p in data)):
            gh_error = f"gh api {path} returned unexpected JSON"
            return "failed", None
        return "ok", data

    entries, by_pr = [], {}
    for c in first_parent_commits(wt, old_base, target):
        number, title = pr_from_git(c)
        info = None
        if number is not None:
            status, info = gh(f"repos/{repo}/pulls/{number}", dict)
            if status == "missing":  # "(#42)" named an issue, not a PR
                number, title = None, c["subject"]
        if number is None:
            _, pulls = gh(f"repos/{repo}/commits/{c['sha']}/pulls", list)
            hits = [p for p in pulls or [] if isinstance(p.get("number"), int) and p.get("merged_at")
                    and isinstance(p.get("base"), dict) and p["base"].get("ref") == base_branch]
            if hits:
                number, info = hits[0]["number"], hits[0]
        touched = changed(wt, c["parents"][0], c["sha"]) & set(overlap)
        if number is not None and number in by_pr:
            entry = by_pr[number]
            entry["commits"].append(c["sha"][:12])
            entry["overlap"] = sorted(set(entry["overlap"]) | touched)
            continue
        entry = {"pr": number, "title": str((info or {}).get("title") or title),
                 "issues": issue_refs(str(info.get("body") or "")) if info else None,
                 "commits": [c["sha"][:12]], "overlap": sorted(touched)}
        entries.append(entry)
        if number is not None:
            by_pr[number] = entry

    cmd = None
    if overlap:
        cmd = f"git diff {old_base} {target} -- " + " ".join(shlex.quote(p) for p in overlap)
    return {"prs": entries, "overlap": overlap, "diff_command": cmd, "gh_error": gh_error}


# ---------------------------------------------------------------------- main

def read_setup(path):
    try:
        with open(path, encoding="utf-8") as f:
            setup = json.load(f)
    except (OSError, ValueError) as e:
        raise Refused(f"can't read setup file {path}: {e}")
    repo = setup.get("repo") if isinstance(setup, dict) else None
    if not isinstance(setup, dict) or not isinstance(repo, (dict, type(None))) \
            or not isinstance((repo or {}).get("name"), (str, type(None))):
        raise Refused(f"setup file {path}: expected an object with an optional repo.name string")
    return setup


def preflight(args, st):
    """Checks before the fetch. Fills st: wt, ref, branch, base_branch, setup."""
    version = git(None, "--version").stdout.decode()
    if not git_version_ok(version):
        raise Refused(f"needs git >= {'.'.join(map(str, MIN_GIT))} "
                      f"(merge-tree --write-tree); found {version.strip()}")
    base = args.base.removeprefix("refs/remotes/")
    if not base.startswith("origin/") or base == "origin/":
        raise Refused(f"--base must be origin/<branch>, got {args.base}")
    st["base_branch"] = base.removeprefix("origin/")
    st["setup"] = read_setup(args.setup) if args.setup else None
    top = git(args.worktree, "rev-parse", "--show-toplevel", check=False) \
        if os.path.isdir(args.worktree) else None
    if top is None or top.returncode != 0:
        raise Refused(f"not a git worktree: {args.worktree}")
    wt = st["wt"] = top.stdout.decode().strip()
    busy = in_progress(wt)
    if busy:
        raise Refused(f"{' and '.join(busy)} in progress in {wt}")
    st["ref"] = head_ref(wt)
    if st["ref"] is None and not args.branch:
        raise Refused("HEAD is detached: pass --branch <lane branch>")
    st["branch"] = args.branch or st["ref"].removeprefix("refs/heads/")
    if git(wt, "check-ref-format", "--branch", st["branch"], check=False).returncode != 0:
        raise Refused(f"not a valid branch name: {st['branch']}")
    if git(wt, "status", "--porcelain", "--untracked-files=all").stdout.strip():
        raise Refused("worktree is dirty (tracked changes or untracked files)")


def sync_attempt(wt, method, ctx, report):
    """Rebase or merge with add-only resolution. Fills resolved; raises Conflict."""
    old_head, old_base, target, ref = ctx["old_head"], ctx["old_base"], ctx["target"], ctx["ref"]
    if method == "rebase":
        start = (*SYNC_CONFIG, "rebase", "--no-autosquash", "--no-verify", "--onto", target, old_base)
        cont = (*SYNC_CONFIG, "rebase", "--continue")
        landed, mine = 2, 3
        limit = int(out(wt, "rev-list", "--count", f"{old_base}..{old_head}"))
    else:
        start = (*SYNC_CONFIG, "merge", "--no-ff", "--no-verify", "-m",
                 f"Merge origin/{ctx['base_branch']} into {ctx['branch']}", target)
        cont = (*SYNC_CONFIG, "commit", "--no-edit", "--no-verify")
        landed, mine, limit = 3, 2, 1
    proc = git(wt, *start, check=False)
    resolved = report["resolved"]
    stops = 0
    while in_progress(wt):
        stops += 1
        if stops > limit:
            abort(wt, old_head, ref)
            raise GitFailed(f"{method} stopped more often than it has commits ({limit})", True)
        entries = unmerged(wt)
        if not entries:
            abort(wt, old_head, ref)
            raise GitFailed(f"{method} stopped without conflicts: {tail(proc.stderr)}", True)
        results = {p: resolve_path(wt, p, s, landed, mine) for p, s in sorted(entries.items())}
        real = [{"file": p, "reason": r} for p, (_, r) in results.items() if r]
        if real:
            report["conflicted"] = real
            if method == "rebase":
                stop = out(wt, "rev-parse", "REBASE_HEAD")
                report["stopped_at"] = {"commit": stop,
                                        "subject": out(wt, "log", "-1", "--format=%s", stop)}
            abort(wt, old_head, ref)
            raise Conflict()
        for p, (content, _) in results.items():
            stage_resolution(wt, p, entries[p][1][0], content)
            if p not in resolved:
                resolved.append(p)
        proc = git(wt, *cont, check=False)
    if proc.returncode != 0:
        problems = worktree_problems(wt, old_head, ref)
        raise GitFailed(f"{method} failed: {tail(proc.stderr)}"
                        + (f"; left: {'; '.join(problems)}" if problems else ""), not problems)


def check_result(wt, ctx, report):
    """The step 5 check. Returns the new head; on failure undoes the sync and raises."""
    new_head = out(wt, "rev-parse", "HEAD")
    problems = worktree_problems(wt, new_head, ctx["ref"])
    if git(wt, "merge-base", "--is-ancestor", ctx["target"], new_head, check=False).returncode != 0:
        problems.append("target is not an ancestor of the new head")
    unexplained = sorted(changed(wt, report["merge_tree"]["tree"], new_head) - set(report["resolved"]))
    if unexplained:
        problems.append("result differs from git's merge of the two sides in "
                        + ", ".join(unexplained))
    if problems:
        left = undo(wt, ctx["old_head"], ctx["ref"])
        raise GitFailed("sync finished in an unexpected state, undone: " + "; ".join(problems)
                        + (f"; left: {'; '.join(left)}" if left else ""), not left)
    return new_head


def sync(args, report, st):
    preflight(args, st)
    wt, branch, base_branch = st["wt"], st["branch"], st["base_branch"]
    report.update(branch=branch, detached=st["ref"] is None)
    refspecs = [f"+refs/heads/{base_branch}:refs/remotes/origin/{base_branch}"]
    if st["ref"] is None:
        refspecs.append(f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
    git(wt, "fetch", "--no-tags", "origin", *refspecs)
    target = out(wt, "rev-parse", f"refs/remotes/origin/{base_branch}^{{commit}}")
    old_head = st["old_head"] = out(wt, "rev-parse", "HEAD")
    if args.expect_head and not old_head.startswith(args.expect_head):
        raise Refused(f"HEAD is {old_head[:12]}, expected {args.expect_head}")
    if st["ref"] is None and not args.expect_head:
        remote = out(wt, "rev-parse", f"refs/remotes/origin/{branch}")
        if remote != old_head:
            raise Refused(f"detached HEAD {old_head[:12]} isn't origin/{branch} ({remote[:12]}); "
                          "pass --expect-head to confirm it")
    base = git(wt, "merge-base", old_head, target, check=False)
    if base.returncode != 0:
        raise Refused(f"HEAD and {args.base} share no history")
    old_base = base.stdout.decode().strip()
    report.update(old_head=old_head, old_base=old_base, target=target)
    if old_base == target:
        report.update(kind="current", new_head=old_head)
        return 0
    if old_base == old_head:
        raise Refused(f"HEAD has no commits beyond {args.base} (already merged?)")

    merges = int(out(wt, "rev-list", "--merges", "--count", f"{old_base}..{old_head}"))
    method = report["method"] = "merge" if merges else "rebase"
    if method == "rebase":
        report["rebase_command"] = f"git -c merge.conflictStyle=diff3 rebase --onto {target} {old_base}"
    else:
        report["merge_command"] = f"git -c merge.conflictStyle=diff3 merge --no-ff {target}"
    mt = git(wt, "merge-tree", "--write-tree", "--name-only", "--no-messages", "-z",
             old_head, target, check=False)
    if mt.returncode not in (0, 1):
        raise GitFailed(f"git merge-tree failed: {tail(mt.stderr)}", True)
    names = [p.decode("utf-8", "surrogateescape") for p in mt.stdout.split(b"\0") if p]
    report["merge_tree"] = {"clean": mt.returncode == 0, "tree": names[0], "files": names[1:]}

    repo, repo_error = repo_name(wt, st["setup"])
    report["landed"] = landed_context(wt, old_base, old_head, target, repo, repo_error, base_branch)
    ctx = dict(st, old_base=old_base, target=target)
    push = f"git push --force-with-lease={branch}:{old_head} origin HEAD:{branch}"
    try:
        sync_attempt(wt, method, ctx, report)
        new_head = check_result(wt, ctx, report)
    except Conflict:
        report.update(kind="conflict", push_command=push)
        return 1
    except BaseException as e:  # git failure, crash or Ctrl-C mid-sync: undo our attempt
        if isinstance(e, GitFailed) and not e.restored:
            raise  # already says what's left
        what = str(e) if isinstance(e, GitFailed) else f"{type(e).__name__}: {e}"
        left = undo(wt, old_head, st["ref"])
        raise GitFailed(what + (f"; left: {'; '.join(left)}" if left else ""), not left)
    report.update(new_head=new_head, kind="resolved" if report["resolved"] else "clean", push_command=push)
    return 0


def restored_after_crash(st):
    """After a crash outside the sync attempt: is the worktree as it was? None if unknown."""
    if "old_head" not in st:
        return True  # nothing changes before old_head is recorded
    try:
        return not worktree_problems(st["wt"], st["old_head"], st["ref"])
    except Exception:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sync.py", description=__doc__.splitlines()[0])
    ap.add_argument("--worktree", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--branch")
    ap.add_argument("--setup")
    ap.add_argument("--expect-head")
    args = ap.parse_args(argv)
    report = {"kind": None, "method": None, "branch": None, "detached": None, "old_head": None,
              "old_base": None, "target": None, "new_head": None, "merge_tree": None,
              "resolved": [], "conflicted": [], "stopped_at": None, "rebase_command": None,
              "merge_command": None, "push_command": None, "landed": None, "error": None,
              "restored": None}
    st = {}
    try:
        code = sync(args, report, st)
    except Refused as e:
        report.update(kind="refused", error=str(e))
        code = 2
    except GitFailed as e:
        report.update(kind="error", error=str(e), restored=e.restored)
        code = 3
    except Exception as e:  # a bug: still answer in JSON, never with exit 1 ("conflict")
        report.update(kind="error", error=f"{type(e).__name__}: {e}", restored=restored_after_crash(st))
        code = 3
    print(json.dumps(report, indent=1))
    return code


if __name__ == "__main__":
    sys.exit(main())
