# Execution packages

A package is a named worker + review pipeline the human assigns to a lane (one ticket) in a wave. It replaces the default loop shape in `orchestrator.md` (**Review loop and model pins**) for that lane: stages, round caps, how the worker treats findings, and the merge gate. Everything else in the playbook applies unchanged.

- The human assigns a package per lane, or the default loop. Never pick one yourself, never carry an assignment forward from a previous wave.
- Per-lane overrides ("B, but opus at high") are allowed. Record them on the ticket in the wave state file.
- Model shorthands resolve through `models.md` at spawn time, with all four fields confirmed before each assignment's first spawn, as always. A thinking level written as a choice (`high | xhigh`) is an open question: ask the human per lane before spawning.

## Terms

- **Stage**: one reviewer model's part of the pipeline. Every stage starts with a fresh reviewer session in the worker's workspace.
- **`pass`**: the stage is one review round. The worker responds to it (fixes + `Diverged:`), and the stage is over. Nobody re-reviews those fixes inside the stage; the next stage covers them.
- **`loop`**: review → worker responds → the same reviewer session re-reviews the new range, until the stage exits or hits its cap. A PASS ends it: the fixes for its P2s get no re-review (`orchestrator.md`, **Review loop and model pins**).
- **Disposition**: how the worker treats a stage's findings.
  - **`discretion`**: the worker decides per finding: apply, modify, or decline. Every modified or declined finding goes under `Diverged:` in the `Review from <reviewer-name>` PR comment, with the reason. Nothing is waived silently.
  - **`binding`**: the worker applies every finding, blockers and P2+ alike. No `Diverged:` entries. If a finding contradicts the issue, the spec, or another Acceptance line, the worker neither applies nor declines it: it ends the turn with `NEEDS_HUMAN` quoting the finding and the conflict.

## Stage rules

- Round numbers run across the whole ticket, not per stage: r1, r2, r3, … Review files stay `<review-dir>/<issue>-r<n>.md`, titles `<N> review r<n>`. Record each round's stage in the wave state file.
- The first round of every stage covers the whole diff (base→head) and is a blind scour per `reviewer.md`, plan review included. For stage 2 onward, the brief withholds every earlier stage's verdicts and reports. Later rounds of a loop cover the new range only and reuse the stage's reviewer session.
- Every relay to the worker names the disposition: "revise per `<file>`; disposition: discretion (apply, modify, or decline each finding; record modified/declined under `Diverged:`)" or "…; disposition: binding (apply every finding; NEEDS_HUMAN on a conflict with the issue or spec)". Plus "this turn ends in hand-off or NEEDS_HUMAN", as always.
- Cross-stage dedupe works like blind-r2 dedupe: drop findings already fixed in an earlier stage; send only new findings, plus earlier fixes a later stage shows were done wrong. A finding the worker declined under discretion and a binding stage re-finds is binding now.
- **Contested findings** (discretion stages): the reviewer re-verdicts each `Diverged:` item on its next round, if there is one. If it accepts the decline, the finding is dropped. If it still disagrees, it moves the finding to a `Contested` section of its review file with its reasoning. Contested findings don't count toward `blockers`/`p2` or the verdict, and the reviewer adds `"contested":n` to its envelope. The worker's call stands.

## Exit and merge gate

- `pass` stage: exits once the worker has handed off its response to the single round, whatever the verdict.
- `loop` + `binding`: exits on PASS, once the worker has applied every P2.
- `loop` + `discretion`: exits on PASS (contested findings excluded), once the worker has responded to its P2s.
- A loop that hits its cap without exiting is an exhausted loop (`orchestrator.md`, **Human coordination**). The last round of the last stage asks for a slicing recommendation on FAIL.
- Merge gate: the last stage has exited, its reviewer model differs from the worker's, definition-of-done checks hold, and both gates are green on the head SHA, the slow one run last (`orchestrator.md`, **Before merge**). If the head came from a `conflicted` rebase, a rebase-review PASS too (`orchestrator.md`, **Rebasing**).
- Contested findings from any stage are listed for the human at merge time, with their review file paths. A contested **blocker** needs the human's explicit OK for that ticket even under blanket merge authorization.

## Packages

### A: Opus builds, Sonnet loop

| Role | Model | Thinking |
|---|---|---|
| Worker | `opus` | `high \| xhigh` (ask) |

| Stage | Kind | Reviewer | Thinking | Disposition | Cap | Rounds |
|---|---|---|---|---|---|---|
| 1 | `loop` | `sonnet` | `xhigh` | `discretion` | 4 | r1–r4 |

### B: Sonnet builds, DeepSeek pass, Opus loop

| Role | Model | Thinking |
|---|---|---|
| Worker | `sonnet` | `xhigh` |

| Stage | Kind | Reviewer | Thinking | Disposition | Cap | Rounds |
|---|---|---|---|---|---|---|
| 1 | `pass` | `deepseek` | `max` | `discretion` | 1 | r1 |
| 2 | `loop` | `opus` | `xhigh` | `binding` | 3 | r2–r4 |

### C: DeepSeek builds, Ember loop, Sonnet loop

| Role | Model | Thinking |
|---|---|---|
| Worker | `deepseek` | `max` |

| Stage | Kind | Reviewer | Thinking | Disposition | Cap | Rounds |
|---|---|---|---|---|---|---|
| 1 | `loop` | `ember` | `xhigh` | `discretion` | 2 | r1–r2 |
| 2 | `loop` | `sonnet` | `xhigh` | `binding` | 3 | r3–r5 |

Stage round ranges are the maximum; a stage that exits early shifts the next stage's numbers down (C with ember passing on r1 puts sonnet at r2–r4).

The worker's own subagent model (`worker.md`) is unchanged by a package unless the package says otherwise.
