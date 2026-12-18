#!/usr/bin/env python3
"""Wait for CI on one exact commit, then wake the agent that asked, through Paseo.

The merger pushes a PR's branch, starts this for the exact head SHA and ends
its turn. `start` detaches a watcher at once (new session, so it outlives the
caller's tool call and turn), prints one line and exits 0. The watcher polls
GitHub and, when CI ends, sends the agent one queued message:

  paseo send <agent> --behavior queue --no-wait --prompt "<message>"

The message is one line:
  ci_wait: <repo> PR #<N> <sha>: green (<n> checks)
  ci_wait: <repo> PR #<N> <sha>: red: <check>, <check> (cancelled), ...
  ci_wait: <repo> PR #<N> <sha>: no CI (nothing reported on this SHA within 5m)
  ci_wait: <repo> PR #<N> <sha>: timeout (2h; still pending: <check>, ...)
  ci_wait: <repo> PR #<N> <sha>: error (<what failed>; log <path>)
plus "; PR head is now <sha>" when the PR moved on while CI ran.

What counts as CI: every check run (Checks API), every commit status (legacy
combined status API) and every GitHub Actions workflow run on that exact SHA,
never "the latest run on the branch".
  - Re-runs: the check-runs API keeps the latest run per (check suite, name).
    A re-run attempt reuses its workflow run's suite, so it replaces the
    original. A second workflow run on the same SHA (PR reopened,
    workflow_dispatch) gets a new suite, so only the newest workflow run per
    workflow and event counts, and check runs from older runs' suites are
    dropped.
  - A check run passes on success, neutral or skipped (what branch protection
    accepts). Any other conclusion fails it: failure, timed_out, cancelled,
    action_required, startup_failure, stale, or none. A commit status passes
    on success and fails on failure or error. A workflow run that ends
    without passing and has no failed check of its own (startup_failure, for
    one) fails as "workflow <name> (<conclusion>)".
  - Open: a check run or status not complete, a newest workflow run not
    completed (requested, queued, pending, waiting, in_progress: a run held
    by `concurrency:` or a runner backlog stays open however long it waits),
    or another app's check suite that has runs and isn't complete. Other
    apps' suites with no runs are ignored: apps that subscribe to every push
    leave those queued forever.
  - Green: nothing open, nothing failed, on two polls in a row with the same
    results, and an Actions workflow run has been seen on the SHA, or
    --no-ci-after has passed with none (a fast status from another app can
    finish before Actions has created its run).
  - Red: nothing open and something failed (with --fail-fast: as soon as
    anything fails).
  - No CI: nothing at all on the SHA within --no-ci-after (a workflow
    filtered to the base branch never runs on PRs into wave/* branches).
  - Timeout: not finished within --timeout.
  - Error: the GitHub API kept failing (3 straight 401/403/404/422 answers,
    or other failures for longer than --error-window; a shorter failure is
    retried with backoff, and rate-limit answers wait for the reset), or
    more than 1000 check runs, statuses or workflow runs on the SHA (too
    many to judge, so it says so instead of judging part of them).

Polling rate: as often as the token's REST budget allows, keeping a reserve
for the other agents that share it. A poll is 3 calls (4 when it checks
suites), sent as conditional requests: an unchanged answer is a 304, which
GitHub doesn't count. The interval spreads 1/10 of the budget left above a
20% reserve over the time until the limit resets, clamped to
[--min-interval, --max-interval]. Under the reserve it waits for the reset.

Usage:
  ci_wait.py start --pr N --sha SHA [--repo OWNER/NAME] [--setup FILE]
                   [--agent ID] [--no-ci-after S] [--timeout S]
                   [--min-interval S] [--max-interval S] [--error-window S]
                   [--fail-fast] [--foreground] [--no-wake]
  ci_wait.py status [WATCH_ID] [--setup FILE]

  --repo     defaults to the setup file's repo.name.
  --agent    defaults to $PASEO_AGENT_ID; start refuses without one unless
             --no-wake.
  --setup    puts the watch files under <setup file's dir>/ci_wait/, else
             under ${XDG_CACHE_HOME:-~/.cache}/paseo-orchestration/ci_wait/.
             status needs the same --setup as start.
  --foreground  runs the watch in this process (tests, debugging), prints the
                message and exits with the result's code.
  --no-wake  prints the message instead of sending it.
  Defaults: --no-ci-after 300, --timeout 7200, --min-interval 10,
  --max-interval 300, --error-window 600 (seconds).

start prints one line: `ci_wait started: id=<watch-id> log=<path>`, or
`ci_wait already running: id=... log=...` when a live watch for the same repo,
PR, SHA and agent exists (no second watcher). Each watch has <id>.json (state)
and <id>.log (everything the watcher did) in the watch directory. status
prints one watch as one JSON object, or with no WATCH_ID every watch, one
JSON object per line.

Waking: before every attempt it inspects the agent, and never messages one
that's archived (a message would revive it) or gone. If `paseo send` fails
it's retried after 5s, 20s and 60s, then every 5 minutes until --timeout
has passed, and every attempt is logged. A send that timed out but got
through is retried too, so the agent can get the line twice (roles ignore
a duplicate: roles/common.md). Once a result exists the watcher ignores
SIGTERM and every state save is best-effort, so neither stops the wake. A
crash or SIGTERM before the result still wakes the agent, with an error.

Watch file fields other tools may rely on (stable):
  status     "starting" | "running" | "waking" (result reached, wake being
             sent) | "done". The `status` command reports "dead" instead for a
             watch that isn't done and whose watcher process is gone (pid
             missing, or reused by another process: pidStart differs).
  result     null until CI ends, then "green" | "red" | "no CI" | "timeout" |
             "error".
  message    the wake line, once there's a result.
  delivered  false from the result until the wake succeeds; stays false if
             it gave up or skipped the wake.
  skipped    why the wake wasn't sent (the agent was archived or gone);
             absent otherwise.
  agent, pr, sha, repo, pid, pidStart (`ps -o lstart=` of the watcher),
  createdAt, finishedAt, lastPoll, log.
So: a dead watch needs a new watcher or a manual wake; a result with
delivered false and status "done" or "dead" means the agent was never woken.

Exit codes: 0 started / already running / green (foreground) / status shown |
2 bad input (no agent, bad SHA, no repo, unreadable setup, unknown watch) |
3 red | 4 no CI | 5 timeout | 6 GitHub API error (3-6 in --foreground only) |
7 result reached but the wake message wasn't delivered (foreground) |
8 couldn't start the watcher.
"""
import argparse
import datetime
import json
import os
import re
import signal
import subprocess
import sys
import time
import traceback

