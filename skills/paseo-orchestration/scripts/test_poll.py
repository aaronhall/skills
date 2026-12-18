#!/usr/bin/env python3
"""Tests for poll.py.  Run:  python3 -m unittest -v test_poll.py  (from this dir)

Paseo is faked by FakePaseo, a stand-in for subprocess.run that answers
`paseo ...` argv from fixtures trimmed from the real CLI (0.21.3, IDs
scrubbed) and passes `git ...` through to real git in temp repos. One test
runs the real detached watcher against a fake `paseo` executable on PATH.
"""
import contextlib
import copy
import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("poll", os.path.join(HERE, "poll.py"))
poll = importlib.util.module_from_spec(spec)
spec.loader.exec_module(poll)

ORCH = "0rc00000-0000-4000-8000-000000000001"
MERGER = "3e7ge700-0000-4000-8000-000000000002"
LEAD = "1ead0000-0000-4000-8000-000000000003"
REVIEWER = "7e71e700-0000-4000-8000-000000000004"
OLD_LEAD = "01d1ead0-0000-4000-8000-000000000005"
NOW = poll.parse_iso("2026-12-16T12:00:00Z")

# `paseo ls --json -a -g`, one real row (trimmed to the fields the CLI prints, IDs scrubbed).
LS_ROW = {
    "id": LEAD, "shortId": LEAD[:7], "name": "12 lead r1", "provider": "claude/claude-opus-5-5",
    "thinking": "high", "status": "running", "cwd": "~/.paseo/worktrees/x/y", "created": "just now",
    "createdAt": "2026-12-16T11:58:52.219Z", "updatedAt": "2026-12-16T11:59:30.501Z",
    "lastUserMessageAt": None, "archivedAt": None, "backgroundWork": {"count": 0}, "waitingOn": 0,
    "background": False, "labels": {"issue": "12", "role": "lead", "round": "1"},
    "workspaceId": "wks_0000000000000000",
}
# `paseo inspect <id> --json` (real shape, trimmed).
INSPECT = {
    "Id": LEAD, "Name": "12 lead r1", "Provider": "claude", "Model": "claude-opus-5-5", "Thinking": "high",
    "Status": "running", "Archived": False, "ArchivedAt": None, "Mode": "auto", "Cwd": "/w",
    "CreatedAt": "2026-12-16T11:41:18.523Z", "UpdatedAt": "2026-12-16T11:59:02.258Z",
    "LastUsage": {"InputTokens": 14, "OutputTokens": 4022, "CachedTokens": 679592, "CostUsd": 1.9},
    "PendingPermissions": [], "Worktree": None, "ParentAgentId": None,
}
# `paseo inspect <unknown> --json`: exit 1, this on stderr, stdout empty.
NOT_FOUND = {"error": {"code": "AGENT_NOT_FOUND", "message": "Agent not found: x",
                       "details": "Use \"paseo ls\" to list available agents"}}
# `paseo permit ls --json`: one item per pending permission across all agents. The real CLI returned
# `[]` when checked (nothing pending); the item fields are from paseo's permit/ls.ts toListItem.
PERMIT_ITEM = {"id": "perm-0001", "agentId": LEAD, "agentShortId": LEAD[:7], "name": "Bash",
               "description": "git push origin issue-12"}
# `paseo usage --json` (real rows, icons and account labels scrubbed). Order matters: the
# unavailable Claude row and the non-summary windows must be skipped.
USAGE = [
    {"id": "codex:aaaa", "sourceId": "codex", "sourceLabel": "Codex", "account": {"label": "acct-c"},
     "fetchedAt": "2026-12-16T11:56:00.955Z", "defaultEnabled": False,
     "report": {"status": "available", "planLabel": "free", "balances": [], "details": [], "windows": [
         {"id": "2592000s", "label": "30-day", "shortLabel": "30d", "summary": True, "usedPct": 0,
          "remainingPct": 100, "resetsAt": "2027-01-11T08:16:27.000Z", "durationSeconds": 2592000,
          "tone": "ok"}]}},
    {"id": "claude:bbbb", "sourceId": "claude", "sourceLabel": "Claude", "account": {"label": "acct-1"},
     "fetchedAt": "2026-12-16T11:59:35.316Z",
     "report": {"status": "available", "planLabel": "max", "balances": [], "details": [], "windows": [
         {"id": "five_hour", "label": "Session", "summary": True, "usedPct": 17,
          "resetsAt": "2026-12-16T14:20:00.000Z", "durationSeconds": 18000, "tone": "ok"},
         {"id": "weekly", "label": "Weekly", "summary": True, "usedPct": 14,
          "resetsAt": "2026-12-20T22:00:00.000Z", "durationSeconds": 604800, "tone": "ok"},
         {"id": "weekly_model_fable", "label": "Weekly · Fable", "summary": None, "usedPct": 0,
          "resetsAt": "2026-12-20T22:00:00+00:00", "durationSeconds": 604800, "tone": "ok"}]}},
    {"id": "claude:cccc", "sourceId": "claude", "sourceLabel": "Claude", "account": {"label": "acct-2"},
     "fetchedAt": "2026-12-16T11:51:00.087Z", "loginErrors": [],
     "report": {"status": "unavailable", "problem": "login expired"}},
    # opencode-go carries DeepSeek (`pi/opencode-go/deepseek-v4.1-flash`) and marks no window summary.
    {"id": "opencode-go:dddd", "sourceId": "opencode-go", "sourceLabel": "OpenCode Go", "account": {"label": "acct-o"},
     "fetchedAt": "2026-12-16T11:56:01.554Z", "defaultEnabled": False,
     "report": {"status": "available", "planLabel": "go", "windows": [
         {"id": "rolling", "label": "Rolling", "summary": None, "usedPct": 0,
          "resetsAt": "2026-12-16T14:10:01.000Z", "durationSeconds": None, "tone": "ok"},
         {"id": "weekly", "label": "Weekly", "summary": None, "usedPct": 3,
          "resetsAt": "2026-12-21T00:00:00.000Z", "durationSeconds": None, "tone": "ok"},
         {"id": "monthly", "label": "Monthly", "summary": None, "usedPct": 1,
          "resetsAt": "2027-01-14T04:08:45.000Z", "durationSeconds": None, "tone": "ok"}]}},
]


def at(seconds_before_now):
    return poll.iso(NOW - seconds_before_now).replace("Z", ".000Z")


def ls_row(agent_id, status="idle", ago=60, archived=False, parent=None, role="lead"):
    row = dict(LS_ROW, id=agent_id, shortId=agent_id[:7], status=status, updatedAt=at(ago))
    row["labels"] = {"role": role, **({"paseo.parent-agent-id": parent} if parent else {})}
    row["archivedAt"] = at(0) if archived else None
    return row


class FakePaseo:
    """subprocess.run stand-in: answers paseo argv from fixtures, runs git for real."""

    def __init__(self, rows=(), usage=None):
        self.rows = {r["id"]: r for r in rows}
        self.perms = {}
        self.usage = copy.deepcopy(USAGE) if usage is None else usage
        self.fail = {}          # subcommand -> (returncode, text)
        self.calls = []
        self.sent = []
        self.on_send = None
        self.on_inspect = None
        self.extra = []         # rows ls prints that aren't agents (junk)
        self.ci = []            # watches `ci_wait.py status` prints
        self.runs = []          # runs `run_tests.py status` prints

    def set(self, agent_id, **kw):
        self.rows[agent_id] = ls_row(agent_id, **kw)

    def __call__(self, argv, **kw):
        if argv[0] == "git":
            return subprocess.run(argv, **kw)
        if argv[:3] == [sys.executable, poll.CI_WAIT, "status"]:
            self.calls.append(["ci_wait", *argv[2:]])
            if "ci_wait" in self.fail:
                code, text = self.fail["ci_wait"]
                if code is None:
                    raise text
                return subprocess.CompletedProcess(argv, code, "", text)
            return subprocess.CompletedProcess(argv, 0, "".join(json.dumps(w) + "\n" for w in self.ci), "")
        if argv[:3] == [sys.executable, poll.RUN_TESTS, "status"]:
            self.calls.append(["run_tests", *argv[2:]])
            if "run_tests" in self.fail:
                code, text = self.fail["run_tests"]
                return subprocess.CompletedProcess(argv, code, "", text)
            return subprocess.CompletedProcess(argv, 0, "".join(json.dumps(r) + "\n" for r in self.runs), "")
        assert argv[0] == "paseo", argv
        self.calls.append(argv)
        if kw.get("env") is not None:
            assert "PASEO_AGENT_ID" not in kw["env"]
        cmd = argv[1]
        if cmd == "inspect" and self.on_inspect:
            self.on_inspect(argv[2])
        if cmd in self.fail:
            code, text = self.fail[cmd]
            if code is None:
                raise text
            # Like the real CLI: errors on stderr; a 0 exit with junk output on stdout.
            return subprocess.CompletedProcess(argv, code, *((text, "") if code == 0 else ("", text)))
        if cmd == "ls":
            return self.ok(argv, list(self.rows.values()) + self.extra)
        if cmd == "inspect":
            row = self.rows.get(argv[2])
            if row is None:
                return subprocess.CompletedProcess(argv, 1, "", json.dumps(NOT_FOUND))
            return self.ok(argv, dict(INSPECT, Id=argv[2], Status=row["status"],
                                      Archived=row["archivedAt"] is not None))
        if argv[1:3] == ["permit", "ls"]:
            return self.ok(argv, [dict(PERMIT_ITEM, id=pid, agentId=agent_id, agentShortId=agent_id[:7], name=tool)
                                  for agent_id, items in self.perms.items() for pid, tool in items])
        if cmd == "usage":
            return self.ok(argv, self.usage)
        if cmd == "send":
            if self.on_send:
                self.on_send()
            self.sent.append(argv)
            return subprocess.CompletedProcess(argv, 0, "", "")
        raise AssertionError(argv)

    @staticmethod
    def ok(argv, data):
        return subprocess.CompletedProcess(argv, 0, json.dumps(data), "")


# models.json fixture (poll.py reads only `provider` and `available`), so tests don't follow edits to the real one.
MODELS = {"models": {"opus": {"provider": "claude/claude-opus-5-5"}, "sonnet": {"provider": "claude/claude-sonnet-5-5"},
                     "deepseek": {"provider": "pi/opencode-go/deepseek-v4.1-flash", "available": True},
                     "gpt": {"provider": "codex/gpt"}, "bare": {"provider": "pi/ds"},
                     "ember": {"provider": "pi/zen/ember", "available": False, "note": "not yet"}},
          "aliases": {"dsf": "deepseek"}}


def write_models(skill_dir, data=MODELS):
    os.makedirs(os.path.join(skill_dir, "models"), exist_ok=True)
    with open(os.path.join(skill_dir, "models", "models.json"), "w") as fh:
        fh.write(data if isinstance(data, str) else json.dumps(data))
    return skill_dir


CFG = {"interval": 120, "stall_after": 1200, "notice_grace": 300, "max_lifetime": 43200,
       "usage_threshold": 90, "usage_lookahead": 600, "test_run_max": 7200, "usage_sources": ["claude"]}


def git(cwd, *args):
    subprocess.run(["git", "-C", cwd, *args], check=True, capture_output=True,
                   env=dict(os.environ, GIT_EDITOR="true", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))


def make_repo(path):
    os.makedirs(path)
    git(path, "init", "-q", "-b", "main")
    with open(os.path.join(path, "f.txt"), "w") as fh:
        fh.write("base\n")
    git(path, "add", ".")
    git(path, "commit", "-q", "-m", "base")
    return path


class TempDir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="poll-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)


# ---------------------------------------------------------------- paseo parsing

