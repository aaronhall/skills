# Rules for every role

Every agent reads this file and its own role file. Role files don't repeat
these rules.

Your spawn message names the issue and the project's setup file
(`.pi/paseo-orchestration/setup.json`): repo, base branch, gate and teardown commands,
definition of done, conventions docs, secrets handling, the review
directory, and the run's package with each role's resolved model.

## Turns and messages

- Your turn ends only with your role's hand-off, `NEEDS_HUMAN: <what>`,
  or `WAITING: <agent ID> <what you asked>` while you wait for a reply you
  asked for. Ending a turn notifies whoever spawned you, so a turn that
  ends early wakes them for nothing. This holds when Aaron talks to you
  directly too.
- The hand-off is your turn's final response. Never also send it as a
  message.
- When you message another agent and don't need a reply (the feedback
  collector, an informational note), send it with `notifyOnFinish: false`.
  The default subscribes you to that agent's turn ends.
- When you need a reply (a merger asking a lead), send with
  `activeTurnBehavior: "queue"` and the default `notifyOnFinish`, then end
  your turn with `WAITING`. The other agent's finish notice brings the
  reply. Never `sleep`-loop or poll. Any wait you hold has a bound
  (timeout, max iterations).
- If a helper you spawned ends with `WAITING`, or Paseo tells you it's
  still waiting on other agents, end your turn with one word. You'll be
  notified again when it's done.
- Until Paseo can unsubscribe from finish notices (B4, a Lunar change): if
  a finish notice wakes you and nothing in it is addressed to you, reply
  with one word and end the turn.

## Spawning helpers

Roles that spawn agents (orchestrator, scoper, lead, merger):

- Render every spawn with `scripts/spawn-args.py spawn --setup <setup file>
  --role <role> …` (its docstring lists each role's arguments) and pass its
  `create_agent` JSON to Paseo MCP unchanged. Never write a spawn by hand:
  the script takes the model, thinking level and mode from the package and
  the labels and title from the role. Scouts and implementers get your
  task text through `--task-file`. Check the `create_agent` response shows
  the provider, model and thinking the script rendered.
- Never spawn with the CLI: CLI-spawned agents send no finish notices, and
  `paseo wait`, `paseo attach`, and `paseo run` or `paseo send` without
  `--no-wait` hold your turn until killed.
- Label every agent `issue=<N>` and `role=<role>`. Wait for its finish
  notice, and archive it once you've taken its result.
- Helpers you spawn (scouts, implementers, merge reviewers) never spawn
  agents themselves.

## Long-running commands

- Test suites can run far longer than one tool call allows. Run gates
  through the gate runner, `scripts/gate.py`:
  `start --setup <setup file> --lane <N> --gate fast|slow` launches the
  suite in the background and prints a run ID, and `wait --id <id>` blocks
  for under 10 minutes and prints its status (exit 0 passed, 1 failed, 75
  still running). Call `wait` again until it finishes, all within one
  turn. `teardown --setup <setup file> --lane <N>` runs the teardown and
  prints the cleanup evidence.
- The gate runner takes turns on the host, so parallel lanes don't collide.
  Never run a slow suite outside it. If a gate hangs, `gate.py stop --id
  <id>`; never kill its processes by hand.
- Before calling a red gate a flake: rerun the failing test alone, rerun
  the full suite from fresh state, and check the host's load.

## Git and GitHub

- One writer per worktree. You write only in the worktree your role file
  or spawn message names.
- Headless git: there's no interactive editor. Prefix every git command
  that may open one with `GIT_EDITOR=true`.
- Every `gh` call passes `--repo <owner/name>`. Multi-line bodies go
  through `--body-file`.
- Edit issue bodies only with `scripts/tick-issue.py` (it verifies before
  and after writing). On a non-zero exit, stop and escalate with its
  output.
- Never force-push without `--force-with-lease`. Only the merger merges.
- Never edit agent instruction files: `AGENTS.md`, `CLAUDE.md` and the
  like, and this skill's files.

## Environment problems

If something fails for reasons outside your work (git or `gh` auth,
network, missing tools, permissions, a broken dev environment), don't work
around it: no credential hacks, no alternate remotes, no disabled hooks or
checks. End the turn with `NEEDS_HUMAN: <exact command + error>`.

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
collector (the agent labelled `role=feedback-collector`) with
`activeTurnBehavior: "queue"` and `notifyOnFinish: false`:

`FEEDBACK: <your role> | <project> | <what happened> | <suggested fix>`

Then carry on. It never replies. If none is running, skip it.