DEFAULTS = {"no_ci_after": 300, "timeout": 7200, "min_interval": 10,
            "max_interval": 300, "error_window": 600}
CHECK_PASS = {"success", "neutral", "skipped"}
ACTIONS = "github-actions"
RESERVE_FRACTION = 0.2   # of the limit, left for everyone else
RESERVE_MIN = 100
SHARE = 0.1              # of the budget above the reserve that one watch spends
NO_RATE_INTERVAL = 30    # before the first answer with rate headers
STARTING_GRACE = 60      # a watch not running this long after start never started
FATAL_HTTP = {401, 403, 404, 422}
FATAL_AFTER = 3
ERROR_BACKOFF = (15, 30, 60, 120, 300)
WAKE_RETRY_DELAYS = (5, 20, 60)
WAKE_RETRY_EVERY = 300
MAX_PAGES = 10
MAX_NAMES = 10
SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
RESULT_CODES = {"green": 0, "red": 3, "no CI": 4, "timeout": 5, "error": 6}
STATUS_KEYS = ("id", "status", "result", "message", "delivered", "repo", "pr", "sha", "agent",
               "createdAt", "finishedAt", "lastPoll", "log")


class Refuse(Exception):
    """Bad input; nothing was started."""


class ApiError(Exception):
    """A GitHub call failed. `wait` is set when it was a rate-limit answer."""

    def __init__(self, message, status=0, wait=None, fatal=None):
        super().__init__(message)
        self.status = status
        self.wait = wait
        self.fatal = status in FATAL_HTTP if fatal is None else fatal


class TooMany(Exception):
    """More items on the SHA than MAX_PAGES pages; judging part of them would lie."""


class Stopped(Exception):
    """The watcher got SIGTERM."""


# ---------------------------------------------------------------- small helpers