class PaseoParsing(TempDir):
    def test_list_agents_reads_status_updated_and_archived_from_real_ls_row(self):
        fake = FakePaseo([LS_ROW, ls_row(OLD_LEAD, archived=True)])
        fake.extra = [{"no": "id"}, "not a dict"]
        agents = poll.list_agents(fake)
        self.assertEqual(agents[LEAD], {"status": "running", "updatedAt": poll.parse_iso("2026-12-16T11:59:30.501Z"),
                                        "archived": False, "parent": None, "role": "lead"})
        self.assertEqual(poll.list_agents(FakePaseo([ls_row(REVIEWER, parent=MERGER, role="merge-reviewer")]))[REVIEWER]
                         ["parent"], MERGER)
        unlabelled = dict(LS_ROW, labels=None)
        self.assertIsNone(poll.list_agents(FakePaseo([unlabelled]))[LEAD]["parent"])
        self.assertTrue(agents[OLD_LEAD]["archived"])
        self.assertEqual(fake.calls[0], ["paseo", "ls", "-a", "-g", "--json"])

    def test_list_agents_rejects_non_list(self):
        fake = FakePaseo()
        fake.ok = lambda argv, data: subprocess.CompletedProcess(argv, 0, "{}", "")
        with self.assertRaises(poll.PaseoError):
            poll.list_agents(fake)

    def test_inspect_not_found_is_flagged(self):
        with self.assertRaises(poll.PaseoError) as cm:
            poll.inspect(ORCH, FakePaseo())
        self.assertTrue(cm.exception.not_found)

    def test_inspect_rejects_non_object(self):
        fake = FakePaseo([LS_ROW])
        fake.ok = lambda argv, data: subprocess.CompletedProcess(argv, 0, "[]", "")
        with self.assertRaises(poll.PaseoError):
            poll.inspect(LEAD, fake)

    def test_pending_permissions_come_from_one_permit_ls_for_all_agents(self):
        fake = FakePaseo([LS_ROW])
        fake.perms[LEAD] = [("p2", "Bash"), ("p1", None)]
        fake.perms[MERGER] = [("p3", "Edit")]
        self.assertEqual(poll.pending_permissions(fake), {LEAD: [("p1", "unknown"), ("p2", "Bash")],
                                                          MERGER: [("p3", "Edit")]})
        self.assertEqual(fake.calls, [["paseo", "permit", "ls", "--json"]])

    def test_pending_permissions_skips_junk_and_rejects_non_list(self):
        fake = FakePaseo()
        fake.ok = lambda argv, data: subprocess.CompletedProcess(argv, 0, json.dumps([{"id": "x"}, "junk"]), "")
        self.assertEqual(poll.pending_permissions(fake), {})
        fake.ok = lambda argv, data: subprocess.CompletedProcess(argv, 0, "{}", "")
        with self.assertRaises(poll.PaseoError):
            poll.pending_permissions(fake)

    def test_usage_selects_by_source_and_summary_never_by_position(self):
        readings = poll.usage_readings(["claude"], FakePaseo())
        self.assertEqual([r["label"] for r in readings], ["Claude Session", "Claude Weekly"])
        self.assertEqual(readings[0]["key"], "claude:bbbb|five_hour")
        self.assertEqual(readings[0]["pct"], 17.0)
        self.assertEqual(readings[0]["at"], poll.parse_iso("2026-12-16T11:59:35.316Z"))
        reversed_rows = FakePaseo(usage=list(reversed(copy.deepcopy(USAGE))))
        self.assertEqual(poll.usage_readings(["claude"], reversed_rows), readings)

    def test_usage_names_the_account_when_a_source_has_two_available_rows(self):
        rows = copy.deepcopy(USAGE)
        rows[2]["report"] = copy.deepcopy(rows[1]["report"])
        rows[2]["account"] = {}
        labels = [r["label"] for r in poll.usage_readings(["claude"], FakePaseo(usage=rows))]
        self.assertIn("Claude Session (acct-1)", labels)
        self.assertIn("Claude Session (claude:cccc)", labels)

    def test_usage_skips_windows_without_a_reading(self):
        rows = copy.deepcopy(USAGE)
        rows[1]["report"]["windows"][0]["usedPct"] = None
        rows[1]["report"]["windows"].append("junk")
        self.assertEqual([r["label"] for r in poll.usage_readings(["claude"], FakePaseo(usage=rows))],
                         ["Claude Weekly"])

    def test_usage_takes_every_window_of_a_source_that_marks_none_summary(self):
        """Review finding 3: DeepSeek's quota (opencode-go) has no summary windows and was never read."""
        readings = poll.usage_readings(["opencode-go"], FakePaseo())
        self.assertEqual([(r["label"], r["pct"]) for r in readings],
                         [("OpenCode Go Rolling", 0.0), ("OpenCode Go Weekly", 3.0), ("OpenCode Go Monthly", 1.0)])

    def test_usage_rejects_non_list(self):
        with self.assertRaises(poll.PaseoError):
            poll.usage_readings(["claude"], FakePaseo(usage={"x": 1}))

    def test_run_paseo_drops_paseo_agent_id_and_wraps_failures(self):
        fake = FakePaseo()
        with mock.patch.dict(os.environ, {"PASEO_AGENT_ID": ORCH}):
            poll.run_paseo(["usage", "--json"], fake)   # FakePaseo asserts the env has no PASEO_AGENT_ID
        fake.fail["usage"] = (None, OSError("no paseo"))
        with self.assertRaisesRegex(poll.PaseoError, "no paseo"):
            poll.run_paseo(["usage"], fake)
        fake.fail["usage"] = (None, subprocess.TimeoutExpired("paseo", 60))
        with self.assertRaises(poll.PaseoError):
            poll.run_paseo(["usage"], fake)
        fake.fail["usage"] = (3, "daemon down")
        with self.assertRaisesRegex(poll.PaseoError, "exit 3: daemon down") as cm:
            poll.run_paseo(["usage"], fake)
        self.assertFalse(cm.exception.not_found)

    def test_paseo_json_rejects_bad_json(self):
        fake = FakePaseo()
        fake.fail["usage"] = (0, "not json")
        with self.assertRaisesRegex(poll.PaseoError, "bad JSON"):
            poll.paseo_json(["usage"], fake)


# ---------------------------------------------------------------- git

class GitState(TempDir):
    def test_clean_repo(self):
        repo = make_repo(self.path("r"))
        g = poll.git_state(repo)
        self.assertEqual((g["dirty"], g["op"]), (0, None))
        self.assertEqual(len(g["head"]), 40)
        self.assertEqual(poll.git_facts(g), f"head {g['head'][:7]}, 0 uncommitted")

    def test_fingerprint_changes_on_edit_of_already_modified_file(self):
        repo = make_repo(self.path("r"))
        with open(os.path.join(repo, "f.txt"), "w") as fh:
            fh.write("one\n")
        first = poll.git_state(repo)
        with open(os.path.join(repo, "f.txt"), "w") as fh:
            fh.write("two\n")
        second = poll.git_state(repo)
        self.assertEqual((first["dirty"], second["dirty"]), (1, 1))
        self.assertNotEqual(first["fp"], second["fp"])
        self.assertEqual(second["fp"], poll.git_state(repo)["fp"])

    def test_rebase_in_progress_in_a_linked_worktree(self):
        repo = make_repo(self.path("r"))
        wt = self.path("wt")
        git(repo, "worktree", "add", "-q", "-b", "lane", wt)
        with open(os.path.join(wt, "f.txt"), "w") as fh:
            fh.write("lane\n")
        git(wt, "commit", "-qam", "lane")
        with open(os.path.join(repo, "f.txt"), "w") as fh:
            fh.write("main\n")
        git(repo, "commit", "-qam", "main")
        subprocess.run(["git", "-C", wt, "rebase", "main"], capture_output=True)
        g = poll.git_state(wt)
        self.assertEqual(g["op"], "rebase")
        self.assertIn("rebase in progress", poll.git_facts(g))

    def test_merge_in_progress(self):
        repo = make_repo(self.path("r"))
        git(repo, "checkout", "-q", "-b", "side")
        with open(os.path.join(repo, "f.txt"), "w") as fh:
            fh.write("side\n")
        git(repo, "commit", "-qam", "side")
        git(repo, "checkout", "-q", "main")
        with open(os.path.join(repo, "f.txt"), "w") as fh:
            fh.write("main\n")
        git(repo, "commit", "-qam", "main")
        subprocess.run(["git", "-C", repo, "merge", "side"], capture_output=True)
        self.assertEqual(poll.git_state(repo)["op"], "merge")

    def test_unborn_head(self):
        repo = self.path("empty")
        os.makedirs(repo)
        git(repo, "init", "-q")
        g = poll.git_state(repo)
        self.assertIsNone(g["head"])
        self.assertEqual(poll.git_facts(g), "head none, 0 uncommitted")

    def test_missing_not_a_repo_and_no_path(self):
        self.assertIsNone(poll.git_state(""))
        self.assertEqual(poll.git_state(self.path("nope")), {"missing": True, "fp": "missing"})
        os.makedirs(self.path("plain"))
        with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": self.tmp}):
            g = poll.git_state(self.path("plain"))
        self.assertEqual(g["fp"], "error")
        self.assertEqual(poll.git_facts(None), "no worktree")
        self.assertEqual(poll.git_facts({"missing": True}), "worktree missing")
        self.assertEqual(poll.git_facts(g), "git status failed")

    def test_git_not_runnable(self):
        os.makedirs(self.path("d"))

        def boom(argv, **kw):
            raise OSError("no git")
        self.assertEqual(poll.git_state(self.path("d"), boom), {"error": "git: no git", "fp": "error"})

    def test_never_takes_optional_locks(self):
        repo = make_repo(self.path("r"))
        seen = []

        def spy(argv, **kw):
            seen.append(kw["env"].get("GIT_OPTIONAL_LOCKS"))
            return subprocess.run(argv, **kw)
        poll.git_state(repo, spy)
        self.assertEqual(set(seen), {"0"})


def ci_watch(status, result=None, delivered=None, pr=12, sha="a" * 40, created="2026-12-16T11:00:00Z", wid="w1"):
    """One line of `ci_wait.py status` output (its STATUS_KEYS; None fields are left out, as it does)."""
    watch = {"id": wid, "status": status, "result": result, "delivered": delivered, "agent": MERGER,
             "repo": "o/r", "pr": pr, "sha": sha, "createdAt": created, "log": "/x.log",
             "message": f"ci_wait: o/r PR #{pr} {sha}: {result}" if result else None}
    return {k: v for k, v in watch.items() if v is not None}


class CiWait(TempDir):
    def test_watches_are_read_from_ci_wait_status_for_the_agent_only(self):
        fake = FakePaseo()
        fake.ci = [ci_watch("running"), dict(ci_watch("dead"), agent=LEAD)]
        self.assertEqual(poll.ci_wait_watches("/s/setup.json", MERGER, fake), [ci_watch("running")])
        self.assertEqual(fake.calls, [["ci_wait", "status", "--setup", "/s/setup.json"]])
        fake.ci = []
        self.assertEqual(poll.ci_wait_watches("/s/setup.json", MERGER, fake), [])

    def test_ci_wait_failures_raise(self):
        fake = FakePaseo()
        for fail, expect in (((2, "unreadable setup"), "exit 2: unreadable setup"),
                             ((None, OSError("no python")), "no python"),
                             ((None, subprocess.TimeoutExpired("ci_wait", 60)), "timed out")):
            fake.fail["ci_wait"] = fail
            with self.assertRaisesRegex(poll.PaseoError, expect):
                poll.ci_wait_watches("/s", MERGER, fake)
        junk = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, '{"agent": 1}\nnot json\n', "")
        with self.assertRaisesRegex(poll.PaseoError, "bad JSON line: not json"):
            poll.ci_wait_watches("/s", MERGER, junk)

    def test_kinds(self):
        cases = [(ci_watch("starting"), "live"), (ci_watch("running"), "live"),
                 (ci_watch("waking", "red", False), "live"),
                 (ci_watch("done", "red", False), "undelivered"), (ci_watch("dead", "green", False), "undelivered"),
                 (ci_watch("dead"), "dead"), (ci_watch("done", "green", True), "finished"),
                 (ci_watch("dead", "green", True), "finished")]
        for watch, kind in cases:
            self.assertEqual(poll.ci_watch_kind(watch), kind, watch)

    def test_real_ci_wait_status_output(self):
        """Against the real ci_wait.py: its status works out dead watches and poll reads them right."""
        os.makedirs(self.path("pi", "ci_wait"))
        setup = self.path("pi", "setup.json")
        with open(setup, "w") as fh:
            json.dump({}, fh)
        old = "2026-01-01T00:00:00Z"
        files = {"a": dict(ci_watch("running", wid="a"), pid=os.getpid()),
                 "b": dict(ci_watch("running", pr=13, wid="b"), pid=2 ** 22 + 12345),
                 "c": dict(ci_watch("starting", pr=14, created=old, wid="c"), pid=None),
                 "d": dict(ci_watch("done", "red", False, pr=15, wid="d"), pid=None),
                 "e": dict(ci_watch("done", "green", True, pr=16, wid="e"), pid=None)}
        for name, watch in files.items():
            with open(self.path("pi", "ci_wait", f"{name}.json"), "w") as fh:
                json.dump(watch, fh)
        watches = poll.ci_wait_watches(setup, MERGER)
        self.assertEqual({w["id"]: poll.ci_watch_kind(w) for w in watches},
                         {"a": "live", "b": "dead", "c": "dead", "d": "undelivered", "e": "finished"})


