#!/usr/bin/env python3
"""Tests for run_tests.py.  Run:  python3 -m unittest -v test_run_tests.py  (from this dir)

`start` launches a real detached runner process; the runner's own code is
covered by calling rt.supervise() in-process (see Supervise). Every test runs
with a fake `paseo` first on PATH and a fake $PASEO_AGENT_ID, so no test can
message a real agent.
"""
import contextlib
import fcntl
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

import run_tests as rt

HERE = os.path.dirname(os.path.abspath(__file__))

HOST_DIR = rt.host_dir  # the real one, before tests patch it
PYTEST_LINE = "=========== 3 passed, 1 skipped in 0.21s ==========="
AGENT = "11111111-2222-3333-4444-555555555555"
# Logs each call's arguments, one line per call (with PASEO_AGENT_ID, which must be unset).
FAKE_PASEO = """#!/bin/sh
echo "agent-env=${PASEO_AGENT_ID:-unset} $*" >> "$FAKE_PASEO_LOG"
case "$1" in
  inspect)
    case "$FAKE_PASEO_AGENT" in
      archived) echo '{"Id": "x", "Archived": true}' ;;
      gone) echo '{"error": {"code": "AGENT_NOT_FOUND"}}'; exit 1 ;;
      broken) echo 'daemon down' >&2; exit 1 ;;
      *) echo '{"Id": "x", "Archived": false}' ;;
    esac ;;
  send)
    [ "$FAKE_PASEO_SEND" = fail ] && { echo 'send refused' >&2; exit 1; }
    exit 0 ;;
esac
"""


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


class RunTestsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="run_tests-test-")
        self.wt = os.path.join(self.tmp, "wt")
        os.mkdir(self.wt)
        self.setup_dir = os.path.join(self.tmp, "pi")
        os.mkdir(self.setup_dir)
        self.setup_path = os.path.join(self.setup_dir, "setup.json")
        self.host = os.path.join(self.tmp, "cache")
        for name, value in (("HANDSHAKE_POLL", 0.01), ("host_dir", lambda: self.host)):
            p = mock.patch.object(rt, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.held = []
        # A fake paseo first on PATH, inherited by every runner: no test can message a real agent.
        bindir = os.path.join(self.tmp, "bin")
        os.mkdir(bindir)
        with open(os.path.join(bindir, "paseo"), "w") as f:
            f.write(FAKE_PASEO)
        os.chmod(os.path.join(bindir, "paseo"), 0o755)
        self.paseo_log = os.path.join(self.tmp, "paseo.log")
        env = mock.patch.dict(os.environ, {"PATH": bindir + os.pathsep + os.environ.get("PATH", ""),
                                           "PASEO_AGENT_ID": AGENT, "FAKE_PASEO_LOG": self.paseo_log,
                                           "FAKE_PASEO_AGENT": "live", "FAKE_PASEO_SEND": "ok"})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        for fd in self.held:
            os.close(fd)
        run_dir = os.path.join(self.setup_dir, "run_tests")
        for name in os.listdir(run_dir) if os.path.isdir(run_dir) else []:
            if name.endswith(".json"):
                try:
                    state = load(os.path.join(run_dir, name))
                except ValueError:
                    continue
                if state.get("pid") and rt.runner_alive(state["log"]):
                    rt.signal_group(state["pid"], signal.SIGKILL)
                    pid_gone(state["pid"])
        shutil.rmtree(self.tmp, ignore_errors=True)

    # helpers
    def write_setup(self, **gates):
        with open(self.setup_path, "w") as f:
            json.dump({"gates": gates}, f)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = rt.main(list(argv))
        text = out.getvalue().strip()
        try:
            data = json.loads(text) if text else None
        except ValueError:
            data = text
        return code, data, err.getvalue()

    def wait(self, rid, seconds=10, woken=False):
        """Poll `status` until the run ends (and, with woken, until its wake settles)."""
        deadline = time.monotonic() + seconds
        while True:
            code, data, err = self.run_main("status", "--id", rid)
            done = data["status"] in rt.FINAL and (not woken or data["wake"] != "pending")
            if done or time.monotonic() >= deadline:
                return code, data, err
            time.sleep(0.02)

    def paseo_calls(self):
        try:
            return slurp(self.paseo_log).splitlines()
        except FileNotFoundError:
            return []

    def start(self, kind="fast", lane=7, expect=0):
        code, data, err = self.run_main("start", "--setup", self.setup_path, "--lane", str(lane),
                                        "--gate", kind, "--worktree", self.wt)
        self.assertEqual(code, expect, err)
        return data

    def state_path(self, rid):
        return os.path.join(self.setup_dir, "run_tests", rid + ".json")

    def hold_slow_lock(self, holder_id="3-slow-20261216T000000Z-abcdef"):
        path = os.path.join(rt.host_dir(), "slow.lock")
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


class Start(RunTestsTest):
    def test_start_returns_at_once_and_wait_reports_passed_with_counts(self):
        self.write_setup(fast=f"echo hello; echo '{PYTEST_LINE}'")
        started = self.start()
        self.assertEqual(set(started), {"id", "status", "log"})
        self.assertRegex(started["id"], r"^7-fast-")
        code, data, _ = self.wait(started["id"])
        self.assertEqual(code, 0)
        self.assertEqual(data["status"], "passed")
        self.assertEqual(data["exitCode"], 0)
        self.assertEqual(data["counts"], {"passed": 3, "skipped": 1})
        self.assertEqual(data["log"], started["log"])
        self.assertNotIn("tail", data)
        self.assertIn("hello", slurp(started["log"]))

    def test_every_run_gets_a_new_log(self):
        """cobrowser: a reused log nearly produced a false green."""
        self.write_setup(fast="echo run-$PASEO_ORCH_TEST_RUN")
        a, b = self.start(), self.start()
        for run in (a, b):
            self.wait(run["id"])
        self.assertNotEqual(a["log"], b["log"])
        self.assertNotIn(a["id"], slurp(b["log"]))
        self.assertIn(b["id"], slurp(b["log"]))

    def test_runner_outlives_its_caller(self):
        """The caller's whole process group is killed once start returns, like a turn ending."""
        self.write_setup(fast="sleep 1; echo survived")
        wrapper = ("import importlib.util, sys\n"
                   f"s = importlib.util.spec_from_file_location('g', {os.path.join(HERE, 'run_tests.py')!r})\n"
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
        rt.signal_group(caller.pid, signal.SIGKILL)
        code, data, _ = self.wait(run["id"])
        self.assertEqual(code, 0)
        self.assertIn("survived", slurp(run["log"]))
        self.assertGreater(load(self.state_path(run["id"]))["endedAt"], gone_at)

    def test_existing_log_is_never_reused(self):
        self.write_setup(fast="true")
        rid = "7-fast-20261216T000000Z-000000"
        os.makedirs(os.path.join(self.setup_dir, "run_tests"))
        log = os.path.join(self.setup_dir, "run_tests", rid + ".log")
        with open(log, "w") as f:
            f.write("old green output\n")
        with mock.patch.object(rt, "new_id", return_value=rid):
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        self.assertEqual(code, 3)
        self.assertIn("can't create a new log", err)
        self.assertEqual(slurp(log), "old green output\n")

    def test_command_runs_detached_in_worktree_with_lane_env(self):
        self.write_setup(fast='pwd; echo "lane=$PASEO_ORCH_LANE run=$PASEO_ORCH_TEST_RUN"; '
                              'cat && echo stdin-empty; '
                              'python3 -c "import os; print(\'sid\', os.getsid(0))"')
        run = self.start()
        self.wait(run["id"])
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
        self.wait(run["id"])
        self.assertIn(os.path.realpath(self.wt) + "\n", slurp(run["log"]))

    def test_records_the_commit_it_tested_and_whether_the_tree_was_dirty(self):
        self.write_setup(fast="true")
        git = ["git", "-C", self.wt, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "init", "-q", self.wt], check=True)
        subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "c"], check=True)
        head = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()
        _, clean, _ = self.wait(self.start()["id"])
        self.assertEqual((clean["head"], clean["dirty"]), (head, False))
        with open(os.path.join(self.wt, "new.txt"), "w") as f:
            f.write("untracked\n")
        _, dirty, _ = self.wait(self.start()["id"])
        self.assertEqual((dirty["head"], dirty["dirty"]), (head, True))

    def test_no_commit_is_recorded_outside_git(self):
        self.write_setup(fast="true")
        _, data, _ = self.wait(self.start()["id"])
        self.assertNotIn("head", data)
        self.assertNotIn("dirty", data)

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
        with mock.patch.object(rt.subprocess, "run", side_effect=FileNotFoundError("git")):
            with self.assertRaises(rt.Fail):
                rt.resolve_worktree(None)

    def test_lane_must_be_positive(self):
        self.write_setup(fast="true")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            rt.main(["start", "--setup", self.setup_path, "--lane", "0", "--gate", "fast"])

    def test_runner_that_exits_before_starting_fails_with_exit_3(self):
        self.write_setup(fast="true")
        with mock.patch.object(rt, "supervisor_argv",
                               return_value=["/bin/sh", "-c", "echo boom; exit 1"]):
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        self.assertEqual(code, 3)
        self.assertIn("didn't start", err)
        self.assertIn("boom", err)
        rid = os.listdir(os.path.join(rt.host_dir(), "runs"))[0]
        code, data, _ = self.run_main("status", "--id", rid)
        self.assertEqual((code, data["status"], data["reason"]), (1, "failed", "runner didn't start"))
        self.assertEqual(data["wake"], "off")  # the caller saw the failure: nobody waits for a wake

    def test_runner_that_hangs_before_starting_is_killed(self):
        self.write_setup(fast="true")
        pidfile = os.path.join(self.tmp, "hang.pid")
        argv = ["/bin/sh", "-c", f"echo $$ > {pidfile}; exec sleep 30"]
        with mock.patch.object(rt, "supervisor_argv", return_value=argv), \
                mock.patch.object(rt, "HANDSHAKE_SECONDS", 0.3):
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        self.assertEqual(code, 3, err)
        self.assertTrue(pid_gone(read_pid(pidfile)))

    def test_launch_failure_exits_3(self):
        self.write_setup(fast="true")
        with mock.patch.object(rt, "supervisor_argv", return_value=["/nonexistent/python"]):
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        self.assertEqual(code, 3)
        self.assertIn("can't launch the runner", err)
        rid = os.listdir(os.path.join(rt.host_dir(), "runs"))[0]
        _, data, _ = self.run_main("status", "--id", rid)
        self.assertEqual((data["status"], data["wake"]), ("failed", "off"))
        self.assertIn("runner didn't launch", data["reason"])

    def test_runner_starts_outside_the_callers_directory(self):
        """Reviewer: paseo crashes when its cwd was removed, and the lead's worktree can be."""
        self.write_setup(fast="true")
        real_popen = subprocess.Popen
        seen = []

        def spy(argv, *args, **kwargs):
            if "_supervise" in argv:  # not the git calls that record the worktree's commit
                seen.append(kwargs.get("cwd"))
            return real_popen(argv, *args, **kwargs)

        with mock.patch.object(rt.subprocess, "Popen", spy):
            run = self.start()
        self.assertEqual(seen, ["/"])
        self.wait(run["id"], woken=True)

    def test_unwritable_setup_directory_exits_3(self):
        self.write_setup(fast="true")
        os.chmod(self.setup_dir, 0o500)
        try:
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        finally:
            os.chmod(self.setup_dir, 0o700)
        self.assertEqual(code, 3, err)