def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text):
    try:
        return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def human(seconds):
    """300 -> 5m, 7200 -> 2h, 825 -> 13m45s, 0 -> 0s."""
    seconds = int(seconds)
    parts = [(seconds // 3600, "h"), (seconds % 3600 // 60, "m"), (seconds % 60, "s")]
    return "".join(f"{n}{unit}" for n, unit in parts if n) or "0s"


def names(items):
    if len(items) <= MAX_NAMES:
        return ", ".join(items)
    return ", ".join(items[:MAX_NAMES]) + f", +{len(items) - MAX_NAMES} more"


def write_json(path, data):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def pid_alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # exists, owned by someone else
        return True
    return True


def proc_start(pid, runner=subprocess.run):
    """The process's start time as `ps` prints it, or None. Tells a reused pid apart."""
    try:
        proc = runner(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return (proc.stdout or "").strip() or None


# ----------------------------------------------------------------- GitHub API

def parse_http(text):
    """Split `gh api -i` output into (status, lowercased headers, body)."""
    if not text.startswith("HTTP/"):
        return 0, {}, text
    m = re.search(r"\r?\n\r?\n", text)
    head, body = (text[:m.start()], text[m.end():]) if m else (text, "")
    lines = head.splitlines()
    try:
        status = int(lines[0].split()[1])
    except (IndexError, ValueError):
        status = 0
    headers = {}
    for line in lines[1:]:
        name, sep, value = line.partition(":")
        if sep:
            headers[name.strip().lower()] = value.strip()
    return status, headers, body


def as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class GitHub:
    """Reads CI state for one repo through `gh api`. `runner` is the one shell-out.

    Every GET is conditional once we have its ETag. `gh api` exits 1 on a 304
    with an empty body; we answer from the cached copy, and a 304 isn't
    counted in `calls` because GitHub doesn't count it against the limit.
    """

    def __init__(self, repo, clock=time.time, runner=subprocess.run):
        self.repo = repo
        self.clock = clock
        self.runner = runner
        self.calls = 0
        self.rate = None  # (limit, remaining, reset epoch)
        self.cache = {}   # path -> (etag, data)

    def get(self, path):
        argv = ["gh", "api", "-i", path]
        cached = self.cache.get(path)
        if cached:
            argv += ["-H", f"If-None-Match: {cached[0]}"]
        try:
            proc = self.runner(argv, capture_output=True, text=True, encoding="utf-8", timeout=60)
        except FileNotFoundError:
            raise ApiError("gh not found on PATH", fatal=True)
        except subprocess.TimeoutExpired:
            raise ApiError(f"gh api {path} timed out after 60s")
        status, headers, body = parse_http(proc.stdout or "")
        limit, remaining = as_int(headers.get("x-ratelimit-limit")), as_int(headers.get("x-ratelimit-remaining"))
        reset = as_int(headers.get("x-ratelimit-reset"))
        if limit and remaining is not None and reset:
            self.rate = (limit, remaining, reset)
        if status == 304 and cached:
            return cached[1]
        self.calls += 1
        if proc.returncode == 0 and 200 <= status < 300:
            try:
                data = json.loads(body)
            except ValueError:
                raise ApiError(f"unreadable JSON from {path}", status=status)
            if headers.get("etag"):
                self.cache[path] = (headers["etag"], data)
            return data
        detail = (proc.stderr or "").strip().splitlines()
        message = f"HTTP {status}" if status else "no response"
        message += f" from {path}" + (f": {detail[-1]}" if detail else "")
        retry_after = as_int(headers.get("retry-after"))
        if status in (403, 429) and (retry_after is not None or remaining == 0
                                     or "rate limit" in (body + (proc.stderr or "")).lower()):
            if retry_after is None:
                retry_after = max(60, (reset or 0) - int(self.clock()) + 5)
            raise ApiError(message, status=status, wait=retry_after)
        raise ApiError(message, status=status)

    def paged(self, path, key):
        sep = "&" if "?" in path else "?"
        items, total = [], 0
        for page in range(1, MAX_PAGES + 1):
            data = self.get(f"{path}{sep}per_page=100&page={page}")
            batch = data.get(key) or []
            total = data.get("total_count") or 0
            items.extend(batch)
            if not batch or len(items) >= total:
                return items
        raise TooMany(f"{total} {key.replace('_', ' ')} on this SHA; can't judge more than {len(items)}")

    def workflow_runs(self, sha):
        return self.paged(f"repos/{self.repo}/actions/runs?head_sha={sha}", "workflow_runs")

    def check_runs(self, sha):
        return self.paged(f"repos/{self.repo}/commits/{sha}/check-runs", "check_runs")

    def statuses(self, sha):
        return self.paged(f"repos/{self.repo}/commits/{sha}/status", "statuses")

    def suites(self, sha):
        return self.paged(f"repos/{self.repo}/commits/{sha}/check-suites", "check_suites")

    def pr_head(self, pr):
        return ((self.get(f"repos/{self.repo}/pulls/{pr}").get("head") or {}).get("sha"))


# ----------------------------------------------------------------- pure logic

class Verdict:
    def __init__(self, passed, failed, pending, open_runs, actions_seen, fingerprint, suites_checked=False):
        self.passed, self.failed, self.pending = passed, failed, pending
        self.open, self.actions_seen = open_runs, actions_seen
        self.fingerprint, self.suites_checked = fingerprint, suites_checked

    @property
    def total(self):
        return self.passed + len(self.failed) + len(self.pending)

    @property
    def busy(self):
        return bool(self.pending or self.open)

    def summary(self):
        return (f"{self.passed} passed, {len(self.failed)} failed, {len(self.pending)} pending, "
                f"{len(self.open)} workflows/suites open")


def newest_runs(workflow_runs):
    """The newest workflow run per (workflow, event); re-run attempts keep their run's id."""
    newest = {}
    for wr in workflow_runs:
        key = (wr.get("workflow_id"), wr.get("event"))
        if key not in newest or (wr.get("id") or 0) > (newest[key].get("id") or 0):
            newest[key] = wr
    return list(newest.values())


def evaluate(runs, statuses, workflow_runs, suites=None):
    """Classify everything on the SHA. `suites` None = not fetched this poll."""
    current = newest_runs(workflow_runs)
    current_suites = {wr.get("check_suite_id") for wr in current}
    stale_suites = {wr.get("check_suite_id") for wr in workflow_runs} - current_suites
    passed, failed, pending, failed_suites, seen = 0, [], [], set(), []
    for run in runs:
        suite_id = (run.get("check_suite") or {}).get("id")
        if suite_id in stale_suites:
            continue
        name, conclusion = run.get("name") or "?", run.get("conclusion")
        seen.append(("run", run.get("id"), name, run.get("status"), conclusion))
        if run.get("status") != "completed":
            pending.append(name)
        elif conclusion in CHECK_PASS:
            passed += 1
        else:
            failed.append(name if conclusion == "failure" else f"{name} ({conclusion or 'no conclusion'})")
            failed_suites.add(suite_id)
    for status in statuses:
        name, state = status.get("context") or "?", status.get("state")
        seen.append(("status", None, name, state, None))
        if state == "success":
            passed += 1
        elif state == "pending":
            pending.append(name)
        else:
            failed.append(name if state == "failure" else f"{name} ({state})")
    open_runs = []
    for wr in current:
        name, conclusion = f"workflow {wr.get('name') or '?'}", wr.get("conclusion")
        seen.append(("workflow", wr.get("id"), name, wr.get("status"), conclusion))
        if wr.get("status") != "completed":
            open_runs.append(name)
        elif conclusion not in CHECK_PASS and wr.get("check_suite_id") not in failed_suites:
            failed.append(f"{name} ({conclusion or 'no conclusion'})")
    for suite in suites or []:
        slug = (suite.get("app") or {}).get("slug") or "?"
        if (slug != ACTIONS and suite.get("status") != "completed"
                and (suite.get("latest_check_runs_count") or 0) > 0):
            open_runs.append(f"suite {slug}")
    return Verdict(passed, failed, pending, open_runs, bool(workflow_runs),
                   tuple(sorted(seen, key=repr)), suites is not None)


def next_interval(rate, now, calls, cfg):
    """Seconds to the next poll that keeps us inside our share of the budget."""
    if rate is None:
        return max(cfg["min_interval"], NO_RATE_INTERVAL)
    limit, remaining, reset = rate
    reset_in = max(1, reset - now)
    usable = remaining - max(RESERVE_MIN, RESERVE_FRACTION * limit)
    if usable <= calls:
        return reset_in + 5
    interval = reset_in * calls / (usable * SHARE)
    return min(cfg["max_interval"], max(cfg["min_interval"], interval))


# -------------------------------------------------------------------- watcher

class Watcher:
    """Polls until CI on the SHA ends. Everything time-related is injectable."""

    def __init__(self, cfg, api, clock=time.time, sleep=time.sleep, log=print, save=None):
        self.cfg, self.api = cfg, api
        self.clock, self.sleep, self.log = clock, sleep, log
        self.save = save or (lambda progress: None)
        self.green_seen = None  # fingerprint of the last poll that looked green

    def poll(self):
        sha = self.cfg["sha"]
        # Workflow runs first: any check run fetched after them belongs to a run we know or a newer one.
        workflow_runs = self.api.workflow_runs(sha)
        runs, statuses = self.api.check_runs(sha), self.api.statuses(sha)
        v = evaluate(runs, statuses, workflow_runs)
        if v.total and not v.busy:
            v = evaluate(runs, statuses, workflow_runs, self.api.suites(sha))
        return v

    def decide(self, v, now, no_ci_at):
        """Return (result, detail) when CI has ended, else None."""
        cfg = self.cfg
        if v.failed and (cfg["fail_fast"] or not v.busy):
            return "red", names(v.failed)
        looks_green = (not v.busy and not v.failed and (v.total or v.actions_seen)
                       and (v.actions_seen or now >= no_ci_at))
        if not looks_green:
            self.green_seen = None
        elif self.green_seen == v.fingerprint:
            return "green", f"{v.total} check" + ("" if v.total == 1 else "s")
        else:
            self.green_seen = v.fingerprint  # confirm on the next poll
        if not v.total and not v.actions_seen and not v.open and now >= no_ci_at:
            return "no CI", f"nothing reported on this SHA within {human(cfg['no_ci_after'])}"
        return None

    def run(self):
        cfg = self.cfg
        start = self.clock()
        no_ci_at, deadline = start + cfg["no_ci_after"], start + cfg["timeout"]
        errors, error_since, last = 0, None, None
        while True:
            now = self.clock()
            calls_before = self.api.calls
            try:
                last = self.poll()
            except TooMany as exc:
                return "error", str(exc)
            except ApiError as exc:
                if exc.wait is not None:
                    wait = exc.wait
                    self.log(f"rate limited ({exc}); waiting {wait}s")
                else:
                    errors += 1
                    error_since = now if error_since is None else error_since
                    self.log(f"GitHub error {errors} ({exc})")
                    if (exc.fatal and errors >= FATAL_AFTER) or (
                            not exc.fatal and errors >= FATAL_AFTER and now - error_since >= cfg["error_window"]):
                        return "error", f"GitHub API failing for {human(now - error_since)}: {exc}"
                    wait = ERROR_BACKOFF[min(errors, len(ERROR_BACKOFF)) - 1]
            else:
                errors, error_since = 0, None
                outcome = self.decide(last, now, no_ci_at)
                if outcome:
                    self.log(f"done: {outcome[0]} ({last.summary()})")
                    return outcome
                wait = next_interval(self.api.rate, now, max(1, self.api.calls - calls_before), cfg)
                rate = self.api.rate
                confirming = "; green, confirming" if self.green_seen else ""
                self.log(f"poll: {last.summary()}{confirming}; rate {rate[1] if rate else '?'} left; "
                         f"next in {wait:.0f}s")
                self.save({"at": iso(now), "summary": last.summary(),
                           "rateRemaining": rate[1] if rate else None, "nextPollIn": round(wait)})
            if now >= deadline:
                pending = (last.pending + last.open) if last else []
                detail = human(cfg["timeout"]) + (f"; still pending: {names(pending)}" if pending else "")
                return "timeout", detail
            targets = [t for t in (no_ci_at, deadline) if t > now]
            self.sleep(max(1, min([wait] + [t - now for t in targets])))


# ----------------------------------------------------------------- wake / state

def wake_delays(give_up_after):
    """0, 5, 20, 60, then every WAKE_RETRY_EVERY until give_up_after seconds have been waited."""
    delays, total = [0, *WAKE_RETRY_DELAYS], sum(WAKE_RETRY_DELAYS)
    while total + WAKE_RETRY_EVERY <= give_up_after:
        delays.append(WAKE_RETRY_EVERY)
        total += WAKE_RETRY_EVERY
    return delays


def paseo(args, runner=subprocess.run):
    """(ok, stdout or the error). PASEO_AGENT_ID is dropped from the child's env: it's the
    caller's own ID, and paseo would present the message as sent by the agent to itself."""
    env = {k: v for k, v in os.environ.items() if k != "PASEO_AGENT_ID"}
    try:
        proc = runner(["paseo", *args], capture_output=True, text=True, encoding="utf-8", timeout=60, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if proc.returncode == 0:
        return True, proc.stdout or ""
    return False, (proc.stderr or proc.stdout or "").strip() or f"exit {proc.returncode}"


def check_agent(agent, runner=subprocess.run):
    """("ok" | "archived" | "gone" | "error", detail)."""
    ok, out = paseo(["inspect", agent, "--json"], runner)
    if not ok:
        if "AGENT_NOT_FOUND" in out:
            return "gone", "the agent isn't in Paseo any more"
        return "error", f"paseo inspect: {out[:200]}"
    try:
        data = json.loads(out)
    except ValueError:
        return "error", "paseo inspect: bad JSON"
    if not isinstance(data, dict):
        return "error", "paseo inspect: expected a JSON object"
    if data.get("Archived"):
        return "archived", "the agent is archived, and a message would revive it"
    return "ok", None


def send_wake(agent, message, log, sleep=time.sleep, give_up_after=DEFAULTS["timeout"], runner=subprocess.run):
    """`paseo send`, retried with backoff, never to an archived or gone agent.

    Returns ("delivered", None), ("skipped", why) or ("failed", the last error).
    """
    error = None
    for attempt, delay in enumerate(wake_delays(give_up_after), start=1):
        if delay:
            sleep(delay)
        kind, detail = check_agent(agent, runner)
        if kind in ("archived", "gone"):
            log(f"not waking {agent}: {detail}")
            return "skipped", detail
        if kind == "ok":
            ok, out = paseo(["send", agent, "--behavior", "queue", "--no-wait", "--prompt", message], runner)
            if ok:
                log(f"woke {agent} (attempt {attempt})")
                return "delivered", None
            detail = f"paseo send: {out}"
        error = detail
        log(f"wake attempt {attempt} failed: {error}")
    return "failed", error


def watch_dir(setup):
    if setup:
        return os.path.join(os.path.dirname(os.path.abspath(setup)), "ci_wait")
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(cache, "paseo-orchestration", "ci_wait")


def repo_from_setup(setup):
    try:
        data = read_json(setup)
    except (OSError, ValueError) as exc:
        raise Refuse(f"can't read setup file {setup}: {exc}")
    name = (data.get("repo") or {}).get("name") if isinstance(data, dict) else None
    if not name:
        raise Refuse(f"setup file {setup} has no repo.name")
    return name


def watch_alive(state, now):
    """Not done, and its watcher is running (same pid and start time), or it started under
    STARTING_GRACE seconds ago and hasn't written its pid yet."""
    if state.get("status") == "done":
        return False
    if state.get("pid") is None:
        created = parse_iso(state.get("createdAt") or "")
        return state.get("status") == "starting" and created is not None and now - created < STARTING_GRACE
    if not pid_alive(state["pid"]):
        return False
    want = state.get("pidStart")
    got = proc_start(state["pid"]) if want else None
    return want is None or got is None or got == want


def read_watches(directory):
    """Every readable watch file in the directory, sorted by file name."""
    watches = []
    for entry in sorted(os.listdir(directory)):
        if entry.endswith(".json"):
            try:
                watches.append(read_json(os.path.join(directory, entry)))
            except (OSError, ValueError):
                continue
    return watches


def find_running(directory, repo, pr, sha, agent, now):
    for state in read_watches(directory):
        if ((state.get("repo"), state.get("pr"), state.get("sha"), state.get("agent")) == (repo, pr, sha, agent)
                and watch_alive(state, now)):
            return state
    return None


def create_state(directory, base, state):
    """Claim <base>.json (or <base>-2.json, ...) exclusively; returns the state with id and paths."""
    n = 1
    while True:
        wid = base if n == 1 else f"{base}-{n}"
        path = os.path.join(directory, f"{wid}.json")
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            n += 1
            continue
        os.close(fd)
        state = dict(state, id=wid, statePath=path, log=os.path.join(directory, f"{wid}.log"))
        write_json(path, state)
        return state


def message_for(state, result, detail, head=None):
    text = f"ci_wait: {state['repo']} PR #{state['pr']} {state['sha']}: {result}"
    if result == "red":
        text += f": {detail}"
    elif result == "error":
        text += f" ({detail}; log {state['log']})"
    else:
        text += f" ({detail})"
    if head and head != state["sha"]:
        text += f"; PR head is now {head}"
    return text


def run_watch(state_path, foreground=False, api=None, clock=time.time, sleep=time.sleep,
              wake=None, out=None):
    """Run one watch from its state file to the end. Returns the exit code.

    Once a result exists nothing may stop the wake: SIGTERM is ignored, the
    PR-head lookup can't raise, and state saves and log writes are
    best-effort (the watch directory may be gone, or the disk full).
    """
    state = read_json(state_path)
    wake = wake or send_wake
    out = out or sys.stdout
    try:
        log_fh = open(state["log"], "a", encoding="utf-8")
    except OSError:
        log_fh = None

    def log(line):
        stamped = f"{iso(clock())} {line}"
        if foreground:
            print(stamped, file=sys.stderr)
        try:
            log_fh.write(stamped + "\n")
            log_fh.flush()
        except (AttributeError, OSError):  # no log file, or it can't be written
            pass

    def save(**changes):
        state.update(changes)
        try:
            write_json(state_path, state)
        except OSError as exc:
            log(f"couldn't save state: {exc}")

    def on_term(signum, frame):
        raise Stopped()

    previous = signal.signal(signal.SIGTERM, on_term)
    try:
        try:
            save(status="running", pid=os.getpid(), pidStart=proc_start(os.getpid()))
            log(f"watching {state['repo']} PR #{state['pr']} {state['sha']} for agent {state['agent'] or '-'}")
            api = api or GitHub(state["repo"], clock=clock)
            watcher = Watcher(dict(state["config"], sha=state["sha"]), api, clock, sleep, log,
                              lambda progress: save(lastPoll=progress))
            result, detail = watcher.run()
        except Stopped:
            result, detail = "error", "watcher stopped by SIGTERM before CI ended"
        except Exception as exc:  # a crash must still wake the agent
            log(traceback.format_exc().rstrip())
            result, detail = "error", f"watcher crashed: {type(exc).__name__}: {exc}"
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        head = None
        if result in ("green", "red"):
            try:
                head = api.pr_head(state["pr"])
            except Exception as exc:  # only decorates the message
                log(f"couldn't read the PR head: {exc}")
        message = message_for(state, result, detail, head)
        log(f"result: {message}")
        save(status="waking" if state["wake"] else "done", result=result, message=message,
             finishedAt=iso(clock()), delivered=False)
        delivered, skipped = True, {}
        if state["wake"]:
            outcome, detail = wake(state["agent"], message, log, sleep, state["config"]["timeout"])
            delivered = outcome == "delivered"
            if outcome == "skipped":
                skipped = {"skipped": detail}
            elif not delivered:
                log("giving up: the agent was NOT woken")
        else:
            log("--no-wake: not sending")
        save(status="done", delivered=delivered, **skipped)
        if foreground:
            print(message, file=out)
        return RESULT_CODES[result] if delivered else 7
    finally:
        signal.signal(signal.SIGTERM, previous)
        if log_fh:
            log_fh.close()


# ------------------------------------------------------------------- commands

def cmd_start(a, spawn=subprocess.Popen, clock=time.time):
    sha = a.sha.strip().lower()
    if not SHA_RE.match(sha):
        raise Refuse(f"--sha must be a full 40- or 64-character commit SHA, got {a.sha!r}")
    repo = a.repo or (repo_from_setup(a.setup) if a.setup else None)
    if not repo or not re.match(r"^[\w.-]+/[\w.-]+$", repo):
        raise Refuse("need --repo OWNER/NAME or a --setup file with repo.name" + (f" (got {repo!r})" if repo else ""))
    agent = (a.agent or os.environ.get("PASEO_AGENT_ID") or "").strip()
    if not agent and not a.no_wake:
        raise Refuse("no agent to wake: pass --agent or run inside a Paseo agent ($PASEO_AGENT_ID)")
    if a.pr <= 0:
        raise Refuse("--pr must be a PR number")
    for key in DEFAULTS:
        if getattr(a, key) <= 0:
            raise Refuse(f"--{key.replace('_', '-')} must be positive")
    directory = watch_dir(a.setup)
    os.makedirs(directory, exist_ok=True)
    now = clock()
    existing = find_running(directory, repo, a.pr, sha, agent, now)
    if existing:
        print(f"ci_wait already running: id={existing['id']} log={existing['log']}")
        return 0
    config = {key: getattr(a, key) for key in DEFAULTS}
    config["fail_fast"] = a.fail_fast
    stamp = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    state = create_state(directory, f"pr{a.pr}-{sha[:7]}-{stamp}", {
        "repo": repo, "pr": a.pr, "sha": sha, "agent": agent, "wake": not a.no_wake,
        "config": config, "createdAt": iso(now), "status": "starting", "pid": None,
        "result": None, "delivered": None})
    if a.foreground:
        return run_watch(state["statePath"], foreground=True)
    try:
        with open(state["log"], "a", encoding="utf-8") as log_fh:
            spawn([sys.executable, os.path.abspath(__file__), "_watch", state["statePath"]],
                  stdin=subprocess.DEVNULL, stdout=log_fh, stderr=log_fh, close_fds=True,
                  start_new_session=True, cwd=directory)
    except OSError as exc:
        write_json(state["statePath"], dict(state, status="done", result="error",
                                            message=f"couldn't start the watcher: {exc}"))
        print(f"ci_wait: couldn't start the watcher: {exc}", file=sys.stderr)
        return 8
    print(f"ci_wait started: id={state['id']} log={state['log']}")
    return 0


def public_view(state, now):
    if state.get("status") != "done" and not watch_alive(state, now):
        state = dict(state, status="dead")
    return {k: state.get(k) for k in STATUS_KEYS if state.get(k) is not None}


def cmd_status(a, clock=time.time):
    directory = watch_dir(a.setup)
    if a.watch_id is None:
        watches = read_watches(directory) if os.path.isdir(directory) else []
        for state in watches:
            print(json.dumps(public_view(state, clock()), sort_keys=True))
        return 0
    if not ID_RE.match(a.watch_id):
        raise Refuse(f"bad watch id {a.watch_id!r}")
    path = os.path.join(directory, f"{a.watch_id}.json")
    try:
        state = read_json(path)
    except (OSError, ValueError) as exc:
        raise Refuse(f"no readable watch {a.watch_id} in {directory}: {exc}")
    print(json.dumps(public_view(state, clock()), sort_keys=True))
    return 0


def build_parser():
    ap = argparse.ArgumentParser(description="Wait for CI on an exact SHA, then wake the agent through Paseo.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("start", help="watch CI on one SHA (detaches unless --foreground)")
    s.add_argument("--pr", required=True, type=int)
    s.add_argument("--sha", required=True, help="full head SHA")
    s.add_argument("--repo", help="owner/name (default: the setup file's repo.name)")
    s.add_argument("--setup", help="setup file; watch files go next to it under ci_wait/")
    s.add_argument("--agent", help="Paseo agent to wake (default: $PASEO_AGENT_ID)")
    for key, value in DEFAULTS.items():
        s.add_argument(f"--{key.replace('_', '-')}", type=int, default=value, metavar="S")
    s.add_argument("--fail-fast", action="store_true", help="report red as soon as any check fails")
    s.add_argument("--foreground", action="store_true", help="don't detach; exit with the result")
    s.add_argument("--no-wake", action="store_true", help="print the message instead of sending it")
    s.set_defaults(fn=cmd_start)

    t = sub.add_parser("status", help="print a watch's state as JSON (no id: every watch, one per line)")
    t.add_argument("watch_id", nargs="?")
    t.add_argument("--setup")
    t.set_defaults(fn=cmd_status)

    w = sub.add_parser("_watch", help=argparse.SUPPRESS)  # the detached child
    w.add_argument("state_path")
    w.set_defaults(fn=lambda a: run_watch(a.state_path))
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    return guarded(lambda: args.fn(args))


def guarded(fn):
    """Run a command; bad input and file errors become exit 2 with one stderr line."""
    try:
        return fn()
    except Refuse as exc:
        print(f"ci_wait: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"ci_wait: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover  (script entry; the end-to-end tests run it as a subprocess)
    sys.exit(main())
