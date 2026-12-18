#!/usr/bin/env python3
"""Tests for ci_wait.py.  Run:  python3 -m unittest -v test_ci_wait.py  (from this dir)

The polling loop runs on a fake clock whose sleep only advances time, so no
test really waits. `gh` and `paseo` are faked either by injecting the one
function that shells out, or (end-to-end tests) by fake executables first on
PATH that record their argv and print canned output. Fixture shapes follow
real GitHub answers (cli/cli, checked 2026-12-16): check runs carry
`check_suite.id` and `app.slug`, workflow runs carry `check_suite_id`,
`workflow_id` and `event`, and an unknown SHA is a 422 "No commit found".
"""
import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import ci_wait as cw

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "ci_wait.py")

SHA = "a" * 40
OTHER_SHA = "b" * 40
CFG = {"sha": SHA, "no_ci_after": 300, "timeout": 7200, "min_interval": 10,
       "max_interval": 300, "error_window": 600, "fail_fast": False}
T0 = 1_800_000_000.0


def run(name, status="completed", conclusion="success", suite=10, app="github-actions", id=None):
    """A check run as the check-runs API returns it (the fields we read)."""
    return {"id": id or abs(hash((name, suite))) % 10**9, "name": name, "status": status,
            "conclusion": conclusion, "check_suite": {"id": suite}, "app": {"slug": app}}


def wf(name="CI", status="completed", conclusion="success", id=1, suite=10, workflow_id=100,
       event="pull_request"):
    """A workflow run as actions/runs?head_sha= returns it."""
    return {"id": id, "name": name, "status": status, "conclusion": conclusion, "check_suite_id": suite,
            "workflow_id": workflow_id, "event": event, "head_sha": SHA, "run_attempt": 1}


def stat(context, state):
    return {"context": context, "state": state}


def suite(status, runs, slug="github-actions"):
    return {"status": status, "latest_check_runs_count": runs, "app": {"slug": slug}}


WF = wf()


class Clock:
    """Fake time: sleep() advances it and records how long it was asked to sleep."""

    def __init__(self, t=T0):
        self.t, self.sleeps = t, []

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += seconds


class FakeApi:
    """Scripted GitHub. Each step is one poll: a dict of workflows/runs/statuses/suites, an
    exception to raise, or a callable of the poll index returning one of those.

    The last step repeats forever. Every method call counts as one API call.
    """

    def __init__(self, steps, rate=(5000, 5000, T0 + 3600), head=SHA):
        self.steps, self.i, self.calls, self.rate, self.head = steps, -1, 0, rate, head
        self.suite_fetches = 0
        self.step = None

    def workflow_runs(self, sha):
        assert sha == SHA
        self.calls += 1
        self.i += 1
        step = self.steps[min(self.i, len(self.steps) - 1)]
        self.step = step(self.i) if callable(step) else step
        if isinstance(self.step, BaseException):
            raise self.step
        return self.step.get("workflows", [])

    def check_runs(self, sha):
        self.calls += 1
        return self.step.get("runs", [])

    def statuses(self, sha):
        self.calls += 1
        return self.step.get("statuses", [])

    def suites(self, sha):
        self.calls += 1
        self.suite_fetches += 1
        return self.step.get("suites", [])

    def pr_head(self, pr):
        self.calls += 1
        if isinstance(self.head, BaseException):
            raise self.head
        return self.head


def watch(steps, clock=None, api=None, **cfg):
    clock = clock or Clock()
    api = api or FakeApi(steps)
    lines, progress = [], []
    w = cw.Watcher(dict(CFG, **cfg), api, clock, clock.sleep, lines.append, progress.append)
    return w.run(), clock, api, lines, progress


def by_time(clock, schedule):
    """A step that depends on fake time: schedule is [(until_offset, step), ...], last one forever."""
    def step(_i):
        for until, value in schedule:
            if until is None or clock.t < T0 + until:
                return value
    return step


# ------------------------------------------------------------------ pure helpers

class Helpers(unittest.TestCase):
    def test_human_durations(self):
        self.assertEqual([cw.human(s) for s in (0, 45, 300, 825, 7200, 5400)],
                         ["0s", "45s", "5m", "13m45s", "2h", "1h30m"])

    def test_names_truncates_long_lists(self):
        self.assertEqual(cw.names(["a", "b"]), "a, b")
        many = [f"c{i}" for i in range(13)]
        self.assertTrue(cw.names(many).endswith("c9, +3 more"))

    def test_parse_iso_accepts_github_timestamps_and_rejects_garbage(self):
        self.assertEqual(cw.parse_iso("2027-01-15T08:00:00Z"), cw.parse_iso("2027-01-15T08:00:00+00:00"))
        self.assertIsNone(cw.parse_iso("yesterday"))
        self.assertIsNone(cw.parse_iso(None))

    def test_parse_http_splits_status_headers_and_body(self):
        status, headers, body = cw.parse_http(
            "HTTP/2.0 200 OK\r\nX-Ratelimit-Remaining: 42\r\nBad header line\r\n\r\n{\"a\": 1}")
        self.assertEqual((status, headers, body), (200, {"x-ratelimit-remaining": "42"}, '{"a": 1}'))

    def test_parse_http_without_response_or_body(self):
        self.assertEqual(cw.parse_http("error connecting"), (0, {}, "error connecting"))
        self.assertEqual(cw.parse_http("HTTP/2.0 502 Bad Gateway"), (502, {}, ""))
        self.assertEqual(cw.parse_http("HTTP/2.0 weird\n\n{}")[0], 0)

    def test_pid_alive(self):
        self.assertTrue(cw.pid_alive(os.getpid()))
        self.assertFalse(cw.pid_alive(None))
        with mock.patch.object(cw.os, "kill", side_effect=ProcessLookupError):
            self.assertFalse(cw.pid_alive(12345))
        with mock.patch.object(cw.os, "kill", side_effect=PermissionError):
            self.assertTrue(cw.pid_alive(1))

    def test_proc_start_is_stable_for_a_live_process(self):
        first = cw.proc_start(os.getpid())
        self.assertTrue(first)
        self.assertEqual(cw.proc_start(os.getpid()), first)

    def test_proc_start_is_none_when_ps_fails_or_is_missing(self):
        self.assertIsNone(cw.proc_start(1, runner=lambda *a, **k: subprocess.CompletedProcess([], 1, "x", "")))
        self.assertIsNone(cw.proc_start(1, runner=lambda *a, **k: subprocess.CompletedProcess([], 0, "  \n", "")))
        self.assertIsNone(cw.proc_start(1, runner=mock.Mock(side_effect=FileNotFoundError("ps"))))
        self.assertIsNone(cw.proc_start(1, runner=mock.Mock(side_effect=subprocess.TimeoutExpired("ps", 10))))


# ---------------------------------------------------------------- CI evaluation

