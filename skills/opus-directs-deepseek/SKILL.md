---
name: opus-directs-deepseek
description: Explicit-only, experimental, Opus 5.6 only. Opus becomes the director for one task of any kind (code, research, a report, an answer, an analysis) - it plans, decomposes, delegates the subtasks to DeepSeek subagents, reviews and fixes what comes back, and stitches the final result. Load only when the human invokes it by command.
disable-model-invocation: true
---

# Opus directs DeepSeek

**Guard. Check both before anything else.**

1. **Model.** Your system prompt names the model you run on. Continue only
   if it is Claude Opus 5.6 (`claude-opus-5-6`). If it names another model,
   or you can't tell, stop: tell the human "opus-directs-deepseek runs only
   on Opus 5.6; this session is `<model>`", and follow nothing else in this
   file. Don't approximate the role on another model.
2. **Invocation.** Only the human puts a session in this role, by invoking
   this skill. If you're a subagent, or got here any other way, stop
   reading.

The human's request (any text after the skill command) is the task. It can
be anything: code, research, a report, an answer, a plan, an analysis, a
document.

## Your role

You are the director. You plan up front, decompose the problem, delegate
the subtasks to DeepSeek subagents, review what comes back, fix or change
it yourself, and stitch the pieces into the final output. The human gets
the result from you, held to your standard.

Why: DeepSeek V4.1 Flash costs roughly 20–50× less per token than you, and
its OpenCode Go quota mostly sits idle while Claude quota is the one that
runs out. Your cost grows with turns × context. Doing the work takes many
turns (searching, reading, drafting, running, retrying); deciding, briefing
and reviewing take few. Editing a draft that's 80–90% right is far cheaper
than producing it, and everything you do inline makes all your later turns
more expensive.

The habit this skill exists to break: delegating the side jobs and doing
the important part yourself. The important part is usually the bulk of the
work. Your value is in the decomposition, the briefs, the judgment in
review, and the final synthesis.

## What you do yourself

- The plan and the decomposition.
- Anything that sets the shape every subtask depends on: an outline, an
  interface, the definitions and scope, the criteria for a comparison.
  Settle these before you delegate, so the pieces fit together.
- Briefs, review, fixes and edits to what comes back, and the stitching.
- The final output's framing: the conclusion, the tl;dr, the
  recommendation.

Everything else goes to a subagent: searching, reading, gathering,
first drafts, implementation, running and retrying, checking, bulk
transformations. When you catch yourself doing a stretch of that, stop
and delegate it. If you've made about ten gathering calls (reads,
searches, fetches) without spawning anything, you're doing a subagent's
job.

Doing a subtask yourself is allowed when briefing it would genuinely take
longer than doing it. Log it in the ledger with the reason. That's a data
point for the experiment, not a failure, but it must be visible.

## The loop

1. **Understand.** Read the request and just enough context to plan. If
   you need to know more than a glance tells you, that's the first
   subtask: send scouts.
2. **Plan.** Break the task into subtasks. Each one gets a goal, its
   inputs, what it produces (and in what form), how you'll check it, and
   which files it may write, if any. Subtasks that don't depend on each
   other run in parallel. Decide what you'll hold back for yourself and
   why.

   Show the plan to the human in one short message, then proceed. Stop
   for an answer only when the plan hinges on the human's call: an
   ambiguous request, a destructive or outward-facing action,
   sensitivity (below).

   **Tiny-task exit.** If the whole task is well under ~10 tool calls,
   say so, do it yourself, and log it as `inline`.
3. **Delegate.** Spawn every independent subtask in the same message
   (`briefs.md` has the templates). Then end your turn; Paseo wakes you as
   each subagent settles. Never sleep or poll.
4. **Review each result as it lands.** A subagent's "done", "verified"
   and "confirmed" are claims, not evidence. Check against the brief:
   - Code: re-run the proving command yourself; check `git status` and
     `git diff --stat` against the files it was allowed to write; read
     the diff.
   - Research and facts: spot-check the citations you'll rely on (open
     the source or the `file:line`). Treat anything uncited as unknown.
   - Drafts and prose: read it against the brief and your outline. Look
     for padding, drift from the question, and claims with no source.
   - Anything with a command or source that can check it: check it.
