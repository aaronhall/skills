# Claude Sonnet 5.5

`sonnet` · `claude-sonnet-5-5` · released 2026-09-28 · written 2026-12-17,
stale after about a month. 1M context, 128K output, text and image in.
✓ = checked against vendor docs; **ours** = our cobrowser runs; the rest is
reported.

## Verdict

Pick Sonnet for bounded work with a clear spec that still needs judgment the
tests won't catch: implementation and fixes, routine per-PR review, UI, docs
and charts, and workers under an Opus lead on work bigger than one context ✓.
Run it at `high`. Don't pick it for the hard tail (hardest code, hard or final
review), open-ended or long-horizon work, recall of facts, or leading. If a
runnable check proves the result, DeepSeek or Ember do it far cheaper. If the
task is hard and fits one context, Opus at `low`/`medium` may cost the same.

## Good for

- **Bounded implementation with explicit acceptance.** Anthropic's SWE-bench
  Pro subset: Sonnet `high` 87.6% at $0.11 per solved task, Opus `low` 87.4%
  at $0.12. Zenn (22 Claude Code tasks): once specs were fixed, Haiku, Sonnet
  and Opus implemented equally well.
- **Routine per-PR review.** CodeRabbit: "first Sonnet we would put on the
  list" for the every-PR pass, $0.46 per review. **ours**: 24 code-review
  rounds at `xhigh`, 1 false positive in 148 findings, $2.08 per round (A7).
- **UI, web, slides, documents, charts.** WebDev Arena #5 at $3.08/task vs
  Opus #2 at $8.95. Chartography with a crop tool 90.2% vs Opus 89.0%
  (vendor); for dense charts, tools help more than effort.
- **Tool-heavy loops with a clear end state.** AA at `max`: Terminal-Bench 4.1
  65.2% vs Opus 59.1%, AutomationBench 71.8% vs 69.5%.
- **Workers under an Opus lead** ✓. Anthropic's defect search: Opus lead with
  Sonnet subagents F1 0.831 for $139, Opus alone 0.827–0.850 for $200–236.