class Evaluate(unittest.TestCase):
    def test_success_neutral_and_skipped_runs_pass(self):
        v = cw.evaluate([run("a"), run("b", conclusion="neutral"), run("c", conclusion="skipped")], [], [WF])
        self.assertEqual((v.passed, v.failed, v.pending, v.open), (3, [], [], []))
        self.assertTrue(v.actions_seen)

    def test_every_other_conclusion_fails_and_is_labeled_unless_plain_failure(self):
        conclusions = ["failure", "cancelled", "timed_out", "action_required", "stale", "startup_failure", None]
        v = cw.evaluate([run(f"j{i}", conclusion=c) for i, c in enumerate(conclusions)], [], [])
        self.assertEqual(v.failed, ["j0", "j1 (cancelled)", "j2 (timed_out)", "j3 (action_required)",
                                    "j4 (stale)", "j5 (startup_failure)", "j6 (no conclusion)"])
        self.assertEqual(v.passed, 0)

    def test_any_run_not_completed_is_pending(self):
        v = cw.evaluate([run("q", "queued", None), run("p", "in_progress", None), run("w", "waiting", None),
                         {"status": "requested"}], [], [])
        self.assertEqual(v.pending, ["q", "p", "w", "?"])
        self.assertTrue(v.busy)

    def test_legacy_commit_statuses_count_too(self):
        v = cw.evaluate([], [stat("ci/ok", "success"), stat("ci/wait", "pending"),
                             stat("ci/bad", "failure"), stat("ci/broke", "error"), {"state": "error"}], [])
        self.assertEqual((v.passed, v.pending, v.failed), (1, ["ci/wait"], ["ci/bad", "ci/broke (error)", "? (error)"]))
        self.assertEqual(v.total, 5)
        self.assertFalse(v.actions_seen)

    def test_a_queued_workflow_run_with_no_check_runs_is_open_however_old(self):
        """Finding 2: a run held by `concurrency:` or a runner backlog has no check runs yet."""
        for status in ("requested", "queued", "pending", "waiting", "in_progress"):
            v = cw.evaluate([run("lint", suite=99, app="other")], [], [wf(status=status, conclusion=None)])
            self.assertEqual(v.open, ["workflow CI"], status)
            self.assertTrue(v.busy)

    def test_only_the_newest_run_per_workflow_and_event_is_judged(self):
        """Finding 6: a second workflow run on the same SHA supersedes the older one's check runs."""
        old, new = wf(id=1, suite=10, conclusion="failure"), wf(id=2, suite=20)
        runs = [run("test", conclusion="failure", suite=10), run("test", suite=20)]
        v = cw.evaluate(runs, [], [new, old])
        self.assertEqual((v.passed, v.failed), (1, []))
        v = cw.evaluate(runs, [], [old, new])  # order of the API answer doesn't matter
        self.assertEqual((v.passed, v.failed), (1, []))

    def test_runs_of_the_same_workflow_for_different_events_both_count(self):
        push = wf(id=1, suite=10, event="push", conclusion="failure")
        pr = wf(id=2, suite=20, event="pull_request")
        v = cw.evaluate([run("test", conclusion="failure", suite=10), run("test", suite=20)], [], [push, pr])
        self.assertEqual(v.failed, ["test"])

    def test_a_failed_workflow_run_with_no_failed_check_is_a_failure(self):
        v = cw.evaluate([], [], [wf(conclusion="startup_failure")])
        self.assertEqual(v.failed, ["workflow CI (startup_failure)"])
        self.assertEqual(cw.evaluate([], [], [wf(conclusion=None, name=None)]).failed, ["workflow ? (no conclusion)"])

    def test_a_failed_workflow_run_is_not_listed_twice_when_its_job_failed(self):
        v = cw.evaluate([run("unit", conclusion="failure")], [], [wf(conclusion="failure")])
        self.assertEqual(v.failed, ["unit"])

    def test_other_apps_running_suites_with_runs_are_open(self):
        v = cw.evaluate([run("a")], [], [WF], [suite("in_progress", 1, slug="buildkite"),
                                              suite("completed", 3, slug="circleci")])
        self.assertEqual(v.open, ["suite buildkite"])
        self.assertTrue(v.suites_checked)

    def test_empty_third_party_suites_and_actions_suites_are_ignored(self):
        """Apps leave empty queued suites forever; Actions suites are judged by their workflow runs."""
        v = cw.evaluate([run("a")], [], [WF], [suite("queued", 0, slug="some-app"), suite("queued", 0),
                                              suite("in_progress", 2), {"status": "queued"}])
        self.assertEqual(v.open, [])

    def test_fingerprint_tracks_the_results(self):
        a = cw.evaluate([run("a")], [stat("s", "success")], [WF])
        b = cw.evaluate([run("a")], [stat("s", "success")], [WF])
        c = cw.evaluate([run("a"), run("b")], [stat("s", "success")], [WF])
        self.assertEqual(a.fingerprint, b.fingerprint)
        self.assertNotEqual(a.fingerprint, c.fingerprint)

    def test_summary(self):
        self.assertEqual(cw.evaluate([run("a")], [], [wf(status="queued")]).summary(),
                         "1 passed, 0 failed, 0 pending, 1 workflows/suites open")


class Interval(unittest.TestCase):
    def test_no_rate_info_yet_uses_a_safe_default(self):
        self.assertEqual(cw.next_interval(None, T0, 2, CFG), 30)

    def test_full_budget_spends_a_tenth_of_what_is_above_the_reserve(self):
        # 4000 usable over 3600s, a 10% share = 400 calls/hour; 2 per poll = 18s.
        self.assertAlmostEqual(cw.next_interval((5000, 5000, T0 + 3600), T0, 2, CFG), 18.0)

    def test_interval_grows_as_the_shared_budget_shrinks(self):
        plenty = cw.next_interval((5000, 4000, T0 + 3600), T0, 2, CFG)
        scarce = cw.next_interval((5000, 1100, T0 + 3600), T0, 2, CFG)
        self.assertLess(plenty, scarce)
        self.assertEqual(scarce, CFG["max_interval"])

    def test_never_faster_than_min_interval(self):
        self.assertEqual(cw.next_interval((5000, 5000, T0 + 10), T0, 2, CFG), CFG["min_interval"])

    def test_inside_the_reserve_waits_for_the_reset(self):
        self.assertEqual(cw.next_interval((5000, 1000, T0 + 900), T0, 2, CFG), 905)
        self.assertEqual(cw.next_interval((60, 30, T0 + 900), T0, 2, CFG), 905)  # small limits keep RESERVE_MIN


# -------------------------------------------------------------------- the loop

GREEN = {"workflows": [WF], "runs": [run("build")]}


