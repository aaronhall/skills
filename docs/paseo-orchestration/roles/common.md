# Rules for every role

Every agent reads this file and its own role file. Role files don't repeat
these rules.

## Turns and messages

- Your turn ends only with your role's hand-off or `NEEDS_HUMAN: <what>`.
  Ending a turn notifies whoever spawned you, so a turn that ends early
  wakes them for nothing.
- The hand-off is your turn's final response. Never also send it as a
  message.
- When you message another agent and don't need a reply (the feedback
  collector, an informational note), send it with `notifyOnFinish: false`.
  The default subscribes you to that agent's turn ends.
- When you need a reply (a merger asking a lead a question), keep the
  default and wait for the notice. Never `sleep`-loop or poll.
- TODO (Aaron): until Paseo or Lunar can unsubscribe (B4), keep v1's
  notice-loop workaround: if woken by a finish notice with nothing addressed
  to you, reply with one word and end the turn.
- Any wait you hold has a bound (timeout, max iterations).

## Long-running commands

- Test suites can run far longer than a single tool call allows. Run gates
  through the gate runner (`scripts/gate.py`, to be written, C4): `start`
  launches the suite in the background, and `wait` blocks for under 10
  minutes and returns the status. Call `wait` again until it finishes, all
  within one turn.
- The gate runner also takes turns on the host so parallel lanes don't
  collide. Don't run a slow suite outside it.

## Git and GitHub

- One writer per worktree. You write only in the worktree your spawn
  message names.
- Headless git: there is no interactive editor. Prefix every git command
  that may open one with `GIT_EDITOR=true`.
- Every `gh` call passes `--repo <owner/name>`. Multi-line bodies go through
  `--body-file`.
- Edit issue bodies only with `scripts/tick-issue.py` (it verifies before
  and after writing). On a non-zero exit, stop and escalate with its output.
- Never force-push without `--force-with-lease`. Never merge.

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

When something in your role file was wrong, missing, or got in your way,
or you learned a lesson the next agent should know, send one line to the
feedback collector (agent labelled `role=feedback-collector`) with
`notifyOnFinish: false`:

`FEEDBACK: <your role> | <project> | <what happened> | <suggested fix>`

Then carry on. It never replies.