class Status(RunTestsTest):
    def test_status_returns_75_while_running_then_0(self):
        self.write_setup(fast="sleep 1")
        run = self.start()
        code, data, _ = self.run_main("status", "--id", run["id"])
        self.assertEqual((code, data["status"]), (75, "running"))
        self.assertNotIn("exitCode", data)
        code, data, _ = self.wait(run["id"])
        self.assertEqual((code, data["status"]), (0, "passed"))

    def test_status_needs_an_id_or_a_setup(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            rt.main(["status"])

    def test_wait_is_gone(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            rt.main(["wait", "--id", "7-fast-20261216T000000Z-000000"])

    def test_unknown_and_malformed_ids_exit_2(self):
        code, _, err = self.run_main("status", "--id", "7-fast-20261216T000000Z-000000")
        self.assertEqual((code, "unknown run" in err), (2, True))
        code, _, err = self.run_main("status", "--id", "../../etc/passwd")
        self.assertEqual((code, "not a run ID" in err), (2, True))

    def test_failed_run_reports_exit_code_counts_and_tail(self):
        self.write_setup(fast="echo 'FAILED test_x'; echo '== 1 failed, 2 passed in 0.5s =='; exit 3")
        run = self.start()
        code, data, _ = self.wait(run["id"])
        self.assertEqual((code, data["status"], data["exitCode"]), (1, "failed", 3))
        self.assertEqual(data["counts"], {"failed": 1, "passed": 2})
        self.assertIn("FAILED test_x", data["tail"])
        self.assertNotIn("reason", data)

    def test_command_killed_by_signal_reports_it(self):
        self.write_setup(fast="kill -9 $$")
        run = self.start()
        code, data, _ = self.wait(run["id"])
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
        self.assertEqual(data["wake"], "failed")
        self.assertIn("runner died before the agent was woken", data["wakeReason"])
        self.assertTrue(pid_gone(cmd_pid))
        self.assertEqual(self.wait(other["id"])[0], 0)

    def test_orphan_check_never_signals_a_stranger(self):
        self.assertFalse(rt.kill_orphans({"pid": 123}))
        with mock.patch.object(rt.os, "getpgid", return_value=999), \
                mock.patch.object(rt.os, "killpg") as killpg:
            self.assertFalse(rt.kill_orphans({"pid": 123, "childPid": 456}))
        killpg.assert_not_called()
        with mock.patch.object(rt.os, "getpgid", side_effect=ProcessLookupError):
            self.assertFalse(rt.kill_orphans({"pid": 123, "childPid": 456}))

    def test_signalling_a_group_we_may_not_signal_is_harmless(self):
        with mock.patch.object(rt.os, "killpg", side_effect=PermissionError):
            self.assertFalse(rt.signal_group(123, signal.SIGTERM))

    def test_a_run_whose_runner_has_not_locked_yet_is_still_starting(self):
        """Reviewer: status in the first milliseconds called a brand-new run failed."""
        fresh = {"status": "starting", "log": "/x", "wake": "pending", "createdAt": rt.now()}
        with mock.patch.object(rt, "read_state", return_value=dict(fresh)), \
                mock.patch.object(rt, "runner_alive", return_value=False):
            self.assertEqual(rt.current("/x")["status"], "starting")
        stale = dict(fresh, createdAt=rt.now() - 60)
        with mock.patch.object(rt, "read_state", return_value=dict(stale)), \
                mock.patch.object(rt, "runner_alive", return_value=False):
            self.assertEqual((rt.current("/x")["status"], rt.current("/x")["wake"]), ("failed", "failed"))

    def test_run_that_finishes_between_checks_is_not_called_dead(self):
        running = {"status": "running", "log": "/x"}
        passed = {"status": "passed", "log": "/x"}
        with mock.patch.object(rt, "read_state", side_effect=[running, passed]), \
                mock.patch.object(rt, "runner_alive", return_value=False):
            self.assertEqual(rt.current("/x")["status"], "passed")

    def test_missing_log_means_dead(self):
        self.assertFalse(rt.runner_alive(os.path.join(self.tmp, "nope.log")))

    def test_corrupt_state_exits_2(self):
        self.write_setup(fast="true")
        run = self.start()
        self.wait(run["id"], woken=True)  # else the runner's last save can overwrite the garbage
        with open(self.state_path(run["id"]), "w") as f:
            f.write("{garbage")
        code, _, err = self.run_main("status", "--id", run["id"])
        self.assertEqual((code, "can't read run state" in err), (2, True))


class SlowLock(RunTestsTest):
    def test_slow_gate_queues_behind_the_holder_then_runs(self):
        self.write_setup(slow="echo slow-ran")
        fd = self.hold_slow_lock()
        run = self.start("slow")
        self.assertEqual(run["status"], "queued")
        code, data, _ = self.run_main("status", "--id", run["id"])
        self.assertEqual((code, data["status"]), (75, "queued"))
        self.assertEqual(data["queuedBehind"], "3-slow-20261216T000000Z-abcdef")
        self.release(fd)
        code, data, _ = self.wait(run["id"])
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
            self.assertEqual(self.wait(run["id"])[0], 0)
        sa, sb = (load(self.state_path(r["id"])) for r in (a, b))
        self.assertLessEqual(sa["endedAt"], sb["startedAt"])
        # The holder record stays until the next holder overwrites it.
        self.assertIn(b["id"], slurp(os.path.join(rt.host_dir(), "slow.lock")))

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
            self.assertEqual(self.wait(run["id"])[0], 0)

    def test_lock_path_ignores_environment_variables(self):
        with mock.patch.dict(os.environ, {"HOME": "/nowhere", "XDG_CACHE_HOME": "/nowhere"}):
            path = HOST_DIR()
        self.assertFalse(path.startswith("/nowhere"))
        self.assertTrue(path.endswith(os.path.join(".cache", "paseo-orchestration", "run_tests")))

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
        lock = os.path.join(rt.host_dir(), "slow.lock")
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
        self.assertEqual(self.wait(run["id"])[0], 0)

    def test_unreadable_holder_record_shows_none(self):
        self.assertIsNone(rt.queued_behind(os.path.join(self.tmp, "absent.lock")))
        path = os.path.join(self.tmp, "empty.lock")
        open(path, "w").close()
        self.assertIsNone(rt.queued_behind(path))


class Stop(RunTestsTest):
    def test_stop_ends_a_running_run_failed_and_kills_its_command(self):
        pidfile = os.path.join(self.tmp, "cmd.pid")
        self.write_setup(fast=f"echo $$ > {pidfile}; sleep 30")
        run = self.start()
        cmd_pid = read_pid(pidfile)
        code, data, _ = self.run_main("stop", "--id", run["id"])
        self.assertEqual((code, data["status"], data["reason"]),
                         (1, "failed", "stopped by run_tests.py stop"))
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
        self.wait(run["id"])
        code, data, _ = self.run_main("stop", "--id", run["id"])
        self.assertEqual((code, data["status"]), (0, "passed"))

    def test_stop_escalates_to_sigkill_when_sigterm_is_ignored_and_still_wakes(self):
        """Reviewer: the SIGKILL used to hit the runner too, so the agent was never woken."""
        self.write_setup(fast="trap '' TERM; while :; do sleep 0.1; done")
        with mock.patch.object(rt, "STOP_GRACE_SECONDS", 0.3):
            run = self.start()  # the grace period is recorded with the run
            time.sleep(0.2)
            code, data, _ = self.run_main("stop", "--id", run["id"])
        self.assertEqual((code, data["status"], data["exitCode"]), (1, "failed", -9))
        self.assertEqual(data["reason"], "stopped by run_tests.py stop")
        _, data, _ = self.wait(run["id"], woken=True)
        self.assertEqual(data["wake"], "delivered")

    def test_a_runner_that_will_not_finish_is_killed_with_its_command(self):
        pidfile = os.path.join(self.tmp, "cmd.pid")
        self.write_setup(fast=f"echo $$ > {pidfile}; exec sleep 30")
        run = self.start()
        cmd_pid = read_pid(pidfile)
        runner_pid = load(self.state_path(run["id"]))["pid"]
        os.kill(runner_pid, signal.SIGSTOP)  # wedged: it can't act on the stop
        with mock.patch.object(rt, "STOP_EXTRA_SECONDS", 0.3):
            code, data, _ = self.run_main("stop", "--id", run["id"])
        self.assertEqual(code, 1)
        self.assertIn("runner died", data["reason"])
        self.assertTrue(pid_gone(cmd_pid))


class Supervise(RunTestsTest):
    """The runner, in-process, so coverage sees it."""

    def make_run(self, command, lock=False, worktree=None):
        rid = rt.new_id(7, "slow" if lock else "fast")
        run_dir = os.path.join(self.setup_dir, "run_tests")
        os.makedirs(run_dir, exist_ok=True)
        path = os.path.join(run_dir, rid + ".json")
        os.close(rt.new_log(os.path.join(run_dir, rid + ".log")))
        rt.write_state(path, {
            "id": rid, "lane": 7, "gate": "slow" if lock else "fast", "command": command,
            "worktree": worktree or self.wt, "setup": self.setup_path,
            "log": os.path.join(run_dir, rid + ".log"), "lock": lock,
            "lockPath": os.path.join(rt.host_dir(), "slow.lock"), "status": "starting",
            "pid": None, "exitCode": None, "createdAt": rt.now(),
            "startedAt": None, "endedAt": None})
        return path

    def test_records_passed_and_failed(self):
        for command, code, status in (("true", 0, "passed"), ("exit 4", 4, "failed")):
            with self.subTest(command):
                path = self.make_run(command)
                self.assertEqual(rt.supervise(path), rt.EXIT[status])
                state = rt.read_state(path)
                self.assertEqual((state["status"], state["exitCode"], state["pid"]),
                                 (status, code, os.getpid()))
                self.assertLessEqual(state["startedAt"], state["endedAt"])
                self.assertFalse(rt.runner_alive(state["log"]))

    def test_records_the_signal_that_killed_the_command(self):
        path = self.make_run("kill -9 $$")
        self.assertEqual(rt.supervise(path), 1)
        self.assertEqual(rt.read_state(path)["reason"], "killed by signal 9")

    def test_signalling_a_gone_process_group_is_harmless(self):
        proc = subprocess.Popen(["true"], start_new_session=True)
        proc.wait()
        rt.signal_group(proc.pid, signal.SIGTERM)

    def test_records_queued_while_waiting_for_the_lock(self):
        fd = self.hold_slow_lock()
        path = self.make_run("true", lock=True)
        seen = []

        def peek_then_release():
            seen.append(rt.read_state(path)["status"])
            self.release(fd)

        timer = threading.Timer(0.3, peek_then_release)
        timer.start()
        self.assertEqual(rt.supervise(path), 0)
        timer.join()
        self.assertEqual(seen, ["queued"])

    def test_sigterm_while_queued_records_a_stop(self):
        self.hold_slow_lock()
        path = self.make_run("echo ran", lock=True)
        timer = threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM))
        timer.start()
        self.assertEqual(rt.supervise(path), 1)
        timer.join()
        state = rt.read_state(path)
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
        self.assertEqual(rt.supervise(path), 1)
        timer.join()
        state = rt.read_state(path)
        self.assertEqual((state["exitCode"], state["reason"]), (-15, "stopped by run_tests.py stop"))

    def test_sigterm_ignored_by_the_command_is_escalated_by_the_runner(self):
        path = self.make_run("trap '' TERM; while :; do sleep 0.05; done")
        state = rt.read_state(path)
        state["stopGrace"] = 0.3
        rt.write_state(path, state)
        timer = threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM))
        timer.start()
        began = time.monotonic()
        self.assertEqual(rt.supervise(path), 1)
        timer.join()
        state = rt.read_state(path)
        self.assertEqual((state["exitCode"], state["reason"]), (-9, "stopped by run_tests.py stop"))
        self.assertLess(time.monotonic() - began, 3)

    def test_a_second_stop_does_not_restart_the_grace_period(self):
        path = self.make_run("trap '' TERM; while :; do sleep 0.05; done")
        state = rt.read_state(path)
        state["stopGrace"] = 0.5
        rt.write_state(path, state)
        timers = [threading.Timer(t, os.kill, (os.getpid(), signal.SIGTERM)) for t in (0.2, 0.5)]
        for t in timers:
            t.start()
        began = time.monotonic()
        self.assertEqual(rt.supervise(path), 1)
        for t in timers:
            t.join()
        self.assertEqual(rt.read_state(path)["exitCode"], -9)
        self.assertLess(time.monotonic() - began, 1.2)

    def test_command_does_not_inherit_a_blocked_sigterm(self):
        path = self.make_run("kill -TERM $$; echo survived")
        self.assertEqual(rt.supervise(path), 1)
        self.assertEqual(rt.read_state(path)["reason"], "killed by signal 15")
        self.assertNotIn("survived", slurp(rt.read_state(path)["log"]).splitlines())

    def test_sigterm_during_popen_is_held_until_the_child_is_known(self):
        """Reviewer: a stop landing between Popen and recording the child left it running."""
        real_popen = subprocess.Popen

        def popen_with_a_stop_mid_way(*args, **kwargs):
            os.kill(os.getpid(), signal.SIGTERM)  # blocked: delivered after the child is set
            return real_popen(*args, **kwargs)

        path = self.make_run("true")
        with mock.patch.object(rt.subprocess, "Popen", popen_with_a_stop_mid_way):
            self.assertEqual(rt.supervise(path), 1)
        state = rt.read_state(path)
        self.assertEqual((state["exitCode"], state["reason"]), (-15, "stopped by run_tests.py stop"))
        self.assertIsInstance(state["childPid"], int)

    def test_missing_worktree_records_why(self):
        path = self.make_run("true", worktree=os.path.join(self.tmp, "gone"))
        self.assertEqual(rt.supervise(path), 1)
        self.assertIn("couldn't run the command", rt.read_state(path)["reason"])

    def test_wakes_the_agent_after_recording_the_end_and_ignores_a_late_stop(self):
        path = self.make_run("true")
        state = rt.read_state(path)
        state.update(agent=AGENT, wake="pending")
        rt.write_state(path, state)
        self.addCleanup(signal.signal, signal.SIGTERM, signal.SIG_DFL)
        self.assertEqual(rt.supervise(path), 0)
        self.assertEqual(rt.read_state(path)["wake"], "delivered")
        self.assertIs(signal.getsignal(signal.SIGTERM), signal.SIG_IGN)
        self.assertEqual(len([c for c in self.paseo_calls() if " send " in c]), 1)

    def test_main_dispatches_to_the_runner(self):
        path = self.make_run("true")
        self.assertEqual(rt.main(["_supervise", "--state", path]), 0)


