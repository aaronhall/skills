#!/usr/bin/env python3
"""Watch a wave and wake the orchestrator only when something needs it.

Replaces v1's 5-minute model heartbeat (85 of 89 wake-ups found nothing to
do; v2 planning R2, C4). Paseo schedules and heartbeats can only prompt an
agent (a model turn), so this is a detached background watcher instead: the
orchestrator starts it once per wave, after spawning the merger, and it
checks in code every --interval seconds. When something needs the
orchestrator it sends one queued message with everything from that pass:

  paseo send <orchestrator> --behavior queue --no-wait --prompt "<message>"

Checks per pass (reads only; never writes the state file):
  - Agents: every agent of every lane in flight, the merger, and the agents
    the merger spawned (merge reviewers: `labels["paseo.parent-agent-id"]`
    is the merger's ID). Status, updatedAt, archivedAt and labels from one
    `paseo ls --json -a -g`; pending permissions from one
    `paseo permit ls --json`.
  - ci_wait: the merger's watches, from `ci_wait.py status --setup <setup
    file>` (so the merger must start ci_wait with the same --setup).
  - Test runs: every run_tests.py run, from `run_tests.py status --setup
    <setup file>` (leads and the merger start runs with the same --setup).
    An agent with a run whose `wake` is pending is waiting for that wake.
  - Git, per lane in flight with a worktree: HEAD, uncommitted entries,
    rebase/merge/cherry-pick in progress, and a hash of the diff against HEAD
    (GIT_OPTIONAL_LOCKS=0, so it never takes the index lock from an agent).
  - Usage: `paseo usage --json`, rows chosen by sourceId (never by
    position); a row's `summary: true` windows, or all its windows when none
    is marked summary (opencode-go, which carries DeepSeek). Readings are
    appended to <slug>.usage.jsonl (D2).

A lane is in flight unless its status is parked, handed-off (or merged,
done, closed, abandoned, archived). Its current agents are those of the
lane's `round` (else the highest round listed), plus the scoper while the
lane is `scoping`. A lane's change time is the state file's mtime when the
watcher sees its entry change (or first sees it). Findings, each sent once
and again only when its facts change (or when a send timed out: it may have
got through and is resent, which roles/common.md says to ignore):
  - A current agent that errored: at once, once per error, even one older
    than the lane's last change (a lead erroring on its first turn, before
    its lane entry is written). One that is idle or closed, newer than the
    lane's last change, for --notice-grace, and not waiting for a test
    run's wake: it may have stopped without reporting (roles report with send.py, and the orchestrator records each
    report in the state file, which counts as a lane change). Reported once
    per status between lane changes, so a turn the orchestrator didn't
    prompt (Aaron chatting, a question from the merger) costs at most one
    message; a later real hand-off that never arrived is caught by the
    stall check.
  - Any unarchived agent of a lane in flight, the merger, or an agent the
    merger spawned, with a permission request pending: at once. Nobody
    gets finish notices for these agents, so nothing else reports it.
  - The merger erroring (at once), not found, running with no update for
    --stall-after, or idle for --stall-after while no lane is in flight,
    the state file doesn't say `"waveMerged": true`, and no live ci_wait
    watch (starting, running or waking) or test run would wake it. ci_wait unreadable
    counts as no live watch.
  - A merger's ci_wait watch that won't wake it, once each: dead before CI
    ended, or CI ended and the wake was never delivered (gave up, or died
    while waking). Names the PR, SHA and the undelivered result line, so the
    orchestrator can wake the merger. Skipped when the merger started a
    newer watch for the same PR and SHA.
  - An agent the merger spawned: errored (at once, once per error),
    running with no update for --stall-after, or idle or closed for
    --notice-grace while the merger, idle, hasn't run since.
  - Possible stall: a lane in flight whose state entry, agents' status and
    updatedAt, and worktree git state haven't changed for --stall-after,
    unless a current agent is waiting for a test run's wake (a slow suite
    can run for over an hour). The message lists each current agent's
    status; the orchestrator judges.
  - A test run of a current lane agent or the merger with no result after
    --test-run-max (a hung suite, or one queued behind a slow-gate lock
    something leaked), once per run status. Names the run it's queued
    behind, if any.
  - A test run of a current lane agent or the merger whose wake failed
    (every send failed, or its runner died first), once each, unless that
    agent has started a newer run since. Names the run and its result
    line, so the orchestrator can pass it on.
  - Usage at or over --usage-threshold, or projected to cross it within
    --usage-lookahead (at least one interval), from the rate over the last
    30 minutes of readings, unless the window resets first.

Safety (cobrowser: a retired orchestrator revived by a message overwrote the
state file; R1). Messaging an archived agent unarchives and wakes it, so:
  - Every pass: the state file's `owner` must equal the watcher's
    orchestrator, and that agent must exist and not be archived.
  - Right before every send: the state file is re-read and the orchestrator
    re-inspected. If either check fails the watcher stops and logs why; it
    never sends. If the check itself can't run, the send waits for the next
    pass.
  - Known gap: an orchestrator archived between that last check and
    `paseo send` (well under a second) is still revived. paseo 0.21.3's send
    has no option to leave an archived agent alone; closing it needs one.
  - The watcher stops when the state file is gone, when nothing is left to
    watch (no lane in flight, and the merger absent or archived or the
    state's `"waveMerged": true`), or after --max-lifetime. Only the
    max-lifetime stop sends a note (after the same checks, retried for up to
    3 passes); the others are the orchestrator's own doing, so it just logs.

Usage:
  poll.py start  --setup FILE [--state FILE] [--orchestrator ID] [options]
  poll.py once   --setup FILE [--state FILE] [--orchestrator ID] [options]
  poll.py status --setup FILE [--state FILE]
  poll.py stop   --setup FILE [--state FILE]

  --state          defaults to wave-state.json next to the setup file.
  --orchestrator   defaults to $PASEO_AGENT_ID (once: else the state's owner).
  options          --interval S (120), --stall-after S (1200),
                   --notice-grace S (300), --max-lifetime S (43200),
                   --usage-threshold PCT (90), --usage-lookahead S (600),
                   --test-run-max S (7200),
                   --usage-source ID (repeatable). Each can also come from
                   the setup file's "poll" object (interval, stallAfter,
                   noticeGrace, maxLifetime, usageThreshold, usageLookahead,
                   testRunMax,
                   usageSources); flags win. usageSources defaults to the
                   sources that every model in <skillDir>/models/models.json
                   not marked `available: false` bills to ("claude/..." ->
                   "claude", "pi/<route>/<model>" -> "<route>"): helpers run
                   on whatever model their spawner picks. skillDir is the
                   setup file's, else this script's skill.
  --foreground     (start) runs the watcher in this process.

Files, under <setup file's directory>/poll/, one set per state file
(<slug> = state file name + hash of its path): <slug>.json (watcher record
and memory), <slug>.log, <slug>.lock (held by the live watcher: one watcher
per state file), <slug>.usage.jsonl.

start refuses unless the orchestrator is the state's owner and isn't
archived. With a live watcher for the same orchestrator it prints `poll
already running` and changes nothing (stop, then start, to change options);
a live watcher for another orchestrator is stale (owner changed) and is
stopped and replaced. Memory (what was reported) carries over a restart by
the same orchestrator only. Prints `poll started: pid=<pid> log=<path>`.
once runs one pass with the saved memory, saves nothing, sends nothing, and
prints the message it would send. status prints one JSON object. stop sends
SIGTERM and waits for the lock to free.

Exit codes: 0 started / already running / stopped / not running / status
shown / once: nothing to report | 2 bad input (unreadable setup or state,
models.json unreadable or malformed when usage sources default to it, no
orchestrator, not the owner, orchestrator archived or not found, Paseo
unreachable at start) | 3 once: a message was printed | 4 once: the watcher
would stop (reason printed) | 5 stop: the watcher didn't exit in time |
8 couldn't start the watcher.
"""
import argparse
import datetime
import errno
import fcntl
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
import traceback