class RunTests(TempDir):
    def test_runs_are_read_from_run_tests_status(self):
        fake = FakePaseo()
        fake.runs = [run_row(LEAD, "pending"), run_row(MERGER, "delivered")]
        self.assertEqual(poll.suite_runs("/s/setup.json", fake), fake.runs)
        self.assertEqual(fake.calls, [["run_tests", "status", "--setup", "/s/setup.json"]])

    def test_run_tests_failures_raise(self):
        fake = FakePaseo()
        fake.fail["run_tests"] = (2, "can't list")
        with self.assertRaisesRegex(poll.PaseoError, "run_tests status: exit 2: can't list"):
            poll.suite_runs("/s", fake)

    def test_real_run_tests_status_output(self):
        """Against the real run_tests.py: a runner that died while waking reads as a failed wake."""
        run_dir = self.path("pi", "run_tests")
        os.makedirs(run_dir)
        setup = self.path("pi", "setup.json")
        with open(setup, "w") as fh:
            json.dump({"gates": {}}, fh)
        for rid, wake in (("12-slow-20261216T110000Z-aaaaaa", "pending"),
                          ("12-fast-20261216T110000Z-bbbbbb", "delivered")):
            log = os.path.join(run_dir, rid + ".log")
            open(log, "w").close()  # nobody holds its lock: the runner is gone
            with open(os.path.join(run_dir, rid + ".json"), "w") as fh:
                json.dump({"id": rid, "status": "passed", "gate": rid.split("-")[1], "lane": 12,
                           "agent": LEAD, "wake": wake, "createdAt": NOW, "endedAt": NOW + 60,
                           "exitCode": 0, "log": log}, fh)
        runs = {r["id"]: r for r in poll.suite_runs(setup)}
        self.assertEqual(runs["12-slow-20261216T110000Z-aaaaaa"]["wake"], "failed")
        self.assertEqual(runs["12-fast-20261216T110000Z-bbbbbb"]["wake"], "delivered")
        self.assertEqual(poll.waiting_on_runs(runs.values()), set())


# ---------------------------------------------------------------- evaluate

def wave(lanes=None, merger=MERGER):
    return {"owner": ORCH, "wave": "w1", "waveBranch": "wave/2026-12-16-1", "mergerId": merger,
            "lanes": lanes if lanes is not None else {}}


def lane(status="building", agents=(), worktree=""):
    return {"status": status, "worktree": worktree, "branch": "issue-12",
            "agents": [{"role": r, "round": n, "agentId": i} for r, n, i in agents]}


def snap(agents, perms=None, git=None, usage=None, ci=(), runs=()):
    return {"agents": agents, "perms": perms or {}, "git": git or {}, "usage": usage, "ciWatches": ci and list(ci),
            "testRuns": list(runs), "errors": []}


def run_row(agent_id, wake, rid="12-slow-20261216T110000Z-abcdef", created=NOW - 600, status="passed"):
    """One line of `run_tests.py status --setup` output."""
    run = {"id": rid, "status": status, "gate": "slow", "lane": 12, "agent": agent_id, "wake": wake,
           "createdAt": created, "elapsedSeconds": 60, "log": "/x.log"}
    if wake == "failed":
        run.update(wakeReason="gave up after 15 attempts: paseo send: refused",
                   message=f"run_tests.py: lane 12 slow gate {status} (exit 0; 1m 0s). Result: python3 x status --id {rid}")
    return run


def agent(status="idle", ago=60, archived=False, parent=None, role=None):
    return {"status": status, "updatedAt": NOW - ago, "archived": archived, "parent": parent, "role": role}


def texts(findings):
    return [f["text"] for f in findings]


