#!/usr/bin/env python3
"""Run a project gate in the background, so a long suite never ends an agent's turn.

Why: an agent's tool call is capped (Claude's Bash tool stops at 10 minutes),
and a lead whose turn ends mid-gate fires a finish notice that wakes its
spawner for nothing (v2 planning R9, C4). So `start` detaches the suite and
returns at once, and `wait` blocks for under 10 minutes per call. Call `wait`
again, in the same turn, until it says passed or failed.

Usage:
  gate.py start    --setup <setup.json> --lane <N> --gate fast|slow [--worktree <path>]
  gate.py wait     --id <run-id> [--max-seconds 540]
  gate.py status   --id <run-id>
  gate.py stop     --id <run-id>
  gate.py teardown --setup <setup.json> --lane <N> [--worktree <path>] [--max-seconds 540]

start     Runs `gates.fast` or `gates.slow` from the setup file with /bin/sh,
          from the worktree root (default: the git top level of the current
          directory), fully detached: new session, stdin from /dev/null,
          stdout and stderr to a new log. Prints {"id", "status", "log"} once
          the runner is up. The command sees PASEO_ORCH_LANE and
          PASEO_ORCH_GATE_RUN in its environment.
wait      Blocks until the run ends or --max-seconds pass (at most 590, under
          the 10-minute cap), then prints one JSON object: id, status (queued,
          running, passed or failed), gate, lane, exitCode, counts
          ({passed, failed, skipped}, only when a pytest, cargo test, vitest or
          jest summary line is in the log), elapsedSeconds, reason (when there
          is one), tail (the log's last lines, on failure only) and log. A
          queued run also shows queuedBehind: the run holding the slow lock.
status    Same as `wait`, without waiting.
stop      Stops a queued or running run: SIGTERM to its process group, then
          SIGKILL after 10 seconds. Prints its status; the run ends failed.
teardown  Runs `gates.cleanupEvidence`, then `gates.teardown`, then
          `gates.cleanupEvidence` again (each one only if set), from the
          worktree root, and prints each step's exit code and last output
          lines, plus the path of a new log holding all of their output.

Files:
- Per run, under <directory of the setup file>/gate/: <id>.json, the run's
  state (command, worktree, runner pid, start and end times, exit code),
  written atomically and read back; and <id>.log. Every run gets a new log,
  created exclusively and never reused (a reused log nearly produced a false
  green in cobrowser).
- Host-wide, under <home>/.cache/paseo-orchestration/gate/ (home from the
  password database, never from $HOME or $XDG_CACHE_HOME, so every harness
  and environment on the host shares them): slow.lock, the slow-gate lock
  shared by every repo and lane this user runs on this host; and
  runs/<id>, a link to each run's state file, so `wait` needs only the ID.

Slow-gate lock: slow gates take turns host-wide unless gates.parallelSlow is
true; fast gates never wait. The lock is an flock that the runner takes and
passes to the gate command, so it lasts as long as the suite (and anything
the suite leaves running with it), and the kernel frees it when they're all
gone: a dead holder never blocks the queue. A run waiting for it is
`queued`, which counts as running.

A run whose runner is gone without recording an exit code (killed, host
restarted) reports failed with a reason, never running forever, and its
command, if still running, is killed then. Liveness is an flock the runner
holds on its log, not a PID check, so PID reuse can't fake it.

Exit codes:
  start                 0 started | 2 bad input or setup |
                        3 couldn't create the run, or its runner didn't start
  wait, status, stop    0 passed | 1 failed | 75 queued or running (call
                        `wait` again) | 2 bad input or unknown run
  teardown              0 every step exited 0 | 1 a step failed or timed out |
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
WAIT_CAP = 590            # seconds; Claude's Bash tool stops a call at 600
DEFAULT_WAIT = 540
POLL_SECONDS = 1.0
HANDSHAKE_SECONDS = 15.0
HANDSHAKE_POLL = 0.05
STOP_GRACE_SECONDS = 10.0
TAIL_LINES = 15
TEARDOWN_TAIL_LINES = 20
SCAN_BYTES = 256 * 1024   # how much of the log's end to search for summaries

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
    return os.path.join(home, ".cache", "paseo-orchestration", "gate")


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
    """Kill a dead runner's command, if it's still in the runner's process group.

    The child's PID is checked against the group first, so a recycled PID
    is never signalled."""
    child, group = state.get("childPid"), state.get("pid")
    if not child or not group:
        return False
    try:
        if os.getpgid(child) != group:
            return False
    except ProcessLookupError:
        return False
    return signal_group(group, signal.SIGKILL)


def current(path):
    """The run's state, with a dead runner reported as failed."""
    state = read_state(path)
    if state["status"] in FINAL or runner_alive(state["log"]):
        return state
    state = read_state(path)  # it may have finished between the two checks
    if state["status"] not in FINAL:
        reason = "runner died without recording an exit code (killed, or the host restarted)"
        if kill_orphans(state):
            reason += "; its command was still running and has been killed"
        state.update(status="failed", reason=reason)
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


