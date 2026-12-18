#!/usr/bin/env python3
"""Run a project's tests in the background and wake the agent that asked when they end.

The agent starts a run and ends its turn. The suite runs detached, however
long it takes, and when it ends the runner sends the agent one queued Paseo
message pointing at the result. Nothing waits inside a turn, so no harness's
tool-call limit matters (v2-planning.md, "gate.py is now run_tests.py").

Usage:
  run_tests.py start    --setup <setup.json> --lane <N> --gate fast|slow
                        [--worktree <path>] [--agent <ID> | --no-wake]
  run_tests.py status   (--id <run-id> | --setup <setup.json>)
  run_tests.py stop     --id <run-id>
  run_tests.py teardown --setup <setup.json> --lane <N> [--worktree <path>]
                        [--max-seconds 540]

start     Runs `gates.fast` or `gates.slow` from the setup file with /bin/sh,
          from the worktree root (default: the git top level of the current
          directory), fully detached: new session, stdin from /dev/null,
          stdout and stderr to a new log. Prints {"id", "status", "log"} once
          the runner is up. The command sees PASEO_ORCH_LANE and
          PASEO_ORCH_TEST_RUN in its environment. The agent to wake is
          --agent, else $PASEO_AGENT_ID; start refuses without one unless
          --no-wake.
status    With --id: one JSON object: id, status (starting, queued, running,
          passed or failed), gate, lane, agent, wake, createdAt (epoch),
          head and dirty (the worktree's commit when the run started, and
          whether it had uncommitted or untracked changes then; only in a
          git worktree), wakeReason and message (the wake line) when there
          are any,
          exitCode, counts ({passed, failed, skipped}, only when a pytest,
          cargo test, vitest or jest summary line is in the log),
          elapsedSeconds, reason (when there is one), tail (the log's last
          lines, on failure only) and log. A queued run also shows
          queuedBehind: the run holding the slow lock. With --setup: every
          run under that setup, one JSON object per line, without counts or
          tail (poll.py reads this).
stop      Stops a queued or running run: SIGTERM to the runner, which passes
          it to the command's process group (the command runs in its own
          session) and SIGKILLs that group after 10 seconds. The runner then
          records the end and wakes the agent. Prints the run's status; it
          ends failed. Only a runner that hasn't finished 5 seconds after
          that is killed itself, with its command.
teardown  Runs `gates.cleanupEvidence`, then `gates.teardown`, then
          `gates.cleanupEvidence` again (each one only if set), from the
          worktree root, and prints each step's exit code and last output
          lines, plus the path of a new log holding all of their output. It
          runs in the caller's tool call, so it's capped at 590 seconds.

The wake: when the run ends (passed, failed or stopped) the runner sends one
line, `paseo send <agent> --behavior queue --no-wait`, without
PASEO_AGENT_ID (it would make the message look self-sent):
  run_tests.py: lane 12 slow gate passed (exit 0; 412 passed, 3 skipped; 14m 3s).
  Result: python3 <this script> status --id <run-id>
Before every attempt it inspects the agent, and never messages one that's
archived (a message would revive it) or gone. A failed send is retried after
5s, 20s and 60s, then every 5 minutes for an hour; one that timed out but got
through is retried too, so the agent can get the line twice (roles ignore a
duplicate: roles/common.md). `wake` in the run's state:
  off        --no-wake, or the runner never started: nobody is waiting
  pending    the run hasn't ended, or the runner is still trying to wake
  delivered  the agent got the message
  skipped    the agent was archived or gone, so it wasn't messaged
  failed     every attempt failed, or the runner died first; the agent is
             still waiting (poll.py reports this)

Files:
- Per run, under <directory of the setup file>/run_tests/: <id>.json, the
  run's state (command, worktree, agent, runner pid, start and end times,
  exit code, wake), written atomically and read back; and <id>.log. Every
  run gets a new log, created exclusively and never reused (a reused log
  nearly produced a false green in cobrowser).
- Host-wide, under <home>/.cache/paseo-orchestration/run_tests/ (home from
  the password database, never from $HOME or $XDG_CACHE_HOME, so every
  harness and environment on the host shares them): slow.lock, the
  slow-gate lock shared by every repo and lane this user runs on this host;
  and runs/<id>, a link to each run's state file, so `status` needs only the
  ID.

Slow-gate lock: slow gates take turns host-wide unless gates.parallelSlow is
true; fast gates never wait. The lock is an flock that the runner takes and
passes to the gate command, so it lasts as long as the suite (and anything
the suite leaves running with it), and the kernel frees it when they're all
gone: a dead holder never blocks the queue. A run waiting for it is
`queued`, which counts as running.

A run whose runner is gone without recording an exit code (killed, host
restarted) reports failed with a reason, never running forever, and its
command, if still running, is killed then. A run still `starting` within
its first 20 seconds is left alone: its runner may not have taken its lock
yet. Liveness is an flock the runner
holds on its log until it has finished waking the agent, not a PID check,
so PID reuse can't fake it.

Exit codes:
  start           0 started | 2 bad input or setup |
                  3 couldn't create the run, or its runner didn't start
  status --id,    0 passed | 1 failed | 75 starting, queued or running |
  stop            2 bad input or unknown run
  status --setup  0 listed (unreadable run files are skipped, with a note
                  on stderr) | 2 bad input
  teardown        0 every step exited 0 | 1 a step failed or timed out |
                  2 bad input or setup
"""
import argparse
import fcntl
import json
import os
import pwd
import re
import secrets
import signal
import subprocess
import sys
import time

