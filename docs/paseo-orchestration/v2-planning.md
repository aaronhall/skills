# paseo-orchestration v2 planning

Working doc for the v2 rewrite of `skills/paseo-orchestration`. Lives outside
the skill directory so the skills CLI doesn't ship it to installs.

Item IDs (`A1`, `D3`, …) are stable: refer to them in discussion and never
renumber. Mark items done in place.

## How we work through this

1. **Gather evidence first (section A).** Done.
2. **Review v1 against the evidence (section R).** R1–R9 are the discussion
   order. Each topic pulls in the B–J items it touches, and the decisions are
   recorded under the topic.
3. **Rewrite (section K)**, with concision as a hard goal, once R1–R9 are
   decided. This is the baseline.
4. **Then the items no R topic covers** (D5, D6, D7, E3, J1), decided one
   at a time and applied directly to the rewritten skill. (Aaron,
   2026-12-15.)
5. **Follow-ups Aaron flagged for after the baseline:** better prompts for
   every role (G1), the multi-reviewer experiment and research (G2),
   expanding the packages (F3), public benchmarks (F4), the "don't
   overthink" prompt for DeepSeek (F5), how findings were classified
   (G10), and reading context out of the Claude Code harness (B3).

G9 (the reviewer review) was meant to block the rewrite. Aaron changed
that on 2026-12-16: the first-pass rewrite goes ahead, and reviewer work
happens in its own session.

## Status and next steps (2026-12-18)

