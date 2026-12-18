#!/usr/bin/env python3
"""Tests for sync.py.  Run:  python3 -m unittest -v test_sync.py  (from this dir)

Real git in temp repos: a seed repo plays GitHub (it's origin), the merger's
worktree is a clone of it, or a detached linked worktree beside the lane's
own. gh is a fake executable first on PATH that logs its argv and answers
from a JSON file of regex -> response.
"""
import contextlib
import importlib.util
import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "sync.py")
spec = importlib.util.spec_from_file_location("sync", SCRIPT)
sy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sy)

REPO = "acme/app"
WAVE = "wave/1"
LANE = "issue-5"
ROW = "| 1 | base |\n"

README = """# App

| Issue | Thing |
|---|---|
| 1 | base |

## Notes

- first note
"""

GUIDE = "".join(f"Guide line {i}: how to use part {i} of the app.\n" for i in range(12))

APP = "def main():\n    return 1\n"

CARGO = """version = 4

[[package]]
name = "aaa"
version = "1.0.0"

[[package]]
name = "zzz"
version = "1.0.0"
"""
CARGO_AT = '[[package]]\nname = "zzz"'

PKG_JSON = '{\n  "name": "app",\n  "packages": {\n    "a": "1",\n    "z": "1"\n  }\n}\n'

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, re, sys
d = os.environ["FAKE_GH_DIR"]
with open(os.path.join(d, "calls.log"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
key = " ".join(sys.argv[1:])
with open(os.path.join(d, "responses.json")) as f:
    responses = json.load(f)
for pattern, resp in responses.items():
    if re.fullmatch(pattern, key):
        if isinstance(resp, dict) and "_exit" in resp:
            sys.stderr.write(resp.get("_stderr", "boom") + "\n")
            sys.exit(resp["_exit"])
        print(resp if isinstance(resp, str) else json.dumps(resp))
        sys.exit(0)
sys.stderr.write("gh: Not Found (HTTP 404)\n")
sys.exit(1)
'''


def sh(cwd, *args, check=True):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, check=check)


def rows(*added):
    """README with table rows added after the base row."""
    return README.replace(ROW, ROW + "".join(f"| {r} |\n" for r in added))


def cargo_pkg(name, version="1.0.0"):
    return f'[[package]]\nname = "{name}"\nversion = "{version}"\n\n'


def cargo_with(*pkgs):
    return CARGO.replace(CARGO_AT, "".join(pkgs) + CARGO_AT)


def pull(number, title, body="", base=WAVE, merged=True):
    return {"number": number, "title": title, "body": body, "base": {"ref": base},
            "merged_at": "2026-12-16T00:00:00Z" if merged else None}


def done(code=0, out=b"", err=b""):
    return subprocess.CompletedProcess([], code, out, err)


GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
}
TEMPLATE = {}


def setUpModule():
    """Build the seed repo once; each test copies it (git process startup dominates run time)."""
    root = tempfile.mkdtemp(prefix="test-sync-template-")
    unittest.addModuleCleanup(shutil.rmtree, root, ignore_errors=True)
    GIT_ENV["GIT_CONFIG_GLOBAL"] = os.path.join(root, "gitconfig")
    with open(GIT_ENV["GIT_CONFIG_GLOBAL"], "w") as f:
        f.write("[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n")
    seed = TEMPLATE["seed"] = os.path.join(root, "seed")
    # macOS's /usr/bin/git is an xcrun shim that triples git's startup time; tests use the
    # real binary when there is one. Test speed only: sync.py runs whatever `git` is on PATH.
    found = subprocess.run(["xcrun", "--find", "git"], capture_output=True, text=True) \
        if shutil.which("xcrun") else None
    TEMPLATE["git"] = found.stdout.strip() if found and found.returncode == 0 else None
    with mock.patch.dict(os.environ, GIT_ENV):
        subprocess.run(["git", "init", "-q", seed], check=True)
        for path, content in {"README.md": README, "src/app.py": APP, "Cargo.lock": CARGO,
                              "package-lock.json": PKG_JSON, "docs/guide.md": GUIDE}.items():
            os.makedirs(os.path.dirname(os.path.join(seed, path)), exist_ok=True)
            with open(os.path.join(seed, path), "w") as f:
                f.write(content)
        sh(seed, "add", "-A")
        sh(seed, "commit", "-q", "-m", "base")
        sh(seed, "branch", WAVE)
        sh(seed, "branch", LANE)


class GitCase(unittest.TestCase):
    """The seed repo plays GitHub (it's the worktree's origin) with main, WAVE and LANE."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test-sync-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bin = os.path.join(self.tmp, "bin")
        self.ghdir = os.path.join(self.tmp, "gh")
        os.makedirs(self.bin)
        os.makedirs(self.ghdir)
        gh = os.path.join(self.bin, "gh")
        with open(gh, "w") as f:
            f.write(FAKE_GH)
        os.chmod(gh, 0o755)
        if TEMPLATE["git"]:
            os.symlink(TEMPLATE["git"], os.path.join(self.bin, "git"))
        self.set_gh({})
        env = dict(GIT_ENV, PATH=self.bin + os.pathsep + os.environ["PATH"], FAKE_GH_DIR=self.ghdir)
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.seed = self.origin = os.path.join(self.tmp, "seed")
        shutil.copytree(TEMPLATE["seed"], self.seed, symlinks=True)
        self.on = "main"  # the seed's checked-out branch
        self.wt = os.path.join(self.tmp, "wt")
        self.ref = f"refs/heads/{LANE}"  # what the worktree's HEAD should be after a restore

    # -- history helpers

    def set_gh(self, responses):
        with open(os.path.join(self.ghdir, "responses.json"), "w") as f:
            json.dump(responses, f)

    def gh_calls(self):
        path = os.path.join(self.ghdir, "calls.log")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [" ".join(json.loads(line)) for line in f]

    def checkout(self, branch, new_from=None):
        if self.on != branch:
            sh(self.seed, "checkout", "-q", *(["-b", branch, new_from] if new_from else [branch]))
            self.on = branch

    def commit(self, branch, files, msg, body=None):
        self.checkout(branch)
        for path, content in files.items():
            full = os.path.join(self.seed, path)
            if content is None:
                os.remove(full)
                continue
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb" if isinstance(content, bytes) else "w") as f:
                f.write(content)
        sh(self.seed, "add", "-A")
        sh(self.seed, "commit", "-q", "-m", msg, *(["-m", body] if body else []))
        return sh(self.seed, "rev-parse", "HEAD").stdout.strip()

    def land_merge(self, number, title, files):
        """A GitHub merge-commit merge of a PR into WAVE."""
        branch = f"issue-{number}"
        self.checkout(branch, new_from=WAVE)
        self.commit(branch, files, f"work for {title}")
        self.checkout(WAVE)
        sh(self.seed, "merge", "-q", "--no-ff", branch,
           "-m", f"Merge pull request #{number} from acme/{branch}", "-m", title)
        return sh(self.seed, "rev-parse", "HEAD").stdout.strip()

    def land(self, files, msg, body=None):
        """A squash merge, rebase-merged commit or direct push onto WAVE."""
        return self.commit(WAVE, files, msg, body)

    def restart_lane_from_wave(self):
        """Point LANE at WAVE's tip, so a file just landed is in both sides' base."""
        self.checkout(WAVE)
        sh(self.seed, "branch", "-f", LANE, WAVE)

    def lane(self, files, msg="lane work"):
        return self.commit(LANE, files, msg)

    def lane_merges_sub_branch(self, sub_files, merge_edit):
        """The lead merges a sub-issue branch into the lane and adapts code in the merge commit."""
        self.checkout("sub-1", new_from=LANE)
        self.commit("sub-1", sub_files, "sub-issue work")
        self.checkout(LANE)
        sh(self.seed, "merge", "-q", "--no-ff", "--no-commit", "sub-1")
        for path, content in merge_edit.items():
            with open(os.path.join(self.seed, path), "w") as f:
                f.write(content)
        sh(self.seed, "commit", "-q", "-a", "-m", "merge sub-1, adapted")

    def clone_lane(self):
        subprocess.run(["git", "clone", "-q", "-b", LANE, self.origin, self.wt],
                       check=True, capture_output=True)
        return sh(self.wt, "rev-parse", "HEAD").stdout.strip()

    def linked_worktrees(self):
        """The merger's real setup: one clone, the lane's worktree on LANE, the merger's detached."""
        repo = os.path.join(self.tmp, "repo")
        subprocess.run(["git", "clone", "-q", "-b", "main", self.origin, repo], check=True, capture_output=True)
        self.lane_wt = os.path.join(self.tmp, "lane-wt")
        sh(repo, "worktree", "add", "-q", self.lane_wt, LANE)
        sh(repo, "worktree", "add", "-q", "--detach", self.wt, f"origin/{LANE}")
        self.ref = None
        return sh(self.wt, "rev-parse", "HEAD").stdout.strip()

    # -- running and checking

    def run_sync(self, *extra, base="origin/" + WAVE, worktree=None):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = sy.main(["--worktree", worktree or self.wt, "--base", base, *extra])
        return code, json.loads(buf.getvalue())

    def setup_file(self, data=None):
        path = os.path.join(self.tmp, "setup.json")
        with open(path, "w") as f:
            json.dump({"repo": {"name": REPO}} if data is None else data, f)
        return path

    def read(self, path):
        with open(os.path.join(self.wt, path)) as f:
            return f.read()

    def head(self):
        return sh(self.wt, "rev-parse", "HEAD").stdout.strip()

    def assertRestored(self, old_head):
        self.assertEqual(self.head(), old_head)
        self.assertEqual(sy.head_ref(self.wt), self.ref)
        self.assertEqual(sh(self.wt, "status", "--porcelain", "--untracked-files=all").stdout, "")
        self.assertEqual(sy.in_progress(self.wt), [])

    def assertSynced(self, report, kind):
        self.assertEqual(report["kind"], kind)
        self.assertEqual(report["new_head"], self.head())
        self.assertEqual(sh(self.wt, "merge-base", "--is-ancestor", report["target"], self.head(),
                            check=False).returncode, 0)
        self.assertEqual(sh(self.wt, "status", "--porcelain", "--untracked-files=all").stdout, "")
        self.assertEqual(sy.in_progress(self.wt), [])
        self.assertEqual(sy.head_ref(self.wt), self.ref)

    def assertConflict(self, report, code, old_head, file, reason_part):
        self.assertEqual((code, report["kind"]), (1, "conflict"), report)
        self.assertEqual([c["file"] for c in report["conflicted"]], [file])
        self.assertIn(reason_part, report["conflicted"][0]["reason"])
        self.assertIsNone(report["new_head"])
        # The push for after the merger redoes the sync by hand, leased on the old head.
        self.assertRegex(report["push_command"],
                         rf"^git push --force-with-lease=\S+:{old_head} origin HEAD:\S+$")
        self.assertRestored(old_head)

    def patch_git(self, hook):
        """Wrap sy.git: hook(args) returns a CompletedProcess to fake that call, or None."""
        real = sy.git

        def fake(wt, *args, **kw):
            res = hook(args)
            return res if res is not None else real(wt, *args, **kw)
        return mock.patch.object(sy, "git", side_effect=fake)


# ------------------------------------------------------------------ sync runs

class CleanSync(GitCase):
    def test_already_current_does_nothing(self):
        self.lane({"src/new.py": "x = 1\n"})
        old = self.clone_lane()
        code, r = self.run_sync()
        self.assertEqual((code, r["kind"], r["new_head"], r["method"]), (0, "current", old, None))
        self.assertEqual(r["old_base"], r["target"])
        self.assertIsNone(r["landed"])
        self.assertIsNone(r["push_command"])
        self.assertEqual(self.head(), old)

    def test_clean_rebase_moves_lane_onto_latest_wave_and_keeps_its_commits(self):
        self.lane({"src/new.py": "x = 1\n"}, "lane one")
        self.lane({"src/new.py": "x = 2\n"}, "lane two")
        old = self.clone_lane()
        target = self.land({"docs/a.md": "a\n"}, "Docs (#7)")
        code, r = self.run_sync()
        self.assertEqual(code, 0)
        self.assertSynced(r, "clean")
        self.assertEqual((r["method"], r["old_head"], r["target"], r["branch"], r["detached"]),
                         ("rebase", old, target, LANE, False))
        self.assertTrue(r["merge_tree"]["clean"])
        self.assertEqual(r["merge_tree"]["files"], [])
        self.assertEqual(r["rebase_command"],
                         f"git -c merge.conflictStyle=diff3 rebase --onto {target} {r['old_base']}")
        self.assertIsNone(r["merge_command"])
        self.assertEqual(r["push_command"],
                         f"git push --force-with-lease={LANE}:{old} origin HEAD:{LANE}")
        self.assertEqual((r["error"], r["restored"]), (None, None))
        subjects = sh(self.wt, "log", "--format=%s", f"{target}..HEAD").stdout.split("\n")[:2]
        self.assertEqual(subjects, ["lane two", "lane one"])
        self.assertEqual(self.read("docs/a.md"), "a\n")

    def test_fetches_the_target_even_with_a_narrowed_fetch_refspec(self):
        self.lane({"src/new.py": "x = 1\n"})
        self.clone_lane()
        sh(self.wt, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
        target = self.land({"docs/a.md": "a\n"}, "Docs (#7)")
        code, r = self.run_sync()
        self.assertEqual((code, r["target"]), (0, target))

    def test_never_opens_an_editor_even_when_the_users_editor_fails(self):
        self.lane({"README.md": rows("5 | lane")})
        self.clone_lane()
        sh(self.wt, "config", "core.editor", "false")
        self.land({"README.md": rows("2 | landed")}, "Row (#2)")
        with mock.patch.dict(os.environ, {"GIT_EDITOR": "false", "EDITOR": "false", "VISUAL": "false"}):
            code, r = self.run_sync()
        self.assertEqual(code, 0)
        self.assertSynced(r, "resolved")


class MergeMethod(GitCase):
    """A lane with merge commits is merged, not rebased: a rebase flattens them and loses work."""

    def test_work_done_inside_a_merge_commit_survives(self):
        self.lane({"src/app.py": "v = 1\n"}, "lane v")
        self.lane_merges_sub_branch({"src/sub.py": "s = 1\n"}, {"src/app.py": "v = 5  # adapted in merge\n"})
        old = self.clone_lane()
        target = self.land({"docs/a.md": "a\n"}, "Docs (#7)")
        code, r = self.run_sync()
        self.assertEqual(code, 0)
        self.assertSynced(r, "clean")
        self.assertEqual(r["method"], "merge")
        self.assertEqual(self.read("src/app.py"), "v = 5  # adapted in merge\n")
        self.assertEqual(self.read("src/sub.py"), "s = 1\n")
        self.assertEqual(sh(self.wt, "rev-parse", "HEAD^1", "HEAD^2").stdout.split(), [old, target])
        self.assertEqual(r["merge_command"], f"git -c merge.conflictStyle=diff3 merge --no-ff {target}")
        self.assertIsNone(r["rebase_command"])
        self.assertEqual(sh(self.wt, "log", "-1", "--format=%s").stdout.strip(),
                         f"Merge origin/{WAVE} into {LANE}")

    def test_lane_that_merged_the_wave_in_is_merged_again_not_flattened(self):
        self.lane({"src/new.py": "x = 1\n"})
        self.land({"docs/a.md": "a\n"}, "Docs (#7)")
        self.checkout(LANE)
        sh(self.seed, "merge", "-q", "--no-ff", WAVE, "-m", "merge wave in")
        old = self.clone_lane()
        self.land({"docs/b.md": "b\n"}, "More docs (#8)")
        code, r = self.run_sync()
        self.assertEqual((code, r["method"]), (0, "merge"))
        self.assertEqual(sh(self.wt, "rev-parse", "HEAD^1").stdout.strip(), old)

    def test_add_only_conflict_in_a_merge_keeps_landed_rows_first(self):
        self.lane({"README.md": rows("5 | lane")})
        self.lane_merges_sub_branch({"src/sub.py": "s = 1\n"}, {})
        self.clone_lane()
        self.land({"README.md": rows("2 | landed")}, "Row (#2)")
        code, r = self.run_sync()
        self.assertEqual(code, 0)
        self.assertSynced(r, "resolved")
        self.assertEqual((r["method"], r["resolved"]), ("merge", ["README.md"]))
        self.assertEqual(self.read("README.md"), rows("2 | landed", "5 | lane"))

    def test_real_conflict_in_a_merge_aborts_and_restores(self):
        self.lane({"src/app.py": APP.replace("1", "5")})
        self.lane_merges_sub_branch({"src/sub.py": "s = 1\n"}, {})
        old = self.clone_lane()
        self.land({"src/app.py": APP.replace("1", "2")}, "Change (#2)")
        code, r = self.run_sync()
        self.assertConflict(r, code, old, "src/app.py", "not on the add-only allowlist")
        self.assertIsNone(r["stopped_at"])
        self.assertIsNotNone(r["merge_command"])

    def test_merge_side_deletion_reason_names_the_right_side(self):
        self.lane({"docs/guide.md": GUIDE + "lane line\n"})
        self.lane_merges_sub_branch({"src/sub.py": "s = 1\n"}, {})
        old = self.clone_lane()
        self.land({"docs/guide.md": None}, "Remove guide (#2)")
        code, r = self.run_sync()
        self.assertConflict(r, code, old, "docs/guide.md", "the landed side deleted it")


class LinkedWorktrees(GitCase):
    """The merger can't check out a branch the lane's worktree holds, so it works detached."""

    def test_detached_sync_leaves_the_lane_worktree_alone_and_prints_a_push_that_works(self):
        self.lane({"src/new.py": "x = 1\n"})
        old = self.linked_worktrees()
        self.land({"docs/a.md": "a\n"}, "Docs (#7)")
        code, r = self.run_sync("--branch", LANE)
        self.assertEqual(code, 0)
        self.assertSynced(r, "clean")
        self.assertEqual((r["branch"], r["detached"]), (LANE, True))
        self.assertEqual(sh(self.lane_wt, "rev-parse", "HEAD").stdout.strip(), old)
        self.assertEqual(sy.head_ref(self.lane_wt), f"refs/heads/{LANE}")
        subprocess.run(r["push_command"], shell=True, cwd=self.wt, check=True, capture_output=True)
        self.assertEqual(sh(self.seed, "rev-parse", LANE).stdout.strip(), r["new_head"])

    def test_detached_conflict_is_restored_detached_at_the_old_head(self):
        self.lane({"src/app.py": APP.replace("1", "5")})
        old = self.linked_worktrees()
        self.land({"src/app.py": APP.replace("1", "2")}, "Change (#2)")
        code, r = self.run_sync("--branch", LANE)
        self.assertConflict(r, code, old, "src/app.py", "allowlist")

    def test_conflict_redone_by_hand_pushes_with_the_reports_push_command(self):
        self.lane({"src/app.py": APP.replace("1", "5")})
        old = self.linked_worktrees()
        self.land({"src/app.py": APP.replace("1", "2")}, "Change (#2)")
        code, r = self.run_sync("--branch", LANE)
        self.assertConflict(r, code, old, "src/app.py", "allowlist")
        subprocess.run(r["rebase_command"], shell=True, cwd=self.wt, capture_output=True)
        with open(os.path.join(self.wt, "src/app.py"), "w", encoding="utf-8") as f:
            f.write(APP.replace("1", "7"))
        sh(self.wt, "add", "src/app.py")
        sh(self.wt, "-c", "core.editor=true", "rebase", "--continue")
        subprocess.run(r["push_command"], shell=True, cwd=self.wt, check=True, capture_output=True)
        self.assertEqual(sh(self.seed, "rev-parse", LANE).stdout.strip(), self.head())

    def test_detached_needs_branch(self):
        self.linked_worktrees()
        code, r = self.run_sync()
        self.assertEqual((code, r["kind"]), (2, "refused"))
        self.assertIn("pass --branch", r["error"])

    def test_detached_head_must_match_the_lane_branch_unless_confirmed(self):
        self.lane({"src/new.py": "x = 1\n"})
        old = self.linked_worktrees()
        self.lane({"src/new.py": "x = 2\n"}, "lane moved on")
        code, r = self.run_sync("--branch", LANE)
        self.assertEqual(code, 2)
        self.assertIn(f"isn't origin/{LANE}", r["error"])
        code, r = self.run_sync("--branch", LANE, "--expect-head", old)
        self.assertEqual((code, r["kind"]), (0, "current"))

    def test_branch_overrides_a_differently_named_local_branch(self):
        self.lane({"src/new.py": "x = 1\n"})
        self.clone_lane()
        sh(self.wt, "checkout", "-q", "-b", f"m/{LANE}")
        self.ref = f"refs/heads/m/{LANE}"
        old = self.head()
        self.land({"docs/a.md": "a\n"}, "Docs (#7)")
        code, r = self.run_sync("--branch", LANE)
        self.assertEqual((code, r["branch"]), (0, LANE))
        self.assertSynced(r, "clean")
        self.assertIn(f"={LANE}:{old} origin HEAD:{LANE}", r["push_command"])


class AddOnlyResolution(GitCase):
    """The cobrowser case: README table rows and Cargo.lock, both sides only adding."""

    def conflict_on(self, path, landed, mine, base=None):
        if base is not None:
            self.land({path: base}, "Base (#1)")
            self.restart_lane_from_wave()
        self.lane({path: mine})
        old = self.clone_lane()
        self.land({path: landed}, "Landed (#2)")
        code, r = self.run_sync()
        return old, code, r

    def test_readme_rows_both_appended_keep_landed_row_first(self):
        old, code, r = self.conflict_on("README.md", rows("2 | landed"), rows("5 | lane"))
        self.assertEqual(code, 0)
        self.assertSynced(r, "resolved")
        self.assertEqual((r["merge_tree"]["clean"], r["merge_tree"]["files"]), (False, ["README.md"]))
        self.assertEqual(r["resolved"], ["README.md"])
        self.assertEqual(self.read("README.md"), rows("2 | landed", "5 | lane"))

    def test_identical_row_added_on_both_sides_is_real(self):
        old, code, r = self.conflict_on("README.md", rows("7 | same"), rows("7 | same", "5 | lane"))
        self.assertConflict(r, code, old, "README.md", "both sides added the line '| 7 | same |'")

    def test_partly_overlapping_additions_are_real(self):
        old, code, r = self.conflict_on("README.md", rows("6 | shared", "2 | landed"),
                                        rows("6 | shared", "5 | lane"))
        self.assertConflict(r, code, old, "README.md", "both sides added the line")

    def test_changelog_entries_resolve(self):
        base = "# Changelog\n\n## Unreleased\n\n- base entry\n"
        old, code, r = self.conflict_on("CHANGELOG", base + "- landed entry\n", base + "- lane entry\n",
                                        base=base)
        self.assertEqual((code, r["resolved"]), (0, ["CHANGELOG"]))
        self.assertTrue(self.read("CHANGELOG").endswith("- landed entry\n- lane entry\n"))

    def test_cargo_lock_packages_in_order_resolve_and_stay_sorted(self):
        old, code, r = self.conflict_on("Cargo.lock", cargo_with(cargo_pkg("bbb")), cargo_with(cargo_pkg("ccc")))
        self.assertEqual(code, 0)
        self.assertSynced(r, "resolved")
        names = [p["name"] for p in tomllib.loads(self.read("Cargo.lock"))["package"]]
        self.assertEqual(names, ["aaa", "bbb", "ccc", "zzz"])

    def test_cargo_lock_that_would_be_unsorted_is_real(self):
        old, code, r = self.conflict_on("Cargo.lock", cargo_with(cargo_pkg("ccc")), cargo_with(cargo_pkg("bbb")))
        self.assertConflict(r, code, old, "Cargo.lock", "no longer be sorted")

    def test_cargo_lock_two_versions_of_one_package_is_real(self):
        old, code, r = self.conflict_on("Cargo.lock", cargo_with(cargo_pkg("serde", "1.0.1")),
                                        cargo_with(cargo_pkg("serde", "1.0.2")))
        self.assertConflict(r, code, old, "Cargo.lock", "both sides added package serde")

    def test_code_both_appending_a_function_is_real(self):
        base = "def a():\n    return 0\n"
        old, code, r = self.conflict_on("src/util.py", base + "\ndef helper():\n    return 'landed'\n",
                                        base + "\ndef helper():\n    return 'lane'\n", base=base)
        self.assertConflict(r, code, old, "src/util.py", "not on the add-only allowlist")

    def test_other_lockfiles_are_real(self):
        old, code, r = self.conflict_on(
            "package-lock.json", PKG_JSON.replace('"a": "1",\n', '"a": "1",\n    "b": "1",\n'),
            PKG_JSON.replace('"a": "1",\n', '"a": "1",\n    "c": "1",\n'))
        self.assertConflict(r, code, old, "package-lock.json", "allowlist")

    def test_same_file_conflicting_at_two_commits_is_resolved_at_each(self):
        self.lane({"README.md": rows("5 | lane")}, "lane row")
        self.lane({"README.md": rows("5 | lane").replace("- first note\n", "- first note\n- lane note\n")},
                  "lane note")
        self.clone_lane()
        self.land({"README.md": rows("2 | landed").replace("- first note\n", "- first note\n- landed note\n")},
                  "Row and note (#2)")
        code, r = self.run_sync()
        self.assertEqual(code, 0)
        self.assertSynced(r, "resolved")
        self.assertEqual(r["resolved"], ["README.md"])
        text = self.read("README.md")
        self.assertIn("| 2 | landed |\n| 5 | lane |\n", text)
        self.assertIn("- landed note\n- lane note\n", text)
        first = sh(self.wt, "show", "--format=", "HEAD~1", "--", "README.md").stdout
        self.assertIn("+| 5 | lane |", first)
        self.assertNotIn("lane note", first)

    def test_rename_on_one_side_is_followed_and_judged_at_the_new_path(self):
        self.lane({"docs/guide.md": GUIDE + "lane line\n"})
        self.clone_lane()
        self.land({"docs/guide.md": None, "docs/manual.md": GUIDE + "landed line\n"}, "Rename (#2)")
        code, r = self.run_sync()
        self.assertEqual(code, 0)
        self.assertSynced(r, "resolved")
        self.assertEqual(r["resolved"], ["docs/manual.md"])
        self.assertTrue(self.read("docs/manual.md").endswith("landed line\nlane line\n"))
        self.assertFalse(os.path.exists(os.path.join(self.wt, "docs/guide.md")))


class RealConflicts(GitCase):
    def test_both_sides_changing_a_line_aborts_and_restores_the_worktree(self):
        self.lane({"README.md": README.replace("first note", "lane note")}, "lane change")
        old = self.clone_lane()
        self.land({"README.md": README.replace("first note", "landed note")}, "Landed change (#2)")
        code, r = self.run_sync()
        self.assertConflict(r, code, old, "README.md", "a side changed or removed lines from the base")
        self.assertEqual(r["stopped_at"]["subject"], "lane change")
        self.assertEqual(self.read("README.md"), README.replace("first note", "lane note"))

    def test_add_only_file_in_the_same_stop_is_not_applied(self):
        self.lane({"src/app.py": APP.replace("1", "5"), "README.md": rows("5 | lane")})
        old = self.clone_lane()
        self.land({"src/app.py": APP.replace("1", "2"), "README.md": rows("2 | landed")}, "Both (#2)")
        code, r = self.run_sync()
        self.assertConflict(r, code, old, "src/app.py", "allowlist")
        self.assertEqual(r["resolved"], [])
        self.assertEqual(sorted(r["merge_tree"]["files"]), ["README.md", "src/app.py"])

    def test_real_conflict_after_an_add_only_step_undoes_the_earlier_resolution(self):
        self.lane({"README.md": rows("5 | lane")}, "row")
        self.lane({"src/app.py": APP.replace("1", "5")}, "logic")
        old = self.clone_lane()
        self.land({"src/app.py": APP.replace("1", "2"), "README.md": rows("2 | landed")}, "Both (#2)")
        code, r = self.run_sync()
        self.assertConflict(r, code, old, "src/app.py", "allowlist")
        self.assertEqual(r["stopped_at"]["subject"], "logic")
        self.assertEqual(r["resolved"], ["README.md"])

    def test_landed_delete_of_a_file_this_branch_changed_is_real(self):
        self.lane({"docs/guide.md": GUIDE + "more\n"})
        old = self.clone_lane()
        self.land({"docs/guide.md": None}, "Remove guide (#2)")
        code, r = self.run_sync()
        self.assertConflict(r, code, old, "docs/guide.md", "the landed side deleted it, this branch changed it")

    def test_same_new_file_added_on_both_sides_is_real(self):
        self.lane({"docs/new.md": "lane\n"})
        old = self.clone_lane()
        self.land({"docs/new.md": "landed\n"}, "New doc (#2)")
        code, r = self.run_sync()
        self.assertConflict(r, code, old, "docs/new.md", "added on both sides")

    def test_binary_content_in_an_allowlisted_file_is_real(self):
        self.land({"docs/blob.md": b"\0head\n"}, "Blob (#1)")
        self.restart_lane_from_wave()
        self.lane({"docs/blob.md": b"\0head\nlane\n"})
        old = self.clone_lane()
        self.land({"docs/blob.md": b"\0head\nlanded\n"}, "Blob more (#2)")
        code, r = self.run_sync()
        self.assertConflict(r, code, old, "docs/blob.md", "binary")

    def test_file_with_merge_attribute_unset_is_real(self):
        self.land({".gitattributes": "notes.md -merge\n", "notes.md": "a\n"}, "Notes (#1)")
        self.restart_lane_from_wave()
        self.lane({"notes.md": "a\nlane\n"})
        old = self.clone_lane()
        self.land({"notes.md": "a\nlanded\n"}, "More notes (#2)")
        code, r = self.run_sync()
        self.assertConflict(r, code, old, "notes.md", "merge attribute is unset")


class LandedContext(GitCase):
    def build_wave(self):
        """Lane touches README and app; the wave gets one PR of every merge kind."""
        self.lane({"README.md": README + "lane line\n", "src/app.py": APP + "# lane\n"})
        self.clone_lane()
        self.m12 = self.land_merge(12, "Merge-commit PR", {"README.md": "# replaced\n" + README[6:]})
        self.s13 = self.land({"src/app.py": "# top\n" + APP}, "Squashed PR (#13)", "Closes #9 in body")
        self.r14a = self.land({"docs/x.md": "x\n"}, "rebased one")
        self.r14b = self.land({"src/app.py": "# top\n# two\n" + APP}, "rebased two")
        self.direct = self.land({"docs/y.md": "y\n"}, "direct push")

    def gh_ok(self):
        self.set_gh({
            rf"api repos/{REPO}/pulls/12": pull(12, "Merge-commit PR (from gh)", "Refs #3\nfixes #8"),
            rf"api repos/{REPO}/pulls/13": pull(13, "Squashed PR", "Closes #4, refs #4"),
            rf"api repos/{REPO}/commits/({self.r14a}|{self.r14b})/pulls": [
                pull(99, "Wave PR", "Closes #1", base="main", merged=False),
                pull(98, "Unmerged", "", merged=False),
                {"number": "x", "merged_at": "2026", "base": {"ref": WAVE}},
                {"number": 97, "merged_at": "2026", "base": "not an object"},
                pull(14, "Rebase-merged PR", "Resolves #6")],
            rf"api repos/{REPO}/commits/{self.direct}/pulls": [],
        })

    def test_every_merge_kind_is_reported_with_its_issues_and_overlap(self):
        self.build_wave()
        self.gh_ok()
        code, r = self.run_sync("--setup", self.setup_file())
        self.assertEqual(code, 0)
        landed = r["landed"]
        self.assertIsNone(landed["gh_error"])
        self.assertEqual(landed["overlap"], ["README.md", "src/app.py"])
        prs = [(p["pr"], p["title"], p["issues"], p["overlap"], len(p["commits"])) for p in landed["prs"]]
        self.assertEqual(prs, [
            (12, "Merge-commit PR (from gh)", [3, 8], ["README.md"], 1),
            (13, "Squashed PR", [4], ["src/app.py"], 1),
            (14, "Rebase-merged PR", [6], ["src/app.py"], 2),
            (None, "direct push", None, [], 1),
        ])
        self.assertEqual(landed["prs"][0]["commits"], [self.m12[:12]])
        self.assertEqual(landed["diff_command"],
                         f"git diff {r['old_base']} {r['target']} -- README.md src/app.py")
        diff = subprocess.run(landed["diff_command"], shell=True, cwd=self.wt, capture_output=True,
                              text=True, check=True).stdout
        self.assertIn("+# top", diff)
        self.assertNotIn("docs/", diff)

    def test_a_404_on_one_pr_only_affects_that_entry(self):
        self.lane({"src/app.py": APP + "# lane\n"})
        self.clone_lane()
        fix = self.land({"docs/z.md": "z\n"}, "Fix crash (#42)")  # #42 is an issue, not a PR
        self.land({"src/app.py": "# top\n" + APP}, "Squashed PR (#13)")
        self.set_gh({
            rf"api repos/{REPO}/commits/{fix}/pulls": [pull(15, "Fix crash", "Refs #42")],
            rf"api repos/{REPO}/pulls/13": pull(13, "Squashed PR", "Refs #4"),
        })
        code, r = self.run_sync("--setup", self.setup_file())
        self.assertEqual(code, 0)
        self.assertIsNone(r["landed"]["gh_error"])
        self.assertEqual([(p["pr"], p["issues"]) for p in r["landed"]["prs"]], [(15, [42]), (13, [4])])

    def test_a_404_with_no_pr_for_the_commit_keeps_its_subject(self):
        self.lane({"src/app.py": APP + "# lane\n"})
        self.clone_lane()
        self.land({"docs/z.md": "z\n"}, "Fix crash (#42)")
        code, r = self.run_sync("--setup", self.setup_file())
        self.assertEqual([(p["pr"], p["title"], p["issues"]) for p in r["landed"]["prs"]],
                         [(None, "Fix crash (#42)", None)])
        self.assertIsNone(r["landed"]["gh_error"])

    def test_gh_outage_keeps_git_derived_prs_and_stops_calling_gh(self):
        self.build_wave()
        self.set_gh({r".*": {"_exit": 1, "_stderr": "HTTP 502: Bad Gateway"}})
        code, r = self.run_sync("--setup", self.setup_file())
        self.assertEqual(code, 0)
        landed = r["landed"]
        self.assertIn("HTTP 502", landed["gh_error"])
        prs = [(p["pr"], p["title"], p["issues"]) for p in landed["prs"]]
        self.assertEqual(prs, [(12, "Merge-commit PR", None), (13, "Squashed PR", None),
                               (None, "rebased one", None), (None, "rebased two", None),
                               (None, "direct push", None)])
        self.assertEqual(len(self.gh_calls()), 1)

    def test_unexpected_gh_shapes_are_a_gh_error_not_a_crash(self):
        self.lane({"src/app.py": APP + "# lane\n"})
        self.clone_lane()
        self.land({"src/app.py": "# top\n" + APP}, "plain commit")
        self.land({"docs/a.md": "a\n"}, "Squashed (#13)")
        self.set_gh({r"api repos/.*/commits/.*/pulls": {"message": "an object, not a list"}})
        code, r = self.run_sync("--setup", self.setup_file())
        self.assertEqual(code, 0)
        self.assertIn("unexpected JSON", r["landed"]["gh_error"])
        self.assertEqual([p["pr"] for p in r["landed"]["prs"]], [None, 13])
        self.set_gh({r"api repos/.*/commits/.*/pulls": ["not a dict"]})
        sh(self.wt, "reset", "-q", "--hard", r["old_head"])
        code, r = self.run_sync("--setup", self.setup_file())
        self.assertIn("unexpected JSON", r["landed"]["gh_error"])

    def test_non_github_origin_flags_gh_and_still_reports_git_parts(self):
        self.lane({"src/app.py": APP + "# lane\n"})
        self.clone_lane()
        self.land({"src/app.py": "# top\n" + APP}, "Squashed PR (#13)")
        code, r = self.run_sync("--setup", self.setup_file({"repo": {}}))
        self.assertEqual(code, 0)
        self.assertIn("no GitHub repo", r["landed"]["gh_error"])
        self.assertEqual(r["landed"]["prs"][0]["pr"], 13)
        self.assertEqual(self.gh_calls(), [])

    def test_landed_context_is_reported_on_a_real_conflict_too(self):
        self.lane({"src/app.py": APP.replace("1", "5")})
        self.clone_lane()
        self.land({"src/app.py": APP.replace("1", "2")}, "Change (#13)")
        self.set_gh({rf"api repos/{REPO}/pulls/13": pull(13, "Change", "Refs #4")})
        code, r = self.run_sync("--setup", self.setup_file())
        self.assertEqual(code, 1)
        self.assertEqual(r["landed"]["prs"][0]["issues"], [4])
        self.assertEqual(r["landed"]["prs"][0]["overlap"], ["src/app.py"])

    def test_no_overlap_means_no_diff_command(self):
        self.lane({"src/new.py": "x\n"})
        self.clone_lane()
        self.land({"docs/a.md": "a\n"}, "Docs (#7)")
        code, r = self.run_sync()
        self.assertEqual((r["landed"]["overlap"], r["landed"]["diff_command"]), ([], None))

    def test_paths_with_spaces_are_quoted_in_the_diff_command(self):
        self.lane({"docs/my file.md": "lane\n"})
        self.clone_lane()
        self.land({"docs/my file.md": "landed\n"}, "Doc (#7)")
        code, r = self.run_sync()
        self.assertEqual(code, 1)
        self.assertTrue(r["landed"]["diff_command"].endswith("-- 'docs/my file.md'"))


class Refusals(GitCase):
    def setUp(self):
        super().setUp()
        self.lane({"src/new.py": "x = 1\n"})
        self.old = self.clone_lane()

    def assertRefused(self, fragment, *extra, **kw):
        code, r = self.run_sync(*extra, **kw)
        self.assertEqual((code, r["kind"]), (2, "refused"), r)
        self.assertIn(fragment, r["error"])
        return r

    def test_dirty_tracked_file(self):
        with open(os.path.join(self.wt, "README.md"), "a") as f:
            f.write("dirty\n")
        self.assertRefused("dirty")

    def test_untracked_file(self):
        with open(os.path.join(self.wt, "scratch.txt"), "w") as f:
            f.write("x\n")
        self.assertRefused("dirty")

    def test_rebase_in_progress(self):
        self.land({"src/new.py": "y = 1\n"}, "Clash (#2)")
        sh(self.wt, "fetch", "-q", "origin")
        sh(self.wt, "rebase", f"origin/{WAVE}", check=False)
        self.assertRefused("rebase in progress")

    def test_merge_in_progress(self):
        self.land({"src/new.py": "y = 1\n"}, "Clash (#2)")
        sh(self.wt, "fetch", "-q", "origin")
        sh(self.wt, "merge", f"origin/{WAVE}", check=False)
        self.assertRefused("merge in progress")

    def test_invalid_branch_name(self):
        self.assertRefused("not a valid branch name", "--branch", "bad..name")

    def test_missing_directory(self):
        self.assertRefused("not a git worktree", worktree=os.path.join(self.tmp, "nope"))

    def test_directory_outside_any_repo(self):
        plain = tempfile.mkdtemp(dir=self.tmp)
        with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": self.tmp}):
            self.assertRefused("not a git worktree", worktree=plain)

    def test_base_not_on_origin(self):
        self.assertRefused("must be origin/<branch>", base=WAVE)
        self.assertRefused("must be origin/<branch>", base="origin/")

    def test_full_remote_ref_is_accepted(self):
        code, r = self.run_sync(base=f"refs/remotes/origin/{WAVE}")
        self.assertEqual((code, r["kind"]), (0, "current"))

    def test_missing_base_branch_on_origin(self):
        code, r = self.run_sync(base="origin/wave/9")
        self.assertEqual((code, r["kind"], r["restored"]), (3, "error", True))
        self.assertIn("git fetch", r["error"])

    def test_expect_head_mismatch_and_match(self):
        self.assertRefused("expected deadbeef", "--expect-head", "deadbeef")
        code, r = self.run_sync("--expect-head", self.old[:10])
        self.assertEqual(code, 0)

    def test_branch_without_own_commits(self):
        sh(self.wt, "checkout", "-q", "-b", "empty", f"origin/{WAVE}")
        self.land({"docs/a.md": "a\n"}, "Docs (#7)")
        self.assertRefused("no commits beyond")

    def test_unrelated_history(self):
        sh(self.wt, "checkout", "-q", "--orphan", "other")
        sh(self.wt, "commit", "-q", "-m", "orphan")
        self.assertRefused("share no history")

    def test_unreadable_setup_file(self):
        bad = os.path.join(self.tmp, "bad.json")
        with open(bad, "w") as f:
            f.write("{not json")
        self.assertRefused("can't read setup file", "--setup", bad)

    def test_malformed_setup_files(self):
        for data in ({"repo": "acme/app"}, ["repo"], {"repo": {"name": 5}}):
            self.assertRefused("expected an object", "--setup", self.setup_file(data))

    def test_old_git(self):
        fake = os.path.join(self.bin, "git")
        if os.path.lexists(fake):
            os.remove(fake)
        with open(fake, "w") as f:
            f.write("#!/bin/sh\necho 'git version 2.37.1'\n")
        os.chmod(fake, 0o755)
        self.assertRefused("needs git >= 2.38")


class GitFailures(GitCase):
    def conflicted_lane(self):
        """A lane whose rebase stops once, on an add-only conflict."""
        self.lane({"README.md": rows("5 | lane")})
        old = self.clone_lane()
        self.land({"README.md": rows("2 | landed")}, "Row (#2)")
        return old

    def assertFailed(self, restored, fragment, *extra):
        code, r = self.run_sync(*extra)
        self.assertEqual((code, r["kind"], r["restored"]), (3, "error", restored), r)
        self.assertIn(fragment, r["error"])
        return r

    def test_fetch_failure_changes_nothing(self):
        self.lane({"src/new.py": "x\n"})
        old = self.clone_lane()
        sh(self.wt, "remote", "set-url", "origin", os.path.join(self.tmp, "gone.git"))
        self.assertFailed(True, "git fetch")
        self.assertRestored(old)

    def test_merge_tree_failure(self):
        old = self.conflicted_lane()
        with self.patch_git(lambda a: done(128, err=b"bad") if a[0] == "merge-tree" else None):
            self.assertFailed(True, "merge-tree failed")
        self.assertRestored(old)

    def test_result_that_differs_from_gits_merge_is_undone(self):
        self.lane({"src/new.py": "x\n"})
        old = self.clone_lane()
        self.land({"docs/a.md": "a\n"}, "Docs (#7)")
        wrong = sh(self.wt, "rev-parse", f"{old}^{{tree}}").stdout.strip()
        with self.patch_git(lambda a: done(0, out=wrong.encode() + b"\0") if a[0] == "merge-tree" else None):
            self.assertFailed(True, "differs from git's merge of the two sides in docs/a.md")
        self.assertRestored(old)

    def test_finished_sync_whose_undo_fails_says_whats_left(self):
        self.conflicted_lane()

        def hook(a):
            if a[:2] == ("merge-base", "--is-ancestor"):
                return done(1)
            if a[0] == "reset":
                return done(1)
        with self.patch_git(hook):
            r = self.assertFailed(False, "target is not an ancestor")
        self.assertIn("left: HEAD is", r["error"])

    def test_sync_that_fails_to_start_cleanly(self):
        old = self.conflicted_lane()
        with self.patch_git(lambda a: done(1, err=b"nope") if "--no-autosquash" in a else None):
            r = self.assertFailed(True, "rebase failed: nope")
        self.assertRestored(old)

    def test_sync_that_fails_and_leaves_a_mess_says_what(self):
        old = self.conflicted_lane()

        def hook(a):
            if "--no-autosquash" in a:
                with open(os.path.join(self.wt, "junk"), "w") as f:
                    f.write("x")
                return done(1, err=b"nope")
        with self.patch_git(hook):
            self.assertFailed(False, "left: worktree not clean")
        self.assertEqual(self.head(), old)

    def test_stop_without_conflicts_is_aborted(self):
        old = self.conflicted_lane()
        with mock.patch.object(sy, "unmerged", return_value={}):
            self.assertFailed(True, "without conflicts")
        self.assertRestored(old)

    def test_more_stops_than_commits_is_aborted(self):
        old = self.conflicted_lane()
        with self.patch_git(lambda a: done(out=b"0\n") if a[:2] == ("rev-list", "--count") else None):
            self.assertFailed(True, "more often than it has commits")
        self.assertRestored(old)

    def test_abort_that_doesnt_restore_reports_whats_left(self):
        self.lane({"src/app.py": APP.replace("1", "5")})
        self.clone_lane()
        self.land({"src/app.py": APP.replace("1", "2")}, "Change (#2)")
        with self.patch_git(lambda a: done() if a[:2] == ("rebase", "--abort") else None):
            r = self.assertFailed(False, "rebase in progress")
        self.assertIn("HEAD is", r["error"])

    def test_git_failure_mid_rebase_aborts_our_rebase(self):
        old = self.conflicted_lane()

        def hook(a):
            if a[0] == "update-index":
                raise sy.GitFailed("git update-index failed: index locked", True)
        with self.patch_git(hook):
            r = self.assertFailed(True, "index locked")
        self.assertEqual(r["error"], "git update-index failed: index locked")
        self.assertRestored(old)

    def test_crash_mid_rebase_aborts_our_rebase(self):
        old = self.conflicted_lane()
        with mock.patch.object(sy, "resolve_path", side_effect=KeyError("boom")):
            self.assertFailed(True, "KeyError")
        self.assertRestored(old)

    def test_crash_mid_rebase_whose_abort_fails_says_so(self):
        self.conflicted_lane()
        with mock.patch.object(sy, "resolve_path", side_effect=KeyError("boom")), \
                self.patch_git(lambda a: done() if a[:2] == ("rebase", "--abort") else None):
            r = self.assertFailed(False, "KeyError")
        self.assertIn("left: rebase in progress", r["error"])

    def test_crash_before_the_sync_starts(self):
        old = self.conflicted_lane()
        with mock.patch.object(sy, "sync_attempt", side_effect=ValueError("early")):
            self.assertFailed(True, "ValueError: early")
        self.assertRestored(old)

    def test_crash_outside_the_sync_attempt_is_json_with_exit_3(self):
        old = self.conflicted_lane()
        with mock.patch.object(sy, "landed_context", side_effect=AttributeError("bad shape")):
            self.assertFailed(True, "AttributeError: bad shape")
        self.assertRestored(old)
        with mock.patch.object(sy, "read_setup", side_effect=TypeError("early")):
            self.assertFailed(True, "TypeError: early", "--setup", "x")

    def test_restored_is_unknown_when_the_check_itself_fails(self):
        st = {"wt": os.path.join(self.tmp, "gone"), "old_head": "abc", "ref": None}
        self.assertIsNone(sy.restored_after_crash(st))

    def test_merge_file_crash(self):
        with mock.patch.object(sy, "git", return_value=done(255, err=b"oops")):
            with self.assertRaises(sy.GitFailed):
                sy.merge_file(b"a\n", b"a\n", b"a\n")


# --------------------------------------------------------------- pure logic

M = sy.MARKER


def conflict(landed, base, mine):
    return (b"<" * M + b" landed\n" + landed + b"|" * M + b" base\n" + base + b"=" * M + b"\n"
            + mine + b">" * M + b" branch\n")


class Parsing(unittest.TestCase):
    def test_parse_merge_splits_same_and_conflict_chunks(self):
        text = b"a\n" + conflict(b"L\n", b"", b"T\n") + b"z\n"
        self.assertEqual(sy.parse_merge(text),
                         [("same", [b"a\n"]), ("conflict", [b"L\n"], [], [b"T\n"]), ("same", [b"z\n"])])

    def test_parse_merge_rejects_an_unterminated_hunk(self):
        with self.assertRaises(ValueError):
            sy.parse_merge(b"<" * M + b" landed\nL\n")

    def test_marker_text_outside_its_state_is_content(self):
        stray = b"=" * M + b"\n"
        self.assertEqual(sy.parse_merge(stray), [("same", [stray])])

    def test_split_around(self):
        self.assertEqual(sy.split_around([b"a"], []), ([b"a"], []))
        self.assertEqual(sy.split_around([b"p", b"x", b"q"], [b"x"]), ([b"p"], [b"q"]))
        self.assertIsNone(sy.split_around([b"x", b"x"], [b"x"]))
        self.assertIsNone(sy.split_around([b"y"], [b"x"]))

    def test_resolve_hunks_keeps_base_block_and_orders_landed_first(self):
        chunks = [("same", [b"s\n"]),
                  ("conflict", [b"L1\n", b"B\n", b"L2\n"], [b"B\n"], [b"T1\n", b"B\n", b"T2\n"])]
        self.assertEqual(sy.resolve_hunks(chunks, True), (b"s\nL1\nT1\nB\nL2\nT2\n", None))

    def test_resolve_hunks_rejects_a_changed_base_line(self):
        content, reason = sy.resolve_hunks([("conflict", [b"B2\n"], [b"B\n"], [b"B\nT\n"])], True)
        self.assertIsNone(content)
        self.assertIn("changed or removed", reason)

    def test_shared_lines_are_rejected_unless_blank_or_punctuation(self):
        hunk = [("conflict", [b"\n", b"---\n", b"x = 1\n"], [], [b"\n", b"---\n", b"  x = 1  \n"])]
        self.assertEqual(sy.resolve_hunks(hunk, True), (None, "both sides added the line 'x = 1'"))
        ok = [("conflict", [b"\n", b"---\n", b"a\n"], [], [b"\n", b"---\n", b"b\n"])]
        self.assertEqual(sy.resolve_hunks(ok, True)[0], b"\n---\na\n\n---\nb\n")
        self.assertEqual(sy.resolve_hunks(hunk, False)[1], None)


class ResolveText(unittest.TestCase):
    def merge(self, text):
        return lambda landed, base, mine: text

    def test_add_only_prose_resolves(self):
        out = sy.resolve_text("a.md", b"a\nL\n", b"a\n", b"a\nT\n",
                              self.merge(b"a\n" + conflict(b"L\n", b"", b"T\n")))
        self.assertEqual(out, (b"a\nL\nT\n", None))

    def test_refusals_before_merging(self):
        cases = {
            "binary": (b"a\0\n", b"a\n", b"a\n"),
            "no newline at end of file": (b"a\n", b"a", b"a\n"),
            "contains conflict-marker lines": (b"a\n" + b"|" * M + b"\n", b"a\n", b"a\n"),
        }
        for reason, blobs in cases.items():
            self.assertEqual(sy.resolve_text("a.md", *blobs, merge=None), (None, reason))

    def test_empty_blob_is_allowed(self):
        out = sy.resolve_text("a.md", b"L\n", b"", b"T\n", self.merge(conflict(b"L\n", b"", b"T\n")))
        self.assertEqual(out, (b"L\nT\n", None))

    def test_files_off_the_allowlist(self):
        for path in ("x.py", "Makefile", ".env.example", "pnpm-lock.yaml", "yarn.lock",
                     "package-lock.json", "history.py", "requirements.txt"):
            self.assertIn("allowlist", sy.resolve_text(path, b"", b"", b"", merge=None)[1], path)

    def test_cargo_lock_checks_run_after_resolution(self):
        base = cargo_with().encode()
        landed, mine = cargo_with(cargo_pkg("bbb")).encode(), cargo_with(cargo_pkg("bbb")).encode()
        merged = cargo_with(cargo_pkg("bbb"), cargo_pkg("bbb")).encode()
        out = sy.resolve_text("Cargo.lock", landed, base, mine, self.merge(merged))
        self.assertEqual(out, (None, "Cargo.lock would list a package twice"))


class Allowlist(unittest.TestCase):
    def test_file_kind(self):
        for path in ("README.md", "docs/a.markdown", "x.rst", "y.adoc", "z.asciidoc", "CHANGELOG",
                     "changelog.md", "CHANGES.txt", "HISTORY.rst", "NEWS", "RELEASE_NOTES.md"):
            self.assertEqual(sy.file_kind(path), "prose", path)
        self.assertEqual(sy.file_kind("sub/Cargo.lock"), "cargo-lock")
        for path in ("app.py", "notes.txt", "NEWS.py", "CHANGELOG.json", "Cargo.toml"):
            self.assertIsNone(sy.file_kind(path), path)

    def test_cargo_lock_reason(self):
        enc = lambda *p: cargo_with(*p).encode()  # noqa: E731
        base = enc()
        self.assertIsNone(sy.cargo_lock_reason(enc(cargo_pkg("bbb"), cargo_pkg("ccc")),
                                               enc(cargo_pkg("bbb")), base, enc(cargo_pkg("ccc"))))
        self.assertIn("doesn't parse", sy.cargo_lock_reason(b"[[package]\n", base, base, base))
        self.assertIn("doesn't parse", sy.cargo_lock_reason(b"package = 1\n", base, base, base))
        self.assertIn("no longer be sorted", sy.cargo_lock_reason(
            enc(cargo_pkg("ccc"), cargo_pkg("bbb")), enc(cargo_pkg("ccc")), base, enc(cargo_pkg("bbb"))))
        self.assertIn("both sides added package serde", sy.cargo_lock_reason(
            enc(cargo_pkg("serde", "1"), cargo_pkg("serde", "2")), enc(cargo_pkg("serde", "1")), base,
            enc(cargo_pkg("serde", "2"))))
        # A second version that only one side adds is fine (Cargo allows several versions).
        two = enc(cargo_pkg("serde", "1"))
        self.assertIsNone(sy.cargo_lock_reason(
            enc(cargo_pkg("bbb"), cargo_pkg("serde", "1"), cargo_pkg("serde", "2")),
            enc(cargo_pkg("bbb"), cargo_pkg("serde", "1")), two, enc(cargo_pkg("serde", "1"), cargo_pkg("serde", "2"))))


class Helpers(unittest.TestCase):
    def test_stage_reason_in_a_rebase_and_a_merge(self):
        f = ("100644", "x")
        self.assertIsNone(sy.stage_reason({1: f, 2: f, 3: f}, 2, 3))
        ex = ("100755", "x")
        self.assertIsNone(sy.stage_reason({1: ex, 2: ex, 3: ex}, 2, 3))
        self.assertEqual(sy.stage_reason({2: f, 3: f}, 2, 3), "added on both sides")
        self.assertIn("this branch deleted", sy.stage_reason({1: f, 2: f}, 2, 3))
        self.assertIn("landed side deleted", sy.stage_reason({1: f, 2: f}, 3, 2))
        self.assertIn("landed side deleted", sy.stage_reason({1: f, 3: f}, 2, 3))
        self.assertIn("this branch deleted", sy.stage_reason({1: f, 3: f}, 3, 2))
        self.assertIn("rename", sy.stage_reason({2: f}, 2, 3))
        self.assertEqual(sy.stage_reason({1: f, 2: ex, 3: f}, 2, 3), "file mode changed")
        link = ("120000", "x")
        self.assertEqual(sy.stage_reason({1: link, 2: link, 3: link}, 2, 3), "symlink or submodule")

    def test_git_version_ok(self):
        self.assertTrue(sy.git_version_ok("git version 2.54.0 (Apple Git-157)"))
        self.assertTrue(sy.git_version_ok("git version 2.38.0"))
        self.assertFalse(sy.git_version_ok("git version 2.37.9"))
        self.assertFalse(sy.git_version_ok("git version 1.99.0"))
        self.assertFalse(sy.git_version_ok("garbage"))

    def test_issue_refs(self):
        body = "Refs #3. Closes #4, fixes: #5\nresolved #6 and fixed #7, close #4. See #8. prefix#9"
        self.assertEqual(sy.issue_refs(body), [3, 4, 5, 6, 7])
        self.assertEqual(sy.issue_refs(None), [])

    def test_pr_from_git(self):
        merge = {"subject": "Merge pull request #12 from a/b", "parents": ["p", "q"], "body": "\nTitle\n"}
        self.assertEqual(sy.pr_from_git(merge), (12, "Title"))
        self.assertEqual(sy.pr_from_git(dict(merge, body="")), (12, merge["subject"]))
        self.assertEqual(sy.pr_from_git(dict(merge, parents=["p"])), (None, merge["subject"]))
        squash = {"subject": "Add thing (#13)", "parents": ["p"], "body": ""}
        self.assertEqual(sy.pr_from_git(squash), (13, "Add thing"))
        self.assertEqual(sy.pr_from_git(dict(squash, subject="plain")), (None, "plain"))

    def test_repo_name_sources(self):
        with mock.patch.object(sy, "git", return_value=done(out=b"https://github.com/o/n.git\n")):
            self.assertEqual(sy.repo_name("wt", {"repo": {"name": "s/t"}}), ("s/t", None))
            self.assertEqual(sy.repo_name("wt", {"repo": {}}), ("o/n", None))
            self.assertEqual(sy.repo_name("wt", None), ("o/n", None))
        with mock.patch.object(sy, "git", return_value=done(out=b"ssh://git@github.com/o/n\n")):
            self.assertEqual(sy.repo_name("wt", {}), ("o/n", None))
        with mock.patch.object(sy, "git", return_value=done(code=2)):
            self.assertIn("origin is unset", sy.repo_name("wt", None)[1])

    def test_gh_json_errors(self):
        run = sy.subprocess.run
        with tempfile.TemporaryDirectory() as empty, mock.patch.dict(os.environ, {"PATH": empty}):
            with self.assertRaisesRegex(sy.GhError, "not found"):
                sy.gh_json("api", "x")
        cases = [
            (subprocess.CompletedProcess([], 0, "<html>", ""), "non-JSON", False),
            (subprocess.CompletedProcess([], 1, "", "gh: Not Found (HTTP 404)"), "HTTP 404", True),
            (subprocess.CompletedProcess([], 1, "", "HTTP 401: Bad credentials"), "401", False),
            (subprocess.TimeoutExpired("gh", 60), "timed out", False),
        ]
        for result, fragment, missing in cases:
            kw = {"side_effect": result} if isinstance(result, Exception) else {"return_value": result}
            with mock.patch.object(sy.subprocess, "run", **kw):
                with self.assertRaisesRegex(sy.GhError, fragment) as cm:
                    sy.gh_json("api", "x")
            self.assertEqual(cm.exception.missing, missing)
        self.assertIs(sy.subprocess.run, run)

    def test_tail_accepts_text_and_bytes(self):
        self.assertEqual(sy.tail(b" x \n"), "x")
        self.assertEqual(sy.tail("y" * 500), "y" * 400)


class Entrypoint(unittest.TestCase):
    def test_runs_as_a_script_and_exits_with_its_code(self):
        buf = io.StringIO()
        with mock.patch.object(sys, "argv", ["sync.py", "--worktree", ".", "--base", "main"]), \
                contextlib.redirect_stdout(buf), self.assertRaises(SystemExit) as cm:
            runpy.run_path(SCRIPT, run_name="__main__")
        self.assertEqual(cm.exception.code, 2)
        report = json.loads(buf.getvalue())
        self.assertEqual(report["kind"], "refused")
        self.assertEqual(set(report), {
            "kind", "method", "branch", "detached", "old_head", "old_base", "target", "new_head",
            "merge_tree", "resolved", "conflicted", "stopped_at", "rebase_command", "merge_command",
            "push_command", "landed", "error", "restored"})

    def test_executable_with_a_python_shebang(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK))
        with open(SCRIPT) as f:
            self.assertEqual(f.readline(), "#!/usr/bin/env python3\n")


if __name__ == "__main__":
    unittest.main()