class EvaluateAgents(unittest.TestCase):
    def test_idle_lead_after_last_lane_change_is_reported_after_grace(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        memory = {"lanes": {"12": {"fp": poll.digest(state["lanes"]["12"]), "changedAt": NOW - 3600}}}
        found, _ = poll.evaluate(state, snap({LEAD: agent(ago=400), MERGER: agent("running")}),
                                 memory, CFG, NOW, NOW - 7200)
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0]["text"], r"^#12 lead r1 \(1ead0000\): idle since 11:53Z \(6m\), "
                                           r"lane state unchanged since; no worktree$")
        self.assertEqual(found[0]["key"], f"agent:{LEAD}")

    def test_idle_within_grace_is_not_reported(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        found, _ = poll.evaluate(state, snap({LEAD: agent(ago=100), MERGER: agent("running")}),
                                 {}, CFG, NOW, NOW - 7200)
        self.assertEqual(found, [])

    def test_agent_idle_before_the_lane_changed_was_already_handled(self):
        """An earlier round's lead went idle, then the orchestrator recorded the next spawn."""
        state = wave({"12": lane("in-review", agents=[("lead", 1, OLD_LEAD), ("reviewer", 1, REVIEWER)])})
        found, _ = poll.evaluate(state, snap({OLD_LEAD: agent(ago=3000), REVIEWER: agent("running"),
                                              MERGER: agent("running")}), {}, CFG, NOW, NOW - 1000)
        self.assertEqual(found, [])

    def test_lane_changes_are_dated_by_the_state_file_mtime(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        _, memory = poll.evaluate(state, snap({MERGER: agent("running"), LEAD: agent("running")}),
                                  {}, CFG, NOW, NOW - 999)
        self.assertEqual(memory["lanes"]["12"]["changedAt"], NOW - 999)
        state["lanes"]["12"]["status"] = "in-review"
        _, memory = poll.evaluate(state, snap({MERGER: agent("running"), LEAD: agent("running")}),
                                  memory, CFG, NOW + 115, NOW + 100)
        self.assertEqual(memory["lanes"]["12"]["changedAt"], NOW + 100)
        _, memory = poll.evaluate(state, snap({MERGER: agent("running"), LEAD: agent("running")}),
                                  memory, CFG, NOW + 300, NOW + 250)
        self.assertEqual(memory["lanes"]["12"]["changedAt"], NOW + 100, "another lane's write doesn't move it")

    def test_agent_erroring_between_the_state_write_and_the_next_pass_is_reported(self):
        """Review finding 1: the reviewer's spawn is written at +100s, it errors at +130s, the pass is at +240s."""
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        state["lanes"]["12"]["round"] = 1
        _, memory = poll.evaluate(state, snap({LEAD: agent("running", ago=10), MERGER: agent("running")}),
                                  {}, CFG, NOW, NOW - 3000)
        state["lanes"]["12"]["status"] = "in-review"
        state["lanes"]["12"]["agents"].append({"role": "reviewer", "round": 1, "agentId": REVIEWER})
        agents = {LEAD: agent(ago=-90), REVIEWER: agent("error", ago=-130), MERGER: agent("running", ago=-400)}
        found, _ = poll.evaluate(state, snap(agents), memory, CFG, NOW + 240, NOW + 100)
        self.assertEqual([f["key"] for f in found], [f"agent:{REVIEWER}"], "an error skips the grace")
        self.assertIn("#12 reviewer r1 (7e71e700): errored since 12:02Z", found[0]["text"])

    def test_lead_erroring_on_its_first_turn_is_reported_at_once(self):
        """Issue #5: the lead errors at -300s, the orchestrator writes its lane entry at -200s."""
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        agents = {LEAD: agent("error", ago=300), MERGER: agent("running")}
        found, memory = poll.evaluate(state, snap(agents), {}, CFG, NOW, NOW - 200)
        self.assertEqual(texts(found), ["#12 lead r1 (1ead0000): errored since 11:55Z (5m); no worktree"])
        self.assertEqual(found[0]["fp"], f"error@{NOW - 300}")

    def test_an_error_keeps_its_fingerprint_across_lane_changes(self):
        """Reported once per error: a later lane write doesn't make the same error news again."""
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        agents = {LEAD: agent("error", ago=300), MERGER: agent("running")}
        first, memory = poll.evaluate(state, snap(agents), {}, CFG, NOW, NOW - 200)
        state["lanes"]["12"]["status"] = "parked-soon"
        again, _ = poll.evaluate(state, snap(agents), memory, CFG, NOW + 120, NOW + 60)
        self.assertEqual([f["fp"] for f in again], [f["fp"] for f in first])
        agents[LEAD] = agent("error", ago=-100)
        later, _ = poll.evaluate(state, snap(agents), memory, CFG, NOW + 240, NOW + 60)
        self.assertEqual([f["fp"] for f in later], [f"error@{NOW + 100}"], "a new error is news")

    def test_errored_and_closed_agents_are_reported(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD)]), "13": lane(agents=[("scoper", 0, REVIEWER)])})
        found, _ = poll.evaluate(state, snap({LEAD: agent("error", ago=600), REVIEWER: agent("closed", ago=600),
                                              MERGER: agent("running")}), {}, CFG, NOW, NOW - 7200)
        self.assertEqual([f["fp"].split("@")[0] for f in found], ["error", "closed"])
        self.assertIn("errored since", found[0]["text"])
        self.assertIn("#13 scoper r0", found[1]["text"])

    def test_missing_and_archived_agents(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD), ("reviewer", 1, REVIEWER)])})
        state["lanes"]["12"]["agents"].append("junk-but-a-string-id")
        state["lanes"]["12"]["agents"].append({"role": "no-id"})
        found, _ = poll.evaluate(state, snap({LEAD: agent(ago=900, archived=True),
                                              "junk-but-a-string-id": agent("running"),
                                              MERGER: agent("running")}), {}, CFG, NOW, NOW - 7200)
        self.assertEqual(texts(found), ["#12 reviewer r1 (7e71e700): not found in Paseo"])

    def test_permission_is_reported_at_once_for_lane_agents(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        s = snap({LEAD: agent("running"), MERGER: agent("running")}, perms={LEAD: [("p1", "Bash")]})
        found, memory = poll.evaluate(state, s, {}, CFG, NOW, NOW - 7200)
        self.assertEqual(texts(found), ["#12 lead r1 (1ead0000): needs permission: Bash (pending 0m)"])
        found, memory = poll.evaluate(state, s, memory, CFG, NOW + 300, NOW - 7200)
        self.assertEqual(found[0]["fp"], "p1", "same request, same fingerprint: sent once")
        s["perms"][LEAD] = [("p2", "Edit")]
        found, memory = poll.evaluate(state, s, memory, CFG, NOW + 400, NOW - 7200)
        self.assertEqual([f["fp"] for f in found], ["p2"], "a new request is a new finding")
        s["perms"][LEAD] = []
        _, memory = poll.evaluate(state, s, memory, CFG, NOW + 500, NOW - 7200)
        self.assertEqual(memory["perms"], {})
        memory["perms"] = {LEAD: {"fp": "p2", "since": NOW}}
        s["perms"] = None
        found, memory = poll.evaluate(state, s, memory, CFG, NOW + 900, NOW - 7200)
        self.assertEqual((found, memory["perms"]), ([], {LEAD: {"fp": "p2", "since": NOW}}),
                         "permit ls failing reports nothing and forgets nothing")

    def test_merger_permission_and_error_are_reported_at_once(self):
        """R8: the orchestrator doesn't listen to the merger's turns, so no grace."""
        s = snap({MERGER: agent("running", ago=5)}, perms={MERGER: [("p1", "Bash"), ("p2", "Bash")]})
        found, _ = poll.evaluate(wave(), s, {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), ["merger (3e7ge700): needs permission: Bash (pending 0m)"])
        self.assertEqual(found[0]["fp"], "p1,p2")
        found, _ = poll.evaluate(wave(), snap({MERGER: agent("error", ago=5)}), {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), ["merger (3e7ge700): errored at 11:59Z"])

    def test_merger_missing_or_archived(self):
        found, _ = poll.evaluate(wave(), snap({}), {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), ["merger (3e7ge700): not found in Paseo"])
        found, _ = poll.evaluate(wave(), snap({MERGER: agent("error", archived=True)}), {}, CFG, NOW, NOW)
        self.assertEqual(found, [])

    def test_merger_running_without_updates_is_a_possible_stall(self):
        found, _ = poll.evaluate(wave(), snap({MERGER: agent("running", ago=1300)}), {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), ["merger (3e7ge700): possible stall: running, no Paseo update for 21m"])
        found, _ = poll.evaluate(wave(), snap({MERGER: agent("running", ago=1100)}), {}, CFG, NOW, NOW)
        self.assertEqual(found, [])

    def test_idle_merger_is_a_stall_only_when_nothing_will_wake_it(self):
        idle = {MERGER: agent("idle", ago=1300)}
        found, _ = poll.evaluate(wave(), snap(idle), {}, CFG, NOW, NOW)
        self.assertIn("no lane in flight and no ci_wait watch", found[0]["text"])
        self.assertEqual(poll.evaluate(wave(), snap(idle, ci=[ci_watch("running")]), {}, CFG, NOW, NOW)[0], [])
        busy = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        found, _ = poll.evaluate(busy, snap(dict(idle, **{LEAD: agent("running")})), {}, CFG, NOW, NOW)
        self.assertEqual(found, [], "the merger waits for hand-offs while a lane is in flight")
        self.assertEqual(poll.evaluate(wave(), snap({MERGER: agent("idle", ago=60)}), {}, CFG, NOW, NOW)[0], [])

    def test_lanes_not_in_flight_are_ignored_and_pruned(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        _, memory = poll.evaluate(state, snap({LEAD: agent("running"), MERGER: agent("running")}),
                                  {}, CFG, NOW, NOW)
        self.assertIn("12", memory["activity"])
        for status in ("parked", "handed-off"):
            state["lanes"]["12"]["status"] = status
            found, after = poll.evaluate(state, snap({LEAD: agent(ago=5000), MERGER: agent("running")}),
                                         memory, CFG, NOW, NOW - 9000)
            self.assertEqual(found, [])
            self.assertEqual((after["lanes"], after["activity"]), ({}, {}))
        state["lanes"]["13"] = "junk"
        self.assertEqual(poll.in_flight(state), {})
        self.assertEqual(poll.in_flight({"lanes": []}), {})

    def test_wave_without_a_merger_still_checks_lanes(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])}, merger="")
        found, _ = poll.evaluate(state, snap({LEAD: agent(ago=600)}), {}, CFG, NOW, NOW - 7200)
        self.assertEqual([f["key"] for f in found], [f"agent:{LEAD}"])

    def test_current_agents_fallbacks(self):
        members = lane(agents=[("scoper", 0, "s"), ("lead", 1, "a"), ("lead", 2, "b")])
        self.assertEqual([a["agentId"] for a in poll.current_agents(members)], ["b"], "no lane round: highest")
        self.assertEqual([a["agentId"] for a in poll.current_agents(dict(members, round=1))], ["a"])
        scoping = dict(members, status="scoping", round=2)
        self.assertEqual([a["agentId"] for a in poll.current_agents(scoping)], ["s", "b"])
        unnumbered = {"agents": [{"agentId": "x"}, "y"]}
        self.assertEqual([a["agentId"] for a in poll.current_agents(unnumbered)], ["x", "y"], "no rounds: all")

    def test_missing_earlier_round_agent_is_not_reported(self):
        state = wave({"12": dict(lane(agents=[("lead", 1, OLD_LEAD), ("lead", 2, LEAD)]), round=2)})
        found, _ = poll.evaluate(state, snap({LEAD: agent("running"), MERGER: agent("running")}), {}, CFG, NOW, NOW)
        self.assertEqual(found, [])

    def test_merged_wave_silences_the_idle_merger_and_ends_the_watch(self):
        """Review finding 4: after the wave merges, the merger idles until Aaron merges the wave PR."""
        state = dict(wave({"12": lane("handed-off")}), waveMerged=True)
        idle = {MERGER: agent("idle", ago=5000)}
        self.assertEqual(poll.evaluate(state, snap(idle), {}, CFG, NOW, NOW)[0], [])
        self.assertTrue(poll.nothing_to_watch(state, idle))
        state["lanes"]["13"] = lane("building")
        self.assertFalse(poll.nothing_to_watch(state, idle), "a lane back in flight keeps it going")
        self.assertFalse(poll.nothing_to_watch(dict(wave(), waveMerged="yes"), idle), "only true counts")

    def test_dead_or_undelivered_ci_wait_watch_is_reported_with_pr_and_sha(self):
        """Nothing supervises ci_wait's watcher: if it dies or can't deliver, the merger sleeps forever."""
        sha = "b" * 40
        watches = [ci_watch("dead", pr=12, sha=sha, wid="w1"), ci_watch("done", "red", False, pr=13, wid="w2"),
                   ci_watch("done", "green", True, pr=14, wid="w3"), ci_watch("running", pr=15, wid="w4")]
        found, _ = poll.evaluate(wave({"9": lane()}), snap({MERGER: agent("idle", ago=60)}, ci=watches),
                                 {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), [
            f"ci_wait PR #12 {sha} (dead): its watcher died before CI ended, so nothing will wake the "
            "merger (3e7ge700) for it",
            f"ci_wait PR #13 {'a' * 40} (done): CI ended but the wake never reached the merger (3e7ge700): "
            f"ci_wait: o/r PR #13 {'a' * 40}: red"])
        self.assertEqual([(f["key"], f["fp"]) for f in found], [("ciwait:w1", "dead"), ("ciwait:w2", "undelivered")])

    def test_ci_wait_watch_replaced_by_a_newer_one_is_not_reported(self):
        watches = [ci_watch("dead", wid="old", created="2026-12-16T10:00:00Z"),
                   ci_watch("running", wid="new", created="2026-12-16T11:00:00Z"),
                   dict(ci_watch("dead", pr=13, wid="undated"), createdAt=None)]
        watches[2].pop("createdAt")
        found, _ = poll.evaluate(wave(), snap({MERGER: agent("running")}, ci=watches), {}, CFG, NOW, NOW)
        self.assertEqual([f["key"] for f in found], ["ciwait:undated"])

    def test_an_agent_waiting_for_a_test_run_is_not_idle(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        memory = {"lanes": {"12": {"fp": poll.digest(state["lanes"]["12"]), "changedAt": NOW - 3600}}}
        live = {LEAD: agent(ago=400), MERGER: agent("running")}
        found, _ = poll.evaluate(state, snap(live, runs=[run_row(LEAD, "pending")]), memory, CFG, NOW, NOW - 7200)
        self.assertEqual(found, [])
        # Someone else's run doesn't count, nor a run that already woke it, nor unreadable runs.
        for runs in ([run_row(REVIEWER, "pending")], [run_row(LEAD, "delivered")], None):
            found, _ = poll.evaluate(state, dict(snap(live), testRuns=runs), memory, CFG, NOW, NOW - 7200)
            self.assertEqual([f["key"] for f in found], [f"agent:{LEAD}"], runs)
        # An error is still an error.
        errored = dict(live, **{LEAD: agent("error", ago=30)})
        found, _ = poll.evaluate(state, snap(errored, runs=[run_row(LEAD, "pending")]), memory, CFG, NOW, NOW - 7200)
        self.assertEqual([f["key"] for f in found], [f"agent:{LEAD}"])

    def test_a_failed_wake_is_reported_with_its_result_line(self):
        state = wave({"12": lane(agents=[("lead", 0, OLD_LEAD), ("lead", 1, LEAD)])})
        live = {LEAD: agent("running", ago=30), OLD_LEAD: agent(ago=30), MERGER: agent("running")}
        runs = [run_row(LEAD, "failed"), run_row(OLD_LEAD, "failed", rid="12-slow-20261216T100000Z-000000")]
        found, _ = poll.evaluate(state, snap(live, runs=runs), {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), [
            "#12 lead r1 (1ead0000): its slow test run 12-slow-20261216T110000Z-abcdef ended passed, but the "
            "wake never reached it (gave up after 15 attempts: paseo send: refused); result line: run_tests.py: "
            "lane 12 slow gate passed (exit 0; 1m 0s). Result: python3 x status --id 12-slow-20261216T110000Z-abcdef"])
        self.assertEqual(found[0]["key"], "tests:12-slow-20261216T110000Z-abcdef")
        # A newer run since means the agent moved on.
        newer = runs + [run_row(LEAD, "delivered", rid="12-fast-20261216T113000Z-ffffff", created=NOW - 60)]
        self.assertEqual(poll.evaluate(state, snap(live, runs=newer), {}, CFG, NOW, NOW)[0], [])
        bare = [dict(run_row(LEAD, "failed"), message=None)]
        self.assertIn("result line: none recorded", texts(poll.evaluate(state, snap(live, runs=bare), {}, CFG, NOW, NOW)[0])[0])

    def test_a_run_with_no_result_after_test_run_max_is_reported(self):
        """Reviewer: a pending wake mutes idle and stall reports, so a wedged run must speak for itself."""
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        live = {LEAD: agent(ago=9000), MERGER: agent("running")}
        queued = dict(run_row(LEAD, "pending", status="queued"), elapsedSeconds=7200,
                      queuedBehind="3-slow-20261216T000000Z-abcdef")
        found, _ = poll.evaluate(state, snap(live, runs=[queued]), {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), ["#12 lead r1 (1ead0000): its slow test run 12-slow-20261216T110000Z-abcdef "
                                        "has been queued for 2h00m with no result, queued behind "
                                        "3-slow-20261216T000000Z-abcdef"])
        for run in (dict(queued, elapsedSeconds=7199), dict(queued, status="passed")):
            self.assertEqual(poll.evaluate(state, snap(live, runs=[run]), {}, CFG, NOW, NOW)[0], [])
        running = dict(queued, status="running")
        del running["queuedBehind"]
        self.assertTrue(texts(poll.evaluate(state, snap(live, runs=[running]), {}, CFG, NOW, NOW)[0])[0]
                        .endswith("has been running for 2h00m with no result"))

    def test_merger_waiting_for_a_test_run_is_not_a_stall_and_its_failed_wake_is_reported(self):
        idle = {MERGER: agent("idle", ago=1300)}
        self.assertEqual(poll.evaluate(wave(), snap(idle, runs=[run_row(MERGER, "pending")]), {}, CFG, NOW, NOW)[0], [])
        found, _ = poll.evaluate(wave(), snap(idle, runs=[run_row(MERGER, "failed")]), {}, CFG, NOW, NOW)
        self.assertEqual([f["key"] for f in found], ["tests:12-slow-20261216T110000Z-abcdef", "stall:merger"])
        self.assertIn("no ci_wait watch or test run to wake it", found[1]["text"])

    def test_idle_merger_stall_counts_only_live_ci_wait_watches(self):
        idle = {MERGER: agent("idle", ago=1300)}
        for watches in ([ci_watch("starting")], [ci_watch("waking", "green", False)]):
            self.assertEqual(poll.evaluate(wave(), snap(idle, ci=watches), {}, CFG, NOW, NOW)[0], [])
        found, _ = poll.evaluate(wave(), snap(idle, ci=[ci_watch("done", "green", True)]), {}, CFG, NOW, NOW)
        self.assertEqual([f["key"] for f in found], ["stall:merger"])
        unreadable = dict(snap(idle), ciWatches=None)
        found, _ = poll.evaluate(wave(), unreadable, {}, CFG, NOW, NOW)
        self.assertEqual([f["key"] for f in found], ["stall:merger"], "ci_wait unreadable: no live watch")

    def test_merge_reviewer_errors_or_finishes_while_the_merger_waits(self):
        """Review finding 6: a merge reviewer whose notice to the merger dropped leaves the merger idle."""
        child = agent("error", ago=400, parent=MERGER, role="merge-reviewer")
        found, _ = poll.evaluate(wave(), snap({MERGER: agent("idle", ago=900), REVIEWER: child}), {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), ["merger's merge-reviewer (7e71e700): errored since 11:53Z (6m)"])
        # Issue #5's case for the merger's agents: it errored while the merger was still running.
        found, _ = poll.evaluate(wave(), snap({MERGER: agent("idle", ago=100), REVIEWER: child}), {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), ["merger's merge-reviewer (7e71e700): errored since 11:53Z (6m)"])
        child = agent("idle", ago=400, parent=MERGER)
        found, _ = poll.evaluate(wave(), snap({MERGER: agent("idle", ago=900), REVIEWER: child}), {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), ["merger's agent (7e71e700): idle since 11:53Z (6m), "
                                        "and the merger hasn't run since"])

    def test_merge_reviewer_handled_by_the_merger_or_too_recent_is_quiet(self):
        child = agent("idle", ago=400, parent=MERGER)
        for merger, kid in ((agent("idle", ago=100), child), (agent("running", ago=10), child),
                            (agent("idle", ago=900), agent("idle", ago=100, parent=MERGER)),
                            (agent("idle", ago=900), agent("error", ago=400, parent=MERGER, archived=True)),
                            (agent("idle", ago=900), agent("idle", ago=400, parent=LEAD))):
            found, _ = poll.evaluate(wave(), snap({MERGER: merger, REVIEWER: kid}), {}, CFG, NOW, NOW)
            self.assertEqual(found, [], (merger, kid))

    def test_merge_reviewer_stall_and_permission(self):
        kid = agent("running", ago=1300, parent=MERGER, role="merge-reviewer")
        s = snap({MERGER: agent("idle", ago=60), REVIEWER: kid}, perms={REVIEWER: [("p9", "Bash")]})
        found, _ = poll.evaluate(wave({"12": lane()}), s, {}, CFG, NOW, NOW)
        self.assertEqual(texts(found), ["merger's merge-reviewer (7e71e700): needs permission: Bash (pending 0m)",
                                        "merger's merge-reviewer (7e71e700): possible stall: running, "
                                        "no Paseo update for 21m"])

    def test_unknown_agents_skip_agent_checks(self):
        state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        found, memory = poll.evaluate(state, snap(None, usage=[]), {}, CFG, NOW, NOW)
        self.assertEqual(found, [])
        self.assertNotIn("12", memory["activity"], "no stall clock without agent data")


class EvaluateStall(TempDir):
    def setUp(self):
        super().setUp()
        self.repo = make_repo(self.path("wt"))
        self.state = wave({"12": lane(agents=[("lead", 1, LEAD)], worktree=self.repo)})
        self.agents = {LEAD: agent("running", ago=60)}

    def run_at(self, now, memory):
        self.agents[MERGER] = agent("running", ago=NOW - now + 10)
        s = snap(self.agents, git={"12": poll.git_state(self.repo)})
        return poll.evaluate(self.state, s, memory, CFG, now, NOW - 9000)

    def test_no_change_for_stall_after_is_a_possible_stall_with_facts(self):
        found, memory = self.run_at(NOW, {})
        self.assertEqual(found, [])
        found, memory = self.run_at(NOW + 1199, memory)
        self.assertEqual(found, [])
        found, memory = self.run_at(NOW + 1200, memory)
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0]["text"], r"^#12 \(building\): possible stall, nothing changed for 20m: #12 lead r1 "
                                           r"\(1ead0000\) running, updated 21m ago; head [0-9a-f]{7}, 0 uncommitted$")

    def test_git_change_restarts_the_stall_clock(self):
        _, memory = self.run_at(NOW, {})
        with open(os.path.join(self.repo, "new.txt"), "w") as fh:
            fh.write("x")
        found, memory = self.run_at(NOW + 1300, memory)
        self.assertEqual(found, [])
        self.assertEqual(memory["activity"]["12"]["since"], NOW + 1300)

    def test_agent_update_restarts_the_stall_clock(self):
        _, memory = self.run_at(NOW, {})
        self.agents[LEAD]["updatedAt"] = NOW + 600
        found, _ = self.run_at(NOW + 1300, memory)
        self.assertEqual(found, [])

    def test_stall_lists_each_current_agents_status(self):
        """Review finding 1: an errored reviewer must be named, not hidden behind 'no agent running'."""
        self.state["lanes"]["12"]["agents"] += [{"role": "reviewer", "round": 1, "agentId": REVIEWER},
                                                {"role": "lead", "round": 0, "agentId": OLD_LEAD}]
        self.agents[LEAD] = {"status": "idle", "updatedAt": NOW - 9500, "archived": False}
        self.agents[REVIEWER] = {"status": "error", "updatedAt": NOW - 9400, "archived": False}
        self.agents[OLD_LEAD] = {"status": "idle", "updatedAt": NOW - 9800, "archived": False}
        _, memory = self.run_at(NOW, {})
        found, _ = self.run_at(NOW + 1200, memory)
        self.assertEqual(found[0]["key"], f"agent:{REVIEWER}", "the error itself is reported too (issue #5)")
        self.assertEqual(texts(found[1:]), [f"#12 (building): possible stall, nothing changed for 20m: #12 lead r1 "
                                        f"(1ead0000) idle, updated 2h58m ago; #12 reviewer r1 (7e71e700) error, "
                                        f"updated 2h56m ago; {poll.git_facts(poll.git_state(self.repo))}"])

    def test_no_stall_while_a_current_agent_waits_for_a_test_run(self):
        """A slow suite can run for over an hour with nothing else changing."""
        self.agents[LEAD] = agent("idle", ago=9000)
        _, memory = self.run_at(NOW, {})
        s = snap(self.agents, git={"12": poll.git_state(self.repo)}, runs=[run_row(LEAD, "pending")])
        found, _ = poll.evaluate(self.state, s, memory, CFG, NOW + 1200, NOW - 9000)
        self.assertEqual([f for f in found if f["key"] == "stall:12"], [])

    def test_stall_with_no_current_agent(self):
        self.state["lanes"]["12"]["agents"] = []
        _, memory = self.run_at(NOW, {})
        found, _ = self.run_at(NOW + 1200, memory)
        self.assertIn("nothing changed for 20m: no current agent;", found[0]["text"])


