#!/usr/bin/env python3
"""Tests for tick-issue.py.  Run:  python3 -m unittest -v test_tick_issue.py  (from this dir)"""
import importlib.util
import io
import os
import contextlib
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("tick_issue", os.path.join(HERE, "tick-issue.py"))
ti = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ti)

OLD = "  - [x] claimed\n  - [ ] PR open"
NEW = "  - [x] claimed\n  - [x] PR open"


def lane(n, title):
    return f"**#{n}** {title}\n  - [x] claimed\n  - [ ] PR open\n  - [ ] merged\n\n"


# Repeated sub-box lines across lanes, headings between, and a trailing section.
FIXTURE = (
    "# Tracking: wave 5\n\nIntro paragraph.\n\n"
    "### Wave 4 (done)\n\n" + lane(7, "Old lane") +
    "### Wave 5\n\n" + lane(8, "Schema") + lane(9, "Plan contract") + lane(10, "UI") +
    "### Notes\n\nTrailing section that must survive.\n- keep me\n"
)


class Compute(unittest.TestCase):
    def test_regression_trailing_content_survives_scoped_tick(self):
        """The original bug: everything after the edited lane was deleted and the lane duplicated."""
        out = ti.compute_tick(FIXTURE, OLD, NEW, anchor="**#9** Plan contract")
        ti.verify_tick(FIXTURE, out, OLD, NEW)
        self.assertEqual(len(out), len(FIXTURE))
        self.assertEqual(out.count("\n"), FIXTURE.count("\n"))
        self.assertTrue(out.endswith("Trailing section that must survive.\n- keep me\n"))
        self.assertEqual(out.count("**#9** Plan contract"), 1)
        self.assertEqual(out.count("### Wave"), FIXTURE.count("### Wave"))
        # Only lane 9 changed.
        i9 = out.index("**#9**")
        i10 = out.index("**#10**")
        self.assertIn("[x] PR open", out[i9:i10])
        self.assertIn("[ ] PR open", out[:i9])
        self.assertIn("[ ] PR open", out[i10:])
        self.assertEqual(out[:i9], FIXTURE[:i9])
        self.assertEqual(out[i10:], FIXTURE[i10:])

    def test_last_lane_before_heading_and_before_eof(self):
        out = ti.compute_tick(FIXTURE, OLD, NEW, anchor="**#10** UI")
        ti.verify_tick(FIXTURE, out, OLD, NEW)
        self.assertIn("**#10** UI\n  - [x] claimed\n  - [x] PR open", out)
        self.assertTrue(out.endswith("- keep me\n"))
        only = lane(1, "Only")
        out2 = ti.compute_tick(only, OLD, NEW, anchor="**#1** Only")
        self.assertIn("[x] PR open", out2)

    def test_whole_body_requires_unique_old(self):
        with self.assertRaises(ti.Refuse):
            ti.compute_tick(FIXTURE, OLD, NEW)  # repeated across lanes

    def test_whole_body_unique_ok(self):
        body = "a\nunique line\nb\n"
        out = ti.compute_tick(body, "unique line", "changed line")
        self.assertEqual(out, "a\nchanged line\nb\n")

    def test_missing_old_refused(self):
        with self.assertRaises(ti.Refuse):
            ti.compute_tick(FIXTURE, "nope", "x", anchor="**#9** Plan contract")

    def test_old_only_in_other_lane_refused(self):
        body = lane(1, "A") + lane(2, "B").replace("[ ] merged", "[x] merged")
        with self.assertRaises(ti.Refuse):
            ti.compute_tick(body, "[ ] merged", "[x] merged", anchor="**#2** B")

    def test_anchor_must_be_unique_and_present(self):
        with self.assertRaises(ti.Refuse):
            ti.compute_tick(FIXTURE, OLD, NEW, anchor="**#99**")
        with self.assertRaises(ti.Refuse):
            ti.compute_tick(FIXTURE, OLD, NEW, anchor="  - [x] claimed")

    def test_old_repeated_inside_range_refused(self):
        body = "**#1** X\n- [ ] a\n- [ ] a\n**#2** Y\n- [ ] a\n"
        with self.assertRaises(ti.Refuse):
            ti.compute_tick(body, "- [ ] a", "- [x] a", anchor="**#1** X")

    def test_noop_and_empty_refused(self):
        with self.assertRaises(ti.Refuse):
            ti.compute_tick(FIXTURE, OLD, OLD, anchor="**#9** Plan contract")
        with self.assertRaises(ti.Refuse):
            ti.compute_tick(FIXTURE, "", NEW)

    def test_custom_end_regex(self):
        body = "LANE-A\n- [ ] x\n---\nLANE-B\n- [ ] x\n"
        out = ti.compute_tick(body, "- [ ] x", "- [x] x", anchor="LANE-A", end_regex=r"^---")
        self.assertEqual(out, "LANE-A\n- [x] x\n---\nLANE-B\n- [ ] x\n")

    def test_crlf_body(self):
        body = FIXTURE.replace("\n", "\r\n")
        out = ti.compute_tick(body, OLD, NEW, anchor="**#9** Plan contract")
        ti.verify_tick(body, out, OLD, NEW)
        self.assertEqual(len(out), len(body))
        self.assertTrue(out.endswith("- keep me\r\n"))

    def test_multiline_new_changes_line_count_consistently(self):
        new = OLD + "\n  - [ ] extra"
        out = ti.compute_tick(FIXTURE, OLD, new, anchor="**#9** Plan contract")
        ti.verify_tick(FIXTURE, out, OLD, new)
        self.assertEqual(out.count("\n"), FIXTURE.count("\n") + 1)


