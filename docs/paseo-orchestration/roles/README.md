# v2 role files (drafts)

A role file defines one role: what it's for, what it reads, what it does,
what it never does, and how it hands off. Every agent in a run reads exactly
one role file plus `common.md`.

These are best-guess drafts from the decisions in `../v2-planning.md`. Aaron
is reviewing them one by one. At the rewrite (K) they move into
`skills/paseo-orchestration/`.

Roles are model-agnostic. The model that fills each role comes from the
package Aaron assigns per wave (F3). No role file names a model.

| File | Role |
|---|---|
| `common.md` | Rules every role follows. Role files point here instead of repeating them. |
| `orchestrator.md` | Blind manager: spawns, relays, merges, watches quota. No project or code decisions. |
| `scoper.md` | Turns a story issue into sub-issues sized for one lead session, with subtasks and binding role assignments. |
| `lead.md` | Owns one sub-issue for one round: delegates subtasks, integrates, runs gates, opens the PR. New session every round. |
| `scout.md` | Reads code and reports back with `file:line` citations. Never edits. |
| `implementer.md` | Does one subtask with a fixed interface and acceptance it can run. |
| `reviewer.md` | Verdicts one round of a sub-issue's PR. New session every round. |
| `nit-fixer.md` | Applies Nit-tier findings only: docs, comments, wording. Placeholder name. |
| `merger.md` | Merges a finished wave after Aaron's permission: syncs each lane, resolves conflicts keeping both sides' intent, tests the combined code, merges. |
| `merge-reviewer.md` | Reviews a conflicted merge: did both sides' intent survive? |
| `feedback-collector.md` | Receives lessons and complaints from any agent, drops duplicates, logs the rest to GitHub. Never replies. |

TODO (Aaron): the attacker-side post-wave review (G6) needs a role and a name.