def summary(state):
    status = state["status"]
    out = {"id": state["id"], "status": status, "gate": state["gate"], "lane": state["lane"]}
    if status == "queued":
        out["queuedBehind"] = queued_behind(state["lockPath"])
    if state.get("exitCode") is not None:
        out["exitCode"] = state["exitCode"]
    if status in FINAL:
        counts = parse_counts(read_end(state["log"], SCAN_BYTES))
        if counts:
            out["counts"] = counts
    out["elapsedSeconds"] = int((state.get("endedAt") or now()) - state["createdAt"])
    if state.get("reason"):
        out["reason"] = state["reason"]
    if status == "failed":
        out["tail"] = tail_lines(read_end(state["log"], 64 * 1024), TAIL_LINES)
    out["log"] = state["log"]
    return out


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
    worktree = resolve_worktree(args.worktree)
    run_dir = os.path.join(os.path.dirname(setup_path), "gate")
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
            "worktree": worktree, "setup": setup_path, "log": log,
            "lock": args.gate == "slow" and gates.get("parallelSlow") is not True,
            "lockPath": os.path.join(host_dir(), "slow.lock"),
            "status": "starting", "pid": None, "exitCode": None,
            "createdAt": now(), "startedAt": None, "endedAt": None,
        }
        write_state(state_path, state)
        try:
            os.symlink(state_path, index_path(rid))
            proc = subprocess.Popen(supervisor_argv(state_path), stdin=subprocess.DEVNULL,
                                    stdout=log_fd, stderr=subprocess.STDOUT,
                                    start_new_session=True, close_fds=True)
        except OSError as e:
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
    state.update(status="failed", reason="runner didn't start", endedAt=now())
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
    """The detached runner: take the locks, run the command, record the end."""
    state = read_state(state_path)
    live_fd = os.open(state["log"], os.O_RDONLY)
    fcntl.flock(live_fd, fcntl.LOCK_EX)  # held until we exit: our liveness
    log_fd = os.open(state["log"], os.O_WRONLY | os.O_APPEND)
    ctl = {"child": None, "stopped": False}

    def on_term(signum, frame):
        ctl["stopped"] = True
        if ctl["child"] is None:
            raise Stopped()
        # The child is in our process group and got the signal too.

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
            os.write(log_fd, f"[gate.py] {state['id']}: {state['command']}\n".encode())
            env = dict(os.environ, PASEO_ORCH_LANE=str(state["lane"]),
                       PASEO_ORCH_GATE_RUN=state["id"])
            # Block SIGTERM until ctl["child"] is set, so a stop can't land in
            # between and leave the command running; the child unblocks it.
            signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
            try:
                child = subprocess.Popen(
                    state["command"], shell=True, cwd=state["worktree"],
                    stdin=subprocess.DEVNULL, stdout=log_fd, stderr=subprocess.STDOUT,
                    env=env, pass_fds=() if lock_fd is None else (lock_fd,),
                    preexec_fn=unblock_sigterm)
                ctl["child"] = child
            finally:
                signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM})
            state["childPid"] = child.pid
            write_state(state_path, state)
            code = child.wait()
        except Stopped:
            reason = "stopped by gate.py stop before the command started"
        except OSError as e:
            reason = f"couldn't run the command: {e}"
        if ctl["stopped"] and reason is None:
            reason = "stopped by gate.py stop"
        elif code is not None and code < 0:
            reason = f"killed by signal {-code}"
        state.update(status="passed" if code == 0 and not ctl["stopped"] else "failed",
                     exitCode=code, endedAt=now())
        if reason:
            state["reason"] = reason
        os.write(log_fd, (f"[gate.py] {state['status']}, exit code {code}, after "
                          f"{int(state['endedAt'] - state['createdAt'])}s\n").encode())
        write_state(state_path, state)
    finally:
        signal.signal(signal.SIGTERM, old_handler)
        if lock_fd is not None:
            os.close(lock_fd)  # the command's copy keeps the lock until it's gone
        os.close(log_fd)
        os.close(live_fd)
    return EXIT[state["status"]]


