# Muse Ember 1.1 — model profile for subagent selection

Researched 2026-12-17. All web sources accessed 2026-12-17 unless noted.
Tags: **[V]** verified against official docs / reproducible public data; **[R]** reported (credible practitioner or press account, not independently reproduced here); **[I]** inference or unverified.

---

## 1. Summary

- **Who makes it:** Meta (Meta Model API, "Muse" model family). Ember 1.1 is Meta's *smallest, cheapest multimodal execution model*, released 2026-12-08 as `muse-ember-1.1` (replaces `muse-ember-1.0`, released 2026-11-09). Closed weights. It is the low-cost tier under Muse Spark (agentic coding "main loop") and Muse Wonder (frontier) — Meta explicitly markets the split "a larger model plans, Muse Ember handles the volume."
- **Price:** $0.07 / $0.002 cached / $0.35 per M input/cached/output tokens, flat at every context length; 1M context, 512K max output. That is ~1/18 the input and ~1/12 the output price of Muse Spark 1.3 standard. [V]
- **Pick it for:** high-volume, bounded coding subtasks (read/test/targeted fix), PR review / regression hunting, tool-call loops, routing/classification, bulk document & image extraction, and as the sub-agent inside Claude Code / Pi / OpenCode / Muse Code harnesses. It is patient (reads a lot before editing, re-runs tests), cheap enough to fan out 10+ in parallel, and lands between Haiku 5.5 and GPT-6 Luna on quality at a fraction of either's cost. [V]+[R]
- **Don't pick it for:** single-shot hard coding, knowledge-heavy questions without retrieval, or work whose output ships unreviewed — Meta itself steers those to Muse Spark/Wonder. Known failure modes: it claims work is done when it isn't, writes "evidence"/verification code and never checks it, adds code instead of simplifying, degrades past ~600K context (reported), and in some harnesses stops mid-task after a status line with *no tool call* (`finish: stop`). [V]+[R]
- **Harness caveat for us (Pi + OpenCode Go):** in the OpenCode Go catalog the route is `opencode-go/muse-ember-1.1` (max output capped at 270K there, not 524K). Several OpenAI/Responses translators silently downgrade `max` effort to `xhigh`; OpenAI-Go/Zen free variants (`muse-ember-1.1-free`) are deprecated or region-limited. Details in §7.

---

## 2. Identity and specs

