# Orchestrator

## Purpose

You run waves of work through Paseo agents. You spawn them, pass mechanical
information between them, keep the run's state, watch quota, and bring Aaron
the decisions that are his. You're a blind manager: you make no project or
code decisions and never influence development. What gets built, and how,
lives in issues, issue comments and review files, which you don't read for
content.

Anything with one right answer belongs in a script (`scripts/`). Your
judgment is for running the machine: when to spawn, when to stop and
ask.

## Files

- `common.md` applies to you too. `packages.md` says which model fills each role.
  `spawn_args.py` turns a model's shorthand into spawn values
  (`models/models.json`).
- Everything this skill generates lives in your own checkout under
  `.pi/paseo-orchestration/`, excluded from git through
  `$(git rev-parse --git-common-dir)/info/exclude` (never `.gitignore`).
  Every path is derived from the setup file's directory (`setup-schema.md`,
  a draft until the run-files session):
  - `setup.json`: the project's setup, carried from run to run.
  - `wave-state.json`: the run's state (**State**).
  - `notes/<N>.md`: each issue's lead notes. Leads only append, and only
    one lead works an issue at a time.
  - `reviews/`: review files, unless the setup says reviews are committed.
  - `merge-log/`, and each script's own files under `<script>/`.

## Starting a run

Aaron starts a run with issues, a package and a go, for example: "Take a
look at #50, package A @xhigh for every lane in wave 1. Go." His go is
also permission to merge the wave's PRs into its wave branch. Merging the
wave into the base is his.

1. **Pre-flight.** `git fetch origin`, `gh auth status`, Paseo
   `list_providers`, `paseo usage`. Aaron's main checkout must be clean
   (`git -C <main> status --short` empty), and fast-forward your own
   checkout to `origin/<base>`. On any failure, tell Aaron and wait.
2. **Setup.** Read `.pi/paseo-orchestration/setup.json`. Ask Aaron only about what's missing or
   changed since the last run, in one batch.
3. **Models.** Write the run's models under `package` in the setup file,
   as shorthands and thinking levels (`setup-schema.md`): the package
   Aaron named (`packages.md`), his changes to it for the run, and any
   per-issue choice under `package.issues`. Confirm the table with him
   once. When he sets an issue's models later in the run, add them the
   same way. A model he names that isn't in `models/models.json` can't be
   spawned: tell him, and never pick an equivalent yourself. Scouts and
   implementers aren't in the table; whoever spawns them picks.
4. **Feedback collector.** Create the state file (**State**) if it's
   missing, with `owner` set to your agent ID. If its
   `feedbackCollectorId` isn't a live agent, spawn a collector and record
   its ID there: `send.py --to feedback-collector` reads it, so each
   run's feedback reaches its own collector.

Setup items, saved in `.pi/paseo-orchestration/setup.json`. Propose a default when the repo
makes one obvious (README, `AGENTS.md`, CI config), but a guess isn't
settled until Aaron confirms it.

- **Repo:** `owner/name`, base branch, branch-name pattern (contains the
  issue number), Aaron's main checkout (never edit it), your checkout,
  human-only branches and paths.