FINAL = ("passed", "failed")
EXIT = {"passed": 0, "failed": 1}
STILL_RUNNING = 75
TEARDOWN_CAP = 590        # seconds; teardown runs in the caller's tool call (Claude stops one at 600)
DEFAULT_TEARDOWN = 540
HANDSHAKE_SECONDS = 15.0
HANDSHAKE_POLL = 0.05
STOP_GRACE_SECONDS = 10.0
STOP_EXTRA_SECONDS = 5.0  # how long past the grace period `stop` waits for the runner itself
TAIL_LINES = 15
TEARDOWN_TAIL_LINES = 20
SCAN_BYTES = 256 * 1024   # how much of the log's end to search for summaries
RUN_DIR = "run_tests"      # under the setup file's directory
WAKE_RETRY_DELAYS = (5, 20, 60)
WAKE_RETRY_EVERY = 300
WAKE_GIVE_UP = 3600       # seconds of retrying before the wake counts as failed
PASEO_TIMEOUT = 60

RUN_ID_RE = re.compile(r"^[1-9][0-9]*-(fast|slow)-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6}$")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
# Summary lines whose counts we trust. Anything else: no counts.
CARGO_RE = re.compile(r"^test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored")
JEST_RE = re.compile(r"^Tests:\s+(.*\d+ total)$")
VITEST_RE = re.compile(r"^Tests\s+(\d+ \w+(?: \| \d+ \w+)*)\s+\(\d+\)$")
PYTEST_RE = re.compile(r"^=*\s*(\d+ \w+(?:, \d+ \w+)*) in [\d.]+s\b")
ITEM_RE = re.compile(r"(\d+) (\w+)")
BUCKETS = {"passed": "passed", "xpassed": "passed",
           "failed": "failed", "error": "failed", "errors": "failed",
           "skipped": "skipped", "ignored": "skipped", "xfailed": "skipped",
           "todo": "skipped"}


class Fail(Exception):
    """Bad input or a failed write; main() prints it and exits with .code."""

    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


class Stopped(Exception):
    """SIGTERM arrived before the gate command started."""


# ------------------------------------------------------------------ files

def host_dir():
    """Fixed per user, never from env vars: every harness on the host shares one lock."""
    home = pwd.getpwuid(os.getuid()).pw_dir
    return os.path.join(home, ".cache", "paseo-orchestration", "run_tests")


def index_path(rid):
    return os.path.join(host_dir(), "runs", rid)


def now():
    return time.time()


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write_state(path, state):
    """Atomic replace, then read back and compare."""
    text = json.dumps(state, indent=1, sort_keys=True) + "\n"
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        back = read_text(path)
    except OSError as e:
        raise Fail(f"can't write run state {path}: {e}", 3)
    if back != text:
        raise Fail(f"run state {path} didn't read back as written", 3)