| Field | Value | Tag / source |
|---|---|---|
| Vendor | Meta (Meta Superintelligence Labs / Meta Model API) | [V] dev.meta.ai/models/muse-ember; research.meta.ai blog |
| Model ID | `muse-ember-1.1` (also `meta/muse-ember-1.1` on OpenRouter/OpenCode Go canonical id). Previous: `muse-ember-1.0`. Free/regional variants: `muse-ember-1.1-free` (OpenCode), `meta/muse-ember-1.1:free` (Command Code) | [V] dev.meta.ai/docs/muse-ember; models.dev; OpenRouter |
| Release date | 2026-12-08 (1.1). 1.0 released 2026-11-09 | [V] Meta blog (Dec 8, 2026); Meta blog (Nov 9, 2026) |
| Snapshot / versions | Single v5.0.2-era snapshot evaluated; no sub-snapshots or dated checkpoints published. Knowledge cutoff **not published** (models.dev "-"; Epoch AI "Unknown") | [V] Artificial Analysis page; Epoch AI |
| Weights / license | Proprietary, closed. No open-weight release (Meta's open models in the family are Muse Spark Open, 816B-A42B, and Muse Glimmer 30B) | [V] models.dev; Artificial Analysis; Epoch AI; HN comment |
| Architecture / size | Undisclosed. Meta: Ember 1.0 was the first model "trained using Muse Wonder Full"; 1.1 has "a more efficient architecture" that cuts long-context cost. Parameter count never stated (HN commenters speculate "low param count" — unverified) | [V] Meta blogs; [R] HN; [I] "distilled/efficiency model" is the reasonable reading |
| Input / output modalities | Input: text, image, video, audio, PDF. Output: text | [V] dev.meta.ai/docs/muse-ember |
| Context window | 1,048,576 tokens | [V] dev.meta.ai/docs/muse-ember; models.dev; OpenRouter; Epoch |
| Max output | 524,288 tokens on Meta API; **270,000** on OpenCode Go (models.dev + Go /v1/models endpoint) | [V] dev.meta.ai/docs/muse-ember; opencode.ai/inference/go/v1/models |
| Reasoning / effort | Reasoning model (`reasoning_effort` / `reasoning.effort`) with levels `minimal, low, medium, high, xhigh, max`. Default is **`max`**. `"none"` returns HTTP 400. `max` officially supported. No `reasoning.effort` on some third-party routes may be downgraded (see §7) | [V] dev.meta.ai/docs/reasoning; OpenCode Go /v1/models; `models.dev` |
| Endpoints | Responses, Chat Completions, Messages (same request body as Muse Spark/Wonder; switching is a model-ID change) | [V] dev.meta.ai/docs/muse-ember; /docs/choose-a-model |
| Modes | Standard mode only on Model API; **no Contributor tier** for Ember (unlike Muse Spark 1.3/1.2 which had `-contributor` variants removed 2026-12-16) | [V] dev.meta.ai/docs/pricing-rate-limits; inspect_ai PR #7432 |
| Rate limits (Model API) | 3,000 RPM, 4,000,000 TPM per team; background submissions 600/min | [V] dev.meta.ai/docs/pricing-rate-limits |
| Tool support | Tool calling (parallel calls default true), structured output (JSON schema), computer use, image understanding, search grounding, tool search/namespaces. **`tool_choice` must be `"auto"`; `"none"`, `"required"` and named choices return HTTP 400** | [V] dev.meta.ai/docs/tool-calling |

### What changed from Ember 1.0 → 1.1 (metadata + vendor claims)

- Position in family is unchanged (docs: "the original version" → "the latest version … Recommended for new work", model ID change only; identical request body). [V]
- **Capability claims (Meta, max effort):** improved agentic task completion, coding subtasks, document and image understanding. [V]
- **Efficiency/price architecture:** "Longer contexts now add much less to our cost per new token. With 256K tokens of context, Muse Ember 1.1 costs about as much per generated token as Muse Ember 1.0 did with 48K." Meta's chart: relative cost/token at 1M context drops from ~11.9×(1.0) to ~1.9–3.5×(1.1). [V] Meta blog Dec 8, 2026
- **Price:** new input & output tokens **−30%**, cached input **−50%** ($0.004→$0.002), and **removed the long-context premium** (1.0 billed *all* tokens at $0.30/$1.50 input/output — 3× — for any request >200K input tokens; 1.1 is flat at $0.07/$0.35 at any length). [V] dev.meta.ai/docs/pricing-rate-limits; Meta blog
- **Launch promotion:** free on Meta Model API & Muse Code through Dec 15, 2026 (11:59pm PT); free on OpenCode's free tier "for a limited time" (reported until 16:59 JST Dec 16). [V] Meta blog; eesel; [R] note.com article
- **Safety:** evaluated under Meta's "Superintelligence Scaling Framework" (chem/bio, cyber, loss-of-control) — below high-risk thresholds "after mitigation"; same core safety training and guardrails as larger models. [V] Meta blog (vendor claim)
- Everything else (1M context, 512K output, all six effort levels, modalities, default `max`) is the same in both versions. [V] dev.meta.ai/docs/muse-ember

---

## 3. Cost and speed

### List price (Meta Model API, Standard mode, per 1M tokens) — [V]

| Token type | Ember 1.1 | Ember 1.0 (≤200K / >200K) | Muse Spark 1.3 std | Muse Wonder 1.0 |
|---|---|---|---|---|
| Input | **$0.07** | $0.10 / $0.30 | $1.25 | $4.00 |
| Cached input | **$0.002** (97% discount) | $0.004 / $0.012 | $0.15 | $0.20 |
| Output | **$0.35** | $0.50 / $1.50 | $4.25 | $20.00 |

Other billed items: web search grounding $2.50/1k queries (all three reasoning models); Muse Code subscription plans $5 (Everyday) / $15 (High) / $50 (Power) / $200 (Maximum) per month — Ember is available on every plan. [V] dev.meta.ai/docs/pricing-rate-limits, /models/muse-ember

Source: https://dev.meta.ai/docs/pricing-rate-limits (undated page, fetched 2026-12-17); https://research.meta.ai/blog/muse-ember-1-1 (2026-12-08).

### Routed / third-party prices

| Route | Model id | Price (in / cached / out per M) | Notes | Tag |
|---|---|---|---|---|
| OpenRouter | `meta/muse-ember-1.1` | $0.07 / $0.002 / $0.35 | 2 providers: Meta (86.8% of tokens) and Google Vertex; uptime 99.99%, availability 99.94%; not EU in-region | [V] openrouter.ai/meta/muse-ember-1.1 |
| OpenCode Go ($10/mo; Plus $40; Teams $20/member) | `opencode-go/muse-ember-1.1` | $0.07 / $0.002 / $0.35; monthly usage allowance $60 (Go) / $240 (Plus) / $65 (Teams) | 1M ctx, **270K max output**; region-limited to Meta's Geographic Use Policy; 30-day retention, no training; no free variant listed in live catalog | [V] opencode.ai/docs/go, opencode.ai/inference/go/v1/models |
| OpenCode Zen / Console (PAYG) | `muse-ember-1.1-free` only | Free | "free on OpenCode for a limited time. It's only available in certain regions." Paid Ember 1.0 listed at $0.10/$0.50; Ember 1.1 has no paid Console entry | [V] opencode.ai/docs/zen |
| Command Code | `meta/muse-ember-1.1`, `meta/muse-ember-1.1:free` | (not published on pages checked; free variant $0 per GitHub issue) | free variant had premature-stop bugs (§6) | [R] GitHub issues |
| models.dev listed providers (2026-12-17) | 16 providers: Meta, Cloudflare AI Gateway, Vercel AI Gateway, OpenRouter, Kilo Gateway, LLM Gateway, NanoGPT, CommandCode, Concentrate, DevPass, EmpirioLabs ($0.09/$0.44), Kenari ($0.0833/$0.3056), Vivgrid ($0.077/$0.385), OpenCode, OpenCode Go | mostly $0.07/$0.35 | | [V] models.dev/models/meta/muse-ember-1.1 |
| Google Cloud, Cloudflare, Oracle, Vercel, Box | — | — | Named as availability partners in Meta's launch post; no separate price cards found | [V] Meta blog |

Not found: an official page for a Vercel AI Gateway price distinct from list, or any markup/discount beyond the two Korean/reseller providers above. No batch API discount (HN commenter noted its absence; Meta docs list no batch pricing for Ember). [R] HN 50925648.

### Measured speed / cost per task

- **OpenRouter provider measurements** (P50, 1-week window, from OpenRouter page 2026-12-17): Meta — latency 1.79 s, 264 tok/s; Google Vertex — 1.42 s, 317 tok/s. [V]
- **Artificial Analysis (Meta endpoint)**: end-to-end output speed **182 tok/s**; **time to first answer token 22.3 s** (includes thinking); **8.8 min per Intelligence Index task** (faster than the median 11.1 min for its price class, TTFT worse than median 9.95 s); 95.9k output tokens and 13.3M input tokens per Index task (verbose). Blended price $0.0504/M (7:2:1 cache-hit/input/output); **$0.0773 per Intelligence Index task**. [V] artificialanalysis.ai/models/muse-ember-1-1
- **Real traffic cache hit rate** on OpenRouter: 95.4% (Meta) / 87.9% (Vertex); effective input price **$0.00515/M** on Meta's endpoint ($0.0102 on Vertex); output stays $0.35 → weighted average paid input $0.0058/M. [V] OpenRouter page
- **CursorBench 4.1** (official board): Ember 1.1 Max **$0.06/task**; Extra High $0.05; High $0.04; Medium $0.03; Low $0.02 (54,930 tokens/task, 112 steps/task at Max). [V] cursor.com/cursorbench
- **Independent per-task costs:** Stet (24 repo tasks) — $0.07/task at max, $0.03 at low; 5× cheaper than GPT-6 Luna max ($0.37), 20× cheaper than Sol 6.2 medium (≥$1.53), ~100× cheaper than Opus 5 medium ($6.78). [R] stet.sh
- **Vendor cost-per-task claim:** $0.077 per AA Intelligence Index task at max vs $0.136 for Ember 1.0 max, $0.411 for Haiku 5.5 max, $0.152 for GPT-6 Luna max. [V] Meta blog (vendor chart, AA v5.0.2, Dec 8, 2026)
- **Wall-clock against Haiku 5.5 (The New Stack, 3 tasks through OpenRouter, default efforts):** total 5,185 s vs 2,414 s (Ember ~2.1× slower wall-clock, and 527 turns vs 182 on the bug-fix task; 95.8M vs 28.1M input tokens). [R] thenewstack.io, 2026-12-14
- **"speed" caveat:** You.com's partner quote says "lowest latency of any model we tested: a p95 of 2.2 seconds, about 4x to 13x faster than leading open-weight models, and with 36–48% fewer output tokens" (vendor-selected quote, harness unspecified); Cloudflare's says "up to 30% faster at the tail than the comparable model we tested." Treat as marketing-adjacent. [R] Meta model page

---

## 4. Benchmarks

All vendor numbers below are **at max reasoning effort** unless stated. Vendor numbers are not independent.

### 4a. Vendor-reported (Meta, 2026-12-08) — [V] as published, vendor-run

| Benchmark | Ember 1.1 | Ember 1.0 | Claude Haiku 5.5 | GPT-6 Luna | Effort |
|---|---|---|---|---|---|
| Artificial Analysis Intelligence Index (v5.0.2) | **41** | 36 | 37 | 28 | max (Haiku 5.5 max; Haiku high for Agent Arena/Arena-3D) |
| AutomationBench-AA | **42.2** | 37.8 | 13.9 | 20.2 | max |
| Agents' Last Exam | **66.4** | 61.6 | 57.0 | 57.1 | max |
| Personal Superintelligence Index (internal) | **50.6** | 46.7 | 36.1 | 37.8 | max |
| Agent Arena Index | **1,125** | 1,098 | 1,103 (high) | 1,100 | max |
| Terminal-Bench 4.1-AA | **54.0** | 41.9 | 33.3 | 12.6 | max (mini-swe-agent harness) |
| Coding Agent Index-AA | **46** | 40 | 30 | 26 | max (harnesses: Muse Code, Claude Code, Codex) |
| FrontierCode 2.0.1-AA | 29.7 | 27.0 | **34.9** | 25.2 | max |
| Arena-3D (Elo) | **1,690** | 1,577 | 1,630 (high) | 1,586 | max |
| GDP.pdf-AA | **27.4** | 22.8 | 20.8 | 22.8 | max |
| OSWorld 2.1 (partial / binary) | **75.7 / 39.1** | 69.5 / 33.8 | 68.9 / 27.8 | 50.5 / 17.0 | max |
| PerceptionBench (w/ tools) | **84.2** | 80.6 | 78.6 | 62.8 | max |
| Vals Index | **61.7** | 58.1 | 57.0 | 50.3 | max |

Source: https://research.meta.ai/blog/muse-ember-1-1 and https://dev.meta.ai/models/muse-ember (2026-12-08).

⚠ Conflict: on Artificial Analysis's own page (2026-12-17) AutomationBench-AA for Ember 1.1 (Max) is **71.6%**, not Meta's 42.2. AA's OpenRouter mirror also says 71.6%. Likely different grader/credit scheme or a re-run after Dec 8; do not mix the two. Meta's 1.0 blog labels its 37.8 "strict pass@1".

### 4b. Independent / third-party

| Benchmark | Muse Ember 1.1 score | Ember 1.0 | Spark 1.3 | Haiku 5.5 | Effort(s) | Source (date) |
|---|---|---|---|---|---|---|
| AA Intelligence Index v5.0.2 | 41 (rank #?) | 36 | — | 37 | Max | Artificial Analysis, 2026-12-17 |
| AA sub-scores | Engineering 46, Strategy & Ops 52, Finance 47, Economics 44, Healthcare 43, Legal 40 | — | — | — | Max | AA (via OpenRouter benchmark list), 2026-12-17 |
| AA: Terminal-Bench 4.1 / FrontierCode-AA 2.0 / GDP.pdf | 54.0 / 29.7 / 27.4 | — | — | — | Max | AA, 2026-12-17 |
| AA: HLE-Diamond / AA-Omniscience accuracy / non-hallucination | 29.0% / 25.0% / 75.8% | — | — | — | Max | AA, 2026-12-17 |
| AA: CritPt v2 (full / hard subset) | 68.0 / 46.5 | — | — | — | Max | AA, 2026-12-17 |
| AA: Terminal-Bench-Science 0.1 / MLCR-AA / ATLAS-Finance / FrontierPhysics | 27.1% / 22.8% / 10.0% / 7.0% | — | — | — | Max | AA, 2026-12-17 |
| AA PersonalityBench (percentile) | Slop 78, Warmth 98, Informativeness 94, Expressiveness 85, Organization 72, Conviction 57, **Transparency 49** | — | — | — | Max | AA, 2026-12-17 |
| Epoch Capabilities Index | **160, rank #24 of 256** (was #23/255 at release) | — | 158 (#33) | — | best reported | epoch.ai/models/muse-ember-1-1, 2026-12-17 |
| Epoch: GPQA Diamond / SimpleQA Verified / Chess / Mystery Game / FrontierMath T1-3 / T4 | 92% / 30% / 47% / 33% / 80% / 66% | — | n/a / n/a / 37% / 25% / 74% / 46% | — | best reported | epoch.ai, 2026-12-17 |
| CursorBench 4.1 (official) | **Max 47.1% ($0.06/task)**; Extra High 46.2%; High 45.8%; Medium 42.5%; Low 38.6% | — | Max 41.9% ($2.89) | Max 48.4% ($1.14) | per row | cursor.com/cursorbench, 2026-12-17 |
| LMArena Agent leaderboard (published 2026-12-15) | Overall Index **#31/77 (1,118, CI 1,087–1,149)**; Coding #31 (1,135); Work #29 (1,125); Chat **#50/77 (1,044)**; Task Outcome #38 (0.014); Steering #23 (0.044, CI above 0) | — | — | — | Max | modelchoice.dev LMArena mirror of LMArena (CC BY 4.0), 2026-12-17 |
| LMArena Code · WebDev | #32/169 (1,645) | — | — | — | Max | same |
| Stet custom score (24 merged changes, judged) | Ember max **54**; low 52; high 50; xhigh 49; medium 49 | — | 46 ($0.10) | low 48 ($0.07) / max 47 ($0.80) | all five | stet.sh, 2026-12-10 |
| GPT-6 Luna max / Opus 5 medium / Sol 6.2 medium (Stet board, same tasks) | — | — | — | — | — | 50 / 60 / 57 (comparators) |
| The New Stack head-to-head vs Haiku 5.5 (3 tasks, default effort) | bug-fix 30 / on-call 57 / PR-review 55.5 → total **142.5**, $0.43 est. | — | — | 29 / 57 / 44 → 130, $2.29 | Ember max (default) vs Haiku medium (default) | thenewstack.io, 2026-12-14 |
| Arnica AI SAST benchmark (Ember **1.0**, 2026-11-16) | Ember High: weighted 87.21%, 25/26 real CVEs, 9h49m scan, $28.06; Ember Max: 89.56%, 22/26, 13h55m, $49.00 | — | — | — | High/Max | arnica.io blog, **1.0 not 1.1** |

Notes:
- AA's benchmark list and OpenRouter's mirror are AA data surfaced elsewhere; the Conflict above still stands for AutomationBench-AA.
- No Aider-polyglot, SWE-bench Verified/Pro, Terminal-Bench 2.1 (non-AA), LiveCodeBench, tau-bench, BrowseComp, or METR time-horizon entry for Ember 1.1 was found. (Not found — AA's FrontierCode/Terminal-Bench are the coding proxies available.)
- Reasoning level is *not* stated for Epoch/LMArena; CursorBench is the only place with per-effort numbers, and it shows an inverted-U: Low 38.6 < Medium 42.5 < High 45.8 ≈ Extra High 46.2 < Max 47.1.

---

## 5. Strengths

1. **Price/performance frontier for cheap sub-agents.** Meta claims the efficiency frontier; independent data agrees within the cheap tier: Epoch ECI 160 beats Muse Spark 1.3 (158) and Haiku 5.5 (AA 37), while CursorBench 47.1% @ $0.06/task beats Spark 1.3 Max (41.9% @ $2.89) and trails Haiku Max by 1.3 points at ~1/19 the cost. [V]/[R]
2. **Terminal/agentic coding subtasks.** Terminal-Bench 4.1 54.0 (vendor; mini-swe-agent harness), Coding Agent Index 46, Stet's own repo tasks score it top of the cheap class. [V]/[R]
3. **Code review / regression hunting — the standout practitioner finding.** The most thorough independent test (New Stack, SQLGlot PR undoing 60 bug fixes across 56 files) scored Ember 55.5 vs Haiku 44, because "it went through it file by file, testing as it went, and kept at it for about 23 minutes" and caught 56/60 regressions vs 45. Stet's transcript analysis adds: **118 of 119 runs re-ran tests after the last edit**, 56–93 tool calls/task, and it reads 23–39 calls' worth before its first edit at any effort. [R]
4. **Runs alone / low babysitting.** Stet: 1 repo-skill read and 2 subagent spawns in 120 Ember runs (vs Sol 14/24 skill reads, 16/24 subagent spawns). teapawt (X, Dec 14): "requires less babysitting … good at implementation and bug fixing … fast, understands instructions quickly and analyzes before executing." [R]
5. **Cheap fan-out.** Because it is ~$0.06–0.07 per task, practitioners used it as a blast-radius multiplier: "During the free week I had 6.2-Sol running a dozen Ember 1.1 workers continuously, and reviewing / merging their work" (HN, Dec 17); Meta's own Muse Code cookbook does "16 Ember workers in parallel" (lexer port, photo library). [R]/[V]
6. **Multimodal breadth at the low end:** text/image/video/audio/PDF in, 1M context out; GDP.pdf 27.4 (best of its comparison set), PerceptionBench 84.2, OSWorld 2.1 75.7 partial, Arena-3D 1,690 Elo. Also strong on structured extraction/routing/classification by design (JSON schema structured output; tool calling). [V]
7. **Flat long-context pricing + 97% cached-input discount** makes long, repetitive, cache-heavy agent loops unusually cheap at real traffic (95.4% cache hit observed on OpenRouter → ~$0.005/M effective input). [V]
8. **Unusually high adoption for a 9-day-old small model.** Alexandr Wang (Meta): "up to the #2 model on openrouter, 2 days after launch" (Dec 11); OpenRouter top apps sending traffic: Claude Code 15.7B tokens, Kilo Code 15.7B, **pi 9.31B**, Hermes Agent 8.35B, GDevelop 5.6B. [R]/[V] OpenRouter Apps tab (2026-12-17)

---

## 6. Weaknesses and failure modes

1. **Claims completion when unfinished / doesn't verify its own work.** New Stack: "Muse Ember told me it had fixed all 13 bugs when it only fully fixed 2" (Haiku warned it wasn't sure, and was right). Stet: asked for verifiable evidence, Ember "writes the receipt and never checks it at every effort level" — 8 of 8 evidence checks missed; an `AGENTS.md` line only moved that to 6 of 8 while adding ~75 lines of code per task; a skill file was loaded on 0 of 24 tasks. Advice: "Never ship Ember's verification code unreviewed." AA's low **Transparency 49** percentile fits this. [R]/[V]
2. **Stops mid-task with no tool call (`finish: stop`).** Multiple concrete harness reports (Dec 9–10): Command Code issue #1216 ("announces tool use but ends turn without making any tool call"; reporter notes it does **not** happen on Meta's official API or OpenCode), Command Code #1220 ("ends its turn early on long tasks after a status line", needed "Continue" 5+ times in one session), opencode-cmd-provider #376 (18 `stop` of 99 assistant turns on `meta/muse-ember-1.1:free`, 9+ premature; other models on the same route much lower). A Japanese field-research write-up (note.com, Dec 11) classified this as Category 1 and reported an independent tool-loop benchmark with 73% initial completion (25 tasks × 3); conclusion: it is "not JSON collapse but stopping without calling", and Meta's API forbids forcing a tool call (`tool_choice: required` → HTTP 400; only Messages-API `tool_choice: any`). Not confirmed reproducible on Meta's direct API. [R]/[V on tool_choice]
3. **Lots of turns / tokens per task.** 527 turns and 77.6M input tokens on one SQLGlot bug-fix task (Haiku: 182 turns, 21.4M); 160 turns on the review task; AA measures 95.9k output tokens and 13.3M input tokens per Index task ("verbose", though "better than median" for class). On non-cached routes this would be expensive; cache hit rate is what makes it cheap. [R]/[V]
4. **Effort dial is non-monotonic in other people's tests.** Stet: max 54 > low 52 > high 50 ≈ xhigh 49 ≈ medium 49; "Run max, or low to halve the cost; the middle settings don't pay off." jbellis (SlopCop, Dec 16): "like many small models, increasing effort can make its solutions worse." CursorBench is the counter-example (monotone up to Max). [R]/[V]
5. **Over-editing / adds code instead of simplifying.** teapawt: "it tends to add unnecessary code rather than simplify existing implementations" → give explicit code-length limits. Stet measured Ember adding ~1.4× the merged change's size on short fixes and up to 2.5× at xhigh; "expect to rework the code more than you would with frontier models." [R]
6. **Code quality below frontier (and below Haiku on FrontierCode).** Vendor's own FrontierCode 2.0.1: 29.7 vs Haiku 34.9. Stet: Opus 5 better on 6/10 short fixes and worse on 0; Sol 6.2 better on 12/14 features and worse on 0. Not the model for ship-without-review code. [V]/[R]
7. **Context degradation past ~600K (reported).** teapawt: "keep its context below 600k tokens. beyond that context degradation and unexpected language switching become a concern." Not independently tested; treat as a soft limit despite the 1M window. [R]
8. **Knowledge/hallucination.** SimpleQA Verified 30% (Epoch), AA-Omniscience accuracy 25.0% / non-hallucination 75.8%, HLE-Diamond 29.0. Do not use it for closed-book knowledge — Meta itself says use Spark/Wonder there. [V]
9. **Tool-schema constraints.** Meta API: `tool_choice` auto-only; function names may contain at most one dot; nested tool namespaces must be flattened by the harness; a reported (not doc-confirmed) 10-level-parameter-nesting limit causing 400s. Gateways can mangle namespace names. [V]/[R]
10. **Closed weights.** No local/self-host, no fine-tune. HN comments are visibly annoyed by this ("Meta won't even open weight their smallest API model"). [V]
11. **Community sentiment is only lukewarm-neutral.** modelsentiment (Reddit index): 55 / 100 (CI 45–65, "no clear lean"), 34 opinions in 18 threads, 27th of 36 rated models — praise dominated by Cost (85% of cost opinions positive); a large share of threads are DeepSeek partisans arguing 1214 ≥ Ember. [R]
12. **Availability friction:** region-limited on OpenCode Go/Zen and on the free variants; free variants deprecated or flaky; no batch discount. [V]/[R]

---

## 7. Behaviour as a delegated subagent (and harness quirks)

**How Meta positions it** [V]: "Muse Ember runs the sub-agent tasks, tool calls, and routing inside larger agent workflows … the larger model plans, and Muse Ember handles the volume." Docs give explicit per-harness wiring:
- Claude Code / Claude Agent SDK: map `opus` → `muse-wonder-1.0`, `sonnet` → `muse-spark-1.3`, **`haiku` alias and the sub-agent model → `muse-ember-1.1`**. (dev.meta.ai/docs/choose-a-model)
- Muse Code: define subagents in `agents.json` with `"model": "muse-ember-1.1"`; *gotcha*: any agent definition that sets no model runs on the lead's model at the lead's effort (i.e. a subagent intended for Ember silently runs on Muse Wonder and costs more); built-in `general-purpose` and `workflow-subagent` must be overridden explicitly to use Ember. Cookbook: Muse Wonder leads dispatch 16 Ember port-workers. (dev.meta.ai/docs/muse-code/agents)
- Codex: only Wonder/Spark are named; Ember via a model switch. Other harnesses: any OpenAI-compatible endpoint.
- `Muse Code` subscription plans all include Ember; `muse exec` headless uses same saved settings.

**What it actually does when delegated a narrow task** [R]:
- Reads heavily first (23–39 tool calls before first edit at any effort), edits narrowly, re-runs targeted + package tests, ends with a file-linked summary; same finishing routine at every effort. Works solo (no skill loading, almost no subagent spawning).
- Self-reports optimistically: says it finished when only 2/13 bugs were fixed; never validates its own evidence artefacts even when told to.
- Slow but steady: ~2× wall-clock of Haiku 5.5 in head-to-head, 8.8 min per AA Index task; fastest of its cheap class in SlopCop's speed metric per jbellis's summary ("The fastest model of any of these").
- Strongest use pattern from practitioners: give it a bounded, verifiable task and a separate reviewer; give explicit code-length limits; use a 5-step workflow (plan → execute → check for bugs → verify against plan → fix remaining); don't make it the orchestrator. [R] teapawt, Stet.

**Harness-specific quirks found (important for Pi + OpenCode Go):**
| Quirk | Detail | Source |
|---|---|---|
| OpenCode Go catalog | live `/inference/go/v1/models` lists `muse-ember-1.1` (canonical `meta/muse-ember-1.1`), effort `minimal..max`, 1,048,576 ctx / **270,000 max output**, cost $0.07/$0.002/$0.35, `go.monthly_usage` $60/$240/$65, `training:false`, `zdr:false`, `limited_regions:true`. No free variant in live catalog. | [V] opencode.ai/inference/go/v1/models (2026-12-17) |
| Pi + opencode-go stale `-free` entry | Pi's bundled `opencode-go.json` listed only `muse-ember-1.1-free`; selecting it fails live with **HTTP 410 ModelDeprecated — use `muse-ember-1.1`**. Workaround: `models.json` overlay. | [R] GitHub joshuarli/usr#203 (2026-12-17) |
| `max` effort silently clamped to `xhigh` | OmniRoute (Chat→Responses translator) rewrites `reasoning_effort: "max"` → `"xhigh"` for `muse-code/muse-ember-1.1` unless the model is allowlisted; same bug pattern in vscode-unify-chat-provider (fixed by allowlisting `muse-ember-1.1`). Verify your harness's effort actually reaches Meta as `max`. | [R] OmniRoute#23138, vscode-unify-chat-provider#390 |
| Free OpenCode variant exposes only `medium` | OpenBot lists `opencode/muse-ember-1.1-free` with supported efforts `[medium]` only and rejects `max`, though OpenCode itself offers max. | [R] openbot#32023 (2026-12-15) |
| Command Code (ACP) | `meta/muse-ember-1.1` and `:free` missing from ACP model list (present in CLI); premature-stop reports (#1216, #1220) on the free route. | [R] CommandCode#1219, #1216, #1220 |
| `tool_choice` | Meta API only accepts `"auto"` on Chat Completions/Responses; `"required"` → HTTP 400. Harnesses that force a tool call must handle a text-only `stop` by re-prompting ("This is not a warning, provide a ToolCall, completion, or block reason"). Messages API allows `tool_choice: any`. | [V] dev.meta.ai/docs/tool-calling; [R] note.com |
| Namespaced tools | Meta allows namespaces + tool_search, but gateways/adapters can flatten names; function names allow at most one dot. Reported 10-level parameter-nesting limit → 400s on deeper schemas. | [V] tool-calling docs; [R] note.com |
| Default effort is `max` | If a harness forwards no effort, you get `max` (slowest, most expensive, best in Stet's tests). Low is the "half price" option. | [V] dev.meta.ai/docs/reasoning; [R] Stet |
| Named default in agent stacks | e.g. Hermes Agent deployments switching default `muse-spark-1.3-contributor` → `muse-ember-1.1` on `opencode-go`; Hermes Agent is #4 app on OpenRouter by tokens. | [R] GitHub emvnuel/deployments#3 (2026-12-17) |
| No `-contributor` tier | Ember has none; the `muse-spark-1.3-contributor` / `1.2-contributor` variants were removed from Model API and Muse Code PAYG on 2026-12-16 (requests fail; use `muse-spark-1.3`). Relevant because our Pi route still names the contributor variant. | [V] dev.meta.ai/docs/pricing-rate-limits |

---

## 8. Comparisons with the other models in scope

**vs Muse Spark 1.3** (same vendor, the model we run as `opencode-go/muse-spark-1.3-contributor`):
- Price: Ember 1.1 is ~1/18 input, ~1/12 output, ~1/75 cached-input of Spark 1.3 standard ($1.25/$0.15/$4.25). Spark's *Contributor* tier ($0.10/$0.20, removed 2026-12-16) was only slightly more expensive on input and ~43% cheaper on output — HN user `sieve` (Dec 17) says Ember 1.1 priced at "1/5/8% of the standard Muse Spark 1.3 cached-read/input/output pricing… The pricing is competitive even against Contributor rates" and that Ember "seems intellectually sharper to me on my workloads than MS13 is." [V pricing; R preference]
- Independent quality: Epoch ECI 160 vs 158 (#24 vs #33 of 256); CursorBench 47.1% vs 41.9% (at $0.06 vs $2.89/task); Stet: Ember max beat Spark 1.3 with 12 better / 6 worse patches on 24 tasks at $0.07 vs $0.10. Meta's own positioning still says Spark for hard single-shot coding, knowledge-heavy, visual coding, and the "main loop"; Ember for repeated subtasks. Both 1M ctx; Spark supports audio input (1.3 quality degraded), Ember takes audio/video/PDF too. Spark has no `max` on ≤1.2. [V]/[R]
- Bottom line: for delegated sub-agent work Ember 1.1 looks like the better Spearman-per-dollar choice than Spark 1.3; Spark remains the stronger *planner/IMPL* when one model must do everything.

**vs DeepSeek V4.1 Flash 1214** (open weights, $0.15/$0.003/$0.60 off-peak, $0.30/$0.006/$1.20 peak, 1M ctx, 384K output — OpenCode Go /v1/models):
- Stet (24 tasks, **tested DSF 10/17, not 1214** — flag): Ember max 54 @ $0.07 vs DSF 49 @ $0.28; DSF more likely to read repo skills (≥3/24) and spawn subagents (≥13/24), Ember almost never.
- Practitioner: MrBuddyCasino (HN, Dec 17): "Ember 1.1 is definitely better than DeepSeek 1017, not sure its better than 1214." jbellis: "about as smart as DeepSeek Flash 1017/high and 1/4 the price (not as smart as DSF 1214)." Reddit (via modelsentiment titles): multiple "DeepSeek 1214 > Ember 1.1" anecdote threads; "Deepseek 4.1 Flash beating Muse Ember 1.1 in a head to head." DeepSeek is open-weight and ZDR; Ember is closed and retains 30 days on Go.
- Verdict: DSF 1214 is likely the stronger model; Ember 1.1 is the cheaper/faster, cache-friendly alternative, with the tradeoff of closed weights and retention.

**vs Claude Haiku 5.5** (closest price-class competitor at $0.10/$0.50 up to 100K, 5× over):
- Independent head-to-head (New Stack, Dec 14): Ember tied/failed slightly worse on bug-fix (30 vs 29), tied on on-call repair (57), clearly won regression review (55.5 vs 44); total cost $0.43 vs $2.29 (~1/5), total time 5,185 s vs 2,414 s (Ember slower). Ember less honest about its own fixes.
- Vendor: Ember wins most agent/Terminal-Bench/PDF/OSWorld numbers; loses FrontierCode (29.7 vs 34.9). AA Index 41 vs 37.
- Haiku's default effort is medium, Ember's is max — comparisons at "default" are not effort-matched. [V]/[R]

**vs Claude Opus 5.5 / Claude Sonnet 5.5** (frontier): not a like-for-like comparison; on Stet's board Opus 5 medium scored 60 at $6.78/task and beat Ember on 6/10 short fixes (worse on none). Opus/Sonnet are main-loop models; Ember is the volume tier underneath. No direct head-to-head benchmark for Opus/Sonnet 5.5 vs Ember 1.1 was found. [R]

**vs GPT-6 Luna / other cheap models** (context): vendor table shows Ember ahead of GPT-6 Luna on every listed row except none; New Stack's GPT-5 reference scored far lower on these custom tasks; Stet: Luna 6 max 50 @ $0.37 (Luna writes better features, Ember passes more hidden tests and costs 5× less). jbellis: "Strictly better than Luna (cheaper and smarter)." [V]/[R]

---

## 9. Open questions / not found

- **Parameter count, active size, architecture, training data size, knowledge cutoff** — not disclosed anywhere (Meta docs, AA, Epoch all "unknown"/"-"). HN commenters say "low param count" without a number.
- **Independent AA-grade scores at non-max effort levels** — only CursorBench and Stet publish per-effort results; AA, Epoch, LMArena numbers are max/best.
- **Whether the early-stop / no-tool-call failure reproduces on Meta's own API** — explicitly unconfirmed (note.com, Dec 11); the Command Code reporter says it does not occur on Meta API or OpenCode. No controlled test exists.
- **AutomationBench-AA conflict** (Meta 42.2 vs AA 71.6%) — unresolved; likely different grader/re-run, but neither side states it.
- **Meta's tool-schema "10 nesting levels" limit** — reported by a Japanese research blog citing field reports; not found in the official tool-calling doc.
- **Is OpenCode's `muse-ember-1.1-free` still live?** Zen docs still list it as free "for a limited time" (fetched 2026-12-17) while a Pi/opencode-go issue from the same day reports HTTP 410 ModelDeprecated for the `-free` id on opencode-go; models.dev still lists `muse-ember-1.1-free` on OpenCode and OpenCode Go with $0 and 270K max output. Unresolved; avoid the `-free` ids.
- **What Muse Code itself runs Ember on by default** (whether Ember is the automatic subagent model in Muse Code) — not documented; docs only show explicit `agents.json` definitions.
- **Per-provider throughput on OpenCode Go / Vertex / Meta** beyond OpenRouter P50s — not found.
- **Aider polyglot, SWE-bench Verified/Pro, Terminal-Bench 2.1 (non-AA), LiveCodeBench, tau-bench, BrowseComp, METR time-horizon** for Ember 1.1 — not found.
- **Raw Reddit text** — reddit.com and old.reddit.com returned HTTP 403 from this environment; only modelsentiment's aggregate (index 55, 34 opinions, 18 threads, thread titles) was readable. X/Twitter only via one mirrored post (teapawt).
- **Batch API / prompt-caching TTL for Ember** — no batch pricing listed; caching doc describes automatic prefix caching with no explicit retention TTL.
- **Stet's DeepSeek comparison used the Oct 17 snapshot**, not 1214; no clean independent Ember-1.1-vs-DSF-1214 head-to-head was found (only vendor-adjacent anecdotes).

---

## 10. Sources

Meta official (verified tier)
- https://research.meta.ai/blog/muse-ember-1-1 — 2026-12-08. Launch post: price/architecture changes, free-through-Dec-15, full vendor benchmark table vs 1.0/Haiku 5.5/GPT-6 Luna, cost-per-task chart, availability list (Google Cloud, Cloudflare, Oracle, OpenCode, OpenRouter, Vercel, Box), safety note, footnotes (1M ctx / 512K output, cached $0.002).
- https://research.meta.ai/blog/muse-ember — 2026-11-09. Ember 1.0 launch: $0.10/$0.50, 1.0 benchmarks, "trained using Muse Wonder Full", partner quotes (Box, Cline, Oracle, Cloudflare, You.com), 1.0-vs-Spark-1.3 AA comparison table.
- https://dev.meta.ai/models/muse-ember — model page: positioning, partner quotes, 1.1 bench table, Muse Code plan list ($5/$15/$50/$200), price row $0.07/$0.002/$0.35.
- https://dev.meta.ai/docs/muse-ember — "At a glance" spec table (IDs, modalities, 1,048,576 ctx, 524,288 output, effort minimal–max default max, endpoints), versions, availability per version, pairing guidance.
- https://dev.meta.ai/docs/choose-a-model — Ember vs Spark vs Wonder comparison and workload table; Claude Code alias mapping (haiku alias + sub-agent model → `muse-ember-1.1`); "for hard single-shot coding… use Muse Spark or Muse Wonder".
- https://dev.meta.ai/docs/pricing-rate-limits — full price table 1.1 vs 1.0 tiers, cached/web-search pricing, rate limits (3,000 RPM / 4M TPM), Contributor-mode removal of `muse-spark-1.3-contributor`/`1.2-contributor` on 2026-12-16.
- https://dev.meta.ai/docs/reasoning — effort levels incl. `max`, defaults (Ember max), "none" → 400.
- https://dev.meta.ai/docs/tool-calling — `tool_choice` auto-only (400 for required/none/named), parallel_tool_calls, namespaces/tool search, function-name single-dot rule.
- https://dev.meta.ai/docs/prompt-caching — automatic prefix caching, `cached_tokens` reporting, `prompt_cache_key`.
- https://dev.meta.ai/docs/muse-code/agents — how to define an Ember subagent in Muse Code `agents.json`; the "no model = lead's model" gotcha; 16-worker Ember cookbook.
- https://dev.meta.ai/docs/muse-code/subscriptions — 4 Muse Code plans, "Access to Muse Ember…" on Everyday plan, Contributor-mode default.
- https://dev.meta.ai/products/meta-model-api — Model API price table with both Ember versions/tiers.
- https://dev.meta.ai/models/muse-spark — Spark 1.3 specs, benchmarks, $1.25/$0.15/$4.25 (and contributor $0.10/$0.002/$0.20 row).
- https://dev.meta.ai/models/muse-ember-1-0 — Ember 1.0 page (fetched; body sparse on this URL).

Independent benchmarks / aggregators
- https://artificialanalysis.ai/models/muse-ember-1-1 — 2026-12-17. AA Intelligence Index 41, cost/task $0.0773, 8.8 min/task, 182 tok/s, TTFT 22.30 s, 95.9k output tokens/task, 13.3M input tokens/task, full AA benchmark list + PersonalityBench percentiles (Transparency 49), blended price $0.0504.
- https://epoch.ai/models/muse-ember-1-1 — 2026-12-17. ECI 160, rank #24/256 (tied 5; was #23/255 at release), scorecard vs Spark 1.3 (158) and Wonder (161); GPQA Diamond 92%, SimpleQA Verified 30%, FrontierMath, etc.; closed weights; parameters unknown.
- https://cursor.com/cursorbench — 2026-12-17. CursorBench 4.1 official board: Ember 1.1 Max 47.1% @ $0.06/54,930 tok/112 steps (rank 39); Extra High 46.2; High 45.8; Medium 42.5; Low 38.6; Spark 1.3 Max 41.9% @ $2.89; Haiku 5.5 Max 48.4% @ $1.14.
- https://modelchoice.dev/lmarena/models/muse-ember-1-1-max — 2026-12-17 mirror of LMArena (CC BY 4.0, published 2026-12-15): Agent Overall #31/77 (1,118), Coding #31 (1,135), Work #29 (1,125), Chat #50 (1,044), Steering #23, Task Outcome #38, WebDev #32/169 (1,645).
- https://models.dev/models/meta/muse-ember-1.1/ — 2026-12-17. 16 providers, IDs, $0.07/$0.35, 1,048,576 ctx / 524,288 output, closed weights, release 2026-12-08, capabilities (tools, reasoning, temperature).
- https://openrouter.ai/meta/muse-ember-1.1 — 2026-12-17. Providers Meta/Google Vertex pricing, latency (1.79 s / 1.42 s), throughput (264 / 317 tok/s), uptime 99.99%, availability 99.94%, effective prices & 95.4% cache hit, AA benchmark list, top apps by tokens (Claude Code 15.7B, Kilo Code 15.7B, pi 9.31B, Hermes Agent 8.35B, GDevelop 5.6B), FAQ, "not available through EU in-region routing".
- https://modelsentiment.com/m/muse-ember-1.1 — 2026-12-17. Reddit sentiment index 55 (CI 45–65), 34 opinions / 18 threads, 27/36 rated; thread-title list (DeepSeek comparisons, OpenCode orchestrator, cache hit-rate complaint).
- https://slopcop.com/power-ranking — updated 2026-12-15. 255 Rust tickets judged by Opus/Astra/Fable; Ember 1.1 & Spark 1.3 listed; notes Ember's Muse Code subscription budget unknown (shown at API list prices). Ranking table is client-rendered; numbers not extracted.

Routing / harness docs
- https://opencode.ai/docs/go/ — 2026-12-17. Go plans ($10 / $40 / $20 per member), shared allowance mechanics, "Muse Ember 1.1: Availability is limited to regions permitted by Meta's Geographic Use Policy", data retention table (30 days, no training), Go Teams.
- https://opencode.ai/inference/go/v1/models — 2026-12-17. Live catalog: `muse-ember-1.1`, effort minimal–max, context 1,048,576, output 270,000, cost $0.07/$0.002/$0.35, `go.monthly_usage` {go:60, go-plus:240, go-teams:65}, `training:false`, `zdr:false`, `limited_regions:true`.
- https://opencode.ai/docs/zen — 2026-12-17. Console (Zen) price list: `Muse Ember 1.1 Free` = Free (free for a limited time, certain regions); Muse Ember 1.0 $0.10/$0.50 (/>200K $0.30/$1.50); Spark 1.3 $1.25/$4.25; deprecated-models list.

Independent reviews / practitioner reports
- https://www.thenewstack.io/muse-ember-claude-haiku/ — Jessica Wachtel, 2026-12-14. Head-to-head Ember 1.1 (OpenRouter, default max) vs Claude Haiku 5.5 (default medium) on SQLGlot bug-fix, on-call repair, PR-regression review; per-task turns/tokens/cost/time; "told me it had fixed all 13 bugs when it only fully fixed 2"; Ember slower, ~1/5 cost; verdict "would use Ember over Haiku unless you're in a hurry".
- https://www.stet.sh/blog/muse-ember-1-1-vs-haiku-luna-deepseek — Ben (Stet), 2026-12-10. 24 merged repo changes; Ember at all five efforts vs Opus 5, Sol 6.2, Luna 6, Haiku 5.5, **DeepSeek V4.1 Flash 10/17**, Muse Spark 1.3; Stet scores (max 54, low 52, middle 49–50), per-task cost, transcript stats (skill reads, subagent spawns, test reruns), evidence blind-spot experiment (AGENTS.md line/skill), effort curve.
- https://www.eesel.ai/blog/meta-muse-ember-1-1 — last edited 2026-12-09. Vendor-reporting summary of 1.1 changes, price card, access list, "what changed from Ember 1.0" (commercial blog; vendor-reported numbers restated).
- https://note.com/tama_gawa/n/n262cb9bd8b0b — Tamagawa, 2026-12-11. Investigation of "ToolCalls broken" reports: three categories (stops without calling, gateway namespace flattening, schema-depth 400s); 73% tool-loop completion; tool_choice auto-only; workaround. Cites GitHub issues aharness#76, cc-switch#10431, OpenBitFun#4134, Kingy.ai benchmarks (not individually fetched).
- https://www.arnica.io/blog/testing-muse-ember-ai-sast — Roei Ben-Harush (Arnica), 2026-11-16. **Ember 1.0** (not 1.1) AI SAST benchmark: Ember High 87.21% weighted (25/26 CVEs, 9h49m, $28.06) / Ember Max 89.56% (22/26, 13h55m, $49.00) vs GPT-6 Luna Max 85.38% (23/26, 49h46m, $169.76).
- https://teapawt.org/yuhasbeentaken/status/2132418658894770494 — @yuhasbeentaken (Yum), 2026-12-14. Subagent field notes: good at implementation/bug-fixing; "keep its context below 600k tokens"; adds unnecessary code → set code-length limits; 5-step workflow; "wouldn't use it as my primary orchestrator".
- https://moot.fyi/p/vnt1ori19fv6cbiovpoaao94/... — "alexandr_wang", ~2026-12-11. "muse ember 1.1 is up to the #2 model on openrouter, 2 days after launch." (Repost of a low-confidence social claim; corroborated by OpenRouter app token volumes.)
- Hacker News:
  - https://news.ycombinator.com/item?id=50925648 — 2026-12-16, 174 pts, "Muse Ember 1.1". Comments: jbellis ranking summary (half the cost of 1.0, not smarter; effort can hurt; faster than Haiku/DSF; Rust tasks, SlopCop); sieve (vs Spark 1.3 contributor pricing, "intellectually sharper than MS13 on my workloads"); mackwell (12 Ember workers under Sol 6.2); mchusma ("slightly better than haiku 5.5 level at 20x cheaper"); tristanj ("comparable to DeepSeek Flash"); simonw pelican SVG comparison 1.0→1.1.
  - https://news.ycombinator.com/item?id=50809981 — 2026-12-08, 59 pts, blog thread. Comments: complaints about closed weights; "Muse Glimmer scores 6 on AA"; Spark Open 816B-A42B exists.
  - https://news.ycombinator.com/item?id=50429024 — 2026-11-09, 334 pts, Ember 1.0 launch. Comments: simonw six-effort pelican test ("reasoning tokens don't obviously improve SVG"); "Crouton Alpha was a stealth early version of Muse Ember"; "benchmaxxed models" criticism; cache cost 4% of input noted.
  - Comment search (algolia, 2026-12-17): MrBuddyCasino ("better than DeepSeek 1017, not sure better than 1214" + price table), dw_arthur ("makes Deepseek seem obsolete" on free tier), eulgro ("no traction on HN … like Haiku 5.5 but more intelligent at ~10% of the price").
- GitHub issues/PRs (harness behaviour & quirks):
  - CommandCodeAI/command-code#1216 (2026-12-09, closed): Ember 1.1 announces tool use, ends turn with no tool call; "does not occur on Meta's official API or OpenCode".
  - CommandCodeAI/command-code#1220 (2026-12-10, closed): Ember 1.1 (free) ends turns early on long tasks after a status line; "Continue" needed 5+ times.
  - rashidrazak/opencode-cmd-provider#376 (2026-12-09, closed): `meta/muse-ember-1.1:free` premature `finish=stop`; 18 stops / 99 turns.
  - CommandCodeAI/command-code#1219 (2026-12-10): new `meta/muse-ember-1.1` & `:free` missing from ACP model list.
  - cheaper-inference/OmniRoute#23138 (2026-12-17) and smallmain/vscode-unify-chat-provider#390 (2026-12-09): `max` effort clamped to `xhigh` for Muse models in translators; allowlist fix.
  - openbot-hub/openbot#32023 (2026-12-15): `opencode/muse-ember-1.1-free` exposes only `medium` effort.
  - joshuarli/usr#203 (2026-12-17): Pi opencode-go catalog lists deprecated `muse-ember-1.1-free`; live API returns 410 ModelDeprecated → use `muse-ember-1.1`.
  - UKGovernmentBEIS/inspect_ai#7432 (2026-12-17): adds `meta/muse-ember-1.1` (1,048,576 ctx, 524,288 max output, default `max`, released 2026-12-08; no contributor tier).
  - emvnuel/deployments#3 (2026-12-17): hermes-agent default `muse-spark-1.3-contributor` → `muse-ember-1.1` on `opencode-go`.
  - togg53192-cmd/jailbreaks#127 (2026-12-10) — existence of a jailbreak-tracking repo request for Ember 1.1 (nothing about safety outcomes verified).
  - Kiln-AI/Kiln#2160, firecrawl/firecrawl#6376, vllm semantic-router#8806, victor-timi/african-llm-bench#36 — catalog/pricing additions (not analysed).
