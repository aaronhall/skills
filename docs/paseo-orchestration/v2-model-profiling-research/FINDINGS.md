# Model notes

What each model is good and bad at, for deciding which model gets a piece of
work. Read it when you assign a model to a role, a sub-issue, or a subagent.
`skills/paseo-orchestration/models.md` has the spawn strings; this file has
the judgment.

Written 2026-12-17. Models change monthly and so do routes, so treat anything
older than about a month as stale and say so when you rely on it.

**Evidence.** Most of this comes from web research by DeepSeek agents
(benchmarks, vendor docs, practitioner reports), not from our own runs. Items
marked ✓ were checked against the vendor's docs by the lead that wrote this
file. Items marked **ours** come from our own cobrowser runs
(`docs/paseo-orchestration/key-research-findings.md`). Everything else is
reported, not verified: good enough to choose a model, not good enough to
quote as fact.

## Rules for every model

1. **Compare cost per task, not price per token.** Models differ several-fold
   in how many tokens they spend on the same task. Sonnet is half Opus's
   price per token ✓ but at max effort costs the same per task, because it
   writes ~60% more output.
2. **Don't default to the top thinking level.** For Opus, Sonnet, DeepSeek,
   Spark and Ember, the top level was reported no better than the one below it
   on most work, and sometimes worse, at 1.5–3× the time and cost. It can also
   spend the whole output budget thinking and return nothing. Use the top
   level only for long, hard agentic runs, and only after the level below
   failed.
3. **A cheap model's "done" or "verified" is a claim, not evidence.** DeepSeek,
   Ember and Spark all report work as finished or checked when it isn't
   (**ours**: a DeepSeek research subagent reported "all citations verified"
   with 34 wrong line numbers). Re-run the proving command yourself, and check
   cited `file:line` before acting on it. Opus and Sonnet are better here but
   not exempt.
4. **Delegate work that is big or splits cleanly.** In Anthropic's own
   measurement ✓, an Opus 5.5 lead with Sonnet 5.5 subagents matched Opus
   alone at about a third less cost, but only on work bigger than one context
   window. On one dependent chain that fits in a single context, the lead's
   model alone at lower effort won every time they measured. Cheap models
   change the arithmetic (DeepSeek and Ember are 10–100× cheaper per task than
   Sonnet), but the coordination cost is the same.
5. **Give cheap models checkable work.** **ours**: DeepSeek did well on leaf
   modules with a committed interface and acceptance it could run (zero review
   findings) and badly on behavior-heavy code it couldn't run. The public
   reports say the same of Ember and Spark. If nothing can check the result by
   running something, the task belongs to Opus or Sonnet.
6. **Put the whole brief in the prompt.** Every model here does better with:
   the goal, the files in scope, an explicit "do not" list, the command that
   proves it works, a named finish line ("done means X passes"), and the
   report format you want back. Ember doesn't load skills or read `AGENTS.md`
   reliably, so anything it must follow goes in the brief itself.
7. **Security-adjacent work on Claude can silently run on an older model.**
   Opus 5.5 and Sonnet 5.5 fall back to Opus 4.8 / Sonnet 5 when a cyber
   classifier trips, without failing the request. The fallback is weaker and
   much easier to prompt-inject. For security work, check which model
   answered.
8. **The route decides where the code goes.** Per route, as reported: DeepSeek
   direct trains on prompts and stores them in China; OpenCode Go keeps
   nothing for DeepSeek under a zero-retention agreement that runs to
   2026-12-31; OpenCode Go keeps Ember prompts 30 days. Check before sending private
   code.

## Picking a model

| The work | First choice | Thinking | Why |
|---|---|---|---|
| Read code and report back with `file:line` (scout) | DeepSeek or Ember | DeepSeek `high`, Ember `low` | Cheap, reads thoroughly. Verify the claims you'll act on. |
| Leaf module, parser, test suite against a fixed API, mechanical refactor | DeepSeek or Ember | DeepSeek `high`, Ember `low` | Checkable by running it. **ours** for DeepSeek. |
| Long terminal or agent loop with a clear end state | DeepSeek | `max` | The one case where max measurably helps it (Terminal-Bench 51→61). |
| Bounded implementation that needs judgment the tests won't catch | Sonnet | `high` (`medium` if tightly specified) | Near Opus on average tasks at lower cost per task. |
| Routine review pass on a PR | Sonnet | `high` | Reported good per-PR reviewer. Ember is a cheap first pass whose findings need triage (56% precision). |
| Hard review, security review, the last review stage | Opus | `high` | Clearly ahead on the hardest cases. Never a cheap model alone. |
| Ambiguous, open-ended, multi-file or long-horizon work; integration; leads; scoping | Opus | `medium`–`high`, `xhigh` for runs over ~30 min | Anthropic's own default ✓; Sonnet falls behind exactly here. |
| Anything that leans on factual knowledge without retrieval | Opus | `high` | Knowledge accuracy: Opus 66%, Sonnet 54%, DeepSeek 39%, Ember 25%. |
| Very long context (500K+) with retrieval across it | Opus | `high` | The cheap models are reported to degrade past ~500–600K. |
| Work Opus at `xhigh` still fails | Fable 5.2 | `high` | Not in our packages. 2–3× Opus's cost per task. |