def read_state(path):
    try:
        return json.loads(read_text(path))
    except (OSError, ValueError) as e:
        raise Fail(f"can't read run state {path}: {e}")


def load_gates(setup_path):
    try:
        setup = json.loads(read_text(setup_path))
    except OSError as e:
        raise Fail(f"can't read setup file {setup_path}: {e.strerror}")
    except ValueError as e:
        raise Fail(f"setup file {setup_path} isn't valid JSON: {e}")
    gates = setup.get("gates") if isinstance(setup, dict) else None
    if not isinstance(gates, dict):
        raise Fail(f"setup file {setup_path} has no `gates` object")
    return gates


def resolve_worktree(path):
    if path:
        if not os.path.isdir(path):
            raise Fail(f"worktree {path} isn't a directory")
        return os.path.abspath(path)
    try:
        p = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True)
    except OSError as e:
        raise Fail(f"can't run git to find the worktree: {e}")
    if p.returncode != 0:
        raise Fail("not inside a git worktree; pass --worktree")
    return p.stdout.strip()


def worktree_head(worktree):
    """(commit, dirty) of the worktree as a run starts, or (None, None) outside git.
    dirty means uncommitted or untracked changes: the run didn't test exactly that commit."""
    try:
        head = subprocess.run(["git", "-C", worktree, "rev-parse", "--verify", "-q", "HEAD"],
                              capture_output=True, text=True)
        status = subprocess.run(["git", "-C", worktree, "status", "--porcelain"],
                                capture_output=True, text=True)
    except OSError:
        return None, None
    if head.returncode != 0 or status.returncode != 0:
        return None, None
    return head.stdout.strip(), bool(status.stdout.strip())


def new_log(path):
    """Create a log that didn't exist before: a reused log can fake a green."""
    try:
        return os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o644)
    except OSError as e:
        raise Fail(f"can't create a new log {path}: {e}", 3)


def new_id(lane, kind):
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    return f"{lane}-{kind}-{stamp}-{secrets.token_hex(3)}"


def read_end(path, nbytes):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - nbytes))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def tail_lines(text, n):
    return ANSI_RE.sub("", text).splitlines()[-n:]


# --------------------------------------------------------------- liveness

def runner_alive(log):
    """True while some process holds the flock the runner takes on its log."""
    try:
        fd = os.open(log, os.O_RDONLY)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)  # also drops the lock if we just took it
    return False


def kill_orphans(state):
    """Kill a dead runner's command, if it still leads its own process group.

    The command runs in its own session, so its PID is its group's ID; a
    recycled PID that isn't a group leader is never signalled."""
    child = state.get("childPid")
    if not child:
        return False
    try:
        if os.getpgid(child) != child:
            return False
    except ProcessLookupError:
        return False
    return signal_group(child, signal.SIGKILL)


def current(path):
    """The run's state, with a dead runner reported as failed, and its wake as failed."""
    state = read_state(path)
    settled = state["status"] in FINAL and state.get("wake") != "pending"
    if settled or runner_alive(state["log"]):
        return state
    if state["status"] == "starting" and now() - state["createdAt"] < HANDSHAKE_SECONDS + STOP_EXTRA_SECONDS:
        return state  # the runner hasn't taken its lock yet; start's handshake settles a stuck one
    state = read_state(path)  # it may have finished between the two checks
    if state["status"] not in FINAL:
        reason = "runner died without recording an exit code (killed, or the host restarted)"
        if kill_orphans(state):
            reason += "; its command was still running and has been killed"
        state.update(status="failed", reason=reason)
    if state.get("wake") == "pending":
        state.update(wake="failed", wakeReason="the runner died before the agent was woken")
    return state


def lookup(rid):
    if not RUN_ID_RE.match(rid):
        raise Fail(f"not a run ID: {rid!r}")
    link = index_path(rid)
    if not os.path.exists(link):
        raise Fail(f"unknown run {rid} (no {link})")
    return os.path.realpath(link)


def signal_group(pid, sig):
    """Signal a process group; False if it's gone or not ours to signal."""
    try:
        os.killpg(pid, sig)
    except (ProcessLookupError, PermissionError):
        return False
    return True


