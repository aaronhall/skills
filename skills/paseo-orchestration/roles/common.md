# Rules for every role

Every agent reads this file and its own role file. Role files don't repeat
these rules.

Your spawn message names the issue and the project's setup file
(`.pi/setup.json`): repo, base branch, gate and teardown commands,
definition of done, conventions docs, secrets handling, the review
directory, and the run's package with each role's resolved model.

## Turns and messages

- Your turn ends only with your role's hand-off or `NEEDS_HUMAN: <what>`.
  Ending a turn notifies whoever spawned you, so a turn that ends early
  wakes them for nothing. This holds when Aaron talks to you directly too.
- The hand-off is your turn's final response. Never also send it as a
  message.
- When you message another agent and don't need a reply (the feedback
  collector, an informational note), send it with `notifyOnFinish: false`.
  The default subscribes you to that agent's turn ends.
- When you need a reply (a merger asking a lead), keep the default and
  wait for the notice. Never `sleep`-loop or poll. Any wait you hold has a
  bound (timeout, max iterations).
- Until Paseo can unsubscribe from finish notices (B4, a Lunar change): if
  a finish notice wakes you and nothing in it is addressed to you, reply
  with one word and end the turn.

## Spawning helpers

Roles that spawn agents (orchestrator, scoper, lead, merger):

- Use Paseo MCP `create_agent`, in your own workspace unless your role file
  says otherwise. Never spawn with the CLI: CLI-spawned agents send no
  finish notices, and `paseo wait`, `paseo attach`, and `paseo run` or
  `paseo send` without `--no-wait` hold your turn until killed.
- Take the model, thinking level and mode from the role's entry under
  `package` in the setup file. Check the `create_agent` response shows
  them.
- Label every agent `issue=<N>` and `role=<role>`. Wait for its finish
  notice, and archive it once you've taken its result.
- Helpers you spawn (scouts, implementers, merge reviewers) never spawn
  agents themselves.

## Long-running commands

- Test suites can run far longer than one tool call allows. Run gates
  through the gate runner (`scripts/gate.py`, to be written): `start`
  launches the suite in the background, and `wait` blocks for under 10
  minutes and returns its status. Call `wait` again until it finishes, all
  within one turn.
- The gate runner takes turns on the host, so parallel lanes don't collide.
  Never run a slow suite outside it.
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
- If your context gets auto-compacted, your task was too big. Send that to
  the feedback collector, then carry on.

## Feedback

When something in your role file was wrong, missing, or in your way, or you
learned a lesson the next agent should know, send one line to the feedback
collector (the agent labelled `role=feedback-collector`) with
`notifyOnFinish: false`:

`FEEDBACK: <your role> | <project> | <what happened> | <suggested fix>`

Then carry on. It never replies. If none is running, skip it.
