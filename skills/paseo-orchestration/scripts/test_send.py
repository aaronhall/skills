#!/usr/bin/env python3
"""Tests for send.py.  Run:  python3 -m unittest -v test_send.py  (from this dir)"""
import contextlib
import importlib.util
import io
import json
import os
import shlex
import shutil
import subprocess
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
SCOPER = "5c0be000-1111-2222-3333-444455556666"
REVIEWER = "4e714e70-1111-2222-3333-444455556666"
MREVIEWER = "3e4e3e4e-1111-2222-3333-444455556666"
IMPL = "1a1a1a1a-1111-2222-3333-444455556666"
OLD_ORCH = "0d0d0d0d-1111-2222-3333-444455556666"
NOBODY = "0b0b0b0b-1111-2222-3333-444455556666"


def row(aid, role, issue=None, archived=False):
    labels = {"role": role}
    if issue:
        labels["issue"] = issue
    return {"id": aid, "labels": labels, "archivedAt": "2026-12-16T00:00:00Z" if archived else None}


AGENTS = [{"id": ORCH, "labels": {}, "archivedAt": None},  # Aaron starts the orchestrator: no labels
          row(LEAD, "lead", "42"), row(MERGER, "merger"),
          row(FEEDBACK, "feedback-collector"), row(SCOUT, "scout", "42"),
          row(OLD, "feedback-collector", archived=True), row(SCOPER, "scoper", "42"),
          row(REVIEWER, "reviewer", "42"), row(MREVIEWER, "merge-reviewer", "42"),
          row(IMPL, "implementer", "42"), row(OLD_ORCH, "orchestrator"),
          {"id": NOBODY, "labels": None, "archivedAt": None}, "not a row", {"id": 7}]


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

    def test_answer_command_works_with_a_state_path_elsewhere(self):
        # The command carries --state, quoted, so an asker on a non-default path gets a working one (#11).
        state = os.path.join(self.dir, "other dir", "state.json")
        os.mkdir(os.path.dirname(state))
        os.rename(os.path.join(self.dir, "wave-state.json"), state)
        code, _, _ = self.run_send("--to", LEAD, "--kind", "QUESTION", "--message", "why?", "--state", state,
                                   sender=MREVIEWER)
        self.assertEqual(code, 0)
        cmd = self.sent()[0][-1].split("Reply with:\n`")[1].split("`")[0]
        argv = shlex.split(cmd.replace("'<answer>'", "'because'"))
        self.assertEqual(argv[0], send.SCRIPT)
        self.calls.clear()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(send, "paseo", self.fake_paseo), \
                mock.patch.dict(os.environ, {"PASEO_AGENT_ID": LEAD}, clear=True), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = send.main(argv[1:])
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(self.sent()[0][1], MREVIEWER)
        self.assertTrue(self.sent()[0][-1].endswith("because"))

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
        code, _, _ = self.run_send("--to", "merger", "--kind", "HANDOFF", "--message", "PASS", sender=ORCH)
        self.assertEqual(code, 0)
        self.assertEqual(self.sent()[0][1], MERGER)
        self.assertIn("HANDOFF from orchestrator `", self.sent()[0][-1])  # the owner, though unlabelled
        with open(os.path.join(self.dir, "wave-state.json"), "w") as f:
            json.dump({"owner": ORCH}, f)
        code, _, err = self.run_send("--to", "merger", "--kind", "HANDOFF", "--message", "PASS", sender=ORCH)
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

    # routing (#11)

    def test_documented_routes_go_through(self):
        routes = [  # (sender, kind, --to), each from a role file
            (SCOPER, "HANDOFF", "orchestrator"), (LEAD, "HANDOFF", "orchestrator"),
            (REVIEWER, "HANDOFF", "orchestrator"), (ORCH, "HANDOFF", "merger"),
            (MREVIEWER, "HANDOFF", "merger"),
            (SCOPER, "NEEDS_HUMAN", "orchestrator"), (LEAD, "NEEDS_HUMAN", "orchestrator"),
            (REVIEWER, "NEEDS_HUMAN", "orchestrator"), (MERGER, "NEEDS_HUMAN", "orchestrator"),
            (MERGER, "REPORT", "orchestrator"), (ORCH, "REPORT", LEAD),
            (MERGER, "QUESTION", LEAD), (MREVIEWER, "QUESTION", LEAD),
            (LEAD, "ANSWER", MERGER), (LEAD, "ANSWER", MREVIEWER),
            (ORCH, "RELAY", SCOPER), (ORCH, "RETRY", MREVIEWER),
            (IMPL, "FEEDBACK", "feedback-collector"), (ORCH, "FEEDBACK", "feedback-collector"),
        ]
        for sender, kind, to in routes:
            with self.subTest(sender=sender, kind=kind, to=to):
                self.calls.clear()
                code, _, err = self.run_send("--to", to, "--kind", kind, "--message", "x", sender=sender)
                self.assertEqual(code, 0, err)
                self.sent()

    def test_other_pairings_refused(self):
        cases = [  # (sender, kind, --to, what the refusal says)
            (LEAD, "FEEDBACK", "orchestrator", "goes only to the feedback-collector"),
            (LEAD, "HANDOFF", "feedback-collector", "not to the feedback-collector"),
            (LEAD, "NEEDS_HUMAN", MERGER, "goes only to the orchestrator"),
            (LEAD, "HANDOFF", "merger", "HANDOFF from a lead goes only to the orchestrator"),
            (REVIEWER, "HANDOFF", "merger", "only to the orchestrator"),
            (MREVIEWER, "NEEDS_HUMAN", "orchestrator", "a merge-reviewer doesn't send NEEDS_HUMAN"),
            (LEAD, "QUESTION", "orchestrator", "a lead doesn't send QUESTION"),
            (MERGER, "QUESTION", "orchestrator", "goes only to the lead"),
            (MERGER, "ANSWER", LEAD, "a merger doesn't send ANSWER"),
            (LEAD, "REPORT", "orchestrator", "a lead doesn't send REPORT"),
            (MERGER, "RELAY", LEAD, "a merger doesn't send RELAY"),
            (MERGER, "RETRY", LEAD, "a merger doesn't send RETRY"),
            (FEEDBACK, "HANDOFF", "orchestrator", "a feedback-collector doesn't send HANDOFF"),
            (SCOUT, "HANDOFF", "orchestrator", "a scout reports to its spawner"),
            (IMPL, "QUESTION", LEAD, "an implementer reports to its spawner"),
        ]
        for sender, kind, to, says in cases:
            with self.subTest(sender=sender, kind=kind, to=to):
                self.calls.clear()
                code, _, err = self.run_send("--to", to, "--kind", kind, "--message", "x", sender=sender)
                self.assertEqual(code, 2)
                self.assertIn(says, err)
                self.assertFalse([c for c in self.calls if c[0][0] == "send"])

    def test_retry_from_orchestrator(self):
        code, _, _ = self.run_send("--to", LEAD, "--kind", "RETRY", "--message", "Retry 1 of 1.", sender=ORCH)
        self.assertEqual(code, 0)
        self.assertIn("RETRY from orchestrator", self.sent()[0][-1])
        self.assertIn("provider error", self.sent()[0][-1])

    def test_relay_from_orchestrator(self):
        code, _, _ = self.run_send("--to", LEAD, "--kind", "RELAY", "--message", "yes", sender=ORCH)
        self.assertEqual(code, 0)
        self.assertIn("Aaron's answer to your NEEDS_HUMAN", self.sent()[0][-1])

    # identity (#11)

    def test_sender_must_be_the_owner_or_labelled(self):
        for sender in (NOBODY, "77777777-1111-2222-3333-444455556666", OLD_ORCH):
            with self.subTest(sender=sender):
                code, _, err = self.run_send("--to", "feedback-collector", "--kind", "FEEDBACK", "--message", "x",
                                             sender=sender)
                self.assertEqual(code, 3)
                self.assertIn("aren't one of this run's agents", err)
                self.assertFalse([c for c in self.calls if c[0][0] == "send"])

    def test_recipient_must_be_the_owner_or_labelled(self):
        for target in (NOBODY, OLD_ORCH):
            with self.subTest(target=target):
                code, _, err = self.run_send("--to", target, "--kind", "REPORT", "--message", "x", sender=ORCH)
                self.assertEqual(code, 2)
                self.assertIn("isn't one of this run's agents", err)

    # failures

    def test_needs_an_agent_identity(self):
        code, _, err = self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", "x", sender=None)
        self.assertEqual(code, 2)
        self.assertIn("PASEO_AGENT_ID", err)

    def test_empty_message_refused(self):
        self.assertEqual(self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", " \n")[0], 2)

    def test_bad_message_files_refused(self):
        def write(name, data):
            path = os.path.join(self.dir, name)
            with open(path, "wb") as f:
                f.write(data)
            return path
        cases = [
            (os.path.join(self.dir, "missing.txt"), "can't read --message-file"),
            (write("latin1.txt", b"caf\xe9"), "can't read --message-file"),
            (write("nul.txt", b"a\0b"), "NUL byte"),
            (write("long.txt", b"x" * (send.MAX_MESSAGE + 1)), "over 64 KiB"),
        ]
        for path, says in cases:
            with self.subTest(path=path):
                code, _, err = self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message-file", path)
                self.assertEqual(code, 2)
                self.assertIn(says, err)
        code, _, _ = self.run_send("--to", "orchestrator", "--kind", "HANDOFF",
                                   "--message-file", write("max.txt", b"x" * send.MAX_MESSAGE))
        self.assertEqual(code, 0)

    def test_setup_or_state_not_an_object(self):
        with open(os.path.join(self.dir, "wave-state.json"), "w") as f:
            json.dump([ORCH], f)
        code, _, err = self.run_send("--to", "orchestrator", "--kind", "HANDOFF", "--message", "x")
        self.assertEqual(code, 3)
        self.assertIn("isn't a JSON object", err)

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


    def test_bad_paseo_ls_output(self):
        for out, says in (("not json", "bad JSON"), ('{"id": 1}', "expected a JSON list")):
            with self.subTest(out=out):
                err = io.StringIO()
                with mock.patch.object(send, "paseo", lambda args, env=None: out), \
                        mock.patch.dict(os.environ, {"PASEO_AGENT_ID": LEAD}), \
                        contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                    code = send.main(["--setup", self.setup, "--to", "orchestrator", "--kind", "HANDOFF",
                                      "--message", "x"])
                self.assertEqual(code, 5)
                self.assertIn(says, err.getvalue())


class PaseoWrapperTest(unittest.TestCase):
    def run_with(self, result):
        def fake_run(argv, **kw):
            self.argv, self.kw = argv, kw
            if isinstance(result, BaseException):
                raise result
            return result
        with mock.patch.object(send.subprocess, "run", fake_run):
            return send.paseo(["ls", "--json"], env={"A": "1"})

    def test_returns_stdout(self):
        out = self.run_with(subprocess.CompletedProcess([], 0, stdout="[]", stderr=""))
        self.assertEqual(out, "[]")
        self.assertEqual(self.argv, ["paseo", "ls", "--json"])
        self.assertEqual((self.kw["env"], self.kw["timeout"]), ({"A": "1"}, send.PASEO_TIMEOUT))

    def test_failures(self):
        cases = [
            (FileNotFoundError("no paseo"), "paseo ls: no paseo"),
            (subprocess.TimeoutExpired(["paseo"], 60), "timed out"),
            (subprocess.CompletedProcess([], 1, stdout="", stderr=" daemon down \n"), "exit 1: daemon down"),
            (subprocess.CompletedProcess([], 2, stdout="only stdout", stderr=""), "exit 2: only stdout"),
        ]
        for result, says in cases:
            with self.subTest(says=says):
                with self.assertRaises(send.PaseoFailed) as ctx:
                    self.run_with(result)
                self.assertIn(says, str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
