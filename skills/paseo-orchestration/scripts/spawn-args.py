#!/usr/bin/env python3
"""Render a role's mechanical spawn message and the Paseo MCP arguments for it.

The issue is the brief (v2 planning R10): a spawn message names the role
files, the issue, the setup file and only the extras the role's Inputs
section lists. Nobody hand-writes one. The output is one JSON object whose
keys are Paseo MCP tool names; paste each value into that tool as is.

Usage:
  spawn-args.py workspace --setup <setup.json> --wave-branch <W> [--issue <N>]
  spawn-args.py spawn --setup <setup.json> --role <role> [role arguments]
  spawn-args.py handoff [--issue <N> --pr <P> --head <sha> --lead <agentId>]
                [--last [--parked <N,...>]]

workspace: `create_workspace` arguments (worktree, branch-off, based on
  origin/<wave branch>, in the setup's `repo.orchestratorCheckout`). With
  `--issue` it's that issue's lane: branch from `repo.branchPattern`.
  Without it, it's the wave merger's: branch `merger/<wave without wave/>`.
  Call it before the lane's first lead and before the merger, then pass the
  `workspaceId` that `create_workspace` returns to `spawn --workspace`.
  (`create_agent` needs that ID, so one call can't render both.)

spawn: `create_agent` arguments: title, labels, provider, settings
  (`thinkingOptionId`; `modeId` only if the package entry has one),
  `notifyOnFinish` (true only for a lead's helpers, the scout and the
  implementer: no role listens for another role's turns, and roles report
  with send.py), `workspaceId` where the role runs in a lane's or the
  merger's workspace, and initialPrompt:
    Read `<skillDir>/roles/common.md` and `<skillDir>/roles/<role>.md` and
    follow them. Issue #<N> in `<owner/name>`. Setup: `<setup path>`.
  plus one `Key: value.` line per extra. Model values come from the role's
  entry under `package.roles`, or for a reviewer from `--stage`'s
  `reviewer` under `package.stages`. Role arguments, all required unless
  marked optional:

  role                 arguments              extras in the message
  scoper               --issue                none
  lead (round 1)       --issue --round 1 --wave-branch --workspace
                                              wave branch, notes file
  lead (review fix)    ... --review-file --stage
                                              + review file, the stage's
                                                disposition
  lead (CI fix)        ... --ci-failed <sha>  + the head SHA whose CI failed
  reviewer             --issue --round --stage --workspace
                                              round, review file
                                              (<review dir>/<N>-r<n>.md)
  merger               --issues --wave-branch --workspace
                                              wave issues, wave branch,
                                              merge log
  merge-reviewer       --issue --round --pr --old-base --old-head --new-head
                       --target --conflicts --landed (repeat)
                       [--gate-log (repeat)]  all of those, and review file
                                              (<review dir>/<N>-merge-r<n>.md)
  scout                --issue --task-file    the lead's task text
  implementer          --issue (--sub-issue | --fix) --task-file
                                              sub-issue or fix name, the
                                                lead's task text
  feedback-collector   (none)                 none

  --landed is `<PR>:<issue>:<lead agentId>`, one per landed PR.
  --fix names a fix-round task the lead briefs (review findings, a CI
  failure): letters, digits, `.`, `_` and `-`, up to 30, e.g. `F2-F5` or
  `nits`. An implementer takes exactly one of --sub-issue or --fix.
  <review dir>: uncommitted reviews (`reviews.committed` false or missing)
  go next to the run state, absolute: <setup dir>/reviews/, created on the
  spawn. Committed ones go under `reviews.dir`, relative to the agent's
  worktree (the lane's, or the merger's), and the message says so.
  Paths, SHAs and agent IDs are in backticks.
  A lead with --round > 1 needs exactly one of --review-file or --ci-failed.
  --stage for a lead is the stage whose review it responds to.
  Roles with no --workspace spawn in the caller's own workspace: the
  orchestrator's (scoper, feedback collector), the lead's (scout,
  implementer) or the merger's (merge reviewer).
  A lead spawn creates the issue's notes file, <setup dir>/notes/<N>.md, if
  it's missing (exclusive create: never truncates). A merger spawn creates
  <setup dir>/merge-log/ for its log, and a reviewer or merge reviewer with
  uncommitted reviews creates <setup dir>/reviews/.

handoff: the one-line hand-off message for the merger, as plain text (not
  JSON): issue, PR, head SHA and lead session. `--last` marks the wave's
  final hand-off and `--parked` names issues that won't come. `--last`
  alone (no lane) is a final hand-off after the last lane was parked.
  Pipe it to send.py:
    spawn-args.py handoff … | send.py --setup <S> --to <merger agentId>
        --kind HANDOFF --message-file -

Output: one JSON object on stdout: {"create_workspace": {...}},
  {"create_agent": {...}} or {"send_agent_prompt": {...}}.

Exit codes: 0 ok | 2 refused: bad or missing argument, or an argument the
role doesn't take (nothing written) | 3 setup file unreadable or missing a
field, role or stage this spawn needs, or a stage numbered with a
non-integer (nothing written) | 4 notes file, merge-log or reviews directory couldn't be created
or checked. Errors are one `spawn-args: ...` line on stderr.
"""
import argparse
import json
import os
import re
import sys

