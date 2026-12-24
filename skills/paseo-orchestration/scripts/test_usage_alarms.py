#!/usr/bin/env python3
"""Tests for usage-alarms.py. Run: python3 test_usage_alarms.py"""
import datetime
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "usage-alarms.py")
spec = importlib.util.spec_from_file_location("usage_alarms", SCRIPT)
ua = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ua)

NOW = datetime.datetime(2026, 12, 24, 2, 0, tzinfo=datetime.timezone.utc)


def report(source, windows, status="available", rid="x:1"):
    return {"id": rid, "sourceId": source, "icon": "<svg/>",
            "report": {"status": status, "windows": [{"id": k, "resetsAt": v} for k, v in windows]}}


CLAUDE = report("claude", [("five_hour", "2026-12-24T06:00:00+00:00"), ("weekly", "2026-12-27T22:00:00+00:00"),
                           ("weekly_model_fable", "2026-12-27T22:00:00+00:00")])
GO = report("opencode-go", [("rolling", "2026-12-24T02:41:36.000Z"), ("weekly", "2026-12-28T00:00:00.000Z")])


class UsageAlarmsTest(unittest.TestCase):
    def wanted(self, *reports):
        return ua.wanted_alarms(reports, NOW)

    def test_rings_five_minutes_after_each_reset_and_merges_shared_resets(self):
        alarms, notes = self.wanted(CLAUDE, GO)
        self.assertEqual({k: ua.stamp(v) for k, v in alarms.items()}, {
            "claude/five_hour": "2026-12-24T06:05Z", "claude/weekly": "2026-12-27T22:05Z",
            "opencode-go/rolling": "2026-12-24T02:47Z", "opencode-go/weekly": "2026-12-28T00:05Z"})
        self.assertEqual(notes, [])

    def test_ignores_other_sources_and_expired_logins(self):
        alarms, notes = self.wanted(report("cursor", [("m", "2026-12-25T00:00:00Z")]),
                                    report("claude", [], status="unavailable"), CLAUDE)
        self.assertEqual(sorted(alarms), ["claude/five_hour", "claude/weekly"])
        self.assertTrue(any(n.startswith("OpenCode Go: no usage data") for n in notes))

    def test_unstarted_or_stale_short_window_still_gets_an_alarm(self):
        for reset in (None, "2026-12-24T01:00:00Z"):
            with self.subTest(reset=reset):
                alarms, _ = self.wanted(report("claude", [("five_hour", reset), ("weekly", None)]), GO)
                self.assertEqual(ua.stamp(alarms["claude/five_hour"]), "2026-12-24T07:05Z")
                self.assertNotIn("claude/weekly", alarms)

    def test_second_account_gets_its_own_alarm(self):
        other = report("claude", [("five_hour", "2026-12-24T04:00:00Z")], rid="claude:abcdef0123")
        alarms, _ = self.wanted(CLAUDE, other, GO)
        self.assertIn("claude/five_hour", alarms)
        self.assertIn("claude@abcdef01/five_hour", alarms)

    def test_keeps_matching_replaces_moved_and_forgets_rung_alarms(self):
        wanted, _ = self.wanted(CLAUDE, GO)
        recorded = {"claude/weekly": {"id": "keep-me", "at": "2026-12-27T22:05Z"},
                    "claude/five_hour": {"id": "moved", "at": "2026-12-24T03:00Z"},
                    "opencode-go/rolling": {"id": "rung", "at": "2026-12-24T01:55Z"},
                    "opencode-go/monthly": {"id": "gone", "at": "2027-01-14T04:14Z"},
                    "opencode-go/weekly": "bare-id"}
        keep, create, delete = ua.plan(wanted, recorded, NOW)
        self.assertEqual(list(keep), ["claude/weekly"])
        self.assertEqual(sorted(create), ["claude/five_hour", "opencode-go/rolling", "opencode-go/weekly"])
        self.assertEqual(sorted(i for _, i in delete), ["bare-id", "gone", "moved"])

    def run_script(self, state, usage="[]", code=0):
        with tempfile.TemporaryDirectory() as tmp:
            fake = os.path.join(tmp, "paseo")
            with open(fake, "w") as fh:
                fh.write(f"#!/bin/sh\ncat <<'EOF'\n{usage}\nEOF\nexit {code}\n")
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            path = os.path.join(tmp, "wave-state.json")
            if state is not None:
                with open(path, "w") as fh:
                    json.dump(state, fh)
            env = {**os.environ, "PATH": tmp + os.pathsep + os.environ["PATH"]}
            return subprocess.run([sys.executable, SCRIPT, "--state", path], capture_output=True, text=True, env=env)

    def test_output_has_everything_needed_to_create_an_alarm(self):
        far = report("claude", [("weekly", "2099-03-04T22:00:00Z")])
        out = self.run_script({"usageAlarms": {}}, json.dumps([far])).stdout
        self.assertIn('create  claude/weekly  cron="5 22 4 3 *"  timezone="UTC"  maxRuns=1', out)
        self.assertIn("record at=2099-03-04T22:05Z", out)
        self.assertIn("orchestrator.md, step 3", out)
        self.assertNotIn("svg", out)

    def test_nothing_to_change(self):
        far = report("claude", [("weekly", "2099-03-04T22:00:00Z")])
        state = {"usageAlarms": {"claude/weekly": {"id": "a", "at": "2099-03-04T22:05Z"}}}
        out = self.run_script(state, json.dumps([far])).stdout
        self.assertIn("Nothing to change.", out)
        self.assertNotIn("create", out)

    def test_failures_are_clear(self):
        self.assertIn("state file not found", self.run_script(None).stderr)
        self.assertIn("failed (exit 3)", self.run_script({}, "oops", code=3).stderr)


if __name__ == "__main__":
    unittest.main()