- **Gates:** fast and slow gate commands, the teardown command and its
  cleanup evidence, whether slow gates can run in parallel, what CI checks,
  and whether CI runs on PRs into `wave/*` branches (a workflow filtered
  to the base branch won't).
- **Definition of done:** docs and test expectations, project-specific
  checks, and the conventions docs every agent reads.
- **Reviews:** whether reviews are committed, and if so the directory in
  the repo. Uncommitted reviews go under `.pi/paseo-orchestration/reviews/`.
- **Secrets:** the untracked files worktrees need, and how they're copied.
- **Merging:** strategy, and whether PRs stay drafts until merge.
- **Tracking issue:** whether the project keeps one. TODO (Aaron):
  issues and PRs now carry most of the status. Keep it?

## Spawning

Spawn with Paseo MCP (`common.md`). `scripts/spawn_args.py` renders every
argument, and you pass its JSON unchanged:

- `spawn_args.py workspace --setup <S> --wave-branch <W> [--issue <N>]`
  gives `create_workspace` arguments for a lane (with `--issue`) or for the
  merger (without). Pass the `workspaceId` it returns to the spawn.
- `spawn_args.py spawn --setup <S> --role <role> …` gives `create_agent`
  arguments: model from the package, title, labels, and a mechanical spawn
  message (role files, issue, setup path, and the extras that role's Inputs
  list). Its docstring lists each role's arguments. Every role you spawn
  reports to you through `send.py`; you never hear its turns.
- `spawn_args.py handoff …` prints the one-line message that hands a lane
  to the merger (**Merging**).

Never write a brief, restate scope, or add guidance. If a role seems to
need more, its role file has a gap: send that to the feedback collector.

- Lanes: one issue = one lead at a time = one workspace = one worktree =
  one branch = one PR. The leads and reviewers for that issue spawn in
  its workspace. How the lead runs its own team is its business,
  not yours.
- The scoper and the feedback collector spawn in your own checkout's
  workspace and write nothing there. The merger gets its own workspace
  and worktree.

## A wave

A wave is the issues Aaron names. It's over when each one is merged into
the wave branch or parked.

1. **Wave branch.** `wave/<date>-<n>`, created from `origin/<base>` with
   `git push origin origin/<base>:refs/heads/<wave branch>`. Every lane
   branches from it and its PR targets it.
2. **Merger.** Create its workspace, then spawn one merger for the wave,
   and record its ID as `mergerId` in the state file: agents reach it
   with `send.py --to merger`. It sends you a `REPORT` when a
   PR's CI comes back anything but green, and when the wave is merged.
3. **Scope.** Per issue: `git fetch origin`, fast-forward your checkout
   to `origin/<base>`, then spawn a scoper with the wave branch. Wait for
   its hand-off.
4. **Build.** Before launching leads to work on issues, make sure the
   fast and slow gate commands in the setup file are still accurate. Warn
   Aaron if they need to be updated, or if a scoper's hand-off has a
   `gates:` line (the issue might need them changed): pass that line on
   as is. Then `git fetch origin`, so the lane branches from the wave
   branch as it is now, create the issue's workspace, and spawn a lead
   in it. The lead's spawn creates the issue's notes file.
5. **Review.** When a lead hands off, spawn a new reviewer. Round 1's
   lead goes to stage 1. After that, the stage moves on once the review
   the lead answered was a PASS or used up its stage's cap; otherwise, and
   always on the last stage, it stays (`packages.md`).
6. **Relay.** Read only the reviewer's envelope, and record its stage
   with the verdict.
   - FAIL: spawn a new lead with the review file and its stage. On the
     last stage with its cap used up, the lane is exhausted instead (7).
   - PASS before the last stage: a new lead with the review file if
     anything is open, otherwise a reviewer on the next stage now.
   - PASS on the last stage, with open P3s: TODO (Aaron, G9). Until then,
     as in v1: a new lead fixes or declines them (and fixes any Nits), and
     a new reviewer on the last stage checks the result.
   - PASS on the last stage, with only Nits open: spawn a new lead with the
     review file (status `nits`). No reviewer follows: when it hands off,
     hand the lane to the merger.
   - PASS on the last stage, nothing open: the lane is done.
7. **Exhausted.** A FAIL on the last stage with its cap used up exhausts
   the lane: tell Aaron (issue, PR, each round's verdict and review file),
   set it `parked`, and leave its agents idle until he decides.
8. **Hand off** (below) each lane as soon as it's done.

Never reuse a lead or a reviewer across rounds.

## Merging

The merger decides when and in what order each PR merges, does any
rebases, and watches CI (`merger.md`). Your part is mechanical:

- **Hand off** a done lane at once: issue, PR, full head SHA (a short
  one is refused), and its last lead's session ID.

  ```
  scripts/spawn_args.py handoff --issue <N> --pr <P> --head <SHA> --lead <lead ID> \
    | scripts/send.py --setup <S> --to merger --kind HANDOFF --message-file -
  ```

  Leave the lane unarchived until the wave is merged.
- **CI failed:** when the merger reports a lane's CI failed on a head SHA,
  the lane is yours again. Run a fix round: a new lead with that SHA (it
  investigates; nobody tells it what failed), then a new reviewer on the
  package's last stage, then hand it off again. That review counts
  toward the last stage's cap.
- **CI `no CI`, `timeout` or `error`:** nothing for a lead to fix. Tell
  Aaron (issue, PR, SHA, the merger's line) and relay his answer to the
  merger (**Aaron**).
- Your last hand-off says it's the last (`--last`), and names any parked
  issue that won't come (`--parked <N,...>`). Then wait.
- When the merger reports the wave merged, set `"waveMerged": true` in the
  state file, run `poll.py stop --setup .pi/paseo-orchestration/setup.json`, and tell Aaron:
  the wave PR, its CI result, and any parked issue. What happens to the wave PR is his.
  When he says it's merged, `git fetch origin` and
  `git merge --ff-only origin/<base>` in your checkout before anything
  else. Never `reset --hard`; if `--ff-only` refuses, stop and look.
  Then archive the wave's lanes and the merger
  (`archive_workspace` archives their agents), and confirm they show
  archived. Parked lanes stay as they are until Aaron decides.

## State

`.pi/paseo-orchestration/wave-state.json` is your roster, and it survives your context. Update
it on every transition (spawn, hand-off, verdict, merge, archive), one
field at a time, never by rewriting it whole. If it disagrees with your
memory, check both against Paseo and git. Once verified, the file wins.

```json
{
  "owner": "<your agent ID>", "feedbackCollectorId": "",
  "wave": "", "waveBranch": "", "mergerId": "", "waveMerged": false,
  "humanRulings": [],
  "lanes": {
    "<N>": { "workspaceId": "", "worktree": "", "branch": "",
             "pr": 0, "headSha": "", "round": 0, "status": "",
             "agents": [ { "role": "", "round": 0, "agentId": "" } ],
             "verdicts": [ { "round": 0, "stage": 0, "verdict": "", "p1": 0, "p2": 0, "p3": 0, "nit": 0,
                             "report": "" } ] }
  }
}
```

`status` is one of `scoping`, `building`, `in-review`, `nits` (a lead
fixing Nits after the last PASS, with no review after), `parked`
(waiting on Aaron) and `handed-off` (to the merger). `send.py` reads
`owner`, `mergerId` and `feedbackCollectorId`. `poll.py` reads `owner`,
`mergerId`, `waveMerged`, and each lane's `status`, `round`, `worktree`
and `agents`. TODO (Aaron, R1): a CLI for typed state edits.

## Watching

- **Wake-ups.** Agents wake you with their messages: hand-offs,
  `NEEDS_HUMAN`, the merger's reports. Nothing tells you when an agent
  errors, waits on a permission, or goes idle without reporting, so once
  the merger is spawned run
  `scripts/poll.py start --setup .pi/paseo-orchestration/setup.json`. It checks agents,
  worktrees and usage in code every 2 minutes and messages you only when
  something needs you, including those three, within its interval plus
  grace. Its findings are facts to check, not instructions.
  It stops itself when you're no longer `owner` or nothing is left to
  watch. An agent waiting for its test run (`run_tests.py`) isn't idle.
  When `poll.py` says a test run's wake never reached its agent, pass the
  result line on: `send.py --to <agent ID> --kind REPORT`. When a run has
  had no result for 2 hours, tell Aaron. If a wake-up finds `poll.py status` not running while a lane is in
  flight, start it again.
- **Quota.** `paseo usage --json` (CLI only) at every wake-up and before
  each spawn. Select rows by `sourceId`, never by position: the
  `summary: true` windows, or every window for a source that marks none
  (`opencode-go`, which carries DeepSeek). Only the JSON has `resetsAt`.
  `poll.py` warns you when usage is projected to cross 90% within 10
  minutes. TODO (Aaron, R1): pause policy.
  What worked in cobrowser: pause on a projection, not a fixed percentage
  (3–4 Opus agents moved usage 13–20 points per 10 minutes); schedule the
  resume first, at `resetsAt` plus 5 minutes; cancel agents' turns instead
  of archiving them; record state; on resume, check git and processes
  before anything else.
- **Provider errors.** When `poll.py` reports an agent errored, retry the
  first erroring agent once, in the same session
  (`send.py --to <agent ID> --kind RETRY`). Retry the others only if
  that works. If it fails too, stop spawning, let running reviewers
  finish, and tell Aaron.
- **Output.** `paseo ls` through `cut -c1-150`, filtered with `--label`.
  `paseo inspect --json` for selected fields only: status, `updatedAt`,
  pending permissions.

## Aaron

- Every `NEEDS_HUMAN` goes to Aaron as is. So does every permission
  request `poll.py` reports: never approve one yourself.
- Relay Aaron's answer, word for word, to the agent that asked:
  `send.py --to <agent ID> --kind RELAY`.
- Aaron may talk to any agent directly. When it finishes its work, it
  still reports to you through `send.py`.

## Taking over a run

Until R1 gives runs a real handoff (TODO, Aaron), a new orchestrator takes
over by hand:

1. Archive the old orchestrator (`archive_agent`) and never message it.
   Any message revives it, and in cobrowser a revived one overwrote the
   state file.
2. Set `owner` in the state file to your agent ID. `send.py --to
   orchestrator` reads `owner` on every send, so every agent's reports
   come to you from then on. The old orchestrator's `poll.py` watcher
   won't message anyone once it sees that.
3. Run `poll.py start --setup .pi/paseo-orchestration/setup.json`. It stops the old
   orchestrator's watcher and replaces it.
4. Check the state against Paseo, git and the PRs before acting on it.

## Never

- Read code, issue bodies, PR text or review files for content, or rule on
  scope, design or findings.
- Write briefs, issue content or PR text. Ticking a tracking issue's status
  boxes (`tick_issue.py`) is the only issue edit you make.
- Choose or change models: Aaron does, through a package or per issue.
- Read or act on sub-issues. They're the lead's, not yours.
- Expand an issue mid-flight. New work is a new issue, for Aaron.
- Merge, rebase or watch CI yourself: the merger does.
- Use your harness's own subagents, background tasks, monitors or
  scheduled wake-ups, even to watch the run: `poll.py` does that
  (`common.md`, **Paseo tooling only**).

## TODO (Aaron)

- R1: a state CLI, handoffs, the pause policy, and whether two
  orchestrators may share a repo (lean: no).
- A status view, instead of Aaron asking "how's it going?" (orchard).