DEFAULTS = {"interval": 120, "stall_after": 1200, "notice_grace": 300, "max_lifetime": 43200,
            "usage_threshold": 90, "usage_lookahead": 600, "test_run_max": 7200}
SETUP_KEYS = {"interval": "interval", "stall_after": "stallAfter", "notice_grace": "noticeGrace",
              "max_lifetime": "maxLifetime", "usage_threshold": "usageThreshold",
              "usage_lookahead": "usageLookahead", "test_run_max": "testRunMax"}
NOT_IN_FLIGHT = {"parked", "handed-off", "merged", "done", "closed", "abandoned", "archived"}
RUNNING = {"running", "initializing"}
PARENT_LABEL = "paseo.parent-agent-id"
CI_WAIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ci_wait.py")
RUN_TESTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_tests.py")
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # when the setup has no skillDir
LIFETIME_NOTE_TRIES = 3  # passes the max-lifetime note is retried before the watcher stops anyway
STOPPED = {"idle", "closed"}
USAGE_HISTORY = 1800     # seconds of readings kept per usage window
MIN_RATE_SPAN = 60       # shortest span a usage rate is computed over
STOP_WAIT = 10           # seconds `stop` waits for the lock to free


class Refuse(Exception):
    """Bad input; nothing was started."""


class PaseoError(Exception):
    """A paseo call failed. `not_found` is set for AGENT_NOT_FOUND."""

    def __init__(self, message, not_found=False):
        super().__init__(message)
        self.not_found = not_found


class Stopped(Exception):
    """The watcher got SIGTERM."""


# ---------------------------------------------------------------- small helpers

def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hhmm(ts, now=None):
    """HH:MMZ, with the date in front when ts is 20 hours or more from now."""
    fmt = "%m-%d %H:%MZ" if now is not None and abs(ts - now) >= 72000 else "%H:%MZ"
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime(fmt)


def parse_iso(text):
    try:
        return datetime.datetime.fromisoformat(str(text)).timestamp()
    except ValueError:
        return None