SCRIPT_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TITLE_MAX = 60  # create_agent.title maxLength

SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
AGENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*$")
NUMBER_RE = re.compile(r"^#?([0-9]+)$")  # ASCII only: str.isdigit and \d accept "²" and "١"
LANDED_RE = re.compile(r"^#?([0-9]+):#?([0-9]+):([A-Za-z0-9][A-Za-z0-9-]*)$")
FIX_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,29}$")

# Per role: (required, optional) argument names. Anything else given is refused.
ROLES = {
    "scoper": ({"issue"}, set()),
    "lead": ({"issue", "round", "wave_branch", "workspace"},
             {"review_file", "stage", "ci_failed"}),
    "reviewer": ({"issue", "round", "stage", "workspace"}, set()),
    "merger": ({"issues", "wave_branch", "workspace"}, set()),
    "merge-reviewer": ({"issue", "round", "pr", "old_base", "old_head", "new_head",
                        "target", "conflicts", "landed"}, {"gate_log"}),
    "scout": ({"issue", "task_file"}, set()),
    "implementer": ({"issue", "task_file"}, {"sub_issue", "fix"}),
    "feedback-collector": (set(), set()),
}
SPAWN_ARGS = sorted({a for req, opt in ROLES.values() for a in req | opt})


# A lead's helpers: they talk only to the lead, which reads their final
# response through a finish notice. Every other role reports with send.py.
HELPER_ROLES = ("scout", "implementer")


class Refuse(Exception):
    """Bad input: exit 2."""


class SetupError(Exception):
    """Setup file unreadable, or missing a field, role or stage this spawn needs: exit 3."""


class WriteError(Exception):
    """A file or directory couldn't be created or checked: exit 4."""


def flag(name):
    return "--" + name.replace("_", "-")


def code(text):
    """Quote a path, SHA or ID so a trailing sentence period can't be read as part of it."""
    return f"`{text}`"


# ------------------------------------------------------------------ setup