# ----------------------------------------------------------------- output

def parse_counts(text):
    """Sum the pass/fail/skip counts of every known summary line, or None."""
    totals = {}
    for raw in ANSI_RE.sub("", text).splitlines():
        line = raw.strip()
        m = CARGO_RE.match(line)
        if m:
            items = [(m[1], "passed"), (m[2], "failed"), (m[3], "ignored")]
        else:
            m = JEST_RE.match(line) or VITEST_RE.match(line) or PYTEST_RE.match(line)
            if not m:
                continue
            items = ITEM_RE.findall(m[1])
        for n, word in items:
            bucket = BUCKETS.get(word)
            if bucket:
                totals[bucket] = totals.get(bucket, 0) + int(n)
    return totals or None


def queued_behind(lock_path):
    try:
        return json.loads(read_text(lock_path)).get("id")
    except (OSError, ValueError, AttributeError):
        return None


def summary(state, brief=False):
    """The run as `status` prints it. brief (the --setup listing) skips reading the log."""
    status = state["status"]
    out = {"id": state["id"], "status": status, "gate": state["gate"], "lane": state["lane"],
           "agent": state.get("agent"), "wake": state.get("wake", "off"),
           "createdAt": state["createdAt"]}
    if state.get("head"):
        out["head"], out["dirty"] = state["head"], state["dirty"]
    for key in ("wakeReason", "message"):
        if state.get(key):
            out[key] = state[key]
    if status == "queued":
        out["queuedBehind"] = queued_behind(state["lockPath"])
    if state.get("exitCode") is not None:
        out["exitCode"] = state["exitCode"]
    if status in FINAL and not brief:
        counts = parse_counts(read_end(state["log"], SCAN_BYTES))
        if counts:
            out["counts"] = counts
    out["elapsedSeconds"] = int((state.get("endedAt") or now()) - state["createdAt"])
    if state.get("reason"):
        out["reason"] = state["reason"]
    if status == "failed" and not brief:
        out["tail"] = tail_lines(read_end(state["log"], 64 * 1024), TAIL_LINES)
    out["log"] = state["log"]
    return out


def human(seconds):
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60}s"
    return f"{seconds // 3600}h {seconds % 3600 // 60}m"


def wake_message(state):
    """The one line the agent is woken with."""
    facts = [f"exit {state['exitCode']}" if state.get("exitCode") is not None else "no exit code"]
    counts = parse_counts(read_end(state["log"], SCAN_BYTES))
    if counts:
        facts.append(", ".join(f"{counts[k]} {k}" for k in ("passed", "failed", "skipped") if k in counts))
    facts.append(human(state["endedAt"] - state["createdAt"]))
    if state.get("reason"):
        facts.append(state["reason"])
    return (f"run_tests.py: lane {state['lane']} {state['gate']} gate {state['status']} "
            f"({'; '.join(facts)}). Result: python3 {os.path.abspath(__file__)} status --id {state['id']}")


def report(state):
    print(json.dumps(summary(state)))
    return EXIT.get(state["status"], STILL_RUNNING)


# ------------------------------------------------------------------ start

def supervisor_argv(state_path):
    return [sys.executable, os.path.abspath(__file__), "_supervise", "--state", state_path]