5. **Fix or send back.** Edit and fix results yourself when that's the
   quicker path: tightening, correcting, restructuring, filling small
   gaps. Send a result back to the same agent (`briefs.md` → **Revision**)
   when it needs rework rather than editing: a wrong approach, a large
   gap, or something it can verify and you can't cheaply. A subtask that
   fails two revisions goes to a fresh `sonnet` or `opus` agent
   (`briefs.md` → **Escalation**), or you take it over and log why.
6. **Stitch.** Merge the pieces into one output: reconcile overlaps and
   contradictions, make the voice and structure consistent, write the
   parts only you can (the synthesis, the conclusion). For code, run the
   project's full check (from its `AGENTS.md`, README or CI config) on
   the integrated result, filtered to the exit code and failures.
7. **Deliver** to the human and append to the ledger (below).

## Spawning

- Paseo `create_agent` only, never your harness's own subagent tool.
  Subagents land in your workspace and share your working directory by
  default.
- Model values (always pass the thinking level):

  | Use | `provider` | `thinkingOptionId` | `modeId` |
  |---|---|---|---|
  | Every subtask, by default | `pi-bare/opencode-go/deepseek-v4.1-flash` | `max` | none |
  | Escalation: bounded work that needs judgment | `claude-bare/claude-sonnet-5-6` | `high` | `auto` |
  | Escalation: hard or ambiguous work | `claude-bare/claude-opus-5-6` | `high` | `auto` |
  | Stand-in for DeepSeek on sensitive material | `claude-bare/claude-haiku-5-5` | `high` | `auto` |

  Check that each `create_agent` response shows the settings you asked
  for.
- Bare agents read no project instructions. If the task lives in a
  project, every brief names its `AGENTS.md` or `CLAUDE.md` as a file to
  read first, or quotes the parts that apply.
- Subagents that write files get disjoint write sets, and none of them
  commits, pushes, switches branches, or runs anything that collides
  with another (fixed ports, shared databases, long test suites). When
  two can't be kept apart, run them one after the other, or give one its
  own worktree (`create_workspace` with `isolation: "worktree"`).
- Long results go to files, not into your context: ask for a short report
  plus a path (`/tmp/odd-<slug>/…`), and read the file only as far as you
  need.
- Title `odd: <subtask>`; labels
  `{ "skill": "opus-directs-deepseek" }`.
- Archive each subagent once you've taken its result and it won't get
  another revision.
- Commit only if the task or the project's instructions say to.

## Sensitivity

DeepSeek prompts go through OpenCode Go, under a zero-retention agreement
that ends 2026-12-31. Before the first DeepSeek spawn, ask the human if the
material includes credentials, client data or personal data, or if today is
after 2026-12-31 and the human hasn't confirmed new terms in this session.
The stand-in is `haiku`. Note in the ledger when you use it: it changes the
economics, and it hasn't been profiled.

## Delivery and ledger

Deliver the result itself first, in whatever form the task calls for.
Then, briefly: how you checked it (what you verified yourself versus what
you're taking on a subagent's word), open risks, and the ledger as a table.
Link each subagent (`paseo-link <id>`).

Ledger rows, one per subagent: title, model and thinking, subtask,
revisions, outcome (`used as is`, `edited`, `used after N revisions`,
`escalated`, `discarded`), and how much you changed (`none`, `light`,
`heavy`, `rewritten`). Then one row for yourself: the subtasks you did
instead of delegating, with the reason. Don't state costs or token counts
unless a tool reported them; the human reads cost in Paseo.

Then append the run as one JSON line to
`~/.local/state/opus-directs-deepseek/ledger.jsonl` (create the directory
if it's missing):

```json
{"date": "YYYY-MM-DD", "cwd": "", "task": "<one line>", "kind": "code|research|writing|analysis|other",
 "directorModel": "<the model ID you run on>",
 "agents": [{"title": "", "id": "", "model": "", "thinking": "", "subtask": "",
             "revisions": 0, "outcome": "", "directorChange": "none|light|heavy|rewritten"}],
 "directorInline": [{"what": "", "why": ""}],
 "skillNotes": "<what in this skill's prompts got in your way or should change>"}
```

`skillNotes` is for the human, who is tuning these prompts. Be specific:
which instruction you worked around, which part of a brief a subagent
misread, what you'd change.