class WatcherLoop(unittest.TestCase):
    def test_green_needs_two_identical_polls(self):
        result, clock, api, lines, progress = watch([GREEN])
        self.assertEqual(result, ("green", "1 check"))
        self.assertEqual(len(clock.sleeps), 1)
        self.assertIn("green, confirming", lines[0])
        self.assertEqual(progress[0]["rateRemaining"], 5000)
        self.assertEqual(api.suite_fetches, 2)  # fetched only on polls where nothing was busy

    def test_a_change_between_green_polls_restarts_the_confirmation(self):
        two = {"workflows": [WF], "runs": [run("build"), run("lint")]}
        result, clock, _, _, _ = watch([GREEN, two, two])
        self.assertEqual(result, ("green", "2 checks"))
        self.assertEqual(len(clock.sleeps), 2)

    def test_a_busy_poll_between_greens_restarts_the_confirmation(self):
        busy = {"workflows": [WF], "runs": [run("build"), run("late", "queued", None)]}
        result, clock, _, _, _ = watch([GREEN, busy, GREEN, GREEN])
        self.assertEqual(result, ("green", "1 check"))
        self.assertEqual(len(clock.sleeps), 3)

    def test_suites_are_not_fetched_while_something_is_pending(self):
        _, _, api, _, _ = watch([{"workflows": [WF], "runs": [run("b", "queued", None)]}, GREEN])
        self.assertEqual(api.suite_fetches, 2)

    def test_no_green_from_a_fast_status_before_actions_starts(self):
        """Finding 1: a CLA status passes at once; Actions creates its run a minute later and fails."""
        clock = Clock()
        cla = stat("license/cla", "success")
        step = by_time(clock, [(60, {"statuses": [cla]}),
                               (120, {"statuses": [cla], "workflows": [wf(status="queued", conclusion=None)]}),
                               (None, {"statuses": [cla], "workflows": [wf(conclusion="failure")],
                                       "runs": [run("test", conclusion="failure")]})])
        result, clock, _, _, _ = watch([step], clock=clock)
        self.assertEqual(result, ("red", "test"))
        self.assertGreaterEqual(clock.t, T0 + 120)

    def test_without_actions_a_status_only_repo_goes_green_after_the_grace_period(self):
        result, clock, _, _, _ = watch([{"statuses": [stat("jenkins", "success")]}])
        self.assertEqual(result, ("green", "1 check"))
        self.assertGreaterEqual(clock.t, T0 + 300)

    def test_a_workflow_held_in_a_queue_never_turns_into_green(self):
        """Finding 2: two hours queued behind `concurrency:` with another app's check passing."""
        held = {"workflows": [wf(status="queued", conclusion=None)], "runs": [run("lint", suite=99, app="other")]}
        result, _, _, _, _ = watch([held])
        self.assertEqual(result, ("timeout", "2h; still pending: workflow CI"))

    def test_a_superseded_failed_run_does_not_make_red(self):
        """Finding 6: re-triggered workflow on the same SHA; the older run failed, the newer passed."""
        step = {"workflows": [wf(id=1, suite=10, conclusion="failure"), wf(id=2, suite=20)],
                "runs": [run("test", conclusion="failure", suite=10), run("test", suite=20)]}
        self.assertEqual(watch([step])[0], ("green", "1 check"))

    def test_a_workflow_with_no_jobs_still_goes_green(self):
        self.assertEqual(watch([{"workflows": [WF]}])[0], ("green", "0 checks"))

    def test_red_waits_for_everything_by_default(self):
        steps = [{"workflows": [WF], "runs": [run("unit", conclusion="failure"), run("e2e", "in_progress", None)]},
                 {"workflows": [WF], "runs": [run("unit", conclusion="failure"), run("e2e", conclusion="cancelled")]}]
        result, clock, _, _, _ = watch(steps)
        self.assertEqual(result, ("red", "unit, e2e (cancelled)"))
        self.assertEqual(len(clock.sleeps), 1)

    def test_red_waits_for_an_open_workflow(self):
        steps = [{"workflows": [WF, wf("E2E", status="queued", id=2, suite=20, workflow_id=200)],
                  "runs": [run("unit", conclusion="failure")]},
                 {"workflows": [WF, wf("E2E", id=2, suite=20, workflow_id=200)], "runs": [run("unit", conclusion="failure")]}]
        self.assertEqual(len(watch(steps)[1].sleeps), 1)

    def test_fail_fast_reports_red_on_the_first_failure(self):
        steps = [{"workflows": [WF], "runs": [run("unit", conclusion="failure"), run("e2e", "in_progress", None)]}]
        result, clock, _, _, _ = watch(steps, fail_fast=True)
        self.assertEqual(result, ("red", "unit"))
        self.assertEqual(clock.sleeps, [])

    def test_no_ci_when_nothing_appears_and_last_poll_lands_on_the_deadline(self):
        result, clock, api, _, _ = watch([{}])
        self.assertEqual(result, ("no CI", "nothing reported on this SHA within 5m"))
        self.assertEqual(clock.t, T0 + 300)  # sleeps were clamped to land exactly on the deadline
        self.assertEqual(api.suite_fetches, 0)

    def test_a_queued_workflow_postpones_no_ci(self):
        clock = Clock()
        step = by_time(clock, [(400, {"workflows": [wf(status="queued", conclusion=None)]}), (None, GREEN)])
        result, clock, _, _, _ = watch([step], clock=clock)
        self.assertEqual(result, ("green", "1 check"))
        self.assertGreater(clock.t, T0 + 400)

    def test_checks_appearing_late_but_inside_the_window_are_waited_for(self):
        self.assertEqual(watch([{}, {}, GREEN])[0][0], "green")

    def test_timeout_names_what_is_still_pending(self):
        steps = [{"workflows": [WF], "runs": [run("done"), run("e2e", "in_progress", None)]}]
        result, clock, _, _, _ = watch(steps, timeout=600)
        self.assertEqual(result, ("timeout", "10m; still pending: e2e"))
        self.assertTrue(T0 + 600 <= clock.t < T0 + 601)  # sleeps are clamped to the deadline (at least 1s)

    def test_timeout_names_open_suites(self):
        steps = [{"workflows": [WF], "runs": [run("A")], "suites": [suite("in_progress", 1, slug="ext")]}]
        self.assertEqual(watch(steps, timeout=60)[0], ("timeout", "1m; still pending: suite ext"))

    def test_timeout_during_errors_before_any_answer(self):
        result, _, _, _, _ = watch([cw.ApiError("HTTP 502", status=502)], timeout=100, error_window=10_000)
        self.assertEqual(result, ("timeout", "1m40s"))

    def test_too_many_items_is_an_error_not_a_partial_judgement(self):
        """Finding 7: never judge 1000 of 1001 check runs."""
        result, _, _, _, _ = watch([cw.TooMany("1001 check runs on this SHA; can't judge more than 1000")])
        self.assertEqual(result, ("error", "1001 check runs on this SHA; can't judge more than 1000"))

    def test_transient_errors_back_off_and_recover(self):
        steps = [cw.ApiError("HTTP 502", status=502), cw.ApiError("no response"), GREEN]
        result, clock, _, lines, _ = watch(steps)
        self.assertEqual(result[0], "green")
        self.assertEqual(clock.sleeps[:2], [15, 30])
        self.assertIn("GitHub error 2", lines[1])

    def test_error_streak_resets_after_a_good_answer(self):
        bad = cw.ApiError("HTTP 404", status=404)
        steps = [bad, bad, {"workflows": [WF], "runs": [run("a", "queued", None)]}, bad, bad, GREEN]
        self.assertEqual(watch(steps)[0][0], "green")

    def test_unknown_sha_stops_after_three_422s(self):
        exc = cw.ApiError("HTTP 422 from x: gh: No commit found for SHA: " + SHA + " (HTTP 422)", status=422)
        result, clock, _, _, _ = watch([exc])
        self.assertEqual(result[0], "error")
        self.assertIn("failing for 45s: HTTP 422", result[1])
        self.assertEqual(clock.sleeps, [15, 30])

    def test_persistent_transient_errors_stop_after_the_error_window(self):
        result, clock, _, _, _ = watch([cw.ApiError("HTTP 500", status=500)])
        self.assertEqual(result[0], "error")
        # The 5th backoff is cut short to poll once at the no-CI deadline (T0+300).
        self.assertEqual(clock.sleeps, [15, 30, 60, 120, 75, 300])
        self.assertIn("failing for 10m:", result[1])

    def test_rate_limit_waits_instead_of_counting_as_an_error(self):
        limited = cw.ApiError("HTTP 403: rate limit", status=403, wait=900)
        result, clock, _, lines, _ = watch([limited] * 4 + [GREEN], no_ci_after=5000)
        self.assertEqual(result[0], "green")
        self.assertEqual(clock.sleeps[:4], [900, 900, 900, 900])
        self.assertTrue(lines[0].startswith("rate limited"))

    def test_rate_limit_wait_is_clamped_to_the_overall_deadline(self):
        limited = cw.ApiError("HTTP 429", status=429, wait=5000)
        result, clock, _, _, _ = watch([{"workflows": [WF], "runs": [run("a", "queued", None)]}, limited],
                                       timeout=1000)
        self.assertEqual(result, ("timeout", "16m40s; still pending: a"))
        self.assertEqual(clock.t, T0 + 1000)

    def test_unknown_rate_logs_a_question_mark(self):
        clock = Clock()
        api = FakeApi([{"workflows": [WF], "runs": [run("a", "queued", None)]}, GREEN], rate=None)
        lines = []
        cw.Watcher(dict(CFG), api, clock, clock.sleep, lines.append).run()
        self.assertIn("rate ? left", lines[0])
        self.assertEqual(clock.sleeps[0], 30)


# ------------------------------------------------------------- the gh wrapper

def proc(stdout="", stderr="", rc=0):
    return subprocess.CompletedProcess([], rc, stdout, stderr)


def http(status, body, **headers):
    head = {"X-Ratelimit-Limit": "5000", "X-Ratelimit-Remaining": "4321", "X-Ratelimit-Reset": str(int(T0) + 1000)}
    head.update({k.replace("_", "-"): v for k, v in headers.items()})
    lines = [f"HTTP/2.0 {status} X"] + [f"{k}: {v}" for k, v in head.items() if v is not None]
    return "\n".join(lines) + "\n\n" + (body if isinstance(body, str) else json.dumps(body))


# The real answer for a SHA GitHub doesn't have (captured from api.github.com).
REAL_422_STDOUT = http(422, '{"message":"No commit found for SHA: ' + SHA + '","documentation_url":'
                            '"https://docs.github.com/rest/checks/runs#list-check-runs-for-a-git-reference",'
                            '"status":"422"}')
REAL_422_STDERR = f"gh: No commit found for SHA: {SHA} (HTTP 422)\n"