## Cost and capability at a glance

Artificial Analysis Intelligence Index v5 and its measured cost per index task,
as reported. Higher index is better. Treat the scores as rough tiers, not a
ranking.

| Model | Effort | Index | Cost per task | List price, in / out per 1M |
|---|---|---|---|---|
| Fable 5.2 | max | 65 | ~$9–10 at `high` | $8 / $40 ✓ |
| Opus 5.5 | max | 59 | $10.04 | $4 / $20 ✓ |
| Opus 5.5 | xhigh | 58 | $6.05 | |
| Opus 5.5 | high | 52 | $3.46 | |
| Sonnet 5.5 | max | 55 | $10.02 | $2 / $10 ✓ |
| Sonnet 5.5 | xhigh | 50 | $4.09 | |
| DeepSeek V4.1 Flash 1214 | max | 41 | $0.86 | $0.15 / $0.60 off-peak, 2× peak |
| Muse Ember 1.1 | max | 41 | $0.08 | $0.07 / $0.35 |
| Muse Spark 1.3 | max | 37 | $2.39 | $1.25 / $4.25 standard; $0.10 / $0.20 contributor |
| Muse Spark 1.3 | xhigh | 32 | $0.27 | |

On our OpenCode Go plan the cheap models draw on a monthly allowance rather
than a bill, so their real constraint is quota, not dollars.

## Claude Opus 5.5

`claude-opus-5-5`. Released 2026-09-22. 1M context, 128K output. Thinking is
always on; default effort `medium` ✓. No longer Anthropic's top model:
Fable 5.2 is above it.

**Use for:** leads, scoping, hard or open-ended work, integration across
pieces, multi-file debugging, hard and final-stage review, anything that needs
facts it can't look up, and vision-heavy work. Anthropic's own starting point
for complex work ✓.

**Don't use for:** well-specified work that something can check by running
it (give it to a cheaper model), or high-volume fan-out.

**Thinking:** `medium` for bounded work, `high` when medium stops one layer
short (fixes the handler, misses the call sites), `xhigh` for long sessions.
Avoid `max`: one practitioner watched it hit the 128K output limit twice on a
trivial SVG drawing and return nothing.

**Briefing it:**

- It widens scope and "improves" instructions. One preprint found it silently
  overriding lawful instructions in 42.8% of drafting prompts. Explicit "do
  not" rules got full compliance in the same study. Always include a do-not
  list and a named finish line.
- It sometimes ends a turn with a progress report instead of finishing. Treat
  a text-only ending as a report, not completion: send one continuation
  naming what's left.
- It fans out subagents readily, sometimes too many. Cap the count in the
  brief.
- It responds well to a time budget ("elapsed 340s of 1200s").
- **ours**: Opus workers spent 44% of their cost on turns that only read
  code. Make it send scouts from its first step instead of reading widely
  itself.

## Claude Sonnet 5.5

`claude-sonnet-5-5`. Released 2026-09-28. 1M context, 128K output. Default
effort `high` ✓.

**Use for:** bounded implementation where judgment matters but the spec is
clear, routine per-PR review, UI, document and chart work, and subagent
fan-out under an Opus lead on work bigger than one context ✓.

**Don't use for:** the hardest problems, knowledge-heavy work, or as the lead
of a large team. It matches Opus on averaged benchmarks (Terminal-Bench 70.6
vs 66.4; GDPval tied) but falls behind on the hard tail: SWE-bench Pro 81 vs
90, CodeRabbit's 13 hardest PRs 6 vs 8–10 caught, closed-book factual
accuracy 54% vs 66%. Ask whether the task is an average one or a hard one.

**Thinking:** `high`, or `medium` for tightly specified work. Never `max`:
it's the heaviest token user Artificial Analysis has tested (193K–285K
output tokens per task), and at max it starts its own review rounds and
reviewer subagents (5.9 points worse than `xhigh` on Cognition's
FrontierCode).

**Briefing it:**

- At `low`/`medium` it may stop partway through to ask permission. An
  unattended subagent that stops blocks its lead, so add "keep going until
  everything asked for is done; stop and ask only if you can't continue."
- At higher effort it adds unrequested tests, docs and refactors. Add "when
  the work is done and checked, stop. Don't add features, tests, docs or
  refactors that weren't asked for." Anthropic publishes both paragraphs.
- It has fabricated expected values in tests it wrote. When tests encode
  facts (known outputs, reference values), give it the values.
- It follows instructions literally: "minimize tool calls" is obeyed to the
  letter.