class Wake(RunTestsTest):
    def sends(self):
        return [c for c in self.paseo_calls() if " send " in c]

    def test_the_end_of_a_run_wakes_the_agent_with_a_pointer_to_the_result(self):
        self.write_setup(fast=f"echo '{PYTEST_LINE}'")
        run = self.start()
        code, data, _ = self.wait(run["id"], woken=True)
        self.assertEqual((code, data["agent"], data["wake"]), (0, AGENT, "delivered"))
        calls = self.paseo_calls()
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0].startswith(f"agent-env=unset inspect {AGENT} --json"))
        send = calls[1]
        self.assertTrue(send.startswith(f"agent-env=unset send {AGENT} --behavior queue --no-wait --prompt "))
        self.assertIn("run_tests.py: lane 7 fast gate passed (exit 0; 3 passed, 1 skipped; ", send)
        self.assertIn(f"Result: python3 {os.path.join(HERE, 'run_tests.py')} status --id {run['id']}", send)
        self.assertEqual(load(self.state_path(run["id"]))["message"], send.split("--prompt ", 1)[1])
        self.assertIn(f"woke {AGENT} (attempt 1)", slurp(run["log"]))

    def test_a_stopped_run_still_wakes_the_agent(self):
        self.write_setup(fast="sleep 30")
        run = self.start()
        self.run_main("stop", "--id", run["id"])
        _, data, _ = self.wait(run["id"], woken=True)
        self.assertEqual(data["wake"], "delivered")
        # The stop can land before or after the command starts (exit -15, or no exit code).
        self.assertIn("fast gate failed (", self.sends()[0])
        self.assertIn("stopped by run_tests.py stop", self.sends()[0])

    def test_agent_flag_overrides_the_environment(self):
        other = "99999999-8888-7777-6666-555555555555"
        self.write_setup(fast="true")
        code, run, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                       "--gate", "fast", "--worktree", self.wt, "--agent", other)
        self.assertEqual(code, 0, err)
        _, data, _ = self.wait(run["id"], woken=True)
        self.assertEqual((data["agent"], data["wake"]), (other, "delivered"))
        self.assertIn(f"send {other} ", self.sends()[0])

    def test_no_wake_messages_nobody(self):
        self.write_setup(fast="true")
        code, run, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                       "--gate", "fast", "--worktree", self.wt, "--no-wake")
        self.assertEqual(code, 0, err)
        _, data, _ = self.wait(run["id"])
        self.assertEqual((data["agent"], data["wake"]), (None, "off"))
        self.assertTrue(pid_gone(load(self.state_path(run["id"]))["pid"]))
        self.assertEqual(self.paseo_calls(), [])

    def test_start_refuses_without_an_agent_to_wake(self):
        self.write_setup(fast="true")
        with mock.patch.dict(os.environ):
            del os.environ["PASEO_AGENT_ID"]
            code, _, err = self.run_main("start", "--setup", self.setup_path, "--lane", "7",
                                         "--gate", "fast", "--worktree", self.wt)
        self.assertEqual(code, 2)
        self.assertIn("no agent to wake", err)
        self.assertFalse(os.path.exists(os.path.join(self.setup_dir, "run_tests")))

    def test_agent_and_no_wake_are_exclusive(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            rt.main(["start", "--setup", self.setup_path, "--lane", "7", "--gate", "fast",
                     "--agent", AGENT, "--no-wake"])

    def test_an_archived_or_gone_agent_is_never_messaged(self):
        """Messaging an archived agent revives it (R1), so the wake is skipped."""
        self.write_setup(fast="true")
        for kind, reason in (("archived", "archived"), ("gone", "isn't in Paseo")):
            with self.subTest(kind), mock.patch.dict(os.environ, {"FAKE_PASEO_AGENT": kind}):
                run = self.start()
                _, data, _ = self.wait(run["id"], woken=True)
                self.assertEqual(data["wake"], "skipped")
                self.assertIn(reason, data["wakeReason"])
                self.assertIn("not waking", slurp(run["log"]))
        self.assertEqual(self.sends(), [])

    def test_a_runner_that_dies_before_waking_reports_the_wake_failed(self):
        state = {"status": "passed", "log": "/x", "wake": "pending"}
        with mock.patch.object(rt, "read_state", side_effect=[dict(state), dict(state)]), \
                mock.patch.object(rt, "runner_alive", return_value=False):
            got = rt.current("/x")
        self.assertEqual((got["status"], got["wake"]), ("passed", "failed"))
        with mock.patch.object(rt, "read_state", return_value=dict(state)), \
                mock.patch.object(rt, "runner_alive", return_value=True):
            self.assertEqual(rt.current("/x")["wake"], "pending")  # still trying


class WakeInProcess(RunTestsTest):
    """wake() and its helpers in-process, with a scripted paseo and no real sleeping."""

    def ended_run(self, **extra):
        log = os.path.join(self.tmp, "run.log")
        with open(log, "w") as f:
            f.write(PYTEST_LINE + "\n")
        state = {"id": "7-fast-20261216T000000Z-abcdef", "lane": 7, "gate": "fast",
                 "status": "passed", "exitCode": 0, "createdAt": 1000.0, "endedAt": 1063.0,
                 "log": log, "agent": AGENT, "wake": "pending"}
        state.update(extra)
        path = os.path.join(self.tmp, "run.json")
        rt.write_state(path, state)
        fd = os.open(log, os.O_WRONLY | os.O_APPEND)
        self.addCleanup(os.close, fd)
        return state, path, fd

    def scripted(self, *answers):
        """A runner that answers each paseo call with the next (returncode, stdout, stderr) or exception."""
        calls = []
        queue = list(answers)

        def runner(argv, **kwargs):
            calls.append((argv, kwargs["env"]))
            answer = queue.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            return subprocess.CompletedProcess(argv, answer[0], answer[1], answer[2])
        return runner, calls

    LIVE = (0, '{"Archived": false}', "")

    def test_failed_sends_are_retried_with_backoff_then_delivered(self):
        state, path, fd = self.ended_run()
        runner, calls = self.scripted(self.LIVE, (1, "", "busy"), (1, "", "daemon down"),
                                      self.LIVE, (0, "", ""))
        slept = []
        rt.wake(state, path, fd, sleep=slept.append, runner=runner)
        self.assertEqual(slept, [5, 20])
        self.assertEqual(rt.read_state(path)["wake"], "delivered")
        self.assertTrue(all("PASEO_AGENT_ID" not in env for _, env in calls))
        log = slurp(state["log"])
        self.assertIn("wake attempt 1 failed: paseo send: busy", log)
        self.assertIn("wake attempt 2 failed: paseo inspect: daemon down", log)

    def test_an_archived_agent_is_skipped_without_a_send(self):
        state, path, fd = self.ended_run()
        runner, calls = self.scripted((0, '{"Archived": true}', ""))
        rt.wake(state, path, fd, sleep=lambda s: None, runner=runner)
        saved = rt.read_state(path)
        self.assertEqual((saved["wake"], len(calls)), ("skipped", 1))
        self.assertIn("a message would revive it", saved["wakeReason"])

    def test_gives_up_after_an_hour_and_says_why(self):
        state, path, fd = self.ended_run()
        attempts = len(rt.wake_delays())
        runner, _ = self.scripted(*[self.LIVE, (1, "", "send refused")] * attempts)
        slept = []
        rt.wake(state, path, fd, sleep=slept.append, runner=runner)
        saved = rt.read_state(path)
        self.assertEqual(saved["wake"], "failed")
        self.assertEqual(saved["wakeReason"],
                         f"gave up after {attempts} attempts: paseo send: send refused")
        self.assertLessEqual(sum(slept), rt.WAKE_GIVE_UP)

    def test_wake_delays(self):
        self.assertEqual(rt.wake_delays(100), [0, 5, 20, 60])
        self.assertEqual(rt.wake_delays(400), [0, 5, 20, 60, 300])
        self.assertEqual(len(rt.wake_delays()), 15)

    def test_a_failed_save_is_logged_and_the_wake_goes_on(self):
        state, path, fd = self.ended_run()
        runner, _ = self.scripted(self.LIVE, (0, "", ""))
        with mock.patch.object(rt, "write_state", side_effect=rt.Fail("disk full", 3)):
            rt.wake(state, path, fd, sleep=lambda s: None, runner=runner)
        self.assertEqual(state["wake"], "delivered")
        self.assertIn("couldn't save the run state: disk full", slurp(state["log"]))

    def test_paseo_failures_become_messages(self):
        for answer, text in ((OSError("no paseo"), "no paseo"),
                             (subprocess.TimeoutExpired("paseo", 60), "timed out"),
                             ((3, "", ""), "exit 3"), ((1, "on stdout", ""), "on stdout")):
            with self.subTest(text):
                runner, _ = self.scripted(answer)
                ok, out = rt.paseo(["send"], runner)
                self.assertFalse(ok)
                self.assertIn(text, out)

    def test_check_agent_answers(self):
        for answer, kind in (((0, "nope", ""), "error"), ((0, "[]", ""), "error"),
                             ((0, '{"Archived": true}', ""), "archived"),
                             ((1, "", '{"error": {"code": "AGENT_NOT_FOUND"}}'), "gone"),
                             ((1, "", "connection refused"), "error"), (self.LIVE, "ok")):
            with self.subTest(answer):
                runner, _ = self.scripted(answer)
                self.assertEqual(rt.check_agent(AGENT, runner)[0], kind)

    def test_message_without_exit_code_or_counts(self):
        state, _, _ = self.ended_run(status="failed", exitCode=None, endedAt=1000.0 + 3725,
                                     reason="stopped by run_tests.py stop before the command started")
        with open(state["log"], "w") as f:
            f.write("nothing parseable\n")
        self.assertEqual(rt.wake_message(state).split(". Result:")[0],
                         "run_tests.py: lane 7 fast gate failed (no exit code; 1h 2m; "
                         "stopped by run_tests.py stop before the command started)")

    def test_human_durations(self):
        self.assertEqual([rt.human(s) for s in (59, 63, 3725)], ["59s", "1m 3s", "1h 2m"])


class Listing(RunTestsTest):
    def test_every_run_under_the_setup_one_brief_line_each(self):
        self.write_setup(fast="echo FAILED; exit 1", slow="true")
        a = self.start()
        b = self.start("slow", lane=8)
        for run in (a, b):
            self.wait(run["id"], woken=True)
        with open(os.path.join(self.setup_dir, "run_tests", "junk.json"), "w") as f:
            f.write("{nope")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(rt.main(["status", "--setup", self.setup_path]), 0)
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(sorted((r["id"], r["status"], r["wake"]) for r in rows),
                         sorted([(a["id"], "failed", "delivered"), (b["id"], "passed", "delivered")]))
        for r in rows:
            self.assertNotIn("tail", r)
            self.assertNotIn("counts", r)
            self.assertEqual(r["agent"], AGENT)
        self.assertIn("skipping junk.json", err.getvalue())

    def test_no_runs_yet_lists_nothing(self):
        code, data, _ = self.run_main("status", "--setup", self.setup_path)
        self.assertEqual((code, data), (0, None))

    def test_unlistable_run_directory_exits_2(self):
        with open(os.path.join(self.setup_dir, "run_tests"), "w") as f:
            f.write("a file, not a directory")
        code, _, err = self.run_main("status", "--setup", self.setup_path)
        self.assertEqual((code, "can't list" in err), (2, True))


class StateFiles(RunTestsTest):
    def test_write_is_read_back_and_a_mismatch_fails(self):
        path = os.path.join(self.tmp, "s.json")
        rt.write_state(path, {"a": 1})
        self.assertEqual(rt.read_state(path), {"a": 1})
        with mock.patch.object(rt, "read_text", return_value="{}\n"):
            with self.assertRaises(rt.Fail) as cm:
                rt.write_state(path, {"a": 2})
        self.assertEqual(cm.exception.code, 3)

    def test_write_into_missing_directory_fails(self):
        with self.assertRaises(rt.Fail) as cm:
            rt.write_state(os.path.join(self.tmp, "no", "s.json"), {})
        self.assertEqual(cm.exception.code, 3)

    def test_read_end_of_missing_file_is_empty(self):
        self.assertEqual(rt.read_end(os.path.join(self.tmp, "nope"), 10), "")


class Counts(unittest.TestCase):
    def test_pytest_summary_lines(self):
        self.assertEqual(rt.parse_counts(PYTEST_LINE), {"passed": 3, "skipped": 1})
        self.assertEqual(rt.parse_counts("5 passed, 2 warnings in 0.05s"), {"passed": 5})
        self.assertEqual(rt.parse_counts("== 1 failed, 2 errors, 1 xfailed, 1 xpassed in 3.1s (0:00:03) =="),
                         {"failed": 3, "skipped": 1, "passed": 1})

    def test_cargo_sums_every_test_binary(self):
        text = ("test result: ok. 12 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out\n"
                "test result: FAILED. 3 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out\n")
        self.assertEqual(rt.parse_counts(text), {"passed": 15, "failed": 2, "skipped": 1})

    def test_jest_and_vitest_with_ansi_colors(self):
        jest = "Tests:       1 failed, 2 skipped, 12 passed, 15 total"
        self.assertEqual(rt.parse_counts(jest), {"failed": 1, "skipped": 2, "passed": 12})
        vitest = "      \x1b[2mTests\x1b[22m  \x1b[1m\x1b[32m12 passed\x1b[39m\x1b[22m | 1 failed\x1b[90m (13)\x1b[39m"
        self.assertEqual(rt.parse_counts(vitest), {"passed": 12, "failed": 1})

    def test_unknown_output_has_no_counts(self):
        self.assertIsNone(rt.parse_counts("ok\nall good, 3 files in 0.2s\nno tests ran in 0.01s\n"))


class Teardown(RunTestsTest):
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
        self.assertFalse(os.path.exists(os.path.join(self.setup_dir, "run_tests")))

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
        self.write_setup(teardown="rm ../pi/run_tests/*-teardown-*.log; echo gone", cleanupEvidence=None)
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
        with mock.patch.object(rt.subprocess, "Popen", side_effect=OSError("no shell")):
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