class GitHubWrapper(unittest.TestCase):
    def make(self, *outputs):
        calls = []
        outputs = list(outputs)

        def runner(argv, **kwargs):
            calls.append(argv)
            out = outputs.pop(0)
            if isinstance(out, BaseException):
                raise out
            return out
        return cw.GitHub("o/r", clock=lambda: T0, runner=runner), calls

    def test_success_returns_json_and_records_the_rate(self):
        gh, calls = self.make(proc(http(200, {"head": {"sha": SHA}})))
        self.assertEqual(gh.pr_head(5), SHA)
        self.assertEqual(calls, [["gh", "api", "-i", "repos/o/r/pulls/5"]])
        self.assertEqual(gh.rate, (5000, 4321, int(T0) + 1000))

    def test_missing_rate_headers_leave_the_rate_alone(self):
        gh, _ = self.make(proc(http(200, {}, X_Ratelimit_Limit=None)))
        gh.get("x")
        self.assertIsNone(gh.rate)

    def test_conditional_request_answers_304_from_cache_for_free(self):
        """Finding 10: `gh api` exits 1 on a 304 with an empty body (checked live); GitHub doesn't count it."""
        gh, calls = self.make(proc(http(200, {"a": 1}, ETag='W/"abc"')),
                              proc(http(304, ""), "gh: HTTP 304\n", 1),
                              proc(http(200, {"a": 2}, ETag='W/"def"')),
                              proc(http(304, ""), "gh: HTTP 304\n", 1))
        self.assertEqual(gh.get("x"), {"a": 1})
        self.assertEqual(gh.get("x"), {"a": 1})
        self.assertEqual(gh.calls, 1)
        self.assertEqual(calls[1], ["gh", "api", "-i", "x", "-H", 'If-None-Match: W/"abc"'])
        self.assertEqual(gh.get("x"), {"a": 2})
        self.assertEqual(calls[2][-1], 'If-None-Match: W/"abc"')
        self.assertEqual(gh.get("x"), {"a": 2})
        self.assertEqual(calls[3][-1], 'If-None-Match: W/"def"')
        self.assertEqual(gh.calls, 2)

    def test_a_304_without_a_cached_copy_is_an_error(self):
        gh, _ = self.make(proc(http(304, ""), "gh: HTTP 304\n", 1))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("x")
        self.assertFalse(cm.exception.fatal)

    def test_pages_until_total_count(self):
        page1 = {"total_count": 150, "check_runs": [run(f"r{i}") for i in range(100)]}
        page2 = {"total_count": 150, "check_runs": [run(f"r{i}") for i in range(100, 150)]}
        gh, calls = self.make(proc(http(200, page1)), proc(http(200, page2)))
        self.assertEqual(len(gh.check_runs(SHA)), 150)
        self.assertEqual([c[3] for c in calls], [f"repos/o/r/commits/{SHA}/check-runs?per_page=100&page=1",
                                                 f"repos/o/r/commits/{SHA}/check-runs?per_page=100&page=2"])
        self.assertEqual(gh.calls, 2)

    def test_an_empty_page_stops_paging_even_if_total_count_lies(self):
        gh, calls = self.make(proc(http(200, {"total_count": 9, "statuses": [stat("a", "success")]})),
                              proc(http(200, {"total_count": 9, "statuses": []})))
        self.assertEqual(len(gh.statuses(SHA)), 1)
        self.assertEqual(len(calls), 2)

    def test_more_than_the_page_cap_is_refused_not_truncated(self):
        """Finding 7: the failing run on page 11 must not silently vanish."""
        full = {"total_count": 1001, "check_runs": [run("ok")] * 100}
        gh, calls = self.make(*[proc(http(200, full))] * cw.MAX_PAGES)
        with self.assertRaises(cw.TooMany) as cm:
            gh.check_runs(SHA)
        self.assertEqual(str(cm.exception), "1001 check runs on this SHA; can't judge more than 1000")
        self.assertEqual(len(calls), cw.MAX_PAGES)

    def test_workflow_runs_endpoint_keeps_its_query(self):
        gh, calls = self.make(proc(http(200, {"total_count": 1, "workflow_runs": [WF]})))
        self.assertEqual(gh.workflow_runs(SHA), [WF])
        self.assertEqual(calls[0][3], f"repos/o/r/actions/runs?head_sha={SHA}&per_page=100&page=1")

    def test_suites_endpoint(self):
        gh, calls = self.make(proc(http(200, {"total_count": 1, "check_suites": [suite("completed", 1)]})))
        self.assertEqual(len(gh.suites(SHA)), 1)
        self.assertIn("/check-suites?", calls[0][3])

    def test_real_422_for_an_unknown_sha_is_fatal_and_says_why(self):
        gh, _ = self.make(proc(REAL_422_STDOUT, REAL_422_STDERR, 1))
        with self.assertRaises(cw.ApiError) as cm:
            gh.check_runs(SHA)
        self.assertTrue(cm.exception.fatal)
        self.assertIn(f"No commit found for SHA: {SHA}", str(cm.exception))

    def test_not_found_is_fatal_and_carries_gh_stderr(self):
        gh, _ = self.make(proc(http(404, {"message": "Not Found"}), "gh: Not Found (HTTP 404)\n", 1))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("repos/o/r/pulls/1")
        self.assertTrue(cm.exception.fatal)
        self.assertIsNone(cm.exception.wait)
        self.assertEqual(str(cm.exception), "HTTP 404 from repos/o/r/pulls/1: gh: Not Found (HTTP 404)")

    def test_server_error_is_transient(self):
        gh, _ = self.make(proc(http(502, "bad gateway"), "", 1))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("x")
        self.assertFalse(cm.exception.fatal)
        self.assertEqual(str(cm.exception), "HTTP 502 from x")

    def test_no_http_response_is_transient(self):
        gh, _ = self.make(proc("", "error connecting to api.github.com\n", 1))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("x")
        self.assertEqual((cm.exception.status, cm.exception.fatal), (0, False))
        self.assertIn("no response", str(cm.exception))

    def test_exhausted_primary_limit_waits_until_reset(self):
        gh, _ = self.make(proc(http(403, {"message": "API rate limit exceeded"}, X_Ratelimit_Remaining="0"), "", 1))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("x")
        self.assertEqual(cm.exception.wait, 1005)

    def test_rate_limit_reset_in_the_past_still_waits_a_minute(self):
        gh, _ = self.make(proc(http(403, "secondary rate limit", X_Ratelimit_Reset=None), "", 1))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("x")
        self.assertEqual(cm.exception.wait, 60)

    def test_retry_after_wins(self):
        gh, _ = self.make(proc(http(429, "{}", Retry_After="42"), "", 1))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("x")
        self.assertEqual(cm.exception.wait, 42)

    def test_plain_forbidden_is_fatal_not_a_rate_limit(self):
        gh, _ = self.make(proc(http(403, {"message": "Resource not accessible"}), "", 1))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("x")
        self.assertEqual((cm.exception.wait, cm.exception.fatal), (None, True))

    def test_gh_missing_is_fatal(self):
        gh, _ = self.make(FileNotFoundError("gh"))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("x")
        self.assertTrue(cm.exception.fatal)

    def test_gh_hanging_is_transient(self):
        gh, _ = self.make(subprocess.TimeoutExpired("gh", 60))
        with self.assertRaises(cw.ApiError) as cm:
            gh.get("x")
        self.assertFalse(cm.exception.fatal)

    def test_unreadable_json_is_an_error(self):
        gh, _ = self.make(proc(http(200, "{not json")))
        with self.assertRaises(cw.ApiError):
            gh.get("x")

    def test_pr_without_head(self):
        gh, _ = self.make(proc(http(200, {})))
        self.assertIsNone(gh.pr_head(1))


# ------------------------------------------------------------------- wake

LIVE = proc(stdout=json.dumps({"Id": "a", "Archived": False}))