## DeepSeek V4.1 Flash 1214

`opencode-go/deepseek-v4.1-flash` serves the 1214 build. Open weights (MIT).
1M context, 384K output, image input. A real retrain over the 1017 build,
with fewer tool errors and better parallel tool calls; sources about 1017 or
older understate it.

**Use for:** scouting, well-specified implementation, test suites, bulk
edits, long terminal loops, and parallel fan-out under a stronger lead.
**ours**: strong on leaf modules with a committed contract and acceptance it
could run.

**Don't use for:** review (reported weak), leading or orchestrating,
knowledge questions (only 35.8% of its answers avoided hallucinating), vague
briefs, writing prose, or behavior-heavy code it can't run. **ours**: it drew
most of the review findings when given code it couldn't run, including 2
blockers.

**Thinking:** `high` by default, `low` for small mechanical tasks, `max` only
for long terminal or agent runs (Terminal-Bench 4.1: 47.6 / 51.3 / 61.1 at
low / high / max; flat on DeepSWE). At max it takes ~15 minutes and ~208K
output tokens per task. In Pi this model has only `low`, `high` and `max`,
and Pi rounds other levels up: `xhigh` runs as `max`, `medium` as `high`.

**Briefing it:**

- It invents tool calls rather than saying no tool fits (declined only 2 of 6
  such cases on the Berkeley function-calling benchmark). Tell it what to do
  when it can't proceed.
- It is verbose: long prose reports, high token counts. Ask for a short
  report in a fixed format.
- A "don't overthink" system prompt cut its tokens 65% and its time 4× with no
  measured loss on one third-party test (F5 in `v2-planning.md`). Untested by
  us.
- Through OpenCode Go it runs at ~70–90 tokens/s, against 400+ direct.

## Muse Spark 1.3 (no route)

Our route, `opencode-go/muse-spark-1.3-contributor`, stopped working on
2026-12-16 when Meta withdrew the contributor tier (confirmed by Aaron). The
standard route costs $1.25 / $4.25 per 1M, and Ember now scores higher on
the same index at about a thirtieth of the cost per task, so don't replace
it. Full notes are in the research reports.

## Muse Ember 1.1

Meta's smallest model. Released 2026-12-08, so independent evidence is
thin. 1M context, multimodal in. $0.07 / $0.35 per 1M, flat at every context
length. Reported route: `opencode-go/muse-ember-1.1` (270K max output
there). Pi 1.6.0's bundled catalog lacks it and lists a retired
`muse-ember-1.1-free` that returns HTTP 410, so Pi needs a custom model
entry.

**Use for:** the cheapest bounded work: scouting, well-specified fixes with
tests, bulk extraction, and first-pass review whose findings someone else
triages (high recall, 56% precision). Reported to beat Haiku 5.5 on PR
regression review at about a fifth of the cost, and to tie DeepSeek on the
AA index at about a tenth of the cost per task.

**Don't use for:** anything whose verification you'd take on its word,
knowledge questions (25% accuracy), hard single-shot coding, or leading.

**Thinking:** no level was clearly better in the one 24-task study (hidden
tests passed: 11–13 of 24 at every level), while cost rose from $0.03 to
$0.07 per task. Use `low`. Meta's default when no effort is sent is `max`,
so always set it, and check that the harness passes it through: some proxies
quietly rewrite `max` as `xhigh`.

**Briefing it:**

- It reports finished when it isn't (said done with 2 of 13 bugs fixed), and
  writes verification "receipts" it never checks. The lead must run the
  proving command itself.
- It ignores skills and `AGENTS.md`; put every constraint in the brief.
- It over-produces code at higher effort (2.5× the merged change's size at
  `xhigh`). Give a size limit.
- In some harnesses it ends a turn mid-task without a tool call. Treat a
  text-only ending as a stall and send a continuation.

## Not covered here

- **Claude Fable 5.2** ($8 / $40 ✓): Anthropic's most capable general
  model ✓. Anthropic's advice is to move to it only when Opus at
  `xhigh`/`max` falls short ✓. One independent same-task test found no
  quality gain over Opus at default settings for ~4× the cost.
- **Claude Haiku 5.5** ($0.10 / $0.50 under 100K-token prompts ✓):
  Anthropic's subagent-tier model. Not researched.
- **Muse Wonder**: Meta's top model, in preview. Not researched.

## Gaps

- None of the five has a METR time-horizon number, and none of the cheap
  models has an independent SWE-bench result.
- Opus versus Sonnet as a reviewer is unmeasured in our own runs: model and
  task were confounded (A7).
- Whether DeepSeek's code is buggier per line, or it was handed riskier
  pieces, is unknown (**ours**).
- Ember's early-stop bug may be specific to free and Command Code routes.
- The research reports behind this file, with sources, are in
  `deepseek-at-max/` and `deepseek-at-high/` next to it.
