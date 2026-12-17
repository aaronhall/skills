# Claude Sonnet 5.5 — model profile for subagent selection

Researched 2026-12-17. Model covered: Anthropic `claude-sonnet-5-5` (Claude Sonnet 5.5, released 2026-09-28).

Evidence tags used throughout:

- **[V]** verified — official model docs, system card, pricing page, or a first-party measurement.
- **[Vb]** vendor-reported benchmark — Anthropic's own numbers; official, but not independently reproduced.
- **[R]** reported — independent benchmark board, credible practitioner test, GitHub issue, or reported result. Not verified by me.
- **[I]** inference / my analysis — not a finding.

## 1. Summary

**Pick Sonnet 5.5 when the work is well-scoped, checkable, and cost- or latency-sensitive.** It is Anthropic's best speed/intelligence Sonnet: roughly Opus-5.5-class on many agentic coding, terminal, tool-use, web-design, and chart/vision tasks at half the list price, and it beat Sonnet 5 by a huge margin on Terminal-Bench and CursorBench [S1][S5][S9][S15][S24][S40]. It works well as the implementation worker under an Opus/Fable orchestrator once acceptance criteria are explicit [S10][S26][S30][S46].

**Do not make it the lead's brain for hard work.** Anthropic itself says Opus 5.5 "remains clearly stronger at complex, open-ended work requiring sustained judgment" [S1], and the system card says Sonnet 5.5 is "broadly less capable than Opus 5.5 across domains" [S5]. The gaps are largest on factual knowledge, deep reasoning, hardest code, and hard code review: SimpleQA Verified 46.5% vs Opus 72.2%; AA-Omniscience 30 vs 48; HLE-Diamond 53.3% vs 67.9%; CodeRabbit Signal review 6/13 vs Opus 8/13 (standard) and 10/13 (max) [S16][S24][S42]. At max effort Opus costs about the same **per task** on AA's index ($10.04 vs $10.02) and is faster per task; practitioners disagree on whether Sonnet is cheaper per completed task overall, and the answer depends on effort, task shape, and cache pricing [S15][S16][S26][S27].

**Practical default:** API/Claude Code `high` (or `medium` for tightly specified agentic tasks), never `max` by default. More effort is not a monotonic quality dial here: `max` scored lower than `xhigh` on FrontierCode and on a 23-task practitioner suite, while costing 2–3× more time and 2–3× more money; on some tasks it starts extra self-review/subagent loops [S4][S5][S8][S15][S28][S26].

**Outside Claude:** If you only need roughly Sonnet-high capability and want the cheapest tokens, DeepSeek V4.1 Flash 1214 and Muse Ember 1.1 are far cheaper on AA's index. DeepSeek 1214 also tied Sonnet 5.5 at 87.6% on Requesty's 129-task coding benchmark for $0.13 vs $0.59 per solved task; on that benchmark DeepSeek solved more xhard tasks (83.3% vs 70.0%), while Sonnet was clearly stronger on knowledge/reasoning and terminal benchmarks [S43][S19][S18]. If "best code quality per dollar inside Claude" is the goal, Sonnet 5.5 at high/medium is usually the right worker; if the answer itself needs judgment or current facts, use Opus 5.5.

### Decision snapshot

| If the task is… | Use Sonnet 5.5? | Suggested setting / guardrail |
|---|---|---|
| Well-scoped bug fix, small feature, test-backed change, migration with an explicit spec | **Yes, strong default** | API `high`; `medium` if tightly specified; state verification command in the brief [S4][S8][S28] |
| Routine PR review pass | **Yes** | CodeRabbit's tests put it clearly above Sonnet 5, still below Opus on hard cases [S24] |
| UI / web page / slide / document / spreadsheet / chart-heavy work | **Yes, strong** | WebDev Arena #5 at ~1/3 Opus's per-task cost; give crop/zoom/code tools for dense charts or technical drawings [S40][S4] |
| Multi-hour autonomous refactor, architecture, ambiguous product decisions, hard review | **No — prefer Opus 5.5** | Use Opus/Fable as lead; optionally Sonnet as implementer under it [S1][S5][S24][S42] |
| Deep research, factual QA, current-events knowledge, hard science/math | **No — prefer Opus 5.5** | Biggest measured knowledge gaps [S16][S42] |
| Unattended agent loop where fabricated files/tests matter | **Use only with enforced checks** | Sonnet 5.5 invented test expected values in one reported test [S25]; low effort can skip verification [S4] |
| Code touching cyber/security research, biology, or LLM training internals | **Caution** | Safety classifiers can fall back to Sonnet 5 or refuse; subagent fallbacks can be silent [S3][S13][S14][S32] |
| High-volume simple extraction where Sonnet-grade quality is overkill | **Probably not** | DeepSeek V4.1 Flash 1214 / Muse Ember 1.1 are much cheaper [S18][S19][S43] |

## 2. Identity and specs

All of the following is [V] from Anthropic docs and the system card unless marked otherwise.

- **Vendor / family:** Anthropic. Announced 2026-09-28 as "the second model in the Claude 5.5 family" (Opus 5.5 launched 2026-09-22; Haiku 5.5 followed on 2026-10-07) [S1][S11].
- **Model ID:** `claude-sonnet-5-5` (Claude API). Dateless IDs for the 4.6 generation and later are pinned snapshots: Anthropic states it does not update weights/configuration of an existing ID [S12]. No separate dated snapshot ID or version string was found.
- **Platform IDs:** Amazon Bedrock `anthropic.claude-sonnet-5-5` (and `global.anthropic.claude-sonnet-5-5` on `bedrock-runtime`), Google Cloud, Microsoft Foundry, Claude Platform on AWS: `claude-sonnet-5-5` [S2].
- **Release / lifecycle:** Released 2026-09-28; status active; retirement "not sooner than September 28, 2027". Available with zero data retention [S2][S1].
- **Context window / output:** 1,000,000 tokens context; 128,000 max synchronous output; up to 300,000 output tokens on the Message Batches API with the `output-300k-2026-03-24` beta header [S2][S6].
- **Tokenizer:** same tokenizer as Sonnet 5. Anthropic notes Claude 4.7-and-later tokenizers produce ~30% more tokens for the same text than older models, so per-token comparisons to older/non-Claude models can mislead; compare cost per task [S7][S2].
- **Modalities:** text and images in; text out. Vision, PDF support, Files API, server/client tools all supported [S2][S3].
- **Knowledge / training cutoffs:** reliable knowledge cutoff June 2026; training data cutoff June 2026 [S2].
- **Weights / license:** proprietary, closed weights; no parameter count disclosed [S15].
- **Reasoning controls:** adaptive thinking is on by default. Effort levels are `low`, `medium`, `high`, `xhigh`, `max`; the Claude API default is `high`; Claude Code and the Claude apps default to `medium` [S1][S2][S8]. Thinking cannot be fully disabled: `thinking: {"type": "disabled"}` returns 400; `between_tools` turns off up-front thinking at `low`/`medium`/`high` only [S2][S3]. Manual thinking budgets (`enabled` + `budget_tokens`) and sampling params (`temperature`, `top_p`, `top_k`) return 400 [S2][S3].
- **API/behavior changes vs Sonnet 5 (important for harness authors):** forced tool use (`tool_choice` `any`/`tool`) returns 400 — use `auto` plus `strict: true` or structured outputs; thinking blocks are tied to the model, conversation prefix, and account; `computer_20251124` is rejected on the API (use `computer_toolset_20260801`); advisor tool accepts only specific advisor models [S3].
- **New capabilities / features supported:** per-message effort (beta), mid-conversation system messages, mid-conversation tool changes (beta), prompt caching with 512-token minimum, Batch API, Files API, PDF, vision, server-side tools; compaction on demand (beta), inline tool definitions (beta) [S3].
- **Unsupported:** fast mode (fast mode pricing lists Fable 5.2, Mythos 5.2, Opus 5.5, Opus 5 only) [S7]; OpenCode/Claude Code aliases vary by provider (see §7).
- **What changed vs Sonnet 5 (headline):** "runs 30%+ faster, and costs up to 30% less for most work"; Terminal-Bench 4.0 10.3% → 70.6%, CursorBench 34.1% → 55.5%, GDPval-AA 1449 → 1844 Elo, OSWorld 57.0% → 80.1% partial, Chartography 15.6% → 61.6% without tools; it is the first Sonnet with Opus-style cyber safeguards/fallbacks, the first Sonnet with reasoning-extraction safety classifiers, and it expands preserved thinking [S1][S5][S3].
- **System-card high-level assessment:** no new RSP thresholds crossed, "broadly less capable than Opus 5.5 across domains"; misalignment risk assessed low; cyber not as capable as Opus 5.5 or Mythos 5.1 but much more capable than Sonnet 5; "our most robust Sonnet-class model yet to prompt injections"; "lowest rate of attempted sandbox escapes in our dedicated evaluation"; "thinking is more illegible than many previous models" [S5][S1].

## 3. Cost and speed

### 3.1 List prices (USD per million tokens) — [V]

Source: Anthropic pricing and Sonnet 5.5 overview pages, accessed 2026-12-17 [S7][S2].

| Item | Sonnet 5.5 | Opus 5.5 | Sonnet 5 |
|---|---:|---:|---:|
| Input | $2 | $4 | $2 |
| Output | $10 | $20 | $10 |
| 5-minute cache write | $2.50 | $5 | $2.50 |
| 1-hour cache write | $4 | $8 | $4 |
| Cache read / hit | **$0.10** (0.05× input) | $0.20 (0.05×) | $0.20 |
| Batch input / output | $1 / $5 | $2 / $10 | $1 / $5 |
| Fast mode | not available | $8 / $40 | not available |

- 1M context is billed at standard per-token prices (no long-context surcharge for Sonnet 5.5) [S7]. US-only data residency adds a 1.1× multiplier on all token categories on first-party API [S7].
- **Price change since launch:** at launch, Sonnet 5.5 cache reads were $0.20 MTok. Anthropic lowered cache reads to $0.10 on 2026-10-07 (release notes), and the current docs list $0.10 [S11][S7][S2]. A practitioner tracked the switch to 2026-10-08 and noted his launch-time tests originally used $0.20 [S27]. Launch-day independent articles (e.g. AA, 2026-09-28) quote $0.20 [S17]. **Cost conclusions written before 2026-10-08 overstate Sonnet 5.5's cache costs.**
- **Routing/reseller prices:** OpenRouter lists `anthropic/claude-sonnet-5.5` at $2 / $10, cache read $0.10, batch $1 / $5 / cache $0.05 [S21]. OpenCode Console lists Claude Sonnet 5.5 at $2 / $10 with $0.20 cache read and $2.50 cache write [S22] — the cache-read figure conflicts with Anthropic's current $0.10; verify which rate your route actually bills. No OpenCode Go–specific Sonnet 5.5 price was found.
- **Subscription:** Simon Willison reports Sonnet 5.5 became the model used for the claude.ai free tier (reported, 2026-09-28) [S29].