class Wake(unittest.TestCase):
    def runner(self, *sends, then=None, inspect=None):
        """Fake `paseo`: inspect answers from `inspect` (a live agent by default), send from `sends`
        in order, then `then`."""
        calls = []
        sends = list(sends)
        inspects = list(inspect or [])

        def fake(argv, **kwargs):
            calls.append((argv, kwargs))
            if argv[1] == "inspect":
                r = inspects.pop(0) if inspects else LIVE
            else:
                r = sends.pop(0) if sends else then
            if isinstance(r, BaseException):
                raise r
            return r
        return fake, calls

    def sends(self, calls):
        return [c for c in calls if c[0][1] == "send"]

    def test_sends_one_queued_no_wait_message_without_the_callers_agent_id(self):
        fake, calls = self.runner(proc())
        lines, sleeps = [], []
        with mock.patch.dict(os.environ, {"PASEO_AGENT_ID": "self-id"}):
            self.assertEqual(cw.send_wake("agent-1", "ci_wait: hi", lines.append, sleeps.append, runner=fake),
                             ("delivered", None))
        self.assertEqual([argv for argv, _ in calls],
                         [["paseo", "inspect", "agent-1", "--json"],
                          ["paseo", "send", "agent-1", "--behavior", "queue", "--no-wait", "--prompt", "ci_wait: hi"]])
        self.assertTrue(all("PASEO_AGENT_ID" not in kwargs["env"] for _, kwargs in calls))
        self.assertEqual(sleeps, [])
        self.assertEqual(lines, ["woke agent-1 (attempt 1)"])

    def test_retries_with_backoff_then_succeeds(self):
        fake, calls = self.runner(proc(stderr="daemon down", rc=1), OSError("boom"), proc())
        lines, sleeps = [], []
        self.assertEqual(cw.send_wake("a", "m", lines.append, sleeps.append, runner=fake), ("delivered", None))
        self.assertEqual(sleeps, [5, 20])
        self.assertEqual(lines[:2], ["wake attempt 1 failed: paseo send: daemon down",
                                     "wake attempt 2 failed: paseo send: boom"])

    def test_keeps_retrying_every_five_minutes_until_the_timeout(self):
        """Finding 4: a daemon down for an hour must not lose the wake."""
        fake, calls = self.runner(proc(rc=3), proc(stdout="nope", rc=1), subprocess.TimeoutExpired("paseo", 60),
                                  then=proc(rc=1))
        lines, sleeps = [], []
        outcome, error = cw.send_wake("a", "m", lines.append, sleeps.append, give_up_after=7200, runner=fake)
        self.assertEqual((outcome, error), ("failed", "paseo send: exit 1"))
        self.assertEqual(sleeps[:4], [5, 20, 60, 300])
        self.assertEqual(set(sleeps[3:]), {300})
        self.assertLessEqual(sum(sleeps), 7200)
        self.assertGreater(sum(sleeps) + 300, 7200)
        self.assertEqual(len(lines), len(self.sends(calls)))
        self.assertEqual(lines[0], "wake attempt 1 failed: paseo send: exit 3")
        self.assertEqual(lines[1], "wake attempt 2 failed: paseo send: nope")

    def test_a_late_success_after_many_failures_is_delivered(self):
        fake, calls = self.runner(*[proc(rc=1)] * 12, then=proc())
        self.assertEqual(cw.send_wake("a", "m", lambda line: None, lambda s: None, give_up_after=7200, runner=fake),
                         ("delivered", None))
        self.assertEqual(len(self.sends(calls)), 13)

    def test_never_messages_an_archived_or_gone_agent(self):
        """Issue #12: a message to an archived agent unarchives and wakes it."""
        archived = proc(stdout=json.dumps({"Id": "a", "Archived": True}))
        gone = proc(stderr='{"error":{"code":"AGENT_NOT_FOUND","message":"Agent not found: a"}}', rc=1)
        for answer, why in ((archived, "the agent is archived, and a message would revive it"),
                            (gone, "the agent isn't in Paseo any more")):
            with self.subTest(why=why):
                fake, calls = self.runner(proc(), inspect=[answer])
                lines = []
                self.assertEqual(cw.send_wake("a", "m", lines.append, lambda s: None, runner=fake), ("skipped", why))
                self.assertEqual(self.sends(calls), [])
                self.assertEqual(lines, [f"not waking a: {why}"])

    def test_archived_between_attempts_stops_the_retries(self):
        archived = proc(stdout=json.dumps({"Archived": True}))
        fake, calls = self.runner(proc(rc=1), proc(), inspect=[LIVE, archived])
        outcome, _ = cw.send_wake("a", "m", lambda line: None, lambda s: None, runner=fake)
        self.assertEqual(outcome, "skipped")
        self.assertEqual(len(self.sends(calls)), 1)

    def test_an_inspect_failure_is_a_failed_attempt_and_retried(self):
        fake, calls = self.runner(proc(), inspect=[proc(stderr="daemon down", rc=1), proc(stdout="not json"),
                                                   proc(stdout="[]"), OSError("no paseo")])
        lines = []
        self.assertEqual(cw.send_wake("a", "m", lines.append, lambda s: None, runner=fake), ("delivered", None))
        self.assertEqual(lines, ["wake attempt 1 failed: paseo inspect: daemon down",
                                 "wake attempt 2 failed: paseo inspect: bad JSON",
                                 "wake attempt 3 failed: paseo inspect: expected a JSON object",
                                 "wake attempt 4 failed: paseo inspect: no paseo",
                                 "woke a (attempt 5)"])

    def test_short_timeouts_still_get_the_first_retries(self):
        self.assertEqual(cw.wake_delays(1), [0, 5, 20, 60])
        self.assertEqual(cw.wake_delays(385), [0, 5, 20, 60, 300])


# ------------------------------------------------------------------ commands

class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        self.setup = os.path.join(self.dir, "setup.json")
        with open(self.setup, "w") as fh:
            json.dump({"repo": {"name": "o/r"}}, fh)
        self.wdir = os.path.join(self.dir, "ci_wait")
        env = mock.patch.dict(os.environ, {"PASEO_AGENT_ID": "env-agent", "XDG_CACHE_HOME": os.path.join(self.dir, "cache")})
        env.start()
        self.addCleanup(env.stop)

    def main(self, *argv, **kwargs):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cw.main(list(argv)) if not kwargs else cw.guarded(kwargs["fn"])
        return code, out.getvalue(), err.getvalue()

    def states(self):
        return [cw.read_json(os.path.join(self.wdir, f)) for f in sorted(os.listdir(self.wdir)) if f.endswith(".json")]


class Paths(TempDirTest):
    def test_watch_dir_sits_next_to_the_setup_file(self):
        self.assertEqual(cw.watch_dir(self.setup), self.wdir)

    def test_watch_dir_falls_back_to_the_user_cache(self):
        self.assertEqual(cw.watch_dir(None), os.path.join(self.dir, "cache", "paseo-orchestration", "ci_wait"))
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": "", "HOME": "/home/x"}):
            self.assertEqual(cw.watch_dir(None), "/home/x/.cache/paseo-orchestration/ci_wait")

    def test_repo_from_setup_refuses_bad_files(self):
        self.assertEqual(cw.repo_from_setup(self.setup), "o/r")
        for content in ("{not json", "[]", '{"repo": {}}'):
            with open(self.setup, "w") as fh:
                fh.write(content)
            with self.assertRaises(cw.Refuse):
                cw.repo_from_setup(self.setup)
        with self.assertRaises(cw.Refuse):
            cw.repo_from_setup(os.path.join(self.dir, "missing.json"))