class EvaluateUsage(unittest.TestCase):
    def reading(self, pct, at_, resets=NOW + 7200, key="claude:b|five_hour"):
        return {"key": key, "label": "Claude Session", "pct": pct, "resetsAt": resets, "at": at_}

    def run_seq(self, seq, cfg=CFG):
        memory = {"usage": {}}
        found = []
        for now, reading in seq:
            found = poll.usage_findings([reading], memory, cfg, now)
        return found, memory

    def test_over_threshold(self):
        found, _ = self.run_seq([(NOW, self.reading(92, NOW))])
        self.assertEqual(texts(found), ["usage Claude Session: 92% (threshold 90%), resets 14:00Z"])
        self.assertEqual(found[0]["fp"], f"over@{NOW + 7200}")

    def test_far_reset_shows_the_date(self):
        found, _ = self.run_seq([(NOW, self.reading(95, NOW, resets=NOW + 4 * 86400))])
        self.assertIn("resets 12-20 12:00Z", found[0]["text"])

    def test_projected_crossing_within_lookahead(self):
        # 1.8 points a minute from 60%: 90% at NOW+1000s (12:16:40).
        seq = [(NOW, self.reading(60, NOW)), (NOW + 300, self.reading(69, NOW + 300))]
        found, _ = self.run_seq(seq)
        self.assertEqual(found, [], "crossing 11m40s after this pass is beyond the 10m lookahead")
        seq.append((NOW + 600, self.reading(78, NOW + 600)))
        found, _ = self.run_seq(seq)
        self.assertEqual(texts(found), ["usage Claude Session: 78%, rising ~18 points per 10m, projected to "
                                        "cross 90% around 12:16Z; resets 14:00Z"])
        self.assertEqual(found[0]["fp"], f"projected@{NOW + 7200}")

    def test_lookahead_is_at_least_one_interval(self):
        seq = [(NOW, self.reading(60, NOW)), (NOW + 300, self.reading(69, NOW + 300))]
        found, _ = self.run_seq(seq, dict(CFG, interval=1200))
        self.assertEqual(len(found), 1)

    def test_no_projection_when_the_window_resets_first(self):
        # Crossing at NOW+450, but the window resets at NOW+400.
        seq = [(NOW, self.reading(60, NOW, resets=NOW + 400)), (NOW + 300, self.reading(80, NOW + 300, resets=NOW + 400))]
        self.assertEqual(self.run_seq(seq)[0], [])
        unknown = [(NOW, self.reading(60, NOW, resets=None)), (NOW + 300, self.reading(80, NOW + 300, resets=None))]
        found = self.run_seq(unknown)[0]
        self.assertIn("reset time unknown", found[0]["text"])

    def test_flat_short_span_and_repeated_readings_project_nothing(self):
        self.assertEqual(self.run_seq([(NOW, self.reading(80, NOW)), (NOW + 600, self.reading(80, NOW + 600))])[0], [])
        self.assertEqual(self.run_seq([(NOW, self.reading(60, NOW)), (NOW + 30, self.reading(85, NOW + 30))])[0], [])
        found, memory = self.run_seq([(NOW, self.reading(60, NOW)), (NOW + 120, self.reading(60, NOW))])
        self.assertEqual(len(memory["usage"]["claude:b|five_hour"]), 1, "same fetchedAt isn't a new reading")

    def test_new_window_and_old_readings_drop_out_of_history(self):
        seq = [(NOW, self.reading(85, NOW)), (NOW + 300, self.reading(2, NOW + 300, resets=NOW + 20000))]
        found, memory = self.run_seq(seq)
        self.assertEqual(found, [])
        self.assertEqual(len(memory["usage"]["claude:b|five_hour"]), 1)
        seq = [(NOW, self.reading(10, NOW)), (NOW + 2000, self.reading(20, NOW + 2000))]
        _, memory = self.run_seq(seq)
        self.assertEqual([h[1] for h in memory["usage"]["claude:b|five_hour"]], [20])

    def test_missing_fetched_at_uses_now(self):
        found, memory = self.run_seq([(NOW, self.reading(95, None))])
        self.assertEqual(memory["usage"]["claude:b|five_hour"][0][0], NOW)
        self.assertEqual(len(found), 1)

    def test_evaluate_includes_usage_only_when_read(self):
        s = snap({MERGER: agent("running")}, usage=[self.reading(95, NOW)])
        self.assertEqual(len(poll.evaluate(wave(), s, {}, CFG, NOW, NOW)[0]), 1)
        s["usage"] = None
        self.assertEqual(poll.evaluate(wave(), s, {}, CFG, NOW, NOW)[0], [])


class Formatting(unittest.TestCase):
    def test_human_and_compose(self):
        self.assertEqual([poll.human(s) for s in (-5, 59, 61, 3600, 3725)], ["0m", "0m", "1m", "1h00m", "1h02m"])
        one = poll.compose({"wave": "w1"}, [{"text": "a"}])
        self.assertEqual(one, "poll.py: 1 new finding (wave w1). Facts only; an agent's own message may already have "
                              "covered some.\n- a")
        self.assertTrue(poll.compose({}, [{"text": "a"}, {"text": "b"}]).startswith("poll.py: 2 new findings (wave ?)"))

    def test_parse_iso(self):
        self.assertIsNone(poll.parse_iso("garbage"))
        self.assertEqual(poll.parse_iso("2026-12-16T12:00:00Z"), NOW)