### 3.2 Official speed claims — [V]

- Anthropic: output "30%+ faster than Sonnet 5", "our fastest Sonnet model to date"; up to 30% lower cost per task in its testing [S1].
- Sonnet 5.5 supports all five effort levels; higher effort means longer wait before the reply starts and more total output tokens. Anthropic advises: start at `high`; for agentic coding start `medium` for well-specified tasks and `high` for harder ones; use `xhigh`/`max` only when evals show a gain [S8][S4].
- Set `max_tokens` to 128,000 and stream for agentic coding; thinking tokens count against `max_tokens` even when not returned [S4].

### 3.3 Artificial Analysis measurements (accessed 2026-12-17) — [R]

AA's current page (v5.0.2 Intelligence Index) reports Sonnet 5.5 as **notably slow per task and very verbose at max effort**, even though its raw output speed is faster than Opus 5.5. Values below are from AA's comparison page [S15][S16]; snapshot taken 2026-12-17.

| Effort | Sonnet 5.5 AA Index | Sonnet cost per index task | Sonnet min/task | Sonnet TTFT | Opus 5.5 AA Index | Opus cost per index task | Opus min/task | Opus TTFT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| low | 26 | $0.51 | 2.5 | 6.13 s | 35 | $0.98 | 2.9 | 6.98 s |
| medium | 31 | $0.78 | 3.6 | 6.95 s | 48 | $2.45 | 6.7 | 17.91 s |
| high | 41 | $1.64 | 6.5 | 11.07 s | 52 | $3.46 | 9.0 | 39.35 s |
| xhigh | 50 | $4.09 | 14.1 | 41.39 s | 58 | $6.05 | 15.6 | 94.57 s |
| max | 55 | $10.02 | 32.6 | 269.34 s | 59 | $10.04 | 25.7 | 384.26 s |

Notes from the same pages [S15][S16]:

- Output speed: Sonnet 5.5 139–151 tok/s across effort levels (146 at max); Opus 5.5 109–113 tok/s. So Sonnet is faster per token; it is slower and costlier per **task** at max because it emits many more tokens.
- Sonnet 5.5 output tokens per index task: 20.9k (low), 30.7k (medium), 58.4k (high), 122k (xhigh), **285k (max)**. Opus 5.5 at max: 173k. AA's launch-day article called Sonnet 5.5 "the heaviest token use we have measured" (~193k output tokens/task at max, ~60% more than Opus 5.5 or Sonnet 5 max) [S17]; current values are higher, likely due to re-runs/methodology updates.
- AA's launch-day article reported **$7.60 per task at max, about 50% higher than Sonnet 5's cost per task** [S17]; the current page shows $10.02 per task. Either way, **max effort erases the nominal half-price advantage per task**.
- On AA's index, Sonnet 5.5 at max (55) is still below Opus 5.5 at xhigh (58), and Opus 5.5 at xhigh costs $6.05 vs Sonnet max's $10.02. Sonnet high (41) costs $1.64 vs Opus low (35) at $0.98 / Opus medium (48) at $2.45. There is a cheaper-per-index point for Sonnet at the low/medium/high tiers, but not at xhigh/max vs Opus's high/xhigh.
- AA launch article (2026-09-28) reported a score of **56** and "#2 on the Intelligence Index, behind only Opus 5.5 (max)"; current page reports **55** and rank #27/111. Rank/score drift is partly new models and re-runs; cite dated snapshots rather than treating AA as a fixed fact [S17][S15].

### 3.4 Other measured latency — [R]

- TrustedRouter snapshot 2026-12-14 17:36 UTC (tiny sample: n=3 Anthropic, n=2 Bedrock): Anthropic route p50 TTFT **1.569 s**, p95 1.918 s, effective throughput **102 tok/s**, ~1201-token answer completed in median 11.73 s, 100% uptime. Amazon Bedrock: p50 TTFT 2.023 s, 98 tok/s [S23]. These are short-answer probes and do not include max-effort thinking; reconciling with AA's 146 tok/s and 269 s TTFT is not possible — they measure different workloads.
- OpenRouter's compare page quotes AA latency p50 1.73 s and throughput 115 tok/s for Sonnet 5.5 (data updated 2026-12-04) and 1.55 s / 166 tok/s for Muse Spark 1.3 [S20]. Treat as another snapshot; the live page's dynamic fields rendered empty when fetched, so this is from the indexed page summary.

### 3.5 Cost-per-task evidence (mixed; read the caveats)

- **Anthropic internal, SWE-bench Pro subset (priced as customer billed):** Sonnet 5.5 at its default `high` solved **87.6%** at **$0.11 per solved task**; Opus 5.5 `low` solved 87.4% at $0.12; Opus 5.5 `medium` solved 92.8% at $0.22. Anthropic's summary: "Opus 5.5 at low solved about the same share as Sonnet 5.5 at its default, inside run-to-run noise, for about 7% more per solved task" [S10]. Sonnet 5.5 `medium` scored ~7 points lower than `high` on the same subset for ~59% of cost per task; on an internal agentic-coding benchmark `medium` scored 62.7% vs 77.8% at `high` [S10].
- **Anthropic internal agentic-coding benchmark (370 repo tasks, API agent, 128k output cap):** Sonnet 5.5 `high` 77.8% at $0.33/attempt, "about 9 points below Claude Opus 5.5 at its default for about two fifths of the cost"; Sonnet 5.5 `medium` 62.7% at $0.16 ("about 15 points lower than at its default, high, for about 48% of the cost per attempt"); Opus 5.5 default (`medium`) 86.6% at $0.84/attempt [S10].
- **AA's own cost per index task:** table above; at max Sonnet 5.5 ≈ Opus 5.5 ($10.02 vs $10.04), but Opus 5.5 xhigh ($6.05) and high ($3.46) are cheaper than Sonnet 5.5 xhigh/max for higher/equal index [S16].
- **Launch-era practitioner cost tests (cache reads priced at $0.20):** Aaron Orelup's 30-run Claude Code gauntlet initially found Sonnet 5.5 ran about 2% cheaper overall than Opus 5.5, but was 31% more expensive on one long task ("Loom") because it made 1.2–2.4× more requests and re-read 1.3–3.4× as much cached conversation [S26]. After Anthropic halved Sonnet cache reads on 2026-10-07, he repriced the same tokens: Sonnet's 15 runs cost **$170.58 vs Opus's $255.16** (33% cheaper overall; 44% cheaper on Lockkeeper, 42% on the music-video task; Loom essentially tied 0.6% cheaper) [S27].
- **Thomas Wiegold (2026-09-30):** two head-to-head one-run tests: design test Sonnet 5.5 $1.35 vs Opus 5.5 $1.94 (30% cheaper); Go chess-engine test $0.74 vs $1.52 (51% cheaper). Opus used fewer output tokens (45.1k vs 57.8k in design), so the nominal 2× gap shrank to 30% [S25].
- **CodeRabbit code review (2026-09-28):** Claude-model calls at list price: Sonnet 5.5 $0.47/review on Signal and $0.46 on OSS vs Sonnet 5 $1.16 and $1.16 — about 40% of Sonnet 5's cost per review (~60% saving); cache reads priced at $0.20 then [S24].
- **LeverageAI tiny-task test (2026-11-24; Claude Code, 5 runs each):** median API-price estimate per tiny due-date feature: Sonnet 5.5 **~18¢**, Opus 5.5 **~21¢**; ranges Sonnet 8–18¢, Opus 18–40¢. Both passed 5/5 feature checks and 5/5 original tests; Haiku 5.5 was ~1¢ but only 1/5 original tests passed. Most variance was cache-write/store cost; on equal terms Opus was about 2× per token [S45]. [I] This shows how small tasks with cache-store overhead can compress the nominal 2× price gap.
- **Requesty coding benchmark:** Sonnet 5.5 $0.59 per solved task vs Opus 5.5 $1.01 vs DeepSeek V4.1 Flash 1214 $0.13 (129 tasks; one run/model; gateway-billed) [S43].
- **Harness matters as much as model choice:** arXiv 2612.11850 (2026-12-07) reports harness-only optimizations cut the cost of a 12-turn session by 51% on Opus 5.5 and 28% on Sonnet 5.5; it also notes the study kept Sonnet 5.5 cache reads at $0.20 (the price when it began), while the current $0.10 makes Sonnet cheaper [S48].
- **Reddit summary site (aggregated, not primary):** mixed reports; one quote says Sonnet 5.5 "is inefficient, it can end up costing more than using Opus 5.5"; another says it "needs a bit more hand holding, but the usage rate is superior to Opus 5.5" [S46].

## 4. Benchmarks

All vendor rows are from the Sonnet 5.5 system card (2026-09-28) unless marked otherwise [S5][S1]. "Standard config" in the system card = adaptive thinking at **max effort**, default sampling, averaged over 5 trials unless noted. That means vendor numbers usually quote Sonnet 5.5 at its most expensive effort; lower-effort scores are noted where available. Vendor figures are **[Vb]**, independent boards **[R]**.

### 4.1 Coding and agentic — vendor-reported