class Start(TempDirTest):
    def start(self, *extra, clock=lambda: T0):
        spawn = mock.Mock()
        argv = ["start", "--pr", "7", "--sha", SHA, "--setup", self.setup, *extra]
        code, out, err = self.main(fn=lambda: cw.cmd_start(cw.build_parser().parse_args(argv), spawn, clock))
        return code, out, err, spawn

    def test_detaches_into_a_new_session_and_prints_one_line(self):
        code, out, err, spawn = self.start()
        self.assertEqual(code, 0)
        state = self.states()[0]
        self.assertEqual(out, f"ci_wait started: id={state['id']} log={state['log']}\n")
        self.assertTrue(state["id"].startswith("pr7-aaaaaaa-"))
        argv, kwargs = spawn.call_args
        self.assertEqual(argv[0], [sys.executable, SCRIPT, "_watch", state["statePath"]])
        self.assertTrue(kwargs["start_new_session"])
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["cwd"], self.wdir)
        self.assertEqual((state["status"], state["agent"], state["repo"], state["wake"], state["result"],
                          state["delivered"]), ("starting", "env-agent", "o/r", True, None, None))
        self.assertEqual(state["config"], {k: v for k, v in CFG.items() if k != "sha"})

    def test_explicit_agent_repo_and_timings_win(self):
        self.start("--agent", "other", "--repo", "x/y", "--timeout", "60", "--fail-fast")
        state = self.states()[0]
        self.assertEqual((state["agent"], state["repo"], state["config"]["timeout"], state["config"]["fail_fast"]),
                         ("other", "x/y", 60, True))

    def test_uppercase_sha_is_normalized(self):
        self.start("--sha", SHA.upper())
        self.assertEqual(self.states()[0]["sha"], SHA)

    def test_refuses_without_an_agent_to_wake(self):
        with mock.patch.dict(os.environ, {"PASEO_AGENT_ID": "  "}):
            code, _, err, spawn = self.start()
        self.assertEqual(code, 2)
        self.assertIn("no agent to wake", err)
        spawn.assert_not_called()
        self.assertFalse(os.path.exists(self.wdir))

    def test_no_wake_needs_no_agent(self):
        with mock.patch.dict(os.environ, {"PASEO_AGENT_ID": ""}):
            code, _, _, _ = self.start("--no-wake")
        self.assertEqual(code, 0)
        self.assertFalse(self.states()[0]["wake"])

    def test_refuses_short_or_bad_shas(self):
        for bad in (SHA[:7], "g" * 40, SHA + "a"):
            code, _, err, _ = self.start("--sha", bad)
            self.assertEqual(code, 2, bad)
            self.assertIn("full 40- or 64-character", err)

    def test_accepts_sha256_object_ids(self):
        self.assertEqual(self.start("--sha", "c" * 64)[0], 0)

    def test_refuses_without_a_repo(self):
        argv = ["start", "--pr", "7", "--sha", SHA]
        code, _, err = self.main(*argv)
        self.assertEqual(code, 2)
        self.assertIn("need --repo", err)
        code, _, err = self.main(*argv, "--repo", "not a repo")
        self.assertIn("got 'not a repo'", err)

    def test_refuses_an_unreadable_setup(self):
        code, _, err = self.main("start", "--pr", "7", "--sha", SHA, "--setup", os.path.join(self.dir, "nope.json"))
        self.assertEqual(code, 2)
        self.assertIn("can't read setup file", err)

    def test_refuses_non_positive_numbers(self):
        self.assertEqual(self.start("--timeout", "0")[0], 2)
        code, _, err = self.main("start", "--pr", "0", "--sha", SHA, "--repo", "o/r")
        self.assertEqual(code, 2)
        self.assertIn("--pr", err)

    def test_spawn_failure_exits_8_and_marks_the_watch_done(self):
        spawn = mock.Mock(side_effect=OSError("fork failed"))
        argv = ["start", "--pr", "7", "--sha", SHA, "--setup", self.setup]
        code, out, err = self.main(fn=lambda: cw.cmd_start(cw.build_parser().parse_args(argv), spawn, lambda: T0))
        self.assertEqual(code, 8)
        self.assertEqual(out, "")
        state = self.states()[0]
        self.assertEqual((state["status"], state["result"]), ("done", "error"))

    def test_same_second_starts_get_distinct_ids(self):
        self.start("--agent", "one")
        self.start("--agent", "two")
        ids = sorted(s["id"] for s in self.states())
        self.assertEqual(ids[1], ids[0] + "-2")

    def test_a_live_watch_for_the_same_sha_and_agent_is_not_duplicated(self):
        self.start()
        first = self.states()[0]
        cw.write_json(first["statePath"], dict(first, status="running", pid=os.getpid(),
                                               pidStart=cw.proc_start(os.getpid())))
        code, out, _, spawn = self.start(clock=lambda: T0 + 5)
        self.assertEqual(code, 0)
        self.assertEqual(out, f"ci_wait already running: id={first['id']} log={first['log']}\n")
        spawn.assert_not_called()

    def test_a_reused_pid_does_not_count_as_a_live_watch(self):
        """Finding 8: the pid now belongs to another process (here: this test), started at another time."""
        self.start()
        first = self.states()[0]
        cw.write_json(first["statePath"], dict(first, status="running", pid=os.getpid(),
                                               pidStart="Thu Jan  1 00:00:00 1970"))
        self.assertIn("started", self.start(clock=lambda: T0 + 100)[1])

    def test_a_watch_still_starting_within_the_grace_period_is_not_duplicated(self):
        self.start()
        self.assertIn("already running", self.start(clock=lambda: T0 + 30)[1])

    def test_dead_done_stale_or_different_watches_do_not_block_a_new_one(self):
        self.start()
        first = self.states()[0]
        with open(os.path.join(self.wdir, "junk.json"), "w") as fh:
            fh.write("{broken")
        with open(os.path.join(self.wdir, "notes.txt"), "w") as fh:
            fh.write("ignored")
        # Never got past "starting" and the grace period is over.
        self.assertIn("started", self.start(clock=lambda: T0 + 61)[1])
        # Dead process. (Each start leaves a "starting" watch, so space them past the grace period.)
        cw.write_json(first["statePath"], dict(first, status="running", pid=99999999))
        with mock.patch.object(cw, "pid_alive", return_value=False):
            self.assertIn("started", self.start(clock=lambda: T0 + 200)[1])
        # Finished.
        cw.write_json(first["statePath"], dict(first, status="done", pid=os.getpid()))
        self.assertIn("started", self.start(clock=lambda: T0 + 400)[1])
        # Different agent.
        cw.write_json(first["statePath"], dict(first, status="running", pid=os.getpid()))
        self.assertIn("started", self.start("--agent", "someone-else", clock=lambda: T0 + 401)[1])


class Status(TempDirTest):
    def write(self, wid="w1", **state):
        os.makedirs(self.wdir, exist_ok=True)
        base = {"id": wid, "repo": "o/r", "pr": 7, "sha": SHA, "agent": "a", "createdAt": cw.iso(T0),
                "log": "/x.log", "statePath": "/x.json", "config": {}, "pid": None, "result": None}
        cw.write_json(os.path.join(self.wdir, f"{wid}.json"), dict(base, **state))

    def status(self, *watch_id, clock=lambda: T0):
        argv = ["status", *watch_id, "--setup", self.setup]
        code, out, err = self.main(fn=lambda: cw.cmd_status(cw.build_parser().parse_args(argv), clock))
        return code, [json.loads(line) for line in out.splitlines()], err

    def test_prints_one_json_object_without_internal_fields(self):
        self.write(status="done", result="green", message="ci_wait: ...", delivered=True)
        code, data, _ = self.status("w1")
        self.assertEqual(code, 0)
        self.assertEqual((data[0]["status"], data[0]["result"], data[0]["delivered"]), ("done", "green", True))
        self.assertNotIn("config", data[0])
        self.assertNotIn("pid", data[0])

    def test_a_running_watch_whose_process_is_gone_is_dead(self):
        self.write(status="running", pid=99999999)
        with mock.patch.object(cw, "pid_alive", return_value=False):
            self.assertEqual(self.status("w1")[1][0]["status"], "dead")

    def test_a_waking_watch_whose_process_is_gone_is_dead_with_its_result(self):
        """What poll.py looks for: a result that was reached but never delivered."""
        self.write(status="waking", pid=99999999, result="red", message="ci_wait: ... red: x", delivered=False)
        with mock.patch.object(cw, "pid_alive", return_value=False):
            data = self.status("w1")[1][0]
        self.assertEqual((data["status"], data["result"], data["delivered"]), ("dead", "red", False))

    def test_a_reused_pid_is_dead(self):
        self.write(status="running", pid=os.getpid(), pidStart="Thu Jan  1 00:00:00 1970")
        self.assertEqual(self.status("w1")[1][0]["status"], "dead")

    def test_a_live_running_watch_stays_running(self):
        self.write(status="running", pid=os.getpid(), pidStart=cw.proc_start(os.getpid()))
        self.assertEqual(self.status("w1")[1][0]["status"], "running")

    def test_when_ps_fails_a_live_pid_is_trusted(self):
        self.write(status="running", pid=os.getpid(), pidStart="whenever")
        with mock.patch.object(cw, "proc_start", return_value=None):
            self.assertEqual(self.status("w1")[1][0]["status"], "running")

    def test_without_an_id_lists_every_watch_one_per_line(self):
        self.write("w1", status="done", result="green", delivered=True)
        self.write("w2", status="running", pid=99999999)
        with mock.patch.object(cw, "pid_alive", return_value=False):
            code, data, _ = self.status()
        self.assertEqual(code, 0)
        self.assertEqual([(d["id"], d["status"]) for d in data], [("w1", "done"), ("w2", "dead")])

    def test_without_an_id_and_no_watches_prints_nothing(self):
        self.assertEqual(self.status(), (0, [], ""))

    def test_unknown_or_unsafe_ids_are_refused(self):
        os.makedirs(self.wdir)
        self.assertEqual(self.status("missing")[0], 2)
        code, _, err = self.status("../setup")
        self.assertEqual(code, 2)
        self.assertIn("bad watch id", err)

    def test_status_through_main(self):
        self.write(status="done", result="red")
        code, out, _ = self.main("status", "w1", "--setup", self.setup)
        self.assertEqual(json.loads(out)["result"], "red")


