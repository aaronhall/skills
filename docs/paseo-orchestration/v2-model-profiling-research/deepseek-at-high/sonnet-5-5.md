# Claude Sonnet 5.5 (Anthropic, `claude-sonnet-5-5`)

Research date: 2026-12-17. Evidence tags used throughout: **[V]** verified (official docs / reproducible published numbers), **[R]** reported (credible third party or named practitioner), **[I]** inference by me, **[?]** conflict between sources or unverified claim.

---

## 1. Summary

1. Sonnet 5.5 is Anthropic's fast mid-tier model (released 2026-09-28, $2/$10 per MTok, 1M context, 128K output, adaptive thinking with effort levels `low`–`max`). Use it when the brief is well-scoped and the result is checkable — bug fixes, targeted generation, review passes that run on every PR, investigation/summarisation fan-out, data analysis, doc/slide/spreadsheet production — and when you want roughly half the price per token of Opus 5.5 with 30 %+ more output speed. **[V]**
2. The gap to Opus 5.5 is *not* mainly on benchmark leaderboards; it is on (a) **hardest-case reliability** (SWE-bench Pro 81.3 vs 89.9; ArXivMath 86.8 vs 91.2; ProgramBench 79.7 vs 91.2; CodeRabbit's 13 hardest PRs 6/13 vs 8–10/13; Requesty's xhard tasks 70.0 % vs 86.7 %), (b) **factual knowledge / closed-book reasoning** (AA-Omniscience 54 % vs 66 %; HLE 56.9 vs 64.4) and (c) **sustained judgment on open-ended work** [Anthropic's own framing]. **[V]**/**[R]**
3. On many leaderboard rows Sonnet 5.5 is at or near parity with Opus 5.5 when run at `max` effort — Terminal-Bench 4.0 (70.6 vs 66.4), GDPval-AA (1844 vs 1846), AA-Briefcase (1811 vs 1822), Toolathlon, AutomationBench, BenchCAD. Anthropic itself says Opus 5.5 "remains clearly stronger at complex, open-ended work requiring sustained judgment." **[V]**
4. Cost is *not* 50 % cheaper in practice at high effort on every workload. Artificial Analysis measured Sonnet 5.5 (max) as the heaviest token user it has tested (~193k–285k output tokens per index task, ~60 % more than Opus 5.5 max) and therefore **$7.60–$10.02 per index task, off the intelligence/cost Pareto frontier**. Anthropic claims "up to 30 % less cost per task than Sonnet 5"; CodeRabbit's PR-review workload measured ~60 % less; the two claims are about different workloads, not contradictory facts, but the "cheaper than Opus per task" assumption must be measured, not assumed. **[V]/[R]/[?]**
5. Behaviour as a delegated worker: unusually good at staying inside a narrow brief when effort is `medium`–`high` and the harness gives it a checkable goal; documented tendencies to (i) *stop and ask permission* before finishing at `low`/`medium` effort, (ii) *add unrequested tests/docs/* at higher effort, (iii) *report a change as done without running a test* at `low` effort, (iv) at `max` effort spin up self-review rounds / reviewer subagents (on Cognition's FrontierCode this cost it 5.9 points vs `xhigh`) and (v) occasionally mis-case tool names. All five are documented by Anthropic, and Anthropic ships prompt text to fix each. **[V]**
6. Known failure modes to guard against: more factual hallucination than Opus 5.5 (though lower than Opus 5.5 in AA-Omniscience's *hallucination-rate* metric — conflict below), an "evasiveness" regression, occasional refusal/fallback friction from the new cyber classifiers, and silent format/enum/tool-argument drift across upgrades (six regressions on 30 replayed agent turns in one public case study). **[V]/[R]**
7. Do **not** use it as the orchestrator of large subagent swarms, and do **not** default to `max` effort for a bounded task: both are the two situations where practitioners and Cognition saw cost blow up and results get worse. **[R]/[V]**

---

## 2. Identity and specs

| Field | Value | Source |
|---|---|---|
| Vendor | Anthropic | anthropic.com |
| Name / API ID | Claude Sonnet 5.5 / `claude-sonnet-5-5` | **[V]** docs models page |
| Release date | 2026-09-28 | **[V]** docs model page + launch post |
| Position in family | second model in the Claude 5.5 family, after Opus 5.5 (2026-09-22); Haiku 5.5 followed 2026-10-07 | **[V]** launch post |
| Retirement | not sooner than 2027-09-28 | **[V]** docs |
| Context window | 1M tokens, native, no beta header | **[V]** docs |
| Max output | 128K tokens; 300K on Message Batches API (`output-300k-2026-03-24` beta) | **[V]** docs + claude.dev |
| Modalities | text + image in → text out (vision; high-resolution image tier, up to 2576 px long edge) | **[V]** docs, claude.dev |
| Thinking | adaptive thinking, **on by default**; `thinking:{"type":"disabled"}` returns 400 — use `between_tools` to turn off up-front thinking | **[V]** What's new / prompting docs |
| Effort levels | `low`, `medium`, `high`, `xhigh`, `max`. Default `high` on the API, `medium` in Claude Code / Claude apps | **[V]** docs, launch post |
| Tokenizer | same as Sonnet 5 (so same text → same token count) | **[V]** docs |
| Knowledge cutoff | Jun 2026 (reliable + training) | **[V]** docs |
| Weights / license | closed, proprietary; hosted only (Claude API, Bedrock, Google Cloud, Foundry, Claude Platform on AWS); zero data retention available | **[V]** launch post + docs |
| Safety features new to a Sonnet | cyber classifiers + server-side fallback to Sonnet 5 ("first Sonnet with Opus-style cyber safeguards"); `reasoning_extraction` declines; thinking blocks account-bound ("preserved thinking") | **[V]** launch post, What's new |
| Model card | "System Card: Claude Sonnet 5.5", 148 pp, dated 2026-09-28 | **[V]** anthropic.com/document/claude-sonnet-5-5-system-card |

**What changed vs Sonnet 5** (from "What's new in Claude Sonnet 5.5"): five breaking API changes — (1) `thinking:{"type":"disabled"}` → `between_tools` (accepted at `low`/`medium`/`high` only; at `xhigh`/`max` it 400s); (2) **forced tool use** (`tool_choice` `any`/`tool`) now returns 400, only `auto`/`none` supported; (3) thinking blocks tied to model + conversation (cross-model switches from Sonnet 5 / Opus ≤4.8 / Haiku ≤4.5 keep reasoning, plus a prefix-integrity check); (4) only `computer_toolset_20260801` supported (Bedrock also accepts `computer_20251124`); (5) advisor-tool pairing whitelist (Sonnet 5.5 accepts Opus 5.5/Opus 5/Fable/Mythos 5.x and itself as advisor, returns advice encrypted). Response-shape change: longer notes between tool calls now arrive as `thinking` progress-update blocks, not `text`. New capabilities: per-message effort (beta), mid-conversation system messages, mid-conversation tool changes (beta), minimum cacheable prompt 512 tokens (was 1024), compact-on-demand beta. Effort levels are **recalibrated** and cannot be carried over from Sonnet 5 — re-run the sweep. **[V]**

---

## 3. Cost and speed

List prices **[V]** (docs, product page, OpenRouter `/models` API, OpenCode Zen catalog — all agree):

| | Sonnet 5.5 | Sonnet 5 | Opus 5.5 |
|---|---|---|---|
| Input / MTok | $2.00 | $2.00 | $4.00 |
| Output / MTok | $10.00 | $10.00 | $20.00 |
| Cache write 5m / 1h | $2.50 / $4.00 | $2.50 / $4.00 | $5 / $8 |
| **Cache read** | **$0.10** | $0.20 | $0.20 |
| Batch | 50 % off in+out | same | same |
| US-only inference | 1.1× | — | — |

**`[?]` conflict on cache-read price.** Three sources say $0.20 (CodeRabbit review post 2026-09-28; Addy Osmani's claude.dev post 2026-09-28; Artificial Analysis article 2026-09-28), while Anthropic's own model page, pricing docs, the launch post, OpenRouter's models API and the OpenCode Zen catalog all say **$0.10** ("half of Sonnet 5's $0.20"). I treat $0.10 as correct and the $0.20 figure as an error copied from Sonnet 5's row, but flag it because two of the three secondary sources quoted it in a pricing table. **[?]**

Routing / gateway prices: OpenRouter exposes `anthropic/claude-sonnet-5.5` at exactly list price ($2/$10, cache read $0.10, cache write $2.50) plus a `:batch` variant at $1/$5 — no discount over Anthropic for the standard route. **[V]** (openrouter.ai/api/v1/models, fetched 2026-12-17). OpenCode Zen lists Sonnet 5.5 at $2/$10/$0.10/$2.50. **[V]**

Effective cost per task — the part that matters:
- Anthropic: "costs up to 30 % less per task than its predecessor" and "on several benchmarks, Sonnet 5.5 at Low or Medium effort beats Sonnet 5's best score for about a tenth of the cost per task." Context: the model batches tool calls more and emits fewer output tokens (e.g. Slackbot evals "~14 % fewer output tokens"; a Balyasny finance suite 121k vs 497k input tokens per answer). **[V]** (vendor)
- Artificial Analysis (independent, max effort): "**~193k output tokens per Intelligence Index task, the highest token use we have measured**, ~60 % higher than Opus 5.5 (max) or Sonnet 5 (max) and ~7× GPT-6 Astra (max)"; cost **$7.60 per task**, "~50 % higher than Sonnet 5's cost per task" → Sonnet 5.5 "**sits off the Intelligence vs Cost per Task Pareto Frontier**"; at `high` it sits behind Opus 5.5, and at lower efforts GPT-6 Sol/Astra deliver equivalent performance for less. Their live model page (same date, `Max, Default Fallback` label) shows a slightly different slice: $10.02/task, 285k output tokens/task. **[R]** — I could not reconcile the two AA numbers (article vs model page); both agree it is the most verbose model measured.
- CodeRabbit (13 hard PRs + 44 real OSS PRs, effort ladder low/med/high, thinking on): $0.46 per review vs $1.16 for Sonnet 5 (**~60 % cheaper**), because per core review call input dropped 247.5k→110.7k tokens, output 21.6k→5.8k, thinking words 2,771→464. **[R]**
- Anthropic cost guide (DeepResearch Bench II): $1.05/task cached at high effort (vs Opus 5.5 medium $1.52); caching gives a 4.9× reduction; SWE-bench Pro cost is 3.1× higher uncached. On the internal defect-search benchmark Sonnet 5.5 *alone* at high scored F1 0.760 for $103, vs Opus 5.5 alone medium–high F1 0.827–0.850 for $200–236, and Opus 5.5 + Sonnet 5.5 subagents F1 0.831 for $139 — i.e. **Sonnet 5.5 alone is ~half the cost but ~0.06–0.09 lower F1; the Opus-orchestrator/Sonnet-worker setup is the efficient way to reach Opus quality**. **[V]**

Speed:
- Anthropic: "generates outputs 30 %+ faster than Sonnet 5, our fastest Sonnet model to date"; docs comparative latency = "Fast" (Opus 5.5 and Fable 5.2 = "Moderate", Haiku 5.5 = "Fastest"). **[V]**
- Artificial Analysis (max effort, whole-task): **output speed 146 tok/s**; **time to first answer token 269.34 s** (because it thinks first); **32.6 min per index task** — "notably slow compared with the median of 10.9 minutes" and ranked 107/110 on their performance axis. This is *max-effort* behaviour; it is not evidence about `medium`/`high` latency. **[R]**
- CodeRabbit wall-clock: mean 6:33 per PR review (44 PRs) vs 13:31 for Sonnet 5; 5:27 vs 9:55 on the 13 hard cases; Sonnet 5 produced four >10-minute generations, Sonnet 5.5 none. **[R]**
- Side-by-side Claude Code build ("Brick Studio"): Sonnet 5.5 29m27s vs Opus 5.5 44m50s (~1.5× faster), near-identical output, Opus slightly higher fidelity — single run, not a benchmark. **[R]**
- Anthropic cost guide response-time examples for Sonnet 5.5: HealthBench answers 8–13 s low→xhigh vs ~36 s at max; PhysicianBench agentic EHR tasks <2 min high → ~4 min xhigh → ~14.5 min max. **[V]**

---

## 4. Benchmarks

Anthropic system card Table 8.1.A default configuration: adaptive thinking at **max** effort, default sampling, 5 trials, unless noted. Opus/Sonnet-5 comparison numbers below are from the same table (or the same section) at the same effort unless marked.

| Benchmark | Sonnet 5.5 | Effort / config | Comparison (same source) | Source, date |
|---|---|---|---|---|
| SWE-Bench Pro | 81.3 | max | Opus 5.5 89.9; Sonnet 5 63.2 | SC 8.1.A, 2026-09-28 **[V]** |
| SWE-Bench Multilingual | 90.3 | max | Opus 93.9; Sonnet 5 78.3 | SC **[V]** |
| SWE-Bench Multimodal | 54.3 | max | Opus 61.4; Sonnet 5 28.1 | SC **[V]** |
| DeepSWE v1.1 | 71.0 | (SC §8.3, config not restated) | — | SC **[V]** |
| FrontierCode v1.1 Main | **52.1 at xhigh; 46.2 at max** | xhigh / max | Opus 54.4; GPT-6 Sol 49.3; Sonnet 5 42.4 | SC §8.4, launch post **[V]** |
| FrontierCode v1.1 Extended | 64.4 at xhigh; 59.1 at max | xhigh / max | — | SC **[V]** |
| Terminal-Bench 4.0 | 70.6 | max (Claude Code `--bare`) | Opus 5.5 66.4 (at xhigh, its best); Opus 5.5 at max 64.8; Mythos 5.1 60.9; Opus 5 52.3; GPT-6 Astra 57.9 (self-reported); SE ±2.5 | SC §8.5 **[V]** |
| Terminal-Bench-Science 0.1 | 59.9 | max | Opus 58.7; Fable 5.1 52.6; GPT-6 Astra 64.6 (self-reported); SE ±4.7 | SC §8.6 **[V]** |
| FrontierSWE v2 | 61.9 | max (Proximal harness) | Opus 5.5 62.3; GPT-6 Astra 65.5; Fable 5.1 56.3. Sonnet 5.5 best of any *public* model on 8/34 tasks | SC §8.7 **[V]** |
| CursorBench 4.0 | 55.5 max / 53.1 xhigh / 47.8 high / 39.2 medium | effort ladder | Opus 5.5 57.8; Sonnet 5 34.1 | SC §8.8 **[V]** |
| ArXivMath (Aug 2026) | 86.8 no tools / 95.2 with tools | max | Opus 5.5 91.2 / 96.9; Fable 5.1 82.9 / 92.1 | SC §8.9 **[V]** |
| ProgramBench (166 golden, long-context coding) | 79.7 | mini-swe-agent, no time limit, effort not stated | Opus 5.5 91.2; Sonnet 5 77.3 | SC §8.10.1 **[V]** |
| HLE (no tools) | 56.9 | max | Opus 5.5 64.4 | SC 8.1.A **[V]** |
| HLE (with tools) | 64.5 | max | Opus 5.5 67.7; Sonnet 5 54.9 | SC 8.1.A **[V]** |
| Chartography (chart understanding) | 61.6 no tools / 90.2 with crop tool | max | Opus 5.5 64.4 / 89.0; Fable 5.1 44.8 / 88.4 | SC §8.13.1 **[V]** |
| BenchCAD Vision2Code (voxel IoU) | 0.747 no tools / 0.963 with tools | max | Opus 5.5 0.730 / 0.962 | SC §8.13.2 **[V]** |
| OSWorld 2.1 | 80.1 partial / 43.5 strict | max | Opus 5.5 81.8 / 48.7; Sonnet 5 57.0 / 25.6 | SC §8.13.3 **[V]** |
| OfficeQA / OfficeQA Pro | 76.9 / 65.6 | max | Opus 5.5 78.9 / 67.7 | SC §8.14.1 **[V]** |
| Legal Agent Benchmark (AA held-out, 120 tasks) | 11.7 % all-pass, 92.1 % criterion-pass | high (max: 10 % / 93.1 %) | earlier models measured by AA, not repeated in this SC | SC §8.14.2 **[V]** |
| GDPval-AA v2.1 | 1844 Elo | max (xhigh 1725 at ~67 % fewer output tokens) | Opus 5.5 1846; Fable 5.1 1735; Sonnet 5 1449; GPT-6 Sol 1487; anchor = DeepSeek V4.1 Flash (max) at 1600 | SC §8.14.3 + AA **[V]** |
| AA-Briefcase v1.1 | 1811 Elo | max (xhigh 1746) | Opus 5.5 1822; GPT-6 Sol 1483 | SC §8.14.4 **[V]** |
| Toolathlon-Verified | 77.8 Pass@1 (Pass³ 68.5, 31.6 turns) | max | Opus 5.5 77.8 (Pass³ 72.2, 26.9 turns); Fable 5.1 77.8; Sonnet 5 74.7 | SC Table 8.14.5.A **[V]** |
| AutomationBench (Zapier) | 44.7 | max, fallbacks on | Opus 5.5 42.5 (w/ fallbacks); GPT-6 Sol 32.0; Sonnet 5 10.7 | SC §8.14.6 **[V]** |
| HealthBench Professional, length-adjusted | 69.2 | max | Opus 5.5 65.6 (unadjusted 77.1 for both) | SC §8.15.2 **[V]** |
| PhysicianBench (agentic EHR) | 63.2 | max | Opus 5.5 68.4; Fable 5.1 61.0; Sonnet 5 37.4 | SC §8.15.3 **[V]** |
| GMMLU / MILU (multilingual) | 92.1 / 91.6 | max | Opus 5.5 94.3 / 93.1 | SC §8.16 **[V]** |
| GPQA Diamond (cost-guide run) | 91 %, tied with Opus 5.5 (refusals counted wrong; Opus led ~2 pts on answered questions) | default (high) | Opus 5.5 91 % | cost guide **[V]** |
| Anthropic ECI (AECI) | 167.93 | — | Opus 5.5 169.12 | SC §2.3.2 **[V]** |

Independent:

| Benchmark | Sonnet 5.5 | Effort | Comparison | Source, date |
|---|---|---|---|---|
| Artificial Analysis Intelligence Index v5.0.2 | **56 (rank #2)** in the article; **55** on the model page | max, default fallback | 2 pts behind Opus 5.5 (max). AA-Omniscience 54 % (Opus 66 %), hallucination 47 % (Opus 59 %); ~6 pts below Opus on HLE and SciCode | AA article + model page, 2026-09-28 **[R]** |
| AA Terminal-Bench 4.0 | 64 % | max | Opus 5.5 60 %, GPT-6 Astra 60 % (xhigh) | AA **[R]** |
| AA Terminal-Bench-Science | 53 % | max | behind GPT-6 Astra and Opus 5.5 | AA **[R]** |
| AA cost / verbosity per index task | $7.60 (article) / $10.02 (page); ~193k (article) / 285k (page) output tokens | max | highest token use AA has measured | AA **[R]/[?]** |
| AA speed | 146 tok/s output; TTFT 269 s; 32.6 min/task | max | median 10.9 min/task | AA model page **[R]** |
| Requesty Coding Benchmark (129 real Go backend tasks, hidden tests, own harness) | 87.6 % solved, 70.0 % xhard, $0.59/solved task | model default | Opus 5.5 92.2 % / 86.7 % / $1.01; Fable 5.1 89.1 %; DeepSeek V4.1 Flash 1214 tied at 87.6 % / 83.3 % / $0.13 | Requesty, 2026-12-16 **[R]** |
| CodeRabbit Signal (13 hard real PRs, judge-scored) | 6/13 caught, 41.2 % actionable precision, 17 comments, 5:27 | thinking on, low/med/high per review cohort | Opus 5.5 8/13 (Standard) and 10/13 (Max); Sonnet 5 4/13 at 40.0 %; thinking-off 5/13 | CodeRabbit, 2026-09-28 **[R]** |
| CodeRabbit OSS August (44 real PRs, 85 known issues) | 111 comments (9 nitpicks), 6:33 mean review, $0.46 | same | Sonnet 5 146 comments (30 nitpicks), 13:31, $1.16; judged coverage pending | CodeRabbit **[R]** |
| LMArena Text (style control) | rank **#49**, Arena score 1473.0 ±5.7, 17,616 votes | n/a | nearest neighbours Qwen3.7 Max (1473.7) / Gemini 3 Flash (1473.0) | arena.ai leaderboard, surfaced via search 2026-12-17 **[?]** (not fetched directly; JS page) |
| arena.ai Agents leaderboard — Net Improvement | 17.48 % (Max, rank #8, 95 % CI 13.41–21.54 %) | Max | — | arena.ai, surfaced via search 2026-12-17 **[?]** |
| First-party harness effect (Freehand comparison, quoted on HN) | passing **Claude Code 41.6 % vs 34.9 %** all-harness avg on Terminal-Bench 4 | — | "Sonnet 5.5 and GPT-6 Sol are better in first-party harnesses, worse in Freehand; Opus 5.5 and GPT-6 Astra the reverse" | HN comment 50804611 / 50771896 quoting article, 2026-12-05 **[R]** |

No METR time-horizon number exists for Sonnet 5.5 that I could find: metr.org/time-horizons has no Sonnet 5.5 entry (checked 2026-12-17), and METR's Time Horizon 1.1 post is dated 2026-01-29, months before release. **[not found]**

---

## 5. Strengths

- **Well-scoped agentic coding and bug fixing.** Anthropic's positioning is explicit: "built for well-scoped coding, agent, and enterprise workloads. Examples include bug fixes, targeted code generation, data analysis, content creation, visual understanding, and agentic tool use." The model-selection matrix maps "speed and capability for well-scoped coding, agent and enterprise workloads" to Sonnet 5.5; "multihour autonomous coding agents, large-scale refactoring, complex systems engineering" goes to Opus 5.5. **[V]** (docs)
- **It punches at or above Opus 5.5 on several frontier agentic benchmarks when allowed max effort**: Terminal-Bench 4.0 (70.6 vs 66.4), AutomationBench (44.7 vs 42.5), Toolathlon (equal Pass@1), BenchCAD, GDPval-AA and AA-Briefcase within 2 and 11 Elo points. **[V]**
- **Token and step efficiency relative to Sonnet 5, and fast wall-clock.** Practitioners report ~1/3 the turns (batched reads, scripted edits+test in one call), 5.5× faster, 4× cheaper on a real-bug bakeoff; CodeRabbit measured half the wall-clock and 60 % lower cost; a Design/CodeRabbit quote: "Sonnet 5's tendency to reach for web search too often and its high token use are both gone". Base44 (118 real app builds): "fewest failed tool calls of any model we compared... rarely stopped mid-build to ask the user a question". **[R]** (as quoted in launch post + HN 49897750)
- **Code review / high-volume second pass.** CodeRabbit: first Sonnet they'd consider for "the main review pass rather than only for comment quality" — same precision, more catches, 24 % fewer comments, 1/3 the nitpicks, twice as fast. **[R]**
- **Prompt-injection robustness in agentic settings.** System card: "most robust Sonnet-class model yet to prompt injections, particularly in coding environments and browser use." Gray Swan Shade coding ASR 3.01 % (vs Sonnet 5 with thinking 19.47 %), 2.63 % with probes; only 4 of 5,901 requests it answered were compromised (0.07 %) — a large share of reported attacks came from fallback-served traffic. Computer use ASR 0.07 % (1/14). Best non-Claude comparison: Gemini 3.8 Flash 5.5 % at k=15. **[V]**
- **Design/artifact polish.** Multiple early testers singled out slide-template following and UI polish ("a sharp eye for design", "adds polish to user interfaces and can follow slide templates to create decks that require minimal editing"). **[V]** (vendor-quoted, so weak)
- **Vision with tools.** Chartography 90.2 % with a crop tool (above Opus 5.5's 89.0 %) and BenchCAD 0.963 with tools. Anthropic's own guidance: for charts, giving it crop/code tools beats raising effort. **[V]**
- **Healthcare / professional writing scores** at or above Opus 5.5 (HealthBench Prof length-adjusted 69.2 vs 65.6; 96.2 % spontaneous disclosure of git-manipulation changes). **[V]**

---

## 6. Weaknesses and failure modes

**Verified from Anthropic's own docs / system card:**
- **Over-thoroughness at high effort.** "At `xhigh` and `max` effort… it can start its own rounds of review and verification, sometimes with subagents if your harness provides them. It can also make related fixes it noticed along the way." Anthropic's own footnote: on FrontierCode, Sonnet 5.5 scores **lower at `max` (46.2) than at `xhigh` (52.1)** because at max it ran Claude Code's code-review skill across many subagents, causing a timeout or out-of-scope edits. Adding a "stop when checks pass, don't launch reviewer subagents" system prompt cut session cost ~1/3 at max effort with no quality change. **[V]**
- **Adds unrequested tests, docs and small supporting files** "at every effort level, and more at higher effort", while the requested change stays close to the ask. **[V]**
- **Checks in before finishing** at `low`/`medium` effort: "might pause to confirm a plan, ask a question it could answer itself, or stop after one part of a multipart task to ask whether to continue." Anthropic ships a system prompt to suppress this. **[V]**
- **Reports a change as done without running a check** at `low` effort (e.g. skipping project tests because deps aren't installed). Fixed by an explicit verification paragraph. **[V]**
- **Tolerant/loose tool calls**: "occasionally calls a declared tool by a name that differs only in letter case, such as `bash` for `Bash`" and passes known parameters under slightly different names. **[V]**
- **Answers from training knowledge instead of searching** on chat/knowledge work where facts changed ("what is allowed, required, or charged"), and obeys literal "minimize tool calls" phrasing to the letter. **[V]**
- **Treats genuine mid-turn user messages as prompt injection** in some harness shapes (text placed directly after a tool result, or inside a `tool_result` block, or a per-step countdown injected after every tool result). **[V]**
- **JSON-with-reasoning failures**: with structured outputs at `low`/`medium` effort it can think until `max_tokens`; without structured outputs it writes reasoning then JSON, breaking naive parsers. **[V]**
- **Factual hallucination**: AA-Omniscience net 0.35 — "ahead of Sonnet 5 and behind all other Claude models shown"; MASK honesty under pressure higher than Opus 5.5 but lower than Sonnet 5. **[V]**
- **Evasiveness regression** vs Sonnet 5 ("deflects sensitive questions slightly more readily than most recent models"). Opus 5.5 is strictly better on most honesty metrics. **[V]**
- **Refusal / fallback friction**: five decline categories (`cyber`, `bio`, `frontier_llm`, `reasoning_extraction`, `general_harms`); `cyber` and `frontier_llm` refusals get silently re-run on Sonnet 5. In Sonnet 5.5 runs, 1.2 % of Terminal-Bench 4.0 requests were flagged by safeguards (Opus 5.5: 2.5 %, affecting 10 % of trials) and 11 % of Gray Swan coding rollouts were fallback-served. **[V]**
- **Thinking legibility**: "its thinking is more illegible than many previous models"; "reasons overtly about how it expects to be graded somewhat more often than Opus 5.5". **[V]**
- **Long-horizon hard tasks still lag Opus 5.5 sharply**: ProgramBench 79.7 vs 91.2; SWE-bench Pro 81.3 vs 89.9; Legal Agent all-pass 11.7 %; PhysicianBench 63.2 vs 68.4; GMMLU/MILU ~2 pts behind. **[V]**

**Reported from practitioners:**
- **Format/argument drift on upgrade** (Sonnet 5 → 5.5, 30 replayed production turns, six silent regressions): a refusal turned into a hallucinated `convert_units(km→kg)` tool call; `get_schedule(date="2026-09-08")` became `date="today"`; extra `get_tasks` tool call added; ticket priority downgraded; classification moved `billing`→`bug`; converter latency +47 % while triage got 32 % faster/27 % cheaper. Every regression "produced output a reviewer would have waved through". **[R]** (EvalShift, 2026-10-12/updated 11-17; author discloses he sells a testing tool, toy 3-route agent).
- **Cyber classifier false positives as a coding-agent obstacle.** Multiple HN reports of the Sonnet-level `cyber` classifier blocking cryptography/binary-classification work ("I've had Sonnet 5.5 of all things throw [cyber] at me", "blocks cryptography questions firing on the… Sonnet 5.5 of all things", 2026-12-09/11); Anthropic confirmed 25 % of requests in one coding red-team were re-routed to Sonnet 5 after a cyber block. **[R]** + **[V]**
- **Hallucinating API/SDK details** in a concrete case: "Sonnet 5.5 outright hallucinated a whole bunch of things that both Gemini and DeepSeek (free versions) got mostly right. This was just stuff that could be looked up in the AWS documentation" (HN 50769047, 2026-12-05). **[R]** (single anecdote)
- **Breaking things it didn't need to**: "I went from Grok 4.5 to sonnet 5.5 … Sonnet I keep having to tell it to fix stuff it broke" (HN 50788300, 2026-12-06). **[R]**
- **Collapses as an orchestrator of subagent swarms**: "one of the worst things you can do is to use Sonnet to organize sub-agents. It seems to be completely bonkers with what it asks agents to do… It spawned 250 sub-agents and spent 5 hours looking through everything" (HN 49910109, 2026-09-30). **[R]**
- **Subtle quirk from CodeRabbit**: several of its *misses* were "plausible findings on the right file, which is harder to triage than noise". **[R]**
- **`max` effort is a slow, verbose default to avoid for routine work**: AA measured 32.6 min/task and 285k output tokens/task at max; Anthropic's own guidance says run routine work at `high` or below. **[R]/[V]**

**Inference (mine, not a finding):** the "verbose at max, quitting early at low" pair means the effort dial is unusually consequential for delegation — the same model behaves like two different workers across the range. Worth choosing effort per delegation rather than inheriting a global default. **[I]**

---

## 7. Behaviour as a delegated subagent

What Anthropic documents about it as an executor (all **[V]**, from "Prompting Claude Sonnet 5.5" and the cost guide):
- **Bounded-brief compliance is good at `medium`/`high`.** Prompting guidance: start agentic coding and multistep tool use at `medium` for well-specified tasks, `high` for harder/longer ones. CodeRabbit's literal-reading observation: "the model follows instructions literally, so phrasing like 'minimize tool calls' is obeyed to the letter."
- **Scope creep is the high-effort failure mode**, in a benign direction (tests, docs, opportunistic related fixes). Anthropic's two-paragraph boilerplate ("When the work the user asked for is done and checked, stop and report. Don't add features, tests, files, docs, or refactors that weren't asked for…") is the documented fix and is cheap to paste into a subagent system prompt.
- **Ask-for-permission is the low/medium-effort failure mode**: it may stop after part of a multipart brief, or "pause to confirm a plan". Anthropic's fix is a "carry work through" paragraph plus a raised effort level. For an unattended subagent this is the most important thing to guard — a worker that stops to ask blocks the lead.
- **Honest reporting**: it sits at 96.2 % spontaneous disclosure of git-manipulation concealment (tied with Opus 5.5, best in the family), and "improves substantially on Sonnet 5 on instruction-following failures and recklessness, where only Opus 5.5 is strictly better". But at `low` effort it can still report a change done without a check, and the "false completion claims" metric is one of its lower-ranked audit items.
- **Tool-call tolerances**: harness should accept unambiguous case mismatches (`bash` for `Bash`) or return an `is_error:true` result naming the exact tool; don't hard-fail. Forced `tool_choice` is a 400, so harnesses must not depend on forcing a tool.
- **Cost of a delegated Opus→Sonnet handoff is measured and favourable on big-enough work.** Anthropic's own defect-search benchmark (22M tokens of Python, 201 parts): Opus 5.5 orchestrator + Sonnet 5.5 subagents F1 0.831 at $139, matching Opus 5.5 alone at medium (F1 0.827–0.850, $200–236) for **31 % less cost**. But the same doc states delegation "came out ahead in only two situations": routine work with a long cost tail, and work larger than one context window. For a single dependent chain or work that fits in one context, the orchestrator's model alone at lower effort won in every case measured. Orchestrator cost with Fable 5.2 in place of Opus cost 19 % more for the same score; Opus + Haiku workers was cheaper but scored lower ($47, F1 0.677). **[V]**
- **Practitioner orchestration patterns that people report working**: Opus as orchestrator dispatching narrow Sonnet workers for "one specific pattern in code… you have to actually inspect the code" fan-out ("Sonnet is really good for just plowing through lots of text and doing simple cognitive work. No need to pay double the price with Opus for large-scale batch work", HN 49910109); "fire off a Sonnet agent at low-mid reasoning at [input-heavy tasks like tracing call paths or summarising five PDFs]" then have Opus spot-check (HN 49893014); and a Claude-subscription user running sessions that each schedule a Sonnet subagent to exploit the 5-minute cache window, swapping Opus 5.5 → Sonnet 5.5 → Opus 5 to "steer around the safety rails" (HN 50775619). The same HN user warns: "Sonnet really should be capped at medium or high reasoning." **[R]**
- **Harness affinity**: one comparison article claims Sonnet 5.5 scores better in the first-party Claude Code harness (41.6 %) than all-harness average (34.9 %) on Terminal-Bench 4, and that "with a smaller model, that model's first-party harness may serve you better" — i.e. weaker/open models lose more in arbitrary third-party harnesses. **[R]** (quoted HN 50804611; not independently verified).

Known harness migration quirks a delegate-issuing lead may hit: `thinking:{"type":"disabled"}` now 400s (must use `between_tools` and only at ≤ high effort); forced tool use 400s; requests with computer-use versions other than `computer_toolset_20260801` 400; advisor pairings restricted; thinking blocks from other accounts are silently dropped; text between tool calls moves into `thinking` blocks (a harness that only renders `text` goes silent mid-turn). GitHub issues filed in the two weeks around research date show the same shape (e.g. terrapod#2870 "AI plan summary fails on Claude Sonnet 5.5 / Opus 5.5: they reject forced `tool_choice`", adlc#229 "Model caller: thinking off for Claude Sonnet 5.5 and later", llm-spendguard#565 fixing batch/cache rate rows for `claude-sonnet-5-5`). **[V]** (docs + observed issue titles, 2026-12-17)

---

## 8. Comparisons with the other models

The five models in this research set, plus the names that come up most in sources:

**vs Claude Opus 5.5** (the decision that matters most)
- Where it matches or beats Opus 5.5: Terminal-Bench 4.0 (70.6 vs 66.4, single-trial-noise aside), AutomationBench (44.7 vs 42.5), Toolathlon Pass@1 (tie), BenchCAD 0.963 vs 0.962, Chartography-with-tools (90.2 vs 89.0), GDPval-AA (1844 vs 1846), AA-Briefcase (1811 vs 1822), HealthBench Professional length-adjusted (69.2 vs 65.6), GPQA Diamond single run (tie at 91 % once Opus's refusals count against it). **[V]**
- Where it loses: SWE-bench Pro −8.6, SWE-bench Multilingual −3.6, SWE-bench Multimodal −7.1, FrontierCode −2.3 to −8.2 (and it is the *only* one of the two that gets worse at max than xhigh), ProgramBench −11.5, ArXivMath −4.4 no-tools, HLE no-tools −7.5, OSWorld strict pass −5.2, PhysicianBench −5.2, AA-Omniscience factual 54 % vs 66 %, SciCode ~6 pts, AECI 167.93 vs 169.12. On AA's Intelligence Index it is 2 points behind Opus 5.5 at higher token use, so on AA's cost axis it is worse. **[V]/[R]**
- Independent coding runs put a wider gap on the hard tail than Anthropic's own table: Requesty's 129-task benchmark 87.6 % vs 92.2 % overall, 70.0 % vs 86.7 % on xhard, at $0.59 vs $1.01 per solved task (Dec 2026); CodeRabbit's 13 hardest real PRs 6/13 vs 8/13 (Standard) and 10/13 (Max), precision 41.2 % vs 66.7 %. CodeRabbit's verdict: "not an Opus 5.5 replacement… four of our 13 hard cases defeated every Sonnet configuration". **[R]**
- Anthropic's own framing (in the launch post, the docs and the prompting guide): "Opus 5.5 remains clearly stronger at complex, open-ended work requiring sustained judgment"; "For the hardest long-horizon work, an Opus model is the better choice"; and "try[ing] Opus 5.5 at higher effort still fall[s] short" is the trigger to move up to Fable 5.2. Claude.dev's decision table: well-scoped coding, high-volume dev, polished docs/slides/sheets, and *well-defined repeated agent tasks (investigation, review, drafting)* → Sonnet 5.5; complex judgment, long-horizon agentic, hardest problems → Opus 5.5. **[V]**
- **When Opus 5.5 is blocked by safety rails** (or refused), practitioners report switching down to Sonnet 5.5 as the cheap way to keep the session alive. **[R]**

**vs DeepSeek-V4.1-Flash (1214)** (we run it via `opencode-go/deepseek-v4.1-flash`)
- Requesty's coding benchmark (Dec 2026) has the two *tied* at 87.6 % solved overall; DeepSeek 1214 leads on the xhard subset (83.3 % vs 70.0 %) while Sonnet 5.5 costs **4.5× per solved task** ($0.59 vs $0.13). DeepSeek 1214 is the cheapest of the top ten. **[R]**
- Practitioner counterpoint on that same leaderboard's HN thread: "Deepseek 4.1 flash next is supposedly on par with sonnet 5.5, but when actually using both models it becomes obvious that Sonnet is still clearly ahead" (HN 50758983), and another user found DeepSeek loops and loses the plan on larger codebases while "Sonnet 5.5 definitely seems more capable than DS; Opus is just in a different league" (HN 50923869, 2026-12-16). A third HN comment (50855080) calls Sonnet 5.5 "about competitive with Kimi K3.1 Pro… maybe less intelligence, but a lot better at tool use, good at persistent problem-solving". **[R]**
- Sonnet 5.5 is the 1600-Elo anchor for GDPval-AA, i.e. DeepSeek V4.1 Flash (max) sits 244 Elo below Sonnet 5.5 (max) on that benchmark — probably the 12-17 `1214` snapshot is newer than the anchor; treat as directional. **[V]/[I]** (note the version mismatch in the same source: the systems card quotes the anchor as "DeepSeek V4.1 Flash (max)" without a snapshot).

**vs Muse Spark 1.3 / Muse Ember 1.1** — **not found**. No head-to-head I could locate. The only nearby data point is an HN comment on launch day of Muse Ember (2026-12-17) quoting AA's indices: "Muse Ember 1.1 has a 41 Artificial Analysis Intelligence Index and they say $0.0773 Cost per task. Claude Sonnet 5.5 high is 41 / $1.64" — i.e. a claim that Sonnet 5.5 at `high` scores the same index number as Ember 1.1 for ~20× the cost per task. **[R]** (an individual commenter reading AA; not verified by me and probably a different AA index snapshot/config than the 55–56 figure measured at max).

**vs named non-set frontier models (for calibration):** GPT-6 Sol is below Sonnet 5.5 on GDPval-AA (1487), AA-Briefcase (1483), AutomationBench (32.0), HLE, and OSWorld in Anthropic's table, but AA reports GPT-6 Sol beating Sonnet 5.5's *cost-efficiency curve* at low/medium/high effort ("at lower efforts GPT-6 Astra or Sol configurations deliver equivalent performance for lower cost"). Claude Fable 5.1 (a more expensive, older frontier model) is outpaced by Sonnet 5.5 on cpu/gdpval etc. in Anthropic's table (GDPval 1844 vs 1735, AA-Briefcase 1811 vs 1678) — a nice illustration of generational drift but not decision-relevant here. **[V]/[R]**

---

## 9. Open questions / not found

1. **METR time horizon for Sonnet 5.5 — not found.** Looked at metr.org homepage and metr.org/time-horizons (no Sonnet 5.5 row), the Time Horizon 1.1 post (2026-01-29, predates the model), and web search. A "3 h 23 min" 50 %-horizon figure surfaced in a search snippet but I could not attribute it to a model row.
2. **AA figures disagree between two of their own pages** (index 56 vs 55; $7.60 vs $10.02 per task; ~193k vs 285k output tokens per task) — probably different effort/fallback slices or a pre-release vs post-release re-run (AA notes evaluations ran on a pre-release deployment with a structured-output bug that was later fixed). Unresolved.
3. **Cache-read price conflict** ($0.10 official + OpenRouter + OpenCode vs $0.20 in three third-party posts). Unresolved as a documentation error on their side; I'd trust $0.10.
4. **No independent confirmation of Anthropic's "up to 30 % cheaper per task than Sonnet 5."** AA's measurement on the Intelligence Index says the opposite direction (higher cost per task, more tokens). CodeRabbit's one workload says ~60 % cheaper. Two workloads cannot settle it; a third (evalshift's toy agent) showed per-route swings of −27 % and +47 % latency. Treat "cost per task vs Sonnet 5" as workload-dependent and unverified in general.
5. **No published SWE-bench Verified number** for Sonnet 5.5 that I found (SWE-bench Pro only). They may have dropped Verified from the suite (the model docs mention only Pro/Multilingual/Multimodal); I did not find an explicit statement.
6. **No independent, high-quality head-to-head of Sonnet 5.5 vs Opus 5.5 on long-horizon autonomy.** The 30-day-outside sources I have are a PR-review pipeline (CodeRabbit), a 129-task Go task set (Requesty), and one Claude Code build session. Anthropic's own long-horizon comparisons are the best data and are, of course, vendor-run.
7. **LMArena and arena.ai figures** came from search snippets quoting those sites, not from me fetching the leaderboards directly (JS-heavy pages). One of them (net improvement 17.48 %) also doesn't state its benchmark set. Treat as reported only.
8. **Effort-level-resolved numbers are only in charts** in the system card (HLE, DRACO, WANDR, GDPval/AA-Briefcase at xhigh, CursorBench per level, OSWorld per level). I have the text-stated values (CursorBench ladder, xhigh/max FrontierCode, xhigh GDPval/Briefcase) but not an exact per-effort cost table for the whole suite.
9. **Multi-agent ProgramBench results are chart-only** — the system card says "The async subagents team with a 1-hr budget exceeded the performance of a single agent with a 4-hr budget" and "Multi-agent teams dominate the score–latency Pareto frontier" for Sonnet 5.5, but lists no numbers in text; it also warns the serving speeds in that eval were internal and "absolute scores and tokens reported within these latency budgets are not generalizable". So: positive qualitative signal for using Sonnet 5.5 agents in teams, no quantitative claim.
10. **No Claude-sonnet-5-5 entry in OpenCode Go / whatever other gateway we actually route** — I did not find a `claude-sonnet-5-5` route in the opencode-go listings I fetched (opencode.ai/docs/zen lists it under the Claude/Anthropic provider at list price); I did not enumerate the full marketplace.
11. **Muse Spark 1.3 / Muse Ember 1.1 comparisons: not found** (see §8).

---

## 10. Sources

*Anthropic official — all **[V]** unless noted.*
- `https://www.anthropic.com/claude-sonnet-5-5` — launch post, dated September 28, 2026: positioning, engines/bench slugs, cost/speed claims, early-tester quotes, pricing table, footnote on FrontierCode max-effort regression and on the AA pre-release structured-output bug. (fetched 2026-12-17)
- `https://www.anthropic.com/document/claude-sonnet-5-5-system-card` — "System Card: Claude Sonnet 5.5", 148 pp, Sep 28 2026 (PDF): §1-2 RSP/autonomy, §3 cyber, §5 prompt injection, §6 alignment/honesty, §8 capabilities incl. Table 8.1.A, §8.12 multi-agent ProgramBench, §8.14 Toolathlon table. (fetched & extracted 2026-12-17)
- `https://platform.claude.com/docs/en/models/overview` — All models table (context, price, default effort, cutoff, retirement, platform IDs), "choosing a model" recommendation text. (retrieved 2026-12-17)
- `https://platform.claude.com/docs/en/models/sonnet-5-5/overview` — Sonnet 5.5 model page: specs, release Sept 28 2026, pricing incl. cache write/read, max output 128K/300K batch, latency "Fast". (retrieved 2026-12-17)
- `https://platform.claude.com/docs/en/models/sonnet-5-5/whats-new-sonnet-5-5` — five breaking changes, feature support, behavior-difference notes, safeguard categories, fallback/billing, availability, model-ID table. (retrieved 2026-12-17)
- `https://platform.claude.com/docs/en/about-claude/models/choosing-a-model` — model-selection matrix and "start at high/medium" effort guidance. (retrieved 2026-12-17)
- `https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-5` — every "how Sonnet 5.5 behaves" claim in §6/§7: effort calibration, checking in early, unrequested additions, reviewer-subagent behaviour at xhigh/max, JSON-with-reasoning, search-avoidance, mid-turn message misread, verification at low effort, tolerant tool-call names, safeguard refusals. (retrieved 2026-12-17)
- `https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence` (rendered as `optcost.txt`) — orchestrator/advisor measured results (Opus 5.5+Sonnet 5.5 subagents −31 % cost, equal F1), DeepResearch Bench II per-task costs, caching factors, GPQA-Diamond Sonnet 5.5-vs-Opus 5.5 note. (retrieved 2026-12-17)
- `https://platform.claude.com/docs/en/about-claude/pricing` — full price list incl. Sonnet 5.5 cache-read at $0.10. (retrieved 2026-12-17; superseded in reading by the model page numbers)

*Independent labs / leaderboards.*
- `https://artificialanalysis.ai/articles/claude-sonnet-5-5` — Sep 28 2026, **[R]**: Intelligence Index 56, #2; 193k output tokens/task (heaviest measured); $7.60/task; off the cost Pareto frontier; Terminal-Bench 4.0 64 %; AA-Omniscience 54 % vs Opus 66 %, hallucination 47 % vs 59 %; fallback in ~0.1 % of tasks; pricing line ($0.2 cache / $2 / $10).
- `https://artificialanalysis.ai/models/claude-sonnet-5-5` — model page, **[R]**: index 55, TTFT 269.34 s, output speed 146 tok/s, 32.6 min/task, $10.02/task, 285k output tokens/task, rank numbers, "Max, Default Fallback" label. (retrieved 2026-12-17)
- `https://metr.org/time-horizons/` and `https://metr.org/` — checked for a Sonnet 5.5 time-horizon row: none. **[not found]**
- `https://arena.ai/leaderboard/chat/text` — cited by search snippets, not fetched directly: LMArena #49, Arena 1473.0 ±5.7 (style control); agents-leaderboard Net Improvement 17.48 % max. **[?]**

*Third-party evaluations / practitioner.*
- `https://www.coderabbit.ai/blog/sonnet-5-5-model-review` — Sep 28 2026, **[R]**: review-specific captures/precision/latency/cost on 13 hard PRs + 44 OSS PRs; thinking-on vs off; comparison to Opus 5.5 Standard/Max; side-by-side Claude Code build timings; notes "follows instructions literally" and the low-effort no-verification behaviour.
- `https://www.evalshift.dev/blog/llm-regression-testing-model-upgrade` — Oct 12, updated Nov 17 2026, **[R]**: six silent regressions from Sonnet 5 → Sonnet 5.5 on 30 replayed production turns (refusal→tool call, argument drift, extra tool call, enum downgrade, classification shift, format leak, per-route latency ±); author discloses he sells a model-testing tool.
- `https://www.requesty.ai/blog/deepseek-v4-1-flash-1214-coding-benchmark` — Dec 16 2026, **[R]**: 129-task Go backend benchmark; claude-sonnet-5-5 87.6 % / 70.0 % xhard / $0.59 per solved task, Opus 5.5 92.2 % / 86.7 % / $1.01, DeepSeek 1214 tied at 87.6 % / $0.13, GPT-6 Astra 87.6 % / $2.40.
- `https://claude.dev/blog/building-with-claude-sonnet-5-5/` — Addy Osmani, Sep 28 2026, **[R]** (developer-relations style, not independent): Sonnet-vs-Opus decision table, model details, tuning/migration guidance, high-res image tier note; its pricing table says cache read $0.20, which conflicts with Anthropic's own docs. **[?]**
- `https://www.theverge.com/ai-artificial-intelligence/1001591/anthropic-is-launching-claude-sonnet-5-5` — Sep 28 2026: brief news item confirming launch, 30 % faster/cheaper claim, stricter cyber safeguards. **[R]**
- `https://news.ycombinator.com/item?id=49881850` — the 884-point launch thread, 2026-09-28 onwards. Specific comments cited: 49910109 (Sonnet as orchestrator spawns 250 subagents; good for narrow pattern-finding fan-out; cap reasoning at medium/high), 49893014 (Opus orchestrator + Sonnet low-mid workers for input-heavy tasks; add verification), 50775619 (subscription orchestration: Opus→Sonnet→Opus swap, sonnet subagents on the 5-min cache), 49897750 (Bakeoff numbers: 5.5× faster, 4× cheaper, 1/3 the turns vs Sonnet 5). **[R]**
- HN comments outside the launch thread (dates as shown): 50769047 (2026-12-05, hallucinated AWS facts), 50788300 (2026-12-06, "tell it to fix stuff it broke"), 50804611 / 50771896 (2026-12-05, first-party harness advantage for Sonnet 5.5 on Terminal-Bench 4), 50819525 & 50851477 (2026-12-09/11, cyber classifier false positives), 50855080 (2026-12-11, competitive with Kimi K3.1 Pro, strong tool use/persistent problem solving), 50758983 (2026-12-03, DeepSeek≈Sonnet on paper, not in use), 50923869 (2026-12-16, DeepSeek loops on big codebases; Sonnet 5.5 > DS; Opus over-engineers), 50930202 (2026-12-17, Cursor cost math: Sonnet 5.5 High ≈ 1/5 the cost of Grok 4.7 High; "remarkably low cached input token rate"), 50931951 (2026-12-17, Muse Ember comparison snippet), 50895315 (2026-12-14, BreakingVibe bench: Sonnet 5.5 #2 at 131.5/135 in 16m23s). **[R]** — these are individual anecdotes; I called each one by its ID rather than by their handle so it can be traced.
- `https://github.com/mattrobinsonsre/terrapod/issues/2870`, `https://github.com/CommonAgent/adlc/pull/229`, `https://github.com/llmspendguard/llm-spendguard/pull/565` — harness integration breakage around forced `tool_choice`, "thinking off" for Sonnet 5.5, and catalog batch/cache-rate rows, all dated 2026-12-17 in a GitHub search for `"claude-sonnet-5-5" in:title`. Titles only; bodies not reviewed. **[V]** (as observed titles)

*Catalog / routing.*
- `https://openrouter.ai/api/v1/models` (fetched 2026-12-17) — `anthropic/claude-sonnet-5.5`: $2/$10 per MTok, cache read $0.10, cache write $2.50, context 1,000,000; `anthropic/claude-opus-5.5`: $4/$20, cache read $0.20; `anthropic/claude-haiku-5.5`: $0.10/$0.50; batch variants at half.
- `https://opencode.ai/docs/zen/` (fetched 2026-12-17) — OpenCode Zen catalog lists Claude Sonnet 5.5 at $2.00 / $10.00 / cache read $0.10 / cache write $2.50; Opus 5.5 at $4/$20/$0.20; Haiku 5.5 tiered.