# ---------------------------------------------------------------- one pass

class Pass(TempDir):
    def setUp(self):
        super().setUp()
        self.setup = self.path("setup.json")
        self.state_path = self.path("wave-state.json")
        with open(self.setup, "w") as fh:
            json.dump({}, fh)
        self.state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        self.write_state()
        os.utime(self.state_path, (NOW - 7200, NOW - 7200))
        self.fake = FakePaseo([ls_row(ORCH, "running", 5), ls_row(MERGER, "running", 5),
                               ls_row(LEAD, "idle", 600)])
        self.rec = {"orchestrator": ORCH, "statePath": self.state_path, "setupPath": self.setup,
                    "config": dict(CFG), "memory": {}, "startedAt": NOW - 60,
                    "usageLog": self.path("u.jsonl"), "log": self.path("l.log")}
        self.lines = []

    def write_state(self, **changes):
        self.state.update(changes)
        with open(self.state_path, "w") as fh:
            json.dump(self.state, fh)

    def run_pass(self, now=NOW, send=True):
        return poll.one_pass(self.rec, self.fake, now, self.lines.append, send=send)

    def test_finding_is_sent_once_with_queue_behavior(self):
        reason, message = self.run_pass()
        self.assertIsNone(reason)
        self.assertIn("#12 lead r1 (1ead0000): idle since", message)
        self.assertEqual(len(self.fake.sent), 1)
        self.assertEqual(self.fake.sent[0][:6], ["paseo", "send", ORCH, "--behavior", "queue", "--no-wait"])
        self.assertEqual(self.fake.sent[0][6:], ["--prompt", message])
        self.assertEqual(self.run_pass(NOW + 120), (None, None))
        self.assertEqual(len(self.fake.sent), 1, "same finding never sent twice")
        self.assertEqual(self.rec["lastSentAt"], NOW)

    def test_unprompted_turns_cost_one_message_per_lane_change(self):
        """Review finding 2: Aaron chatting with the lead, or the merger asking it something, ends more
        turns than the orchestrator started. Each status is reported once between lane changes."""
        self.run_pass()
        self.assertEqual(len(self.fake.sent), 1)
        self.fake.set(LEAD, status="running", ago=0)
        self.run_pass(NOW + 120)
        self.fake.set(LEAD, status="idle", ago=-200)
        self.run_pass(NOW + 600)
        self.assertEqual(len(self.fake.sent), 1, "idle again, same lane epoch: not resent")
        self.fake.set(LEAD, status="error", ago=-250)
        self.run_pass(NOW + 700)
        self.assertEqual(len(self.fake.sent), 2, "a new status is news")
        self.state["lanes"]["12"]["status"] = "in-review"
        self.write_state()
        os.utime(self.state_path, (NOW + 800, NOW + 800))
        self.fake.set(LEAD, status="idle", ago=-900)
        self.run_pass(NOW + 1300)
        self.assertEqual(len(self.fake.sent), 3, "after a lane change it's a new epoch")

    def test_earlier_rounds_and_the_scoper_after_scoping_are_not_reported(self):
        """Review finding 2: the scoper answering a lead's question, or an earlier round's lead answering
        the merger, isn't a finish the orchestrator is waiting for."""
        scoper, old = "5c0be700-0000-4000-8000-000000000006", OLD_LEAD
        self.state["lanes"]["12"] = dict(lane(agents=[("scoper", 0, scoper), ("lead", 1, old), ("lead", 2, LEAD)]),
                                         round=2)
        self.write_state()
        os.utime(self.state_path, (NOW - 7200, NOW - 7200))
        self.fake.set(LEAD, status="running", ago=5)
        self.fake.set(scoper, status="idle", ago=600)
        self.fake.set(old, status="idle", ago=600)
        self.assertEqual(self.run_pass(), (None, None))
        self.assertEqual(self.fake.sent, [])

    def test_batches_everything_from_one_pass_into_one_message(self):
        self.fake.usage[1]["report"]["windows"][0]["usedPct"] = 95
        self.fake.perms[MERGER] = [("p1", "Bash")]
        _, message = self.run_pass()
        self.assertEqual(len(self.fake.sent), 1)
        self.assertTrue(message.startswith("poll.py: 3 new findings"))

    def test_failed_send_is_retried_next_pass(self):
        self.fake.fail["send"] = (1, "boom")
        reason, _ = self.run_pass()
        self.assertIsNone(reason)
        self.assertEqual(self.rec["memory"]["reported"], {})
        self.assertTrue(any("send failed" in line for line in self.lines))
        del self.fake.fail["send"]
        self.run_pass(NOW + 120)
        self.assertEqual(len(self.fake.sent), 1)

    def test_once_mode_never_sends(self):
        reason, message = self.run_pass(send=False)
        self.assertIsNone(reason)
        self.assertIn("idle since", message)
        self.assertEqual(self.fake.sent, [])
        self.assertFalse(os.path.exists(self.rec["usageLog"]))

    def test_nothing_new_sends_nothing(self):
        self.fake.set(LEAD, status="running", ago=5)
        self.assertEqual(self.run_pass(), (None, None))
        self.assertEqual(self.fake.sent, [])

    # --- safety (R1: a revived orchestrator overwrote the state file)

    def test_owner_changed_stops_without_sending(self):
        self.write_state(owner="someone-else")
        reason, message = self.run_pass()
        self.assertIn("state owner is now 'someone-else'", reason)
        self.assertEqual(self.fake.sent, [])

    def test_archived_orchestrator_stops_without_sending(self):
        self.fake.set(ORCH, status="idle", archived=True)
        reason, _ = self.run_pass()
        self.assertIn("is archived", reason)
        self.assertEqual(self.fake.sent, [])

    def test_orchestrator_missing_from_paseo_stops(self):
        del self.fake.rows[ORCH]
        reason, _ = self.run_pass()
        self.assertIn("not found in Paseo", reason)

    def test_owner_change_between_check_and_send_stops_without_sending(self):
        self.fake.on_inspect = lambda agent_id: None
        original = self.fake.__call__

        def handoff_during_pass(argv, **kw):
            if argv[:2] == ["paseo", "usage"]:
                self.write_state(owner="new-orchestrator")
            return original(argv, **kw)
        reason, _ = poll.one_pass(self.rec, handoff_during_pass, NOW, self.lines.append)
        self.assertIn("new-orchestrator", reason)
        self.assertEqual(self.fake.sent, [])
        self.assertEqual(self.rec["memory"]["reported"], {})

    def test_archived_right_before_send_stops_without_sending(self):
        def archive_on_inspect(agent_id):
            if agent_id == ORCH:
                self.fake.rows[ORCH]["archivedAt"] = at(0)
        self.fake.on_inspect = archive_on_inspect
        reason, _ = self.run_pass()
        self.assertIn("is archived", reason)
        self.assertEqual(self.fake.sent, [])

    def test_deleted_right_before_send_stops(self):
        self.fake.on_inspect = lambda agent_id: self.fake.rows.pop(ORCH, None)
        reason, _ = self.run_pass()
        self.assertIn("not found in Paseo", reason)
        self.assertEqual(self.fake.sent, [])

    def test_state_gone_right_before_send_stops(self):
        self.fake.on_inspect = lambda agent_id: None
        original = self.fake.__call__

        def remove_state(argv, **kw):
            if argv[:2] == ["paseo", "usage"]:
                os.remove(self.state_path)
            return original(argv, **kw)
        reason, _ = poll.one_pass(self.rec, remove_state, NOW, self.lines.append)
        self.assertEqual(reason, "state file is gone")
        self.assertEqual(self.fake.sent, [])

    def test_state_unreadable_right_before_send_skips_the_send(self):
        original = self.fake.__call__

        def corrupt_state(argv, **kw):
            if argv[:2] == ["paseo", "usage"]:
                with open(self.state_path, "w") as fh:
                    fh.write("{half")
            return original(argv, **kw)
        reason, _ = poll.one_pass(self.rec, corrupt_state, NOW, self.lines.append)
        self.assertIsNone(reason)
        self.assertEqual(self.fake.sent, [])
        self.assertTrue(any("not sending: unreadable state file" in line for line in self.lines))

    def test_orchestrator_check_failing_skips_the_send_but_keeps_watching(self):
        def inspect_fails(agent_id):
            if agent_id == ORCH:
                self.fake.fail["inspect"] = (1, "daemon restarting")
        self.fake.on_inspect = inspect_fails
        reason, _ = self.run_pass()
        self.assertIsNone(reason)
        self.assertEqual(self.fake.sent, [])
        self.assertTrue(any("can't check the orchestrator" in line for line in self.lines))

    def test_state_file_gone_stops(self):
        os.remove(self.state_path)
        self.assertEqual(self.run_pass(), ("state file is gone", None))

    def test_unreadable_state_skips_the_pass(self):
        with open(self.state_path, "w") as fh:
            fh.write("{half")
        self.assertEqual(self.run_pass(), (None, None))
        with open(self.state_path, "w") as fh:
            fh.write("[]")
        self.assertEqual(self.run_pass(), (None, None))
        self.assertEqual(len(self.lines), 2)

    def test_nothing_left_to_watch_stops(self):
        self.write_state(lanes={"12": lane("handed-off", agents=[("lead", 1, LEAD)])})
        self.assertEqual(self.run_pass(), (None, None), "an unarchived merger is still watched")
        self.fake.set(MERGER, status="idle", archived=True)
        reason, _ = self.run_pass()
        self.assertIn("nothing left to watch", reason)
        self.write_state(mergerId="")
        self.assertIn("nothing left to watch", self.run_pass()[0])

    def test_nothing_to_watch_needs_agent_data_to_judge_the_merger(self):
        self.assertFalse(poll.nothing_to_watch(wave(), None))
        self.assertFalse(poll.nothing_to_watch(wave(), {}))

    def test_paseo_ls_failure_keeps_watching_and_logs(self):
        self.fake.fail["ls"] = (1, "daemon down")
        self.fake.usage[1]["report"]["windows"][0]["usedPct"] = 95
        reason, message = self.run_pass()
        self.assertIsNone(reason)
        self.assertIn("usage Claude Session: 95%", message)
        self.assertTrue(any("check failed: paseo ls" in line for line in self.lines))

    def test_ci_wait_finding_is_sent_once_and_its_failures_logged(self):
        self.fake.set(LEAD, status="running", ago=5)
        self.fake.ci = [ci_watch("dead")]
        _, message = self.run_pass()
        self.assertIn("ci_wait PR #12", message)
        self.assertIn(["ci_wait", "status", "--setup", self.setup], self.fake.calls)
        self.assertEqual(self.run_pass(NOW + 120), (None, None))
        self.fake.fail["ci_wait"] = (2, "boom")
        self.assertEqual(self.run_pass(NOW + 240), (None, None))
        self.assertTrue(any("check failed: ci_wait status: exit 2: boom" in line for line in self.lines))

    def test_run_tests_failures_are_logged(self):
        self.fake.set(LEAD, status="running", ago=5)
        self.fake.fail["run_tests"] = (2, "boom")
        self.assertEqual(self.run_pass(), (None, None))
        self.assertIn(["run_tests", "status", "--setup", self.setup], self.fake.calls)
        # Read before the agents (reviewer: a wake landing between the reads faked an idle agent).
        calls = [c[:2] for c in self.fake.calls]
        self.assertLess(calls.index(["run_tests", "status"]), calls.index(["paseo", "ls"]))
        self.assertTrue(any("check failed: run_tests status: exit 2: boom" in line for line in self.lines))

    def test_usage_and_permit_failures_are_logged(self):
        self.fake.set(LEAD, status="running", ago=5)
        self.fake.fail["usage"] = (1, "nope")
        self.fake.fail["permit"] = (1, "nope")
        self.assertEqual(self.run_pass(), (None, None))
        self.assertEqual(len([line for line in self.lines if line.startswith("check failed")]), 2)

    def test_max_lifetime_sends_one_note_and_stops(self):
        reason, message = self.run_pass(NOW - 60 + CFG["max_lifetime"])
        self.assertEqual(reason, "maximum lifetime reached")
        self.assertIn("maximum lifetime (12h00m)", message)
        self.assertEqual(self.fake.sent[0][-1], message)

    def test_max_lifetime_note_is_retried_before_giving_up(self):
        """Review finding 8: a transient failure mustn't lose the only note that the watcher is gone."""
        self.fake.fail["send"] = (1, "daemon restarting")
        end = NOW - 60 + CFG["max_lifetime"]
        self.assertEqual(self.run_pass(end)[0], None)
        self.assertEqual(self.run_pass(end + 120)[0], None)
        reason, _ = self.run_pass(end + 240)
        self.assertEqual(reason, "maximum lifetime reached; the note wasn't delivered in 3 tries")
        self.rec["lifetimeNoteTries"] = 1
        del self.fake.fail["send"]
        self.assertEqual(self.run_pass(end + 360)[0], "maximum lifetime reached")
        self.assertEqual(len(self.fake.sent), 1)

    def test_max_lifetime_note_obeys_the_safety_checks(self):
        self.fake.on_inspect = lambda agent_id: self.fake.rows[ORCH].update(archivedAt=at(0))
        reason, _ = self.run_pass(NOW + CFG["max_lifetime"])
        self.assertIn("is archived", reason)
        self.assertEqual(self.fake.sent, [])

    def test_usage_readings_are_logged_once_each(self):
        self.run_pass()
        self.run_pass(NOW + 120)
        with open(self.rec["usageLog"]) as fh:
            lines = [json.loads(line) for line in fh]
        self.assertEqual([entry["window"] for entry in lines], ["Claude Session", "Claude Weekly"])
        self.assertEqual(lines[0], {"at": "2026-12-16T11:59:35Z", "window": "Claude Session", "usedPct": 17.0,
                                    "resetsAt": "2026-12-16T14:20:00Z"})
        self.fake.usage[1]["fetchedAt"] = at(-100)
        self.fake.usage[1]["report"]["windows"][1]["resetsAt"] = None
        self.run_pass(NOW + 240)
        with open(self.rec["usageLog"]) as fh:
            self.assertEqual(len(fh.readlines()), 4)
        poll.log_usage(self.rec, [])
        poll.log_usage(self.rec, [{"key": "k", "at": None}])


