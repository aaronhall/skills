# DeepSeek V4.1 Flash 1214

`deepseek` (alias `dsf`) · `opencode-go/deepseek-v4.1-flash` in Pi, serving
the 1214 build (Pi 1.6.0 still labels it "1017") · released 2026-12-14 ·
written 2026-12-17, stale after about a month. Sources about 1017 or the
September build understate it.

## Verdict

Pick it for checkable, well-specified work: scouting with `file:line`
reports, leaf modules behind a committed interface, tests against a fixed API,
bulk edits, long terminal loops with a clear end state. It costs a quarter
to a tenth of Sonnet or Opus per task. Not for review, leading, knowledge
questions, prose, vague briefs, or behavior-heavy code it can't run. Its
"done" and "verified" are claims; budget for checking them.

## Good for

- **Scouting.** **ours**: DeepSeek readers did the transcript analysis for A6
  and A7 (6 and 9 readers, $0.35 and $0.52 total, at `max`). Spot-checks
  mostly held; one claim was rejected.
- **Leaf modules with a committed contract and acceptance it can run.**
  **ours**: a 1,622-line DNS forwarder, 11 compositor patches, test fakes and
  a fixture server drew zero review findings across all rounds.
- **Long terminal or agent loops.** Terminal-Bench 4.1: 61.1 vendor-run at
  `max` in the Claude Code harness; Artificial Analysis (AA) measured 53.0.
- **Parallel fan-out under a stronger lead.** 1214's main change is parallel
  tool calls with fewer tool errors than 1017 (vendor, HN). "Opus plans,
  DeepSeek subagents implement" is the common positive practitioner report.
- **Screenshots and computer use.** Image input; OSWorld 83.3 vs Opus 87.2
  (vendor, offline subset).

## Bad for / don't use for

- **Review.** Reported weak, on thin, mostly 1017-era evidence: one PR review
  took 20 min to find one relevant P1 and one irrelevant P2, where a GPT
  model found two relevant P1s in 4.5 min.
- **Behavior-heavy code it can't run.** **ours**: a "worker core" drew 8 of
  r1's 17 findings, including 2 blockers; an analyzer fix drew r2's only
  blocker; a test harness whose brief forbade running anything shipped 3
  runtime bugs.
- **Knowledge without retrieval.** AA-Omniscience accuracy 38.8%, and when it
  doesn't know it usually answers anyway (non-hallucination rate 35.8%).
  Practitioners say its tool knowledge is "stuck in 2025".
- **Hard reasoning, math, science.** THU-ResearchMath 65.7 vs Opus 81.3
  (vendor table).
- **Prose, leading, vague briefs.** "Walls of text" is the most consistent
  practitioner complaint. Reported to read hedged wording literally ("maybe"
  becomes always or never) and to need pushing to read harness docs (HN,
  partly 1017-era).

## Thinking level

Pi offers `low`, `high` and `max`. Other levels round up silently: `xhigh`
runs as `max`, `medium` as `high`, `off` as `low` (Pi 1.6.0's catalog, per
the high-run report). Never pass `xhigh` expecting less than `max`.

- `low`: small mechanical edits, greps, bulk classification. DeepSWE 80.5 vs
  83.2 at `high`, 14 vs 19 min per task (vendor chart, read by ZharfAI). F5's
  test: 5 of 6 tasks at `low`, 6 of 6 at `high`.
- `high`: default for scouts and implementers. DeepSWE is flat from `high` to
  `max` (83.2 vs 82.9). AIBenchy, 23 private tests: `high` 85.2, `max` 79.9
  (max-run report only). **ours**: the profiling research ran at both levels
  and the runs agreed on every main finding.
- `max`: long terminal or agent runs, after `high` failed. Terminal-Bench 4.1
  goes 51.3 → 61.1 for ~8 more min per task (vendor chart). AA at `max`: 208K
  output tokens and 14.9 min per task, 2.6× the median. On short reading tasks
  it costs time, not money (**ours**: ~$0.06 per reader). The max-run report
  suggests `max` for "hard one-shot reasoning" instead, without evidence.

## Cost and speed

- List $0.15 / $0.60 per 1M in / out, cache hits $0.003. Mon–Fri 01:00–04:00
  and 06:00–10:00 UTC cost 2×, also on OpenCode Go (max-run report). Run bulk
  fan-out outside those hours.
- Per task at `max` (AA index): $0.86, vs Opus $10.04 (`max`) / $3.46
  (`high`), Sonnet $10.02 (`max`) / $4.09 (`xhigh`), Ember $0.08.
  **ours**: 24 subagents cost $2.84
  total (~$0.03–0.25 each); per token about 1/55 of an Opus worker.
- Quota: OpenCode Go covers $100/month of it on Go, $200 on Go Plus (both
  reports). At our per-subagent cost, that's hundreds to thousands of
  subagent tasks a month (inferred).
- Throughput on our route: ~70–90 tok/s reported (HN, Reddit), vs 233 tok/s
  AA measured direct. A 208K-token `max` task is then ~45 min of generation
  (inferred). At `max`, wall-clock is the real cost. Go's
  `deepseek-v4.1-flash-fast` is 2× price, a different route needing Aaron's
  approval.