class Verify(unittest.TestCase):
    def test_original_buggy_snippet_output_is_rejected(self):
        i = FIXTURE.index("**#9** Plan contract")
        seg = FIXTURE[i:i + 200]
        buggy = FIXTURE[:i] + seg.replace(OLD, NEW) + FIXTURE[i:200 + i]  # the reported bug
        self.assertNotEqual(len(buggy), len(FIXTURE))
        with self.assertRaises(ti.Refuse):
            ti.verify_tick(FIXTURE, buggy, OLD, NEW)

    def test_truncation_and_duplication_rejected(self):
        for bad in (FIXTURE[:-20], FIXTURE + "x", FIXTURE.replace("keep me", "lost me")):
            with self.assertRaises(ti.Refuse):
                ti.verify_tick(FIXTURE, bad, OLD, NEW)

    def test_same_length_collateral_damage_rejected(self):
        good = ti.compute_tick(FIXTURE, OLD, NEW, anchor="**#9** Plan contract")
        bad = good.replace("keep me", "kill me")  # same length and line count, wrong place
        with self.assertRaises(ti.Refuse):
            ti.verify_tick(FIXTURE, bad, OLD, NEW)

    def test_same_body_ignores_one_trailing_newline(self):
        self.assertTrue(ti.same_body("a\nb", "a\nb\n"))
        self.assertTrue(ti.same_body("a\nb\n", "a\nb"))
        self.assertFalse(ti.same_body("a\nb\n\n", "a\nb"))
        self.assertFalse(ti.same_body("a", "b"))


class FakeIssue:
    """In-memory issue patched over fetch_body/write_body."""

    def __init__(self, body, mangle=None, restore_fails=False, race=None):
        self.body = body
        self.mangle = mangle          # callable applied to the first write (simulates a bad stored body)
        self.restore_fails = restore_fails
        self.race = race              # body to swap in before the write (concurrent edit)
        self.writes = 0
        self.fetches = 0

    def fetch(self, repo, issue):
        self.fetches += 1
        if self.race is not None and self.fetches == 2:
            self.body, self.race = self.race, None
        return self.body

    def write(self, repo, issue, path):
        self.writes += 1
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read()
        if self.writes == 1 and self.mangle:
            text = self.mangle(text)
        elif self.writes > 1 and self.restore_fails:
            text = text[:10]
        self.body = text