def cmd_start(args):
    setup_path = os.path.abspath(args.setup)
    gates = load_gates(setup_path)
    command = gates.get(args.gate)
    if not isinstance(command, str) or not command.strip():
        raise Fail(f"setup file has no gates.{args.gate} command")
    agent = None if args.no_wake else (args.agent or os.environ.get("PASEO_AGENT_ID") or "").strip()
    if agent == "":
        raise Fail("no agent to wake: pass --agent, run inside a Paseo agent ($PASEO_AGENT_ID), "
                   "or pass --no-wake")
    worktree = resolve_worktree(args.worktree)
    head, dirty = worktree_head(worktree)
    run_dir = os.path.join(os.path.dirname(setup_path), RUN_DIR)
    rid = new_id(args.lane, args.gate)
    state_path = os.path.join(run_dir, rid + ".json")
    log = os.path.join(run_dir, rid + ".log")
    try:
        os.makedirs(run_dir, exist_ok=True)
        os.makedirs(os.path.dirname(index_path(rid)), exist_ok=True)
    except OSError as e:
        raise Fail(f"can't create run directories: {e}", 3)
    log_fd = new_log(log)
    try:
        state = {
            "id": rid, "lane": args.lane, "gate": args.gate, "command": command,
            "worktree": worktree, "head": head, "dirty": dirty, "setup": setup_path, "log": log,
            "lock": args.gate == "slow" and gates.get("parallelSlow") is not True,
            "lockPath": os.path.join(host_dir(), "slow.lock"),
            "agent": agent, "wake": "off" if agent is None else "pending",
            "status": "starting", "pid": None, "exitCode": None,
            "createdAt": now(), "startedAt": None, "endedAt": None,
            "stopGrace": STOP_GRACE_SECONDS,
        }
        write_state(state_path, state)
        try:
            os.symlink(state_path, index_path(rid))
            # cwd "/": the caller's directory may be removed while the run goes on.
            proc = subprocess.Popen(supervisor_argv(state_path), stdin=subprocess.DEVNULL,
                                    stdout=log_fd, stderr=subprocess.STDOUT, cwd="/",
                                    start_new_session=True, close_fds=True)
        except OSError as e:
            # The caller sees this failure at once, so nobody is left waiting for a wake.
            state.update(status="failed", reason=f"runner didn't launch: {e}", endedAt=now(), wake="off")
            write_state(state_path, state)
            raise Fail(f"can't launch the runner for {rid}: {e}", 3)
    finally:
        os.close(log_fd)
    state = handshake(proc, state_path)
    print(json.dumps({"id": rid, "status": state["status"], "log": log}))
    return 0


def handshake(proc, state_path):
    """Return once the runner has recorded itself; otherwise kill it and fail."""
    deadline = time.monotonic() + HANDSHAKE_SECONDS
    while True:
        alive = proc.poll() is None
        state = read_state(state_path)
        if state["status"] != "starting":
            return state
        if not alive or time.monotonic() >= deadline:
            break
        time.sleep(HANDSHAKE_POLL)
    if alive:
        signal_group(proc.pid, signal.SIGKILL)
        proc.wait()
    # The caller sees this failure at once, so nobody is left waiting for a wake.
    state.update(status="failed", reason="runner didn't start", endedAt=now(), wake="off")
    write_state(state_path, state)
    tail = " | ".join(tail_lines(read_end(state["log"], 4096), 5))
    raise Fail(f"runner for {state['id']} didn't start; log {state['log']}: {tail}", 3)


# ------------------------------------------------------------- supervisor

