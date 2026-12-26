#!/usr/bin/env python3
"""Tests for wave-status.py. Run: python3 test_wave_status.py"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "wave-status.py")
spec = importlib.util.spec_from_file_location("wave_status", SCRIPT)
ws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ws)


def state():
    return {
        "settings": {"repo": "o/r", "gates": {"fast": "pnpm check"}, "mergeStrategy": ""},
        "wave": "W2", "baseSha": "abc", "heartbeatId": "hb-1", "humanRulings": ["never touch main"],
        "trackingIssue": {"issue": 3, "headings": 2, "lanes": 4},
        "tickets": {
            "10": {"status": "merged", "title": "old", "verdicts": [{"report": "x" * 5000}]},
            "11": {"status": "in-review", "title": "live one", "pr": 21, "headSha": "f00",
                   "worker": {"agentId": "w-11", "model": "opus", "thinking": "high"},
                   "reviewers": {"r2": {"agentId": "rev-2"}, "r10": {"agentId": "rev-10"}, "r1": {"agentId": "rev-1"}},
                   "verdicts": [{"verdict": "FAIL", "report": "r1.md"}, {"verdict": "PASS", "report": "r2.md"}],
                   "notes": "n" * 900},
            "12": {"status": "parked", "title": "waiting on human"},
        },
        "log": ["y" * 3000],
    }


class WaveStatusTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "wave-state.json")
        self.history = os.path.join(self.dir.name, "wave-history.jsonl")

    def write(self, value):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(value if isinstance(value, str) else json.dumps(value))

    def read(self):
        with open(self.path, encoding="utf-8") as fh:
            return json.load(fh)

    def run_script(self, *args):
        return subprocess.run([sys.executable, SCRIPT, "--state", self.path, *args], capture_output=True, text=True)

    def test_shows_live_and_parked_but_only_numbers_for_finished(self):
        self.write(state())
        out = self.run_script().stdout
        for text in ("o/r", "never touch main", "#11 [in-review] live one", "w-11 opus high", "#12 [parked]", "#10"):
            self.assertIn(text, out)
        self.assertNotIn("xxx", out)
        self.assertLess(len(out), 2500)

    def test_latest_verdict_and_reviewer_only(self):
        self.write(state())
        out = self.run_script().stdout
        self.assertIn("r2.md", out)
        self.assertNotIn("r1.md", out)
        self.assertIn("reviewer r10: rev-10", out)
        self.assertNotIn("rev-2", out)

    def test_shows_the_last_slow_gate_run(self):
        value = state()
        value["tickets"]["11"]["slowGate"] = {"sha": "f00", "result": "red", "lastRound": "r2"}
        value["tickets"]["12"]["slowGate"] = None
        self.write(value)
        out = self.run_script().stdout
        self.assertEqual(out.count("slowGate"), 1)
        self.assertIn('slowGate: {"sha":"f00","result":"red","lastRound":"r2"}', out)

    def test_shows_the_clock_only_where_there_is_one(self):
        value = state()
        value["tickets"]["11"].update(startedAt="2026-01-02T10:00:00Z", waitedMinutes=5,
                                      step={"name": "r1", "at": "2026-01-02T11:00:00Z"}, stalls=["ticket 120m"])
        value["tickets"]["12"].update(startedAt="", waitedMinutes=0, step=None, stalls=[])
        self.write(value)
        out = self.run_script().stdout
        self.assertEqual(out.count("clock:"), 1)
        self.assertIn('step={"name":"r1","at":"2026-01-02T11:00:00Z"}', out)
        self.assertIn("ticket 120m", out)

    def test_names_everything_it_leaves_out(self):
        self.write(state())
        out = self.run_script().stdout
        self.assertIn("notes (900 chars)", out)
        self.assertIn("log (", out)

    def test_points_back_to_the_playbook_files(self):
        self.write(state())
        last = self.run_script().stdout.strip().splitlines()[-1]
        for name in ws.PLAYBOOK:
            path = os.path.join(ws.SKILL_DIR, name)
            self.assertIn(path, last)
            self.assertTrue(os.path.exists(path))

    def test_open_questions_are_shown_in_full(self):
        text = "Should deleted notes be recoverable? " + "q" * 900
        self.write({"tickets": {"7": {"status": "running", "openQuestions": [{"from": "w-7", "question": text}]},
                                "8": {"status": "running", "openQuestions": "one hand-edited question"},
                                "9": {"status": "running", "openQuestions": []}}})
        out = self.run_script().stdout
        self.assertIn(text, out)
        self.assertIn("one hand-edited question", out)
        self.assertEqual(out.count("WAITING ON THE HUMAN"), 2)

    def test_granted_paths_are_shown(self):
        self.write({"tickets": {"7": {"status": "running", "extraPaths": ["README.md", "docs/a.md"]}}})
        self.assertIn('extraPaths: ["README.md","docs/a.md"]', self.run_script().stdout)

    def test_usage_alarms_are_shown_or_reported_missing(self):
        self.write(state())
        self.assertIn("usageAlarms=none set", self.run_script().stdout)
        self.write({**state(), "usageAlarms": {"claude/weekly": {"id": "al-1", "at": "2026-12-27T22:05Z"}}})
        self.assertIn('"claude/weekly":{"id":"al-1"', self.run_script().stdout)

    def test_unknown_status_counts_as_live(self):
        self.write({"tickets": {"5": {"status": "blocked-on-ci"}, "6": {}}})
        out = self.run_script().stdout
        self.assertIn("#5 [blocked-on-ci]", out)
        self.assertIn("#6 [no status]", out)

    def test_long_rulings_keep_newest_and_say_so(self):
        rulings = [f"ruling-{i} " + "z" * 1000 for i in range(20)]
        lines = ws.ruling_lines(rulings)
        self.assertIn("older rulings not shown", lines[0])
        self.assertIn("ruling-19", lines[-1])
        self.assertEqual(int(lines[0].split()[1].lstrip("[")) + len(lines) - 1, 20)

    def test_tolerates_hand_edited_shapes(self):
        self.write({"settings": "see notes", "humanRulings": "one ruling",
                    "tickets": {"1": "free text", "2": {"status": "running", "worker": "w-2", "reviewers": "r-2",
                                                        "verdicts": "PASS", "rebase": None}}})
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("free text", "worker: w-2", "r-2", "one ruling"):
            self.assertIn(text, result.stdout)

    def test_ticket_in_full(self):
        self.write(state())
        self.assertEqual(json.loads(self.run_script("--ticket", "#11").stdout), state()["tickets"]["11"])
        self.assertNotEqual(self.run_script("--ticket", "99").returncode, 0)

    def test_archive_moves_finished_and_keeps_the_rest(self):
        self.write(state())
        result = self.run_script("--archive")
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = state()
        old = expected["tickets"].pop("10")
        self.assertEqual(self.read(), expected)
        with open(self.history, encoding="utf-8") as fh:
            entries = [json.loads(line) for line in fh]
        self.assertEqual([(e["issue"], e["wave"], e["ticket"]) for e in entries], [("10", "W2", old)])
        self.assertEqual(sorted(os.listdir(self.dir.name)), ["wave-history.jsonl", "wave-state.json"])

    def test_archive_twice_adds_nothing(self):
        self.write(state())
        self.run_script("--archive")
        before = self.read()
        self.assertIn("no finished tickets", self.run_script("--archive").stdout)
        self.assertEqual(self.read(), before)

    def test_missing_or_broken_file_fails_clearly(self):
        self.assertIn("not found", self.run_script().stderr)
        self.write("{nope")
        result = self.run_script("--archive")
        self.assertIn("invalid JSON", result.stderr)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
