#!/usr/bin/env python3
"""Tests for gate.py.  Run:  python3 -m unittest -v test_gate.py  (from this dir)

`start` launches a real detached runner process; the runner's own code is
covered by calling gate.supervise() in-process (see Supervise).
"""
import contextlib
import fcntl
import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("gate", os.path.join(HERE, "gate.py"))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

HOST_DIR = gate.host_dir  # the real one, before tests patch it
PYTEST_LINE = "=========== 3 passed, 1 skipped in 0.21s ==========="


def slurp(path):
    with open(path) as f:
        return f.read()


def load(path):
    return json.loads(slurp(path))


def pid_gone(pid, seconds=5.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        # A zombie child of this process still answers kill(0); reap it.
        try:
            if os.waitpid(pid, os.WNOHANG)[0] == pid:
                return True
        except ChildProcessError:
            pass
        time.sleep(0.02)
    return False


def read_pid(path, seconds=5.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with open(path) as f:
                text = f.read().strip()
            if text:
                return int(text)
        except FileNotFoundError:
            pass
        time.sleep(0.02)
    raise AssertionError(f"no pid in {path}")


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gate-test-")
        self.wt = os.path.join(self.tmp, "wt")
        os.mkdir(self.wt)
        self.setup_dir = os.path.join(self.tmp, "pi")
        os.mkdir(self.setup_dir)
        self.setup_path = os.path.join(self.setup_dir, "setup.json")
        self.host = os.path.join(self.tmp, "cache")
        for name, value in (("POLL_SECONDS", 0.05), ("HANDSHAKE_POLL", 0.01),
                            ("host_dir", lambda: self.host)):
            p = mock.patch.object(gate, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.held = []

    def tearDown(self):
        for fd in self.held:
            os.close(fd)
        run_dir = os.path.join(self.setup_dir, "gate")
        for name in os.listdir(run_dir) if os.path.isdir(run_dir) else []:
            if name.endswith(".json"):
                try:
                    state = load(os.path.join(run_dir, name))
                except ValueError:
                    continue
                if state.get("pid") and gate.runner_alive(state["log"]):
                    gate.signal_group(state["pid"], signal.SIGKILL)
                    pid_gone(state["pid"])
        shutil.rmtree(self.tmp, ignore_errors=True)

    # helpers
    def write_setup(self, **gates):
        with open(self.setup_path, "w") as f:
            json.dump({"gates": gates}, f)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gate.main(list(argv))
        text = out.getvalue().strip()
        try:
            data = json.loads(text) if text else None
        except ValueError:
            data = text
        return code, data, err.getvalue()

    def start(self, kind="fast", lane=7, expect=0):
        code, data, err = self.run_main("start", "--setup", self.setup_path, "--lane", str(lane),
                                        "--gate", kind, "--worktree", self.wt)
        self.assertEqual(code, expect, err)
        return data

    def state_path(self, rid):
        return os.path.join(self.setup_dir, "gate", rid + ".json")

    def hold_slow_lock(self, holder_id="3-slow-20261216T000000Z-abcdef"):
        path = os.path.join(gate.host_dir(), "slow.lock")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT)
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.ftruncate(fd, 0)
        os.write(fd, json.dumps({"id": holder_id}).encode())
        self.held.append(fd)
        return fd

    def release(self, fd):
        self.held.remove(fd)
        os.close(fd)


class Start(GateTest):
    def test_start_returns_at_once_and_wait_reports_passed_with_counts(self):
        self.write_setup(fast=f"echo hello; echo '{PYTEST_LINE}'")
        started = self.start()
        self.assertEqual(set(started), {"id", "status", "log"})
        self.assertRegex(started["id"], r"^7-fast-")
        code, data, _ = self.run_main("wait", "--id", started["id"], "--max-seconds", "10")
        self.assertEqual(code, 0)
        self.assertEqual(data["status"], "passed")
        self.assertEqual(data["exitCode"], 0)
        self.assertEqual(data["counts"], {"passed": 3, "skipped": 1})
        self.assertEqual(data["log"], started["log"])
        self.assertNotIn("tail", data)
        self.assertIn("hello", slurp(started["log"]))

    def test_every_run_gets_a_new_log(self):
        """cobrowser: a reused log nearly produced a false green."""
        self.write_setup(fast="echo run-$PASEO_ORCH_GATE_RUN")
        a, b = self.start(), self.start()
        for run in (a, b):
            self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        self.assertNotEqual(a["log"], b["log"])
        self.assertNotIn(a["id"], slurp(b["log"]))
        self.assertIn(b["id"], slurp(b["log"]))

    def test_runner_outlives_its_caller(self):
        """The caller's whole process group is killed once start returns, like a turn ending."""
        self.write_setup(fast="sleep 1; echo survived")
        wrapper = ("import importlib.util, sys\n"
                   f"s = importlib.util.spec_from_file_location('g', {os.path.join(HERE, 'gate.py')!r})\n"
                   "g = importlib.util.module_from_spec(s); s.loader.exec_module(g)\n"
                   f"g.host_dir = lambda: {self.host!r}\n"
                   "sys.exit(g.main(sys.argv[1:]))\n")
        caller = subprocess.Popen([sys.executable, "-c", wrapper, "start", "--setup", self.setup_path,
                                   "--lane", "7", "--gate", "fast", "--worktree", self.wt],
                                  stdout=subprocess.PIPE, text=True, start_new_session=True)
        run = json.loads(caller.stdout.readline())
        caller.stdout.close()
        self.assertEqual(caller.wait(), 0)
        gone_at = time.time()
        gate.signal_group(caller.pid, signal.SIGKILL)
        code, data, _ = self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        self.assertEqual(code, 0)
        self.assertIn("survived", slurp(run["log"]))
        self.assertGreater(load(self.state_path(run["id"]))["endedAt"], gone_at)

    def test_existing_log_is_never_reused(self):
        self.write_setup(fast="true")
        rid = "7-fast-20261216T000000Z-000000"
        os.makedirs(os.path.join(self.setup_dir, "gate"))
        log = os.path.join(self.setup_dir, "gate", rid + ".log")
        with open(log, "w") as f:
            f.write("old green output\n")
        with mock.patch.object(gate, "new_id", return_value=rid):
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        self.assertEqual(code, 3)
        self.assertIn("can't create a new log", err)
        self.assertEqual(slurp(log), "old green output\n")

    def test_command_runs_detached_in_worktree_with_lane_env(self):
        self.write_setup(fast='pwd; echo "lane=$PASEO_ORCH_LANE run=$PASEO_ORCH_GATE_RUN"; '
                              'cat && echo stdin-empty; '
                              'python3 -c "import os; print(\'sid\', os.getsid(0))"')
        run = self.start()
        self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        log = slurp(run["log"])
        self.assertIn(os.path.realpath(self.wt), log)
        self.assertIn(f"lane=7 run={run['id']}", log)
        self.assertIn("stdin-empty", log)
        sid = int(log.split("sid ")[1].split()[0])
        self.assertNotEqual(sid, os.getsid(0))

    def test_missing_gate_command_exits_2(self):
        self.write_setup(fast="true", slow=None)
        code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                     "--gate", "slow", "--worktree", self.wt)
        self.assertEqual(code, 2)
        self.assertIn("no gates.slow command", err)

    def test_bad_setup_files_exit_2(self):
        cases = {"missing": None, "not json": "{nope", "no gates": '{"repo": {}}',
                 "list": "[]"}
        for label, content in cases.items():
            with self.subTest(label):
                if content is None:
                    path = os.path.join(self.tmp, "absent.json")
                else:
                    path = self.setup_path
                    with open(path, "w") as f:
                        f.write(content)
                code, _, err = self.run_main("start", "--setup", path, "--lane", "7",
                                             "--gate", "fast", "--worktree", self.wt)
                self.assertEqual(code, 2, err)

    def test_worktree_defaults_to_git_top_level(self):
        self.write_setup(fast="pwd")
        subprocess.run(["git", "init", "-q", self.wt], check=True)
        sub = os.path.join(self.wt, "deep")
        os.mkdir(sub)
        cwd = os.getcwd()
        os.chdir(sub)
        try:
            code, run, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                           "--gate", "fast")
        finally:
            os.chdir(cwd)
        self.assertEqual(code, 0, err)
        self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        self.assertIn(os.path.realpath(self.wt) + "\n", slurp(run["log"]))

    def test_worktree_errors_exit_2(self):
        self.write_setup(fast="true")
        code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                     "--gate", "fast", "--worktree", os.path.join(self.tmp, "no"))
        self.assertEqual((code, "isn't a directory" in err), (2, True))
        cwd = os.getcwd()
        os.chdir(self.wt)  # not a git repo
        try:
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast")
        finally:
            os.chdir(cwd)
        self.assertEqual((code, "pass --worktree" in err), (2, True))
        with mock.patch.object(gate.subprocess, "run", side_effect=FileNotFoundError("git")):
            with self.assertRaises(gate.Fail):
                gate.resolve_worktree(None)

    def test_lane_must_be_positive(self):
        self.write_setup(fast="true")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            gate.main(["start", "--setup", self.setup_path, "--lane", "0", "--gate", "fast"])

    def test_runner_that_exits_before_starting_fails_with_exit_3(self):
        self.write_setup(fast="true")
        with mock.patch.object(gate, "supervisor_argv",
                               return_value=["/bin/sh", "-c", "echo boom; exit 1"]):
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        self.assertEqual(code, 3)
        self.assertIn("didn't start", err)
        self.assertIn("boom", err)
        rid = os.listdir(os.path.join(gate.host_dir(), "runs"))[0]
        code, data, _ = self.run_main("status", "--id", rid)
        self.assertEqual((code, data["status"], data["reason"]), (1, "failed", "runner didn't start"))

    def test_runner_that_hangs_before_starting_is_killed(self):
        self.write_setup(fast="true")
        pidfile = os.path.join(self.tmp, "hang.pid")
        argv = ["/bin/sh", "-c", f"echo $$ > {pidfile}; exec sleep 30"]
        with mock.patch.object(gate, "supervisor_argv", return_value=argv), \
                mock.patch.object(gate, "HANDSHAKE_SECONDS", 0.3):
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        self.assertEqual(code, 3, err)
        self.assertTrue(pid_gone(read_pid(pidfile)))

    def test_launch_failure_exits_3(self):
        self.write_setup(fast="true")
        with mock.patch.object(gate, "supervisor_argv", return_value=["/nonexistent/python"]):
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        self.assertEqual(code, 3)
        self.assertIn("can't launch the runner", err)

    def test_unwritable_setup_directory_exits_3(self):
        self.write_setup(fast="true")
        os.chmod(self.setup_dir, 0o500)
        try:
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        finally:
            os.chmod(self.setup_dir, 0o700)
        self.assertEqual(code, 3, err)


