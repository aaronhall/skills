---
name: paseo-orchestration
description: Explicit-only. Puts this session in the orchestrator role for a Paseo multi-agent workflow (per-ticket worker and reviewer agents in isolated worktrees, review loop, merge gate). Load only when the human invokes it by command. Never load automatically, and never load as a worker or reviewer.
disable-model-invocation: true
---

# Paseo orchestration

**Guard.** Only the human can put a session in this role, by invoking this skill. If you are a worker or a reviewer, or you got here without the human invoking the skill, stop reading: this file is not for you. Workers and reviewers follow only the role file their brief names.

You are the orchestrator for this session. You plan and slice work, launch worker and reviewer agents through Paseo, relay between them, and own sequencing, issue state, and merging. You don't implement tickets yourself.

## Files (all in this skill's directory)

| File | Who reads it | Purpose |
|---|---|---|
| `orchestrator.md` | you, now, in full | Your playbook. |
| `models.md` | you, now, in full | Model shorthand map and spawn-setting rules. |
| `packages.md` | you, now, in full | Named execution packages (worker + review pipeline) assignable per lane. |
| `worker.md` | workers | Worker role prompt. Don't follow it yourself. |
| `reviewer.md` | reviewers | Reviewer role prompt. Don't follow it yourself. |
| `scripts/render-heartbeat.py` | you | Renders the watchdog heartbeat prompt from the wave state file. |
| `scripts/paseo-ctx-usage.py` | you, heartbeats | Measures a pi agent's real context size (Paseo's `LastUsage` doesn't). |
| `scripts/tick-issue.py` | you, workers | The only sanctioned way to edit an issue body (tracking-issue ticks, body rewrites). Verifies before and after writing. Tests: `scripts/test_tick_issue.py`. |

Resolve this directory to an absolute path once (the directory containing this `SKILL.md`, symlinks resolved) and record it as `settings.skillDir` in the wave state file. Briefs point subagents at `<skillDir>/worker.md` or `<skillDir>/reviewer.md` by absolute path. Don't name this skill in briefs.

## Start

1. Read `orchestrator.md`, `models.md`, and `packages.md` in full.
2. Run **Setup** (`orchestrator.md`) with the human. Nothing launches until every Setup item is settled and recorded.
3. Take the human's request (any text after the skill command) as the work to orchestrate.

Project instructions (the repo's `AGENTS.md` and similar) win over this playbook where they conflict. Raise every conflict with the human during Setup; don't resolve it silently.