# ------------------------------------------------------- wait/status/stop

def cmd_wait(rid, max_seconds):
    if not 0 <= max_seconds <= WAIT_CAP:
        raise Fail(f"--max-seconds must be between 0 and {WAIT_CAP}")
    path = lookup(rid)
    deadline = time.monotonic() + max_seconds
    state = current(path)
    while state["status"] not in FINAL and time.monotonic() < deadline:
        time.sleep(max(0.0, min(POLL_SECONDS, deadline - time.monotonic())))
        state = current(path)
    return report(state)


def wait_final(path, seconds):
    deadline = time.monotonic() + seconds
    state = current(path)
    while state["status"] not in FINAL and time.monotonic() < deadline:
        time.sleep(HANDSHAKE_POLL)
        state = current(path)
    return state


def cmd_stop(rid):
    path = lookup(rid)
    state = current(path)
    if state["status"] not in FINAL:
        signal_group(state["pid"], signal.SIGTERM)
        state = wait_final(path, STOP_GRACE_SECONDS)
        if state["status"] not in FINAL:
            signal_group(state["pid"], signal.SIGKILL)
            state = wait_final(path, 5.0)
    return report(state)


# --------------------------------------------------------------- teardown

def run_step(key, command, worktree, env, budget, log, log_fd):
    """Run one teardown step with its output going straight to the log file.

    No pipe: a background process the step leaves behind can hold its
    stdout open for as long as it likes without holding us up."""
    os.write(log_fd, f"[gate.py] {key}: {command}\n".encode())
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
    if not 0 < args.max_seconds <= WAIT_CAP:
        raise Fail(f"--max-seconds must be above 0 and at most {WAIT_CAP}")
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
    run_dir = os.path.join(os.path.dirname(setup_path), "gate")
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
    ap = argparse.ArgumentParser(prog="gate.py", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("start", "teardown"):
        p = sub.add_parser(name)
        p.add_argument("--setup", required=True)
        p.add_argument("--lane", type=positive_int, required=True)
        p.add_argument("--worktree")
        if name == "start":
            p.add_argument("--gate", choices=("fast", "slow"), required=True)
        else:
            p.add_argument("--max-seconds", type=float, default=DEFAULT_WAIT)
    for name in ("wait", "status", "stop"):
        p = sub.add_parser(name)
        p.add_argument("--id", required=True)
        if name == "wait":
            p.add_argument("--max-seconds", type=float, default=DEFAULT_WAIT)
    sub.add_parser("_supervise").add_argument("--state", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "start":
            return cmd_start(args)
        if args.cmd == "wait":
            return cmd_wait(args.id, args.max_seconds)
        if args.cmd == "status":
            return cmd_wait(args.id, 0)
        if args.cmd == "stop":
            return cmd_stop(args.id)
        if args.cmd == "teardown":
            return cmd_teardown(args)
        return supervise(args.state)
    except Fail as e:
        print(f"gate.py: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":  # pragma: no cover  (entry point; tests call main())
    sys.exit(main())