- Many more tool calls than Claude. breakingVibe (one test): 312 steps and
  43 min, vs Sonnet 58 / 16 min and Opus (`medium`) 69 / 20 min, for a
  slightly lower score (127.5 vs 131.5 / 129.0 of 135).

## Briefing it

1. **Says done or verified when it isn't.** **ours**: "all citations
   verified" with 34 wrong line numbers; a fixture server reported green
   with a flaky test. → "Paste the raw output of `<command>`. Don't call
   anything verified that you didn't run." For citation-heavy research,
   supply a checker script and ask for its counts.
2. **Writes outside a boundary that is only a rule.** **ours**: a scout
   edited three of its parent's files despite "write only under
   /tmp/scout46"; its cwd was the parent's worktree. → Give it its own cwd
   or worktree and list the files it may touch.
3. **Ships bugs in code it can't run.** → Name the proving command and make
   sure it can run it. For behavior-heavy code, list the behaviors to test.
4. **Invents a tool call rather than say no tool fits** (BFCL abstention 2
   of 6, on 1017). → "If you can't proceed, stop and report what blocks you.
   That is an acceptable result."
5. **Reads hedged wording literally.** → Write must / must not; no "maybe",
   "ideally", "if possible".
6. **Writes long reports.** → "At most N lines, in this format: ... Put
   anything longer in `<file>` and give the path."
7. **Overthinks.** A third-party test (F5; 6 tasks, untested by us) cut
   thinking tokens 65% and time 4.2× with all 6 passing, using: "Minimize
   thinking tokens. Reason only as much as necessary. Do not loop,
   re-evaluate correct ideas, or generate long theoretical discussions.
   Prefer action and verification over endless deliberation. Be concise in
   both thinking and final response."
8. **Lead moves the contract mid-run.** **ours**: 3 of 5 subagents needed
   amendments. → Commit the interface before spawning.
9. **Stale tool knowledge.** → Give versions and point at docs.
10. **Its own risk notes get lost.** → Ask for a "deviations and risks"
    section. **ours**: one subagent flagged a risk unprompted that review
    later confirmed.

## Checking its work

- Re-run the proving command yourself. A reported green test may be flaky.
- Check every `file:line` you'll act on. **ours**: one scout batch had 364
  exact, 46 near and 34 wrong citations (~8% wrong); another was 149 of 149.
  Accuracy varies by run, so spot-check even good ones.
- Check any claim the design hinges on against the source. **ours**: a scout
  reported "no keydown at all on the iOS soft keyboard"; WebKit source showed
  the opposite.
- Diff the files it touched against its scope.
- Leaf code that passed its own runnable acceptance drew no findings
  (**ours**): a normal review is enough. Behavior-heavy code needs a full one.

## Versus the other models

- **Ember**: same AA index (41) at about a tenth of the cost per task, and
  faster (8.8 vs 14.9 min). Pick DeepSeek for private code (on Go: 0-day
  retention through 2026-12-31, Ember 30 days), long terminal loops, or when
  you want the model we have run evidence for. Ember's knowledge accuracy is
  lower (25% vs 39%).
- **Sonnet**: AA 55 vs 41; breakingVibe as above, with a fifth of the steps.
  Sonnet wins when judgment matters that tests won't catch. When a test fully
  checks the result, DeepSeek at a fifth to a twelfth of the cost per task
  wins.
- **Opus**: Opus for open-ended work, review, knowledge (66% vs 39%) and hard
  reasoning. Use DeepSeek as Opus's scout: **ours**, 44% of Opus worker spend
  went to turns that only read, and A6 put $50–115 of $390 within DeepSeek's
  reach (inferred).

## Gaps

- No independent per-level numbers for 1214 (AA measures only `max`), no
  independent SWE-bench or METR result, and none in Pi. On the September
  build the harness moved DeepSWE by up to ~8 points, with Pi among the weaker
  harnesses (66.2 vs 74.2 for the best).
- Review quality on 1214 is unmeasured.
- Whether its code is buggier per line or it got riskier pieces (**ours**).
- OpenCode Go's zero-retention agreement for DeepSeek ends 2026-12-31. After
  that, check the terms before sending private code.

## Sources

Full reports: `docs/paseo-orchestration/v2-model-profiling-research/deepseek-at-{max,high}/deepseek-v4-1-flash.md`
in the skills repo (installs don't ship `docs/`). Ours:
`docs/orch-v2-research/reports/A6.md`; F5 in `docs/paseo-orchestration/v2-planning.md`.

- https://artificialanalysis.ai/models/deepseek-v4-1-flash (2026-12-17): index, cost, tokens, time, Omniscience.
- https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214 (2026-12-14): vendor benchmarks.
- https://zharf.ai/en/blog/deepseek-v4-1-flash-1214-weights-diff (2026-12-14): per-level chart values.
- https://breakingvibe.dev (2026-12-14): steps, time, score vs Sonnet and Opus.
- https://opencode.ai/docs/go/ (2026-12-17): allowance, retention, ZDR end date.
- https://news.ycombinator.com/item?id=50890044 (2026-12-14): OpenCode Go speed, practitioner reports.
- https://x.com/CK2084/status/2132928172266270733 (2026-12-15): the F5 prompt test.