class Commands(unittest.TestCase):
    def run_main(self, fake, *argv):
        err, out = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(ti, "fetch_body", fake.fetch), \
                mock.patch.object(ti, "write_body", fake.write), \
                mock.patch("tempfile.gettempdir", return_value=d), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = ti.main([argv[0], "--repo", "o/r", "--issue", "26", *argv[1:]])
            files = sorted(os.listdir(d))
            saved = {f: open(os.path.join(d, f), encoding="utf-8", newline="").read() for f in files}
        return code, out.getvalue(), err.getvalue(), saved

    TICK = ("tick", "--anchor", "**#9** Plan contract", "--old", OLD, "--new", NEW)

    def test_tick_success_saves_backup_and_verifies(self):
        fake = FakeIssue(FIXTURE)
        code, out, err, saved = self.run_main(fake, *self.TICK)
        self.assertEqual(code, 0, err)
        pre = [f for f in saved if "-pre-" in f]
        self.assertEqual(len(pre), 1)
        self.assertRegex(pre[0], r"^issue-26-pre-\d{8}T\d{6}Z\.md$")
        self.assertEqual(saved[pre[0]], FIXTURE)
        self.assertEqual(len(fake.body), len(FIXTURE))
        self.assertTrue(fake.body.endswith("- keep me\n"))
        self.assertEqual(fake.writes, 1)

    def test_tick_dry_run_writes_nothing(self):
        fake = FakeIssue(FIXTURE)
        code, *_ = self.run_main(fake, *self.TICK, "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(fake.writes, 0)
        self.assertEqual(fake.body, FIXTURE)

    def test_tick_refused_writes_nothing(self):
        fake = FakeIssue(FIXTURE)
        code, _, err, saved = self.run_main(fake, "tick", "--old", OLD, "--new", NEW)  # ambiguous
        self.assertEqual(code, 2)
        self.assertIn("REFUSED", err)
        self.assertEqual(fake.writes, 0)
        self.assertEqual(saved, {})

    def test_trailing_newline_stripped_by_server_is_accepted(self):
        fake = FakeIssue(FIXTURE, mangle=lambda t: t.rstrip("\n"))
        code, _, err, _ = self.run_main(fake, *self.TICK)
        self.assertEqual(code, 0, err)

    def test_post_write_truncation_is_restored(self):
        fake = FakeIssue(FIXTURE, mangle=lambda t: t[: len(t) // 2])
        code, _, err, _ = self.run_main(fake, *self.TICK)
        self.assertEqual(code, 3)
        self.assertIn("POST-WRITE MISMATCH", err)
        self.assertEqual(fake.body, FIXTURE)
        self.assertEqual(fake.writes, 2)

    def test_post_write_mismatch_and_failed_restore_exits_4(self):
        fake = FakeIssue(FIXTURE, mangle=lambda t: t[:50], restore_fails=True)
        code, _, err, saved = self.run_main(fake, *self.TICK)
        self.assertEqual(code, 4)
        self.assertIn("RESTORE FAILED", err)

    def test_concurrent_edit_aborts_before_write(self):
        fake = FakeIssue(FIXTURE, race=FIXTURE + "\nsomeone else edited\n")
        code, _, err, _ = self.run_main(fake, *self.TICK)
        self.assertEqual(code, 5)
        self.assertEqual(fake.writes, 0)

    def test_set_whole_body(self):
        fake = FakeIssue(FIXTURE)
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write("# New body\n\nplan\n")
        try:
            code, _, err, saved = self.run_main(fake, "set", "--body-file", fh.name)
        finally:
            os.unlink(fh.name)
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.body, "# New body\n\nplan\n")
        self.assertEqual([v for k, v in saved.items() if "-pre-" in k], [FIXTURE])

    def test_set_refuses_empty(self):
        fake = FakeIssue(FIXTURE)
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write("  \n")
        try:
            code, *_ = self.run_main(fake, "set", "--body-file", fh.name)
        finally:
            os.unlink(fh.name)
        self.assertEqual(code, 2)
        self.assertEqual(fake.writes, 0)

    def test_check_counts_and_drift(self):
        fake = FakeIssue(FIXTURE)
        code, out, _, _ = self.run_main(fake, "check", "--expect-headings", "2", "--expect-lanes", "4")
        self.assertEqual(code, 0, out)
        self.assertIn("headings=2 lanes=4", out)
        truncated = FIXTURE[: FIXTURE.index("**#9**")]
        code, _, err, _ = self.run_main(FakeIssue(truncated), "check", "--expect-headings", "2", "--expect-lanes", "4")
        self.assertEqual(code, 6)
        self.assertIn("DRIFT", err)


if __name__ == "__main__":
    unittest.main()