class Wait(GateTest):
    def test_wait_returns_75_while_running_then_0(self):
        self.write_setup(fast="sleep 1")
        run = self.start()
        code, data, _ = self.run_main("wait", "--id", run["id"], "--max-seconds", "0.1")
        self.assertEqual((code, data["status"]), (75, "running"))
        self.assertNotIn("exitCode", data)
        code, data, _ = self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        self.assertEqual((code, data["status"]), (0, "passed"))

    def test_max_seconds_must_stay_under_the_tool_cap(self):
        for value in ("591", "-1"):
            code, _, err = self.run_main("wait", "--id", "7-fast-20261216T000000Z-000000",
                                         "--max-seconds", value)
            self.assertEqual(code, 2)
            self.assertIn("--max-seconds", err)

    def test_unknown_and_malformed_ids_exit_2(self):
        code, _, err = self.run_main("status", "--id", "7-fast-20261216T000000Z-000000")
        self.assertEqual((code, "unknown run" in err), (2, True))
        code, _, err = self.run_main("status", "--id", "../../etc/passwd")
        self.assertEqual((code, "not a run ID" in err), (2, True))

    def test_failed_run_reports_exit_code_counts_and_tail(self):
        self.write_setup(fast="echo 'FAILED test_x'; echo '== 1 failed, 2 passed in 0.5s =='; exit 3")
        run = self.start()
        code, data, _ = self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        self.assertEqual((code, data["status"], data["exitCode"]), (1, "failed", 3))
        self.assertEqual(data["counts"], {"failed": 1, "passed": 2})
        self.assertIn("FAILED test_x", data["tail"])
        self.assertNotIn("reason", data)

    def test_command_killed_by_signal_reports_it(self):
        self.write_setup(fast="kill -9 $$")
        run = self.start()
        code, data, _ = self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        self.assertEqual((code, data["exitCode"], data["reason"]), (1, -9, "killed by signal 9"))

    def test_dead_runner_reports_failed_and_its_suite_is_killed(self):
        """Reviewer: killing only the runner freed the lock while its suite ran on."""
        pidfile = os.path.join(self.tmp, "cmd.pid")
        self.write_setup(slow=f"echo $$ > {pidfile}; exec sleep 30")
        run = self.start("slow", lane=1)
        cmd_pid = read_pid(pidfile)
        runner_pid = load(self.state_path(run["id"]))["pid"]
        os.kill(runner_pid, signal.SIGKILL)
        self.assertTrue(pid_gone(runner_pid))
        # The suite still holds the slow lock, so another slow gate waits.
        self.write_setup(slow="true")
        other = self.start("slow", lane=2)
        self.assertEqual(other["status"], "queued")
        code, data, _ = self.run_main("status", "--id", run["id"])
        self.assertEqual((code, data["status"]), (1, "failed"))
        self.assertIn("runner died", data["reason"])
        self.assertIn("has been killed", data["reason"])
        self.assertTrue(pid_gone(cmd_pid))
        self.assertEqual(self.run_main("wait", "--id", other["id"], "--max-seconds", "10")[0], 0)

    def test_orphan_check_never_signals_a_stranger(self):
        self.assertFalse(gate.kill_orphans({"pid": 123}))
        with mock.patch.object(gate.os, "getpgid", return_value=999), \
                mock.patch.object(gate.os, "killpg") as killpg:
            self.assertFalse(gate.kill_orphans({"pid": 123, "childPid": 456}))
        killpg.assert_not_called()
        with mock.patch.object(gate.os, "getpgid", side_effect=ProcessLookupError):
            self.assertFalse(gate.kill_orphans({"pid": 123, "childPid": 456}))

    def test_signalling_a_group_we_may_not_signal_is_harmless(self):
        with mock.patch.object(gate.os, "killpg", side_effect=PermissionError):
            self.assertFalse(gate.signal_group(123, signal.SIGTERM))

    def test_run_that_finishes_between_checks_is_not_called_dead(self):
        running = {"status": "running", "log": "/x"}
        passed = {"status": "passed", "log": "/x"}
        with mock.patch.object(gate, "read_state", side_effect=[running, passed]), \
                mock.patch.object(gate, "runner_alive", return_value=False):
            self.assertEqual(gate.current("/x")["status"], "passed")

    def test_missing_log_means_dead(self):
        self.assertFalse(gate.runner_alive(os.path.join(self.tmp, "nope.log")))

    def test_corrupt_state_exits_2(self):
        self.write_setup(fast="true")
        run = self.start()
        self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        with open(self.state_path(run["id"]), "w") as f:
            f.write("{garbage")
        code, _, err = self.run_main("status", "--id", run["id"])
        self.assertEqual((code, "can't read run state" in err), (2, True))


