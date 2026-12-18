# Packages

A package is a preset: a common pairing of lead and reviewer models, plus
the shape of the review loop. Role files never name a model; packages and
Aaron do. Aaron picks models per run and per issue, usually by naming a
package, for example "package A @xhigh for every lane in wave 1".

- At the start of a run, the orchestrator writes the package's models
  into the setup file as shorthands (`setup-schema.md`) and confirms the
  table with Aaron once. `spawn_args.py` resolves each shorthand through
  `models/models.json`.
- A thinking level written as a choice (`high | xhigh`) is a question for
  Aaron at that point.
- Changes for the run ("A, but the lead at high") change the run's table.
  Changes for one issue ("#50 on B", "Sonnet leads #50") go under
  `package.issues.<N>`; an issue's own `stages` replace the run's.
- Scouts and implementers aren't in packages: the agent that spawns them
  picks each one's model (`models/index.md`).
- Never carry a package forward to a new wave without Aaron saying so.

## The review loop

- A **stage** is one reviewer model's part of the loop. It runs rounds
  until a PASS or its cap, then the lane moves to the next stage. Every
  round is a new reviewer session.
- After each round, a new lead responds to whatever it left open, and the
  next round reviews the result. A PASS with nothing open goes straight to
  the next stage. Nits left by the last stage's PASS get a lead round with
  no review after it.
- A stage at its cap without a PASS just ends, except the last: that
  exhausts the lane (`roles/orchestrator.md`).
- Rounds are numbered across the whole lane (r1, r2, …), not per stage.
- Each stage sets a **disposition**, how the lead treats its findings
  (defined in `roles/lead.md`). Use `discretion` when the reviewer is
  weaker than the lead: its job is to catch what the lead missed, and a
  frontier lead is never bound by a weaker model's design calls. Use
  `binding` when the reviewer is at least as strong. The lead fixes Nits
  either way.
- TODO (Aaron, G9): what a later reviewer does with a finding the lead
  declined. v1's `Contested` section handled this; it was used once and is
  cut (R9).
- Sign-off: a lane is done only after a PASS on its last stage, and the
  last stage's reviewer is always a different model from the lead.
- TODO (Aaron, G9): whether the first round of each stage is blind (v1
  withheld earlier verdicts from it).

## Defaults for every package

Unless a package says otherwise. TODO (Aaron, F3): these are the lead's
best guesses.

| Role | Model | Thinking |
|---|---|---|
| Scoper | `opus` | `xhigh` |
| Merger | the package's lead model | the lead's |
| Merge reviewer | the package's last-stage reviewer model | that stage's |
| Feedback collector | `deepseek` | `high` |

## Packages

TODO (Aaron, F3): expand and define these better. Only A ran in cobrowser.

B and C overrule the model guide on purpose: they put DeepSeek where
`models/deepseek.md` says not to, as B's first reviewer and as C's lead
(and so C's merger). The guide's case there rests on thin, mostly older
evidence; these packages test it cheaply, with a stronger `binding`
stage after DeepSeek's work in both.

### A: Opus leads, Sonnet reviews

Lead: `opus`, `high`.

| Stage | Reviewer | Thinking | Disposition | Cap | Rounds |
|---|---|---|---|---|---|
| 1 | `sonnet` | `high` | `discretion` | 4 | r1–r4 |

### B: Sonnet leads, DeepSeek then Opus review

Lead: `sonnet`, `xhigh`.

| Stage | Reviewer | Thinking | Disposition | Cap | Rounds |
|---|---|---|---|---|---|
| 1 | `deepseek` | `high` | `discretion` | 1 | r1 |
| 2 | `opus` | `xhigh` | `binding` | 3 | r2–r4 |

### C: DeepSeek leads, Ember then Sonnet review

Lead: `deepseek`, `high`.

| Stage | Reviewer | Thinking | Disposition | Cap | Rounds |
|---|---|---|---|---|---|
| 1 | `ember` | `xhigh` | `discretion` | 2 | r1–r2 |
| 2 | `sonnet` | `xhigh` | `binding` | 3 | r3–r5 |

Round ranges are maximums. A stage that exits early shifts the next
stage's numbers down: C with Ember passing on r1 puts Sonnet at r2–r4.