- **Reading untrusted content.** Coding prompt-injection success 3.0% vs Opus
  54.6% (vendor; most of Sonnet's came from fallback-served traffic).

## Bad for / don't use for

- **Hard tail of coding.** SWE-bench Pro 81.3 vs Opus 89.9; ProgramBench 79.7
  vs 91.2 (vendor). Requesty's hardest tier 70.0% vs Opus 86.7%.
- **Hard or final review.** CodeRabbit's 13 hardest PRs: 6 caught vs Opus 8
  (standard) or 10 (max); precision 41% vs 67%.
- **Knowledge without retrieval.** Closed-book accuracy 54% vs Opus 66% (AA).
  Anthropic: it answers from training data instead of searching when facts
  have changed.
- **Open-ended, ambiguous, long-horizon work, or leading.** Anthropic: Opus
  "remains clearly stronger at complex, open-ended work requiring sustained
  judgment." Orelup's hard task: Opus won at 4 of 5 effort levels. One HN
  user saw Sonnet as orchestrator spawn 250 subagents and run 5 hours.
- **Security-adjacent work.** A cyber-classifier hit silently re-runs on
  Sonnet 5 (a Claude Code subagent ran 83 replies on Sonnet 5 unnoticed).
  Biology-flagged work refuses outright.

## Thinking level

Paseo `thinkingOptionId`: `low`, `medium`, `high`, `xhigh`, `max`. The `claude`
harness defaults Sonnet to `medium` (the API default is `high` ✓), so always
pass it.

- **`high`**: default for delegated work. Anthropic's internal agentic coding
  benchmark: 77.8% at $0.33/attempt, ~9 points under Opus's default for two
  fifths of the cost.
- **`medium`**: only tightly specified work with a runnable check. Same
  benchmark: 62.7% at $0.16, 15 points under `high`. CursorBench: 39.2 /
  47.8 / 53.1 / 55.5 at `medium` / `high` / `xhigh` / `max`.
- **`low`**: not for agentic work. It stops early, asks questions it could
  answer, and reports done without running a check (Anthropic docs).
- **`xhigh`**: long runs where `high` fell short. On AA, Sonnet `xhigh` scores
  50 at $4.09/task, Opus `high` 52 at $3.46: consider Opus `high` instead.
- **`max`**: never. FrontierCode 46.2 at `max` vs 52.1 at `xhigh` (it ran
  review skills across subagents, timed out, edited out of scope). Zenn: full
  marks 74% at `max` vs 87% at `xhigh`, at 2.5–2.9× the time.

## Cost and speed

- $2 / $10 per 1M ✓, half of Opus ✓. Cache reads $0.10 vs Opus $0.20 since
  2026-10-07; older cost comparisons used $0.20 and overstate Sonnet's cost.
- AA cost per task, Sonnet / Opus: `low` $0.51 / $0.98, `medium` $0.78 /
  $2.45, `high` $1.64 / $3.46, `xhigh` $4.09 / $6.05, `max` $10.02 / $10.04.
  Opus scores higher at every level, so compare at equal quality.
- Output tokens per AA task: 58K at `high`, 122K at `xhigh`, 285K at `max`
  (Opus `max` 173K), the most AA has measured.
- ~140–150 tok/s vs Opus ~110. Minutes per AA task: 6.5 at `high` (Opus 9.0);
  32.6 at `max` (Opus 25.7).
- **ours**: ~$0.35 per 1M tokens blended for Sonnet reviewers, Opus 1.28×
  that (A6, A7). Claude subscription quota on our route: not researched.

## Briefing it

Anthropic's Sonnet 5.5 prompting guide publishes the first three fixes; paste
them.

- **Stops partway to ask (`low`/`medium`).** "Keep going until everything
  asked for is done; stop and ask only if you can't continue."
- **Adds unrequested tests, docs, files, related fixes** (more at higher
  effort). "When the work is done and checked, stop and report. Don't add
  features, tests, files, docs or refactors that weren't asked for."
- **Starts its own review rounds and reviewer subagents (`xhigh`/`max`).**
  "Don't start extra rounds of review or hardening, and don't launch reviewer
  subagents unless asked." Cut cost a third at `max`, same quality.
- **Reports done without a real check (`low`).** Name the proving command and
  require its output in the report.
- **Fills unknown values from memory**: two invented perft values in its own
  chess test suite (Wiegold). Give reference values, or say where to look.
- **Literal reading.** "Minimize tool calls" is obeyed to the letter.
- **Gives up on a blocked tool.** Zenn: `pdftotext` was disallowed, it assumed
  Python libraries were too, and finished in 47 s without reading the input.
  Say what tools it has and what to do if one fails.
- **Ends a turn after starting a background job** (Orelup). Name the artifact
  that must exist when it's done.
- **ours**: Sonnet code reviewers averaged 278K peak context; 4 of 6 large
  ones hit auto-compact at ~366K. Tell it to filter command output.

## Checking its work

- Re-run the proving command. Its "done" beats the cheap models' but is still
  a claim.
- Check test expected values, commit hashes and API details it cites: one
  long Claude Code session reported an unverified hash as fact.
- Review findings: **ours** were accurate (backed by probes and mutation
  tests); misses sat where the brief didn't point, so check what it didn't
  look at. On hard PRs its misses were often plausible findings on the right
  file (CodeRabbit), harder to triage than noise.
- Check the diff for unrequested additions. On security-adjacent work,
  confirm which model answered.

## Versus the other models

- **vs Opus.** Close on average tasks at `max` (GDPval 1844 vs 1846,
  CursorBench 55.5 vs 57.8; vendor); behind on the hard tail. The vendor
  Terminal-Bench 4.0 lead (70.6 vs 66.4) is confounded: a fallback model
  answered 10% of Opus trials, and the public TB 4.1 board has Opus ahead,
  65.8 vs 63.9. On a task that fits one context, Opus `low` matched Sonnet
  `high` in score and cost; Sonnet's edge is large, parallel or repeated work.
- **vs DeepSeek.** Requesty: tied at 87.6% solved, DeepSeek $0.13 vs $0.59 per
  solved task and better on the hardest tier (83.3% vs 70.0%); one run each,
  method questioned on HN. Practitioners there find Sonnet clearly ahead in
  real use; one says DeepSeek loops on larger codebases. DeepSeek when a
  runnable check proves the result; Sonnet when it doesn't.
- **vs Ember.** AA index: Sonnet `high` 41 equals Ember `max` 41 at ~20× the
  cost per task. Ember is a first-pass reviewer needing triage (56%
  precision); Sonnet for the pass whose findings get acted on.

## Gaps

- Opus vs Sonnet reviewing the same code: unmeasured by us (A7 proposes a
  blind A/B). Whether `high` is enough for our reviewers: we ran `xhigh`.
- No METR time horizon; no independent long-horizon head-to-head with Opus.
- AA says Sonnet hallucinates less often than Opus when it doesn't know (47%
  vs 59%); the system card says more. Both agree its accuracy is lower.

## Sources

Full reports: `docs/paseo-orchestration/v2-model-profiling-research/deepseek-at-max/sonnet-5-5.md`
and `.../deepseek-at-high/sonnet-5-5.md` in the skills repo (installs don't
ship `docs/`). Key URLs:

- https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-5 (accessed 2026-12-17): failure modes, fix paragraphs.
- https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence (accessed 2026-12-17): cost per solved task, effort deltas, subagents.
- https://artificialanalysis.ai/models/comparisons/claude-sonnet-5-5-vs-claude-opus-5-5 (accessed 2026-12-17): index, cost and time per task by level.
- https://www.coderabbit.ai/blog/sonnet-5-5-model-review (2026-09-28): review catches, precision, cost.
- https://www.requesty.ai/blog/deepseek-v4-1-flash-1214-coding-benchmark (2026-12-16): Sonnet, Opus, DeepSeek per solved task.
- https://thomas-wiegold.com/blog/claude-sonnet-5-5-review/ (2026-09-30): invented test values.
- https://zenn.dev/okzaq/articles/claude-code-model-effort-bench?locale=en (2026-11-03): `xhigh` vs `max`, blocked-tool give-up.