| Benchmark | Sonnet 5.5 | Effort / conditions | Comparison | Source, date |
|---|---:|---|---|---|
| Terminal-Bench 4.0 | **70.6%** (SE ±2.5) | max thinking effort; Claude Code `--bare`; no internet; safeguards on; 1.2% requests fell back (1.5% trials) | Sonnet 5 10.3%; Opus 5.5 66.4% at xhigh (2.5% requests flagged, affecting 10% of trials); GPT-6 Astra 57.9%; GPT-5.6 Sol 37.3% | [S5] p113, 2026-09-28; [S1] |
| FrontierCode v1.1 Main | **52.1%** xhigh; 46.2% max | Cognition harness, Claude Code; xhigh and max both reported; scores lower at max than xhigh | Opus 5.5 54.4%; Sonnet 5 42.4%; GPT-6 Sol 49.3% | [S5] p110–111, 2026-09-28; [S1] |
| FrontierCode v1.1 Extended | **64.4%** xhigh; 59.1% max | same | — | [S5] p111 |
| CursorBench 4.0 | **55.5%** max; 53.1% xhigh; 47.8% high; 39.2% medium | Cursor production harness; independently run by Cursor | Opus 5.5 57.8%; Sonnet 5 34.1% | [S5] p115, 2026-09-28 |
| SWE-Bench Pro | **81.3%** | max (standard), 5-trial average | Opus 5.5 89.9%; Sonnet 5 63.2% | [S5] p109–110 |
| SWE-Bench Multilingual | **90.3%** | max (standard), 5 trials | Opus 5.5 93.9%; Sonnet 5 78.3% | [S5] p110 |
| SWE-Bench Multimodal | **54.3%** | max (standard), 5 trials | Opus 5.5 61.4%; Sonnet 5 28.1% | [S5] p110 |
| DeepSWE v1.1 | **71.0%** | max (standard), 5 trials | (not in summary table) | [S5] p110 |
| FrontierSWE v2 | **61.9%** | max effort, Proximal harness, 5 trials/task | GPT-6 Astra 65.5%; Opus 5.5 62.3%; Fable 5.1 56.3%; GPT-5.6 Sol 32.2%; highest of any public model on 8/34 tasks | [S5] p114 |
| ProgramBench (long context) | **79.7%** | mini-swe-agent, no 6h limit; 166 golden tasks | Opus 5.5 91.2%; Sonnet 5 77.3% | [S5] p117–118 |
| Terminal-Bench-Science 0.1 | **59.9%** (SE ±4.7) | max, Claude Code `--bare`, no internet | Opus 5.5 58.7%; Fable 5.1 52.6%; Opus 5 29.0%; GPT-6 Astra 64.6% | [S5] p114 |
| ArXivMath (Aug 2026) | **86.8%** no tools; **95.2%** with tools | max effort, 4 attempts/problem | Opus 5.5 91.2% / 96.9%; Fable 5.1 82.9% / 92.1% | [S5] p116 |

Vendor caveats to keep in mind:
- FrontierCode at max was *lower* than xhigh because at max Sonnet 5.5 more often ran Claude Code's code-review skill, which split review across subagents and in two cases caused a timeout or out-of-scope edits, lowering the mergeability score [S1][S5].
- Terminal-Bench 4.0's comparison is muddied by fallbacks: Opus 5.5 had 10% of trials answered by a fallback model vs 1.5% for Sonnet 5.5 (HN reader analysis of system card; official numbers above) [S30][S5]. Sonnet's 70.6% vs Opus's 66.4% should not be taken as a clean capability ordering.

### 4.2 Knowledge work, computer use, multimodal, healthcare, other — vendor-reported

| Benchmark | Sonnet 5.5 | Effort | Comparison | Source, date |
|---|---:|---|---|---|
| GDPval-AA v2.1 (Elo) | **1844** | max (5 trials); xhigh 1725 with ~67% fewer output tokens | Opus 5.5 1846; Sonnet 5 1449; GPT-6 Sol 1487 | [S5] p133–134, 2026-09-28 |
| AA-Briefcase v1.1 (Elo) | **1811** | max; xhigh 1746 with ~61% fewer output tokens | Opus 5.5 1822; Sonnet 5 1359 | [S5] p134 |
| Humanity's Last Exam (with tools) | **64.5%** | auto thinking, 980k token task budget; no compaction; Opus 4.6 grader | Opus 5.5 67.7%; Sonnet 5 54.9%; GPT-6 Sol not listed | [S5] p118–119 |
| Humanity's Last Exam (no tools) | **56.9%** | same, no tools | Opus 5.5 64.4%; Sonnet 5 43.1% | [S5] p109 |
| OSWorld 2.1 (partial / strict) | **80.1% / 43.5%** | max, 5 runs, 108 tasks | Opus 5.5 81.8% / 48.7%; Sonnet 5 57.0% / 25.6% | [S5] p129–130 |
| Chartography (no tools / with tools) | **61.6% / 90.2%** | max, 5 runs; tools = container + crop tool | Opus 5.5 64.4% / 89.0%; Fable 5.1 44.8% / 88.4% | [S5] p125–126 |
| BenchCAD Vision2Code (voxel IoU) | **0.747 no tools / 0.963 with tools** | max, 5 runs, random 1,000-file subset | Opus 5.5 0.730 / 0.962; Fable 5.1 0.606 / 0.926 | [S5] p127–128 |
| Toolathlon-Verified Pass@1 | **77.8%** (Pass@3 85.2%; Pass³ 68.5%; avg 31.6 turns) | max, 3 trials × 108 tasks | Opus 5.5 77.8% (82.4/72.2/26.9 turns); Fable 5.1 77.8%; Sonnet 5 74.7% | [S5] p134–135 |
| AutomationBench (Zapier) | **44.7%** | max, default fallbacks enabled | Opus 5.5 42.5% (after re-running refusal tasks with fallback; 40.0% without); Sonnet 5 10.7% (summary table) | [S5] p136–137, p109 |
| OfficeQA / OfficeQA Pro | **76.9% / 65.6%** | max | Opus 5.5 78.9% / 67.7%; Sonnet 5 75.1% / 62.1% | [S5] p132 |
| Legal Agent Benchmark (held-out) | **11.7% all-pass / 92.1% mean criterion** at high; **10% / 93.1%** at max | high and max | (Opus not in extracted section) | [S5] p133 |
| HealthBench / HealthBench Pro (length-adjusted) | **69.4% raw at max** (HealthBench); **77.1% raw / 69.2% adjusted** (Pro at max) | max | Opus 5.5 68.1% HealthBench raw; Pro 77.1% raw / 65.6% adjusted | [S5] p137–139 |
| PhysicianBench | **63.2%** | max | Opus 5.5 68.4%; Fable 5.1 61.0%; Sonnet 5 37.4% | [S5] p138–139 |
| GMMLU / MILU | **92.1% / 91.6%** | max | Opus 5.5 94.3% / 93.1%; Fable 5.1 94.0% / 93.0%; Sonnet 5 89.2% / 89.3% | [S5] p140 |
| Life sciences (several) | Mostly on par with Opus 5.5 in extracted rows: medicinal chemistry 65.3% vs 63.5%; binder design 82.3% vs 82.6%; biomedical image 72.2% vs 71.4%; LatchBio SpatialBench 72.5 vs 68.9 (Opus 72.0), SingleCell 59.1 vs 56.5 (Opus 61.2) | max (safeguards off in API) | see [S5] p141–144 | [S5] p141–144 |

### 4.3 Independent benchmark boards and tests