class RunWatch(TempDirTest):
    def make_state(self, wake=True, agent="agent-1"):
        os.makedirs(self.wdir, exist_ok=True)
        config = {k: v for k, v in CFG.items() if k != "sha"}
        return cw.create_state(self.wdir, "w", {"repo": "o/r", "pr": 7, "sha": SHA, "agent": agent, "wake": wake,
                                                "config": config, "createdAt": cw.iso(T0), "status": "starting",
                                                "pid": None})

    def run_watch(self, steps, wake_ok=("delivered", None), foreground=False, head=SHA, api=None, wake_fn=None, **state_kw):
        state = self.make_state(**state_kw)
        clock = Clock()
        api = api or FakeApi(steps, head=head)
        sent = []

        def default_wake(agent, message, log, sleep, give_up_after):
            try:
                during = cw.read_json(state["statePath"])
            except FileNotFoundError:
                during = None
            sent.append((agent, message, give_up_after, during))
            return wake_ok
        out = io.StringIO()
        with contextlib.redirect_stderr(io.StringIO()):
            code = cw.run_watch(state["statePath"], foreground, api, clock, clock.sleep, wake_fn or default_wake, out)
        try:
            with open(state["log"]) as fh:
                log = fh.read()
            final = cw.read_json(state["statePath"])
        except FileNotFoundError:
            log, final = "", None
        return code, final, sent, log, out.getvalue()

    def test_green_wakes_the_agent_once_and_records_everything(self):
        code, state, sent, log, out = self.run_watch([GREEN])
        message = f"ci_wait: o/r PR #7 {SHA}: green (1 check)"
        self.assertEqual(code, 0)
        self.assertEqual([s[:3] for s in sent], [("agent-1", message, 7200)])
        self.assertEqual((state["status"], state["result"], state["message"], state["delivered"]),
                         ("done", "green", message, True))
        self.assertNotIn("skipped", state)
        self.assertEqual((state["pid"], state["pidStart"]), (os.getpid(), cw.proc_start(os.getpid())))
        self.assertIn("lastPoll", state)
        self.assertIn("watching o/r PR #7", log)
        self.assertIn(f"result: {message}", log)
        self.assertEqual(out, "")

    def test_while_waking_the_file_says_result_reached_and_not_delivered(self):
        """The poll.py contract: status "waking", the result and message, delivered false."""
        _, _, sent, _, _ = self.run_watch([GREEN])
        during = sent[0][3]
        self.assertEqual((during["status"], during["result"], during["delivered"]), ("waking", "green", False))

    def test_restores_the_previous_sigterm_handler(self):
        before = signal.getsignal(signal.SIGTERM)
        self.run_watch([GREEN])
        self.assertIs(signal.getsignal(signal.SIGTERM), before)

    def test_each_result_maps_to_its_exit_code(self):
        cases = [([{"workflows": [WF], "runs": [run("a", conclusion="failure")]}], 3, "red: a"),
                 ([{}], 4, "no CI (nothing reported on this SHA within 5m)"),
                 ([{"workflows": [WF], "runs": [run("a", "queued", None)]}], 5, "timeout (2h; still pending: a)"),
                 ([cw.ApiError("HTTP 401", status=401)], 6, "error (GitHub API failing for 45s: HTTP 401; log ")]
        for steps, want, text in cases:
            with self.subTest(want=want):
                code, state, sent, _, _ = self.run_watch(steps)
                self.assertEqual(code, want)
                self.assertIn(text, sent[0][1])

    def test_notes_when_the_pr_head_moved_on(self):
        _, state, sent, _, _ = self.run_watch([GREEN], head=OTHER_SHA)
        self.assertTrue(sent[0][1].endswith(f"green (1 check); PR head is now {OTHER_SHA}"))

    def test_no_pr_head_failure_stops_the_wake(self):
        for exc in (cw.ApiError("HTTP 502", status=502), AttributeError("'list' object has no attribute 'get'")):
            with self.subTest(exc=type(exc).__name__):
                code, _, sent, log, _ = self.run_watch([GREEN], head=exc)
                self.assertEqual(code, 0)
                self.assertNotIn("PR head", sent[0][1])
                self.assertIn(f"couldn't read the PR head: {exc}", log)

    def test_skipped_wake_exits_7_and_records_why(self):
        """Issue #12: the merger was archived (or deleted) while CI ran."""
        code, state, _, log, _ = self.run_watch([GREEN], wake_ok=("skipped", "the agent is archived"))
        self.assertEqual(code, 7)
        self.assertEqual((state["status"], state["delivered"], state["skipped"]),
                         ("done", False, "the agent is archived"))
        self.assertNotIn("NOT woken", log)

    def test_undelivered_wake_exits_7_and_says_so_in_log_and_state(self):
        code, state, _, log, _ = self.run_watch([GREEN], wake_ok=("failed", "paseo send: exit 1"))
        self.assertEqual(code, 7)
        self.assertEqual((state["status"], state["delivered"]), ("done", False))
        self.assertIn("the agent was NOT woken", log)

    def test_no_wake_foreground_prints_the_message_instead(self):
        code, state, sent, log, out = self.run_watch([GREEN], foreground=True, wake=False, agent="")
        self.assertEqual(code, 0)
        self.assertEqual(sent, [])
        self.assertEqual(out, f"ci_wait: o/r PR #7 {SHA}: green (1 check)\n")
        self.assertEqual((state["status"], state["delivered"]), ("done", True))
        self.assertIn("for agent -", log)
        self.assertIn("--no-wake: not sending", log)

    def test_a_crash_still_wakes_the_agent_with_an_error(self):
        code, state, sent, log, _ = self.run_watch([RuntimeError("kaboom")])
        self.assertEqual(code, 6)
        self.assertIn("error (watcher crashed: RuntimeError: kaboom; log ", sent[0][1])
        self.assertIn("Traceback", log)

    def test_sigterm_before_a_result_still_wakes_the_agent_with_an_error(self):
        def term(_i):
            os.kill(os.getpid(), signal.SIGTERM)
            return {}
        code, _, sent, _, _ = self.run_watch([term])
        self.assertEqual(code, 6)
        self.assertIn("watcher stopped by SIGTERM before CI ended", sent[0][1])

    def test_sigterm_after_the_result_is_ignored(self):
        """Finding 3b: a SIGTERM while reading the PR head, or while waking, must not lose the wake."""
        class TermOnHead(FakeApi):
            def pr_head(self, pr):
                os.kill(os.getpid(), signal.SIGTERM)
                return SHA
        code, state, sent, _, _ = self.run_watch(None, api=TermOnHead([GREEN]))
        self.assertEqual((code, state["status"], state["delivered"]), (0, "done", True))
        self.assertIn("green (1 check)", sent[0][1])

        def term_then_deliver(agent, message, log, sleep, give_up_after):
            os.kill(os.getpid(), signal.SIGTERM)
            return "delivered", None
        code, state, _, _, _ = self.run_watch([GREEN], wake_fn=term_then_deliver)
        self.assertEqual((code, state["status"], state["delivered"]), (0, "done", True))

    def test_watch_directory_removed_mid_watch_still_wakes(self):
        """Finding 3a: the run dir holding the setup file (and so ci_wait/) can be deleted under us."""
        wdir = self.wdir

        def gone(i):
            shutil.rmtree(wdir, ignore_errors=True)
            return GREEN
        code, final, sent, _, _ = self.run_watch([gone])
        self.assertEqual(code, 0)
        self.assertIsNone(final)
        self.assertIn("green (1 check)", sent[0][1])

    def test_an_unopenable_log_file_does_not_stop_the_watch(self):
        state = self.make_state()
        cw.write_json(state["statePath"], dict(state, log=os.path.join(self.dir, "no", "such", "dir", "w.log")))
        clock, sent = Clock(), []
        with contextlib.redirect_stderr(io.StringIO()):
            code = cw.run_watch(state["statePath"], False, FakeApi([GREEN]), clock, clock.sleep,
                                lambda *a: sent.append(a[1]) or ("delivered", None), io.StringIO())
        self.assertEqual(code, 0)
        self.assertEqual(len(sent), 1)

    def test_default_api_is_the_real_github_wrapper_and_default_wake_is_paseo(self):
        state = self.make_state()
        with mock.patch.object(cw, "GitHub") as gh_cls, mock.patch.object(cw, "send_wake", return_value=("delivered", None)) as w, \
                contextlib.redirect_stderr(io.StringIO()):
            gh_cls.return_value = FakeApi([GREEN])
            clock = Clock()
            cw.run_watch(state["statePath"], clock=clock, sleep=clock.sleep, out=io.StringIO())
        self.assertEqual(gh_cls.call_args[0], ("o/r",))
        self.assertEqual(w.call_args[0][0], "agent-1")


