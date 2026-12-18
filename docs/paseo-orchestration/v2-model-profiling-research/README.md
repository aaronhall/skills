# v2 model profiling research

Web research behind `FINDINGS.md` (F1 and F4 in `../v2-planning.md`), run
2026-12-17.

- `FINDINGS.md`: the draft model notes for leads, distilled from the reports.
  Superseded by `skills/paseo-orchestration/models/` (2026-12-17), which
  folds it into the shorthand index plus one file per model; kept as the
  research record.
- `BRIEF.md`: the shared brief every researcher got.
- `deepseek-at-max/` and `deepseek-at-high/`: the same five research tasks,
  one agent per model, run twice on DeepSeek V4.1 Flash 1214 (Pi, OpenCode
  Go route) at `max` and at `high` thinking. The high run's brief also told
  it not to read the max run's output.

Each report tags claims as verified, reported, or the researcher's own
inference, with a source URL and date. Only the Claude prices, default
effort levels and Anthropic's orchestrator cost result were checked by the
lead against Anthropic's docs. Treat everything else as reported.

**Max versus high** (one run per model, so a rough read): the two runs agreed
on every main finding and neither was clearly better. Wall-clock, max then
high, in minutes: Opus 20 / 16, Sonnet 16 / 11, DeepSeek 8 / 10, Spark 14 /
18, Ember 23 / 7; total 81 / 62. Token cost per agent wasn't available.
