#!/usr/bin/env python3
"""Tests for send.py.  Run:  python3 -m unittest -v test_send.py  (from this dir)"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "send.py")
spec = importlib.util.spec_from_file_location("send", SCRIPT)
send = importlib.util.module_from_spec(spec)
spec.loader.exec_module(send)

ORCH = "5e5e5e5e-1111-2222-3333-444455556666"
LEAD = "0f1e2d3c-1111-2222-3333-444455556666"
MERGER = "9a8b7c6d-1111-2222-3333-444455556666"
FEEDBACK = "fbfbfbfb-1111-2222-3333-444455556666"
SCOUT = "5c5c5c5c-1111-2222-3333-444455556666"
OLD = "01d01d01-1111-2222-3333-444455556666"


def row(aid, role, issue=None, archived=False):
    labels = {"role": role}
    if issue:
        labels["issue"] = issue
    return {"id": aid, "labels": labels, "archivedAt": "2026-12-16T00:00:00Z" if archived else None}


AGENTS = [row(ORCH, "orchestrator"), row(LEAD, "lead", "42"), row(MERGER, "merger"),
          row(FEEDBACK, "feedback-collector"), row(SCOUT, "scout", "42"),
          row(OLD, "feedback-collector", archived=True)]


class SendTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.setup = os.path.join(self.dir, "setup.json")
        with open(self.setup, "w") as f:
            json.dump({"repo": {}}, f)
        with open(os.path.join(self.dir, "wave-state.json"), "w") as f:
            json.dump({"owner": ORCH, "mergerId": MERGER, "feedbackCollectorId": FEEDBACK}, f)
        self.agents = list(AGENTS)
        self.calls = []

    def fake_paseo(self, args, env=None):
        self.calls.append((args, env))
        if args[0] == "ls":
            return json.dumps(self.agents)
        if args[0] == "send":
            return ""
        raise AssertionError(args)

    def run_send(self, *argv, sender=LEAD):
        out, err = io.StringIO(), io.StringIO()
        env = {"PASEO_AGENT_ID": sender} if sender else {}
        with mock.patch.object(send, "paseo", self.fake_paseo), \
                mock.patch.dict(os.environ, env, clear=True), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = send.main(["--setup", self.setup, *argv])
        return code, out.getvalue(), err.getvalue()

    def sent(self):
        sends = [(args, env) for args, env in self.calls if args[0] == "send"]
        self.assertEqual(len(sends), 1)
        return sends[0]

    # delivery

    def test_handoff_to_orchestrator_queues_without_notice(self):
        code, out, _ = self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", "branch x")
        self.assertEqual(code, 0)
        args, env = self.sent()
        self.assertEqual(args[:5], ["send", ORCH, "--behavior", "queue", "--no-wait"])
        self.assertNotIn("--notify", " ".join(args))
        self.assertEqual(env["PASEO_AGENT_ID"], LEAD)  # Paseo names the sender
        self.assertIn("End your turn now.", out)

    def test_header_names_role_issue_and_sender(self):
        self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", "  branch x \n")
        prompt = self.sent()[0][-1]
        self.assertEqual(prompt, f"[paseo-orchestration] HANDOFF from lead (#42) `{LEAD}`\n\nbranch x")

    def test_question_carries_the_answer_command(self):
        code, out, _ = self.run_send("--to", LEAD, "--kind", "QUESTION", "--message", "why?", sender=MERGER)
        self.assertEqual(code, 0)
        prompt = self.sent()[0][-1]
        self.assertIn(f"--to {MERGER} --kind ANSWER", prompt)
        self.assertIn(os.path.abspath(self.setup), prompt)
        self.assertIn("change nothing", prompt)
        self.assertIn("answer arrives as a new message", out)

    def test_message_file_and_stdin(self):
        path = os.path.join(self.dir, "m.txt")
        with open(path, "w") as f:
            f.write("from a file")
        self.run_send("--to", "orchestrator", "--kind", "REPORT", "--message-file", path, sender=MERGER)
        self.assertTrue(self.sent()[0][-1].endswith("from a file"))
        self.calls.clear()
        with mock.patch("sys.stdin", io.StringIO("from stdin")):
            self.run_send("--to", "orchestrator", "--kind", "REPORT", "--message-file", "-", sender=MERGER)
        self.assertTrue(self.sent()[0][-1].endswith("from stdin"))

    def test_dry_run_sends_nothing(self):
        code, out, _ = self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", "x", "--dry-run")
        self.assertEqual(code, 0)
        self.assertFalse([c for c in self.calls if c[0][0] == "send"])
        self.assertEqual(json.loads(out)["paseo"][1], ORCH)

    # targets

    def test_merger_from_the_wave_state(self):
        code, _, _ = self.run_send("--to", "merger", "--kind", "HANDOFF", "--message", "PASS")
        self.assertEqual(code, 0)
        self.assertEqual(self.sent()[0][1], MERGER)
        with open(os.path.join(self.dir, "wave-state.json"), "w") as f:
            json.dump({"owner": ORCH}, f)
        code, _, err = self.run_send("--to", "merger", "--kind", "HANDOFF", "--message", "PASS")
        self.assertEqual(code, 3)
        self.assertIn("mergerId", err)

    def test_feedback_collector_from_the_wave_state(self):
        # Another run's live collector on the same host doesn't get in the way (#6).
        self.agents.append(row("fbfbfbfb-9999-2222-3333-444455556666", "feedback-collector"))
        code, _, _ = self.run_send("--to", "feedback-collector", "--kind", "FEEDBACK", "--message", "x")
        self.assertEqual(code, 0)
        self.assertEqual(self.sent()[0][1], FEEDBACK)

    def test_no_feedback_collector_recorded(self):
        with open(os.path.join(self.dir, "wave-state.json"), "w") as f:
            json.dump({"owner": ORCH}, f)
        code, _, err = self.run_send("--to", "feedback-collector", "--kind", "FEEDBACK", "--message", "x")
        self.assertEqual(code, 3)
        self.assertIn("feedbackCollectorId", err)

    def test_unknown_or_archived_target(self):
        code, _, err = self.run_send("--to", "11111111-1111-2222-3333-444455556666", "--kind", "ANSWER",
                                     "--message", "x")
        self.assertEqual((code, "no agent" in err), (5, True))
        code, _, err = self.run_send("--to", OLD, "--kind", "ANSWER", "--message", "x")
        self.assertEqual((code, "archived" in err), (5, True))

    def test_bad_target_and_self(self):
        self.assertEqual(self.run_send("--to", "lead", "--kind", "ANSWER", "--message", "x")[0], 2)
        self.assertEqual(self.run_send("--to", LEAD, "--kind", "ANSWER", "--message", "x")[0], 2)

    # rules

    def test_kind_rules(self):
        cases = [
            (("--to", "orchestrator", "--kind", "FEEDBACK"), LEAD),
            (("--to", "feedback-collector", "--kind", "HANDOFF"), LEAD),
            (("--to", MERGER, "--kind", "NEEDS_HUMAN"), LEAD),
            (("--to", LEAD, "--kind", "RELAY"), MERGER),
            (("--to", LEAD, "--kind", "RETRY"), MERGER),
            (("--to", "orchestrator", "--kind", "HANDOFF"), SCOUT),
        ]
        for argv, sender in cases:
            with self.subTest(argv=argv, sender=sender):
                code, _, _ = self.run_send(*argv, "--message", "x", sender=sender)
                self.assertEqual(code, 2)
                self.assertFalse([c for c in self.calls if c[0][0] == "send"])

    def test_retry_from_orchestrator(self):
        code, _, _ = self.run_send("--to", LEAD, "--kind", "RETRY", "--message", "Retry 1 of 1.", sender=ORCH)
        self.assertEqual(code, 0)
        self.assertIn("RETRY from orchestrator", self.sent()[0][-1])
        self.assertIn("provider error", self.sent()[0][-1])

    def test_relay_from_orchestrator_and_feedback_from_scout(self):
        code, _, _ = self.run_send("--to", LEAD, "--kind", "RELAY", "--message", "yes", sender=ORCH)
        self.assertEqual(code, 0)
        self.assertIn("Aaron's answer to your NEEDS_HUMAN", self.sent()[0][-1])
        self.calls.clear()
        code, _, _ = self.run_send("--to", "feedback-collector", "--kind", "FEEDBACK", "--message", "x",
                                   sender=SCOUT)
        self.assertEqual(code, 0)

    # failures

    def test_needs_an_agent_identity(self):
        code, _, err = self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", "x", sender=None)
        self.assertEqual(code, 2)
        self.assertIn("PASEO_AGENT_ID", err)

    def test_empty_message_refused(self):
        self.assertEqual(self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", " \n")[0], 2)

    def test_missing_state_or_owner(self):
        os.remove(os.path.join(self.dir, "wave-state.json"))
        self.assertEqual(self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", "x")[0], 3)
        with open(os.path.join(self.dir, "wave-state.json"), "w") as f:
            json.dump({}, f)
        self.assertEqual(self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", "x")[0], 3)

    def test_paseo_send_failure(self):
        def failing(args, env=None):
            if args[0] == "ls":
                return json.dumps(self.agents)
            raise send.PaseoFailed("paseo send: exit 1: boom")
        err = io.StringIO()
        with mock.patch.object(send, "paseo", failing), mock.patch.dict(os.environ, {"PASEO_AGENT_ID": LEAD}), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = send.main(["--setup", self.setup, "--to", "orchestrator", "--kind", "HANDOFF", "--message", "x"])
        self.assertEqual(code, 5)
        self.assertIn("boom", err.getvalue())


if __name__ == "__main__":
    unittest.main()