def load_setup(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise SetupError(f"can't read setup file {path}: {e}")
    if not isinstance(data, dict):
        raise SetupError(f"setup file {path} isn't a JSON object")
    return data


def field(setup, dotted):
    """Return a non-empty setup field by dotted path, or raise SetupError."""
    cur = setup
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise SetupError(f"setup file has no `{dotted}`")
        cur = cur[part]
    if cur in (None, "", [], {}):
        raise SetupError(f"setup file has an empty `{dotted}`")
    return cur


def find_stage(setup, stage):
    """The package's stage entry numbered `stage`. Every entry's `stage` must be an int."""
    stages = field(setup, "package.stages")
    if not isinstance(stages, list):
        raise SetupError("setup file's `package.stages` isn't a list")
    found = None
    for s in stages:
        num = s.get("stage") if isinstance(s, dict) else None
        if type(num) is not int:  # not isinstance: a JSON true is a bool, and bool is an int
            raise SetupError(f"setup file's `package.stages` has an entry whose `stage` isn't an integer: {num!r}")
        if num == stage:
            found = s
    if found is None:
        raise SetupError(f"stage {stage} isn't in the package")
    return found


def model_entry(setup, role, stage):
    """The package's spawn values for a role (a reviewer's come from its stage)."""
    if role == "reviewer":
        entry = find_stage(setup, stage).get("reviewer")
        where = f"package.stages[stage {stage}].reviewer"
    else:
        roles = field(setup, "package.roles")
        if not isinstance(roles, dict) or role not in roles:
            raise SetupError(f"role {role} isn't in the package")
        entry = roles[role]
        where = f"package.roles.{role}"
    if not isinstance(entry, dict):
        raise SetupError(f"setup file's `{where}` isn't an object")
    for key in ("provider", "thinkingOptionId"):
        if not entry.get(key):
            raise SetupError(f"setup file's `{where}` has no `{key}`")
    settings = {"thinkingOptionId": entry["thinkingOptionId"]}
    if entry.get("modeId"):
        settings["modeId"] = entry["modeId"]
    return entry["provider"], settings


def stage_disposition(setup, stage):
    s = find_stage(setup, stage)
    if not s.get("disposition"):
        raise SetupError(f"setup file's stage {stage} has no `disposition`")
    return s["disposition"]


def skill_dir(setup):
    return setup.get("skillDir") or SCRIPT_SKILL_DIR


# ------------------------------------------------------------- validation

def one_line(name, value):
    if not value or not value.strip() or "\n" in value or "\r" in value:
        raise Refuse(f"{flag(name)} must be one non-empty line")
    return value.strip()


def sha(name, value):
    if not SHA_RE.match(value):
        raise Refuse(f"{flag(name)} isn't a commit SHA: {value!r}")
    return value


def agent_id(name, value):
    if not AGENT_ID_RE.match(value):
        raise Refuse(f"{flag(name)} isn't an agent ID: {value!r}")
    return value


def wave_branch(value):
    value = one_line("wave_branch", value)
    if value.startswith(("origin/", "refs/")) or " " in value:
        raise Refuse(f"--wave-branch takes the bare branch name, e.g. wave/2026-12-16-1: {value!r}")
    return value


def number_list(name, value):
    matches = [NUMBER_RE.match(x.strip()) for x in value.split(",") if x.strip()]
    if not matches or not all(m and int(m[1]) > 0 for m in matches):
        raise Refuse(f"{flag(name)} takes issue numbers like 12,14: {value!r}")
    nums = [int(m[1]) for m in matches]
    if len(set(nums)) != len(nums):
        raise Refuse(f"{flag(name)} repeats an issue: {value!r}")
    return nums


def positive(value):
    m = NUMBER_RE.match(value)
    if not m:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}")
    n = int(m[1])
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more: {value!r}")
    return n


def check_role_args(role, args):
    required, optional = ROLES[role]
    given = {a for a in SPAWN_ARGS if getattr(args, a) not in (None, [])}
    for a in sorted(required - given):
        raise Refuse(f"{role} needs {flag(a)}")
    for a in sorted(given - required - optional):
        raise Refuse(f"{role} doesn't take {flag(a)}")
    if role == "lead":
        fix = [a for a in ("review_file", "ci_failed") if a in given]
        if args.round == 1 and fix:
            raise Refuse(f"a round-1 lead doesn't take {flag(fix[0])}")
        if args.round > 1 and len(fix) != 1:
            raise Refuse("a lead after round 1 needs exactly one of --review-file or --ci-failed")
        if ("stage" in given) != ("review_file" in given):
            raise Refuse("a lead takes --stage together with --review-file, and only then")
    if role == "implementer":
        if ("sub_issue" in given) == ("fix" in given):
            raise Refuse("an implementer needs exactly one of --sub-issue or --fix")
        if "fix" in given and not FIX_RE.match(args.fix):
            raise Refuse(f"--fix takes a short name like F2-F5 or nits "
                         f"(letters, digits, . _ -, up to 30): {args.fix!r}")


# ------------------------------------------------------------------ files

def ensure_notes(path):
    """Create an empty notes file if missing. Never truncates. Returns True if created."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    except OSError as e:
        raise WriteError(f"can't create notes directory for {path}: {e}")
    created = False
    try:
        with open(path, "x", encoding="utf-8"):
            created = True
    except FileExistsError:
        pass
    except OSError as e:
        raise WriteError(f"can't create notes file {path}: {e}")
    if not os.path.isfile(path):
        raise WriteError(f"notes file {path} isn't a regular file")
    return created


def ensure_dir(path):
    """mkdir -p. Never touches what's inside; a file in the way is an error."""
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as e:
        raise WriteError(f"can't create directory {path}: {e}")


def review_file(setup, setup_dir, name):
    """Where a derived review file goes: (path, directory to create or None).

    Uncommitted reviews (`reviews.committed` false or missing) live next to the
    run state: `<setup dir>/reviews/<name>`, absolute. Committed ones live in the
    agent's worktree under `reviews.dir`, relative to it.
    """
    reviews = setup.get("reviews")
    committed = reviews.get("committed", False) if isinstance(reviews, dict) else False
    if not isinstance(committed, bool):
        raise SetupError(f"setup file's `reviews.committed` isn't true or false: {committed!r}")
    if committed:
        return f"{field(setup, 'reviews.dir').rstrip('/')}/{name}", None
    review_dir = os.path.join(setup_dir, "reviews")
    return os.path.join(review_dir, name), review_dir