class SlowLock(GateTest):
    def test_slow_gate_queues_behind_the_holder_then_runs(self):
        self.write_setup(slow="echo slow-ran")
        fd = self.hold_slow_lock()
        run = self.start("slow")
        self.assertEqual(run["status"], "queued")
        code, data, _ = self.run_main("status", "--id", run["id"])
        self.assertEqual((code, data["status"]), (75, "queued"))
        self.assertEqual(data["queuedBehind"], "3-slow-20261216T000000Z-abcdef")
        self.release(fd)
        code, data, _ = self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        self.assertEqual(code, 0)
        self.assertIn("slow-ran", slurp(run["log"]))

    def test_two_slow_runs_take_turns_across_lanes(self):
        self.write_setup(slow="sleep 0.5")
        a = self.start("slow", lane=1)
        b = self.start("slow", lane=2)
        self.assertEqual((a["status"], b["status"]), ("running", "queued"))
        _, data, _ = self.run_main("status", "--id", b["id"])
        self.assertEqual(data["queuedBehind"], a["id"])
        for run in (a, b):
            self.assertEqual(self.run_main("wait", "--id", run["id"], "--max-seconds", "10")[0], 0)
        sa, sb = (load(self.state_path(r["id"])) for r in (a, b))
        self.assertLessEqual(sa["endedAt"], sb["startedAt"])
        # The holder record stays until the next holder overwrites it.
        self.assertIn(b["id"], slurp(os.path.join(gate.host_dir(), "slow.lock")))

    def test_two_setup_files_share_the_one_lock(self):
        self.write_setup(slow="sleep 0.5")
        other_dir = os.path.join(self.tmp, "other-repo")
        os.mkdir(other_dir)
        other_setup = os.path.join(other_dir, "setup.json")
        with open(other_setup, "w") as f:
            json.dump({"gates": {"slow": "true"}}, f)
        a = self.start("slow")
        code, b, err = self.run_main("start", "--setup", other_setup, "--lane", "9",
                                     "--gate", "slow", "--worktree", self.wt)
        self.assertEqual((code, a["status"], b["status"]), (0, "running", "queued"), err)
        self.assertTrue(b["log"].startswith(other_dir))
        for run in (a, b):
            self.assertEqual(self.run_main("wait", "--id", run["id"], "--max-seconds", "10")[0], 0)

    def test_lock_path_ignores_environment_variables(self):
        with mock.patch.dict(os.environ, {"HOME": "/nowhere", "XDG_CACHE_HOME": "/nowhere"}):
            path = HOST_DIR()
        self.assertFalse(path.startswith("/nowhere"))
        self.assertTrue(path.endswith(os.path.join(".cache", "paseo-orchestration", "gate")))

    def test_parallel_slow_setup_skips_the_lock(self):
        self.write_setup(slow="true", parallelSlow=True)
        self.hold_slow_lock()
        self.assertNotEqual(self.start("slow")["status"], "queued")

    def test_fast_gates_never_wait_for_the_lock(self):
        self.write_setup(fast="true")
        self.hold_slow_lock()
        self.assertNotEqual(self.start("fast")["status"], "queued")

    def test_lock_held_by_a_dead_process_does_not_block(self):
        self.write_setup(slow="true")
        lock = os.path.join(gate.host_dir(), "slow.lock")
        os.makedirs(os.path.dirname(lock), exist_ok=True)
        holder = subprocess.Popen([sys.executable, "-c",
                                   "import fcntl, os, sys, time\n"
                                   f"fd = os.open({lock!r}, os.O_RDWR | os.O_CREAT)\n"
                                   "fcntl.flock(fd, fcntl.LOCK_EX)\n"
                                   "print('held', flush=True)\n"
                                   "time.sleep(60)\n"],
                                  stdout=subprocess.PIPE, text=True)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        holder.kill()
        holder.wait()
        holder.stdout.close()
        run = self.start("slow")
        self.assertNotEqual(run["status"], "queued")
        self.assertEqual(self.run_main("wait", "--id", run["id"], "--max-seconds", "10")[0], 0)

    def test_unreadable_holder_record_shows_none(self):
        self.assertIsNone(gate.queued_behind(os.path.join(self.tmp, "absent.lock")))
        path = os.path.join(self.tmp, "empty.lock")
        open(path, "w").close()
        self.assertIsNone(gate.queued_behind(path))


