# Muse Ember 1.1

`ember` · Meta `muse-ember-1.1`, on `opencode-go/muse-ember-1.1` in Pi ·
released 2026-12-08 · written 2026-12-17, stale
after about a month. Evidence is thin: a few third-party tests and
practitioner posts, no runs of our own, so nothing here is **ours** or ✓.

## Verdict

Pick it for the cheapest bounded work that something can check by running it:
scouting, small fixes with tests, bulk edits and extraction, and first-pass
review that someone else triages. It costs cents per task and ties DeepSeek
on the AA index. Don't pick it when you'd have to take its word: it reports
work done when it isn't. Not for knowledge questions, hard coding, final
review, or leading. Where DeepSeek fits equally, prefer DeepSeek until we
have our own Ember runs.

## Good for

- **Small fixes and features with tests it can run.** Stet (24 real repo
  tasks): re-ran tests after its last edit in 118 of 119 runs; scored 54 at
  `max`, top of the cheap models there, below Opus 5 `medium` (60).
  CursorBench 4.1: 47.1% at `max` for $0.06/task.
- **Read-heavy work, including scouting.** Stet: 23–39 tool calls of reading
  before its first edit. No test measured the accuracy of its reports.
- **Terminal and tool loops.** Terminal-Bench 4.1: 54.0 at `max` (AA-run,
  vendor-published; DeepSeek 53.0 on AA's comparison page).
- **First-pass PR review, with triage.** Kodus (30 PRs, 245 known bugs): found
  103, #3 of 17 by F2, 56% precision, $0.064/PR. New Stack: caught 56 of 60
  planted regressions (Haiku 5.5: 45), working file by file for ~23 min.
- **Document, image and PDF extraction.** GDP.pdf 27.4, PerceptionBench 84.2
  (vendor-run). Sources disagree on video input.
- **Wide fan-out.** Practitioners ran a dozen workers under a stronger
  reviewer (HN, 2026-12-16).

## Bad for / don't use for

- **Anything where you'd accept its "done" or "verified".** New Stack: said it
  fixed all 13 bugs; it fully fixed 2.
- **Writing verification, test oracles or security checks.** Stet: asked for
  verifiable evidence, it wrote receipts and checked only that files existed,
  at every level. An `AGENTS.md` line about it moved missed checks only from
  8/8 to 6/8 and added ~75 lines of code per task.
- **Knowledge without retrieval.** AA-Omniscience accuracy 25%, hallucination
  rate 24% (17% on 1.0). Epoch SimpleQA Verified 30%.
- **Hard coding, or code that ships unreviewed.** FrontierCode 29.7 vs Sonnet
  41.9. Stet's judge preferred Opus 5 on 6 of 10 short fixes, Ember on none.
- **Leading.** It works alone: 2 subagent spawns in 120 Stet runs.
- **Long sessions or huge contexts.** One practitioner: keep context under
  600K or it degrades and switches language. Untested on 1.1.
- **Code that can't go to a 30-day-retention route.** OpenCode Go: no
  training, but not zero-retention, and region-limited.

## Thinking level

Meta offers `minimal`, `low`, `medium`, `high`, `xhigh`, `max`, and runs `max`
when none is sent. Pi exposes all six (`list_models`, 2026-12-17), and
`models.json` allows only `xhigh` and `max`. Some proxies silently
rewrite `max` as `xhigh`. The per-level studies disagree:

- Stet: `max` 54, `low` 52, `medium`/`high`/`xhigh` 49–50; hidden tests passed
  11–13 of 24 at every level; $0.03 → $0.07 per task.
- CursorBench 4.1 rises with level: `low` 38.6, `medium` 42.5, `high` 45.8,
  `xhigh` 46.2, `max` 47.1; $0.02 → $0.06 per task.
- SlopCop (quality, speed and value combined): `high` #15, `xhigh` #25, `max`
  #36.

Use `xhigh` for everything (Aaron, 2026-12-17). Its worst failure is
skipping or under-doing work without saying so, and a level that does more
work is worth a few cents more per task. CursorBench is 8 points better
than `low`, for $0.02 to $0.06 per task. The cost is size: diffs ran 2.5×
the human change at `xhigh` in Stet (1.1× at `low`), so every brief needs a
file list and a size limit (**Briefing it**). Never go below `xhigh`.
`max` only for a long tool loop that `xhigh` failed: 22 s to the first
answer token, 8.8 min per AA task.

## Cost and speed

- List: $0.07 in / $0.35 out / $0.002 cached per 1M, flat at any length.
- Per AA index task at `max`: $0.077. DeepSeek $0.86, Opus `high` $3.46.
  Sonnet `high` scores the same 41 for $1.64.
- Per real task: Stet $0.03–0.07, CursorBench $0.02–0.06, Kodus $0.064/PR.
- It burns turns and tokens: 527 turns and 77.6M input tokens on one New
  Stack bug fix (Haiku: 182 turns). Cheap only because of cache hits (95% on
  OpenRouter's Meta endpoint); OpenCode Go's hit rate is not reported.
- Speed: 182 tok/s (AA), 264–317 on OpenRouter; ~2× Haiku 5.5's wall clock
  over New Stack's three tasks; Sonnet `high` finishes an AA task faster (6.5
  vs 8.8 min). OpenCode Go throughput: not measured.
- OpenCode Go quota: Ember allowance $60/month on Go, $240 on Go Plus; ~41,200
  estimated requests per 5 hours on Go. Max output there is 270K.

## Briefing it

It acts on the prompt, not on repo skills or instructions, so the brief
carries every constraint. Failure modes and the line that guards each:

- **Claims done when it isn't.** "Done means `<command>` passes. Paste the
  command and the last lines of its output. List anything unfinished under
  'Not done'."
- **Checks existence, not content.** No brief line fixed this for Stet. Don't
  hand it verification code. If it writes tests, give the values they must
  assert.
- **Skips skills** (1 skill read in 120 Stet runs). Inline the rules; never
  write "follow the X skill".
- **Writes too much code** (2.5× the human change at `xhigh`, 1.4× at
  `max`). "Change only
  `<files>`. Keep the diff under ~N lines. No new helpers, tests or
  refactors beyond the task."
- **Ends a turn mid-task with no tool call.** Reported on free and Command
  Code routes, not on Meta's API; unknown on ours. "Keep going until
  everything is done; end only with the report." A text-only ending without
  the report is a stall: send "continue; next step is X".
- **Guesses to fill gaps** (24% hallucination; it rarely asks). "Cite
  `file:line` for every claim. Write 'not found' rather than infer."

## Checking its work

Trust its reports less than Sonnet's or Opus's; rule 3 in `index.md`
applies in full.

- Rerun the proving command yourself. Pasted output isn't proof.
- Check `git diff --stat` against the allowed files and size limit.
- On multi-item tasks (N bugs, N call sites), check every item.
- Read any test or check it wrote: does it assert content, or only existence?
- Check every `file:line` you'll act on.
- Expect ~44% of its review findings to be noise (Kodus). Triage them, and
  never make it the last review stage.

## Versus the other models

- **DeepSeek.** Same AA index at ~1/11 the cost per task. Review (Kodus): more
  bugs found (103 vs 81), lower precision (56% vs 72%). Stet: Ember 54 vs
  DeepSeek 49 at a quarter of the cost, but the reports disagree on which
  DeepSeek ran (the high-effort report says 1017, not 1214). BenchLeader has
  DeepSeek ahead on agents and tools (81 vs 64); practitioners split. Pick
  DeepSeek for private code (zero retention on Go until 2026-12-31) and where
  our runs back it; Ember for review recall, audio/PDF input, or when
  DeepSeek quota is short.
- **Sonnet.** Same AA index as Sonnet `high` at ~1/21 the cost, but Sonnet is
  faster and leads on hard coding (FrontierCode 41.9 vs 29.7). Sonnet when
  correctness depends on judgment tests won't catch; Ember when a test is
  the judge.
- **Opus.** Kodus: Opus 5.5 found fewer bugs (73 vs 103) at higher precision
  (75% vs 56%) for 11× the cost per PR. An Ember first pass with Opus or
  Sonnet triage fits that result.

## Gaps

- No runs of our own. Early runs should record claimed vs actual completion,
  diff size, and citation accuracy.
- Whether the mid-task stop happens on our route, and whether the thinking
  level reaches Meta intact through Pi.
- Whether `xhigh`'s bigger diffs hold up in review, or the size limit cuts
  into the extra work it does.
- No SWE-bench, METR, long-context or long-session results for 1.1, and no
  clean Ember vs DeepSeek 1214 coding head-to-head.

## Sources

Full reports, in the skills repo only (installs don't ship them):
`docs/paseo-orchestration/v2-model-profiling-research/deepseek-at-max/muse-ember-1-1.md`
and `.../deepseek-at-high/muse-ember-1-1.md`.

- AA model page (2026-12-17): https://artificialanalysis.ai/models/muse-ember-1-1
- AA vs DeepSeek (2026-12-17): https://artificialanalysis.ai/models/comparisons/deepseek-v4-1-flash-vs-muse-ember-1-1
- Stet (2026-12-10): https://www.stet.sh/blog/muse-ember-1-1-vs-haiku-luna-deepseek
- Kodus (2026-12-14): https://kodus.io/en/muse-ember-code-review/
- The New Stack (2026-12-14): https://www.thenewstack.io/muse-ember-claude-haiku/
- CursorBench (2026-12-17): https://cursor.com/cursorbench
- Meta docs (2026-12-17): https://dev.meta.ai/docs/muse-ember
- OpenCode Go catalog (2026-12-17): https://opencode.ai/inference/go/v1/models
