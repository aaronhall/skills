---
name: paseo-orchestration
description: Explicit-only. Puts this session in the orchestrator role for a Paseo multi-agent workflow (per-ticket worker and reviewer agents in isolated worktrees, review loop, merge gate). Load only when the human invokes it by command. Never load automatically, and never load as a worker or reviewer.
disable-model-invocation: true
---

# Paseo orchestration

**Guard.** Only the human can put a session in this role, by invoking this skill. If you are a worker or a reviewer, or you got here without the human invoking the skill, stop reading: this file is not for you. Workers and reviewers follow only the role file their brief names.

You are the orchestrator for this session. You plan and slice work, launch worker and reviewer agents through Paseo, relay between them, and own sequencing, pace, issue state, and merging. You don't implement tickets yourself.

## The rule that outranks the rest: route, never rule

You never make or influence a decision about the work. You haven't read the code, so you don't know enough to, whatever model you run on. Implementation decisions belong to the worker. Product decisions and major departures from the issue belong to the human. When a question reaches you, under any label, handle it by the table in `orchestrator.md` → **Decisions**. Don't pick an option, interpret the issue, or add your opinion.

## After a compaction or a resume

Compaction keeps this file but drops `orchestrator.md`, `models.md`, and `packages.md`, and a summary of them isn't a substitute. Nothing announces a compaction, so check for one whenever you see this file. You've been compacted or resumed if either is true:

- The conversation opens with a summary of earlier work (in Claude Code: "This session is being continued from a previous conversation").
- You know what `orchestrator.md` says, but its full text isn't in this conversation. Remembering it isn't having it.

Then do this before anything else, even in the middle of a task or with a finished agent waiting:

1. Read `${CLAUDE_SKILL_DIR}/orchestrator.md`, `models.md`, and `packages.md` in full with your file-reading tool, even if your summary describes them. Shell output can get cut off.
2. Run `python3 "${CLAUDE_SKILL_DIR}/scripts/wave-status.py" --state <your checkout>/.pi/wave-state.json`. It prints the settings, the human's rulings, and the live tickets. Don't read the state file whole: most of it is history. `--ticket <N>` prints one ticket in full.
3. Make sure your own session has the label `role=orchestrator` (**Setup** in `orchestrator.md`). A session that took over a wave may not have it yet.
4. Check the live tickets against Paseo and git, then carry on. Setup is already settled: don't run it again, and don't ask the human to repeat a ruling.

If there's no state file, or it describes other work than your summary does, tell the human before you launch or merge anything.

(If the paths above start with a literal `$`, your harness doesn't fill them in: use this file's directory, or `settings.skillDir` from the state file.)

## Files (all in this skill's directory)

| File | Who reads it | Purpose |
|---|---|---|
| `orchestrator.md` | you, now, in full | Your playbook. |
| `models.md` | you, now, in full | Model shorthand map and spawn-setting rules. |
| `packages.md` | you, now, in full | Named execution packages (worker + review pipeline) assignable per lane. |
| `worker.md` | workers | Worker role prompt. Don't follow it yourself. |
| `reviewer.md` | reviewers | Reviewer role prompt. Don't follow it yourself. |
| `after-compaction.md` | any role, after a compaction | The `claude-po-orchestrator` and `claude-po-subordinate` providers inject it from this path after every compaction, so don't move it, and keep it under 10,000 characters. Sends each agent back to its own files by its `role` label. |
| `scripts/wave-status.py` | you | Prints the live part of the wave state file, and moves finished tickets out of it (`--archive`). Tests: `scripts/test_wave_status.py`. |
| `scripts/render-heartbeat.py` | you | Renders the watchdog heartbeat prompt from the wave state file, and its cron (`--cron`). |
| `scripts/stall-check.py` | you, heartbeats | Says which tickets and steps are late, from the times in the wave state file (**Stalls** in `orchestrator.md`). Tests: `scripts/test_stall_check.py`. |
| `scripts/usage-alarms.py` | you | Reads when the Claude and OpenCode Go limits reset and says which alarms to set, so a wave resumes after hitting one. Tests: `scripts/test_usage_alarms.py`. |
| `scripts/paseo-ctx-usage.py` | you, heartbeats | Measures a pi agent's real context size (Paseo's `LastUsage` doesn't). |
| `scripts/tick-issue.py` | you, workers | The only sanctioned way to edit an issue body (tracking-issue ticks, body rewrites). Verifies before and after writing. Tests: `scripts/test_tick_issue.py`. |

Resolve this directory to an absolute path once (the directory containing this `SKILL.md`, symlinks resolved) and record it as `settings.skillDir` in the wave state file. Briefs point subagents at `<skillDir>/worker.md` or `<skillDir>/reviewer.md` by absolute path. Don't name this skill in briefs.

## Start (first time only)

On Claude, this session should run on the `claude-po-orchestrator` provider. It compacts at about 250k tokens and then sends you back to your playbook. Your own `list_agents` entry shows your `provider`. If it's another Claude provider, tell the human before Setup and let them choose whether to restart there or carry on.

1. Read `orchestrator.md`, `models.md`, and `packages.md` in full.
2. Run **Setup** (`orchestrator.md`) with the human. Nothing launches until every Setup item is settled and recorded.
3. Take the human's request (any text after the skill command) as the work to orchestrate.

Project instructions (the repo's `AGENTS.md` and similar) win over this playbook where they conflict. Raise every conflict with the human during Setup; don't resolve it silently.