class Stop(GateTest):
    def test_stop_ends_a_running_run_failed_and_kills_its_command(self):
        pidfile = os.path.join(self.tmp, "cmd.pid")
        self.write_setup(fast=f"echo $$ > {pidfile}; sleep 30")
        run = self.start()
        cmd_pid = read_pid(pidfile)
        code, data, _ = self.run_main("stop", "--id", run["id"])
        self.assertEqual((code, data["status"], data["reason"]),
                         (1, "failed", "stopped by gate.py stop"))
        self.assertTrue(pid_gone(cmd_pid))

    def test_stop_a_queued_run(self):
        self.write_setup(slow="echo should-not-run")
        self.hold_slow_lock()
        run = self.start("slow")
        code, data, _ = self.run_main("stop", "--id", run["id"])
        self.assertEqual(code, 1)
        self.assertIn("before the command started", data["reason"])
        self.assertNotIn("should-not-run", slurp(run["log"]))

    def test_stop_a_finished_run_only_reports_it(self):
        self.write_setup(fast="true")
        run = self.start()
        self.run_main("wait", "--id", run["id"], "--max-seconds", "10")
        code, data, _ = self.run_main("stop", "--id", run["id"])
        self.assertEqual((code, data["status"]), (0, "passed"))

    def test_stop_escalates_to_sigkill_when_sigterm_is_ignored(self):
        self.write_setup(fast="trap '' TERM; while :; do sleep 0.1; done")
        run = self.start()
        time.sleep(0.2)
        with mock.patch.object(gate, "STOP_GRACE_SECONDS", 0.3):
            code, data, _ = self.run_main("stop", "--id", run["id"])
        self.assertEqual((code, data["status"]), (1, "failed"))
        self.assertIn("runner died", data["reason"])