**Remaining work is in GitHub issues** (milestone `paseo-orchestration v2`, label
`skill:paseo-orchestration`). [#42](https://github.com/aaronhall/skills/issues/42) lists them all in order. Links below
point at the issue for each open item.

- **Decided:** R2–R5 and R7–R10 (R10 was added by Aaron). Decisions are
  recorded under each topic. **Deferred:** R1 (run state and handoffs;
  manual handoffs for now, with a checklist under R1) and the rest of R6
  (folded into G9).
- **First-pass rewrite done and committed (K1, `3abbcca`)**, on branch
  `v2` (renamed from `rotten-pig`), kept off `main` until the scripts
  exist; they now do, and Aaron decides when it merges, since `main` is
  what installs. We're now polishing and updating it. The v2 skill is in
  `skills/paseo-orchestration/`: `SKILL.md` (entry point and file index),
  `roles/` (one **role file** per role, plus `common.md` for the rules
  every role shares), `packages.md`, `models/` (`index.md`, one file per
  model, and `models.json`), and `scripts/`. The v1
  `orchestrator.md`, `worker.md` and `reviewer.md` are deleted (they're in
  git history at `abf8c6f`). `roles/orchestrator.md` got the full cleanup:
  about 40% of v1's size in bytes (14.5 KB versus 36.3 KB), though its
  shorter lines make it longer in lines (288 versus 229). The other role files were only brought in
  line with the decisions and `orchestrator.md`.
- **Aaron's own sessions:** each role file one by one, the reviewer review
  (G9), how the scoper sizes work (R3), and the run files' size, location
  and context cost (B5, which includes where the setup file lives).
  Issues: one review per role plus the shared files ([#16](https://github.com/aaronhall/skills/issues/16)–[#25](https://github.com/aaronhall/skills/issues/25); the
  reviewer's [#22](https://github.com/aaronhall/skills/issues/22) covers G9, the scoper's [#18](https://github.com/aaronhall/skills/issues/18) covers R3), and B5 [#29](https://github.com/aaronhall/skills/issues/29).
- **Scripts:** written, reviewed and live-checked (2026-12-16); see
  "Scripts for the scripts agent" below. The four hyphenated scripts were
  renamed to underscore names (PEP 8) on 2026-12-18: `ci_wait.py`,
  `run_tests.py`, `spawn_args.py` and `tick_issue.py` (done by a DeepSeek
  agent, reviewed clean by an Opus agent; tests now import the scripts
  directly). `send.py` reached 100% line and branch coverage with #11
  (2026-12-18).
- **Models (2026-12-17; details under F1):**
  - A model usage guide for leads, built from the profiling research:
    `models/index.md` (rules, a picking table, costs) and a "when to use
    it" file per model. Leads read the index, then only their candidates'
    files. Spark is removed; Ember is added, connected to pi, and allowed
    only at `xhigh` and `max`. Ember has never been spawned yet.
  - `models/models.json` maps shorthands to exact spawn values, and
    `spawn_args.py` resolves every spawn through it. The setup file holds
    shorthands only. Aaron picks lead and reviewer models per run
    (packages are presets) and per issue (`package.issues`); the spawner
    picks each scout's and implementer's model. Spawns carry `model=` and
    `thinking=` labels, and `poll.py` watches every available model's
    usage quota.
  - Ruled (Aaron, 2026-12-17): leads may give helpers Claude models,
    with a reason; the merge reviewer's model stays in the package.
- **Then:** the items no R topic covers (step 4 above) and the follow-ups
  (step 5).
- **Before the first run (proposed by the lead, 2026-12-16; not yet
  decided by Aaron):**
  - ~~Move every role onto the `send.py` protocol.~~ Done (Messaging
    protocol below).
  - ~~Turn the nit-fixer off for the first run.~~ **Done, and more:
    the nit-fixer is retired** (Aaron, 2026-12-17; see R6).
  - An end-to-end smoke run on the scratch repo
    `aaronhall/paseo-orch-scratch`: two or three toy issues, cheap models,
    one wave from scoper to the wave PR. Each script was live-checked on
    its own; the whole flow has never run. Issue [#27](https://github.com/aaronhall/skills/issues/27), blocked by the
    pre-run fixes ([#4](https://github.com/aaronhall/skills/issues/4)–[#14](https://github.com/aaronhall/skills/issues/14)) and every role review.
  - When `v2` merges to `main` (`main` is what installs): Aaron will
    decide.
- **Open to-dos:**
  - **Messaging protocol: decided and built (2026-12-16 and -17).** No
    finish notices between roles; every message goes through `send.py`.
    Rulings, Paseo's notice mechanics and what's still open: **Messaging
    protocol** below. `send.py` hardened and every route enforced
    ([#11](https://github.com/aaronhall/skills/issues/11), 2026-12-18). Open: Aaron reviews its routing table.
  - **Harness audit: done (2026-12-16).** The compaction self-report is
    removed from `common.md`; the sizing target in `scoper.md` stays
    until Aaron reviews the scoper. Follow-ups:
    - **Paseo tooling only (Aaron).** Strong prompts in `common.md` and
      every role file so agents use only Paseo tooling: never the
      harness's own subagents, background tasks, monitors or scheduled
      wake-ups. Claude Code inside Paseo has both its own subagent tool
      and background shell (verified), so a Claude lead could run its
      scouts as Claude subagents on Claude models, unlabelled and
      invisible to `poll.py`. `reviewer.md`'s "No subagents" doesn't say
      which kind it means. **Written (2026-12-17), awaiting Aaron's
      review:** a **Paseo tooling only** section in `common.md` (agents,
      waiting, messages, and why), one line in every role file's Never
      list, and reviewers spawn no scouts or implementers (Aaron,
      2026-12-17; `reviewer.md` and `common.md`'s never-spawn list).
      Previews (the orchestrator running a lane's app for Aaron) are cut
      from `orchestrator.md` (Aaron, 2026-12-18): no prompting about
      harness mechanics we don't understand, or problems we haven't seen.
      Still open, with it (Aaron): are there
      cases where an agent needs Paseo MCP because the CLI has no
      equivalent? And are CLI calls actually cheaper than MCP calls for
      Paseo? Also unverified: whether Paseo-spawned pi agents get Paseo's
      MCP tools (package C runs leads and the merger on pi; on the
      macbook pi loads MCP through `pi-mcp-adapter`). Issue [#26](https://github.com/aaronhall/skills/issues/26).
    - **`gate.py` is now `run_tests.py` (Aaron, 2026-12-18).** Its
      chunked `wait` existed so a lead's turn wouldn't end mid-gate and
      fire a finish notice; nobody gets finish notices now. The agent
      starts a run and ends its turn, and the runner wakes it with one
      queued `paseo send` (never to an archived agent) pointing at the
      result. No shell limit matters any more. `poll.py` doesn't count an
      agent waiting on a run as idle or stalled, and reports a wake that
      never arrived. The host-wide slow lock, fresh log per run and
      dead-runner detection are unchanged. The orchestrator checks that
      the gate commands in `setup.json` are still accurate before
      launching leads, and warns Aaron when they aren't. Spotting an
      issue that might need them changed is the scoper's job (it reads
      the issue; the orchestrator doesn't): it adds a `gates:` line to its
      hand-off, which the orchestrator passes on. 100% line and branch
      coverage on both scripts. Live-checked against the Paseo daemon (a real wake
      delivered; an archived agent left alone). Reviewed by an
      independent Sonnet 5.5 agent; its findings were fixed: `stop`'s
      SIGKILL no longer kills the runner (the command has its own
      session, and the runner escalates itself and still wakes the
      agent), a run's first milliseconds no longer read as failed,
      `poll.py` reads runs before agents, and a run with no result after
      `--test-run-max` (2 h) is reported. [#12](https://github.com/aaronhall/skills/issues/12) (2026-12-18): `ci_wait.py`
      now skips archived agents. A `paseo send` that times out but was
      delivered is still retried; duplicate wakes are accepted and
      `common.md` tells agents to ignore one they've already acted on
      (Paseo's `send` has no idempotency key).
    - **Move `.pi/paseo-orchestration` to `.paseo-orchestration` in the
      project root.** The state directory is named after the pi harness.
      Part of B5, [#29](https://github.com/aaronhall/skills/issues/29).
  - **Explore a mechanism for stuck agents (Aaron, 2026-12-16).** The
    prompting was removed; build something that detects a stuck agent and
    makes it actionable. `poll.py` already reports possible stalls (no
    change in a lane's state, agents or git for `--stall-after`) and
    agents that went idle without reporting; the orchestrator no longer
    has instructions for either. What the orchestrator should do with
    those findings meanwhile (e.g. pass them to Aaron as they are) is
    deferred too (Aaron, 2026-12-17). Issue [#30](https://github.com/aaronhall/skills/issues/30).
  - `docs/orch-v2-research/all-agents.json` (see Housekeeping; Aaron is
    leaving it as is).

## Messaging protocol (decided 2026-12-16 and -17)

Moved out of Status on 2026-12-17; the history of how the protocol was
settled, kept for its reasoning.

- **Messaging scrub: done (Aaron's rulings, 2026-12-16).** Every
  message an agent sends now names its delivery: `steer` (Paseo's
  default from an agent: joins the running turn, lost if that turn stops
  before reading it), `queue` (waits for the turn to end) or
  `interrupt`. Scripts already passed `--behavior queue`. (The
  finish-notice parts below, notices on for questions and the `WAITING`
  ending, are superseded by the protocol decision further down.)
  - Feedback to the collector: `queue`, notices off. (Correction: this
    does *not* give one message per turn. Queued messages that reach a
    busy agent are merged into its next turn; see the protocol decision
    below. The tally-edit race TODO is still settled, because the
    collector is the only agent that edits the log.)
  - Merger → lead and merge reviewer → landed lead questions: `queue`,
    notices on. The asker then ends its turn with the new
    `WAITING: <agent ID> <what you asked>` ending (`common.md`), and a
    spawner that sees `WAITING` ends its turn with one word.
  - Aaron's answers relayed by the orchestrator: `queue`. The agent
    that asked has already ended its turn with `NEEDS_HUMAN`.
  - Takeover steers stay as they are: takeovers aren't a v2 concern.
  - All prompting about stuck agents (v1's nudge, look, wait and
    replace steps) is removed from `orchestrator.md` (Aaron): he's never
    seen it needed, and it would need better tooling to be actionable.
    Provider-error retries stay, under **Watching**.
  - **Open: how a lead answers a question after its hand-off.** First,
    how Paseo's finish notices actually work (Paseo source in Lunar,
    `finish-subscriptions/`, unchanged at `v0.21.3`; tested live
    2026-12-16 with throwaway Haiku agents, watching
    `~/.paseo/finish-subscriptions.json`):
    - A subscription comes only from one message sent by an agent
      (`create_agent` or `send_agent_prompt`) with `notifyOnFinish` on.
      Being a parent subscribes you to nothing else, and a person's
      message (the app, an agentless `paseo send`) subscribes nobody.
      Nothing unsubscribes.
    - It ends at the first turn end where the agent has no pending work:
      agents it's waiting on, background work, or queued messages.
    - If the agent ends a turn with pending work, the subscription
      **follows** it: each later turn end sends the subscriber a notice
      ("It still has agents it is waiting on…"), including turns
      someone else started, until the agent settles or 24 hours pass.
      Turns that only read a finish notice don't send one (Paseo fix,
      2026-12-04).
    - Paseo added following on 2026-11-26 (PR #10864), before v1's runs.
      It's why v1's orchestrator heard workers' later turns (workers
      waited on their subagents), why an orchestrator that spawned
      another kept being woken by its turns (an orchestrator always waits
      on agents), and v1 `orchestrator.md`'s "finish-notice loop".
    - Live results: a no-pending-work agent notified its spawner once,
      and later turns (someone else's, or the parent's notify-off
      message) notified nobody; agent A's message notified A once and
      not the parent. An agent that spawned a helper and ended its turn
      got followed: its parent got notices for `WAITING`, for a turn an
      agentless send started (`MIDDLE`), and the final `FINAL`.
    - For v2: the orchestrator hears a lead's turns, including Aaron's
      chats and any merger question, until the lead hands off with no
      helpers still running. After that, a merger's question wakes only
      the merger. `lead.md` still has no rule for answering.
    - Superseded by the protocol decision below.
- **Messaging protocol: no finish notices, every message through
  `scripts/send.py` (Aaron, 2026-12-16).** Following, merged turns and
  "who hears this turn" made finish notices too hard to predict, so v2
  stops using them between roles.
  - **The rule.** No role subscribes to another role's turns: every spawn
    and every message between roles has notices off, and every message
    between roles goes through `send.py`. A role reports by sending a
    queued message (hand-off, `NEEDS_HUMAN`, report) and then ends its
    turn. This is the merger's existing pattern, now applied to all.
  - **The exception: helpers (Aaron).** A helper is an agent that talks
    only to its spawner: a lead's scouts and implementers. They keep
    Paseo's default: the lead spawns them with notices on and reads
    their final response. They use `send.py` only for `FEEDBACK`. The
    orchestrator never subscribes to the lead, so following inside a
    lead's team can't reach it.
  - **The merger spawns the merge reviewer, and it reports through
    `send.py` like any other role (Aaron, 2026-12-17).** The merger keeps
    spawning it, rather than the orchestrator: an orchestrator-run merge
    review would add three hops per hand-resolved conflict, fill the
    blind orchestrator's context with merge details it can't judge, and
    hold the wave PR behind the orchestrator's queue. Its verdict is in a
    review file on disk, so it stays auditable. Aaron calls it the
    merger's helper, but unlike scouts and implementers it reports with
    `send.py` (it also asks landed leads questions): the merger spawns it
    with notices off, and it sends its verdict with `send.py --to
    merger`.
  - **`send.py`** (written, 17 unit tests, live round trip 2026-12-16;
    Aaron to review): always `paseo send --behavior queue --no-wait`,
    run with the agent's own `PASEO_AGENT_ID`, so Paseo names the sender.
    Verified live: a command-line send from an agent shows the sender's
    ID to the recipient and creates no subscription. Targets:
    `orchestrator` (the wave state's `owner`), `merger` (its
    `mergerId`), `feedback-collector` (its `feedbackCollectorId`, since
    #6), or an agent ID. Kinds:
    `HANDOFF`, `NEEDS_HUMAN`, `REPORT`, `QUESTION`, `ANSWER`, `RELAY`
    (orchestrator only: Aaron's answer), `RETRY` (orchestrator only:
    carry on after a provider error; Aaron, 2026-12-17), `FEEDBACK`
    (collector only). Since #11 (2026-12-18) every pairing is enforced:
    `send.py`'s `ROUTES` table lists, per kind, which role may send it to
    which, and refuses the rest. A sender's role is the state's `owner`
    or its `role` label. A `QUESTION` carries
    the exact `send.py` command for answering it, and `send.py` tells the
    sender what to do next ("End your turn now").
  - **Merging (verified in Paseo's code, and live in test T6).** Queued
    messages that reach a busy agent are delivered together as one
    prompt in arrival order, each marked with its sender
    (`agent-messages/delivery.ts`: a 2 s quiet window, 10 s at most).
    Every role must handle several messages in one wake-up.
  - **What it costs.** Errors and permission prompts no longer arrive
    as notices, so `poll.py` reports them: at once, on its next sweep
    (default every 120 s). An agent that went idle without reporting is
    reported after the grace period as well (default 300 s), since its
    report may still be on its way. And the hand-off becomes a tool call
    the model has to make rather than its final response, which the
    harness guarantees. Unknown how often pi or DeepSeek models forget.
  - **Background scripts stay as they are (Aaron).** `poll.py`,
    `ci_wait.py` and `run_tests.py` keep waking agents with an agentless
    `paseo send --behavior queue`; they aren't agent-to-agent messages.
  - **Done (`564058a`).** `spawn_args.py spawn` sets `notifyOnFinish`
    true only for scouts and implementers. `spawn_args.py handoff` prints
    the one-line hand-off as plain text, piped to `send.py --kind
    HANDOFF --message-file -`, and no longer takes `--merger`. `poll.py`
    reports lane agents' errors and permission prompts at once (the
    merger's already were). The finish-notice wording is gone: an idle
    lane agent is reported as "idle since <time> …, lane state unchanged
    since" ("stopped without reporting" is only in its docstring).
  - **Role files: done (Opus subagent at high effort, checked by the
    lead).** `SKILL.md` and every role file except `scout.md` and
    `implementer.md` (which already report in their final response) now
    use `send.py`. `WAITING`, `send_agent_prompt`, `activeTurnBehavior`
    and `notifyOnFinish` are gone from the role files. Choices made in
    the pass:
    - A scoper's scouts are helpers too, since nothing subscribes to the
      scoper.
    - A merge reviewer sends every escalation to the merger as a
      `HANDOFF` starting `NEEDS_HUMAN:`, environment problems included,
      so the merger isn't left waiting.
    - If `send.py` fails twice, the agent puts the message in its final
      response and ends its turn; `poll.py` then flags it idle.
    - A role's final response is one line saying what it sent.
    - Re-briefing a failing implementer means spawning a new one: a
      `send.py` message to an existing helper brings no finish notice,
      so the lead would never wake.
    - The orchestrator-takeover step that steered every agent mid-turn
      is gone: `send.py --to orchestrator` reads `owner` on every send.
    - `send.py` gained `--to merger` (the wave state's `mergerId`),
      because a merge reviewer had no way to learn the merger's ID.
    - Rulings on the pass (Aaron, 2026-12-17): the provider-error retry
      is a new `RETRY` kind, orchestrator only. `spawn_args.py` no longer
      takes `--orchestrator` for the merger, whose spawn message no
      longer names the orchestrator (it uses `--to orchestrator`); the
      orchestrator records the merger's ID as `mergerId` in the state.
  - **Still open.**
    - Aaron reviews `send.py`'s routing table (`ROUTES`), which is the
      protocol's vocabulary. It was built strictly from the role files
      ([#11](https://github.com/aaronhall/skills/issues/11)), so any flow they don't describe is refused.
    - `poll.py` may flag a lead once as idle after it answers a
      `QUESTION` after its hand-off. Its docstring accepts one message
      per such turn.
    - The smoke run should check how often agents forget to send their
      report, and that pi agents can run `send.py`. Both in [#27](https://github.com/aaronhall/skills/issues/27).

## Where every B–J item stands (2026-12-18)

The B–J items' own checkboxes have now been updated for the ones R topics
settled. This is the map.

- **Not discussed yet:** C2 (reworded to the cost of a new session
  getting oriented; A1 found agents start in 1–3 s), C3 (do
  workers and reviewers have the best tooling?), D1 (`paseo usage` in the
  global agent instructions, outside this skill), G7 (a real
  Opus-versus-Sonnet reviewer A/B).
- **Decided under an R topic:** B1 (R2, R10), C1 and C4 (R2, scripts
  stubbed), E1 and E2 (R3, the scoper), E4 (R5), F2 (R3, R4), G3 (R4: no
  reviewer subagents for now), G4 (R8), H1 (roles), I1 and I2 (R7), L1 and
  L2 (done).
- **Done outside the R topics:** F1 (model guide and helper model picks,
  2026-12-17), D2 (`poll.py` writes usage to disk).
- **Deferred to a session or project:** B2, D3 and D4 (R1), B5 (Aaron's run-files session), G9 itself
  (Aaron's reviewer session), and G5 and G8 (folded into G9).
- **After the baseline (steps 4 and 5):** D5, D6, D7, E3, J1; B3, F3,
  G1, G2, G10 (G10's research is done). F4 and F5 are done (Aaron,
  2026-12-18); G1 is folded into the role reviews.
- **Left out for now:** G6, and B4 (the messaging protocol made it moot).
- **K:** K1 first pass done; K2 (concision) continues as Aaron reviews
  each role file.

## First-pass rewrite: the lead's assumptions (to confirm)

Choices made in the rewrite that no discussion settled. Each is marked in
the files as well, as a TODO or plainly.

1. **Setup file.** Setup answers live in `.pi/paseo-orchestration/setup.json`, separate from
   the run state. Every spawn message includes its path, because leads
   need gate commands, teardown, secrets handling and conventions docs.
   That's one mechanical extra beyond "the issue number and nothing else"
   (R10). **To settle in the run-files session (B5)** (Aaron,
   2026-12-16); the alternative is a fixed location every worktree finds
   by itself. ([#29](https://github.com/aaronhall/skills/issues/29))
2. **Resolved package. Confirmed (Aaron, 2026-12-16).** The orchestrator
   resolves the whole package once per run, confirms it with Aaron once,
   and records it in the setup file. Roles that spawn helpers read their
   exact spawn values from there. v1 confirmed every assignment before its
   first spawn. **Changed (Aaron, 2026-12-17):** exact spawn values live in
   `models/models.json`, which `spawn_args.py` reads. The setup file's
   package holds shorthands and thinking levels only, and the orchestrator
   confirms that table with Aaron once per run; nobody resolves strings
   by hand.
3. **Superseded (Aaron, 2026-12-16):** a wave is defined by its parent
   issues, and it's finished when every parent issue in it is finished.
   Sub-issues are invisible to the orchestrator (R3 revision). Original
   assumption: **Waves follow dependencies.** Because merging waits for the end of a
   wave, a wave is the sub-issues whose dependencies have all merged. A
   sub-issue that depends on one in the same wave goes in the next wave.
4. **Where agents run. Confirmed (Aaron, 2026-12-16), then changed for
   the merger:** it now has its own workspace and worktree and spawns
   merge reviewers there (R8 revision). Original: The scoper and the merger run in the
   orchestrator's checkout's workspace and write nothing there. The merger
   works in each lane's worktree with `git -C`. Merge reviewers run in the
   lane's workspace, spawned by the merger.
5. **P3s after a final PASS** ([#22](https://github.com/aaronhall/skills/issues/22)) follow v1 until G9 decides: a new lead fixes
   or declines them, and a new reviewer checks the result.
6. **Per-stage disposition: kept** (Aaron, 2026-12-16, reversing the
   first pass). The first pass replaced it with a severity rule (always
   fix P1 and P2), which would bind a frontier lead to a weaker reviewer's
   design calls. `discretion` exists for packages like A, where the lead is
   stronger than the reviewer: the reviewer catches what the lead missed
   and doesn't make architecture or approach decisions. Defined in
   `roles/lead.md`, set per stage in `packages.md`, and passed to fix-round
   leads in the spawn message. `Contested` stays cut (R9); what a later
   reviewer does with a declined finding is a G9 question.
7. **Package defaults** for the new roles are guesses: scoper `opus`
   xhigh; scout, implementer and feedback collector `deepseek`
   max (the collector since lowered to `high` with the model profiling
   research, `65e3d31`); merger on the lead's model; merge reviewer on the last stage's
   reviewer model. Packages A–C are otherwise v1's, translated to roles.
   The scout and implementer defaults are gone: their spawner picks their
   model (F1, Aaron, 2026-12-17).
8. **Compaction tripwire.** The orchestrator can't see Claude context, so
   an agent that gets auto-compacted reports it itself, through the
   feedback collector. **Removed from `common.md` (Aaron, 2026-12-16)**:
   it's harness-specific. The sizing target in `scoper.md` stays.
9. **State file.** v2 layout in `roles/orchestrator.md`, keyed by
   issue (sub-issues are the lead's, R3 revision), with an `owner` field for manual handoffs (R1).
10. **Tracking issue** ([#17](https://github.com/aaronhall/skills/issues/17)) is kept as an optional setup item, with a TODO
    asking whether it's still needed.
11. **models.md** (now `models/index.md`): Codex modes removed (never used, R9).

## Scripts for the scripts agent

**Done 2026-12-16** (committed on `v2`, `9e61081` to `05aad11`). Each script
was written by its own Opus agent, reviewed by a second, independent Opus
agent, fixed by its author, and wired into the role files by the lead.
Every script has 100% line and branch coverage (`send.py` since #11), and
each was checked live
against the throwaway private repo `aaronhall/paseo-orch-scratch` and the
real Paseo daemon (0.21.3). The setup-file fields they read are in
`skills/paseo-orchestration/setup-schema.md` (a draft for B5).

- `spawn_args.py`: renders `create_workspace`, `create_agent` and
  hand-off arguments for every role, helpers included (R10). Every role
  that spawns uses it, so a model can only come from the package.
- `poll.py`: replaces the heartbeat (R2). Paseo schedules can only prompt
  a model, so it's a detached watcher that wakes the orchestrator with
  `paseo send --behavior queue` only when something needs it. Never
  messages an orchestrator that's archived or no longer `owner` (R1).
- `gate.py`: background gate runner, host-wide slow lock (R9). Renamed
  `run_tests.py` (2026-12-18), and it now wakes the agent that started
  the run instead of being waited on.
- `nit-guard.py`: **parked** (Aaron, 2026-12-16) in
  `docs/paseo-orchestration/parked/`, unwired. It guessed comment syntax
  per file extension, and its reviewer found five ways past it. Moot now
  that the nit-fixer is retired (R6, 2026-12-17): the lead checks a
  nits-only round's diff itself.
- `sync.py`: pre-merge sync (R8). Mechanical resolution only for prose
  docs, changelogs and `Cargo.lock`; lanes with merge commits get a merge
  instead of a rebase.
- `ci_wait.py`: detached CI watcher on an exact SHA, waking the merger
  through Paseo (R8).
- `render-heartbeat.py` and `paseo-ctx-usage.py` are deleted (in git
  history), along with their tests.

**Headline goal (Aaron, 2026-12-15): push most of the work to cheap
models.** Today that means DeepSeek Flash 4.1: about a hundredth of
Claude's cost, and capable when handed concrete tasks. Target: DeepSeek
spend at least 10% of Claude spend (cobrowser: 0.5%). Check every decision
below against this.

**Roles, not models (Aaron, 2026-12-15).** The skill and this discussion
define roles. Which model fills each role is a separate mapping that Aaron
owns and re-maps as the landscape changes. See H1.

**The orchestrator is a blind manager (Aaron, 2026-12-16).** It manages
agents (spawn, relay, merge, quota) and makes no project or code decisions.
It shouldn't influence development in any way. Content flows through
issues, issue comments and review files, and agents may ask each other
questions directly. Much of what v1 routes through the orchestrator
doesn't need to go through it. Whether it writes briefs at all is R10.

**Harness-agnostic, as a law (Aaron, 2026-12-16).** No Claude-, pi- or
Codex-specific mechanics, ever. Everything uses a Paseo tool or mechanism,
or tooling we write ourselves. Example: an agent waiting on CI is woken by
our own poller calling Paseo, never by a harness's background-task
feature.

Framing: this skill is a behavioral prototype for **orchard**, which will
mechanize much of it and add a better UI. orchard probably won't reuse the
prompts as written, but they document the patterns it should implement. So
when we decide something, also note whether it belongs in a prompt, in tooling
here, or in orchard.

Sources:

- **cobrowser** (the sample): the latest runs on `fedora`, 2026-12-12 to
  2026-12-13, in the workspace of agent `964cf4cd`. Seven orchestrator
  sessions in a row, 88 agents in total, using skill commit `abf8c6f`. Run
  artifacts are in `fedora:~/projects/cobrowser/.pi/`. Research workspace:
  `fedora:~/orch-v2-research/` (roster, per-session usage table, reports).
- **viceroy**: ignore. It ran on older prompts with weaker models. Use it only
  if cobrowser can't answer a question.

---

## A. Evidence: answers from the cobrowser data

Done 2026-12-14. Full reports: `fedora:~/orch-v2-research/reports/A<n>.md`
(one Opus 5.5 research agent each, DeepSeek Flash 4.1 for bulk reading).
Spot-checked against transcripts: A2, A8. The rest are unverified by the
lead, but each cites its sources.

- [x] **A1** Time sinks. Mechanics cost turns and context, not wall-clock:
      the orchestrator reacts to a finish notice in a median of 16 s, and
      agents start in 1–3 s. About half of its 955 tool calls are
      bookkeeping (18% hand-written state-file patches, 24% sweeps,
      heartbeats and usage checks). Heartbeat turns are 35% of orchestrator
      turns, and 85 of 89 fires led to no action. The real wall-clock losses
      were waiting on Aaron before the first launch (12–56 min in 4 of 7
      sessions), a 56-min dead window from scheduling a wake-up after the
      usage cap had already hit, and the orchestrator re-running gates itself
      (48 of 108 min in one session).
- [x] **A2** Orchestrator context grows 50–150k tokens per active hour and
      already sits at 95–115k before the first spawn. 44% of growth is the
      orchestrator's own output: inline briefs, long commands and state-file
      edits. Heartbeats are 13%. Paseo tool output is only 12%. No session
      compacted. Six handoffs (2 at the usage cap, 1 by Aaron at 340k, 3 at
      wave end) all paid for the missing handoff procedure.
- [x] **A3** Yes, tickets were too big: 20–31k-character issue bodies, 6–14
      acceptance criteria, 4–16k changed lines. But every Opus xhigh worker
      compacts at about 367k tokens, roughly 60–125 calls in, so compaction
      measures session length, not ticket size. Compaction was cheap and lost
      nothing in 10 samples. The real cost was elapsed time and review churn.
      The context guard never worked: it is blind to Claude sessions, and its
      450k split threshold is above the compaction point.
- [x] **A4** Fresh worker per round versus reused worker made no measurable
      quality difference. Fresh sessions run at lower context per call and
      cost about $1–2 to spin up. Reused workers compacted inside 6 of 11 fix
      rounds anyway. Weak evidence (n=1 fresh-per-round ticket) for relaxing
      "never spawn a fresh worker per round".
- [x] **A5** Three rebases happened, and none used the new procedure: the
      original worker rebased, and the normal next-round reviewer checked it.
      It worked, because every conflict was in files both lanes only append
      to. The `abf8c6f` machinery is still untested. Ten PRs merged while
      behind main and without a sync, because orchestrators read the "When"
      rule as optional.
- [x] **A6** Reviewers used no subagents, and workers barely did ($2.84, 0.7%
      of worker spend). About 44% of Opus worker spend (~$171) went to turns
      that only read code. DeepSeek did well on leaf modules with a fixed
      contract and acceptance it could run (zero review findings) and badly
      on behavior-heavy code it couldn't run. Its "verified" claims were
      unreliable.
- [x] **A7** Reviews were accurate (1 clear false positive in 186 findings)
      but missed things the brief didn't point at. A post-merge security
      scout found 4 P2s for $14 that six review loops missed. Opus versus
      Sonnet can't be judged: model and task were fully confounded. The
      review lens matters more than the model.
- [x] **A8** Usage checking works: 5 of 7 orchestrators ran `paseo usage`
      often. The habit wasn't in any prompt, so it was lost at a handoff.
      Usage limits shaped the run (the 5-hour cap twice, weekly usage from
      42% to at least 83% in two days). Some fedora-side problems are listed
      in the report.
- [x] **A9** Most of Aaron's interventions were about running the machine:
      quota (~14 of ~63 messages), status he couldn't see, continuity, and
      ticket size. The skill never mentions quota, pause or takeover.
      `NEEDS_HUMAN` was never used for real. Workers invented their own
      `CONTRACT:`, `BOUNDARY` and `DECISION` signals instead. Several rules
      are contradictory or can't be followed, e.g. foreground gates versus
      Claude's 10-minute Bash cap.

## R. v1 review: topics in discussion order

Lead's review of the v1 skill (`abf8c6f`) against the section A evidence,
2026-12-14. Talk through these in order. Record decisions under each topic.

Working assumption (treated as confirmed: Aaron agreed to R2's
scripts-for-routine-steps direction, which rests on it, 2026-12-15): v2
still has to run real projects
well before orchard exists, and every script we add is a draft spec for
orchard. So when a step is mechanical, the default is to move it out of the
prompt and into code.

**Keep (the evidence says these worked):**

- One ticket = one workspace = one worktree = one branch = one writer.
- All messages relayed through the orchestrator, reviewer independence, and
  the blind r2 review. Only 1 of 186 review findings was clearly a false
  positive (A7).
- The verdict envelope plus a review-file path. Review text never enters the
  orchestrator's context, and Paseo output was only 12% of its context
  growth (A2).
- `tick-issue.py`: a script that checks its own writes. It's the model for
  every new script.
- Model resolution that pins the exact billing route.
- No workarounds for environment problems, headless git, CI checked against
  the exact head SHA, fast-forward-only syncs, and the failure-recovery
  forensics steps.

**Topics:**

- [ ] **R1 No model of a run longer than one session.** [#28](https://github.com/aaronhall/skills/issues/28) *(Deferred by
      Aaron 2026-12-15; moved on to R2. Questions still open.)* The state file
      (`orchestrator.md:22`) has no owner field and no history. Nothing in
      the skill covers quota, pause, or handing a run to a new orchestrator.
      cobrowser was seven orchestrators in a relay, and every handoff lost
      something: a stale owner, briefs hard-coded to the old orchestrator's
      ID, a retired orchestrator woken up that overwrote the state file, two
      parallel orchestrators each with its own state file. State was edited
      about 164 times with one-off Python (A2, A8, A9).
      Proposal: a run directory with `state.json` (current truth) and
      `events.jsonl` (append-only log of spawns, verdicts, merges, rulings,
      usage readings and handoffs). One CLI, `run.py`, is the only way to
      touch them: typed edits, `usage`, `status`, `handoff`, `pause` /
      `resume`.
      **Archive, verified 2026-12-15** (Paseo source at v0.21.1, v0.21.3
      and v0.21.4, read in Lunar `~/projects/paseo`; not tested live):
  - Archiving an agent stops finish notices to it. The subscription is
    suppressed and ended when its subscriber is archived
    (`bootstrap.ts` `callerIsActive` checks `archivedAt`), and notices are
    sent with `unarchive: false`, which is a no-op on an archived agent
    (`agent-prompt.ts` `sendPreparedPromptToAgent`).
  - Any `send_agent_prompt` to an archived agent unarchives and wakes it.
    The MCP tool has no `unarchive` option, and the default is `true`. So a
    worker sending `STARTED` to a stale orchestrator ID revives it.
  - Finish subscriptions belong to the agent that sent the prompt, and no
    tool subscribes without sending a prompt, transfers a subscription, or
    unsubscribes. A successor gets no notices from agents that were already
    mid-turn at the handoff; an archived predecessor's are dropped.
    Implication: archive is necessary but not sufficient. `run.py` needs an
    owner check on every write, and the successor has to re-subscribe to
    running agents (a short steer to each, or the sweep). A Lunar
    `follow_agent` / `unfollow_agent` pair would fix this and B4 together.

      Open questions:
  - Should two orchestrators be able to run on the same repo at once? Lean:
    no. One orchestrator per repo, with parallel work done as parallel
    tickets.
  - Who triggers a handoff? Lean: the orchestrator proposes it at a context
    or elapsed-time threshold, and Aaron confirms.
  - What's the default usage policy? Lean: pause on a projection, not a
    fixed 95%, with resume scheduled first, set per run.

  Touches B2, C4, D1–D4.

  **Deferred again (Aaron, 2026-12-16):** handing off by hand is fine for
  now, as long as the new orchestrator can read the state file. The manual
  takeover steps are in `roles/orchestrator.md` (**Taking over a run**):
  archive the old orchestrator and never message it (a revived one
  overwrote the state file in cobrowser), set `owner` to the new one
  (`send.py` and `poll.py` follow `owner`), restart `poll.py`, and check
  the state against Paseo, git and the PRs. *(Updated 2026-12-17: the
  first checklist, from finding 18 in `key-research-findings.md`, also
  rotated the heartbeat and re-subscribed to running agents' finish
  notices; v2 has neither.)*
- [x] **R2 The model does the mechanics.** The heartbeat wakes the model
      every 5 minutes, and 85 of 89 wake-ups found nothing to do
      (`orchestrator.md:156`). The model types out every brief (`:114–143`).
      Merge (`:219`) and rebase (`:193–202`) are step lists written in
      prose. About half of the 955 orchestrator tool calls were bookkeeping
      (A1). Direction: extend the `tick-issue.py` pattern. Any step with one
      right answer becomes a script, and prose is kept for judgment. Review
      the existing scripts' code here. Touches B1, C1–C4.
      **Decided (Aaron, 2026-12-15):** yes. Routine steps with one right
      answer become scripts; judgment stays in the prompt. Which scripts,
      the heartbeat replacement, and the code review of the existing
      scripts happen during the rewrite (K).
- [x] **R3 Nothing sizes tickets, and the guard can't fire.** Checking a
      ticket's scope gets one line (`orchestrator.md:109`). The worker's "too
      big" report (`worker.md:32`) fired 0 times in 17 workers. The context
      guard (`orchestrator.md:155`) can't see Claude sessions, and its 450k
      split point is above the ~367k where they auto-compact (A3).
      Direction: a planning and sizing step before launch, plus tripwires on
      compaction count and elapsed time. Touches B3, E1, E2, H1.
      **Decided (Aaron, 2026-12-15):**
  - Goal: small tasks, for quality (drift as context grows, somewhere
    past ~150–300k) and cost (small, well-specified tasks don't need a
    frontier model and can review and fix themselves).
  - New role, the **scoper** (covers E1, E2, and H1's planner and sizer).
    A strong model that translates between the issue writer (the product
    role: Aaron or agents) and the lead worker, so how the original issue
    was written matters less. Runs just before a ticket launches, against
    current main, so the scope isn't stale.
  - Scoper steps: decide whether the issue fits one worker session and
    split it if not; for each piece, read the code and write an issue body
    that matches it; break it into subtasks, each with a fixed interface
    and acceptance it can run itself (A6), and assign each a model (F1).
  - Structure: the original issue stays the user story. Its GitHub
    sub-issues are 1:1 with lead worker sessions (one workspace, branch and
    PR each). The lead does each subtask itself or delegates it to a
    subagent on the assigned model. Subtasks are a list in the sub-issue
    body, not more GitHub issues (confirmed by Aaron).
  - Tripwire: a worker auto-compacting means the scope was too big. Log it
    as feedback for the scoper. Replaces the context guard.
  - No approval gate. During v2 testing Aaron reads the scoped issue and
    sub-issues.
  - How the scoper sizes work is open. Aaron will settle it in a separate
    conversation (2026-12-16).
  - **Revised (Aaron, 2026-12-16): sub-issues are not lanes.** A sub-issue
    is the scoper's decomposition of one issue, a way to define how the
    lead's team (implementers, scouts) is used. Sub-issues get no PRs,
    review loops or CI runs of their own. The parent issue is the lane:
    one branch, one PR, one review loop, and only parent issues merge to
    main. Only the lead commits. Branches for sub-issue work are optional,
    at the lead's discretion (e.g. parallel work protected from the head
    moving underneath it); never a PR for them. The scoper recommends how
    to parallelize; the lead runs its own team however it sees fit, with
    no guardrails. Supersedes "sub-issues are 1:1 with lead worker
    sessions" above. The scoper's job is to write the lead's prompt, and
    the lead is the orchestrator of its own universe. The orchestrator,
    merger and reviewers never see sub-issues; they deal only in issues.
    Sub-issues replace the scoper's subtask list. Role files updated
    2026-12-16: of the role files, only `scoper.md`, `lead.md` and
    `implementer.md` mention sub-issues (`SKILL.md`'s file index and
    `agents/openai.yaml` name them too), and the orchestrator is told never to read them. Open for
    the scoper session: sizing and splitting, and whether the scoper's
    `Scope` goes in a comment (the draft) or the issue body.
- [x] **R4 Delegation advice has no triggers, and one claim is false.**
      "Delegate freely" (`worker.md:39`) gives no triggers.
      `orchestrator.md:148` and `:229` claim delegation keeps worker context
      flat; it didn't. `reviewer.md` never mentions subagents. 44% of Opus
      worker spend went to reading code (A6). Direction: concrete triggers.
      Delegate reading from the first step, and delegate self-contained
      modules whose interface is already committed and whose tests the
      subagent can run. Touches F1, F2, G3, L1.
      **Goal (Aaron, 2026-12-15):** DeepSeek spend at least 10% of Claude
      spend. Baseline in cobrowser: $2.90 versus $539 (0.5%, from
      `usage.tsv`; the 27 DeepSeek agents were workers and reviewers, not
      only subagents). The scoper's subtask list with a model per subtask
      (R3) is the main trigger.
      **Decided (Aaron, 2026-12-15):**
  - New **scout** role: reads code and reports back. The lead verifies
    only the claims it will act on. Aaron suspects verification will eat
    the savings if the lead re-reads the same files; scout reports cite
    `file:line` so a check is a targeted read. Treat as an experiment.
  - Reviewers don't use subagents for now: reading the code themselves
    may give a more independent perspective. Revisit in R6.
  - L1's learning: Opus doesn't like delegating (reason unknown). The core
    v2 experiment: does output quality drop significantly when cheap
    models do most of the work under a frontier lead? Measure against the
    cobrowser baseline (review findings per ticket, A7) and the spend
    share above.
  - The scoper's model assignments are **binding**. The lead hands each
    subtask to its assigned model, and doing one itself needs an
    escalation with a reason. The scoper is better placed to choose
    models than the lead. *(Superseded in part, Aaron, 2026-12-17: the
    scoper's assignment of sub-issues to implementers stays binding, but
    the lead picks the model each implementer runs on. See F1.)*
  - If an implementer fails the same subtask twice, the next step is the
    lead's call (re-brief, split, or do it itself), stated in its summary
    comment (Aaron, 2026-12-16).
- [x] **R5 "Never a fresh worker per round" isn't backed by data**
      (`orchestrator.md:148`). There was no quality difference, and reused
      workers auto-compacted in the middle of 6 of 11 fix rounds anyway
      (A4). Direction: a rule for when to swap workers between rounds, plus
      a standard notes file. Touches E4.
      **Decided (Aaron, 2026-12-15):** a new lead session every review
      round, always. No rotation rule, so it doesn't depend on measuring
      Claude context (B3). Every lead keeps a notes file (decisions with
      reasons, gate commands, lessons) that the next one reads.
      *(Aaron, 2026-12-16:)* Not issue comments: too meta, nothing to do
      with the issue itself. One append-only file per issue next to the
      run state, `<setup dir>/notes/<N>.md` (`roles/orchestrator.md`),
      excluded from git. Only one lead works an issue at a time, so
      there's one writer per file.
- [ ] **R6 Reviews are accurate, but the brief narrows them and rules
      conflict.** [#22](https://github.com/aaronhall/skills/issues/22) Missed bugs were outside the brief's "sharp edges" list
      (`orchestrator.md:140`, A7). Rules that conflict:
  - "Re-review nits even on PASS" (`reviewer.md:44`) versus packages exiting
    on PASS (`packages.md:30`).
  - "Same reviewer session every round" (`reviewer.md:49`) versus Aaron's
    fresh-per-round ruling.

  There's no severity rubric. "Contested" was used once in ~44 rounds, and
  packages B and C never ran. Direction: treat sharp edges as a minimum,
  have reviewers re-derive acceptance from the issue, split multiple
  reviewers by focus, and pick one reuse policy. Touches F3, G1, G2, G5–G8.
  **Decided so far (Aaron, 2026-12-15):**
  - Try a new reviewer session every round. That needs a way for a new
    reviewer to know the review history. v1 has none: it relied on the
    same session remembering, and nothing tells a new reviewer to read
    earlier review files or the lead's `Diverged:` comments. Designed in
    G9.
  - Everything else about review (what the brief covers, whole change
    versus new range, severity) is deferred to G9, Aaron's reviewer
    session. It no longer blocks the rewrite (2026-12-16).
  - One reviewer per round for now. Multi-reviewer work is a follow-up
    (G2).
  - Keep packages and expand them later (F3).
  - Nits get fixed, but by a cheaper model in a new role, not the lead's
    model. No extra review round just for nits. The role is purely
    mechanical; name not chosen ("polisher" rejected as too opinionated). Caveat: cobrowser's severity grades were
    unreliable (Opus filed at least five real bugs as P3, A7 §2.6), so this
    depends on G9's severity rubric.
    **Superseded (Aaron, 2026-12-17): the nit-fixer role is retired.**
    Every fix goes through a lead, which hands it to its helpers. Nits
    found in a FAIL round are fixed in the next fix round alongside the
    other findings, so a reviewer sees them. A last-stage PASS with only
    Nits open gets a nits-only lead round with no review after it: one
    implementer applies the Nits, and the lead reads the whole diff and
    accepts only changes to docs, comments and the PR body (it replaces
    the parked `nit-guard.py`). A PASS with open P3s still follows v1
    until G9. Nits are still fixed by a cheap model, with no review round
    just for them.
  - **Fix rounds delegate (Aaron, 2026-12-17).** `lead.md` gets strong
    guidance to hand review and CI fixes to implementers and scouts, in
    parallel when findings touch different files and in order when they
    share files. The lead decides, briefs, verifies and integrates.
    Fixing a finding itself needs a reason in its summary comment: that
    rule is the lead's drafting, softer than a sub-issue (where doing it
    yourself needs a `NEEDS_HUMAN`). Aaron hasn't said whether it's strong
    enough.
    `spawn_args.py` gained `--fix <name>` for implementers, since fixes
    aren't sub-issues. Rejected: mapping P1–P4 to models (Aaron's first
    idea, dropped: severity doesn't predict how hard a fix is), and having
    the reviewer label each finding's fix difficulty or suggest a model
    (the lead's proposal). The reviewer grades consequence only; routing
    is out of scope for that role.
    Which model suits which fix is a separate research session of
    Aaron's (F1).
- [x] **R7 The escalation rules don't match what agents did.** No agent used
      `NEEDS_HUMAN` for real; workers invented `DECISION`, `CONTRACT` and
      `BOUNDARY` messages instead. About a page of rules
      (`worker.md:16–18`, `reviewer.md:14`, `orchestrator.md:157`) exists
      only to work around Paseo having no way to unsubscribe from notices
      (A9). Direction: make the non-blocking signals official, fix
      unsubscribe once in Paseo or Lunar, then delete the workaround rules.
      Touches B4, I1, I2.
      **Decided (Aaron, 2026-12-15):** unsubscribe (B4) is deferred to the
      Lunar project, outside this skill. Until it lands, v2 keeps a
      workaround for the notice loop. *(Superseded 2026-12-16: roles no
      longer subscribe to each other's turns (**Messaging protocol**), so
      there's no loop to work around.)*
  - No official `DECISION:` message and no granular decision log. Scoping
    ahead (R3) should remove most of cobrowser's `CONTRACT:` traffic,
    which came partly from poorly scoped issues. At the end of its run, a
    lead writes one comment on its issue summarizing its work and how it
    diverged from the issue's implementation plan, so the reviewer can
    take it into account. Not one comment per change, and not routed
    through the orchestrator: it only matters to the reviewer.
    `NEEDS_HUMAN` stays for "can't continue".
  - Exception: a change to an interface another sub-issue depends on is
    an escalation, not a comment. The scoper fixed that interface, and the
    sibling lead won't read this issue.
  - Feedback log (I1), as a trial: a standing DeepSeek "feedback
    collector" agent. Any agent sends it a message through `send.py
    --kind FEEDBACK`, with no finish notice. It never
    replies; it drops duplicates and appends the rest to one long-running
    GitHub issue, which every host can reach (parallel writes to one file
    on disk won't work). Agents need a stable way to find it (label or
    title, not a hard-coded ID; see R1). **One collector per run**
    (Aaron, 2026-12-16): a super-hack standing in for a real orchard
    mechanism, easy to change later.
  - The issue lives in a new **private** repo,
    `aaronhall/paseo-orchestration-feedback`, because feedback names
    private projects, paths and costs. Created 2026-12-16; the log is
    issue #1, "Feedback log".
- [x] **R8 The longest procedure, rebasing, never ran**
      (`orchestrator.md:183–211`, A5). Orchestrators read the "When" rule as
      optional, so 10 PRs merged behind main without the combined result
      being tested. Every real conflict was in files both lanes only add to
      (Cargo.lock, README tables). Direction: script the mechanical steps,
      test the combined result before merging, name the add-only-files case,
      and keep the stop for real behavior conflicts. Touches G4, L2.
      **Decided (Aaron, 2026-12-16):**
  - The pre-merge sync is mandatory and scripted: bring the branch up to
    date with main, test the combined code, resolve add-only conflicts
    mechanically, and stop on real behavior conflicts.
  - **Merger** (renamed from rebaser) is its own role, with its model set
    by the package (F3). Today's rebases were myopic: in practice the
    worker that happened to trigger one did it (A5), although v1 already
    specified a separate rebase session.
  - Merger prompt: consider every issue the rebase affects, and ask those
    issues' workers for input when the right path isn't clear. It messages
    them directly, not through the orchestrator. The orchestrator gives it
    the context: issue numbers, worker session IDs, and the landed-side
    context v1 already gathers.
  - **Merging waits for the wave by default** (Aaron, 2026-12-16):
    nothing merges until every lane has finished, Aaron gives merge
    permission, and then the merger runs for the whole wave. One merger
    per wave: it decides the merge order and does any rebases. The draft
    `roles/merger.md` also has it press merge, lane by lane, after green
    CI on the exact head SHA (lead's assumption, not confirmed).
  - Merged lanes stay unarchived until the wave ends, so their sessions
    and worktrees are there to ask. (v1 archives right after merge.
    Messaging an archived agent revives it, per Paseo source, untested;
    unknown whether archiving deletes the worktree.)
  - **Revised (Aaron, 2026-12-16): optimistic merging, one merger per
    wave from the start.** Replaces "merging waits for the wave" above:
    waiting on CI after each merge at the end of the wave is too slow.
    - The orchestrator spawns the merger at the start of the wave, with
      context on every issue in it, and doesn't listen for its turn ends.
    - When a PR finishes with a final PASS, the orchestrator hands it to
      the merger at once (without listening) and forgets about it. After
      handing over the last PR it goes idle.
    - The merger decides, at its total discretion, whether to merge a PR
      now or wait, knowing what else is coming. It owns the merge order,
      rebases (immediately on a conflict, or after an in-progress issue it
      conflicts with lands), spawning the merge reviewer, looping, and
      pressing merge. It may ask leads directly. Not archived ones:
      `send.py` refuses archived recipients, which is why lanes stay
      unarchived until the wave is merged.
    - The merger monitors CI. Better tooling needed: ideally CI finishing
      wakes it; otherwise it polls.
    - When everything is merged, it tells the orchestrator, without
      listening.
    - Aaron's "Go" at the start of a wave is the merge permission (into
      the wave branch, once that was added below). If he
      wants to review something first, he and the orchestrator sort it
      out on the fly.
    - CI: a script we write (`ci-wait.py`) polls as often as GitHub allows
      and wakes the merger through Paseo (`paseo send --behavior queue`)
      when CI ends. Not GitHub auto-merge: the merger couldn't be told
      when it fails.
    - The orchestrator hands PRs over with `queue` delivery and no finish
      notice, so a handoff never lands in the middle of the merger's turn.
    - The merger reads issues, not code, until it needs to (a rebase), so
      a wave-long merger shouldn't get near compaction. A merge log is
      optional, if it's cheap.
    - The merger rebases in its own worktree, not the lanes'. Revisit with
      agent feedback after the next run.
    - The merger's escalations go to the orchestrator as messages, since
      its turn ends aren't heard; `poll.py` watches it for errors and
      permission requests. Until `poll.py` exists, a merger stuck on an error
      or a permission prompt is invisible, so Aaron won't run v2 before
      then (2026-12-16). `poll.py` now exists (commit `75111a7`), so this
      blocker is cleared.
    - **Sync policy (Aaron, 2026-12-16):** the merger syncs each PR as
      soon as it's handed over, so the CI run it needs anyway runs once,
      on the latest wave branch. It holds a PR instead when it judges that
      saves time or a rebase. Green: merge, or rebase, review and merge if
      the wave branch moved and it now conflicts. Local gates only after
      the merger resolves a conflict; a clean sync relies on CI. Context:
      GitHub Actions doesn't re-run a PR's CI when the base moves (only on
      opened, synchronize, reopened).
    - **Red CI goes back through review (Aaron, 2026-12-16).** The merger
      tells the orchestrator only that CI failed (issue and head SHA), not
      what failed. The orchestrator runs a fix round: a new lead with that
      SHA, which investigates, then a new reviewer on the last stage, then
      a new hand-off. Counts toward the round cap. Lanes stay unarchived
      until the wave is merged, since fix rounds need their worktrees.
    - **Wave branch (Aaron, 2026-12-16).** Each wave has a branch,
      `wave/<date>-<n>`, created from the base by the orchestrator at the
      start of the wave. Lanes branch from it and their PRs target it; the
      merger merges them into it. The merger opens a draft PR from the
      wave branch into the base at the start, marks it ready when every
      lane is merged or parked, waits for its CI and reports. Nothing is
      defined after that: Aaron merges the wave PR, and handles a red CI
      there himself. This is the test of the combined code. Lead's
      details: lane PRs say `Refs #N` and the wave PR carries a
      `Closes #N` line per issue, because closing keywords only work on
      PRs into the default branch; setup asks whether CI runs on PRs into
      `wave/*` branches.
- [x] **R9 Rules that can't be followed or never fired.** "Run gates in the
      foreground" (`worker.md:51`) can't work under Claude's 10-minute Bash
      limit, so every worker ran them in the background. Never used: Hosts
      (`orchestrator.md:17`), Codex modes (`models.md:33`), REMOTE-STALL,
      Contested. The same rules repeat across files: the notice-loop rule 4
      times, "this turn ends in hand-off or NEEDS_HUMAN" 5 times. Setup is
      re-asked every session, costing 12–56 minutes of waiting on Aaron
      (A1). Direction: cut, deduplicate, and carry Setup answers forward
      from the state file. Touches K2.
      **Decided (Aaron, 2026-12-16):** clean all of this up in the rewrite,
      in line with the v2 decisions. One rule's purpose survives: "run gates
      in the foreground" existed so a worker's turn doesn't end mid-gate,
      which fires a finish notice and wakes the orchestrator for nothing.
      v2 keeps that goal with a gate-runner script (C4): it starts the suite
      in the background, and a wait command blocks for under 10 minutes per
      call, so the worker calls it repeatedly within one turn.
      *(Superseded 2026-12-18: finish notices are gone, so `run_tests.py`
      wakes the agent instead and the agent ends its turn; see Status.)*
- [x] **R10 Who writes briefs?** *(Added by Aaron, 2026-12-16.)* Under
      the blind-manager rule, the orchestrator may not write briefs at all.
      A worker needs only the issue number and other relevant context.
      v1's orchestrator writes every brief by hand (`orchestrator.md:114–145`),
      including scope tightening and the reviewer's "sharp edges", which
      steered what reviewers covered (A7, G10). Lead's lean: the scoper's
      issue is the brief, and a script fills in the mechanics (role file,
      repo, branch, issue number, model from the package, IDs of related
      sessions). Anything that steers review content moves to the scoper or
      G9.
      **Decided (Aaron, 2026-12-16):** the issue is the brief. The
      orchestrator hands a worker its issue number and nothing else. The
      only extras are mechanical and scripted: which role file to read,
      and related session IDs for roles that need them (the merger).
      Guidance on what reviewers should look at comes from the scoper's
      issue body and the lead's end-of-run summary comment (R7).

## B. Orchestrator context and continuity

Claude orchestrators with auto-compact at 400k ran into real trouble, and
400k is already far too much context for an orchestrator.

- [x] **B1** Cut what lands in the orchestrator's context (informed by A2):
      quieter tool output, compact worker hand-offs, delegating sweeps to
      subagents or scripts. *(Settled by R2 and R10.)*
- [ ] **B2** [#28](https://github.com/aaronhall/skills/issues/28) Smooth handoff of a live orchestration to a fresh orchestrator
      session: the wave state file plus a handoff procedure, so a run never
      depends on one session's context surviving.
- [ ] **B3** [#37](https://github.com/aaronhall/skills/issues/37) Context measurement for Claude Code sessions.
      `scripts/paseo-ctx-usage.py` only worked for pi agents on the same
      host, and is now deleted.
      **Follow-up (Aaron, 2026-12-16):** revisit after the baseline and
      find out how to read context out of the Claude Code harness. R3 and
      R5 removed the need for it in the worker loop, but two things still
      depend on it: R1's lean that the orchestrator proposes a handoff at a
      context threshold (the orchestrator is a Claude session), and
      first-pass assumption 8, whose compaction self-report assumes an
      agent can tell it was compacted. A measurement would replace that
      self-report. To stay harness-agnostic, it has to come through Paseo
      or our own tooling.
- [ ] **B4** Let an agent unsubscribe from notifications about messages sent
      to other agents' sessions, even if that means building it in Lunar
      (Aaron's hard fork of Paseo, `macbook:~/projects/paseo`, remote `aaronhall/paseo-lunar`, for
      changes plugins can't make). *Left out for now (2026-12-17):* roles
      no longer subscribe to each other's turns, so only a lead and its
      helpers still use finish notices.
- [ ] **B5** [#29](https://github.com/aaronhall/skills/issues/29) **Run files: size, location and context cost.** Its own
      session with Aaron (added 2026-12-16). Aaron noticed the wave state
      files have grown huge and suspects they feed the orchestrator's
      context growth. What A2 measured (`A2.md`, table rows 1 and 5): the
      biggest state-file cost was **writing** it, 164 hand-written Python
      edits, about 70k tokens of the orchestrator's own output (~4.5% of
      all growth). Full reads were occasional, not every sweep, despite
      v1's instruction: quiet sweeps cost only 1.1–2.5k tokens each. One
      full read cost 23.6k tokens; A2 proposed a `wave-state summary`
      command printing only the live wave (~1–2k). Cover together:
  - What the state file needs to hold, and how the orchestrator reads it
    without loading all of it (for example a CLI that prints only what a
    step needs; overlaps R1's `run.py` proposal).
  - The setup file question: the first pass puts the setup file's path in
    every spawn message. Alternative: a fixed
    location every worktree finds without being told, the repo's shared
    git directory (`$(git rev-parse --git-common-dir)/paseo-orchestration/`),
    which is never committed and survives archived worktrees. Same
    question for the state file and the leads' notes files.
  - Overlaps R1 (state ownership, handoffs) and first-pass assumptions 1,
    2 and 9 (Status section).
  - **Measured 2026-12-16** (`fedora:~/projects/cobrowser/.pi/wave-state.json`
    at the end of the run): 69.6 KB on disk, about 58k characters as
    compact JSON, roughly 14.5k tokens per full read (estimated at 4
    characters per token). Mostly history of finished work:
    - `tickets`: 33 KB across 16 tickets, finished ones included (the
      biggest were #34 parked, #5 archived, #26 merged). Inside them:
      verdict history 7.7 KB, reviewer records 4.9 KB, hand-offs 3.1 KB,
      notes 2.2 KB.
    - Past waves' sections: `wave2b` 13.9 KB, `wave2a` 5.2 KB, `wave1`
      1.1 KB.
    - `humanRulings` 2 KB, `settings` 1.3 KB.
    So most of a full read was history the next step didn't need. History
    fits an append-only log (R1's `events.jsonl`) better than the current
    state.

## C. Orchestrator tooling

- [x] **C1** Script the mechanical steps found in A1 (spawn, brief, relay,
      sweep) so they're one call instead of many turns. *(Settled by R2.)*
- [ ] **C2** [#36](https://github.com/aaronhall/skills/issues/36) Cut the cost of a new session getting oriented. *(Reworded
      by Aaron, 2026-12-16; was "faster spin-ups".)* A1 found agents start
      in 1–3 s, so latency isn't the problem. But a new session costs about
      $1–2 to get oriented (A4), and v2 starts a new lead and a new reviewer
      every round (R5, R6), so that cost multiplies. The leads' notes file
      (R5) is the only thing aimed at it today.
- [ ] **C3** [#35](https://github.com/aaronhall/skills/issues/35) Do workers and reviewers have the best tooling for their jobs?
- [x] **C4** Candidate scripts from A1/A2/A5/A9, roughly by payoff:
      a heartbeat sweep that runs outside the model and wakes the
      orchestrator only on action, a `wave-state` CLI, a brief renderer plus
      a one-call "spawn this round" (briefs passed as file paths and
      addressed by role, never by agent ID), a merge close-out script, a
      gate runner with a host lock, and `rebase-check`. *(Settled by R2.)*

## D. Usage limits, scheduling, and run control

- [ ] **D1** *(Aaron is filing this one himself.)* Add `paseo usage` to the global agent instructions
      (`system-agents-md`) so every agent knows how to check subscription
      usage. Depends on A8.
- [x] **D2** Record `paseo usage` at every `poll.py` sweep and write it to
      disk for later analysis. *(Reworded 2026-12-17: the heartbeat is
      gone. `poll.py` already reads usage every sweep, so this is only
      writing it out.)* **Built:** `poll.py` appends each new reading to
      `<slug>.usage.jsonl` (`log_usage`).
- [ ] **D3** [#28](https://github.com/aaronhall/skills/issues/28) Alert the orchestrator when rate-limit usage reaches 95%.
- [ ] **D4** [#28](https://github.com/aaronhall/skills/issues/28) Reliably pause and resume a whole orchestration, and individual
      tickets.
- [ ] **D5** [#38](https://github.com/aaronhall/skills/issues/38) Schedule orchestrations (overnight limits may be better). Set up
      the schedule with a weak model when Claude limits are capped: it does
      only mechanics, no important work.
- [ ] **D6** [#39](https://github.com/aaronhall/skills/issues/39) Pre-flight: check system load and warn when it's high.
- [ ] **D7** [#40](https://github.com/aaronhall/skills/issues/40) Make orchestrators resilient to network outages (probably a
      global `AGENTS.md` change, not this skill).

## E. Planning and ticket sizing

cobrowser tickets were far too big; workers often hit auto-compact (see A3).

- [x] **E1** An initial planning and breakdown phase run by a strong model.
      *(Settled by R3.)*
- [x] **E2** A ticket-sizing review as pre-flight before any worker launches.
      *(Settled by R3.)*
- [ ] **E3** [#34](https://github.com/aaronhall/skills/issues/34) Separate architecture reviews (before build, after build, or
      both?).
- [x] **E4** Worker lifecycle: replace "never a fresh worker per round" with
      a rotation rule, and make a per-round notes file standard (A4).
      *(Settled by R5.)*

## F. Model mix: use far more DeepSeek Flash 4.1

- [x] **F1** Well-researched notes on each model's capabilities, so
      orchestrators and workers know when to pick which. *(Aaron,
      2026-12-15:)* Build them from run data, like A6's analysis of what
      DeepSeek did well and badly, in a form the scoper (R3) reads when it
      assigns models. Caveat: some comparisons are thin. Opus versus Sonnet
      couldn't be judged because model and task were confounded (A7, G7).
      *(Aaron, 2026-12-17:)* A separate research session on model usage
      hints a lead reads when it decides which helper model takes which
      fix or sub-issue (`lead.md` TODO).
      **Decided (Aaron, 2026-12-17): helpers' models come out of the
      package.** The agent that spawns a helper decides its model, guided
      by those hints; `spawn_args.py` stops taking it from
      `package.roles`. Aaron named the lead and the merger.
      **Built (2026-12-17):**
  - **A mapping file, not a prompt (Aaron).** `models/models.json` maps
    each shorthand to its exact provider string, mode and allowed
    thinking levels (Ember: `xhigh` and `max` only). `spawn_args.py`
    resolves every spawn through it, packages included, and refuses an
    unknown model, a level the model doesn't allow, or a model marked
    unavailable. Models change rarely
    (v1's didn't in 2.5 months), so a file reviewed in git replaces the
    per-run resolution. v1 had no lookup for subagents either: `worker.md`
    hardcoded one DeepSeek string.
  - **Helpers.** Scouts and implementers spawn with `--model <shorthand>
    --thinking <level>`, picked by their spawner from `models/index.md`;
    any model in the file is allowed. The lead's summary comment lists
    each helper's model, with a reason for any Claude model (Aaron,
    2026-12-17: leads may pick Claude helpers).
    Spawns carry `model=` and `thinking=` labels.
  - **Aaron still picks models per run and per issue (Aaron).** Packages
    are presets for common lead and reviewer pairings. Per-issue choices
    go under `package.issues.<N>` in the setup file and win over the
    run's entries for that issue's spawns.
  - **The merge reviewer stays in the package** (Aaron, 2026-12-17): the
    merger shouldn't pick its own checker. The scoper
    picks its scouts' models. Every role the orchestrator spawns stays in
    the package.
  - `poll.py` watches the quota of every available model in
    `models.json`, since helpers may run on any of them.
  - ~~The hints doc's path.~~ **Done (2026-12-17):** the model usage
    guide is `skills/paseo-orchestration/models/`. `index.md` is the old
    `models.md` (shorthands and resolution) plus the cross-model rules and
    picking table from the profiling research (`FINDINGS.md`), and links
    to one "when to use it" file per model. A lead reads the index, picks
    candidates, and reads only their files. `spark` is removed (no route);
    `ember` is added (connected to pi 2026-12-17). Package C's first
    stage moved from `spark` to `ember`, both at `xhigh`. Ember's
    default is `xhigh`, never lower (Aaron: he'd rather it do more work
    for an extra cent than under-do it unnoticed). `scoper.md` and
    `lead.md` point at the index.
- [x] **F2** Decompose work so DeepSeek does most of the implementation and
      Opus integrates and reviews. Research software-construction methods
      that fit this. *(Settled by R3 and R4.)*
- [ ] **F3** [#31](https://github.com/aaronhall/skills/issues/31) Revisit the packages in `packages.md` (with A7 and F2).
      *(Aaron, 2026-12-15:)* Keep them, and expand and define them
      better. They were Aaron's single biggest time-saver: "Take a look at
      #50, package A @xhigh for every lane in wave 1. Go" was usually all he
      had to type. Follow-up after the baseline. Packages also own which
      models may sign off a review (v1's "PASS from a model other than the
      worker's" rule); it stays out of the prompts. Open question for it: how
      packages fit with the scoper's binding model choices (R4). One
      option: a package maps roles to models, the scoper picks a role per
      subtask, and the package says which model fills it.
- [x] **F4** *(Done, Aaron, 2026-12-18.)* Fetch public benchmark results for a list of models Aaron
      provides, as input to F1 alongside run data and Aaron's own
      experience. (Aaron, 2026-12-15.)
- [x] **F5** *(Done, Aaron, 2026-12-18.)* Try a "don't overthink" system prompt on DeepSeek roles.
      Source (Aaron, 2026-12-15):
      https://x.com/CK2084/status/2132928172266270733. A third-party
      benchmark of "DeepSeek-V4.1-Flash-1214" on 6 multi-turn agentic tasks
      (BusinessMark Light), at high reasoning effort:
  - Baseline: 99.44%, 6/6 pass, 39.6k output tokens per task (27.6k
    thinking), 282 s per task.
  - Low effort: 95.95%, 5/6 pass, 35.0k tokens, 126 s.
  - High effort plus the prompt: 99.13%, 6/6 pass, 19.8k tokens (9.8k
    thinking, −65%), 66.5 s (4.2× faster).
  - The prompt, verbatim: "Minimize thinking tokens. Reason only as much
    as necessary. Do not loop, re-evaluate correct ideas, or generate long
    theoretical discussions. Prefer action and verification over endless
    deliberation. Be concise in both thinking and final response."
  - Caveats (unverified by us): 6 tasks; the low-effort and prompt arms
    are one run each, the baseline a 3-run mean. Same model as ours: we
    run `-1214` (Aaron, 2026-12-15). Worth an A/B on our own subtasks;
    ties to F1 and the role prompts (G1).

## G. Review quality

Aaron no longer reviews code himself, so review is the last line of defense.

- [ ] **G1** (role reviews [#16](https://github.com/aaronhall/skills/issues/16)–[#25](https://github.com/aaronhall/skills/issues/25)) Rework `reviewer.md` prompting (it hasn't had a deliberate pass).
      *(Aaron, 2026-12-15:)* Widen to better prompts for every role,
      workers and reviewers first. Follow-up after the baseline.
- [ ] **G2** [#33](https://github.com/aaronhall/skills/issues/33) For important tickets, multiple reviewers, each with a different
      focus or persona. *(Aaron, 2026-12-15:)* An experiment plus research:
      do role-play reviewers (adversarial, architecture) find more than one
      generalist? Does focus really matter? Follow-up after the baseline.
- [x] **G3** Push reviewers to use subagents (with A6). *(Settled by R4:
      no reviewer subagents for now.)*
- [x] **G4** Rebase review: the new flow was never exercised (A5). Decide
      whether to fold the rebase into the next review round when one is left,
      and make the pre-merge "When" rule unambiguous. *(Settled by R8.)*
- [ ] **G5** [#22](https://github.com/aaronhall/skills/issues/22) Multiple reviewers split by lens (spec/acceptance, adversarial,
      test adequacy by mutation), not by file (A7).
- [ ] **G6** An attacker-side scout after each wave (A7: 4 P2s for $14).
      *(Aaron, 2026-12-16:)* Left out of v2 for now. The cobrowser run
      wasn't something Aaron set up. If it comes back, it needs a new name
      ("scout" now means the code-reading role).
- [ ] **G7** [#32](https://github.com/aaronhall/skills/issues/32) A real Opus-versus-Sonnet A/B: twin blind r1 reviews on the same
      head for 3–4 tickets (A7).
- [ ] **G8** [#22](https://github.com/aaronhall/skills/issues/22) Resolve the review-loop contradictions: reviewer reuse policy,
      whether nits are re-reviewed on PASS, and `Contested` (A9).
- [ ] **G9** [#22](https://github.com/aaronhall/skills/issues/22) **Reviewer review.** A longer session with a separate agent
      (Aaron, 2026-12-15). No longer blocks the rewrite (Aaron,
      2026-12-16); its decisions are applied to the rewritten role files.
      Covers:
  - Review history for a new reviewer each round (R6): disk-based, like
    an append-only log. Never proxied through the orchestrator.
  - What the orchestrator's reviewer brief should cover. A good review
    weighs the whole change, the issue's context, and the project's and
    architecture's goals, not only a list of sharp edges (A7: coverage
    followed the brief).
  - Whole change versus new range only in fix rounds (A7: new-range
    rounds never revisit round 1's misses).
  - A severity rubric (A7 §2.6). The lead's no-review nits-only round
    depends on it (R6, 2026-12-17). Two proposals from the lead
    (2026-12-17), drawn from the Opus reviewers' own reasoning in the
    cobrowser re-grading (session 05e27304): a finding is P3 only if it
    can't misbehave on a normal path (it fails closed, heals itself, needs
    someone to edit state by hand, or a downstream issue's tests would
    catch it), and briefs say `Nit`, never "P3 (nit)": cobrowser's briefs
    folded nits into P3, and only 27 of 113 P3s were true nits (G10).
  - Overlaps G1 (reviewer prompt), G5 and G8.
- [ ] **G10** Research how findings were classified (P1–P4, nits) in
      cobrowser. Does classification need better prompting? The answer
      feeds G9's severity rubric and the nit-fixing role's assignment and
      prompt (R6). The A7 research agent can sort the review files' P3s by
      category. Follow-up (Aaron, 2026-12-15). **Research done** by the A7
      agent: `docs/orch-v2-research/reports/G10.md` (not verified by the
      lead). Headlines:
  - Briefs replaced `reviewer.md`'s scheme with "P1 (blocker), P2 (should
    fix), P3 (nit)". Totals: 14 P1, 58 P2, 113 P3.
  - Only 27 of 113 P3s (24%) were true nits. 40 were real behavior bugs
    and 22 were spec gaps.
  - Grading erred low: 16 P3s should have been P2 or higher. About 17 real
    defects sat in uncounted "Notes" sections, and later rounds graded the
    same kind of issue lower than round 1.
  - Proposal: grade by consequence (P1, P2, P3, plus a new Nit tier), a
    one-line consequence on every finding, and no grading lower in later
    rounds.
  - A no-review cheap nit-fixer is safe only for the Nit tier, with tooling
    that stops it touching code. Missing tests can go to a cheap model if a
    script confirms each test fails with the fix reverted.

## H. Roles

- [x] **H1** Do we need other roles? Candidates from the items above:
      planner (E1), sizer (E2), architect (E3), integrator (F2).
      *(Aaron, 2026-12-15:)* Roles are model-agnostic, with a separate
      role-to-model mapping Aaron maintains (except helpers, whose spawner
      picks their model: F1, 2026-12-17). Roles so far: orchestrator,
      scoper (R3; covers planner and sizer), lead (the worker that owns a
      sub-issue), scout (R4), implementer (a subagent doing one subtask),
      reviewer, merger (R8; was rebaser), merge reviewer. G6's
      "attacker-side scout" needs
      a different name now that scout is taken. The rewrite (K) gives
      each role its own `.md` file. *(Settled by R3, R4 and R8.)*

## I. Feedback loop

- [x] **I1** A standing way for live orchestrators, workers, and reviewers to
      report pain points, failure modes, and complaints, in a place we can
      mine later (like the viceroy "complaint box" ticket, but built in).
      *Decided under R7:* a standing feedback-collector agent that logs to
      an issue in a private repo.

- [x] **I2** Escalation protocol that matches behavior: keep `NEEDS_HUMAN`
      for "can't continue", and bless non-blocking `DECISION:`, `CONTRACT:`,
      and `BOUNDARY:` messages (A9). *Superseded by R7:* no official
      `DECISION:` message; the lead's end-of-run summary comment covers
      divergences, and interface changes escalate.

## J. Attribution in GitHub issues and docs

- [ ] **J1** [#41](https://github.com/aaronhall/skills/issues/41) Authors always identify themselves by short Paseo session ID plus
      a short model string. Is there a human-friendly encoding that agents can
      decode back to the full session later?

## K. The rewrite

- [x] **K1** Rewrite with Opus, using A–J. First pass done 2026-12-16
      (see Status).
- [ ] **K2** (role reviews [#16](https://github.com/aaronhall/skills/issues/16)–[#25](https://github.com/aaronhall/skills/issues/25)) Concision pass. `orchestrator.md` is getting very large, and
      every line costs orchestrator context (B1).

## Housekeeping (decided 2026-12-16)

- Branch naming: Git can't create `v2/<name>` while a branch named `v2`
  exists (`v2` would be both a branch and a folder of branches). For the
  slash style, `v2` itself would need a new name first (for example
  `v2/main`).

- `docs/` is committed to this public repo (Aaron's call, after weighing
  that it names cobrowser and includes agent IDs, costs, fedora paths and
  quotes of Aaron's messages). Except
  `docs/orch-v2-research/all-agents.json`: it lists all 946 agents on
  fedora across ~24 projects, not just cobrowser, and nothing references
  it. It's left untracked; Aaron will deal with it later.
- The nine research agents (A1–A9) on fedora are kept, idle, for
  follow-up questions. IDs are in `handoff-2026-12-15.md`. A7 already did
  G10.
- The research agents' scratch files were copied from fedora's `/tmp`
  (tmpfs) to `fedora:~/orch-v2-research/scratch/` (33 MB).
- Raw transcripts don't need a snapshot: fedora's Claude Code keeps them
  for 100 years (settled by Aaron 2026-12-15).
- `fedora:~/orch-v2-research` stays for now.

## Loose ends (may already be done; verify)

- [x] **L1** Encourage subagent use
      ([session](paseo://h/srv_wp1eYAYtI-uO/agent/c6ae3682-42cd-4ae8-ad2b-a621e4c2b87a)).
      `worker.md` gained a Subagents section in `d122832`; check whether that
      session's ask goes further. Overlaps A6 and G3.
- [x] **L2** Rebase changes: the rebase worker gets landed-side context, and
      conflicted rebases get a review round on the r2 model (r1 if none)
      ([session](paseo://h/srv_3WR84xDCP0QR/agent/3f357db7-317b-441c-b2d2-360dc311ae5f)).
      Looks done in `abf8c6f`; confirm against cobrowser in A5.

L1 and L2: closed. Their remaining context is captured in R4 (scouts and
delegation), R8 (the merger and landed-side context) and G4 (Aaron,
2026-12-16).
