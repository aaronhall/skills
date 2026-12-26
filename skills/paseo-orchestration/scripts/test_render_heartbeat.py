#!/usr/bin/env python3
"""Tests for render-heartbeat.py.  Run:  python3 -m unittest -v test_render_heartbeat.py  (from this dir)"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "render-heartbeat.py")
spec = importlib.util.spec_from_file_location("render_heartbeat", SCRIPT)
assert spec is not None and spec.loader is not None
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)


def ticket(status="running", agent="w-1", model="pi/model-a", branch="issue-1", **extra):
    t = {"status": status, "worker": {"agentId": agent, "model": model}, "branch": branch}
    t.update(extra)
    return t


def state(**kw):
    base = {"wave": "w5", "baseSha": "abc123", "tickets": {}}
    base.update(kw)
    return base


class AsDict(unittest.TestCase):
    def test_dict_passes_through_unchanged(self):
        d = {"agentId": "x"}
        self.assertIs(rh.as_dict(d), d)

    def test_bare_string_becomes_agent_id(self):
        self.assertEqual(rh.as_dict("abc"), {"agentId": "abc"})

    def test_bare_string_uses_custom_key(self):
        self.assertEqual(rh.as_dict("abc", key="r1"), {"r1": "abc"})

    def test_empty_and_wrong_types_become_empty_dict(self):
        for v in ("", None, [], ["abc"], 5, True):
            with self.subTest(value=v):
                self.assertEqual(rh.as_dict(v), {})


class LiveTickets(unittest.TestCase):
    def test_inactive_statuses_are_excluded(self):
        tickets = {str(i): {"status": s} for i, s in enumerate(rh.INACTIVE_STATUSES)}
        tickets["100"] = {"status": "running"}
        self.assertEqual([i for i, _ in rh.live_tickets({"tickets": tickets})], ["100"])

    def test_every_documented_inactive_status_is_excluded(self):
        # The playbook says parked and finished lanes aren't polled.
        for s in ("parked", "merged", "closed", "archived", "abandoned"):
            with self.subTest(status=s):
                self.assertEqual(rh.live_tickets({"tickets": {"1": {"status": s}}}), [])

    def test_preserves_order_and_returns_issue_with_ticket(self):
        tickets = {"9": {"status": "running"}, "3": {"status": "review"}, "7": {"status": "merged"}}
        live = rh.live_tickets({"tickets": tickets})
        self.assertEqual([i for i, _ in live], ["9", "3"])
        self.assertIs(live[0][1], tickets["9"])

    def test_missing_status_counts_as_live(self):
        self.assertEqual([i for i, _ in rh.live_tickets({"tickets": {"1": {}}})], ["1"])

    def test_no_tickets_key(self):
        self.assertEqual(rh.live_tickets({}), [])


class Render(unittest.TestCase):
    def test_header_has_wave_and_base(self):
        out = rh.render(state(wave="w7", baseSha="deadbeef"))
        self.assertTrue(out.startswith("Wave heartbeat: w7 (base deadbeef). Report ACTIONABLES ONLY."))

    def test_header_placeholders_when_wave_and_base_missing(self):
        self.assertTrue(rh.render({}).startswith("Wave heartbeat: ? (base ?)."))

    def test_has_no_trailing_newline(self):
        self.assertFalse(rh.render(state()).endswith("\n"))

    def test_playbook_contract_phrases_present(self):
        out = rh.render(state())
        self.assertIn("reply with exactly: ALL-QUIET", out)
        self.assertIn("Do NOT relay review findings", out)
        self.assertIn("do NOT merge anything", out)
        self.assertIn("`list_agents` tool ONCE", out)
        self.assertNotIn("paseo inspect", out)

    def test_filters_on_the_orchestrators_own_agents(self):
        with mock.patch.dict(os.environ, {"PASEO_AGENT_ID": "orch-1"}):
            self.assertIn('labels={"paseo.parent-agent-id": "orch-1"}', rh.render(state()))
        with mock.patch.dict(os.environ, {"PASEO_AGENT_ID": ""}):
            self.assertIn("<your own agent ID>", rh.render(state()))

    def test_ctx_script_path_is_absolute_and_exists(self):
        out = rh.render(state())
        self.assertTrue(os.path.isabs(rh.CTX_SCRIPT))
        self.assertTrue(os.path.isfile(rh.CTX_SCRIPT), "rendered prompt points at a missing script")
        self.assertIn(f"python3 {rh.CTX_SCRIPT} <id> | grep CONTEXT", out)

    def test_stall_is_judged_by_age_not_by_counting_sweeps(self):
        out = rh.render(state())
        self.assertIn("updatedAt more than 20 minutes old", out)
        self.assertNotIn("consecutive", out)

    def test_cron_defaults_to_30_minutes_and_follows_settings(self):
        self.assertEqual(rh.cron(state()), "*/30 * * * *")
        self.assertEqual(rh.cron(state(settings=None)), "*/30 * * * *")
        self.assertEqual(rh.cron(state(settings={"heartbeatMinutes": 10})), "*/10 * * * *")
        self.assertEqual(rh.cron(state(settings={"heartbeatMinutes": 60})), "0 * * * *")

    def test_cron_rejects_intervals_cron_cannot_express(self):
        for minutes in (45, 90, -5, "30", 7.5):
            with self.subTest(minutes=minutes), self.assertRaises(SystemExit):
                rh.cron(state(settings={"heartbeatMinutes": minutes}))

    def test_ctx_warn_default(self):
        self.assertIn("CONTEXT tokens above 250000 ", rh.render(state()))

    def test_ctx_warn_from_settings(self):
        out = rh.render(state(settings={"contextWarnTokens": 100000}))
        self.assertIn("CONTEXT tokens above 100000 ", out)
        self.assertNotIn("250000", out)

    def test_ctx_warn_falsy_values_fall_back_to_default(self):
        for v in (0, None):
            with self.subTest(value=v):
                self.assertIn("above 250000", rh.render(state(settings={"contextWarnTokens": v})))

    def test_null_settings_tolerated(self):
        self.assertIn("above 250000", rh.render(state(settings=None)))

    def test_live_worker_line_format(self):
        out = rh.render(state(tickets={"12": ticket(status="running", agent="w-12", model="pi/m", branch="b-12")}))
        self.assertIn("\nLive workers:\n- #12 running  agent=w-12  model=pi/m  branch=b-12\n", out)

    def test_inactive_tickets_not_listed(self):
        out = rh.render(state(tickets={
            "1": ticket(agent="live-1"),
            "2": ticket(status="parked", agent="parked-2"),
            "3": ticket(status="merged", agent="merged-3"),
        }))
        self.assertIn("live-1", out)
        self.assertNotIn("parked-2", out)
        self.assertNotIn("merged-3", out)

    def test_no_live_workers_lists_none(self):
        out = rh.render(state(tickets={"1": ticket(status="merged")}))
        self.assertIn("Live workers:\n\nAlso report", out)
        self.assertNotIn("- #", out)

    def test_bare_string_worker_is_treated_as_agent_id(self):
        out = rh.render(state(tickets={"5": {"status": "running", "worker": "w-bare", "branch": "b"}}))
        self.assertIn("- #5 running  agent=w-bare  model=None  branch=b", out)

    def test_ticket_without_worker_does_not_crash(self):
        out = rh.render(state(tickets={"5": {"status": "running"}}))
        self.assertIn("- #5 running", out)

    def test_reviewers_listed_under_worker_sorted_by_tier(self):
        t = ticket(agent="w-1", reviewers={
            "r2": {"agentId": "rev-2", "model": "pi/big"},
            "r1": {"agentId": "rev-1", "model": "pi/small"},
        })
        lines = rh.render(state(tickets={"1": t})).splitlines()
        i = lines.index("- #1 running  agent=w-1  model=pi/model-a  branch=issue-1")
        self.assertEqual(lines[i + 1], "    r1: agent=rev-1 model=pi/small")
        self.assertEqual(lines[i + 2], "    r2: agent=rev-2 model=pi/big")

    def test_reviewer_without_agent_id_is_omitted(self):
        t = ticket(reviewers={"r1": {"model": "pi/small"}, "r2": {"agentId": "rev-2", "model": "m"}, "r3": {}})
        out = rh.render(state(tickets={"1": t}))
        self.assertNotIn("r1:", out)
        self.assertNotIn("r3:", out)
        self.assertIn("    r2: agent=rev-2 model=m", out)

    def test_bare_string_reviewers_value_becomes_r1(self):
        out = rh.render(state(tickets={"1": ticket(reviewers="rev-bare")}))
        self.assertIn("    r1: agent=rev-bare model=None", out)

    def test_bare_string_reviewer_entry_is_agent_id(self):
        out = rh.render(state(tickets={"1": ticket(reviewers={"r1": "rev-bare"})}))
        self.assertIn("    r1: agent=rev-bare model=None", out)

    def test_reviewers_attach_to_their_own_ticket(self):
        out = rh.render(state(tickets={
            "1": ticket(agent="w-1", reviewers={"r1": {"agentId": "rev-1"}}),
            "2": ticket(agent="w-2"),
        }))
        lines = out.splitlines()
        i1 = next(i for i, line in enumerate(lines) if line.startswith("- #1 "))
        i2 = next(i for i, line in enumerate(lines) if line.startswith("- #2 "))
        self.assertEqual(i2, i1 + 2)
        self.assertIn("rev-1", lines[i1 + 1])

    def test_tracking_check_rendered_with_expected_counts(self):
        out = rh.render(state(
            settings={"repo": "o/r"},
            trackingIssue={"issue": 26, "headings": 3, "lanes": 7},
        ))
        cmd = f"python3 {rh.TICK_SCRIPT} check --repo o/r --issue 26 --expect-headings 3 --expect-lanes 7"
        self.assertIn(cmd, out)
        self.assertIn("Exit 6 (DRIFT) is an actionable", out)
        self.assertIn("Never edit the issue body", out)

    def test_tracking_check_counts_default_to_zero(self):
        out = rh.render(state(settings={"repo": "o/r"}, trackingIssue={"issue": 26}))
        self.assertIn("--expect-headings 0 --expect-lanes 0", out)

    def test_tick_script_path_is_absolute_and_exists(self):
        self.assertTrue(os.path.isabs(rh.TICK_SCRIPT))
        self.assertTrue(os.path.isfile(rh.TICK_SCRIPT), "rendered prompt points at a missing script")

    def test_tracking_check_omitted_unless_issue_and_repo_both_set(self):
        cases = {
            "no trackingIssue": state(settings={"repo": "o/r"}),
            "null trackingIssue": state(settings={"repo": "o/r"}, trackingIssue=None),
            "no issue number": state(settings={"repo": "o/r"}, trackingIssue={"headings": 1}),
            "no repo": state(trackingIssue={"issue": 26}),
            "null settings": state(settings=None, trackingIssue={"issue": 26}),
        }
        for name, st in cases.items():
            with self.subTest(case=name):
                out = rh.render(st)
                self.assertNotIn("Tracking-issue structure check", out)
                self.assertNotIn("tick-issue.py", out)

    def test_stall_check_runs_first_and_gates_all_quiet(self):
        out = rh.render(state(), "wave.json")
        self.assertIn(f"First run `python3 {os.path.join(HERE, 'stall-check.py')} --state {os.path.abspath('wave.json')}`", out)
        self.assertLess(out.index("stall-check.py"), out.index("list_agents"))
        self.assertIn(f"**Stalls** in {os.path.join(os.path.dirname(HERE), 'orchestrator.md')}", out)
        self.assertIn("If the stall check printed NO STALLS, every live worker", out)

    def test_paths_in_the_prompt_exist(self):
        for path in (rh.STALL_SCRIPT, rh.PLAYBOOK):
            self.assertTrue(os.path.isfile(path), path)
        with open(rh.PLAYBOOK, encoding="utf-8") as fh:
            self.assertIn("\n## Stalls\n", fh.read())

    def test_drift_and_no_action_footer_always_present(self):
        for st in (state(), state(settings={"repo": "o/r"}, trackingIssue={"issue": 1})):
            out = rh.render(st)
            self.assertIn("head SHA differs from the wave state file", out)
            self.assertTrue(out.endswith("orchestrator to act on."))

    def test_render_is_deterministic(self):
        st = state(tickets={"1": ticket(reviewers={"r2": {"agentId": "b"}, "r1": {"agentId": "a"}})})
        self.assertEqual(rh.render(st), rh.render(st))


class Load(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def path(self, text, name="state.json"):
        p = os.path.join(self.dir.name, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p

    def test_loads_json(self):
        self.assertEqual(rh.load(self.path('{"wave": "w1"}')), {"wave": "w1"})

    def test_reads_utf8(self):
        self.assertEqual(rh.load(self.path('{"wave": "wäve ✓"}'))["wave"], "wäve ✓")

    def test_missing_file_exits_with_message(self):
        p = os.path.join(self.dir.name, "nope.json")
        with self.assertRaises(SystemExit) as cm:
            rh.load(p)
        msg = str(cm.exception.code)
        self.assertIn("state file not found", msg)
        self.assertIn(p, msg)

    def test_invalid_json_exits_with_message(self):
        p = self.path("{not json")
        with self.assertRaises(SystemExit) as cm:
            rh.load(p)
        msg = str(cm.exception.code)
        self.assertIn("invalid JSON", msg)
        self.assertIn(p, msg)

    def test_rebase_agents_listed_after_reviewers(self):
        t = ticket(agent="w-1", reviewers={"r1": {"agentId": "rev-1", "model": "m1"}}, rebase={
            "worker": {"agentId": "rb-w", "model": "pi/model-a"},
            "reviewer": {"agentId": "rb-r", "model": "pi/big"},
        })
        lines = rh.render(state(tickets={"1": t})).splitlines()
        i = lines.index("- #1 running  agent=w-1  model=pi/model-a  branch=issue-1")
        self.assertEqual(lines[i + 1], "    r1: agent=rev-1 model=m1")
        self.assertEqual(lines[i + 2], "    rebase-worker: agent=rb-w model=pi/model-a")
        self.assertEqual(lines[i + 3], "    rebase-reviewer: agent=rb-r model=pi/big")

    def test_rebase_without_agents_or_wrong_type_adds_nothing(self):
        for rebase in ({}, {"worker": {"model": "m"}}, "rb-bare", None):
            out = rh.render(state(tickets={"1": ticket(rebase=rebase)}))
            self.assertNotIn("rebase-", out)


class Main(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def write_state(self, st, rel="state.json"):
        p = os.path.join(self.dir.name, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(st, fh)
        return p

    def run_main(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["render-heartbeat.py", *argv]), contextlib.redirect_stdout(out):
            code = rh.main()
        return code, out.getvalue()

    def test_prints_rendered_prompt(self):
        st = state(tickets={"4": ticket(agent="w-4")})
        path = self.write_state(st)
        code, out = self.run_main("--state", path)
        self.assertEqual(code, 0)
        self.assertEqual(out, rh.render(st, path) + "\n")

    def test_state_defaults_to_pi_wave_state_json_in_cwd(self):
        self.write_state(state(wave="from-cwd"), rel=os.path.join(".pi", "wave-state.json"))
        prev = os.getcwd()
        os.chdir(self.dir.name)
        self.addCleanup(os.chdir, prev)
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("Wave heartbeat: from-cwd", out)

    def test_ids_prints_only_live_worker_agent_ids(self):
        st = state(tickets={
            "1": ticket(agent="w-1"),
            "2": ticket(status="parked", agent="w-2"),
            "3": ticket(agent="w-3"),
            "4": {"status": "running"},            # no worker recorded
            "5": {"status": "running", "worker": {"model": "m"}},  # worker without agentId
            "6": {"status": "running", "worker": "w-6"},           # bare string
            "7": ticket(status="merged", agent="w-7"),
        })
        code, out = self.run_main("--state", self.write_state(st), "--ids")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["w-1", "w-3", "w-6"])

    def test_ids_include_live_rebase_workers_but_not_rebase_reviewers(self):
        st = state(tickets={
            "1": ticket(agent="w-1", rebase={"worker": {"agentId": "rb-1"}, "reviewer": {"agentId": "rr-1"}}),
            "2": ticket(status="merged", agent="w-2", rebase={"worker": {"agentId": "rb-2"}}),
            "3": {"status": "running", "rebase": {"worker": "rb-3"}},  # bare string, no worker
        })
        code, out = self.run_main("--state", self.write_state(st), "--ids")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["w-1", "rb-1", "rb-3"])

    def test_ids_prints_nothing_when_no_live_workers(self):
        code, out = self.run_main("--state", self.write_state(state()), "--ids")
        self.assertEqual((code, out), (0, ""))

    def test_cron_flag_prints_only_the_cron(self):
        code, out = self.run_main("--state", self.write_state(state()), "--cron")
        self.assertEqual((code, out), (0, "*/30 * * * *\n"))

    def test_missing_state_file_exits(self):
        with self.assertRaises(SystemExit) as cm:
            self.run_main("--state", os.path.join(self.dir.name, "missing.json"))
        self.assertIn("state file not found", str(cm.exception.code))


class Cli(unittest.TestCase):
    """Run the script as the orchestrator does, to cover the __main__ wiring."""

    def run_cli(self, *args, cwd=None):
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, cwd=cwd, timeout=30)

    def test_end_to_end_render_and_ids(self):
        st = state(tickets={"8": ticket(agent="w-8")}, settings={"repo": "o/r"}, trackingIssue={"issue": 2})
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(st, fh)
            full = self.run_cli("--state", p)
            ids = self.run_cli("--state", p, "--ids")
        self.assertEqual(full.returncode, 0, full.stderr)
        self.assertEqual(full.stdout, rh.render(st, p) + "\n")
        self.assertEqual((ids.returncode, ids.stdout), (0, "w-8\n"))

    def test_missing_state_file_is_nonzero_with_message_on_stderr(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.run_cli(cwd=d)  # default .pi/wave-state.json doesn't exist here
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("state file not found", r.stderr)
        self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main()