class Supervise(GateTest):
    """The runner, in-process, so coverage sees it."""

    def make_run(self, command, lock=False, worktree=None):
        rid = gate.new_id(7, "slow" if lock else "fast")
        run_dir = os.path.join(self.setup_dir, "gate")
        os.makedirs(run_dir, exist_ok=True)
        path = os.path.join(run_dir, rid + ".json")
        os.close(gate.new_log(os.path.join(run_dir, rid + ".log")))
        gate.write_state(path, {
            "id": rid, "lane": 7, "gate": "slow" if lock else "fast", "command": command,
            "worktree": worktree or self.wt, "setup": self.setup_path,
            "log": os.path.join(run_dir, rid + ".log"), "lock": lock,
            "lockPath": os.path.join(gate.host_dir(), "slow.lock"), "status": "starting",
            "pid": None, "exitCode": None, "createdAt": gate.now(),
            "startedAt": None, "endedAt": None})
        return path

    def test_records_passed_and_failed(self):
        for command, code, status in (("true", 0, "passed"), ("exit 4", 4, "failed")):
            with self.subTest(command):
                path = self.make_run(command)
                self.assertEqual(gate.supervise(path), gate.EXIT[status])
                state = gate.read_state(path)
                self.assertEqual((state["status"], state["exitCode"], state["pid"]),
                                 (status, code, os.getpid()))
                self.assertLessEqual(state["startedAt"], state["endedAt"])
                self.assertFalse(gate.runner_alive(state["log"]))

    def test_records_the_signal_that_killed_the_command(self):
        path = self.make_run("kill -9 $$")
        self.assertEqual(gate.supervise(path), 1)
        self.assertEqual(gate.read_state(path)["reason"], "killed by signal 9")

    def test_signalling_a_gone_process_group_is_harmless(self):
        proc = subprocess.Popen(["true"], start_new_session=True)
        proc.wait()
        gate.signal_group(proc.pid, signal.SIGTERM)

    def test_records_queued_while_waiting_for_the_lock(self):
        fd = self.hold_slow_lock()
        path = self.make_run("true", lock=True)
        seen = []

        def peek_then_release():
            seen.append(gate.read_state(path)["status"])
            self.release(fd)

        timer = threading.Timer(0.3, peek_then_release)
        timer.start()
        self.assertEqual(gate.supervise(path), 0)
        timer.join()
        self.assertEqual(seen, ["queued"])

    def test_sigterm_while_queued_records_a_stop(self):
        self.hold_slow_lock()
        path = self.make_run("echo ran", lock=True)
        timer = threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM))
        timer.start()
        self.assertEqual(gate.supervise(path), 1)
        timer.join()
        state = gate.read_state(path)
        self.assertIn("before the command started", state["reason"])
        self.assertIsNone(state["exitCode"])
        self.assertIs(signal.getsignal(signal.SIGTERM), signal.SIG_DFL)

    def test_sigterm_while_running_records_a_stop(self):
        pidfile = os.path.join(self.tmp, "cmd.pid")
        path = self.make_run(f"echo $$ > {pidfile}; exec sleep 30")

        def stop():
            child = read_pid(pidfile)
            os.kill(os.getpid(), signal.SIGTERM)  # the runner: flags the stop
            os.kill(child, signal.SIGTERM)        # the command, as killpg would

        timer = threading.Timer(0.1, stop)
        timer.start()
        self.assertEqual(gate.supervise(path), 1)
        timer.join()
        state = gate.read_state(path)
        self.assertEqual((state["exitCode"], state["reason"]), (-15, "stopped by gate.py stop"))

    def test_command_does_not_inherit_a_blocked_sigterm(self):
        path = self.make_run("kill -TERM $$; echo survived")
        self.assertEqual(gate.supervise(path), 1)
        self.assertEqual(gate.read_state(path)["reason"], "killed by signal 15")
        self.assertNotIn("survived", slurp(gate.read_state(path)["log"]).splitlines())

    def test_sigterm_during_popen_is_held_until_the_child_is_known(self):
        """Reviewer: a stop landing between Popen and recording the child left it running."""
        real_popen = subprocess.Popen

        def popen_with_a_stop_mid_way(*args, **kwargs):
            os.kill(os.getpid(), signal.SIGTERM)  # blocked: delivered after the child is set
            return real_popen(*args, **kwargs)

        path = self.make_run("true")
        with mock.patch.object(gate.subprocess, "Popen", popen_with_a_stop_mid_way):
            self.assertEqual(gate.supervise(path), 1)
        state = gate.read_state(path)
        self.assertEqual((state["exitCode"], state["reason"]), (0, "stopped by gate.py stop"))
        self.assertIsInstance(state["childPid"], int)

    def test_missing_worktree_records_why(self):
        path = self.make_run("true", worktree=os.path.join(self.tmp, "gone"))
        self.assertEqual(gate.supervise(path), 1)
        self.assertIn("couldn't run the command", gate.read_state(path)["reason"])

    def test_main_dispatches_to_the_runner(self):
        path = self.make_run("true")
        self.assertEqual(gate.main(["_supervise", "--state", path]), 0)