def take_slow_lock(state, state_path):
    """Hold the host-wide slow lock; record `queued` while waiting for it."""
    os.makedirs(os.path.dirname(state["lockPath"]), exist_ok=True)
    fd = os.open(state["lockPath"], os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            state["status"] = "queued"
            write_state(state_path, state)
            fcntl.flock(fd, fcntl.LOCK_EX)
        holder = {"id": state["id"], "lane": state["lane"],
                  "worktree": state["worktree"], "pid": os.getpid()}
        os.ftruncate(fd, 0)
        os.pwrite(fd, json.dumps(holder).encode(), 0)
    except BaseException:
        os.close(fd)
        raise
    return fd


def unblock_sigterm():  # pragma: no cover  (runs in the forked child, before exec)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM})


def supervise(state_path):
    """The detached runner: take the locks, run the command, record the end, wake the agent."""
    state = read_state(state_path)
    live_fd = os.open(state["log"], os.O_RDONLY)
    fcntl.flock(live_fd, fcntl.LOCK_EX)  # held until we exit: our liveness
    log_fd = os.open(state["log"], os.O_WRONLY | os.O_APPEND)
    try:
        state = run_command(state, state_path, log_fd)
        if state.get("wake") == "pending":
            wake(state, state_path, log_fd)
    finally:
        os.close(log_fd)
        os.close(live_fd)
    return EXIT[state["status"]]


def run_command(state, state_path, log_fd):
    """Run the gate command under the slow lock if it needs one; return the final state."""
    ctl = {"child": None, "stopped": False, "killAt": None}

    def on_term(signum, frame):
        if ctl["child"] is None:
            ctl["stopped"] = True
            raise Stopped()
        if not ctl["stopped"]:
            # The command has its own process group: pass the stop on, and
            # escalate after the grace period ourselves, so we live to wake.
            ctl["stopped"] = True
            ctl["killAt"] = time.monotonic() + state.get("stopGrace", STOP_GRACE_SECONDS)
            signal_group(ctl["child"].pid, signal.SIGTERM)

    old_handler = signal.signal(signal.SIGTERM, on_term)
    lock_fd = None
    code = reason = None
    try:
        try:
            state["pid"] = os.getpid()
            if state["lock"]:
                lock_fd = take_slow_lock(state, state_path)
            state.update(status="running", startedAt=now())
            write_state(state_path, state)
            os.write(log_fd, f"[run_tests.py] {state['id']}: {state['command']}\n".encode())
            env = dict(os.environ, PASEO_ORCH_LANE=str(state["lane"]),
                       PASEO_ORCH_TEST_RUN=state["id"])
            # Block SIGTERM until ctl["child"] is set, so a stop can't land in
            # between and leave the command running; the child unblocks it.
            signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
            try:
                child = subprocess.Popen(
                    state["command"], shell=True, cwd=state["worktree"],
                    stdin=subprocess.DEVNULL, stdout=log_fd, stderr=subprocess.STDOUT,
                    env=env, pass_fds=() if lock_fd is None else (lock_fd,),
                    start_new_session=True, preexec_fn=unblock_sigterm)
                ctl["child"] = child
            finally:
                signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM})
            state["childPid"] = child.pid
            write_state(state_path, state)
            code = wait_child(child, ctl)
        except Stopped:
            reason = "stopped by run_tests.py stop before the command started"
        except OSError as e:
            reason = f"couldn't run the command: {e}"
        if ctl["stopped"] and reason is None:
            reason = "stopped by run_tests.py stop"
        elif code is not None and code < 0:
            reason = f"killed by signal {-code}"
        state.update(status="passed" if code == 0 and not ctl["stopped"] else "failed",
                     exitCode=code, endedAt=now())
        if reason:
            state["reason"] = reason
        os.write(log_fd, (f"[run_tests.py] {state['status']}, exit code {code}, after "
                          f"{int(state['endedAt'] - state['createdAt'])}s\n").encode())
        write_state(state_path, state)
    finally:
        # Once the result is recorded, a late stop must not cut the wake short.
        signal.signal(signal.SIGTERM, signal.SIG_IGN if state.get("wake") == "pending" else old_handler)
        if lock_fd is not None:
            os.close(lock_fd)  # the command's copy keeps the lock until it's gone
    return state


def wait_child(child, ctl):
    """The command's exit code; after a stop, SIGKILL its group once the grace period is over."""
    while True:
        try:
            return child.wait(timeout=0.2)
        except subprocess.TimeoutExpired:
            if ctl["killAt"] is not None and time.monotonic() >= ctl["killAt"]:
                signal_group(child.pid, signal.SIGKILL)
                ctl["killAt"] = None


# -------------------------------------------------------------------- wake

def wake_delays(give_up_after=WAKE_GIVE_UP):
    """0, 5, 20, 60, then every WAKE_RETRY_EVERY until give_up_after seconds have been waited."""
    delays, total = [0, *WAKE_RETRY_DELAYS], sum(WAKE_RETRY_DELAYS)
    while total + WAKE_RETRY_EVERY <= give_up_after:
        delays.append(WAKE_RETRY_EVERY)
        total += WAKE_RETRY_EVERY
    return delays