# ------------------------------------------------------- end to end, fake bins

FAKE_GH = r'''
import json, os, sys, time
fixture = json.load(open(os.environ["FAKE_FIXTURE"]))
path = next(a for a in sys.argv[1:] if a.startswith("repos/"))
record = os.environ["FAKE_RECORD"] + ".gh"
first = not os.path.exists(record)
with open(record, "a") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
if first:
    time.sleep(fixture.get("first_delay", 0))
for key, body in fixture["routes"].items():
    if key in path:
        print("HTTP/2.0 200 OK\nX-Ratelimit-Limit: 5000\nX-Ratelimit-Remaining: 4999\n"
              f"X-Ratelimit-Reset: {int(time.time()) + 3600}\n")
        print(json.dumps(body))
        sys.exit(0)
print("HTTP/2.0 404 Not Found\n\n{}")
sys.stderr.write("gh: Not Found (HTTP 404)\n")
sys.exit(1)
'''

FAKE_PASEO = r'''
import json, os, sys
kind = "inspect" if sys.argv[1] == "inspect" else "paseo"
with open(os.environ["FAKE_RECORD"] + "." + kind, "a") as fh:
    fh.write(json.dumps({"argv": sys.argv[1:], "agentEnv": os.environ.get("PASEO_AGENT_ID")}) + "\n")
if kind == "inspect":
    print(json.dumps({"Id": sys.argv[2], "Archived": False}))
'''


class EndToEnd(TempDirTest):
    def setUp(self):
        super().setUp()
        bindir = os.path.join(self.dir, "bin")
        os.makedirs(bindir)
        for name, body in (("gh", FAKE_GH), ("paseo", FAKE_PASEO)):
            path = os.path.join(bindir, name)
            with open(path, "w") as fh:
                fh.write(f"#!{sys.executable}\n{body}")
            os.chmod(path, 0o755)
        self.record = os.path.join(self.dir, "record")
        self.fixture = os.path.join(self.dir, "fixture.json")
        self.env = dict(os.environ, PATH=bindir + os.pathsep + os.environ["PATH"],
                        FAKE_RECORD=self.record, FAKE_FIXTURE=self.fixture, PASEO_AGENT_ID="merger-1")

    def routes(self, first_delay=0, runs=None):
        runs = [run("build")] if runs is None else runs
        with open(self.fixture, "w") as fh:
            json.dump({"first_delay": first_delay, "routes": {
                "/actions/runs": {"total_count": 1, "workflow_runs": [WF]},
                "/check-runs": {"total_count": len(runs), "check_runs": runs},
                "/status": {"total_count": 0, "statuses": []},
                "/check-suites": {"total_count": 1, "check_suites": [suite("completed", 1)]},
                "/pulls/7": {"head": {"sha": SHA}}}}, fh)

    def recorded(self, kind):
        try:
            with open(f"{self.record}.{kind}") as fh:
                return [json.loads(line) for line in fh]
        except FileNotFoundError:
            return []

    def test_start_returns_at_once_and_the_detached_watcher_wakes_the_agent(self):
        self.routes(first_delay=1.0)  # the watcher's first gh call takes a second; start must not wait for it
        began = time.monotonic()
        proc = subprocess.Popen([sys.executable, SCRIPT, "start", "--pr", "7", "--sha", SHA, "--setup", self.setup,
                                 "--min-interval", "1", "--max-interval", "1"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env)
        stdout, stderr = proc.communicate(timeout=30)
        elapsed = time.monotonic() - began
        self.assertEqual(proc.returncode, 0, stderr)
        self.assertEqual(len(stdout.splitlines()), 1)
        self.assertTrue(stdout.startswith("ci_wait started: id=pr7-aaaaaaa-"))
        self.assertLess(elapsed, 1.0)
        self.assertEqual(self.recorded("paseo"), [])

        deadline = time.monotonic() + 30
        while not self.recorded("paseo") and time.monotonic() < deadline:
            time.sleep(0.1)
        wakes = self.recorded("paseo")
        self.assertEqual(len(wakes), 1)
        self.assertEqual(wakes[0]["argv"], ["send", "merger-1", "--behavior", "queue", "--no-wait", "--prompt",
                                            f"ci_wait: o/r PR #7 {SHA}: green (1 check)"])
        self.assertIsNone(wakes[0]["agentEnv"])
        self.assertEqual([r["argv"] for r in self.recorded("inspect")], [["inspect", "merger-1", "--json"]])
        while self.states()[0].get("status") != "done" and time.monotonic() < deadline:
            time.sleep(0.05)
        state = self.states()[0]
        self.assertEqual((state["status"], state["result"], state["delivered"]), ("done", "green", True))
        self.assertNotEqual(state["pid"], proc.pid)  # the watcher is not the process that ran `start`
        status = subprocess.run([sys.executable, SCRIPT, "status", state["id"], "--setup", self.setup],
                                capture_output=True, text=True, env=self.env, timeout=30)
        self.assertEqual(json.loads(status.stdout)["result"], "green")

    def test_foreground_with_real_gh_wrapper_and_paseo(self):
        self.routes(runs=[run("build"), run("test", conclusion="failure")])
        with mock.patch.dict(os.environ, self.env):
            code, out, _ = self.main("start", "--pr", "7", "--sha", SHA, "--repo", "o/r", "--setup", self.setup,
                                     "--foreground")
        self.assertEqual(code, 3)
        self.assertEqual(out, f"ci_wait: o/r PR #7 {SHA}: red: test\n")
        self.assertEqual(len(self.recorded("paseo")), 1)
        paths = [argv[-1] for argv in self.recorded("gh")]
        self.assertEqual(paths, [f"repos/o/r/actions/runs?head_sha={SHA}&per_page=100&page=1",
                                 f"repos/o/r/commits/{SHA}/check-runs?per_page=100&page=1",
                                 f"repos/o/r/commits/{SHA}/status?per_page=100&page=1",
                                 f"repos/o/r/commits/{SHA}/check-suites?per_page=100&page=1",
                                 "repos/o/r/pulls/7"])


class Main(TempDirTest):
    def test_os_errors_become_exit_2(self):
        with mock.patch.object(cw, "watch_dir", return_value=os.path.join(self.setup, "under-a-file")):
            code, _, err = self.main("start", "--pr", "7", "--sha", SHA, "--repo", "o/r")
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("ci_wait: "))

    def test_watch_subcommand_runs_the_state_file(self):
        with mock.patch.object(cw, "run_watch", return_value=5) as rw:
            self.assertEqual(cw.main(["_watch", "/tmp/x.json"]), 5)
        rw.assert_called_once_with("/tmp/x.json")


if __name__ == "__main__":
    unittest.main()