def human(seconds):
    minutes = int(max(0, seconds) // 60)
    return f"{minutes}m" if minutes < 60 else f"{minutes // 60}h{minutes % 60:02d}m"


def short(agent_id):
    return str(agent_id)[:8]


def digest(value):
    return hashlib.sha1(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]


def write_json(path, data):
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- paseo and git

def run_paseo(args, runner=subprocess.run):
    """Run paseo without PASEO_AGENT_ID: the caller's own ID would make a send look self-sent."""
    env = {k: v for k, v in os.environ.items() if k != "PASEO_AGENT_ID"}
    try:
        proc = runner(["paseo", *args], capture_output=True, text=True, encoding="utf-8",
                      timeout=60, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PaseoError(f"paseo {args[0]}: {exc}")
    if proc.returncode != 0:
        text = (proc.stderr or proc.stdout or "").strip()
        raise PaseoError(f"paseo {args[0]}: exit {proc.returncode}: {text[:200]}",
                         not_found="AGENT_NOT_FOUND" in text)
    return proc.stdout


def paseo_json(args, runner):
    out = run_paseo([*args, "--json"], runner)
    try:
        return json.loads(out)
    except ValueError as exc:
        raise PaseoError(f"paseo {args[0]}: bad JSON: {exc}")


def list_agents(runner):
    """{id: {status, updatedAt (epoch), archived, parent, role}} for every agent, archived ones included."""
    rows = paseo_json(["ls", "-a", "-g"], runner)
    if not isinstance(rows, list):
        raise PaseoError("paseo ls: expected a JSON list")
    agents = {}
    for row in rows:
        if isinstance(row, dict) and row.get("id"):
            labels = row.get("labels") if isinstance(row.get("labels"), dict) else {}
            agents[row["id"]] = {"status": row.get("status"),
                                 "updatedAt": parse_iso(row.get("updatedAt") or ""),
                                 "archived": row.get("archivedAt") is not None,
                                 "parent": labels.get(PARENT_LABEL), "role": labels.get("role")}
    return agents


def inspect(agent_id, runner):
    data = paseo_json(["inspect", agent_id], runner)
    if not isinstance(data, dict):
        raise PaseoError("paseo inspect: expected a JSON object")
    return data


def pending_permissions(runner):
    """{agent id: [(permission id, tool)]} for every pending permission, from one `paseo permit ls`."""
    rows = paseo_json(["permit", "ls"], runner)
    if not isinstance(rows, list):
        raise PaseoError("paseo permit ls: expected a JSON list")
    perms = {}
    for p in rows:
        if isinstance(p, dict) and p.get("agentId"):
            perms.setdefault(p["agentId"], []).append((str(p.get("id")), str(p.get("name") or "unknown")))
    return {agent_id: sorted(items) for agent_id, items in perms.items()}


def usage_readings(sources, runner):
    """Windows of the available usage rows whose sourceId is in `sources`.

    A row's `summary: true` windows when it has any, else all its windows (opencode-go, which
    carries DeepSeek, marks none as summary).
    """
    rows = paseo_json(["usage"], runner)
    if not isinstance(rows, list):
        raise PaseoError("paseo usage: expected a JSON list")
    picked = [r for r in rows if isinstance(r, dict) and r.get("sourceId") in sources
              and (r.get("report") or {}).get("status") == "available"]
    per_source = {}
    for row in picked:
        per_source[row["sourceId"]] = per_source.get(row["sourceId"], 0) + 1
    readings = []
    for row in picked:
        windows = [w for w in row["report"].get("windows") or [] if isinstance(w, dict)]
        if any(w.get("summary") is True for w in windows):
            windows = [w for w in windows if w.get("summary") is True]
        for w in windows:
            if w.get("usedPct") is None:
                continue
            label = f"{row.get('sourceLabel') or row['sourceId']} {w.get('label') or w.get('id')}"
            if per_source[row["sourceId"]] > 1:
                label += f" ({(row.get('account') or {}).get('label') or row.get('id')})"
            readings.append({"key": f"{row.get('id')}|{w.get('id')}", "label": label,
                             "pct": float(w["usedPct"]), "resetsAt": parse_iso(w.get("resetsAt") or ""),
                             "at": parse_iso(row.get("fetchedAt") or "")})
    return readings


def git_state(path, runner=subprocess.run):
    """HEAD, uncommitted entries, operation in progress, and a fingerprint of all of it."""
    if not path:
        return None
    if not os.path.isdir(path):
        return {"missing": True, "fp": "missing"}
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")

    def git(*args):
        proc = runner(["git", "-C", path, *args], capture_output=True, env=env, timeout=60)
        return proc.returncode, proc.stdout

    try:
        rc, out = git("rev-parse", "--verify", "-q", "HEAD")
        head = out.decode().strip() if rc == 0 else None
        rc, porcelain = git("status", "--porcelain=v1")
        if rc != 0:
            return {"error": "git status failed", "fp": "error"}
        markers = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
        names = ("rebase", "rebase", "merge", "cherry-pick", "revert")
        _rc, out = git("rev-parse", *[a for m in markers for a in ("--git-path", m)])
        op = None
        for name, rel in zip(names, out.decode().splitlines()):
            if os.path.exists(rel if os.path.isabs(rel) else os.path.join(path, rel)):
                op = name
                break
        diff = git("diff", "--no-ext-diff", "--binary", "HEAD")[1] if head else b""
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"error": f"git: {exc}", "fp": "error"}
    dirty = len([line for line in porcelain.splitlines() if line.strip()])
    fp = hashlib.sha1(b"\0".join([(head or "").encode(), porcelain, (op or "").encode(), diff])).hexdigest()[:16]
    return {"head": head, "dirty": dirty, "op": op, "fp": fp}


def git_facts(g):
    if not g:
        return "no worktree"
    if g.get("missing"):
        return "worktree missing"
    if g.get("error"):
        return g["error"]
    text = f"head {(g['head'] or 'none')[:7]}, {g['dirty']} uncommitted"
    return text + (f", {g['op']} in progress" if g["op"] else "")


def script_status(script, name, setup_path, runner):
    """`<script> status --setup <setup>`: one JSON object per line. Raises PaseoError when the
    script can't be run or prints something else."""
    argv = [sys.executable, script, "status", "--setup", setup_path]
    try:
        proc = runner(argv, capture_output=True, text=True, encoding="utf-8", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PaseoError(f"{name} status: {exc}")
    if proc.returncode != 0:
        raise PaseoError(f"{name} status: exit {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:200]}")
    rows = []
    for line in proc.stdout.splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            raise PaseoError(f"{name} status: bad JSON line: {line[:100]}")
    return [row for row in rows if isinstance(row, dict)]


def ci_wait_watches(setup_path, agent_id, runner=subprocess.run):
    """The agent's ci_wait watches (ci_wait works out "dead"). The only place poll reads ci_wait."""
    return [w for w in script_status(CI_WAIT, "ci_wait", setup_path, runner) if w.get("agent") == agent_id]


def suite_runs(setup_path, runner=subprocess.run):
    """Every run_tests run under the setup (run_tests works out a runner that died, and marks its
    wake failed). The only place poll reads run_tests."""
    return script_status(RUN_TESTS, "run_tests", setup_path, runner)


def waiting_on_runs(runs):
    """Agents a test run will still wake."""
    return {r.get("agent") for r in runs or [] if r.get("wake") == "pending"}


def run_findings(runs, agent_id, label, cfg):
    """The agent's test runs that are taking too long, or whose wake failed (unless it has started a
    newer run since)."""
    mine = [r for r in runs or [] if r.get("agent") == agent_id]
    latest = max((r.get("createdAt") or 0 for r in mine), default=0)
    out = []
    for r in mine:
        elapsed = r.get("elapsedSeconds") or 0
        if r.get("wake") == "pending" and r.get("status") not in ("passed", "failed") and elapsed >= cfg["test_run_max"]:
            behind = f", queued behind {r['queuedBehind']}" if r.get("queuedBehind") else ""
            out.append(finding(f"slowrun:{r.get('id')}", r.get("status"),
                               f"{label}: its {r.get('gate')} test run {r.get('id')} has been {r.get('status')} "
                               f"for {human(elapsed)} with no result{behind}"))
        if r.get("wake") != "failed" or (r.get("createdAt") or 0) < latest:
            continue
        out.append(finding(f"tests:{r.get('id')}", "failed",
                           f"{label}: its {r.get('gate')} test run {r.get('id')} ended {r.get('status')}, "
                           f"but the wake never reached it ({r.get('wakeReason')}); result line: "
                           f"{r.get('message') or 'none recorded'}"))
    return out


def ci_watch_kind(watch):
    """live (will wake the agent) | undelivered (CI ended, wake gave up or died) | dead (died before
    CI ended) | finished (woke it)."""
    status = watch.get("status")
    if status in ("starting", "running", "waking"):
        return "live"
    if watch.get("result") and watch.get("delivered") is False:
        return "undelivered"
    if status == "dead" and not watch.get("result"):
        return "dead"
    return "finished"


# ---------------------------------------------------------------- the check

def in_flight(state):
    lanes = state.get("lanes") if isinstance(state.get("lanes"), dict) else {}
    return {n: lane for n, lane in lanes.items()
            if isinstance(lane, dict) and lane.get("status") not in NOT_IN_FLIGHT}


def lane_agents(lane):
    out = []
    for entry in lane.get("agents") or []:
        if isinstance(entry, str):
            entry = {"agentId": entry}
        if isinstance(entry, dict) and entry.get("agentId"):
            out.append(entry)
    return out


def current_agents(lane):
    """The agents whose turn ends the orchestrator is waiting on: the lane's current round, plus
    the scoper while the lane is scoping. Without a lane round, the highest round listed; with no
    rounds at all, every agent."""
    members = lane_agents(lane)
    rnd = lane.get("round")
    if rnd is None:
        rounds = [a["round"] for a in members if isinstance(a.get("round"), int)]
        if not rounds:
            return members
        rnd = max(rounds)
    scoping = lane.get("status") == "scoping"
    return [a for a in members if a.get("round") == rnd or (scoping and a.get("role") == "scoper")]


def lane_sort(n):
    return (0, int(n)) if str(n).isdigit() else (1, str(n))


def gather(state, cfg, setup_path, runner):
    """Everything one pass needs from Paseo, ci_wait and git. A failed source is None and its checks skip."""
    snap = {"errors": [], "git": {}, "ciWatches": [], "testRuns": []}
    # Test runs before agents: a wake delivered between the two reads would otherwise pair an
    # old idle agent with a run that no longer says it's waiting.
    try:
        snap["testRuns"] = suite_runs(setup_path, runner)
    except PaseoError as exc:
        snap["testRuns"] = None
        snap["errors"].append(str(exc))
    for key, read in (("agents", list_agents), ("perms", pending_permissions),
                      ("usage", lambda r: usage_readings(cfg["usage_sources"], r))):
        try:
            snap[key] = read(runner)
        except PaseoError as exc:
            snap[key] = None
            snap["errors"].append(str(exc))
    for n, lane in in_flight(state).items():
        snap["git"][n] = git_state(lane.get("worktree"), runner)
    if state.get("mergerId"):
        try:
            snap["ciWatches"] = ci_wait_watches(setup_path, state["mergerId"], runner)
        except PaseoError as exc:
            snap["ciWatches"] = None
            snap["errors"].append(str(exc))
    return snap


def nothing_to_watch(state, agents):
    """No lane in flight, and the wave is merged or the merger is absent or archived."""
    if in_flight(state):
        return False
    merger = state.get("mergerId")
    if not merger or state.get("waveMerged") is True:
        return True
    if agents is None:
        return False
    info = agents.get(merger)
    return info is not None and info["archived"]


def finding(key, fp, text):
    return {"key": key, "fp": str(fp), "text": text}


def evaluate(state, snap, memory, cfg, now, state_mtime):
    """Pure: (findings, new memory) for one pass. No I/O, no sleeping."""
    memory = json.loads(json.dumps(memory or {}))
    for part in ("lanes", "activity", "perms", "usage", "reported"):
        memory.setdefault(part, {})
    findings = []
    agents = snap.get("agents")
    lanes = in_flight(state)
    runs = snap.get("testRuns")
    # Test runs unreadable count as nobody waiting: a supervisor errs towards reporting.
    waiting = waiting_on_runs(runs)
    if snap.get("perms") is not None:
        memory["perms"] = {k: v for k, v in memory["perms"].items() if snap["perms"].get(k)}

    if agents is not None:
        findings += merger_findings(state, snap, memory, cfg, now, lanes)

    for n in sorted(lanes, key=lane_sort):
        lane = lanes[n]
        lane_fp = digest(lane)
        old = memory["lanes"].get(n)
        # A change is dated by the state file's mtime, not by the pass that saw it: an agent
        # that errors between the write and this pass is still newer than the change.
        changed_at = old["changedAt"] if old and old["fp"] == lane_fp else state_mtime
        memory["lanes"][n] = {"fp": lane_fp, "changedAt": changed_at}
        if agents is None:
            continue
        g = snap["git"].get(n)
        facts = git_facts(g)
        current = {a["agentId"] for a in current_agents(lane)}
        seen = []
        statuses = []
        for a in lane_agents(lane):
            agent_id = a["agentId"]
            label = f"#{n} {a.get('role') or 'agent'} r{a.get('round', '?')} ({short(agent_id)})"
            info = agents.get(agent_id)
            if info is None:
                if agent_id in current:
                    findings.append(finding(f"agent:{agent_id}", "missing", f"{label}: not found in Paseo"))
                continue
            seen.append([agent_id, info["status"], info["updatedAt"], info["archived"]])
            if info["archived"]:
                continue
            permission(findings, snap, memory, agent_id, label, now)
            if agent_id not in current:
                continue
            findings += run_findings(runs, agent_id, label, cfg)
            upd = info["updatedAt"]
            statuses.append(f"{label} {info['status']}, updated {human(now - (upd or now))} ago")
            if info["status"] == "error":
                # At once, and once per error whatever the lane's last change: a lead that errors on its
                # first turn does so before the orchestrator writes its lane entry.
                at = upd if upd is not None else now
                findings.append(finding(f"agent:{agent_id}", f"error@{upd}",
                                        f"{label}: errored since {hhmm(at)} ({human(now - at)}); {facts}"))
            # Once per status between lane changes: a turn the orchestrator didn't prompt (Aaron
            # chatting, a question from the merger) is reported at most once; a later real hand-off
            # that never arrived is left to the stall check.
            elif (info["status"] in STOPPED and agent_id not in waiting and upd is not None
                  and upd > changed_at and now - upd >= cfg["notice_grace"]):
                findings.append(finding(f"agent:{agent_id}", f"{info['status']}@{changed_at}",
                                        f"{label}: {info['status']} since {hhmm(upd)} ({human(now - upd)}), "
                                        f"lane state unchanged since; {facts}"))
        activity = digest([lane_fp, seen, g and g["fp"]])
        old = memory["activity"].get(n)
        since = old["since"] if old and old["fp"] == activity else now
        memory["activity"][n] = {"fp": activity, "since": since}
        quiet = now - since
        if quiet >= cfg["stall_after"] and not current & waiting:
            who = "; ".join(statuses) or "no current agent"
            findings.append(finding(f"stall:{n}", activity,
                                    f"#{n} ({lane.get('status') or '?'}): possible stall, nothing changed for "
                                    f"{human(quiet)}: {who}; {facts}"))
    for n in list(memory["lanes"]):
        if n not in lanes:
            memory["lanes"].pop(n)
            memory["activity"].pop(n, None)

    if snap.get("usage") is not None:
        findings += usage_findings(snap["usage"], memory, cfg, now)
    return findings, memory


def permission(findings, snap, memory, agent_id, label, now):
    """Report a permission request pending on the agent at once, with how long it's waited (dated in memory)."""
    if snap.get("perms") is None:
        return
    perms = snap["perms"].get(agent_id)
    if not perms:
        return
    fp = ",".join(p[0] for p in perms)
    old = memory["perms"].get(agent_id)
    since = old["since"] if old and old["fp"] == fp else now
    memory["perms"][agent_id] = {"fp": fp, "since": since}
    tools = ", ".join(sorted({p[1] for p in perms}))
    findings.append(finding(f"perm:{agent_id}", fp,
                            f"{label}: needs permission: {tools} (pending {human(now - since)})"))


def ci_wait_findings(watches, label):
    """A merger's ci_wait watch that won't wake it: died before CI ended, or CI ended and the wake was
    never delivered. Skipped when a newer watch exists for the same PR and SHA (it was restarted)."""
    out = []
    newest = {}
    for w in watches:
        key = (w.get("pr"), w.get("sha"))
        newest[key] = max(newest.get(key, ""), w.get("createdAt") or "")
    for w in watches:
        kind = ci_watch_kind(w)
        if kind not in ("dead", "undelivered") or (w.get("createdAt") or "") < newest[(w.get("pr"), w.get("sha"))]:
            continue
        what = (f"CI ended but the wake never reached the {label}: {w.get('message')}" if kind == "undelivered"
                else f"its watcher died before CI ended, so nothing will wake the {label} for it")
        out.append(finding(f"ciwait:{w.get('id')}", kind,
                           f"ci_wait PR #{w.get('pr')} {w.get('sha')} ({w.get('status')}): {what}"))
    return out


def merger_findings(state, snap, memory, cfg, now, lanes):
    """The merger and the agents it spawned (merge reviewers): the orchestrator hears none of their turns."""
    agents = snap["agents"]
    merger = state.get("mergerId")
    if not merger:
        return []
    out = []
    label = f"merger ({short(merger)})"
    info = agents.get(merger)
    if info is None:
        return [finding(f"agent:{merger}", "missing", f"{label}: not found in Paseo")]
    if info["archived"]:
        return []
    upd = info["updatedAt"] or now
    if info["status"] == "error":
        out.append(finding(f"agent:{merger}", f"error@{upd}", f"{label}: errored at {hhmm(upd)}"))
    permission(out, snap, memory, merger, label, now)
    quiet = now - upd
    if info["status"] in RUNNING and quiet >= cfg["stall_after"]:
        out.append(finding("stall:merger", f"running@{upd}",
                           f"{label}: possible stall: running, no Paseo update for {human(quiet)}"))
    watches = snap["ciWatches"]
    out += ci_wait_findings(watches or [], label)
    runs = snap.get("testRuns")
    out += run_findings(runs, merger, label, cfg)
    # ci_wait or run_tests unreadable counts as nothing live: a supervisor errs towards a possible-stall report.
    ci_live = any(ci_watch_kind(w) == "live" for w in watches or [])
    if (info["status"] in STOPPED and not lanes and state.get("waveMerged") is not True
            and not ci_live and merger not in waiting_on_runs(runs) and quiet >= cfg["stall_after"]):
        out.append(finding("stall:merger", f"idle@{upd}",
                           f"{label}: possible stall: idle {human(quiet)}, no lane in flight "
                           "and no ci_wait watch or test run to wake it"))
    children = sorted((cid, c) for cid, c in agents.items() if c.get("parent") == merger and not c["archived"])
    for cid, child in children:
        clabel = f"merger's {child.get('role') or 'agent'} ({short(cid)})"
        permission(out, snap, memory, cid, clabel, now)
        cupd = child["updatedAt"] or now
        if child["status"] in RUNNING and now - cupd >= cfg["stall_after"]:
            out.append(finding(f"stall:{cid}", f"running@{cupd}",
                               f"{clabel}: possible stall: running, no Paseo update for {human(now - cupd)}"))
        elif child["status"] == "error":
            # At once, whatever the merger did since: nobody gets its finish notice.
            out.append(finding(f"agent:{cid}", f"error@{cupd}",
                               f"{clabel}: errored since {hhmm(cupd)} ({human(now - cupd)})"))
        elif (child["status"] in STOPPED and info["status"] in STOPPED and upd < cupd
              and now - cupd >= cfg["notice_grace"]):
            out.append(finding(f"agent:{cid}", f"{child['status']}@{cupd}",
                               f"{clabel}: {child['status']} since {hhmm(cupd)} ({human(now - cupd)}), "
                               "and the merger hasn't run since"))
    return out


def usage_findings(readings, memory, cfg, now):
    out = []
    threshold = cfg["usage_threshold"]
    lookahead = max(cfg["usage_lookahead"], cfg["interval"])
    for r in readings:
        at = r["at"] or now
        history = [h for h in memory["usage"].get(r["key"], []) if h[2] == r["resetsAt"]]
        if not history or history[-1][0] != at:
            history.append([at, r["pct"], r["resetsAt"]])
        history = [h for h in history if at - h[0] <= USAGE_HISTORY] or history[-1:]
        memory["usage"][r["key"]] = history
        resets = f"resets {hhmm(r['resetsAt'], now)}" if r["resetsAt"] else "reset time unknown"
        if r["pct"] >= threshold:
            out.append(finding(f"usage:{r['key']}", f"over@{r['resetsAt']}",
                               f"usage {r['label']}: {r['pct']:g}% (threshold {threshold:g}%), {resets}"))
            continue
        first, last = history[0], history[-1]
        span = last[0] - first[0]
        if span < MIN_RATE_SPAN or last[1] <= first[1]:
            continue
        rate = (last[1] - first[1]) / span
        crossing = last[0] + (threshold - last[1]) / rate
        if crossing <= now + lookahead and (r["resetsAt"] is None or crossing < r["resetsAt"]):
            out.append(finding(f"usage:{r['key']}", f"projected@{r['resetsAt']}",
                               f"usage {r['label']}: {r['pct']:g}%, rising ~{rate * 600:.0f} points per 10m, "
                               f"projected to cross {threshold:g}% around {hhmm(crossing)}; {resets}"))
    return out


def compose(state, findings):
    head = (f"poll.py: {len(findings)} new finding{'s' if len(findings) != 1 else ''}"
            f" (wave {state.get('wave') or '?'}). Facts only; an agent's own message may already have covered some.")
    return "\n".join([head] + [f"- {f['text']}" for f in findings])


# ---------------------------------------------------------------- one pass

def read_state(path):
    """(state, mtime, problem): problem is 'gone', an error string, or None."""
    try:
        mtime = os.stat(path).st_mtime
        state = read_json(path)
    except FileNotFoundError:
        return None, None, "gone"
    except (OSError, ValueError) as exc:
        return None, None, f"unreadable state file: {exc}"
    if not isinstance(state, dict):
        return None, None, "state file isn't a JSON object"
    return state, mtime, None


def orchestrator_problem(orch, runner):
    """Why the orchestrator mustn't be messaged ('archived', 'not found'), None if fine.

    Raises PaseoError when the check itself can't run.
    """
    try:
        data = inspect(orch, runner)
    except PaseoError as exc:
        if exc.not_found:
            return f"orchestrator {short(orch)} not found in Paseo"
        raise
    return f"orchestrator {short(orch)} is archived" if data.get("Archived") else None


def safe_send(rec, message, runner, log):
    """(sent, stop reason). Re-checks owner and archive state right before sending."""
    orch = rec["orchestrator"]
    state, _mtime, problem = read_state(rec["statePath"])
    if problem == "gone":
        return False, "state file is gone"
    if problem:
        log(f"not sending: {problem}")
        return False, None
    if state.get("owner") != orch:
        return False, f"state owner is now {state.get('owner')!r}, not {orch}"
    try:
        problem = orchestrator_problem(orch, runner)
    except PaseoError as exc:
        log(f"not sending: can't check the orchestrator: {exc}")
        return False, None
    if problem:
        return False, problem
    try:
        run_paseo(["send", orch, "--behavior", "queue", "--no-wait", "--prompt", message], runner)
    except PaseoError as exc:
        log(f"send failed, retrying next pass: {exc}")
        return False, None
    log(f"sent to {short(orch)}: {message}")
    return True, None


def one_pass(rec, runner, now, log, send=True):
    """Run one pass and update rec (memory, lastPassAt). Returns (stop reason, message)."""
    orch = rec["orchestrator"]
    state, mtime, problem = read_state(rec["statePath"])
    if problem == "gone":
        return "state file is gone", None
    if problem:
        log(f"skipping pass: {problem}")
        return None, None
    if state.get("owner") != orch:
        return f"state owner is now {state.get('owner')!r}, not {orch}", None
    cfg = rec["config"]
    started = rec.get("startedAt")
    if send and started is not None and now - started >= cfg["max_lifetime"]:
        message = (f"poll.py: stopping after its maximum lifetime ({human(cfg['max_lifetime'])}). "
                   f"If the wave is still running, start it again.")
        sent, reason = safe_send(rec, message, runner, log)
        if sent or reason:
            return reason or "maximum lifetime reached", message
        tries = rec["lifetimeNoteTries"] = rec.get("lifetimeNoteTries", 0) + 1
        if tries >= LIFETIME_NOTE_TRIES:
            return f"maximum lifetime reached; the note wasn't delivered in {tries} tries", message
        return None, message
    snap = gather(state, cfg, rec["setupPath"], runner)
    for error in snap["errors"]:
        log(f"check failed: {error}")
    agents = snap["agents"]
    if agents is not None:
        info = agents.get(orch)
        if info is None:
            return f"orchestrator {short(orch)} not found in Paseo", None
        if info["archived"]:
            return f"orchestrator {short(orch)} is archived", None
    if nothing_to_watch(state, agents):
        return "nothing left to watch: no lane in flight and no unarchived merger", None
    memory = rec.get("memory") or {}
    findings, memory = evaluate(state, snap, memory, cfg, now, mtime)
    rec["memory"] = memory
    rec["lastPassAt"] = now
    if send:
        log_usage(rec, snap.get("usage"))
    reported = memory["reported"]
    new = [f for f in findings if reported.get(f["key"]) != f["fp"]]
    if not new:
        return None, None
    message = compose(state, new)
    if not send:
        return None, message
    sent, reason = safe_send(rec, message, runner, log)
    if sent:
        for f in new:
            reported[f["key"]] = f["fp"]
        rec["lastSentAt"] = now
    return reason, message


def log_usage(rec, readings):
    """Append readings not logged yet to <slug>.usage.jsonl (D2: usage on disk for later analysis)."""
    if not readings:
        return
    logged = rec.setdefault("usageLogged", {})
    lines = []
    for r in readings:
        if r["at"] is not None and logged.get(r["key"]) != r["at"]:
            logged[r["key"]] = r["at"]
            lines.append(json.dumps({"at": iso(r["at"]), "window": r["label"], "usedPct": r["pct"],
                                     "resetsAt": iso(r["resetsAt"]) if r["resetsAt"] else None}))
    if lines:
        with open(rec["usageLog"], "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


# ---------------------------------------------------------------- the watcher

def paths_for(setup, state_path):
    directory = os.path.join(os.path.dirname(os.path.abspath(setup)), "poll")
    real = os.path.realpath(state_path)
    name = os.path.splitext(os.path.basename(real))[0] or "state"
    base = os.path.join(directory, f"{name}-{hashlib.sha1(real.encode()).hexdigest()[:8]}")
    return {"dir": directory, "record": base + ".json", "log": base + ".log", "lock": base + ".lock",
            "usageLog": base + ".usage.jsonl"}


def try_lock(path):
    """An fd holding the exclusive lock, or None if another process holds it."""
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        os.close(fd)
        if exc.errno in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
            return None
        raise
    return fd


def lock_held(path):
    if not os.path.exists(path):
        return False
    fd = try_lock(path)
    if fd is None:
        return True
    os.close(fd)
    return False


def run_watch(record_path, lock_fd, runner=subprocess.run, clock=time.time, sleep=time.sleep,
              foreground=False):
    """The watcher loop. Holds lock_fd (the per-state-file lock) until it returns."""
    rec = read_json(record_path)
    log_fh = open(rec["log"], "a", encoding="utf-8")

    def log(line):
        stamped = f"{iso(clock())} {line}"
        log_fh.write(stamped + "\n")
        log_fh.flush()
        if foreground:
            print(stamped, file=sys.stderr)

    def save():
        write_json(record_path, rec)

    def on_term(signum, frame):
        raise Stopped()

    previous = signal.signal(signal.SIGTERM, on_term)
    try:
        rec.update(status="running", pid=os.getpid(), startedAt=rec.get("startedAt") or clock())
        save()
        log(f"watching {rec['statePath']} for orchestrator {rec['orchestrator']}, every {rec['config']['interval']}s")
        reason = None
        while reason is None:
            try:
                reason, _message = one_pass(rec, runner, clock(), log)
            except Stopped:
                raise
            except Exception as exc:  # one bad pass mustn't kill the watcher; it's logged
                log(f"pass crashed: {type(exc).__name__}: {exc}\n{traceback.format_exc().rstrip()}")
            save()
            if reason is None:
                sleep(rec["config"]["interval"])
    except Stopped:
        reason = "stopped by SIGTERM"
    finally:
        signal.signal(signal.SIGTERM, previous)
    rec.update(status="stopped", stopReason=reason, stoppedAt=clock())
    save()
    log(f"stopped: {reason}")
    log_fh.close()
    os.close(lock_fd)
    return 0


# ---------------------------------------------------------------- commands

def load_setup(path):
    try:
        data = read_json(path)
    except (OSError, ValueError) as exc:
        raise Refuse(f"can't read setup file {path}: {exc}")
    if not isinstance(data, dict):
        raise Refuse(f"setup file {path} isn't a JSON object")
    return data


def resolve_config(a, setup):
    """Defaults, then the setup file's "poll" object, then flags."""
    section = setup.get("poll") if isinstance(setup.get("poll"), dict) else {}
    cfg = {}
    for key, default in DEFAULTS.items():
        flag = getattr(a, key, None)
        value = flag if flag is not None else section.get(SETUP_KEYS[key], default)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            raise Refuse(f"{key.replace('_', '-')} must be a positive number, got {value!r}")
        cfg[key] = value
    sources = a.usage_source or section.get("usageSources") or model_sources(setup)
    if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
        raise Refuse(f"usageSources must be a list of sourceIds, got {sources!r}")
    cfg["usage_sources"] = sources
    return cfg


def model_sources(setup):
    """The usage sources of every model in models.json not marked `available: false`."""
    path = os.path.join(setup.get("skillDir") or SKILL_DIR, "models", "models.json")
    try:
        models = read_json(path)["models"].values()
        return sorted({usage_source(m["provider"]) for m in models if m.get("available") is not False})
    except (OSError, ValueError, LookupError, TypeError, AttributeError) as exc:
        raise Refuse(f"can't read usage sources from models file {path}: {type(exc).__name__}: {exc}")


def usage_source(provider):
    """The usage sourceId a provider string bills to: `pi/<route>/<model>` -> route, else the harness."""
    parts = provider.split("/")
    return parts[1] if parts[0] == "pi" and len(parts) >= 3 else parts[0]


def resolve_paths(a):
    setup = os.path.abspath(a.setup)
    state = os.path.abspath(a.state or os.path.join(os.path.dirname(setup), "wave-state.json"))
    return setup, state


def cmd_start(a, runner=subprocess.run, spawn=subprocess.Popen, clock=time.time, sleep=time.sleep):
    setup_path, state_path = resolve_paths(a)
    cfg = resolve_config(a, load_setup(setup_path))
    orch = (a.orchestrator or os.environ.get("PASEO_AGENT_ID") or "").strip()
    if not orch:
        raise Refuse("no orchestrator: pass --orchestrator or run inside a Paseo agent ($PASEO_AGENT_ID)")
    state, _mtime, problem = read_state(state_path)
    if problem:
        raise Refuse(f"state file {state_path}: {'not found' if problem == 'gone' else problem}")
    if state.get("owner") != orch:
        raise Refuse(f"{orch} isn't the state's owner ({state.get('owner')!r}); set owner first")
    try:
        problem = orchestrator_problem(orch, runner)
    except PaseoError as exc:
        raise Refuse(f"can't check the orchestrator in Paseo: {exc}")
    if problem:
        raise Refuse(problem)
    p = paths_for(setup_path, state_path)
    os.makedirs(p["dir"], exist_ok=True)
    try:
        old = read_json(p["record"])
    except (OSError, ValueError):
        old = {}
    fd = try_lock(p["lock"])
    if fd is None:
        if old.get("orchestrator") == orch:
            print(f"poll already running: pid={old.get('pid')} log={p['log']}")
            return 0
        if not stop_watcher(p, old, clock, sleep):
            print(f"poll: couldn't stop the stale watcher (pid {old.get('pid')})", file=sys.stderr)
            return 8
        fd = try_lock(p["lock"])
        if fd is None:
            print("poll: another watcher took the lock", file=sys.stderr)
            return 8
    memory = old.get("memory") if old.get("orchestrator") == orch else None
    rec = {"orchestrator": orch, "statePath": state_path, "setupPath": setup_path, "config": cfg,
           "status": "starting", "pid": None, "createdAt": clock(), "memory": memory or {},
           "log": p["log"], "usageLog": p["usageLog"], "usageLogged": old.get("usageLogged") or {}}
    write_json(p["record"], rec)
    if a.foreground:
        return run_watch(p["record"], fd, runner=runner, clock=clock, sleep=sleep, foreground=True)
    try:
        with open(p["log"], "a", encoding="utf-8") as log_fh:
            child = spawn([sys.executable, os.path.abspath(__file__), "_watch", p["record"], str(fd)],
                          stdin=subprocess.DEVNULL, stdout=log_fh, stderr=log_fh, pass_fds=(fd,),
                          start_new_session=True, cwd=p["dir"])
    except OSError as exc:
        write_json(p["record"], dict(rec, status="stopped", stopReason=f"couldn't start: {exc}"))
        print(f"poll: couldn't start the watcher: {exc}", file=sys.stderr)
        return 8
    finally:
        os.close(fd)  # the child holds the lock through its own copy of the fd
    print(f"poll started: pid={child.pid} log={p['log']}")
    return 0


def stop_watcher(p, rec, clock=time.time, sleep=time.sleep):
    """SIGTERM the watcher holding the lock and wait for it to let go. True once the lock is free."""
    pid = rec.get("pid")
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = clock() + STOP_WAIT
    while lock_held(p["lock"]):
        if clock() >= deadline:
            return False
        sleep(0.2)
    return True


def cmd_once(a, runner=subprocess.run, clock=time.time):
    setup_path, state_path = resolve_paths(a)
    cfg = resolve_config(a, load_setup(setup_path))
    state, _mtime, problem = read_state(state_path)
    if problem:
        raise Refuse(f"state file {state_path}: {'not found' if problem == 'gone' else problem}")
    orch = (a.orchestrator or os.environ.get("PASEO_AGENT_ID") or state.get("owner") or "").strip()
    p = paths_for(setup_path, state_path)
    try:
        old = read_json(p["record"])
    except (OSError, ValueError):
        old = {}
    memory = old.get("memory") if old.get("orchestrator") == orch else {}
    rec = {"orchestrator": orch, "statePath": state_path, "setupPath": setup_path, "config": cfg,
           "memory": memory or {}}
    reason, message = one_pass(rec, runner, clock(), lambda line: print(line, file=sys.stderr), send=False)
    if reason:
        print(f"poll: would stop: {reason}")
        return 4
    if message:
        print(message)
        return 3
    print("poll: nothing to report")
    return 0


def cmd_status(a):
    setup_path, state_path = resolve_paths(a)
    p = paths_for(setup_path, state_path)
    try:
        rec = read_json(p["record"])
    except (OSError, ValueError):
        print(json.dumps({"running": False, "state": state_path}))
        return 0
    out = {"running": lock_held(p["lock"]), "state": rec.get("statePath"), "pid": rec.get("pid"),
           "orchestrator": rec.get("orchestrator"), "status": rec.get("status"),
           "stopReason": rec.get("stopReason"), "reported": len((rec.get("memory") or {}).get("reported") or {}),
           "log": rec.get("log")}
    for key in ("startedAt", "lastPassAt", "lastSentAt", "stoppedAt"):
        if rec.get(key) is not None:
            out[key] = iso(rec[key])
    print(json.dumps({k: v for k, v in out.items() if v is not None}, sort_keys=True))
    return 0


def cmd_stop(a, clock=time.time, sleep=time.sleep):
    setup_path, state_path = resolve_paths(a)
    p = paths_for(setup_path, state_path)
    if not lock_held(p["lock"]):
        print("poll not running")
        return 0
    try:
        rec = read_json(p["record"])
    except (OSError, ValueError):
        rec = {}
    if stop_watcher(p, rec, clock, sleep):
        print("poll stopped")
        return 0
    print(f"poll: the watcher (pid {rec.get('pid')}) didn't exit within {STOP_WAIT}s", file=sys.stderr)
    return 5


def build_parser():
    ap = argparse.ArgumentParser(description="Watch a wave; wake the orchestrator only when needed.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, options):
        p.add_argument("--setup", required=True, help="setup file; watcher files go under poll/ next to it")
        p.add_argument("--state", help="wave state file (default: wave-state.json next to the setup file)")
        if options:
            p.add_argument("--orchestrator", help="agent to wake (default: $PASEO_AGENT_ID)")
            for key in DEFAULTS:
                p.add_argument(f"--{key.replace('_', '-')}", type=float, metavar="N")
            p.add_argument("--usage-source", action="append", metavar="ID",
                           help="usage sourceId (repeatable; default: every available model's in models.json)")

    s = sub.add_parser("start", help="start the detached watcher")
    common(s, True)
    s.add_argument("--foreground", action="store_true", help="run the watcher in this process")
    s.set_defaults(fn=cmd_start)
    o = sub.add_parser("once", help="one pass: print what would be sent, send nothing")
    common(o, True)
    o.set_defaults(fn=cmd_once)
    t = sub.add_parser("status", help="print the watcher's state as JSON")
    common(t, False)
    t.set_defaults(fn=cmd_status)
    k = sub.add_parser("stop", help="stop the watcher")
    common(k, False)
    k.set_defaults(fn=cmd_stop)
    w = sub.add_parser("_watch", help=argparse.SUPPRESS)  # the detached child
    w.add_argument("record")
    w.add_argument("lock_fd", type=int)
    w.set_defaults(fn=lambda a: run_watch(a.record, a.lock_fd))
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except Refuse as exc:
        print(f"poll: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"poll: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover  (runs only as a script; DetachedEndToEnd covers it)
    sys.exit(main())