def review_line(path):
    """A relative review file path is relative to the agent's worktree; say so."""
    where = "" if os.path.isabs(path) else " (relative to your worktree)"
    return f"Review file{where}: {code(path)}."


def read_task(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read().strip()
    except (OSError, UnicodeDecodeError) as e:
        raise Refuse(f"can't read --task-file {path}: {e}")
    if not text:
        raise Refuse(f"--task-file {path} is empty")
    return text


# -------------------------------------------------------------- rendering

def render_workspace(args):
    setup = load_setup(args.setup)
    w = wave_branch(args.wave_branch)
    if args.issue is not None:
        pattern = field(setup, "repo.branchPattern")
        if "{N}" not in pattern:
            raise SetupError("setup file's `repo.branchPattern` has no {N}")
        branch, title = pattern.replace("{N}", str(args.issue)), f"{args.issue} lane"
    else:
        branch, title = "merger/" + w.removeprefix("wave/"), f"merger {w}"
    ws = {"isolation": "worktree", "mode": "branch-off", "branchName": branch,
          "baseBranch": f"origin/{w}", "title": title[:TITLE_MAX]}
    repo = setup.get("repo")
    checkout = repo.get("orchestratorCheckout") if isinstance(repo, dict) else None
    if checkout:
        ws["path"] = checkout
    return {"create_workspace": ws}


def render_spawn(args):
    role = args.role
    check_role_args(role, args)
    setup = load_setup(args.setup)
    setup_path = os.path.abspath(args.setup)
    setup_dir = os.path.dirname(setup_path)
    skill = skill_dir(setup)
    provider, settings = model_entry(setup, role, args.stage)

    lines = [f"Read {code(skill + '/roles/common.md')} and {code(skill + '/roles/' + role + '.md')} "
             "and follow them."]
    if role == "merger":
        repo = field(setup, "repo.name")
        issues = number_list("issues", args.issues)
        lines.append("Wave issues: " + ", ".join(f"#{n}" for n in issues) + f" in {code(repo)}.")
    elif role != "feedback-collector":
        lines.append(f"Issue #{args.issue} in {code(field(setup, 'repo.name'))}.")
    lines.append(f"Setup: {code(setup_path)}.")

    extras = []
    labels = {"role": role}
    if args.issue is not None:
        labels["issue"] = str(args.issue)
    if args.round is not None:
        labels["round"] = str(args.round)
    title = f"{args.issue} {role}" + (f" r{args.round}" if args.round is not None else "")
    notify = role in HELPER_ROLES
    task = None
    review_dir = None

    if role == "lead":
        extras.append(f"Wave branch: {code(wave_branch(args.wave_branch))}.")
        notes = os.path.join(setup_dir, "notes", f"{args.issue}.md")
        extras.append(f"Notes file: {code(notes)}.")
        if args.review_file is not None:
            extras.append(review_line(one_line("review_file", args.review_file)))
            extras.append(f"Disposition: {stage_disposition(setup, args.stage)}.")
        if args.ci_failed is not None:
            extras.append(f"CI failed on head SHA: {code(sha('ci_failed', args.ci_failed))}.")
    elif role == "reviewer":
        path, review_dir = review_file(setup, setup_dir, f"{args.issue}-r{args.round}.md")
        extras.append(f"Round: {args.round}.")
        extras.append(review_line(path))
    elif role == "merger":
        w = wave_branch(args.wave_branch)
        log_dir = os.path.join(setup_dir, "merge-log")
        extras.append(f"Wave branch: {code(w)}.")
        extras.append(f"Merge log: {code(os.path.join(log_dir, w.replace('/', '-') + '.md'))}.")
        labels["wave"] = w
        title = f"merger {w}"
    elif role == "merge-reviewer":
        path, review_dir = review_file(setup, setup_dir, f"{args.issue}-merge-r{args.round}.md")
        landed = []
        for item in args.landed:
            m = LANDED_RE.match(item.strip())
            if not m:
                raise Refuse(f"--landed takes <PR>:<issue>:<lead agentId>: {item!r}")
            landed.append(f"PR #{m[1]} (issue #{m[2]}, lead {code(m[3])})")
        conflicts = [code(one_line("conflicts", c)) for c in args.conflicts.split(",") if c.strip()]
        if not conflicts:
            raise Refuse("--conflicts names no files")
        extras.append(f"PR: #{args.pr}.")
        extras.append("SHAs: old base {}, old head {}, new head {}, target {}.".format(
            *(code(sha(n, getattr(args, n))) for n in ("old_base", "old_head", "new_head", "target"))))
        extras.append("Conflicted files: " + ", ".join(conflicts) + ".")
        extras.append("Landed: " + "; ".join(landed) + ".")
        if args.gate_log:
            extras.append("Gate logs: " + ", ".join(code(one_line("gate_log", g)) for g in args.gate_log) + ".")
        extras.append(review_line(path))
    elif role == "implementer":
        if args.sub_issue is not None:
            extras.append(f"Sub-issue: #{args.sub_issue}.")
            labels["sub-issue"] = str(args.sub_issue)
            title = f"{args.issue} implementer #{args.sub_issue}"
        else:
            extras.append(f"Fix: {code(args.fix)}.")
            labels["fix"] = args.fix
            title = f"{args.issue} implementer fix {args.fix}"
        task = read_task(args.task_file)
    elif role == "scout":
        task = read_task(args.task_file)
    elif role == "feedback-collector":
        title = "feedback-collector"

    agent = {"title": title[:TITLE_MAX], "provider": provider, "settings": settings,
             "labels": labels, "notifyOnFinish": notify}
    if args.workspace is not None:
        agent["workspaceId"] = one_line("workspace", args.workspace)
    prompt = "\n".join([" ".join(lines), *extras])
    if task is not None:
        prompt += "\n\n" + task
    agent["initialPrompt"] = prompt

    # Writes last, after every refusal check has passed.
    if role == "lead":
        ensure_notes(notes)
    elif role == "merger":
        ensure_dir(log_dir)
    if review_dir is not None:
        ensure_dir(review_dir)
    return {"create_agent": agent}


def render_handoff(args):
    lane = [args.issue, args.pr, args.head, args.lead]
    if any(v is not None for v in lane) and not all(v is not None for v in lane):
        raise Refuse("a lane hand-off needs all of --issue, --pr, --head and --lead")
    if args.parked and not args.last:
        raise Refuse("--parked goes only with --last")
    parts = []
    if args.issue is not None:
        parts.append(f"Hand-off: issue #{args.issue}, PR #{args.pr}, head {code(sha('head', args.head))}, "
                     f"lead {code(agent_id('lead', args.lead))}.")
    elif not args.last:
        raise Refuse("handoff needs a lane (--issue --pr --head --lead) or --last")
    if args.last:
        parts.append("Last hand-off." if parts else "Last hand-off: no more lanes.")
    if args.parked:
        parts.append("Parked, won't come: " + ", ".join(f"#{n}" for n in number_list("parked", args.parked)) + ".")
    return " ".join(parts)


# -------------------------------------------------------------------- cli

class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"spawn-args: {message}\n")


