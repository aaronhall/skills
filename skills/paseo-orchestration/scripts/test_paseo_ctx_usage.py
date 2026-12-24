#!/usr/bin/env python3
"""Tests for paseo-ctx-usage.py.  Run:  python3 -m unittest -v test_paseo_ctx_usage.py  (from this dir)"""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "paseo-ctx-usage.py")


def load_module(env=None):
    """Import the script fresh. PASEO_HOME / PI_AGENT_DIR are read from the environment at import time."""
    spec = importlib.util.spec_from_file_location("paseo_ctx_usage", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    with mock.patch.dict(os.environ, env or {}):
        spec.loader.exec_module(mod)
    return mod


cu = load_module()

AGENT_ID = "11111111-2222-3333-4444-555555555555"


def usage_line(total, nested=True):
    """A pi session log line carrying a usage block (nested under message, as pi writes it)."""
    usage = {"input": 1, "output": 2, "totalTokens": total}
    if nested:
        return json.dumps({"type": "message", "message": {"role": "assistant", "usage": usage}})
    return json.dumps({"type": "usage", "usage": usage})


class Sandbox(unittest.TestCase):
    """Temp PASEO_HOME + pi agent dir, patched into the module."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.paseo_home = self.root / "paseo"
        self.pi_dir = self.root / "pi"
        (self.paseo_home / "agents").mkdir(parents=True)
        self.pi_dir.mkdir()
        for name, path in (("PASEO_HOME", self.paseo_home), ("PI_AGENT_DIR", self.pi_dir)):
            p = mock.patch.object(cu, name, path)
            p.start()
            self.addCleanup(p.stop)

    def write_session(self, *lines, name="session.jsonl"):
        p = self.root / name
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(p)

    def write_models(self, store):
        (self.pi_dir / "models-store.json").write_text(json.dumps(store), encoding="utf-8")

    def write_agent(self, agent_id=AGENT_ID, subdir="proj-a", **fields):
        record = {"id": agent_id, "title": "worker", "provider": "pi", "config": {"model": "anthropic/claude-x"}}
        record.update(fields)
        d = self.paseo_home / "agents" / subdir
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{agent_id}.json").write_text(json.dumps(record), encoding="utf-8")
        return record

    def run_main(self, *argv, env=None):
        """Returns (exit_code, stdout). main() either returns 0 or exits via unavailable()."""
        out = io.StringIO()
        environ = {"PASEO_AGENT_ID": ""} if env is None else env
        with mock.patch.object(sys, "argv", ["paseo-ctx-usage.py", *argv]), \
                mock.patch.dict(os.environ, environ), \
                contextlib.redirect_stdout(out):
            try:
                code = cu.main()
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def context_line(self, out):
        lines = [ln for ln in out.splitlines() if ln.startswith("CONTEXT")]
        self.assertEqual(len(lines), 1, f"expected exactly one CONTEXT line in:\n{out}")
        return lines[0]


class LastUsage(Sandbox):
    def test_returns_last_usage_entry(self):
        s = self.write_session(usage_line(100), usage_line(250), usage_line(180))
        self.assertEqual(cu.last_usage(s)["totalTokens"], 180)

    def test_reads_top_level_and_nested_usage(self):
        s = self.write_session(usage_line(100, nested=False), usage_line(200, nested=True))
        self.assertEqual(cu.last_usage(s)["totalTokens"], 200)
        s = self.write_session(usage_line(200, nested=True), usage_line(300, nested=False))
        self.assertEqual(cu.last_usage(s)["totalTokens"], 300)

    def test_returns_full_usage_dict(self):
        s = self.write_session(usage_line(7))
        self.assertEqual(cu.last_usage(s), {"input": 1, "output": 2, "totalTokens": 7})

    def test_ignores_lines_without_total_tokens(self):
        s = self.write_session(
            usage_line(100),
            json.dumps({"message": {"usage": {"input": 5}}}),   # usage but no totalTokens
            json.dumps({"type": "message", "message": {"role": "user", "content": "hi"}}),
        )
        self.assertEqual(cu.last_usage(s)["totalTokens"], 100)

    def test_skips_blank_and_malformed_lines(self):
        s = self.write_session(usage_line(100), "", "   ", "{not json", '{"usage": {"totalTok', usage_line(120))
        self.assertEqual(cu.last_usage(s)["totalTokens"], 120)

    def test_truncated_final_line_keeps_previous_usage(self):
        # An agent mid-write leaves a partial last line.
        p = self.root / "partial.jsonl"
        p.write_text(usage_line(100) + "\n" + usage_line(999)[:20], encoding="utf-8")
        self.assertEqual(cu.last_usage(str(p))["totalTokens"], 100)

    def test_non_dict_message_and_usage_fields_are_ignored(self):
        s = self.write_session(
            usage_line(100),
            json.dumps({"message": "oops"}),
            json.dumps({"message": None, "usage": "oops"}),
            json.dumps({"message": {"usage": [1, 2]}}),
        )
        self.assertEqual(cu.last_usage(s)["totalTokens"], 100)

    def test_top_level_usage_wins_over_nested(self):
        line = json.dumps({"usage": {"totalTokens": 1}, "message": {"usage": {"totalTokens": 2}}})
        self.assertEqual(cu.last_usage(self.write_session(line))["totalTokens"], 1)

    def test_none_when_no_usage_anywhere(self):
        self.assertIsNone(cu.last_usage(self.write_session(json.dumps({"type": "session"}))))

    def test_empty_file(self):
        p = self.root / "empty.jsonl"
        p.write_text("", encoding="utf-8")
        self.assertIsNone(cu.last_usage(str(p)))

    def test_zero_total_tokens_is_still_a_usage_entry(self):
        self.assertEqual(cu.last_usage(self.write_session(usage_line(500), usage_line(0)))["totalTokens"], 0)

    def test_tolerates_invalid_utf8(self):
        p = self.root / "bad.jsonl"
        p.write_bytes(b"\xff\xfe garbage\n" + usage_line(42).encode() + b"\n")
        self.assertEqual(cu.last_usage(str(p))["totalTokens"], 42)

    def test_valid_json_that_is_not_an_object_is_skipped(self):
        """Regression: json.loads('123') succeeds, and o.get(...) used to raise AttributeError,
        so one stray scalar/array/null line crashed the whole report."""
        for stray in ("123", '"str"', "[1, 2]", "null"):
            with self.subTest(line=stray):
                s = self.write_session(usage_line(100), stray, usage_line(150))
                self.assertEqual(cu.last_usage(s)["totalTokens"], 150)


class ContextWindow(Sandbox):
    STORE = {
        "anthropic": {"models": [
            {"id": "claude-x", "contextWindow": 200000},
            {"id": "claude-nowin"},
        ]},
        "openrouter": {"models": [{"id": "vendor/model-y", "contextWindow": 1000000}]},
    }

    def test_looks_up_provider_and_model(self):
        self.write_models(self.STORE)
        self.assertEqual(cu.context_window("anthropic/claude-x"), 200000)

    def test_model_id_may_contain_slashes(self):
        self.write_models(self.STORE)
        self.assertEqual(cu.context_window("openrouter/vendor/model-y"), 1000000)

    def test_empty_or_unqualified_model_is_none(self):
        self.write_models(self.STORE)
        for m in (None, "", "claude-x"):
            with self.subTest(model=m):
                self.assertIsNone(cu.context_window(m))

    def test_unknown_provider_or_model_is_none(self):
        self.write_models(self.STORE)
        self.assertIsNone(cu.context_window("nope/claude-x"))
        self.assertIsNone(cu.context_window("anthropic/nope"))

    def test_model_without_context_window_is_none(self):
        self.write_models(self.STORE)
        self.assertIsNone(cu.context_window("anthropic/claude-nowin"))

    def test_provider_with_no_models_list_is_none(self):
        self.write_models({"anthropic": {}})
        self.assertIsNone(cu.context_window("anthropic/claude-x"))

    def test_missing_store_is_none(self):
        self.assertIsNone(cu.context_window("anthropic/claude-x"))

    def test_corrupt_store_is_none(self):
        (self.pi_dir / "models-store.json").write_text("{nope", encoding="utf-8")
        self.assertIsNone(cu.context_window("anthropic/claude-x"))


class Main(Sandbox):
    def setUp(self):
        super().setUp()
        self.write_models({"anthropic": {"models": [{"id": "claude-x", "contextWindow": 1000000}]}})

    def pi_agent(self, *session_lines, **fields):
        session = self.write_session(*session_lines)
        self.write_agent(persistence={"nativeHandle": session}, **fields)
        return session

    def test_reports_tokens_window_and_percent(self):
        session = self.pi_agent(usage_line(50000), usage_line(123456))
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 0)
        self.assertEqual(self.context_line(out), "CONTEXT: 123456 / 1000000 = 12.35%")
        self.assertIn(f"agent: {AGENT_ID} title=worker", out)
        self.assertIn("harness: pi  model: anthropic/claude-x", out)
        self.assertIn(f"session: {session}", out)
        self.assertIn("contextWindow: 1000000", out)

    def test_percent_has_two_decimals(self):
        self.pi_agent(usage_line(500000))
        self.assertEqual(self.context_line(self.run_main(AGENT_ID)[1]), "CONTEXT: 500000 / 1000000 = 50.00%")

    def test_unknown_window_still_reports_tokens(self):
        self.pi_agent(usage_line(4321), config={"model": "other/unlisted"})
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 0)
        self.assertEqual(self.context_line(out), "CONTEXT: 4321 / unknown window")
        self.assertNotIn("contextWindow:", out)

    def test_model_falls_back_to_runtime_info(self):
        self.pi_agent(usage_line(1000), config={}, runtimeInfo={"model": "anthropic/claude-x"})
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 0)
        self.assertEqual(self.context_line(out), "CONTEXT: 1000 / 1000000 = 0.10%")

    def test_config_model_wins_over_runtime_info(self):
        self.pi_agent(usage_line(1000), runtimeInfo={"model": "other/unlisted"})
        self.assertIn("= 0.10%", self.context_line(self.run_main(AGENT_ID)[1]))

    def test_agent_id_from_environment(self):
        self.pi_agent(usage_line(1000))
        code, out = self.run_main(env={"PASEO_AGENT_ID": AGENT_ID})
        self.assertEqual(code, 0)
        self.assertIn("CONTEXT: 1000 /", out)

    def test_argument_wins_over_environment(self):
        self.pi_agent(usage_line(1000))
        code, out = self.run_main(AGENT_ID, env={"PASEO_AGENT_ID": "someone-else"})
        self.assertEqual(code, 0)
        self.assertIn("CONTEXT: 1000 /", out)

    def test_finds_agent_record_in_nested_directory(self):
        session = self.write_session(usage_line(1000))
        self.write_agent(subdir=os.path.join("org", "proj", "2026"), persistence={"nativeHandle": session})
        self.assertEqual(self.run_main(AGENT_ID)[0], 0)

    def test_no_agent_id_is_unavailable(self):
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertEqual(self.context_line(out), "CONTEXT: unavailable (need an agent id argument or PASEO_AGENT_ID)")

    def test_unknown_agent_is_unavailable(self):
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 1)
        line = self.context_line(out)
        self.assertTrue(line.startswith("CONTEXT: unavailable (agent "), line)
        self.assertIn("full UUID required", line)

    def test_id_prefix_does_not_match(self):
        self.pi_agent(usage_line(1000))
        code, out = self.run_main(AGENT_ID[:8])
        self.assertEqual(code, 1)
        self.assertIn("full UUID required", out)

    def test_pi_bare_is_measured_like_pi(self):
        self.pi_agent(usage_line(1000), provider="pi-bare")
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 0)
        self.assertTrue(self.context_line(out).startswith("CONTEXT: 1000 /"), out)

    def test_non_pi_harness_is_unavailable(self):
        self.pi_agent(usage_line(1000), provider="claude")
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 1)
        self.assertEqual(self.context_line(out), "CONTEXT: unavailable (harness 'claude' not supported, pi only)")
        self.assertIn("harness: claude", out)  # identification lines print before the check

    def test_missing_session_handle_is_unavailable(self):
        self.write_agent()  # no persistence block
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 1)
        self.assertEqual(self.context_line(out), "CONTEXT: unavailable (session file missing)")

    def test_session_file_that_does_not_exist_is_unavailable(self):
        self.write_agent(persistence={"nativeHandle": str(self.root / "gone.jsonl")})
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 1)
        self.assertEqual(self.context_line(out), "CONTEXT: unavailable (session file missing)")

    def test_session_without_usage_is_unavailable(self):
        self.pi_agent(json.dumps({"type": "session"}))
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 1)
        self.assertEqual(self.context_line(out), "CONTEXT: unavailable (no usage recorded yet)")

    def test_zero_tokens_is_reported_not_unavailable(self):
        self.pi_agent(usage_line(0))
        code, out = self.run_main(AGENT_ID)
        self.assertEqual(code, 0)
        self.assertEqual(self.context_line(out), "CONTEXT: 0 / 1000000 = 0.00%")

    def test_uses_last_request_not_sum_or_max(self):
        """The whole point of the script: context size is the LAST request's total."""
        self.pi_agent(usage_line(900000), usage_line(100000), usage_line(200000))
        self.assertEqual(self.context_line(self.run_main(AGENT_ID)[1]), "CONTEXT: 200000 / 1000000 = 20.00%")


class Environment(unittest.TestCase):
    def test_paseo_home_and_pi_dir_from_env(self):
        mod = load_module({"PASEO_HOME": "/x/paseo", "PI_CODING_AGENT_DIR": "/x/pi"})
        self.assertEqual(mod.PASEO_HOME, pathlib.Path("/x/paseo"))
        self.assertEqual(mod.PI_AGENT_DIR, pathlib.Path("/x/pi"))

    def test_defaults_under_home_when_unset_or_empty(self):
        with tempfile.TemporaryDirectory() as home:
            for value in (None, ""):
                with self.subTest(value=value):
                    env = {"HOME": home, "USERPROFILE": home}
                    with mock.patch.dict(os.environ, env):
                        for k in ("PASEO_HOME", "PI_CODING_AGENT_DIR"):
                            os.environ.pop(k, None)
                            if value is not None:
                                os.environ[k] = value
                        mod = load_module()
                    self.assertEqual(mod.PASEO_HOME, pathlib.Path(home) / ".paseo")
                    self.assertEqual(mod.PI_AGENT_DIR, pathlib.Path(home) / ".pi" / "agent")


class Cli(unittest.TestCase):
    """Run the script the way the heartbeat does: `python3 paseo-ctx-usage.py <id> | grep CONTEXT`."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        (self.root / "paseo" / "agents" / "p").mkdir(parents=True)
        (self.root / "pi").mkdir()

    def run_cli(self, *args, agent_env=None):
        env = {k: v for k, v in os.environ.items() if k != "PASEO_AGENT_ID"}
        env.update(PASEO_HOME=str(self.root / "paseo"), PI_CODING_AGENT_DIR=str(self.root / "pi"))
        if agent_env:
            env["PASEO_AGENT_ID"] = agent_env
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=env, timeout=30)

    def test_success_exit_zero_and_greppable_line(self):
        session = self.root / "s.jsonl"
        session.write_text(usage_line(250000) + "\n", encoding="utf-8")
        (self.root / "pi" / "models-store.json").write_text(
            json.dumps({"anthropic": {"models": [{"id": "claude-x", "contextWindow": 1000000}]}}), encoding="utf-8")
        record = {"id": AGENT_ID, "provider": "pi", "config": {"model": "anthropic/claude-x"},
                  "persistence": {"nativeHandle": str(session)}}
        (self.root / "paseo" / "agents" / "p" / f"{AGENT_ID}.json").write_text(json.dumps(record), encoding="utf-8")

        for r in (self.run_cli(AGENT_ID), self.run_cli(agent_env=AGENT_ID)):
            self.assertEqual(r.returncode, 0, r.stderr)
            context = [ln for ln in r.stdout.splitlines() if "CONTEXT" in ln]
            self.assertEqual(context, ["CONTEXT: 250000 / 1000000 = 25.00%"])

    def test_unavailable_exits_one_and_still_prints_context_line(self):
        r = self.run_cli(AGENT_ID)
        self.assertEqual(r.returncode, 1)
        self.assertIn("CONTEXT: unavailable (agent", r.stdout)
        self.assertEqual(r.stderr, "")


if __name__ == "__main__":
    unittest.main()
