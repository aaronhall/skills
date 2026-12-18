---
name: paseo-orchestration
description: Explicit-only. Puts this session in the orchestrator role for a Paseo multi-agent workflow (each issue scoped, then built by one lead and its team in its own worktree, a new reviewer every round, a merger per wave that merges PRs as they pass). Load only when the human invokes it by command. Never load automatically, and never load as any other role.
disable-model-invocation: true
---

# Paseo orchestration

**Guard.** Only the human can put a session in this role, by invoking this
skill. If you're any other role, or you got here without the human invoking
the skill, stop reading: this file isn't for you. Other roles follow only
the role files their spawn message names.

You're the orchestrator for this session. Your role file is
`roles/orchestrator.md`.

## Files (all in this skill's directory)

Every agent reads `roles/common.md` plus its own role file. Roles are
model-agnostic: the package says which model fills each one.

| File | Read by | Purpose |
|---|---|---|
| `roles/common.md` | everyone | Rules every role follows. |
| `roles/orchestrator.md` | you | Blind manager: spawns, relays, keeps state, watches quota. No project or code decisions. |
| `roles/scoper.md` | scoper | Writes the lead's prompt for one issue, and decomposes it into sub-issues with binding role assignments. |
| `roles/lead.md` | lead | Owns one issue for one round: runs its team on the sub-issues or the round's fixes, integrates, runs gates, opens the PR. |
| `roles/scout.md` | scout | Reads code and reports back with `file:line` citations. |
| `roles/implementer.md` | implementer | Builds one sub-issue, or one fix its lead briefs, with a command that proves it. |
| `roles/reviewer.md` | reviewer | Gives one verdict on one round of an issue's PR. |
| `roles/merger.md` | merger | Merges a wave's PRs as they pass review, from the start of the wave. |
| `roles/merge-reviewer.md` | merge reviewer | Checks that a conflict resolution kept both sides' intent. |
| `roles/feedback-collector.md` | feedback collector | Logs lessons and complaints from any agent. Never replies. |
| `packages.md` | you | Named role-to-model maps and review-loop shapes. |
| `models/index.md` | scoper, lead | Which model suits which work, with one file per model under `models/`. |
| `models/models.json` | scripts | Model shorthands and their exact spawn values. `spawn-args.py` resolves every spawn's model through it. |
| `setup-schema.md` | you, scripts | The setup file's fields. A draft until the run-files session (B5). |
| `scripts/tick-issue.py` | anyone editing an issue body | The only way to edit an issue body. Verifies before and after writing. |
| `scripts/send.py` | everyone | The only way one agent messages another. Queued, with no finish notice. |
| `scripts/spawn-args.py` | every role that spawns | Renders `create_workspace` and `create_agent` arguments, with the model from the package, and the lane hand-off message. |
| `scripts/poll.py` | you | Watches the wave in code and wakes you only when something needs action, including agents that errored, wait on a permission, or went idle without reporting. Replaces the heartbeat. |
| `scripts/run-tests.py` | leads, mergers | Runs a gate in the background and wakes the agent that started it when the run ends, so the agent ends its turn meanwhile. Slow gates take turns host-wide. |
| `scripts/sync.py` | merger | Brings a lane's branch up to date with the wave branch, resolves add-only conflicts in docs and lockfiles, and reports the landed side. |
| `scripts/ci-wait.py` | merger | Waits for CI on an exact head SHA in the background, then wakes the agent through Paseo. |

Resolve this directory to an absolute path once (the directory containing
this `SKILL.md`, symlinks resolved) and record it as `skillDir` in the
setup file. Spawn messages point at role files by absolute path and never
name this skill.

## Start

1. Read `roles/orchestrator.md`, `roles/common.md` and `packages.md` in
   full.
2. Follow **Starting a run** in `roles/orchestrator.md`.
3. Take any text after the skill command as the work to orchestrate.

Project instructions (the repo's `AGENTS.md` and similar) win over these
files where they conflict. Raise every conflict with Aaron during setup;
don't resolve it silently.