class StateFiles(GateTest):
    def test_write_is_read_back_and_a_mismatch_fails(self):
        path = os.path.join(self.tmp, "s.json")
        gate.write_state(path, {"a": 1})
        self.assertEqual(gate.read_state(path), {"a": 1})
        with mock.patch.object(gate, "read_text", return_value="{}\n"):
            with self.assertRaises(gate.Fail) as cm:
                gate.write_state(path, {"a": 2})
        self.assertEqual(cm.exception.code, 3)

    def test_write_into_missing_directory_fails(self):
        with self.assertRaises(gate.Fail) as cm:
            gate.write_state(os.path.join(self.tmp, "no", "s.json"), {})
        self.assertEqual(cm.exception.code, 3)

    def test_read_end_of_missing_file_is_empty(self):
        self.assertEqual(gate.read_end(os.path.join(self.tmp, "nope"), 10), "")


class Counts(unittest.TestCase):
    def test_pytest_summary_lines(self):
        self.assertEqual(gate.parse_counts(PYTEST_LINE), {"passed": 3, "skipped": 1})
        self.assertEqual(gate.parse_counts("5 passed, 2 warnings in 0.05s"), {"passed": 5})
        self.assertEqual(gate.parse_counts("== 1 failed, 2 errors, 1 xfailed, 1 xpassed in 3.1s (0:00:03) =="),
                         {"failed": 3, "skipped": 1, "passed": 1})

    def test_cargo_sums_every_test_binary(self):
        text = ("test result: ok. 12 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out\n"
                "test result: FAILED. 3 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out\n")
        self.assertEqual(gate.parse_counts(text), {"passed": 15, "failed": 2, "skipped": 1})

    def test_jest_and_vitest_with_ansi_colors(self):
        jest = "Tests:       1 failed, 2 skipped, 12 passed, 15 total"
        self.assertEqual(gate.parse_counts(jest), {"failed": 1, "skipped": 2, "passed": 12})
        vitest = "      \x1b[2mTests\x1b[22m  \x1b[1m\x1b[32m12 passed\x1b[39m\x1b[22m | 1 failed\x1b[90m (13)\x1b[39m"
        self.assertEqual(gate.parse_counts(vitest), {"passed": 12, "failed": 1})

    def test_unknown_output_has_no_counts(self):
        self.assertIsNone(gate.parse_counts("ok\nall good, 3 files in 0.2s\nno tests ran in 0.01s\n"))