# ---------------------------------------------------------------- watcher and commands

class Commands(TempDir):
    def setUp(self):
        super().setUp()
        self.setup = self.path("pi", "setup.json")
        os.makedirs(self.path("pi"))
        self.skill = write_models(self.path("skill"))
        self.write_setup({"skillDir": self.skill})
        self.state_path = self.path("pi", "wave-state.json")
        self.state = wave({"12": lane(agents=[("lead", 1, LEAD)])})
        self.write_state()
        self.fake = FakePaseo([ls_row(ORCH, "running", 5), ls_row(MERGER, "running", 5),
                               ls_row(LEAD, "running", 5)])
        self.paths = poll.paths_for(self.setup, self.state_path)

    def write_setup(self, data):
        with open(self.setup, "w") as fh:
            json.dump(data, fh)

    def write_state(self, **changes):
        self.state.update(changes)
        with open(self.state_path, "w") as fh:
            json.dump(self.state, fh)

    def args(self, *argv):
        return poll.build_parser().parse_args(list(argv))

    def call(self, fn, *argv, **kw):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fn(self.args(*argv), **kw)
        return code, out.getvalue(), err.getvalue()

    def start(self, *extra, spawn=None, **kw):
        spawned = []

        def fake_spawn(argv, **skw):
            spawned.append((argv, skw))
            return mock.Mock(pid=4242)
        code, out, err = self.call(poll.cmd_start, "start", "--setup", self.setup, "--orchestrator", ORCH, *extra,
                                   runner=self.fake, spawn=spawn or fake_spawn, **kw)
        return code, out, err, spawned

    def hold_lock_in_child(self):
        """A real process holding the watcher lock, standing in for a live watcher."""
        os.makedirs(self.paths["dir"], exist_ok=True)
        code = textwrap.dedent(f"""
            import fcntl, os, sys, time
            fd = os.open({self.paths['lock']!r}, os.O_CREAT | os.O_RDWR)
            fcntl.flock(fd, fcntl.LOCK_EX)
            print("locked", flush=True)
            time.sleep(60)
        """)
        proc = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.wait)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        self.assertEqual(proc.stdout.readline().strip(), "locked")
        return proc

    # --- config

    def test_config_defaults_setup_then_flags(self):
        cfg = poll.resolve_config(self.args("once", "--setup", self.setup), {"skillDir": self.skill})
        self.assertEqual(cfg, dict(poll.DEFAULTS, usage_sources=["claude", "codex", "opencode-go", "pi"]))
        setup = {"poll": {"interval": 60, "stallAfter": 600, "usageSources": ["codex"]},
                 "skillDir": self.path("nowhere")}  # models.json is read only for the default
        cfg = poll.resolve_config(self.args("once", "--setup", self.setup, "--interval", "30"), setup)
        self.assertEqual((cfg["interval"], cfg["stall_after"], cfg["usage_sources"]), (30, 600, ["codex"]))
        cfg = poll.resolve_config(self.args("once", "--setup", self.setup, "--usage-source", "x",
                                            "--usage-source", "y"), setup)
        self.assertEqual(cfg["usage_sources"], ["x", "y"])

    def test_pi_routes_bill_to_their_route(self):
        self.assertEqual([poll.usage_source(p) for p in ("pi/opencode-go/deepseek-v4.1-flash", "claude/claude-opus-5-5",
                                                         "pi/x", "codex")], ["opencode-go", "claude", "pi", "codex"])

    def test_usage_sources_default_to_every_available_models(self):
        # Helpers run on whatever model their spawner picks, so the package can't say which sources matter.
        cfg = poll.resolve_config(self.args("once", "--setup", self.setup), {"skillDir": self.skill})
        self.assertEqual(cfg["usage_sources"], ["claude", "codex", "opencode-go", "pi"])  # not ember's "zen"
        self.assertEqual(poll.resolve_config(self.args("once", "--setup", self.setup),
                                             {"skillDir": self.skill, "poll": {"usageSources": []}})["usage_sources"],
                         cfg["usage_sources"])
        write_models(self.skill, {"models": {"ember": {"provider": "pi/zen/ember", "available": False}}})
        self.assertEqual(poll.model_sources({"skillDir": self.skill}), [])

    def test_models_file_defaults_to_this_scripts_skill(self):
        with mock.patch.object(poll, "SKILL_DIR", self.skill):
            self.assertEqual(poll.model_sources({}), ["claude", "codex", "opencode-go", "pi"])
        self.assertTrue(all(isinstance(s, str) and s for s in poll.model_sources({})))  # the real models.json

    def test_unreadable_or_malformed_models_file_is_refused(self):
        for data in ("{nope", "[]", "{}", '{"models": []}', '{"models": {"x": "claude"}}', '{"models": {"x": {}}}',
                     '{"models": {"x": {"provider": 5}}}'):
            write_models(self.skill, data)
            with self.assertRaises(poll.Refuse, msg=data) as cm:
                poll.resolve_config(self.args("once", "--setup", self.setup), {"skillDir": self.skill})
            self.assertIn("can't read usage sources from models file", str(cm.exception))
        with self.assertRaises(poll.Refuse):
            poll.model_sources({"skillDir": self.path("nowhere")})
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(poll.main(["once", "--setup", self.setup, "--orchestrator", ORCH]), 2)
        self.assertIn("poll: can't read usage sources from models file", err.getvalue())

    def test_bad_config_is_refused(self):
        for section in ({"interval": 0}, {"stallAfter": "20m"}, {"noticeGrace": True}, {"usageSources": "claude"},
                        {"usageSources": [1]}):
            with self.assertRaises(poll.Refuse, msg=section):
                poll.resolve_config(self.args("once", "--setup", self.setup), {"poll": section})
        self.assertEqual(poll.resolve_config(self.args("once", "--setup", self.setup), {"poll": "x"})["interval"], 120)

    def test_bad_setup_file_is_refused(self):
        with self.assertRaises(poll.Refuse):
            poll.load_setup(self.path("missing.json"))
        with open(self.setup, "w") as fh:
            fh.write("[]")
        with self.assertRaises(poll.Refuse):
            poll.load_setup(self.setup)

    def test_paths_are_per_state_file_next_to_the_setup_file(self):
        self.assertEqual(self.paths["dir"], self.path("pi", "poll"))
        self.assertTrue(os.path.basename(self.paths["record"]).startswith("wave-state-"))
        other = poll.paths_for(self.setup, self.path("pi", "other.json"))
        self.assertNotEqual(other["lock"], self.paths["lock"])
        self.assertEqual(poll.paths_for(self.setup, self.state_path), self.paths)
        self.assertEqual(poll.resolve_paths(self.args("status", "--setup", self.setup)), (self.setup, self.state_path))

    # --- start

    def test_start_spawns_a_detached_watcher_that_inherits_the_lock(self):
        code, out, _err, spawned = self.start("--interval", "30")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), f"poll started: pid=4242 log={self.paths['log']}")
        argv, kw = spawned[0]
        self.assertEqual(argv[2:4], ["_watch", self.paths["record"]])
        self.assertTrue(kw["start_new_session"])
        self.assertEqual(kw["pass_fds"], (int(argv[4]),))
        rec = poll.read_json(self.paths["record"])
        self.assertEqual((rec["orchestrator"], rec["status"], rec["config"]["interval"]), (ORCH, "starting", 30))
        self.assertFalse(poll.lock_held(self.paths["lock"]), "start let go of its copy of the lock")

    def test_start_uses_paseo_agent_id(self):
        with mock.patch.dict(os.environ, {"PASEO_AGENT_ID": ORCH}):
            code, out, err = self.call(poll.cmd_start, "start", "--setup", self.setup, runner=self.fake,
                                       spawn=lambda argv, **kw: mock.Mock(pid=1))
        self.assertEqual(code, 0, err)

    def test_start_refusals(self):
        cases = [
            (["start", "--setup", self.setup], "no orchestrator"),
            (["start", "--setup", self.setup, "--orchestrator", LEAD], "isn't the state's owner"),
            (["start", "--setup", self.setup, "--orchestrator", ORCH, "--state", self.path("none.json")], "not found"),
        ]
        for argv, expect in cases:
            err = io.StringIO()
            with mock.patch.dict(os.environ, {}, clear=False), contextlib.redirect_stderr(err):
                os.environ.pop("PASEO_AGENT_ID", None)
                code = poll.main(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn(expect, err.getvalue())

    def test_start_refuses_an_archived_or_unknown_orchestrator(self):
        self.fake.set(ORCH, archived=True)
        with self.assertRaisesRegex(poll.Refuse, "is archived"):
            self.start()
        del self.fake.rows[ORCH]
        with self.assertRaisesRegex(poll.Refuse, "not found"):
            self.start()
        self.fake.fail["inspect"] = (1, "daemon down")
        with self.assertRaisesRegex(poll.Refuse, "can't check the orchestrator"):
            self.start()

    def test_start_with_a_live_watcher_for_the_same_orchestrator_changes_nothing(self):
        self.start()
        poll.write_json(self.paths["record"], dict(poll.read_json(self.paths["record"]), pid=77))
        fd = poll.try_lock(self.paths["lock"])
        self.addCleanup(os.close, fd)
        code, out, _err, spawned = self.start()
        self.assertEqual((code, spawned), (0, []))
        self.assertEqual(out.strip(), f"poll already running: pid=77 log={self.paths['log']}")

    def test_start_replaces_a_stale_watcher_of_another_orchestrator(self):
        proc = self.hold_lock_in_child()
        poll.write_json(self.paths["record"], {"orchestrator": "old-orch", "pid": proc.pid,
                                                "memory": {"reported": {"x": "1"}}})
        code, out, err, spawned = self.start()
        self.assertEqual(code, 0, err)
        self.assertEqual(proc.wait(5), -signal.SIGTERM)
        self.assertEqual(len(spawned), 1)
        self.assertEqual(poll.read_json(self.paths["record"])["memory"], {}, "memory doesn't carry to a new owner")

    def test_start_gives_up_when_the_stale_watcher_wont_exit(self):
        os.makedirs(self.paths["dir"])
        fd = poll.try_lock(self.paths["lock"])
        self.addCleanup(os.close, fd)
        poll.write_json(self.paths["record"], {"orchestrator": "old-orch", "pid": None})
        clock = iter(range(0, 1000, 5))
        code, _out, err, _ = self.start(clock=lambda: next(clock), sleep=lambda s: None)
        self.assertEqual(code, 8)
        self.assertIn("couldn't stop the stale watcher", err)

    def test_start_loses_a_race_for_the_lock(self):
        proc = self.hold_lock_in_child()
        poll.write_json(self.paths["record"], {"orchestrator": "old-orch", "pid": proc.pid})
        with mock.patch.object(poll, "stop_watcher", return_value=True):
            code, _out, err, _ = self.start()
        self.assertEqual(code, 8)
        self.assertIn("another watcher took the lock", err)

    def test_restart_by_the_same_orchestrator_keeps_memory(self):
        os.makedirs(self.paths["dir"])
        poll.write_json(self.paths["record"], {"orchestrator": ORCH, "memory": {"reported": {"k": "v"}},
                                                "usageLogged": {"a": 1}})
        self.start()
        rec = poll.read_json(self.paths["record"])
        self.assertEqual((rec["memory"], rec["usageLogged"]), ({"reported": {"k": "v"}}, {"a": 1}))

    def test_start_reports_a_spawn_failure(self):
        def broken(argv, **kw):
            raise OSError("fork failed")
        code, _out, err, _ = self.start(spawn=broken)
        self.assertEqual(code, 8)
        self.assertIn("fork failed", err)
        self.assertEqual(poll.read_json(self.paths["record"])["status"], "stopped")
        self.assertFalse(poll.lock_held(self.paths["lock"]))

    def test_start_foreground_runs_the_watcher_in_process(self):
        sleeps = []

        def sleep(seconds):
            sleeps.append(seconds)
            self.write_state(lanes={}, mergerId="")
        code, _out, err, _ = self.start("--foreground", "--interval", "7", sleep=sleep, clock=lambda: NOW)
        self.assertEqual(code, 0)
        self.assertEqual(sleeps, [7])
        self.assertIn("stopped: nothing left to watch", err)
        rec = poll.read_json(self.paths["record"])
        self.assertEqual(rec["status"], "stopped")
        self.assertFalse(poll.lock_held(self.paths["lock"]))

    # --- the watcher loop

    def prepared_record(self):
        self.start()
        return self.paths["record"], poll.try_lock(self.paths["lock"])

    def test_watch_loop_survives_a_crashing_pass_and_stops_on_sigterm(self):
        record, fd = self.prepared_record()
        calls = []

        def sleep(seconds):
            calls.append(seconds)
            if len(calls) == 2:
                os.kill(os.getpid(), signal.SIGTERM)

        def crashing_runner(argv, **kw):
            if argv[:2] == ["paseo", "ls"] and not calls:
                raise RuntimeError("surprise")
            return self.fake(argv, **kw)
        code = poll.run_watch(record, fd, runner=crashing_runner, clock=lambda: NOW, sleep=sleep)
        self.assertEqual(code, 0)
        rec = poll.read_json(record)
        self.assertEqual((rec["status"], rec["stopReason"]), ("stopped", "stopped by SIGTERM"))
        with open(rec["log"]) as fh:
            log = fh.read()
        self.assertIn("pass crashed: RuntimeError: surprise", log)
        self.assertFalse(poll.lock_held(self.paths["lock"]))
        self.assertIs(signal.getsignal(signal.SIGTERM), signal.SIG_DFL)

    def test_sigterm_in_the_middle_of_a_pass_stops_the_watcher(self):
        record, fd = self.prepared_record()

        def interrupted(argv, **kw):
            raise poll.Stopped()
        poll.run_watch(record, fd, runner=interrupted, clock=lambda: NOW, sleep=lambda s: None)
        self.assertEqual(poll.read_json(record)["stopReason"], "stopped by SIGTERM")
        self.assertFalse(poll.lock_held(self.paths["lock"]))

    def test_watch_loop_stops_when_the_owner_changes(self):
        record, fd = self.prepared_record()
        self.write_state(owner="new-orch")
        poll.run_watch(record, fd, runner=self.fake, clock=lambda: NOW, sleep=lambda s: None)
        rec = poll.read_json(record)
        self.assertIn("state owner is now 'new-orch'", rec["stopReason"])
        self.assertEqual(self.fake.sent, [])

    # --- once, status, stop

    def test_once_exit_codes(self):
        argv = ["once", "--setup", self.setup, "--orchestrator", ORCH]
        code, out, _err = self.call(poll.cmd_once, *argv, runner=self.fake, clock=lambda: NOW)
        self.assertEqual((code, out.strip()), (0, "poll: nothing to report"))
        self.fake.perms[MERGER] = [("p", "Bash")]
        code, out, _err = self.call(poll.cmd_once, *argv, runner=self.fake, clock=lambda: NOW)
        self.assertEqual(code, 3)
        self.assertIn("merger (3e7ge700): needs permission: Bash", out)
        self.assertEqual(self.fake.sent, [])
        self.write_state(owner="x")
        code, out, _err = self.call(poll.cmd_once, *argv, runner=self.fake, clock=lambda: NOW)
        self.assertEqual(code, 4)
        self.assertIn("poll: would stop: state owner is now 'x'", out)

    def test_once_defaults_to_the_owner_and_uses_saved_memory(self):
        self.fake.perms[MERGER] = [("p", "Bash")]
        os.makedirs(self.paths["dir"])
        poll.write_json(self.paths["record"], {"orchestrator": ORCH,
                                                "memory": {"reported": {f"perm:{MERGER}": "p"}}})
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PASEO_AGENT_ID", None)
            code, out, _ = self.call(poll.cmd_once, "once", "--setup", self.setup, runner=self.fake,
                                     clock=lambda: NOW)
        self.assertEqual((code, out.strip()), (0, "poll: nothing to report"))
        self.assertEqual(poll.read_json(self.paths["record"])["memory"]["reported"], {f"perm:{MERGER}": "p"})

    def test_once_refuses_a_missing_or_bad_state(self):
        with self.assertRaisesRegex(poll.Refuse, "not found"):
            self.call(poll.cmd_once, "once", "--setup", self.setup, "--state", self.path("x.json"))
        with open(self.state_path, "w") as fh:
            fh.write("{")
        with self.assertRaisesRegex(poll.Refuse, "unreadable"):
            self.call(poll.cmd_once, "once", "--setup", self.setup)

    def test_status(self):
        code, out, _ = self.call(poll.cmd_status, "status", "--setup", self.setup)
        self.assertEqual(json.loads(out), {"running": False, "state": self.state_path})
        self.start()
        poll.write_json(self.paths["record"], dict(poll.read_json(self.paths["record"]), startedAt=NOW,
                                                   lastPassAt=NOW, memory={"reported": {"a": "b"}}))
        fd = poll.try_lock(self.paths["lock"])
        self.addCleanup(os.close, fd)
        code, out, _ = self.call(poll.cmd_status, "status", "--setup", self.setup)
        data = json.loads(out)
        self.assertEqual((code, data["running"], data["reported"], data["startedAt"], data["orchestrator"]),
                         (0, True, 1, "2026-12-16T12:00:00Z", ORCH))
        self.assertNotIn("pid", data)

    def test_stop(self):
        code, out, _ = self.call(poll.cmd_stop, "stop", "--setup", self.setup)
        self.assertEqual((code, out.strip()), (0, "poll not running"))
        proc = self.hold_lock_in_child()
        poll.write_json(self.paths["record"], {"pid": proc.pid})
        code, out, _ = self.call(poll.cmd_stop, "stop", "--setup", self.setup)
        self.assertEqual((code, out.strip()), (0, "poll stopped"))
        self.assertEqual(proc.wait(5), -signal.SIGTERM)

    def test_stop_times_out_and_tolerates_a_bad_record(self):
        os.makedirs(self.paths["dir"])
        with open(self.paths["record"], "w") as fh:
            fh.write("{")
        fd = poll.try_lock(self.paths["lock"])
        self.addCleanup(os.close, fd)
        clock = iter(range(0, 1000, 5))
        code, _out, err = self.call(poll.cmd_stop, "stop", "--setup", self.setup, clock=lambda: next(clock),
                                    sleep=lambda s: None)
        self.assertEqual(code, 5)
        self.assertIn("didn't exit within", err)

    def test_stop_watcher_tolerates_a_vanished_pid(self):
        self.assertTrue(poll.stop_watcher(self.paths, {"pid": 2 ** 22 + 12345}))

    def test_try_lock_reraises_unexpected_errors(self):
        os.makedirs(self.paths["dir"])
        with mock.patch.object(poll.fcntl, "flock", side_effect=OSError(9, "bad fd")):
            with self.assertRaises(OSError):
                poll.try_lock(self.paths["lock"])

    def test_main_turns_refusals_and_os_errors_into_exit_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(poll.main(["once", "--setup", self.path("missing.json")]), 2)
            with mock.patch.object(poll, "cmd_status", side_effect=OSError("disk")):
                self.assertEqual(poll.main(["status", "--setup", self.setup]), 2)
        self.assertIn("poll: disk", err.getvalue())


class DetachedEndToEnd(TempDir):
    """The real detached watcher against a fake `paseo` on PATH: start, status, a wake, stop."""

    def test_start_status_wake_and_stop(self):
        bindir = self.path("bin")
        os.makedirs(bindir)
        sent = self.path("sent.txt")
        rows = [ls_row(ORCH, "running", 5), ls_row(MERGER, "error", 5)]
        with open(self.path("ls.json"), "w") as fh:
            json.dump(rows, fh)
        with open(self.path("inspect.json"), "w") as fh:
            json.dump(dict(INSPECT, Id=ORCH), fh)
        fake = os.path.join(bindir, "paseo")
        with open(fake, "w") as fh:
            fh.write(textwrap.dedent(f"""\
                #!/bin/sh
                case "$1" in
                  ls) cat {self.path('ls.json')} ;;
                  inspect) cat {self.path('inspect.json')} ;;
                  usage) echo '[]' ;;
                  permit) echo '[]' ;;
                  send) printf '%s\\n' "$*" >> {sent} ;;
                esac
            """))
        os.chmod(fake, 0o755)
        os.makedirs(self.path("pi"))
        setup = self.path("pi", "setup.json")
        with open(setup, "w") as fh:
            json.dump({"skillDir": write_models(self.path("skill"))}, fh)
        with open(self.path("pi", "wave-state.json"), "w") as fh:
            json.dump(wave(), fh)
        env = dict(os.environ, PATH=bindir + os.pathsep + os.environ["PATH"], PASEO_AGENT_ID=ORCH)
        script = os.path.join(HERE, "poll.py")

        def run(*argv):
            return subprocess.run([sys.executable, script, *argv, "--setup", setup], env=env,
                                  capture_output=True, text=True, timeout=30)
        started = run("start", "--interval", "1")
        self.addCleanup(run, "stop")
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertTrue(started.stdout.startswith("poll started: pid="))
        again = run("start")
        self.assertTrue(again.stdout.startswith("poll already running"), again.stdout + again.stderr)
        deadline = time.time() + 15
        while not os.path.exists(sent) and time.time() < deadline:
            time.sleep(0.1)
        with open(sent) as fh:
            message = fh.read()
        self.assertIn(f"send {ORCH} --behavior queue --no-wait --prompt poll.py: 1 new finding", message)
        self.assertIn("merger (3e7ge700): errored at", message)
        status = json.loads(run("status").stdout)
        self.assertTrue(status["running"])
        stopped = run("stop")
        self.assertEqual(stopped.stdout.strip(), "poll stopped")
        status = json.loads(run("status").stdout)
        self.assertEqual((status["running"], status["stopReason"]), (False, "stopped by SIGTERM"))


if __name__ == "__main__":
    unittest.main()
