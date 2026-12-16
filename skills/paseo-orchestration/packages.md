# Packages

A package maps roles to models and sets the shape of the review loop. Role
files never name a model; packages do. Aaron assigns one per wave, for
example "package A @xhigh for every lane in wave 1".

- At the start of a run, the orchestrator resolves every role in the
  package through `models.md`, confirms the table with Aaron once, and
  records it under `package` in the setup file. Every spawn uses those
  values.
- A thinking level written as a choice (`high | xhigh`) is a question for
  Aaron at that point.
- Overrides ("A, but the lead at high") change the resolved table. TODO
  (Aaron, F3): per-lane overrides.
- Never carry a package forward to a new wave without Aaron saying so.

## The review loop

- A **stage** is one reviewer model's part of the loop. Every round is a
  new reviewer session.
- A `pass` stage is one round. The next lead responds to it, and the next
  stage covers those fixes.
- A `loop` stage runs rounds until a PASS or the stage's cap. A stage at
  its cap without a PASS is an exhausted loop (`roles/orchestrator.md`).
- Rounds are numbered across the whole lane (r1, r2, …), not per stage.
- Each stage sets a **disposition**, how the lead treats its findings
  (defined in `roles/lead.md`). Use `discretion` when the reviewer is
  weaker than the lead: its job is to catch what the lead missed, and a
  frontier lead is never bound by a weaker model's design calls. Use
  `binding` when the reviewer is at least as strong. Nits go to the
  nit-fixer either way.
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
| Scout | `deepseek` | `max` |
| Implementer | `deepseek` | `max` |
| Nit-fixer | `deepseek` | `max` |
| Merger | the package's lead model | the lead's |
| Merge reviewer | the package's last-stage reviewer model | that stage's |
| Feedback collector | `deepseek` | `max` |

## Packages

TODO (Aaron, F3): expand and define these better. Only A ran in cobrowser.

### A: Opus leads, Sonnet loop

Lead: `opus`, `high | xhigh` (ask).

| Stage | Kind | Reviewer | Thinking | Disposition | Cap | Rounds |
|---|---|---|---|---|---|---|
| 1 | `loop` | `sonnet` | `xhigh` | `discretion` | 4 | r1–r4 |

### B: Sonnet leads, DeepSeek pass, Opus loop

Lead: `sonnet`, `xhigh`.

| Stage | Kind | Reviewer | Thinking | Disposition | Cap | Rounds |
|---|---|---|---|---|---|---|
| 1 | `pass` | `deepseek` | `max` | `discretion` | 1 | r1 |
| 2 | `loop` | `opus` | `xhigh` | `binding` | 3 | r2–r4 |

### C: DeepSeek leads, Spark loop, Sonnet loop

Lead: `deepseek`, `max`.

| Stage | Kind | Reviewer | Thinking | Disposition | Cap | Rounds |
|---|---|---|---|---|---|---|
| 1 | `loop` | `spark` | `xhigh` | `discretion` | 2 | r1–r2 |
| 2 | `loop` | `sonnet` | `xhigh` | `binding` | 3 | r3–r5 |

Round ranges are maximums. A stage that exits early shifts the next
stage's numbers down: C with Spark passing on r1 puts Sonnet at r2–r4.