class Teardown(GateTest):
    def teardown(self, *extra):
        return self.run_main("teardown", "--setup", self.setup_path, "--lane", "7",
                             "--worktree", self.wt, *extra)

    def test_evidence_runs_before_and_after_teardown_and_both_print(self):
        os.mkdir(os.path.join(self.wt, "res"))
        for n in range(2):
            open(os.path.join(self.wt, "res", str(n)), "w").close()
        self.write_setup(teardown="rm res/*; echo torn-$PASEO_ORCH_LANE",
                         cleanupEvidence="echo containers=$(ls res | wc -l | tr -d ' ')")
        code, data, _ = self.teardown()
        self.assertEqual(code, 0)
        self.assertEqual(data["evidenceBefore"], {"exitCode": 0, "output": ["containers=2"]})
        self.assertEqual(data["teardown"], {"exitCode": 0, "output": ["torn-7"]})
        self.assertEqual(data["evidenceAfter"], {"exitCode": 0, "output": ["containers=0"]})
        log = slurp(data["log"])
        self.assertLess(log.index("containers=2"), log.index("torn-7"))
        self.assertLess(log.index("torn-7"), log.index("containers=0"))

    def test_failing_teardown_exits_1_and_still_shows_evidence_after(self):
        self.write_setup(teardown="echo nope; exit 5", cleanupEvidence="echo n=1")
        code, data, _ = self.teardown()
        self.assertEqual((code, data["teardown"]["exitCode"]), (1, 5))
        self.assertEqual(data["evidenceAfter"]["output"], ["n=1"])

    def test_teardown_without_evidence(self):
        self.write_setup(teardown="echo done", cleanupEvidence=None)
        code, data, _ = self.teardown()
        self.assertEqual((code, sorted(data)), (0, ["log", "teardown"]))

    def test_nothing_configured_says_so(self):
        self.write_setup(fast="true")
        code, data, _ = self.teardown()
        self.assertEqual((code, data["teardown"]), (0, None))
        self.assertFalse(os.path.exists(os.path.join(self.setup_dir, "gate")))

    def test_timeout_kills_the_step_and_skips_the_rest(self):
        pidfile = os.path.join(self.tmp, "td.pid")
        self.write_setup(teardown=f"echo $$ > {pidfile}; sleep 30", cleanupEvidence="echo n=1")
        code, data, _ = self.teardown("--max-seconds", "0.5")
        self.assertEqual(code, 1)
        self.assertTrue(data["teardown"]["timedOut"])
        self.assertEqual(data["evidenceAfter"], {"exitCode": None, "timedOut": True, "output": []})
        self.assertTrue(pid_gone(read_pid(pidfile)))

    def test_step_leaving_a_background_process_does_not_hold_teardown(self):
        """Reviewer: a leftover process holding stdout made a 3 s limit take 20 s."""
        pidfile = os.path.join(self.tmp, "bg.pid")
        self.write_setup(teardown=f"sleep 20 & echo $! > {pidfile}; echo done", cleanupEvidence=None)
        began = time.monotonic()
        code, data, _ = self.teardown("--max-seconds", "3")
        elapsed = time.monotonic() - began
        bg = read_pid(pidfile)
        os.kill(bg, signal.SIGKILL)
        self.assertTrue(pid_gone(bg))
        self.assertEqual((code, data["teardown"]), (0, {"exitCode": 0, "output": ["done"]}))
        self.assertLess(elapsed, 2)

    def test_step_that_deletes_the_log_still_prints_json(self):
        self.write_setup(teardown="rm ../pi/gate/*-teardown-*.log; echo gone", cleanupEvidence=None)
        code, data, _ = self.teardown()
        self.assertEqual((code, data["teardown"]), (0, {"exitCode": 0, "output": []}))

    def test_bad_values_exit_2(self):
        self.write_setup(teardown=5)
        self.assertEqual(self.teardown()[0], 2)
        self.write_setup(teardown="true")
        self.assertEqual(self.teardown("--max-seconds", "0")[0], 2)
        self.assertEqual(self.teardown("--max-seconds", "600")[0], 2)

    def test_step_that_cannot_launch_is_reported(self):
        self.write_setup(teardown="true")
        with mock.patch.object(gate.subprocess, "Popen", side_effect=OSError("no shell")):
            code, data, _ = self.teardown()
        self.assertEqual((code, data["teardown"]["error"]), (1, "no shell"))

    def test_unwritable_setup_directory_exits_3(self):
        self.write_setup(teardown="true")
        os.chmod(self.setup_dir, 0o500)
        try:
            self.assertEqual(self.teardown()[0], 3)
        finally:
            os.chmod(self.setup_dir, 0o700)


if __name__ == "__main__":
    unittest.main()