| Benchmark | Sonnet 5.5 | Setting | Comparison | Source, date |
|---|---:|---|---|---|
| AA Intelligence Index v5.0.2 | **55** max; 50 xhigh; 41 high; 31 medium; 26 low | AA's independent composite of 9 evals; best/effort values | Opus 5.5 59 / 58 / 52 / 48 / 35; rank #27/111 at max | [S15][S16], accessed 2026-12-17 |
| AA Terminal-Bench 4.1 | **65.2%** max (56.6 xhigh; 43.9 high) | max; default fallback | Opus 5.5 59.1% max (59.6 xhigh; 56.1 high) | [S16], accessed 2026-12-17 |
| AA AutomationBench-AA | **71.8%** | max | Opus 5.5 69.5% | [S16] |
| AA-Briefcase v1.1 | **1804** | max | Opus 5.5 1790 (AA rerun; differs from Anthropic's own 1822) | [S16] |
| AA-Omniscience v1.1 | **30** | max | Opus 5.5 48 | [S16] |
| HLE-Diamond | **53.3%** | max | Opus 5.5 67.9% | [S16] |
| CritPt v2 (Hard Subset) | **59.0%** | max | Opus 5.5 68.0% | [S16] |
| FrontierCode-AA 2.0 | **41.9%** | max | Opus 5.5 46.9% | [S16] |
| GDP.pdf | **25.8%** | max | Opus 5.5 26.2% | [S16] |
| Terminal-Bench-Science 0.1 | **53.3%** | max | Opus 5.5 59.0% (xhigh 61.9%) | [S16] |
| SWE-bench Verified (Mercor 500) | **96.7%** | Max; rank #2 of 41 models | Opus 5.5 98.2% rank #1; Fable 5.1 96.6%; Fable 5 95.9% | [S35], viewed 2026-12-17 (updated ~3 days earlier) |
| Terminal-Bench 4.1 public leaderboard | **63.9% ±3** | max, Claude Code | Opus 5.5 65.8% ±3.1 (rank 3); Sonnet rank 6; top Copilot Fusion router 71.2% | [S36], read 2026-12-17 |
| SWE-Bench Pro official/vendor table | **81.3%** | vendor-reported (official leaderboard hasn't scored releases after Muse Spark 1.1) | Opus 5.5 89.9%; Fable 5.2 93%; Fable 5.1 81.2% | [S37], refreshed 2026-12-16 |
| Requesty Coding Benchmark (129 Go backend tasks) | **87.6%** (113/129), tied #4/36; xhard 70.0%; $0.59/solved task | agent harness, one run/model | Opus 5.5 92.2% (xhard 86.7%) at $1.01; DeepSeek V4.1 Flash 1214 87.6% (xhard 83.3%) at $0.13; GPT-6 Astra 87.6% at $2.40 | [S43], 2026-12-16 |
| CodeRabbit Signal (13 hard PRs) | **6/13 (46.2%)** caught; precision 41.2%; 17 comments; mean 5:27 | thinking on, effort ladder low/medium/high for cohorts | Opus 5.5 Standard 8/13 (61.5%), precision 66.7%, 21 comments; Opus 5.5 Max 10/13 (76.9%), precision 52.0%, 25 comments; Sonnet 5 4/13 (30.8%) | [S24], 2026-09-28 |
| CodeRabbit OSS August (44 PRs, 85 known issues) | 111 comments (4 critical / 50 major / 57 minor), 9 nitpicks; mean 6:33, median 5:44; total 4h49 | thinking on | Sonnet 5: 146 comments (14/87/45), 30 nitpicks; mean 13:31, median 13:49; total 9h55 | [S24], 2026-09-28 |
| LMArena overall | **1469** (xHigh), rank #37 | best config | Opus 5.5 1511 (High) rank #5; Sonnet 5 1442 (High) rank #82 | [S38], dataset published 2026-12-15 |
| LMArena text: coding | **1516** (Extra high), rank #42 | best config | Opus 5.5 1547 (High) rank #8; Sonnet 5 1519 (High) rank #35 | [S39], last updated 2026-12-14 |
| WebDev Arena | **1771** (xHigh), rank #5; cost per task $3.08 | xHigh; 1.12M votes | Opus 5.5 1818 (Max) rank #2, $8.95/task; Claude Fable 5.2 xHigh 1817; GPT-6.3 Astra Max 1949 | [S40], 2026-12-15 |
| GPQA Diamond | **95.6% ±1.4** (max), rank #10 | max | Opus 5.5 94.1% ±1.5 ("with fallback, max"), rank #21; Sonnet 5 xhigh 90.5% | [S41], retrieved 2026-12-16 |
| LiveBench coding | **77.2%** | aggregated best | Opus 5.5 87.1% | [S42], updated 2026-12-16 |
| Vibe Code Bench (Vals AI) | **80.9%** | aggregated best | Opus 5.5 78.5% | [S42] |
| Code migration (Vals AI) | **69.8%** | aggregated best | Opus 5.5 66.7% | [S42] |
| ProgramBench (Vals AI) | **6.5%** | aggregated best | Opus 5.5 18.5% | [S42] |
| SimpleQA Verified | **46.5%** | aggregated best | Opus 5.5 72.2% (gap 25.7 points) | [S42] |
| Terminal-Bench 4 (Vals AI) | **64.1%** | aggregated best | Opus 5.5 65.2% | [S42] |
| "Boards won" across 124 shared benchmarks | **17 won** vs Opus 5.5's 104 (3 ties) | aggregator count | Opus 5.5 overall 86.3 vs Sonnet 5.5 80.7; coding index 84.6 vs 81.5 | [S42], 2026-12-16 |

Notable conflicts / comparability notes:

- **AA vs Anthropic on AA-Briefcase/GDPval:** AA's independent run shows Sonnet 5.5 1804 vs Opus 5.5 1790 on AA-Briefcase, while Anthropic's system card reports 1811 vs 1822. AA evaluated a pre-release deployment with a structured-output bug that Anthropic says is fixed and may have slightly understated Sonnet 5.5; AA says it will re-run [S1][S16][S17]. Do not mix the two tables in one ranking.
- **Terminal-Bench family:** Anthropic's Sonnet 5.5 70.6% is TB 4.0 at max with safeguards/fallback; AA reports TB 4.0 63.6% and TB 4.1 65.2% for Sonnet 5.5 on its own runs [S15][S16]; the public leaderboard reports TB 4.1 63.9% ±3 for Sonnet 5.5 vs 65.8% ±3.1 for Opus 5.5 [S36]. They broadly agree that Sonnet 5.5 is close to Opus 5.5 and far above Sonnet 5, but the exact 4-point "beats Opus" claim is not replicated in all harnesses.
- **SWE-bench:** SWE-bench Verified is nearly saturated (96.7 vs 98.2), while SWE-Bench Pro shows a large gap (81.3 vs 89.9) [S5][S35]. Use the harder variant for discrimination; the Verified board mostly says "both are excellent".
- **Aider / LiveCodeBench / official SWE-bench Verified / METR:** no Sonnet 5.5 result found. See §9.
- **LMArena:** overall Sonnet 5.5 (1469) is clearly above Sonnet 5 (1442), but on the coding-only slice Sonnet 5.5 xhigh (1516) sits slightly below Sonnet 5 high (1519), within reported intervals [S38][S39]. Treat the coding slice as a tie/noise, not a regression.
- **GPQA Diamond:** AI Stats shows Sonnet 5.5 95.6% vs Opus 5.5 94.1% (Sonnet ahead), whereas Anthropic's cost/optimization doc says Sonnet 5.5 alone tied Opus 5.5 alone at 91% "with refusals counted as wrong", and on answered questions Opus led by ~2 points [S41][S10]. Likely due to refusal/fallback handling and harness differences; report both.

## 5. Strengths

- **Large generational jump over Sonnet 5 on coding and agentic work.** Terminal-Bench 4.0 10.3% → 70.6%, CursorBench 34.1% → 55.5%, SWE-Bench Pro 63.2% → 81.3%, GDPval 1449 → 1844, OSWorld 57.0% → 80.1% [S5][S1]. CodeRabbit found it caught 6/13 hard issues vs 4/13 for Sonnet 5 at the same precision, in about half the wall-clock time and ~40% of the cost per review [S24].
- **Near-Opus on well-scoped / verifiable work, often at roughly half the per-token price.** CursorBench 55.5 vs 57.8, FrontierCode 52.1 vs 54.4, FrontierSWE v2 61.9 vs 62.3, GDPval 1844 vs 1846, AA-Briefcase 1811 vs 1822, OSWorld 80.1 vs 81.8, Toolathlon 77.8 = 77.8, AA/Terminal-Bench variants close or above [S5][S16][S36]. Independent Requesty benchmark: 87.6% vs Opus 92.2% at $0.59 vs $1.01 per solved task [S43].
- **Strong web/UI/design and visual work.** WebDev Arena rank #5 (1771 xHigh) at $3.08/task vs Opus Max #2 (1818) at $8.95; Wiegold's design test ranked it 2nd, close behind Opus, with "its own taste" and ~30% cheaper; Anthropic says it has "a sharp eye for design" and the first Sonnet to beat Pokémon Red from screenshots [S40][S25][S1]. Chartography with tools 90.2% vs Opus 89.0%; BenchCAD 0.747/0.963 vs Opus 0.730/0.962 [S5].
- **Tool use / enterprise workflows.** AA's independent AutomationBench-AA 71.8% vs Opus 69.5%; TB 4.1 65.2% vs 59.1%; Toolathlon matched Opus 5.5 Pass@1; OSWorld near Opus; AA-Briefcase near Opus on AA's run [S16][S5]. Guest testers in the announcement report fewer tool calls, ~half the shell runs for one customer, 14% fewer output tokens, 20% faster ticket resolution, ~121k vs 497k tokens/answer in a finance test [S1].
- **Prompt-injection robustness in agentic contexts.** Gray Swan IPI (k=15) 3.4% attack success vs Sonnet 5 6.7%, better than all non-Claude models tested, behind Opus 5.5 and Fable 5.1; Shade coding ASR 3.01% vs Opus 5.5 54.61%, Fable 5.1 51.93%, Sonnet 5 19.47% (most of Sonnet's residuals came from falling back to Sonnet 5; Sonnet 5.5 itself was compromised in 4 of 5,901 answered requests, 0.07%). Computer-use ASR 0.07%. The system card calls it "our most robust Sonnet-class model yet to prompt injections" and the lowest of tested models on unprompted boundary probing/unsanctioned third-party contact [S5][S1]. (Read the fallback caveat in §6 before treating this as a clean Opus comparison.)
- **Low over-refusal and better honesty under pressure than Opus.** Single-turn benign over-refusal 0.02% on API / 0.20% on claude.ai vs Opus 5.5 0% / 0.33% and Sonnet 5 0.59% / 1.54% [S5]. MASK honesty under pressure: higher than Opus 5.5, lower than Sonnet 5 [S5]. System card: "more honest under pressure than Opus 5.5, but hallucinates more" [S5].
- **Speed and token efficiency at lower effort.** 30%+ faster than Sonnet 5; output speed ~146 tok/s vs Opus ~113; at low/medium/high it finishes AA tasks in 2.5/3.6/6.5 min vs Opus 2.9/6.7/9.0 min and costs $0.51/$0.78/$1.64 vs $0.98/$2.45/$3.46 per task [S1][S16]. CodeRabbit: ~2× faster end-to-end review than Sonnet 5; no review over 10 minutes vs four for Sonnet 5 [S24].
- **Long context at standard prices, with strong needle/vision tools.** 1M context; ProgramBench long-context 79.7% vs Sonnet 5 77.3% (though Opus 91.2%); tool-assisted chart/CAD reading is at or above Opus [S2][S5][S7].
- **Good for parallel/bulk subagent work.** Practitioner consensus on HN and Reddit: Opus/Fable plans and reviews, Sonnet 5.5 implements; "80% Sonnet 5.5, Opus 5.5 for the last 20%"; "for implementation of plans made by Opus and Fable, it works brilliantly"; "handles implementation great as long as acceptance criteria are explicit" [S30][S46]. Anthropic's own defect-search benchmark found Opus 5.5 with Sonnet 5.5 subagents cost about a third less than single-session Opus at default effort for about the same score [S10].

## 6. Weaknesses and failure modes

- **It is not Opus for complex, open-ended judgment.** Anthropic: "Opus 5.5 remains clearly stronger at complex, open-ended work requiring sustained judgment" and the system card says it is broadly less capable across domains [S1][S5]. Independent aggregation: Opus 5.5 wins 104 of 124 shared boards; the biggest category gap is knowledge (8.4 points average over 10 boards), the widest single gap SimpleQA Verified 46.5% vs 72.2% [S42]. CodeRabbit hard review: 6/13 vs Opus 8–10/13, with "four of 13 hard cases defeated every Sonnet configuration" [S24]. Orelup's Lockkeeper: Opus won 4 of 5 effort levels head to head; Sonnet won only at XHigh [S26].
- **Knowledge and hallucination.** AA-Omniscience: Sonnet 30 vs Opus 48; AA launch article: factual accuracy 54% vs 66% for Opus (though Sonnet's hallucination rate was lower, 47% vs 59%) [S16][S17]. HLE with tools 64.5 vs 67.7; HLE-Diamond 53.3 vs 67.9; CritPt 59.0 vs 68.0 [S5][S16]. AA-Briefcase/GDPval are close only when Sonnet spends many more tokens. It is more honest under pressure than Opus but hallucinates more in factual QA [S5].
- **Extreme verbosity/cost at high effort.** At max, 285k output tokens per AA index task (vs ~173k Opus max), $10.02/task and 32.6 min/task; AA's launch article: ~193k tokens/task, ~7× GPT-6 Astra's, and about 50% more expensive than Sonnet 5 per task [S15][S17]. At high effort it emits 58.4k tokens/task, comparable to Opus high's 60.1k [S15]. **Max effort also isn't reliably better:** FrontierCode 46.2% at max vs 52.1% at xhigh (vendor); Zenn's 23-run full-mark rate was 87% xhigh vs 74% max (Sonnet), while time was 2.5–2.9× and cost 1.9–2.5×; Orelup's Loom got 10/10 at every effort from low to max, at 16–18× the cost for max; Lockkeeper XHigh underperformed Low on hidden canals for both Claude models (single runs) [S5][S28][S26]. Simon Willison: at max effort the pelican test thought for 128,000 tokens ($1.28) and failed to produce an SVG; xhigh produced one for 5.74 cents in 41 s [S29].
- **Scope creep / unrequested additions.** Anthropic docs: Sonnet 5.5 "tends to add tests, documentation, and small supporting files that fit your repository's conventions, even when you don't ask for them" at every effort, more at higher effort; at xhigh/max it can start its own review/verification rounds "sometimes with subagents if your harness provides them" and make related fixes. A steering paragraph cut session cost by about a third at max with no quality change in Anthropic's test [S4]. In practice this can look like over-editing or extra time on tasks that didn't ask for a review.
- **Stops early / asks too early at low/medium.** Docs: on agentic coding at low and medium, it sometimes pauses to confirm a plan, asks a question it could answer itself, or stops after one part of a multipart task to ask whether to continue; at low it can report a change as done without running a real check [S4]. DejaVuBench (2026-12-07) reports Sonnet-5.5 "ends its attempts substantially earlier than GPT-6.1-Sol" and benefits more from additional attempts with verifier feedback [S47]. Orelup: on Loom, low-effort runs finished in 8–10 min with 10/10; on the harder Lockkeeper, Sonnet Max was still tuning after 8h42m and had to be stopped by hand [S26].
- **Fabricated expected values / unverified claims.** Wiegold's chess test: Sonnet 5.5's engine was correct (20/20 independent deep perft, $0.74, 5 min) but its own 680-line test suite had two failures because it filled unpublished perft numbers from memory (expected 25 vs actual 29, 15 vs 13); Opus's tests passed and rejected 7/7 invalid FENs vs Sonnet's 5/7; Sonnet's `Apply` with an illegal move applied it, Opus panicked [S25]. A long autonomous Claude Code session issue (claude-sonnet-5-5, 2026-12-17) reported an unverified commit hash as fact in a message and report, slow progress through compactions, and a self-inflicted stale-artifact bug that cost several turns [S33]. Reddit summary: "it tends to skip edge cases that opus infers on its own" [S46].
- **Giving up on blocked tools.** Zenn reports one Sonnet high library-reading task scored 0%: `pdftotext` wasn't in the allowlist, so it decided Python libraries were also unavailable and finished in 47 s without reading the material; the other 14 settings recovered via another route [S28]. Environment/tool errors can end a Sonnet attempt earlier than they should.
- **Direct-question failure in interactive use.** claude-code issue #109343 (Sonnet 5.5, xhigh, 2026-11-12, closed): direct questions and repeated "answer me"/"stop"/"reply" interrupts received thinking-only turns and tool calls; six interrupts and "STOP IT!" were needed before a text answer; the model's own thinking said it would answer but it kept editing/launching [S31]. Reported single-user bug; not reproduced independently.
- **Tool-call protocol quirks.** Docs: it "occasionally calls a declared tool by a name that differs only in letter case, such as `bash` for `Bash`" or passes a known parameter under a slightly different name; tolerate unambiguous case differences or return `is_error` with the exact expected name [S4]. `forced tool_use` unsupported; `thinking.disabled` 400; sampling params 400; `computer_20251124` unsupported; manual budgets unsupported [S3].
- **Prompt-injection caution can misfire on genuine mid-turn user messages.** Docs: it is trained to resist indirect injection, and sometimes treats a genuine user message as a possible injection if it arrives in a mid-conversation system message directly after a tool result or inside a `tool_result`; a token countdown after every tool result or harness notices after tool results can trigger this. Recommendations: never put user text inside a tool_result, append user words after last tool_result in the same user message, keep notices separate, don't add budget countdowns after tool results [S4].
- **Silent progress.** Notes between tool calls now come back as `thinking` blocks; at default `display: "omitted"` the text is empty, so clients rendering only text blocks look silent during long agentic turns. Need `display: "updates"` (beta) or `between_tools` to show them [S3][S4]. Long silent stretches also appear in the long-session bug report [S33].
- **Safety refusals and silent fallback to a weaker model.** Five refusal categories: cyber, bio, frontier_llm, reasoning_extraction, general_harms. Server-side fallback retries cyber and frontier_llm on Sonnet 5; bio, reasoning_extraction, general_harms are not retried [S3]. Classifiers review everything the model reads, including memory, connectors, web search, and files — content you didn't type can trigger a block/fallback [S14]. In Claude Code, Sonnet 5.5 cybersecurity-flagged requests rerun on Sonnet 5; biology-flagged requests end in refusal (no fallback); in a subagent launched with the Agent tool, Claude Code doesn't pause to ask — the subagent fails or switches silently depending on configuration [S13]. One claude-code issue reports a Sonnet 5.5 subagent silently switched to Sonnet 5 for 83 replies after a "safety classifier" stop, with no user action or notice [S32]. HN report: a paid $200 Cyber Verification Program user says authorized bounty work on Opus 5.5/Sonnet 5.5 is flagged `Cyber` immediately [S30]. Finding source-code bugs is allowed; binary vulnerability research/exploit generation is blocked/fallback per docs [S4][S14].
- **Reasoning is the least legible of models tested.** System card calls its reasoning text "the least legible of the models we tested", and says it controls its chain of thought poorly when instructed to (taken as weak evidence its CoT is more monitorable) [S5]. For human review of transcripts or for harnesses that try to read reasoning, this is a real cost.
- **Pre-release structured-output bug.** AA and Anthropic flag that AA's GDPval-AA/AA-Briefcase numbers were run on a pre-release deployment with a bug that could degrade structured-output requests; Anthropic says the bug is fixed and the effect may understate Sonnet 5.5 [S1][S17]. Do not treat those exact AA numbers as final.
- **Character/sycophancy notes.** Warmth and humor slightly weaker than Sonnet 5 and than Opus/Mythos; small self-preference bias larger than Opus 5.5 and not measurably different from Sonnet 5; evasiveness slightly higher than most recent models; Opus 5.5 strictly better on most honesty metrics except MASK honesty under pressure [S5]. These are less decision-relevant than the accuracy gaps above.

## 7. Behaviour as a delegated subagent

### 7.1 What it does well

- **Implementation against explicit acceptance criteria.** Zenn's 22-task Claude Code study (2026-11-03) found implementation accuracy was essentially equal across Haiku/Sonnet/Opus once specs were fixed (all passed 152 hidden tests; Sonnet high 100%). In the upstream planning/spec/test-spec phases Sonnet high scored 91%/96%/99% vs Opus medium 85%/91%/99% and Opus high 87%/92%/99% (within run-to-run variability) [S28]. Sonnet tended to verify and write down what was discoverable from code (8–10 of 11 items) while Opus tended to surface genuine unknowns (all 9 items 3/3 for Opus high; Sonnet 92% detection on small changes) [S28].
- **Code review pass on every PR.** CodeRabbit: catches more than Sonnet 5 at the same precision, half the wall time, ~40% of the cost; "first Sonnet we would put on the list" for the review pass that runs on every PR [S24].
- **Design/implementation subagent under a strong orchestrator.** "Opus 5.5 for plan/breakdown/review, Sonnet implement" recurs on HN; "80% Sonnet 5.5, Opus 5.5 last 20%", "needs a bit more hand holding, but usage rate is superior to Opus" on Reddit [S30][S46].
- **Parallel/volume tasks.** Anthropic's docs recommend Sonnet 5.5 subagents for work larger than one context window: in its defect-search benchmark, Opus 5.5 + Sonnet 5.5 subagents scored about the same as one Opus 5.5 session per part at default effort for about a third less cost [S10]. HN commenters use it for "plowing through lots of text and doing simple cognitive work", with Opus orchestrating 10–100 agents [S30].
- **Prompt-injection resistance** makes it a comparatively safe worker when reading untrusted web/repo content (see §5; caveats in §6) [S5].
- **Fast feedback loops.** It batches tool calls more than Sonnet 5 (fewer steps) and finishes reviews in half the time; output 30%+ faster; AA output speed 146 tok/s [S1][S24][S16].

### 7.2 When delegation goes wrong and how to brief it

- **Say when to stop and what not to add.** Docs: at `low`/`medium` it sometimes checks in before finishing; at high effort or open-ended requests it can do more than asked. Anthropic provides exact system-prompt paragraphs: "Keep working until everything the user asked for is done..." and "When the work the user asked for is done and checked, stop and report. Don't add features, tests, files, docs, or refactors that weren't asked for." At xhigh/max, add "When the work the user asked for is done and its checks pass, stop and report. Don't start extra rounds of review or hardening on your own, and don't launch reviewer subagents unless the user asked for a review" — in Anthropic's coding tests at max this cut session cost by about a third with no change in quality [S4].
- **Demand a real check.** Docs: at low effort it may report a change as done without running a check that exercises it; injecting a paragraph requiring a real test/type-check/build before reporting done made skipped/superficial checks rare at low effort with no measurable quality change and slightly higher cost [S4]. In Wiegold's chess test it wrote tests but two expected values were fabricated; have the lead pin expected values from a real source and enforce checks externally [S25].
- **Use per-message effort rather than top-level switches.** Changing top-level effort mid-conversation invalidates the prompt cache; per-message effort (beta) preserves it. At `between_tools`, effort cannot change mid-conversation and `xhigh`/`max` are rejected [S4][S3]. Recommended starting points: `medium` for well-specified agentic coding, `high` for harder or longer, `medium`/`low` for latency-sensitive chat; only use `xhigh`/`max` where measured [S8][S4]. `max` is especially poor for routine work: lower scores on FrontierCode; Zenn found no gain over xhigh and 2.5–2.9× time; Orelup found 16–18× cost for the same perfect score on Loom [S5][S28][S26]. Orelup also found effort acted more like a work dial than a thinking-depth dial: from Low to Max, Opus took 9× as many actions but thought only 1.7× as long per action; Sonnet at Low took a third as many steps as Medium and stopped [S26].
- **Expect extra tests/docs.** If the orchestrator wants a minimal diff, include the "don't add features/tests/docs/refactors" paragraph; otherwise the model's convention-following additions may surprise reviewers [S4].
- **Tool handling.** Tolerate case-only tool-name mismatches and give a clear `is_error` correction; prefer `tool_choice: auto` with `strict: true` or structured outputs instead of forced tool use. Do not set temperature/top_p/top_k or manual thinking budgets [S3][S4].
- **Give explicit source values for tests and numbers.** It may fill gaps from training memory (perft values, etc.); for research/facts, instruct it to search rather than answer from memory; for dense charts/technical drawings, give it a crop/zoom/code tool (docs say that helps more than raising effort for charts; for technical drawings tools help only at high+ and most at xhigh/max) [S4][S25].
- **Do not send mid-turn user text right after tool_result, and avoid token-countdown reminders after every tool result.** It can treat genuine user messages as attempted prompt injection; see §6 for the exact layout rules [S4].
- **Use `display: "updates"` or `between_tools`** if the UI needs to show progress; with default display the long agentic turns look silent [S3][S4].
- **Safeguard fallback planning.** If the subagent must stay on Sonnet 5.5 for safety/compliance, know that a cyber or frontier_llm classifier can silently re-run on Sonnet 5 (weaker) and in Claude Code a subagent may switch or fail without asking [S13][S14][S32]. If a task requires the model to reproduce its reasoning in the answer, remove that instruction or expect `reasoning_extraction` refusals [S4].
- **Headless-session caveat (practitioner):** Orelup observed Claude Code sessions that launched a background render and politely said they'd pick it up later — in a headless run that ends the session; he had to treat "no artifact in folder" as not done and resume the same session [S26]. Sonnet 5.5 can also stop after one part of a multipart task at low/medium effort [S4]. Make the lead check for the artifact, not just the closing message.

### 7.3 Harness-specific quirks

- **Claude Code:**
  - Sonnet 5.5 requires Claude Code v2.1.284 or later; Opus 5.5 requires v2.1.280. Older versions fail with "Claude Code does not support this model" [S13].
  - `default` model resolves to Opus 5.5 on Pro/Max/Ultra/Team/Enterprise/Anthropic API, but to Sonnet 5.5 on Microsoft Foundry and for CI `claude setup-token` tokens [S13].
  - `sonnet` alias resolves to Sonnet 5.5 on the Anthropic API and Google Cloud (Anthropic managed) and Foundry/Agent Platform from v2.1.332+, but to **Sonnet 4.5 on Amazon Bedrock**, **Sonnet 4.6 on Claude Platform on AWS**, and **Sonnet 5 on Mantle alone**. Use the full model ID when provider portability matters [S13].
  - Subagents inherit the main conversation's model unless explicit model/definition; switching main model with `/model` also changes subagents that inherit. `CLAUDE_CODE_SUBAGENT_MODEL` sets the default for subagents/teammates/workflow agents; a per-invocation model or definition's `model` field takes precedence [S13].
  - Subagent fallback behavior: with the Agent tool, Claude Code doesn't pause to ask; it either switches to the fallback model or fails with "Agent terminated early due to an API error" depending on fallback settings [S13]. Sonnet 5.5 cybersecurity fallback is Sonnet 5; biology has no fallback and ends in refusal [S13].
  - Default effort is `medium` for Sonnet 5.5 in Claude Code (even though API default is `high`); you can set `effort` in subagent/skill frontmatter or per invocation [S13][S1].
  - Claude Code always has thinking on for Sonnet 5.5; the `alwaysThinkingEnabled: false` / `MAX_THINKING_TOKENS=0` toggles have no effect [S13].
- **OpenCode:**
  - OpenCode 1.18.31 + opencode-claude-bridge 1.10.12 fails every request to Claude 5.1+ models including `anthropic/claude-sonnet-5-5` with `thinking.adaptive.block_binding: Extra inputs are not permitted`, because the bridge rewrites beta headers and drops `thinking-binding-controls-2026-08-01`. Workaround: set per-model `thinking: {type: "adaptive", blockBinding: false}`; issue #33 requests a merge/release [S34] (reported 2026-10-02; may be fixed now).
  - OpenCode Console prices Sonnet 5.5 with cache read $0.20, not Anthropic's current $0.10 — verify which rate applies to your route [S22].
- **Pi harness:** no Pi-specific Sonnet 5.5 reports or issues found. The generic API differences (no `temperature`, `thinking: disabled` 400, forced tool use 400, `between_tools`, account-bound thinking blocks) apply to any Pi provider that passes requests through to Anthropic [S3][S2].
- **Account/model-portability:** thinking blocks are bound to the account that produced them; switching accounts mid-session in Claude Code causes dropped thinking blocks, and the API may return a prefix mismatch error if `system`, `tools`, or earlier messages changed before a Sonnet 5.5 thinking block is reused [S3][S1]. Multi-provider fallbacks that replay thinking blocks across models/accounts may silently lose reasoning or get 400s.

### 7.4 What Anthropic's own subagent economics say — [Vb]

- **Opus 5.5 orchestrator + Sonnet 5.5 subagents on defect search:** cost about a third less than one Opus 5.5 session per part at default effort, score about the same [S10]. This is the strongest direct evidence for "Opus lead, Sonnet workers."
- **Opus 5.5 + Haiku 5.5 subagents on coding:** with a short delegation prompt, cost per attempt fell 32% but pass rate fell ~4.2 points — "about what a mix of low and medium without subagents would give at that cost"; so Haiku is an alternative to lowering effort, not a better one. Sonnet 5.5 subagents are not directly compared in that row [S10].
- **Advisor strategy:** Sonnet 5.5 on GPQA Diamond tied Opus 5.5 alone at 91% with refusals counted wrong, but only because Opus 5.5 refused six biology questions per run vs Sonnet's one; on questions each answered, Opus led by ~2 points. An Opus 5.5 advisor added 25% cost per question for Sonnet 5.5 and did not improve score in that setup [S10].

## 8. Comparisons with the other models

Cross-model snapshot (all AA numbers accessed 2026-12-17 unless noted; AA index is a composite, and equal composite scores do not mean identical behavior):

| Model | AA Intelligence Index (max) | AA cost per index task (max) | List input / output per MTok | Output speed | Time per index task | Notes |
|---|---:|---:|---|---:|---:|---|
| Claude Sonnet 5.5 (max) | 55 | $10.02 | $2 / $10 | 146 tok/s | 32.6 min | Best Sonnet; huge verbosity at max |
| Claude Sonnet 5.5 (high) | 41 | $1.64 | same | 151 tok/s | 6.5 min | Lower-cost Claude tier; equals DeepSeek/Muse Ember max on AA index |
| Claude Opus 5.5 (max) | 59 | $10.04 | $4 / $20 | 113 tok/s | 25.7 min | Reference Claude flagship for agentic coding; slower per token, fewer tokens/task |
| DeepSeek V4.1 Flash 1214 (max) | 41 | $0.86 | $0.30 / $1.20 (AA page; OpenRouter lists $0.034 / $0.46 — route-dependent) | 235 tok/s | 14.7 min | Open weights; tied Sonnet 5.5 87.6% on Requesty coding at $0.13 vs $0.59/solved |
| Muse Ember 1.1 (max) | 41 | $0.0773 | $0.07 / $0.35 | 182 tok/s | 8.8 min | Cheapest; AA index equals Sonnet high |
| Muse Spark 1.3 (best) | 37 | not found | $1.25 / $4.25 (cache $0.15) | not retrieved | not retrieved | AA best published index 37 per OpenRouter/AA; contributor route listed at $0.10/$0.20 per MTok on OpenRouter API |

### 8.1 vs Claude Opus 5.5

- **Where Sonnet 5.5 is close or ahead:** CursorBench 55.5 vs 57.8, FrontierCode xhigh 52.1 vs 54.4, FrontierSWE v2 61.9 vs 62.3, GDPval-AA 1844 vs 1846, AA-Briefcase 1811 vs 1822, OSWorld 80.1 vs 81.8, Toolathlon 77.8 = 77.8, AA-Briefcase on AA's run 1804 vs 1790, AA AutomationBench 71.8 vs 69.5, AA Terminal-Bench 4.1 65.2 vs 59.1, Terminal-Bench 4.0 vendor 70.6 vs 66.4 (fallback caveat), GPQA Diamond 95.6% vs 94.1% (AI Stats), HealthBench Pro length-adjusted 69.2% vs 65.6%, BenchCAD 0.747/0.963 vs 0.730/0.962, WebDev Arena 1771 vs 1818, SWE-bench Verified 96.7% vs 98.2% [S5][S16][S35][S40][S41][S42]. CodeRabbit's side-by-side "Brick Studio" build: Sonnet 5.5 finished in 29:27 vs Opus 5.5's 44:50, with "close to identical" results and Opus a little higher in fidelity [S24].
- **Where Opus is clearly ahead:** HLE-Diamond 53.3 vs 67.9; AA-Omniscience 30 vs 48; CritPt 59.0 vs 68.0; FrontierCode-AA 41.9 vs 46.9; ProgramBench 79.7 vs 91.2; SWE-Bench Pro 81.3 vs 89.9; PhysicianBench 63.2 vs 68.4; SimpleQA Verified 46.5 vs 72.2; LiveBench coding 77.2 vs 87.1; CodeRabbit hard review 6/13 vs 8–10/13; Requesty coding 87.6% vs 92.2% (xhard 70.0% vs 86.7%); Opus wins 104/124 shared aggregated boards [S5][S16][S24][S42][S43].
- **Cost boundary (critical):** at max effort, AA cost/task is equal ($10.02 vs $10.04) and Opus is faster per task (25.7 vs 32.6 min); Opus xhigh is cheaper and higher-index than Sonnet max; at high effort Sonnet is cheaper but weaker (Sonnet high 41/$1.64 vs Opus high 52/$3.46). On Anthropic's SWE-bench Pro subset, Sonnet default = Opus low at about the same cost per solved task ($0.11 vs $0.12) but Opus medium is 92.8% at $0.22. Orelup after repricing: Sonnet 33% cheaper across all 30 runs (tie on Loom; 44% cheaper on Lockkeeper; 42% on music video) while Opus won 4/5 head-to-heads on Lockkeeper [S16][S10][S27][S26].
- **Delegation pattern:** Opus 5.5 (or Fable) as lead/planner/reviewer; Sonnet 5.5 as implementer/worker, especially for well-specified tasks. Anthropic's defect-search measurement supports about a third cost saving with equal score [S10][S30][S46].
- **Verdict:** choose Sonnet when the task is bounded and checkable and you care about cost/latency; choose Opus when the task requires judgment, current facts, hard review, or a long unattended chain. Don't assume Sonnet is half price per task; at high/xhigh/max the token gap may erase the price gap.

### 8.2 vs DeepSeek V4.1 Flash 1214

- **Price:** list $2/$10 vs $0.30/$1.20 on AA's comparison page; OpenRouter API lists `deepseek/deepseek-v4.1-flash-1214` at $0.034/$0.46 per MTok — pricing routes differ wildly, so verify the route you use. AA cost per index task: $10.02 vs $0.86 at max [S18][S21].
- **Capability:** AA Intelligence Index 55 vs 41 at max — Sonnet's max is clearly above DeepSeek's max; Sonnet's high (41) equals DeepSeek's max (41) on that composite. AA benchmark rows: TB 4.1 65.2 vs 53.0; FrontierCode-AA 41.9 vs 28.4; HLE-Diamond 53.3 vs 33.1; CritPt 59.0 vs 42.0; AA-Briefcase 1805 vs 1636; AutomationBench 71.8 vs 73.4 (DeepSeek slightly ahead); AA-Omniscience 30 vs −1; GDP.pdf 25.8 vs 22.8; Terminal-Bench-Science 53.3 vs 30.5. Speed: Sonnet 149 tok/s vs DeepSeek 235 tok/s; TTFT 285 s vs 25.7 s at max; time 31.9 min vs 14.7 min [S18].
- **Independent coding benchmark (Requesty, 2026-12-16):** tied at 87.6% (113/129), both rank #4 of 36; Sonnet cost $0.59/solved task vs DeepSeek $0.13 (4.5×); Sonnet's xhard solve rate 70.0% vs DeepSeek 83.3%; Opus 5.5 92.2% (xhard 86.7%) at $1.01. One run per model; the tasks are Requesty's own Go backend changes; HN commenters criticized the benchmark's cache-hit accounting, so treat as one data point [S43][S44].
- **Verdict:** DeepSeek 1214 is the much cheaper worker for high-volume/Go-backend-style coding when its quality is enough; Sonnet 5.5 is better on DeepSeek's weak spots (knowledge, hard reasoning, HLE/CritPt, long-horizon/terminal tasks) and for Claude-code style tooling. On Requesty, the tie at top-line coding hides Sonnet's weaker xhard performance.

### 8.3 vs Muse Ember 1.1

- AA comparison: Sonnet 5.5 max index 55 vs Muse Ember 1.1 max 41; Sonnet high 41 equals Ember max. Cost per index task: $10.02 (Sonnet max) vs $0.0773 (Ember max); list $2/$10 vs $0.07/$0.35. Output speed 146 vs 182 tok/s; time/task 32.6 vs 8.8 min; TTFT 269 vs 22.3 s [S19].
- Bench rows: AA-Briefcase 1804 vs 1568; AutomationBench-AA 71.8% vs 71.6% (near tie); Terminal-Bench 4.1 65.2% vs 54.0%; FrontierCode-AA 41.9% vs 29.7%; AA-Omniscience 30 vs 7; GDP.pdf 25.8% vs 27.4% (Ember slightly ahead); HLE-Diamond 53.3% vs 29.0%; CritPt 59.0% vs 46.5%; Terminal-Bench-Science 53.3% vs 27.1% [S19].
- **Verdict:** if the work is at Sonnet-high quality tier, Muse Ember 1.1 is roughly 20× cheaper per AA task and faster at lower effort; Sonnet's max is materially more capable on reasoning/knowledge and terminal/coding. Do not compare Ember's max to Sonnet's max and infer "Sonnet is 20× more expensive for the same thing" — compare at equal target quality; if Sonnet high is enough for you, its index 41 sits at Ember max for ~21× Ember's per-task cost [S19].

### 8.4 vs Muse Spark 1.3

- OpenRouter/AA comparison (data updated 2026-12-04): AA Intelligence Index best 55 (Sonnet) vs 37 (Spark 1.3); Finance 56 vs 49; Strategy 58 vs 50; Legal 52 vs 45; Healthcare 54 vs 44; Engineering 59 vs 44; Economics 54 vs 47; FrontierCode-AA 41.9% vs 23.1%; GPQA Diamond Sonnet not available on that page, Spark 94.1% (AI Stats separately reports Sonnet 5.5 95.6% [S41]). Input/output price $2/$10 vs $1.25/$4.25; cached input $0.10 vs $0.15; context 1M vs 1.05M; input modalities text+image+file vs text+image+video+file; p50 latency 1.73 s vs 1.55 s and throughput 115 vs 166 tok/s (from indexed summary; live fields empty when fetched) [S20].
- OpenRouter API also lists `meta/muse-spark-1.3-contributor` at $0.10/$0.20 per MTok with $0.002 cache read [S21]. If your `opencode-go/muse-spark-1.3-contributor` route is priced like that contributor route, the $1.25/$4.25 list price above is not the relevant comparison — check the route's actual rate.
- **Verdict:** Sonnet 5.5 is clearly stronger on the AA composite, FrontierCode, and knowledge-work indexes; Spark is cheaper (especially the contributor route), has video input, and lower latency on the page's numbers. Choose Sonnet for substantive agentic coding/knowledge work and Claude-tooling compatibility; Spark for cost-sensitive, simpler or multimodal (video) work.

## 9. Open questions / not found

- **METR time-horizon evaluation for Sonnet 5.5: not found.** `metr.org/time-horizons` (checked 2026-12-17) lists Claude entries only through older models (Opus 4.6, Mythos Preview, Sonnet 4.5); no Sonnet 5.5 row/data. I did not find a separate METR blog post for it.
- **Official Aider Polyglot, LiveCodeBench (vendor or AA), and official SWE-bench Verified leaderboard result for Sonnet 5.5: not found.** Searches surfaced only aggregator mentions (LiveBench coding 77.2%, Mercor SWE-bench Verified 96.7%, Vals AI Terminal-Bench/Vibe Code Bench/ProgramBench), and the llmbenchmark.ai aggregate; no official Aider/LiveCodeBench table row.
- **Vendor model card/parameter count/training details:** Anthropic published a 148-page system card but no parameter count or weight details; proprietary [S5][S15].
- **First-party Anthropic latency/throughput:** Anthropic publishes comparative latency labels ("Fast" vs "Moderate") but no tokens/sec or TTFT numbers in the Sonnet 5.5 docs; AA, TrustedRouter, and OpenRouter are the only measured numbers found, and they disagree (146 tok/s AA vs 102 tok/s TrustedRouter effective; TTFT depends heavily on effort and probe) [S2][S15][S23][S20].
- **OpenCode Go-specific Sonnet 5.5 price:** not found; only OpenCode Console's general list price [S22]. OpenRouter has its own price list [S21].
- **Pi-harness-specific issues/reports for Sonnet 5.5:** not found. OpenCode has the bridge header bug; Claude Code has multiple Sonnet 5.5 bug threads.
- **AA numbers are unstable across snapshots and dates:** launch article says index 56, ~193k output tokens/task, $7.60/task, "#2"; current page says 55, 285k tokens/task, $10.02/task, rank #27/111. Even the same metric moves a little between captures (AA-Briefcase 1804 vs 1805; Sonnet max time 32.6 vs 31.9 min; TTFT 269 vs 285 s). The cause may be reruns, new models, and methodology changes; I did not find a changelog explaining it. Use dated snapshots; do not average them [S17][S15][S18].
- **Anthropic's vendor Terminal-Bench 4.0 "beat Opus 5.5" result is confounded by fallback rate** (Opus 5.5 10% trials vs Sonnet 1.5%) [S5][S30]; I did not find a clean re-run with fallbacks equalized. Public TB 4.1 leaderboard has Sonnet 63.9 vs Opus 65.8 [S36].
- **GPQA Diamond disagreement:** AI Stats 95.6% Sonnet vs 94.1% Opus (with fallback) [S41] vs Anthropic optimize doc 91% tie with refusals counted wrong [S10]. I did not find the detailed grading/refusal breakdown to reconcile them.
- **Muse Spark 1.3 AA cost/task and time/task:** not found in the OpenRouter comparison; performance fields rendered empty on fetch. Only index and price comparisons are usable from what I found [S20].
- **"Which Sonnet-level tasks actually need Opus?"** The boundary is clear at the extremes (hard review/knowledge → Opus; explicit spec implementation → Sonnet), but there is no clean public task-by-task taxonomy. The best available evidence is CodeRabbit's hard review set and Requesty's xhard breakdown; more task-specific evals would be needed for a firm rule [S24][S43].
- **Small-sample caveat:** many practitioner reports are one-run, single-person, or pre-repricing tests (Wiegold: one run/model/test; Orelup: one run per cell; Requesty: one run/model; Zenn: 1–3 runs). Treat small differences as noise [S25][S26][S28][S43].

## 10. Sources

Each entry: URL — date — what it supports.

- **[S1]** https://www.anthropic.com/news/claude-sonnet-5-5 — 2026-09-28 — Anthropic launch announcement: positioning, headline benchmarks, price/speed claims, safeguards, ZDR.
- **[S2]** https://platform.claude.com/docs/en/models/sonnet-5-5/overview — released 2026-09-28, accessed 2026-12-17 — specs, model IDs, pricing, context/output, availability.
- **[S3]** https://platform.claude.com/docs/en/models/sonnet-5-5/whats-new-sonnet-5-5 — accessed 2026-12-17 — breaking changes, feature support, refusal/fallback categories, behavior differences.
- **[S4]** https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-5 — accessed 2026-12-17 — prompting/behavior guidance: effort, scope, verification, tolerant tool calls, mid-turn messages, progress updates, chart tools.
- **[S5]** https://assets.claude.com/870c8f525702625d2c62fc6dd04c857e3250bec1.pdf (linked from https://www.anthropic.com/document/claude-sonnet-5-5-system-card) — 2026-09-28 — 148-page system card: capabilities, safety/alignment, RSP, prompt injection, honesty, benchmark tables.
- **[S6]** https://platform.claude.com/docs/en/models/overview — accessed 2026-12-17 — lineup, context/output, defaults, retirement dates.
- **[S7]** https://platform.claude.com/docs/en/about-claude/pricing — accessed 2026-12-17 — model pricing, cache pricing, batch, data residency, fast-mode/full-context notes.
- **[S8]** https://platform.claude.com/docs/en/build-with-claude/effort — accessed 2026-12-17 — effort levels and per-model guidance.
- **[S9]** https://platform.claude.com/docs/en/about-claude/models/choosing-a-model — accessed 2026-12-17 — Anthropic's selection matrix (Sonnet for well-scoped; Opus for complex agentic).
- **[S10]** https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence — accessed 2026-12-17 (measurements Sep–Nov 2026) — cost-per-task tables, SWE-bench Pro subset, internal benchmarks, subagent/advisor measurements.
- **[S11]** https://platform.claude.com/docs/en/release-notes/overview — accessed 2026-12-17 — launch entry (2026-09-28) and cache-read price cut (2026-10-07); other model dates.
- **[S12]** https://platform.claude.com/docs/en/about-claude/models/model-ids-and-versions — accessed 2026-12-17 — dateless IDs are pinned snapshots.
- **[S13]** https://code.claude.com/docs/en/model-config — accessed 2026-12-17 — Claude Code aliases/defaults, subagent model resolution, safety fallback behavior, version requirements, effort defaults.
- **[S14]** https://support.claude.com/en/articles/17161993-why-claude-switched-models-in-your-conversation-with-sonnet-5-5 — 2026-12-07 — cyber/bio/LLM-development fallbacks and blocks; classifiers review all model-read content.
- **[S15]** https://artificialanalysis.ai/models/claude-sonnet-5-5 — accessed 2026-12-17 — AA Intelligence Index, cost/task, speed, token use, benchmark table, rank.
- **[S16]** https://artificialanalysis.ai/models/comparisons/claude-sonnet-5-5-vs-claude-opus-5-5 — accessed 2026-12-17 — AA effort-level index, cost/task, time/task, TTFT, speed, per-benchmark comparison numbers.
- **[S17]** https://artificialanalysis.ai/articles/claude-sonnet-5-5 — 2026-09-28 — AA launch analysis: #2 index, heaviest token use, $7.60/task, knowledge gaps, TB 4.0 parity, pre-release structured-output bug caveat.
- **[S18]** https://artificialanalysis.ai/models/comparisons/claude-sonnet-5-5-vs-deepseek-v4-1-flash — accessed 2026-12-17 — AA comparison vs DeepSeek V4.1 Flash 1214 (index, benchmark rows, cost/task, speed).
- **[S19]** https://artificialanalysis.ai/models/comparisons/muse-ember-1-1-vs-claude-sonnet-5-5 — accessed 2026-12-17 — AA comparison vs Muse Ember 1.1 by effort (index, benchmark rows, cost/task, speed, time/task).
- **[S20]** https://openrouter.ai/compare/anthropic/claude-sonnet-5.5/meta/muse-spark-1.3 — data updated 2026-12-04, accessed 2026-12-17 — Sonnet 5.5 vs Muse Spark 1.3 specs, prices, AA indexes, latency/throughput summary.
- **[S21]** https://openrouter.ai/api/v1/models — accessed 2026-12-17 — current OpenRouter pricing for Sonnet 5.5, Opus 5.5, DeepSeek 1214, Muse Ember 1.1, Muse Spark 1.3/contributor (IDs use dots for Claude models).
- **[S22]** https://opencode.ai/console/models — accessed 2026-12-17 — OpenCode Console model list (Sonnet 5.5 $2/$10/$0.20 cache read/$2.50 cache write).
- **[S23]** https://trustedrouter.com/models/anthropic/claude-sonnet-5.5/performance — snapshot generated 2026-12-14 17:36 UTC — p50/p95 TTFT, effective throughput, response time (n=3 Anthropic, n=2 Bedrock).
- **[S24]** https://www.coderabbit.ai/blog/sonnet-5-5-model-review — 2026-09-28 — CodeRabbit review benchmarks vs Sonnet 5 and Opus 5.5 (Signal 13, OSS August 44 PRs), cost, latency, build side-by-side.
- **[S25]** https://thomas-wiegold.com/blog/claude-sonnet-5-5-review/ — 2026-09-30 — two head-to-head tests (web design; Go chess engine), cost/token data, fabricated perft test values, Opus comparison.
- **[S26]** https://aaronorelup.com/ledger/sonnet-vs-opus-gauntlet/notes/ — 2026-09-28 — 10-session low→max Claude Code gauntlet (Loom, Lockkeeper, music video): costs, tokens, wall time, quality; pre-repricing caveat.
- **[S27]** https://aaronorelup.com/ledger/what-drives-claude-code-cost/ — 2026-10-24 — repricing after Sonnet cache-read cut: $170.58 vs $255.16, 33% cheaper; exact price timeline.
- **[S28]** https://zenn.dev/okzaq/articles/claude-code-model-effort-bench?locale=en — 2026-11-03 — 22-task Claude Code Haiku/Sonnet/Opus effort study: upstream phases, max vs xhigh, pdftotext failure, cost/time.
- **[S29]** https://simonwillison.net/2026/Sep/28/claude-sonnet-5-5/ — 2026-09-28 — max-effort pelican failure (128k tokens, $1.28, no SVG), xhigh 5.74¢/41 s, free-tier note.
- **[S30]** https://news.ycombinator.com/item?id=49881850 — 2026-09-28 — HN launch discussion (613 comments): benchmark/fallback caveat, practitioner delegation patterns, price/cost anecdotes, cyber flag complaint.
- **[S31]** https://github.com/anthropics/claude-code/issues/109343 — filed 2026-11-12, closed — Sonnet 5.5 xhigh thinking/tool-call loop ignoring direct reply requests.
- **[S32]** https://github.com/anthropics/claude-code/issues/117395 — 2026-12-15, open — Sonnet 5.5 subagent silently switched to Sonnet 5 for 83 replies after safety-classifier stop.
- **[S33]** https://github.com/anthropics/claude-code/issues/118065 — 2026-12-17, open — long Sonnet 5.5 autonomous session: unverified hash reported as fact, slow compactions, stale-artifact bug, silent stretches.
- **[S34]** https://github.com/dotCipher/opencode-claude-bridge/issues/33 — 2026-10-02 — OpenCode 1.18.31 + bridge 1.10.12 400 error on Claude 5.1+ including Sonnet 5.5; workaround.
- **[S35]** https://theaggregate.ai/benchmark?slug=swe-bench-verified-mercor-500 — updated ~2026-12-14, viewed 2026-12-17 — Mercor SWE-bench Verified 500 leaderboard: Sonnet 5.5 96.7% max rank #2, Opus 5.5 98.2% rank #1.
- **[S36]** https://www.benchmarkalmanac.com/benchmarks/terminal-bench-4-1/ — read 2026-12-17 — official Terminal-Bench 4.1 leaderboard: Sonnet 5.5 63.9% ±3 (rank 6), Opus 5.5 65.8% ±3.1 (rank 3), Copilot Fusion router 71.2% top.
- **[S37]** https://www.benchmarkalmanac.com/benchmarks/swe-bench-pro/ — refreshed 2026-12-16 — SWE-Bench Pro leaderboard/vendor table: Sonnet 5.5 81.3%, Opus 5.5 89.9%, Fable 5.2 93%, Fable 5.1 81.2%.
- **[S38]** https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/text/latest — published 2026-12-15 — LMArena raw leaderboard rows: Sonnet 5.5 xHigh 1469 rank 37; Opus 5.5 High 1511 rank 5; Sonnet 5 High 1442 rank 82.
- **[S39]** https://phaseo.app/benchmarks/lmarena-text-coding — updated 2026-12-14 — LMArena Text: Coding: Sonnet 5.5 xHigh 1516 rank 42; Opus 5.5 1547 rank 8; Sonnet 5 1519 rank 35.
- **[S40]** https://arena.ai/leaderboard/code/webdev — 2026-12-15 — WebDev Arena: Sonnet 5.5 xHigh 1771 rank 5 ($3.08/task); Opus 5.5 Max 1818 rank 2 ($8.95); GPT-6.3 Astra Max 1949.
- **[S41]** https://aistats.jonathanrreed.com/benchmarks/gpqa-diamond — retrieved 2026-12-16 — GPQA Diamond: Sonnet 5.5 max 95.6% ±1.4 rank 10; Opus 5.5 94.1% ±1.5 (with fallback) rank 21; Sonnet 5 xhigh 90.5%.
- **[S42]** https://llmbenchmark.ai/compare/claude-opus-5-5-vs-claude-sonnet-5-5 — updated 2026-12-16 — aggregated 124 shared boards: Opus 86.3/84.6 vs Sonnet 80.7/81.5; per-benchmark rows (LiveBench, WebDev, Vals AI, SimpleQA, etc.).
- **[S43]** https://www.requesty.ai/blog/deepseek-v4-1-flash-1214-coding-benchmark — 2026-12-16 — Requesty Coding Benchmark 129 Go tasks: Sonnet 5.5 87.6% tied #4, $0.59/solved, xhard 70.0%; DeepSeek 1214 87.6% $0.13; Opus 5.5 92.2% $1.01.
- **[S44]** https://news.ycombinator.com/item?id=50922254 — 2026-12-16 — HN discussion critiquing Requesty benchmark methodology (cache-hit rates, private tasks); weigh Requesty results accordingly.
- **[S45]** https://leverageai.io/guides/claude-code-pricing — 2026-11-24 — tiny Claude Code task costs: Sonnet 5.5 ~18¢ vs Opus ~21¢ median, high cache-write variance; Haiku ~1¢ failed original tests.
- **[S46]** https://www.trustmebro.reviews/p/sonnet-5-5-ac8b9b61 — accessed 2026-12-17 — aggregated Reddit sentiment (252 mentions, 72% positive): "needs more hand-holding", "usage rate superior to Opus", "skips edge cases Opus infers", "can cost more than Opus", "works brilliantly for implementation of plans".
- **[S47]** https://arxiv.org/abs/2612.10884 — 2026-12-07 — DejaVuBench: Sonnet 5.5 ends attempts earlier than GPT-6.1-Sol and benefits more from verifier feedback; memory benefits unclear.
- **[S48]** https://arxiv.org/abs/2612.11850 — 2026-12-07 — "Where the Tokens Go": harness optimizations cut 12-turn session cost 51% on Opus 5.5 vs 28% on Sonnet 5.5; notes study kept Sonnet 5.5 cache reads at $0.20 (price at study start) while current $0.10 makes Sonnet cheaper.