def build_parser():
    p = Parser(prog="spawn-args.py", description="Render Paseo spawn arguments for a role.")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=Parser)

    ws = sub.add_parser("workspace")
    ws.add_argument("--setup", required=True)
    ws.add_argument("--issue", type=positive)
    ws.add_argument("--wave-branch", required=True)

    sp = sub.add_parser("spawn")
    sp.add_argument("--setup", required=True)
    sp.add_argument("--role", required=True, choices=sorted(ROLES))
    for name in ("issue", "round", "stage", "pr", "sub_issue"):
        sp.add_argument(flag(name), type=positive)
    for name in ("wave_branch", "workspace", "review_file", "ci_failed", "issues",
                 "old_base", "old_head", "new_head", "target", "conflicts", "task_file", "fix"):
        sp.add_argument(flag(name))
    for name in ("landed", "gate_log"):
        sp.add_argument(flag(name), action="append", default=[])

    ho = sub.add_parser("handoff")
    ho.add_argument("--issue", type=positive)
    ho.add_argument("--pr", type=positive)
    ho.add_argument("--head")
    ho.add_argument("--lead")
    ho.add_argument("--last", action="store_true")
    ho.add_argument("--parked")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    render = {"workspace": render_workspace, "spawn": render_spawn, "handoff": render_handoff}[args.cmd]
    try:
        out = render(args)
    except Refuse as e:
        sys.stderr.write(f"spawn-args: {e}\n")
        return 2
    except SetupError as e:
        sys.stderr.write(f"spawn-args: {e}\n")
        return 3
    except WriteError as e:
        sys.stderr.write(f"spawn-args: {e}\n")
        return 4
    sys.stdout.write((out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