def paseo(args, runner=subprocess.run):
    """(ok, stdout or the error). PASEO_AGENT_ID is dropped: in the runner it's the woken
    agent's own ID, and paseo would present the message as sent by the agent to itself."""
    env = {k: v for k, v in os.environ.items() if k != "PASEO_AGENT_ID"}
    try:
        proc = runner(["paseo", *args], capture_output=True, text=True, encoding="utf-8",
                      timeout=PASEO_TIMEOUT, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if proc.returncode == 0:
        return True, proc.stdout or ""
    return False, (proc.stderr or proc.stdout or "").strip() or f"exit {proc.returncode}"


def check_agent(agent, runner=subprocess.run):
    """("ok" | "archived" | "gone" | "error", detail)."""
    ok, out = paseo(["inspect", agent, "--json"], runner)
    if not ok:
        if "AGENT_NOT_FOUND" in out:
            return "gone", "the agent isn't in Paseo any more"
        return "error", f"paseo inspect: {out[:200]}"
    try:
        data = json.loads(out)
    except ValueError:
        return "error", "paseo inspect: bad JSON"
    if not isinstance(data, dict):
        return "error", "paseo inspect: expected a JSON object"
    if data.get("Archived"):
        return "archived", "the agent is archived, and a message would revive it"
    return "ok", None


def wake(state, state_path, log_fd, sleep=time.sleep, runner=subprocess.run):
    """Send the agent the result line, retried with backoff. Saves are best-effort: nothing stops the wake."""
    def log(text):
        os.write(log_fd, f"[run_tests.py] {text}\n".encode())

    def save(**fields):
        state.update(fields)
        try:
            write_state(state_path, state)
        except Fail as e:
            log(f"couldn't save the run state: {e}")

    message = wake_message(state)
    save(message=message)
    error = None
    for attempt, delay in enumerate(wake_delays(), start=1):
        if delay:
            sleep(delay)
        kind, detail = check_agent(state["agent"], runner)
        if kind in ("archived", "gone"):
            log(f"not waking {state['agent']}: {detail}")
            return save(wake="skipped", wakeReason=detail)
        if kind == "ok":
            ok, out = paseo(["send", state["agent"], "--behavior", "queue", "--no-wait",
                             "--prompt", message], runner)
            if ok:
                log(f"woke {state['agent']} (attempt {attempt})")
                return save(wake="delivered")
            detail = f"paseo send: {out[:200]}"
        error = detail
        log(f"wake attempt {attempt} failed: {error}")
    save(wake="failed", wakeReason=f"gave up after {attempt} attempts: {error}")


# ------------------------------------------------------------ status/stop

def cmd_status(rid):
    return report(current(lookup(rid)))


def cmd_list(setup_path):
    """Every run under the setup, one brief JSON object per line, oldest first."""
    run_dir = os.path.join(os.path.dirname(os.path.abspath(setup_path)), RUN_DIR)
    try:
        names = sorted(n for n in os.listdir(run_dir) if n.endswith(".json"))
    except FileNotFoundError:
        names = []
    except OSError as e:
        raise Fail(f"can't list {run_dir}: {e}")
    for name in names:
        try:
            state = current(os.path.join(run_dir, name))
            line = json.dumps(summary(state, brief=True))
        except (Fail, KeyError, TypeError) as e:
            print(f"run_tests.py: skipping {name}: {e!r}", file=sys.stderr)
            continue
        print(line)
    return 0


def wait_final(path, seconds):
    deadline = time.monotonic() + seconds
    state = current(path)
    while state["status"] not in FINAL and time.monotonic() < deadline:
        time.sleep(HANDSHAKE_POLL)
        state = current(path)
    return state


def cmd_stop(rid):
    """SIGTERM to the runner, which stops the command (SIGKILL after its grace period), records the
    end and wakes the agent. Only a runner that doesn't finish in time is killed, with its command."""
    path = lookup(rid)
    state = current(path)
    if state["status"] not in FINAL:
        grace = state.get("stopGrace", STOP_GRACE_SECONDS)
        signal_group(state["pid"], signal.SIGTERM)
        state = wait_final(path, grace + STOP_EXTRA_SECONDS)
        if state["status"] not in FINAL:
            signal_group(state["pid"], signal.SIGKILL)
            state = wait_final(path, 5.0)
    return report(state)


# --------------------------------------------------------------- teardown

def run_step(key, command, worktree, env, budget, log, log_fd):
    """Run one teardown step with its output going straight to the log file.

    No pipe: a background process the step leaves behind can hold its
    stdout open for as long as it likes without holding us up."""
    os.write(log_fd, f"[run_tests.py] {key}: {command}\n".encode())
    start = os.fstat(log_fd).st_size
    if budget <= 0:
        return {"exitCode": None, "timedOut": True, "output": []}
    try:
        proc = subprocess.Popen(command, shell=True, cwd=worktree, env=env,
                                stdin=subprocess.DEVNULL, stdout=log_fd,
                                stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as e:
        return {"exitCode": None, "error": str(e), "output": []}
    try:
        result = {"exitCode": proc.wait(timeout=budget)}
    except subprocess.TimeoutExpired:
        signal_group(proc.pid, signal.SIGKILL)
        proc.wait()
        result = {"exitCode": None, "timedOut": True}
    end = os.fstat(log_fd).st_size
    try:
        with open(log, "rb") as f:
            f.seek(start)
            out = f.read(max(0, end - start))
    except OSError:
        out = b""
    result["output"] = tail_lines(out.decode("utf-8", "replace"), TEARDOWN_TAIL_LINES)
    return result


def cmd_teardown(args):
    if not 0 < args.max_seconds <= TEARDOWN_CAP:
        raise Fail(f"--max-seconds must be above 0 and at most {TEARDOWN_CAP}")
    setup_path = os.path.abspath(args.setup)
    gates = load_gates(setup_path)
    evidence, teardown = gates.get("cleanupEvidence"), gates.get("teardown")
    for name, value in (("cleanupEvidence", evidence), ("teardown", teardown)):
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise Fail(f"gates.{name} must be a shell command or null")
    worktree = resolve_worktree(args.worktree)
    if not evidence and not teardown:
        print(json.dumps({"teardown": None,
                          "note": "the setup names no teardown or cleanupEvidence command"}))
        return 0
    steps = ([("evidenceBefore", evidence)] if evidence else []) + \
            ([("teardown", teardown)] if teardown else []) + \
            ([("evidenceAfter", evidence)] if evidence else [])
    run_dir = os.path.join(os.path.dirname(setup_path), RUN_DIR)
    try:
        os.makedirs(run_dir, exist_ok=True)
    except OSError as e:
        raise Fail(f"can't create {run_dir}: {e}", 3)
    log = os.path.join(run_dir, new_id(args.lane, "teardown") + ".log")
    log_fd = new_log(log)
    env = dict(os.environ, PASEO_ORCH_LANE=str(args.lane))
    deadline = time.monotonic() + args.max_seconds
    out = {}
    try:
        for key, command in steps:
            out[key] = run_step(key, command, worktree, env, deadline - time.monotonic(),
                                log, log_fd)
    finally:
        os.close(log_fd)
    out["log"] = log
    print(json.dumps(out))
    return 0 if all(out[key]["exitCode"] == 0 for key, _ in steps) else 1


# ------------------------------------------------------------------- main

def positive_int(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return value


def main(argv=None):
    ap = argparse.ArgumentParser(prog="run_tests.py", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("start", "teardown"):
        p = sub.add_parser(name)
        p.add_argument("--setup", required=True)
        p.add_argument("--lane", type=positive_int, required=True)
        p.add_argument("--worktree")
        if name == "start":
            p.add_argument("--gate", choices=("fast", "slow"), required=True)
            who = p.add_mutually_exclusive_group()
            who.add_argument("--agent", help="Paseo agent to wake (default: $PASEO_AGENT_ID)")
            who.add_argument("--no-wake", action="store_true", help="wake nobody")
        else:
            p.add_argument("--max-seconds", type=float, default=DEFAULT_TEARDOWN)
    which = sub.add_parser("status").add_mutually_exclusive_group(required=True)
    which.add_argument("--id")
    which.add_argument("--setup")
    sub.add_parser("stop").add_argument("--id", required=True)
    sub.add_parser("_supervise").add_argument("--state", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "start":
            return cmd_start(args)
        if args.cmd == "status":
            return cmd_status(args.id) if args.id else cmd_list(args.setup)
        if args.cmd == "stop":
            return cmd_stop(args.id)
        if args.cmd == "teardown":
            return cmd_teardown(args)
        return supervise(args.state)
    except Fail as e:
        print(f"run_tests.py: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":  # pragma: no cover  (entry point; tests call main())
    sys.exit(main())
