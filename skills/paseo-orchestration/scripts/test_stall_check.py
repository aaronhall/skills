#!/usr/bin/env python3
"""Tests for stall-check.py.  Run:  python3 -m unittest -v test_stall_check.py  (from this dir)"""
import datetime
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "stall-check.py")
spec = importlib.util.spec_from_file_location("stall_check", SCRIPT)
assert spec is not None and spec.loader is not None
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)

NOW = datetime.datetime(2026, 1, 2, 12, 0, tzinfo=datetime.timezone.utc)


def ago(minutes):
    return (NOW - datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def ticket(open_for=10, step_for=5, step="build", **extra):
    return {"status": "running", "startedAt": ago(open_for), "step": {"name": step, "at": ago(step_for)}, **extra}


def check(t, **settings):
    return sc.check({"settings": settings, "tickets": {"7": t}}, NOW)


class Clock(unittest.TestCase):
    def test_on_time_is_quiet(self):
        self.assertEqual(check(ticket(open_for=119, step_for=59)), [])

    def test_late_ticket_is_reported_although_its_step_is_fresh(self):
        # The case the alarm exists for: every step is short and busy, and nothing lands.
        lines = check(ticket(open_for=130, step_for=1, step="fix r2"))
        self.assertEqual(len(lines), 1)
        self.assertIn("STALLED #7: open for 2 h 10 min (limit 120 min), now in fix r2 for 1 min", lines[0])
        self.assertTrue(lines[0].endswith("key: ticket 120m"))

    def test_late_step_is_reported_before_the_ticket_is_late(self):
        lines = check(ticket(open_for=100, step_for=61, step="slow gate"))
        self.assertEqual(len(lines), 1)
        self.assertIn("slow gate has taken 1 h 1 min", lines[0])

    def test_limits_come_from_settings(self):
        self.assertEqual(check(ticket(open_for=200, step_for=90), ticketMinutes=240, stepMinutes=100), [])

    def test_unusable_limits_fall_back_to_the_defaults(self):
        for bad in (0, -5, "90", None, True):
            with self.subTest(value=bad):
                self.assertEqual(len(check(ticket(open_for=121), ticketMinutes=bad)), 1)

    def test_waiting_does_not_count_against_the_ticket(self):
        self.assertEqual(check(ticket(open_for=400, waitedMinutes=300)), [])

    def test_parked_and_finished_tickets_are_skipped(self):
        for status in sc.INACTIVE_STATUSES:
            with self.subTest(status=status):
                self.assertEqual(check({**ticket(open_for=900, step_for=900), "status": status}), [])


class Repeats(unittest.TestCase):
    def test_reported_key_stays_quiet_until_the_time_doubles(self):
        self.assertEqual(check(ticket(open_for=239, stalls=["ticket 120m"])), [])
        self.assertTrue(check(ticket(open_for=240, stalls=["ticket 120m"]))[0].endswith("key: ticket 240m"))

    def test_a_missed_level_is_not_reported_afterwards(self):
        self.assertTrue(check(ticket(open_for=500))[0].endswith("key: ticket 480m"))
        self.assertEqual(check(ticket(open_for=300, stalls=["ticket 480m"])), [])

    def test_reporting_one_step_does_not_silence_the_next(self):
        old = f"slow gate {ago(400)} 60m"
        self.assertEqual(len(check(ticket(open_for=100, step_for=70, step="slow gate", stalls=[old]))), 1)

    def test_every_printed_key_silences_its_own_line(self):
        t = ticket(open_for=300, step_for=130, verdicts=[{"tier": "r3", "verdict": "FAIL"}])
        lines = check(t)
        self.assertEqual(len(lines), 3)
        self.assertEqual(check({**t, "stalls": [line.split("key: ")[1] for line in lines]}), [])


class Reviews(unittest.TestCase):
    def test_only_a_fail_from_round_three_on(self):
        verdicts = [{"tier": "r1", "verdict": "FAIL"}, {"tier": "r2", "verdict": "FAIL"}, {"tier": "r3", "verdict": "PASS"},
                    {"tier": "rebase", "verdict": "FAIL"}, "junk", {"tier": "r4", "verdict": "FAIL"}]
        self.assertEqual(check(ticket(verdicts=verdicts)), ["STALLED #7: review r4 failed. key: r4 FAIL"])


    def test_a_later_pass_clears_an_old_fail(self):
        verdicts = [{"tier": "r3", "verdict": "FAIL"}, {"tier": "r4", "verdict": "PASS"}]
        self.assertEqual(check(ticket(verdicts=verdicts)), [])

    def test_package_rounds_count_within_their_stage(self):
        rounds = [{"tier": "r1", "stage": 1, "verdict": "FAIL"}, {"tier": "r2", "stage": 1, "verdict": "PASS"},
                  {"tier": "r3", "stage": 2, "verdict": "FAIL"}, {"tier": "r4", "stage": 2, "verdict": "FAIL"},
                  {"tier": "r5", "stage": 2, "verdict": "FAIL"}]
        self.assertEqual(check(ticket(verdicts=rounds[:3])), [])
        self.assertEqual(check(ticket(verdicts=rounds[:4])), [])
        self.assertEqual(check(ticket(verdicts=rounds)), ["STALLED #7: review r5 failed. key: r5 FAIL"])


class MissingClock(unittest.TestCase):
    def test_state_written_before_the_clock_existed(self):
        lines = check({"status": "running", "worker": {"agentId": "w"}})
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("NO CLOCK #7: set startedAt and step.at"))

    def test_a_ticket_that_has_not_started_is_skipped(self):
        for worker in ({}, {"agentId": ""}, None):
            with self.subTest(worker=worker):
                self.assertEqual(check({"status": "", "worker": worker}), [])

    def test_unusable_times_ask_for_a_clock(self):
        for bad in ("soon", "2026-01-02T11:00:00", ago(-30), 5):
            with self.subTest(value=bad):
                self.assertIn("set startedAt in", check({**ticket(), "startedAt": bad})[0])

    def test_a_missing_step_does_not_hide_a_late_ticket(self):
        lines = check({"status": "running", "startedAt": ago(125)})
        self.assertEqual([line.split(" ")[0] for line in lines], ["NO", "STALLED"])

    def test_junk_shapes_do_not_crash(self):
        self.assertEqual(sc.check({"settings": None, "tickets": None}, NOW), [])
        self.assertEqual(sc.check({"tickets": {"1": "text"}}, NOW), [])
        check({**ticket(), "step": "build", "stalls": "x", "verdicts": {}, "waitedMinutes": "long"})


class CommandLine(unittest.TestCase):
    def run_script(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "state.json")
            if text is not None:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
            return subprocess.run([sys.executable, SCRIPT, "--state", path], capture_output=True, text=True)

    def test_says_so_when_nothing_is_late(self):
        self.assertEqual(self.run_script(json.dumps({"tickets": {}})).stdout, "NO STALLS\n")

    def test_missing_or_broken_file_is_an_error(self):
        for text in (None, "{", "[]"):
            with self.subTest(text=text):
                self.assertNotEqual(self.run_script(text).returncode, 0)


if __name__ == "__main__":
    unittest.main()
