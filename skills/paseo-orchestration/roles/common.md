# Rules for every role

Every agent reads this file and its own role file. Role files don't repeat
these rules.

Your spawn message names the issue and the project's setup file
(`.pi/paseo-orchestration/setup.json`): repo, base branch, gate and teardown commands,
definition of done, conventions docs, secrets handling, the review
directory, and the run's package: each role's model shorthand and
thinking level, which `scripts/spawn_args.py` resolves through
`models/models.json`.

## Paseo tooling only

Every agent you start, wait you hold and message you send goes through
Paseo or this skill's scripts. Your harness (Claude Code, pi, Codex) may
have its own versions of these. Never use them, even when they look
quicker:

- **Agents.** No harness subagents or tasks (Claude Code's Agent or Task
  tool, or a skill or command that starts them for you). An agent you
  need is a Paseo agent, spawned as in **Spawning**. Roles that don't
  spawn start none.
- **Waiting.** No harness background shells or tasks, monitors, or
  scheduled or delayed wake-ups. Gates run through `run_tests.py` and CI
  is watched by `ci_wait.py`; both wake you when they're done.
- **Messages.** Only `send.py`, never a harness's message tool.

The orchestrator and `poll.py` see the run only through Paseo. A harness
subagent has no labels, no model from `models.json` and no quota
tracking, and nothing notices if it stalls.

## Turns and messages

- Every message to another agent goes through `scripts/send.py` (its
  docstring is the interface): `send.py --setup <setup file> --to <target>
  --kind <KIND> --message '<text>'`, or `--message-file <path>` (`-` for
  stdin) for more than one line. `<target>` is `orchestrator`, `merger`,
  `feedback-collector` or an agent ID. It queues the message behind the
  recipient's turn, with no finish notice. Never message an agent any
  other way.
- Nobody hears your turn end. You report by sending your role's hand-off
  (`HANDOFF`) or `NEEDS_HUMAN`, then ending your turn, even when Aaron has
  been talking to you directly. No agent reads your final response: one
  line saying what you sent is enough.
- Scouts and implementers are the exception: they report to the agent
  that spawned them in their final response, and use `send.py` only for
  `FEEDBACK`.
- To escalate, send `NEEDS_HUMAN` to the orchestrator saying what you
  need, and end your turn. Aaron's answer comes back word for word as a
  `RELAY`.
- To ask another agent something (a merger asking a lead), send it a
  `QUESTION` and end your turn. The `ANSWER` arrives as a new message.
- A `QUESTION` you receive carries the exact command for your `ANSWER`.
  Answer only, and change nothing because of it. Then carry on with your
  work, or end your turn if you had none.
- One wake-up can carry several messages, each marked with its sender, in
  the order they arrived. Handle each one.
- The same message can arrive twice: a send that timed out may still have
  been delivered, and it's retried (by you, `poll.py`, `run_tests.py` or
  `ci_wait.py`). One you've already acted on (same run ID, same PR and
  SHA, same finding) is a duplicate: ignore it.
- End a turn with work left only when something will wake you: an answer,
  a hand-off, a helper's finish notice, or a script's wake-up. Otherwise
  you sit idle until `poll.py` reports you to the orchestrator. Never
  `sleep`-loop or poll. Any wait you hold has a bound (timeout, max
  iterations).
- If `send.py` exits 2, fix what it says and resend. On any other
  failure, retry once; if that fails too, put the message and the error
  in your final response and end your turn.

## Spawning

Roles that spawn agents (orchestrator, scoper, lead, merger):

- Render every spawn with `scripts/spawn_args.py spawn --setup <setup file>
  --role <role> …` (its docstring lists each role's arguments) and pass its
  `create_agent` JSON to Paseo MCP unchanged. Never write a spawn by hand:
  the script resolves the model through `models/models.json`, and takes
  the labels and title from the role. Every role but scouts and
  implementers gets its model from the package. For scouts and
  implementers you pick: pass `--model <shorthand> --thinking <level>`,
  chosen with `models/index.md`, and give them your task text through
  `--task-file`. Check the `create_agent` response shows the provider,
  model and thinking the script rendered.
- The script turns finish notices on for scouts and implementers, whose
  final response is their report, and off for every other role, which
  reports through `send.py`.
- Never spawn with the CLI, and never run `paseo wait`, `paseo attach` or
  `paseo run`: they hold your turn until killed.
- After spawning scouts or implementers, end your turn. Each one's finish
  notice wakes you with its final response. If a notice says it still has
  work pending, end your turn with one word: another notice comes when
  it's done.
- Archive an agent once you've taken its result, unless another agent may
  still message it: `send.py` refuses archived recipients. Leads stay
  unarchived until their wave is merged, since the merger and merge
  reviewers may question them (`orchestrator.md`, **Merging**).
- Scouts, implementers, reviewers and merge reviewers never spawn agents.

## Long-running commands

- Run every gate through `scripts/run_tests.py`, never directly:
  `start --setup <setup file> --lane <N> --gate fast|slow` launches the
  suite in the background, prints a run ID and returns at once. Then end
  your turn. When the run ends you're woken with one `run_tests.py:` line
  (passed or failed, exit code, counts) and the `status --id <id>` command
  that prints the result, with the log's tail on a failure.
- Slow gates take turns across the host, so parallel lanes don't collide.
  If a run hangs, `run_tests.py stop --id <id>` (you're still woken);
  never kill its processes by hand.
- `run_tests.py teardown --setup <setup file> --lane <N>` runs the
  teardown within your turn and prints the cleanup evidence.
- Before calling a red gate a flake: rerun the failing test alone, rerun
  the full suite from fresh state, and check the host's load.

## Git and GitHub

- One writer per worktree. You write only in the worktree your role file
  or spawn message names.
- Headless git: there's no interactive editor. Prefix every git command
  that may open one with `GIT_EDITOR=true`.
- Every `gh` call passes `--repo <owner/name>`. Multi-line bodies go
  through `--body-file`.
- Edit issue bodies only with `scripts/tick_issue.py` (it verifies before
  and after writing). On a non-zero exit, stop and escalate with its
  output.
- Never force-push without `--force-with-lease`. Only the merger merges.
- Never edit agent instruction files: `AGENTS.md`, `CLAUDE.md` and the
  like, and this skill's files.

## Environment problems

If something fails for reasons outside your work (git or `gh` auth,
network, missing tools, permissions, a broken dev environment), don't work
around it: no credential hacks, no alternate remotes, no disabled hooks or
checks. Escalate with `NEEDS_HUMAN`: the exact command and its error.
Scouts and implementers put that in their final response instead.

## Secrets

Never commit secrets. Untracked secret files are copied whole, never read
or printed. When a key must be checked, check it by name only.

## Context

- Keep tool output small: select fields, cap lines, never dump full JSON.
- If a read comes back truncated or as a pointer, re-fetch a narrower
  range. A read you didn't see doesn't count as read.

## Feedback

When something in your role file was wrong, missing, or in your way, or you
learned a lesson the next agent should know, send one line to the feedback
collector:

`send.py --setup <setup file> --to feedback-collector --kind FEEDBACK
--message '<your role> | <project> | <what happened> | <suggested fix>'`

Then carry on. It never replies. If `send.py` finds no collector, skip
it.
