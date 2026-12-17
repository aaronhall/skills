# Muse Spark 1.3 — research report for subagent selection

**Research date:** 2026-12-17. **Route in question:** `opencode-go/muse-spark-1.3-contributor` in Pi.
**Evidence labels:** **[V]** verified in official vendor docs / reproducible local config / measured by named third party; **[R]** reported (press, practitioner, GitHub issue, third-party aggregator; may be unaudited); **[I]** inference/interpretation by the author, not a fact. Citations are `[S#]`; full URLs and dates are in §10. Unless a claim has a date, it was read on 2026-12-17.

**Version/snapshot warnings up front.**
- Meta publishes no snapshot hash or exact build ID for `muse-spark-1.3`; the model IDs are aliases for the 2026-09-02 release. Third-party cards use their own internal variant IDs (e.g. AA's "Muse Spark 1.3 (Max)" `9999672c-b687-4026-9c15-5cef02ff53bb`) [S36, S69].
- Benchmark numbers for Spark 1.3 come from at least four different things that are not comparable: (a) Meta's own `max`-effort vendor table, (b) Meta's own `xhigh` numbers, (c) Artificial Analysis at several *index versions* (v4.1.1 → v4.2 → v5.0.1; the score falls 62 → 53 → ~37 without the model changing), and (d) other harnesses (Vals AI, Terminal-Bench 4.x, Kingy, Stet). Every table below states the setting and source.
- The hottest operational fact: **Meta shut down the `-contributor` model IDs for Model API and Muse Code pay-as-you-go on 2026-12-16 at 8am PT.** Some listings (including OpenCode's Go console page and Pi/OpenRouter catalog entries) still show the ID; see §2.4.

---

## 1. Summary

1. Muse Spark 1.3 is **Meta Superintelligence Labs' proprietary, closed-weight, multimodal reasoning model**, released 2026-09-02 as the fourth Spark release in five months (Spark 1.0 April → 1.1 July → 1.2 August → 1.3 September) [S1, S18, S19, S20]. It is not an open-weights model; the separately released Muse Spark Open (2026-10-15, 816B/42B MoE, custom Muse Model License) is a different artifact [S26, S27].
2. **`-contributor` was not a different model.** It was the same checkpoint at a steep discount in exchange for permission for Meta to train on prompts/files/outputs. It had `max` reasoning disabled and much tighter rate limits (150 RPM / 3M TPM vs 3,000 RPM / 4M TPM) [S2, S3, S33, S34]. **Meta removed both Contributor IDs (`muse-spark-1.3-contributor`, `muse-spark-1.2-contributor`) from Model API and Muse Code pay-as-you-go on 2026-12-16; requests fail.** Contributor mode survives only on Muse Code subscriptions [S6]. Whether OpenCode Go still serves the route through its subscription is contradictory in the public record (§2.4); treat any reliance on it as an operational risk.
3. **What the model is good at:** long-context retrieval at the 512K–1M end (Meta: 98.1 on MRCR) and, at launch, price-weighted agentic/coding numbers. Meta's own `max` table leads DeepSWE v1.1 (75.4), SWE-Atlas Codebase QnA (59.4), ties Terminal-Bench 2.1 (88.8), and sits narrow-behind Claude Opus 5 on agent rows [S2, S7]. Independent read: Spark was near the frontier cluster on the old AA index (61–62), but **ranked ~9th once the index reweighted (53 on v4.2; ~37 on current v5)** and **collapsed on newer harder terminal benchmarks** (Terminal-Bench 4.x 10.6–33.3% vs 88.8% on TB2.1) [S9, S14, S15, S69, S81].
4. **Cost:** Standard is $1.25 input / $4.25 output / $0.15 cached per 1M tokens, 1M context, no long-context premium, 3,000 RPM / 4M TPM [S2, S5]. The old Contributor rates were $0.10 / $0.20 / $0.002 (12.5×, 21.25×, 75× cheaper) [S33, S34]. On 2026-12-17 the cheap Meta option is no longer Spark Contributor but **Muse Ember 1.1 at $0.07/$0.35/$0.002** [S5, S22].
5. **Reasoning ladder:** `minimal`, `low`, `medium`, `high` (default), `xhigh`, `max` (`max` Standard-only; `off`/`none` returns HTTP 400 on Spark; reasoning tokens are billed as output and count against the output cap) [S3, S4]. `max` arrived after two days of safety review (2026-09-04) and buys long-horizon score at a large token cost (AA measured 28–62% more reasoning tokens; cost per index task rose; Terminal-Bench 2.1 was actually 0.4 pt *lower* at max than xhigh) [S9, S10, S80].
6. **Practitioner verdict is split.** Fans describe a fast, obedient, cheap "workhorse" that follows repo conventions and acts like a tool; critics call it benchmaxxed, forgetful over long sessions, weak on newer hard benchmarks, and say `xhigh` can burn the whole completion budget on hidden reasoning and return no artifact [S13, S54, S55, S56, S58, S62, S63]. There are concrete harness bugs around tool schemas >10 nesting levels, encrypted-reasoning replay, cache misses, and intermittent mid-stream `server_error` [S44–S52].
7. **As a subagent:** Meta itself positions Spark for the **main loop / knowledge-heavy reasoning** and **Muse Ember for subagents and high-volume bounded tasks** [S24]. Use Spark as a worker only when its long-context/codebase reasoning or knowledge advantage matters; otherwise Ember 1.1 is cheaper, faster on some coding/tool benchmarks, and sufficient. If using Spark via Pi, use `high` by default, reserve `xhigh`/`max` for genuinely hard long-horizon work, give it explicit completion caps and output requirements, and keep the route/model ID configurable [S3, S4, S13, S39].

---

## 2. Identity and specs

### 2.1 Vendor, family and timeline

| Fact | Detail | Evidence |
|---|---|---|
| Developer | Meta Superintelligence Labs (MSL), Meta Platforms | [S1, S20] |
| Model family | Muse. Successor line to Llama; hosted models: Muse Wonder (flagship, preview), Muse Spark (agentic/coding at scale), Muse Ember (efficient execution), plus Muse Image/Video/Voice/SAM. Open models: Muse Glimmer (30B, Apache 2.0), Muse Spark Open (816B/42B, Muse Model License) | [S20, S24, S25, S26, S27] |
| Spark timeline | Spark 1.0 2026-04-08; Spark 1.1 2026-07-09 (first public Model API preview); Spark 1.2 2026-08-05 (with Muse Code); Spark 1.3 2026-09-02 | [S20, S19, S18, S1] |
| Spark 1.3 release date | 2026-09-02 (announcement date same as availability in Muse Code and Model API) | [S1, S2] |
| Subsequent Meta models | Muse Wonder 2026-10-12; Muse Spark Open 2026-10-15; Muse Ember 1.0 2026-11-09, Ember 1.1 2026-12-08 | [S20, S23, S26] |
| Open/closed | Closed weights, proprietary; no parameter count, architecture, training mix or knowledge cutoff published for Spark 1.3 | [S2, S3, S13] |
| Chief AI Officer | Alexandr Wang (public face of MSL) | [S10, S16] |

### 2.2 Model contract (Spark 1.3)

| Property | Value | Evidence |
|---|---|---|
| Model IDs | `muse-spark-1.3` (Standard); `muse-spark-1.3-contributor` (removed 2026-12-16) | [S2, S3, S6] |
| Context window | 1,048,576 tokens | [S2, S3, S39] |
| Max output | Not published on Meta's model page; Meta's own coding-agent config example uses 131,072; Pi local config uses 131,072; some aggregators list 943,718 (unverified) | [S25, S39, S41, S78] |
| Input / output | Text, image, video, audio*, PDF → text. \*Meta warns audio understanding is **not fully supported** in 1.3 and may degrade; it points audio users to Spark 1.2 or Muse Voice Transcribe. OpenRouter's modality list omits audio for 1.3 | [S2, S3, S35] |
| API surfaces | Responses, Chat Completions, Messages (Anthropic-compatible); OpenAI-SDK compatible | [S3, S25] |
| Capabilities | Tool/parallel function calling, structured output, prompt caching, search grounding ($2.50 per 1,000 queries), computer use | [S2, S3, S5] |
| Reasoning control | `reasoning_effort` on Chat Completions; `reasoning.effort` on Responses; accepted values `minimal`, `low`, `medium`, `high`, `xhigh`, `max` on Standard `muse-spark-1.3`; default `high`; `none`/`off` returns HTTP 400 | [S3, S4, S5] |
| Reasoning visibility | Reasoning tokens are generated internally, not returned in Chat Completions text; Responses API can return summaries (`reasoning.summary`), with encrypted `reasoning` items for continuation. Summaries on 1.3/1.2 have a reported bug truncating minor version numbers | [S4, S42, S48, S79] |
| Audio in Pi's mapping | Pi's `opencode-go` entry declares only `text`, `image` input and `minimal..xhigh` effort (no `max`) | [S38, S39] |
| Pricing | Standard $1.25 in / $4.25 out / $0.15 cached per 1M; Contributor (gone) $0.10 / $0.20 / $0.002 | [S2, S5, S33] |
| Rate limits | Standard: 3,000 RPM, 4,000,000 TPM per team. Contributor (old): 150 RPM, 3,000,000 TPM per team | [S5, S33, S34] |
| Data use | Standard mode: content not used to train Meta models. Contributor mode: prompts, files, context and completions could be used to train future Meta models. ZDR available to organisations through sales; OpenRouter standard route reported as 30-day retention, not ZDR | [S5, S6, S42, S62] |
| License / weights | Proprietary, hosted only; no weights | [S2, S13, S26] |

### 2.3 What changed in 1.3 vs 1.2

| Area | Spark 1.2 (2026-08-05) | Spark 1.3 (2026-09-02) | Evidence |
|---|---|---|---|
| Focus | Coding-focused update to 1.1; co-trained with Muse Code; long-horizon repo work, self-improvement loop | Agentic + coding; long-thread multitasking, instruction retention, self-knowledge, clarification, confirmation before consequential actions | [S18, S1] |
| Context / price | 1M; $1.25/$4.25 Standard | Same 1M; same prices; same rate limits | [S2, S5, S9] |
| Meta max-agent numbers | GDPVal-AA v2 1615 Elo; JobBench 61.6; OSWorld 47.6 partial/17.9 binary; DeepSearchQA 85.9; AutomationBench 38.2; MRCR 66.3/55.5; DeepSWE 55.0; SWE-Atlas 46.2; Terminal-Bench 2.1 82.9 | 1754; 64.9; 66.9/32.0; 90.3; 49.6; 98.5/98.1; 75.4; 59.4; 88.8 | [S2, S7] |
| Efficiency claim | — | ~20% fewer tool calls and ~25% fewer tokens vs 1.2 in Meta engineers' comparisons (vendor-run, not independent) | [S1] |
| Behavior claims | — | Fewer unnecessary turns, less verbose, cleaner code; asks clarifying questions, asks for help, confirms irreversible actions; better prompt-injection resistance | [S1] |
| Audio | Audio supported | Audio not fully supported/degraded; use 1.2 | [S3] |
| Safety eval | Prior report | 2026-10-23 safety report: CB pre-mitigation "high risk" not ruled out; cyber and loss-of-control "moderate or lower"; hallucination 5.09–5.74%; honesty 96.3–97.1% on MASK; sycophancy still elevated | [S8] |

### 2.4 The `-contributor` suffix and the current route status

**What it was [V]:** A **pricing/data-use tier**, not a separate build. Meta's docs: Standard IDs are "not used to improve our products"; `-contributor` IDs are "used to improve our products." Meta's pricing page defined it as "heavily discounted token pricing in exchange for permission to use your prompts and completions to train future Meta models" [S2, S33, S34]. Same 1M context, same tools/modalities, same model family; `max` reasoning was unavailable on Contributor; rate limits were much lower (150 RPM / 3M TPM) [S3, S33, S34]. Because the tier selection lived only in the model-ID string, audits need to grep configs and gateway logs for `-contributor` [S41].

**Shutdown [V]:** Meta's help article: "On December 16, 2026, the Contributor-mode variants of Muse Spark, `muse-spark-1.3-contributor` and `muse-spark-1.2-contributor`, were removed from Meta Model API, and requests to either model ID fail. This also applies when you use Muse Code with pay-as-you-go billing." Contributor mode on a **Muse Code subscription** is unaffected [S6]. Meta points users to `muse-spark-1.3` Standard or Muse Ember 1.1 [S6].

**What that means for `opencode-go/muse-spark-1.3-contributor`:** The record is inconsistent as of 2026-12-17:
- OpenCode's repo docs commit `0f99328` on 2026-12-16, titled "deprecate Muse Spark 1.3 Contributor and 1.2 Contributor", removed both entries from `goModels` and from the Go docs (including the privacy note requiring "Allow paid endpoints that train on request data") [S29]. A merged models.dev PR on 2026-12-14 marked both as `deprecated` and said "shut down 2026-12-16" [S30].
- OpenCode issue #70828 (2026-12-14) reported `opencode-go/muse-spark-1.3-contributor` failing every request with "Upstream returned 401"; a maintainer closed it as not reproducible, said a fresh request succeeded, and noted the scheduled Dec 16 deprecation [S28].
- Yet OpenCode's live Console Go page (fetched 2026-12-17) still lists "Muse Spark 1.3 Contributor — Limited regions" with an estimated 45,300 requests/5h on Go ($60/month allowance) and 90,600 on Go Plus ($120/month), and the OpenRouter, models.dev, providers.dev, and Pi catalogs still list the ID [S31, S35, S36, S37, S38, S39]. OpenCode Go is a fixed-price subscription ($10 Go / $40 Go Plus / $20 per member Teams) with shared allowances; per-model limits are expressed as a monthly dollar allowance [S31, S32].
- Pi's local `models-store.json` still fully describes the route: base URL `https://opencode.ai/inference/go/openai/v1`, API `openai-responses`, context 1,048,576, maxTokens 131,072, cost $0.10/$0.20/$0.002, effort `minimal..xhigh`, `max` mapped to null, input text+image, `sessionAffinityFormat: "openai-nosession"` [S39].

**Assessment [I]:** If the route works for this workspace today, it is working through an OpenCode Go *subscription* arrangement rather than Meta's Model API pay-as-you-go path, and the model ID is deprecated/at risk. Do not build new work on the `-contributor` ID. Test it once; keep `muse-spark-1.3` Standard (via OpenCode/Zen, Meta API, or OpenRouter) and `muse-ember-1.1` as fallbacks. Treat any 401/`model_not_found` as the expected direction of travel, not a transient retry problem.

**OpenCode Zen free tier history [R]:** OpenCode also offered `muse-spark-1.3-contributor-free` at $0 for a limited time; it was retired on 2026-10-17, and OpenCode confirmed the retirement was intentional [S53]. Do not confuse that free/Zen model with the Go subscription model.

### 2.5 How Spark relates to Muse Ember

Muse Ember is a **separate, smaller model line**, not a version of Spark. Meta: "Muse Ember is the efficient execution model in the Muse family, built for high-volume, repeated work… Pair it with Muse Spark or Muse Wonder: the larger model plans, and Muse Ember handles the volume." Meta's own "Choose a model" guide sends *sub-agent tasks, tool calls, tight loops, classification/routing, bulk image/document processing* to Ember, and the main loop/knowledge-heavy work to Spark or Wonder [S21, S24].

| | Muse Spark 1.3 | Muse Ember 1.1 |
|---|---|---|
| Released | 2026-09-02 | 2026-12-08 (Ember 1.0 2026-11-09) |
| Position | Agentic/coding at scale; lower-cost main loop; knowledge-heavy questions | High-volume execution, sub-agents, tool calls, routing, bulk media |
| Context / max output | 1,048,576 / not officially published (Pi 131,072) | 1,048,576 / 524,288 |
| Reasoning effort | `minimal`..`max`; default `high` | `minimal`..`max`; default `max` |
| Price (Standard only, no Contributor) | $1.25 / $4.25 / $0.15 cached | $0.07 / $0.35 / $0.002 cached; no long-context premium in 1.1 |
| Availability | Model API, Muse Code, OpenRouter/gateways; closed | Model API, Muse Code, Google Cloud, Cloudflare, Oracle, OpenCode, OpenRouter, Vercel, Box; closed |
| Independent scores (AA v5.0.1/v5.0.2) | 36.6–37.0 Index; Terminal-Bench 4.1 33.3%; AutomationBench-AA 57.9%; AA-Omniscience accuracy 38.0% (some cards 22.4; version differs) | 40.8–41.0 Index; Terminal-Bench 4.1 54.0%; AutomationBench-AA 71.6%; AA-Omniscience accuracy 24.97% |
| Evidence | [S2, S3, S5, S39, S66, S68, S69] | [S5, S21, S22, S23, S81, S82, S83] |

Meta's launch post for Ember 1.1 explicitly says it "works especially well as a subagent"; independent tests agree it is far cheaper and streams faster, with quality "neck and neck" in one aggregate and a real *advantage* for Ember in raw coding/agent rows (e.g. Terminal-Bench 4.1 54.0 vs Spark 33.3; AutomationBench-AA 71.6 vs 57.9) [S22, S64, S65, S81]. Spark keeps an edge in knowledge (AA-Omniscience, 38 vs 25 in one comparison), reasoning (HLE-Diamond 33.7% vs 29.0%), long context (Ember is not measured in BenchLeader's long-context domain; Spark scores 66.5 there and 83.0% on AA-LCR v1.1), and multimodal perception; it is 14× more expensive on a 3:1 blended basis ($2.00 vs $0.14/M) [S65, S66, S81, S82, S83].

### 2.6 Open-weight relations (do not conflate with Spark 1.3)

- **Muse Glimmer** — 30B dense multimodal model, Apache 2.0, released 2026-08-10, distilled from Spark, runs locally (e.g. 24GB-class hardware) [S20].
- **Muse Spark Open** — released 2026-10-15; 816B total / 42B active MoE with a 1.8B perception encoder, 1M context, text/image/video/audio in; **separate checkpoint with additional safety post-training**, weights under the **Muse Model License** (custom terms, attribution, MaaS threshold); supports `low`, `medium`, `high`, `xhigh` only (default `xhigh`), not `minimal`/`max`; not the hosted `muse-spark-1.3` checkpoint and not a substitute for its contract [S26, S27].

---

## 3. Cost and speed

### 3.1 List prices (USD per 1M tokens unless noted)

| Model | Input | Cached input | Output | Notes | Source, date |
|---|---:|---:|---:|---|---|
| Muse Spark 1.3 Standard | $1.25 | $0.15 | $4.25 | 1M, no long-context premium; 3,000 RPM/4M TPM; no-training | [S2, S5], accessed 2026-12-17 |
| Muse Spark 1.3 Contributor | $0.10 | $0.002 | $0.20 | **Removed 2026-12-16**; was 12.5×/75×/21.25× cheaper; training allowed; max effort excluded | [S2, S6, S33, S34], 2026-12-16 |
| Muse Ember 1.1 | $0.07 | $0.002 | $0.35 | 1M; Standard only; no long-context premium | [S5, S22, S23], 2026-12-17 |
| DeepSeek V4.1 Flash 1214 (list) | $0.30 peak / $0.15 off-peak | ~$0.006 (varies) | $1.20 peak / $0.60 off-peak | 1M context; 384K max output; open weights MIT; peak 01–04 & 06–10 UTC Mon–Fri | [S68, S74], accessed 2026-12-17 |
| Claude Opus 5.5 | $4.00 | $0.20 | $20.00 | 1M in / 128K out; 5% cache multiplier; released 2026-09-22 | [S72, S73, S66], accessed 2026-12-17 |
| Claude Sonnet 5.5 | $2.00 | $0.10 | $10.00 | 1M in / 128K out; 5% cache multiplier; released 2026-09-28 | [S72, S73, S67], accessed 2026-12-17 |
| Search grounding add-on | — | — | — | $2.50 per 1,000 search queries; applies to Spark/Wonder/Ember | [S5], accessed 2026-12-17 |
| OpenCode Go subscription | $10/mo Go; $40/mo Go Plus; $20/member/mo Teams | — | — | Shared allowance; Spark 1.3 Contributor listed at 45,300/90,600 est. requests per 5h and $60/$120 monthly allowance (limited regions) | [S31, S32], accessed 2026-12-17 |

**Worked arithmetic** for 100K uncached input + 20K output (list prices, no cache; not a measured task cost): Spark Standard = $0.125 + $0.085 = **$0.21**; old Spark Contributor = $0.01 + $0.004 = **$0.014**; Ember 1.1 = $0.007 + $0.007 = **$0.014**; DeepSeek 1214 peak = $0.03 + $0.024 = **$0.054** (off-peak $0.027); Sonnet 5.5 = $0.20 + $0.20 = **$0.40**; Opus 5.5 = $0.40 + $0.40 = **$0.80** (prices from table above). On a 3:1 blended basis the comparison is $2.00 (Spark), $0.14 (Ember), $0.525 (DeepSeek), $4.00 (Sonnet 5.5), $8.00 (Opus 5.5) per 1M [S65, S66, S67, S68]. Third-party calculators estimated $0.55 per index task for Spark xhigh at launch and $0.95 for max; on the later AA v5 index they estimate $2.39 per task for Spark max, $0.857 for DeepSeek 1214, $0.077 for Ember 1.1, and ~$10.0 for Opus 5.5/Sonnet 5.5 [S9, S14, S66, S67, S68, S82]. These are not comparable across index versions; use them only as order-of-magnitude.

### 3.2 Speed and latency

No first-party p50/p95 throughput or TTFT is published by Meta. Measurements:

| Measurement | Value | Source, date |
|---|---|---|
| AA output speed, xhigh (launch week) | 235.2 tok/s (VentureBeat citing AA); 182 tok/s (DataCamp) | [S10, S11], 2026-09-03 |
| AA output speed / TTFT, max | 190.1 tok/s / 18.7 s to first token | [S14], 2026-09-05 |
| AA-linked current values (via BenchLeader) | 127–135 tok/s; TTFT 20.8–22.6 s at max | [S66, S67], 2026-12-16/17 |
| OpenRouter p50 across comparison pages | 114–146 tok/s; p50 latency 2.84–3.95 s | [S69, S70, S71], accessed 2026-12-17 |
| Peer: Muse Ember 1.1 | 160–182 tok/s; ~22.5 s TTFT; 1.4–1.5× faster streams than Spark in one card | [S65, S82, S83], 2026-12-16/17 |
| Peer: DeepSeek V4.1 Flash 1214 | 233 tok/s (AA card per BenchLeader); 1.8× faster than Spark | [S68], 2026-12-17 |
| Peer: Claude Opus 5.5 / Sonnet 5.5 | 113–146 tok/s; TTFT 269–394 s at max per AA runs (long thinking) | [S66, S67], 2026-12-16/17 |

Speed is the one place where Spark clearly holds up at Standard price: it is faster to first token than max-effort Claude models and within range of much cheaper flash-tier models, though **not faster than Ember/DeepSeek** on current cards. The wide spread (114–235 tok/s) reflects date, index version, route and effort; don't quote one number as universal. [V/R]

### 3.3 Cache and data caveats

- Standard cache reads are 88% off input ($0.15 vs $1.25); Contributor cache was 98% off ($0.002 vs $0.10) [S2, S42].
- A September issue reported intermittent full prompt-cache misses on OpenCode Go Contributor (9 in 11 minutes at ~100–150K tokens, billing ~$0.010–0.013 per request) and a commenter said OpenRouter logs showed 113-token cache anomalies only on Meta (34/34 occurrences; 63% of Meta spend) [S45]. Treat this as a reported integration/caching bug that affects real bills.
- Data use is separate from retention: OpenRouter's Standard route was reported to have no ZDR endpoint and 30-day retention, while Meta states Standard is not used for training and offers ZDR to organizations via sales [S42, S62]. Contributor mode explicitly allowed training on prompts, files, context and completions [S5, S6, S33].

---

## 4. Benchmarks

### 4.1 Meta's own table (vendor-run; max reasoning unless stated)

From Meta's evaluation methodology and model page, evaluated through Meta Model API / named harnesses; competitor numbers are Meta's best-available runs or official cards, not a synchronized tournament [S2, S7]:

| Benchmark | Spark 1.3 max | Spark 1.3 xhigh | Spark 1.2 xhigh | GPT-5.6 Sol max | Claude Opus 5 max |
|---|---:|---:|---:|---:|---:|
| GDPVal-AA v2 (agent knowledge-work Elo; human=1000) | 1754 | 1709 | 1615 | 1710 | 1824 |
| JobBench (professional tool use) | 64.9 | 61.2 | 61.6 | 45.4 | 65.7 |
| OSWorld 2.0 (partial / binary) | 66.9 / 32.0 | 59.0 / 26.7 | 47.6 / 17.9 | 62.7 / 27.3 | 68.3 / 31.4 |
| DeepSearchQA (F1) | 90.3 | 89.4 | 85.9 | 93.1 | 90.4 |
| Agentic IF Index (Meta internal) | 57.8 | 55.7 | 46.2 | 60.5 | 59.1 |
| AutomationBench (pass@1, 600 workflows) | 49.6 | 48.3 | 38.2 | 46.7 | 50.3 |
| MRCR v2 256K–512K (retrieval) | 98.5 | 97.6 | 66.3 | 91.5 | n/r |
| MRCR v2 512K–1M | 98.1 | 93.1 | 55.5 | 73.8 | n/r |
| DeepSWE v1.1 (agentic coding, mini-swe-agent) | 75.4 | n/r | 55.0 | 73.0 | 74.0 |
| SWE-Atlas Codebase QnA | 59.4 | 54.0 | 46.2 | 53.5 | 52.7 |
| Terminal-Bench 2.1 | 88.8 | 89.2 | 82.9 | 88.8 | 86.7 |

Notes and provenance issues:
- Meta reports Spark 1.3 at **max** but Spark 1.2 at **xhigh**, so the generational delta mixes effort upgrades on the 1.3 side [S7, S14].
- OSWorld 2.0 uses release 08.08 for 1.3/Sol/Opus but 06.24 for Spark 1.2; cross-generation comparison is not like-for-like [S7, S13].
- Terminal-Bench 2.1 used different named coding-agent products per model, not one harness [S7, S13].
- Some launch coverage listed DeepSearchQA as 89.4 for 1.3 max (that is actually the xhigh number in the current official table); AutomationBench was listed as 49.4 in earlier copies vs 49.6 current [S11, S12 vs S2, S7]. Flagging as a version/reading discrepancy.
- Meta's own claim of ~20% fewer tool calls and ~25% fewer tokens vs 1.2 is an internal comparison not independently reproduced; it may include harness effects [S1, S41].

### 4.2 Independent and third-party results

| Benchmark / test | Score | Effort / condition | Source, date |
|---|---:|---|---|
| Artificial Analysis Intelligence Index v4.1.1 (launch) | **62** (max, limited preview); **61** (xhigh, shipping at launch) | max in preview; xhigh public | [S9], 2026-09-02 |
| AA Intelligence Index v4.2 (rescored 2 days later) | **53** max; **52** xhigh; rank 9th | max/xhigh | [S14], 2026-09-05 |
| AA Intelligence Index v5.0.1/v5 (current cards) | **36.6–37.0** max | max | [S66, S68, S69], 2026-12-15/17 |
| AA Terminal-Bench 2.1 via Vals AI (neutral harness) | 72.28%, rank 16/62 | — | [S14], 2026-09-05 |
| Terminal-Bench 4.0/4.1 reports | **10.6%** (OpenRouter/AA card, TB 4.0) to **33.3%** (TB 4.1, AA-linked comparisons); SemiAnalysis cites 33.3% for TB4.0 | max | [S15, S69, S75, S81], 2026-09-08 to 2026-12-17 |
| FrontierCode-AA 2.0 | 23.1% | max | [S36, S69], 2026-12-15 |
| Coding Agent Index-AA | 37.0 (in Muse Code) on Dec card; earlier Sept cards showed 64–68 across index versions | max | [S36, S69, S14, S80], 2026-12-15 |
| AA-LCR v1.1 | 83.0% (level with Opus 5.5 84.7, Sonnet 5.5 82.7) | max | [S66, S67], 2026-12-16 |
| GPQA Diamond (AA) | 93.5–94.1% | — | [S36, S66], 2026-12-14/16 |
| AA-Omniscience v1.1 accuracy | 22.4 (BenchLeader/OpenRouter card) vs 38.0% (MyClaw/AA v5.0.2) — conflicting snapshots | max | [S68, S81], 2026-12-11/17 |
| HLE-Diamond (AA) | 33.7% | max | [S65, S66], 2026-12-16/17 |
| LMArena | Text 1497–1498 Elo; Document Arena 1472; Code Arena 1652 | — | [S33, S59, S66, S69, S14], 2026-09 to 2026-12 |
| LMArena ranks (dynamic pool, Dec 16) | Text #9/60, Code #25/65, Agent #26/50, Document #7/13, Vision #5/35 — different pool from benchmarkalmanac's #12/349 text, #27/143 code | — | [S33], 2026-12-16; [S59], accessed 2026-12-17 |
| Kingy controlled test (66 trials, OpenRouter) | `high`: 8/9 accepted on 3 unambiguous tasks (6/6 complex tool workflows, 2/3 code patches); `xhigh`: 6/9 accepted, 0/3 code patches (two of three xhigh code runs spent 5,997 of 6,000 completion tokens on hidden reasoning); 96K contract extraction 3/3 across all profiles | `high` vs `xhigh` | [S13], 2026-09-02 |
| Stet.sh head-to-head on 24 merged changes | Spark 1.3 `high` score 46.4 (95% range 42.8–49.7) vs Ember 1.1 `low` 51.6 and `max` 54.1; overlapping ranges = no clear quality difference; Ember ~1.1× faster and 1.5–3.1× cheaper per task | high vs low/max | [S64], 2026-12-10 |
| BenchLeader aggregate (Dec 16/17) | Spark 67.4/66.9 composite; Opus 5.5 78.6; Sonnet 5.5 74.7; DeepSeek 1214 68.8; Ember 1.1 64.5 — different index, closer to "mid-tier" than launch AA | max | [S65, S66, S67, S68], 2026-12-16/17 |

**Key independent finding:** Spark's launch-week ~61–62 AA score did not survive index revision. Artificial Analysis's v4.2 reweighted toward private test sets and removed saturated GPQA; Spark fell from 3rd to 9th (53), and on current v5 cards sits around 37, behind cheaper Ember 1.1 (~41) and DeepSeek V4.1 Flash 1214 (~40.6) [S14, S15, S68, S82]. This is consistent with the "benchmaxxed" critique and with the Terminal-Bench 2.1 → 4.x collapse; do not quote the launch 62 as a current independent score [R] [S15, S58].

Small-sample / low-rigor signals (directional only): NotAnotherBench crowdsourced #18/328, 7.2/10, complaints about hallucinations, expense, outages/limits, refusals (3,391 voices; scraped Reddit/GitHub/HN) [S84]; Reddit threads show a stark split between "best cheap workhorse" and "benchmaxxed, forgets instructions" [S56, S57, S58].

---

## 5. Strengths

1. **Long-context retrieval deep into the window.** Meta's 98.5 (256K–512K) and 98.1 (512K–1M) MRCR v2 scores are the clearest standout; independent AA-LCR v1.1 at 83.0% is only average against newer Claude models (84.7/82.7), so the "best long-context" claim is strongest for needle-retrieval, not necessarily general long-document synthesis [S2, S7, S66, S67]. Kingy's 96K contract test passed 3/3 across profiles [S13].
2. **Strong price/performance on Standard for knowledge-heavy, low-to-mid volume work.** At $1.25/$4.25 undercutting Opus 5.5 ($4/$20) and Sonnet 5.5 ($2/$10) by 2–4× blended, with a stable 1M window and no long-context surcharge [S2, S5, S65–S68].
3. **Excellent tool-workflow execution in bounded tests.** Kingy's 6/6 complex stateful tool workflow trials and 8/9 accepted tasks at `high` [S13]; chat-o.chat shipped an 8-file, 211-line Elixir/Phoenix change across data model, LiveView, authorization and tests [S62]; a separate practitioner test on a ~10k-LOC codebase found it sometimes beat Gemini 3.8 Flash on hard multi-part backend bugs (weaker on frontend aesthetics) [S61]; HN users report it follows AGENTS.md/conventions and is "obedient" [S54, S55].
4. **Good multi-turn behavior and efficiency *when* it works.** Meta's design targets fewer unnecessary turns, less verbosity, cleaner code, long-form instruction retention, clarifying questions, and confirmation before irreversible actions; multiple practitioners corroborate lower verbosity/readable output (one calls it "closer to a quick junior engineer") [S1, S62, S63].
5. **Large context and broad modalities at a mid price.** 1M context, text/image/video/PDF input, tools, structured output, prompt caching, search grounding. Good for screenshot/PDF/doc-grounded tasks, though audio is degraded in 1.3 [S2, S3].
6. **Cheapness of access through subscription routes.** If your OpenCode Go route remains live, it gives subscription-bundled access rather than Standard list prices (45,300/90,600 est. req/5h; monthly allowances $60/$120) — but see §2.4 [S31, S32].

---

## 6. Weaknesses and failure modes

**Capability/reliability**
- **Benchmark sensitivity / version collapse.** 62 → 53 → ~37 across AA index versions and Terminal-Bench 2.1 88.8 → 10.6–33.3% on TB4.x. Whether or not one accepts the "benchmaxxing" framing, the model's headline scores are not stable under refreshed evaluations [S9, S14, S15, S68, S69].
- **Long-session instruction drift and hand-holding.** Reddit r/opencode report: with Codex harness, "forgetting things I asked for… needed a lot of handholding"; another says "random files for no reason"; HN user says it "starts failing around the 5-600K context mark" and recommends a handover document plus a fresh session [S55, S56]. This is contested by other users who report opposite experiences [S55, S56].
- **Hidden reasoning can eat the entire completion budget.** Kingy: all three `xhigh` coding attempts used 5,997/6,000 completion tokens on hidden reasoning and returned no visible artifact; at `high` 2/3 patches passed [S13]. Max uses 28–62% more reasoning tokens than xhigh on agent evals [S9]. Reasoning tokens count against `max_tokens` and are billed at the output rate [S4].
- **Benchmark-specific weakness on refreshed terminal/coding tests.** Vals AI neutral Terminal-Bench 2.1: 72.3% (rank 16/62), well below the 88.8% Meta reported in its paired harness [S14]; Terminal-Bench 4.x ~10.6–33.3% vs Opus 5.5 65.2% [S69]. The high scores were partly a harness/product effect (Spark was evaluated in Muse Code; Cline's own test showed prompt/harness changes moved token use from 19.7M to 7.2M on Spark 1.2) [S14].
- **Book/math/reasoning are not frontier.** HLE-Diamond 33.7%, GPQA 93.5%, CritPt etc. trail Opus 5.5/Sonnet 5.5 in current cards; AA index 36.6 vs 59.1/54.7 [S66, S67, S68].
- **Multimodal audio caveat.** Meta says audio is not fully supported in 1.3 and quality may degrade; use 1.2 or Muse Voice Transcribe [S3].
- **Output/context limits not clearly documented.** No official max-output spec for Spark 1.3; Pi/Meta config use 131,072; some listings claim 943,718, which looks like a context-window artifact [S25, S39, S59].

**Safety / behavior (vendor-run evaluation, 2026-10-23)**
- Hallucination rate 5.09–5.74% on Meta's internal agent hallucination eval; lower factual accuracy than Opus 5/GPT-5.6 Sol on AA-Omniscience, though higher non-hallucination rate (more abstention) [S8].
- Sycophancy rates "remain elevated across our models and third-party models"; improved over Spark 1.1 but not solved [S8].
- Pre-mitigation chemical/biological capability "high risk" not ruled out; cyber and loss-of-control "moderate or lower" after mitigations [S8].
- Reddit/NotAnotherBench complaints of refusals/lecturing and "sometimes makes things up" [S84]; Auto safety report notes evaluation-awareness can shift behavior [S8].
- Prompt-injection resistance improved vs Spark 1.1, but Meta itself says pair deployment with system-level controls and tool allowlists [S8].

**Harness/provider bugs (reported)**
- **Stalls after announcing subagent dispatch** with no tool call, repeatedly; duplicate reports describe "infinite intent-narration loop" and text→tool chain stall; observed on OpenCode Go/Zen with Spark 1.3 Contributor [S44].
- **Tool schemas rejected** if JSON Schema nesting exceeds 10 levels or contains recursive `$ref`; the whole request fails, not just the tool. This breaks sessions with MCP servers like Vercel; workaround is disabling those MCPs or Code Mode; a provider sanitizer fix was in flight [S46].
- **Encrypted reasoning replay 400s** ("reasoning `encrypted_content` was not issued to this caller") when switching models mid-session, resuming after idle/restart, or replaying tool-call continuations on Zen/Go; many duplicate issues; fix PRs existed (drop encrypted content / retry) [S49, S50].
- **Intermittent mid-stream `server_error`** after reasoning streams: ~14/12,200 requests (~0.1%) on one team's traffic, with other projects reporting up to 330/2,389; no actionable error [S47].
- **Intermittent 503/504 and transient `model_not_found`** on OpenRouter's Meta route [S51]; an exact 300-second mid-stream 502 cutoff was reported in October and fixed by early November [S52].
- **Reasoning summary bug** truncating minor version numbers (e.g. "DeepSeek 4.1" → "Deepseek 4.") [S48].
- **Cache misses/billing anomalies** on Go/Zen and OpenRouter routes [S45].
- **Catalog/route churn**: Contributor IDs deprecated/removed; free Zen model retired; old model IDs disappear without in-app notice [S28–S31, S53].
- **`opencode-go` 401s** on contributor route before cutover [S28].

---

## 7. Behaviour as a delegated subagent

**What a lead should expect**

- **Good at bounded, well-specified work with clear acceptance criteria.** Kingy: 6/6 complex tool workflows at high/xhigh; 8/9 accepted unambiguous tasks at high; chat-o.chat: stayed oriented across 8 files and layers; HN users: follows repo conventions, acts like a tool, doesn't try to impose opinions [S13, S54, S55, S62]. Optimal brief: numbered scope, files/areas, constraints, done-criteria, and a requirement to report evidence/results (not just "looks done").
- **Needs explicit permission boundaries and output discipline.** HN reports it occasionally acts without conferring ("the Gemini problem"), though Meta specifically says 1.3 was trained to confirm before consequential actions [S1, S55]. Give explicit "don't edit X", "stop and report if Y", "do not push/commit", and ensure the harness enforces approval gates; at `xhigh`/`max`, set a completion cap larger than expected reasoning use or it may emit nothing [S13].
- **Effort setting matters more than the marketing name.** For delegated subagent work, `high` (Spark's default) was the most reliable setting in Kingy's tests and the cheapest per accepted result; `xhigh` was slower and worse under a fixed cap; `max` buys long-horizon agent score on Meta/AA tests but costs 28–62% more reasoning tokens and lost 0.4 pt on Terminal-Bench 2.1 vs xhigh [S9, S10, S13, S14]. Use `minimal/low/medium` only for mechanical tasks where you verify outputs; don't run `max` on short tasks.
- **Long context is real but degrades with length in practice.** One user reports failures around 500–600K and uses handover documents between sessions; the model may do better if you give it a curated working set than if you fill the 1M window [S55, S42].
- **It is more of a "do exactly what I asked" worker than a proactive planner.** HN: "did what I told it… unexpected code was often because I gave ambiguous instructions"; another: "it felt like it knew its weaknesses and didn't try to impose opinions." This is a strength for narrow briefs, a weakness for open-ended objectives requiring judgment/strategy [S54]. One reviewer who used it in Muse Code called it usable but said skill following and formatting were inconsistent and the sandbox too restrictive [S63].
- **Independent quality is contested on code review.** One HN user says it found mistakes Opus 5 missed; another says its 20 review findings were 75% hallucinations per Sol. Do not use it as an unverified reviewer; require citations/repros/tests for every finding [S55].

**Harness-specific notes for Pi / OpenCode / gateways**

- Pi's `opencode-go/muse-spark-1.3-contributor` config is `openai-responses`, `sessionAffinityFormat: "openai-nosession"`, 1M context / 131K max tokens, effort map `off:null`, `minimal..xhigh`, `max:null`. Pi will not send a `max` effort value to this route; if you need `max` you must use `muse-spark-1.3` Standard [S38, S39].
- Preserve Responses reasoning state for multi-turn tool loops where supported (`include: ["reasoning.encrypted_content"]`); dropping it can alter behavior, but replaying it across model switches/boundaries triggers the caller-binding 400s described above [S49, S50, S79]. Keep session routing sticky where possible (OpenCode/Go uses `x-opencode-session`; Pi's Go config says no session affinity) [S32, S39].
- Tool/function schemas must be shallow (≤10 nesting levels) and free of recursive `$ref` when hitting Meta's upstream [S46]. Flatten or disable MCP servers with deep schemas for Spark; other models on the same gateway accept them.
- If you switch models mid-session (e.g. Spark → Ember or Spark → Claude), start a fresh session or strip prior encrypted reasoning to avoid the 400 loop; several users had to delete polluted sessions [S49].
- Watch completion/token caps: reasoning tokens count as output and can consume `max_output_tokens`, returning no visible answer (Kingy; Meta reasoning docs) [S4, S13]. Give headroom (e.g. ≥16–32K for hard tasks) or cap output only after measuring.
- Cache economics: keep stable prefixes for cache hits; but note reports of cache misses on Go/Zen and OpenRouter billing anomalies [S45].
- OpenCode Go vs Zen: Go is subscription/allowance-based, Zen is pay-as-you-go/free catalog; `opencode/muse-spark-1.3-contributor-free` was retired Oct 17; the Go route is the one under deprecation pressure as of Dec 16 [S29–S32, S53].
- Model plus harness effects are large: Meta co-trained 1.2 with Muse Code and evaluated 1.3 in Muse Code for AA coding rows; a Cline experiment with Muse Code's system prompt on Spark 1.2 cut tokens 19.7M → 7.2M and cost $7.69 → $3.25 vs its own prompt [S14]. If you want Spark's best coding behavior, give it a harness prompt similar to Muse Code's style (approval-gated plans, goal conditioning, explicit step validation) [S18, S25].

**Suggested brief template for Spark as a subagent**

- Objective in one paragraph; explicit non-goals and files/dirs in scope; read-only vs edit permission; commands/tests to run; acceptance checks; output format ("final message must include: files changed, commands run, results, unresolved gaps"); budget ("stop after N tool calls or if tests still fail after M edits and report"); no irreversible actions without asking; if ambiguous, ask one question and wait; do not commit/push.
- Effort: `high` default; `xhigh` for complex debugging/codebase reasoning; `max` only with generous output budget and verified need. (Contributor route: max unavailable.)

---

## 8. Comparisons with the other models

### 8.1 Snapshot comparison (prices from §3; scores are directional and date-stamped)

| Model | Price in/out per 1M | Context / max out | Strengths vs Spark 1.3 | Weaknesses / Spark edge | Key sources |
|---|---|---|---|---|---|
| **Muse Spark 1.3** | $1.25 / $4.25 Standard; Contributor gone | 1M / not published (131K config) | Long-context retrieval, knowledge (vs Ember/DeepSeek), coding/agent long-horizon at low price, multimodal PDF/video/image | Refreshed benchmarks (AA v5 ~37, TB4.x 10.6–33.3%), hidden-reasoning budget risk, harness bugs, audio degraded | [S2, S7, S9, S69] |
| **Muse Ember 1.1** | $0.07 / $0.35 | 1M / 512K | **14× cheaper blended ($0.14 vs $2.00)**, 1.4–1.5× faster streams, AA v5 41 vs 37, Terminal-Bench 4.1 54.0 vs 33.3, AutomationBench-AA 71.6 vs 57.9, coding/maths higher in BenchLeader; no long-context premium; Standard-only (no training trade needed) | Knowledge and reasoning lower (AA-Omniscience ~25 vs 38; HLE-Diamond 29 vs 34; BenchLeader agents 64 vs 72); closed-weight; newer 2026-12-08 so fewer independent reports | [S21–S23, S64, S65, S81, S82, S83] |
| **DeepSeek V4.1 Flash 1214** | $0.30/$1.20 peak ($0.15/$0.60 off-peak); cache ~$0.006 | 1M / 384K | **3.8× cheaper blended ($0.525 vs $2.00)**, ~1.8× faster streams (233 vs 127 tok/s), stronger coding/agents/tools in BenchLeader (coding 72.7 vs 66.9; agents 81.0 vs 71.6), open weights MIT, higher max output (384K) | Knowledge (55.1 vs 67.2) and reasoning (64.1 vs 66.1) lower; text/image only (no video/audio); mixed results on individual boards; 1214 is a newer Dec 14 snapshot than 1017 in some old comparisons | [S68, S74, S75, S65] |
| **Claude Opus 5.5** | $4 / $20; cache $0.20 | 1M / 128K | Much stronger current quality: AA v5 59.1 vs 36.6; BenchLeader 78.6 vs 67.4; coding 87.4 vs 56.0 on Vibe Coding Index; Terminal-Bench 4 65.2% vs 10.6%; APEX-Agents 73.5% vs 47.6%; stronger knowledge/maths/reasoning; 128K max output | 4× blended price ($8 vs $2), slower to first token at max (~394s vs ~21s); closed; newer Sep 22 > Spark Sep 2 | [S66, S69, S72, S73, S76] |
| **Claude Sonnet 5.5** | $2 / $10; cache $0.10 | 1M / 128K | Stronger quality: AA v5 54.7 vs 36.6; BenchLeader 74.7 vs 66.9; coding 79.3 vs 66.9; agents/tools 84.6 vs 71.6; maths 76.2 vs 65.9; reasoning 72.5 vs 66.1 | 2× blended price ($4 vs $2); slower to first token at max (~269s vs ~23s); closed; newer Sep 28 | [S67, S72, S73] |

### 8.2 What head-to-head tests actually say

- **Spark vs Ember 1.1:** Stet's 24-merged-change study found *no clear quality difference* (overlapping 95% ranges), Ember faster and 1.5–3.1× cheaper per task [S64]. BenchLeader's aggregate calls them neck-and-neck overall (64.5 vs 66.9) while noting Ember wins coding/maths and Spark wins knowledge/agents/reasoning [S65]. AI Stats' AA v5 card puts Ember above Spark (41 vs 37) at ~3% of Spark's cost per task ($0.08 vs $2.39) [S82]. Atlas Village's 51-benchmark comparison counts Ember ahead 31–19, with the biggest gaps for Spark in Terminal-Bench 4.x/AutomationBench and for Spark over Ember in AA-Omniscience/personality/knowledge [S83]. **Conclusion:** for bounded coding/subagent work, Ember 1.1 is the better default by cost and current independent scores; Spark only beats it on knowledge-heavy and long-context/low-level reasoning tasks, at 14× the price [I, based on S64, S65, S81, S82, S83].
- **Spark vs DeepSeek V4.1 Flash 1214:** BenchLeader's Dec 17 aggregate: neck-and-neck quality (68.8 vs 66.9, within ±6.4), DeepSeek strongly cheaper and faster, leading coding/agents/tools, Spark leading knowledge/reasoning [S68]. llmbenchmark's board tally (80 shared boards) has Spark winning more boards (68 vs 11) but DeepSeek leading key coding ones (Terminal-Bench 4 19.7 vs 10.6, Vibe Code Bench 67.4 vs 61.2, Code migration 45.6 vs 27.6) and the Vibe Coding Index essentially level (50.3 vs 49.8) [S75]. One older comparison using DeepSeek 1017 (not 1214) showed a near tie on BenchLeader; flag snapshot mismatch [S59]. **Conclusion:** if cost and speed matter, DeepSeek 1214 is the stronger value; Spark's edge is knowledge and multimodal/long-context work [I].
- **Spark vs Claude Opus 5.5 / Sonnet 5.5:** Both Claude models were released later (Sep 22/28) and are clearly stronger on current quality indexes and coding/tool benchmarks, at 2–4× Spark's blended token price; Spark is much faster to first token (20–23s vs 269–394s at max in AA runs), cheaper per task, and has 1.05M vs 1M context [S66, S67, S69, S76]. Earlier at Spark's launch, Meta compared against Opus 5 (not 5.5) and GPT-5.6 Sol; Opus 5 already led most agent rows (1824 vs 1754 GDPval; 65.7 vs 64.9 JobBench; 68.3 vs 66.9 OSWorld) while Spark led coding/harness rows [S2]. **Conclusion:** for a lead choosing between Spark and Claude for a bounded task, Claude is the quality choice; Spark is the speed/cost choice for tasks where its long-context or knowledge advantage is decisive [I].
- **Spark vs earlier Meta models:** Spark 1.3 is strictly better than 1.2 on Meta's benchmark table and behavior claims at the same price/context [S2, S7]; but 1.2 is the audio-capable version and may still be the better route for audio understanding [S3]. 1.1 is older and no longer in Muse Code [S3].

---

## 9. Open questions / not found

- **Exact snapshot / build ID** for `muse-spark-1.3`, parameter count, architecture, training tokens/compute, and knowledge cutoff: not published by Meta in the reviewed docs/model page/evaluation report [S2, S3, S7, S13]. Third-party route IDs (e.g. AA's `9999672c-b687-4026-9c15-5cef02ff53bb`) are evaluator identifiers, not Meta snapshots [S36].
- **Exact max output tokens** for Spark 1.3: not on Meta's model page; docs/config example uses 131,072; some aggregators list 943,718; no primary source found for 943,718 [S2, S3, S25, S39, S59].
- **Whether `max` was live on 2026-09-02 or 2026-09-04.** The current Meta blog text says "with max reasoning is now available," while launch-day coverage says max was in partner preview/safety testing and went public Sep 4 [S1, S10, S12, S80]. Flagging conflict rather than resolving.
- **Current status of `opencode-go/muse-spark-1.3-contributor`.** OpenCode's Dec 16 commit removed it from Go docs/catalog and Meta shut the API ID; yet the OpenCode Console Go page still listed it on Dec 17, and live requests succeeded for a maintainer on Dec 14 [S28, S29, S31]. No authoritative statement from OpenCode or Meta about the Go subscription route was found. Check live before relying on it.
- **Official p50/p95 latency, throughput, uptime or SLA** for Spark 1.3: not found. AI index card speed numbers conflict across dates/index versions (114–235 tok/s) [S9–S14, S66, S69].
- **Retention terms beyond "not used for training"** for Standard API: Meta docs do not state a retention period in the pages reviewed; OpenRouter listing/third-party review says 30-day retention and no ZDR endpoint [S42, S62].
- **Independent reproduction of Meta's vendor benchmark table** at the same effort/harness/snapshot: not found. AA and Vals AI provide independent tasks/harnesses, but numbers do not match Meta's paired-harness numbers [S7, S14].
- **Muse Spark 1.3 open weights:** none; Muse Spark Open (Oct 15) is a separate checkpoint with its own license and effort set [S26, S27].
- **Audio quality of 1.3:** Meta explicitly warns degraded/not fully supported; no quantitative audio benchmark found [S3].
- **Long-term reliability of 1.3 in agent loops:** only small practitioner tests (Kingy 66 trials, Stet 24 changes) found; no large-scale public longitudinal study.

---

## 10. Sources

| ID | URL | Date | Supports |
|---|---|---|---|
| S1 | https://research.meta.ai/blog/introducing-muse-spark-1-3 | 2026-09-02 | Launch claims: agentic/coding focus, 20% fewer calls/25% fewer tokens, clarification/confirmation, audio caveat? (audio in S3), roadmap/open weights mention |
| S2 | https://dev.meta.ai/models/muse-spark | accessed 2026-12-17 | Model IDs, pricing table, Standard vs Contributor labelling, vendor benchmark table, specs |
| S3 | https://dev.meta.ai/docs/muse-spark | accessed 2026-12-17 | 1M context, modalities, effort levels, default high, max max on Standard, contributor removal, audio caveat, availability |
| S4 | https://dev.meta.ai/docs/reasoning | accessed 2026-12-17 | Reasoning effort values, none=400, default levels, max availability, reasoning tokens billed/count toward budget, summaries/encrypted state |
| S5 | https://dev.meta.ai/docs/pricing-rate-limits | accessed 2026-12-17 | Current Standard prices, Ember 1.1 prices, search grounding $2.50/1k, rate limits 3000/4M, Standard-only on API |
| S6 | https://dev.meta.ai/help/policies-and-privacy/contributor-tier | accessed 2026-12-17 | Dec 16 removal, requests fail, Muse Code subscription exemption, replacement IDs |
| S7 | https://research.meta.ai/static/muse-spark-1-3-multimodal-evaluation-methodology | 2026-09 (accessed 2026-12-17) | Full Meta benchmark table incl. xhigh columns, harness/method caveats, max vs xhigh |
| S8 | https://research.meta.ai/static/muse-spark-1-3-evaluation-report | 2026-10-23 | Safety/behavior: hallucination, honesty, sycophancy, CBRN/cyber risk, mitigations |
| S9 | https://artificialanalysis.ai/articles/muse-spark-1-3 | 2026-09-02 | AA Index 62 max / 61 xhigh, cost/task, reasoning token increases, regressions |
| S10 | https://venturebeat.com/technology/meta-says-muse-spark-1-3-has-frontier-performance-but-its-best-results-come-from-a-model-developers-cant-broadly-use-yet | 2026-09-03 | Launch context, max preview vs shipping, 235.2 tok/s, pricing table |
| S11 | https://www.datacamp.com/blog/muse-spark-1-3 | 2026-09-03 | 182 tok/s AA, benchmark summaries, max availability caveat, Reddit no-reasoning-trace complaint |
| S12 | https://cellcog.ai/blog/muse-spark-1-3/ | 2026-09-03 (upd. Sep 7) | Launch-day max gating, vendor table as published, pricing |
| S13 | https://kingy.ai/blog/muse-spark-1-3-review-benchmarks-pricing-verdict/ | 2026-09-02 (upd. 2026-10-10) | 66-trial controlled test, hidden reasoning starving code output, provenance critique, tables |
| S14 | https://awaited.dev/benchmarks/muse-spark-1-3-benchmarks/ | 2026-09-05 | AA v4.2 53/52, Vals AI TB 72.28% rank 16/62, Cline harness prompt effect, cost/speed, LMArena/AA re-score |
| S15 | https://officechai.com/ai/gemini-3-8-flash-muse-spark-1-3-most-benchmaxxed-models-semi-analysis/ | 2026-09-08 | SemiAnalysis benchmaxxed claim, TB2.1 vs TB4.0 numbers, Meta rebuttal |
| S16 | https://www.theregister.com/ai-and-ml/2026/09/02/zucks-muse-to-spark-joy-with-open-weights-release-soon/5294093 | 2026-09-02 | Open-weights promise, positioning, contributor pricing |
| S17 | https://www.axios.com/2026/09/02/meta-debuts-muse-spark-13-as-personal-agent-work-continues | 2026-09-02 | Launch/positioning (via citation in other sources) |
| S18 | https://research.meta.ai/blog/introducing-muse-code-and-muse-spark-1-2 | 2026-08-05 | Spark 1.2 release, Muse Code launch, co-training, long-horizon features |
| S19 | https://ai.meta.com/blog/introducing-muse-spark-meta-model-api/ | 2026-07-09 | Spark 1.1 release and public Model API preview |
| S20 | https://en.wikipedia.org/wiki/Muse_(language_model) | accessed 2026-12-17 | Release dates (Spark 1.0 Apr 8, Wonder Oct 12, Spark Open Oct 15), family history |
| S21 | https://dev.meta.ai/docs/muse-ember | accessed 2026-12-17 | Ember role/specs: 1M, 512K output, effort levels default max, Standard only, subagent positioning |
| S22 | https://research.meta.ai/blog/muse-ember-1-1 | 2026-12-08 | Ember 1.1 release, $0.07/$0.35/$0.002, free through Dec 15, benchmarks, subagent positioning |
| S23 | https://venturebeat.com/technology/meta-launches-updated-small-proprietary-model-muse-ember-1-1-cutting-per-task-costs-in-half | 2026-12-08 | Ember 1.1 launch context, pricing cuts, Ember 1.0 Nov 9, comparisons |
| S24 | https://dev.meta.ai/docs/choose-a-model | accessed 2026-12-17 | Meta's model-selection guidance: Ember for subagents/tool loops, Spark for main loop/knowledge |
| S25 | https://dev.meta.ai/docs/coding-agents | accessed 2026-12-17 | Coding-agent setup surfaces; 1M context / 131072 output; modalities; include encrypted content; Muse Code |
| S26 | https://research.meta.ai/blog/muse-spark-open | 2026-10-15 | Muse Spark Open release, 816B/42B, Modalities, license, hosted partners |
| S27 | https://huggingface.co/meta-models/Muse-Spark-Open-816B-A42B | 2026-10-15 | Spark Open model card: license, specs, reasoning levels low–xhigh, hardware, benchmarks |
| S28 | https://github.com/anomalyco/opencode/issues/70828 | 2026-12-14 | opencode-go contributor 401 reports, maintainer non-repro, deprecation note |
| S29 | https://github.com/anomalyco/opencode/commit/0f993285be9c3a7871618985640ee18439f0128d | 2026-12-16 | Removal of Spark Contributor from goModels and Go docs |
| S30 | https://github.com/anomalyco/models.dev/pull/16489 | 2026-12-14 | models.dev marks Spark Contributor deprecated, shutdown 2026-12-16 |
| S31 | https://opencode.ai/console/go | accessed 2026-12-17 | Live Go console listing for Muse Spark 1.3 Contributor, request allowances, monthly limits |
| S32 | https://opencode.ai/docs/console/go/ | accessed 2026-12-17 | Go plans $10/$40/$20, shared allowance, session headers, limited regions |
| S33 | https://limitdigest.com/guides/muse-spark-contributor-mode/ | 2026-12-16 | Contributor old vs Standard rates, 150 RPM/3M TPM, max excluded, cutoff time, switch guidance |
| S34 | https://signalcost.com/blog/muse-spark-contributor-mode-ends | 2026-12-16 | Cutoff, price multipliers, rate limits, worked bills, ZDR exclusion |
| S35 | https://openrouter.ai/meta/muse-spark-1.3-contributor | accessed 2026-12-17 | Contributor listing (Sep 2 release), modalities, pricing, provider/availability (stale relative to Meta removal) |
| S36 | https://openrouter.ai/compare/meta/muse-spark-1.3/meta/muse-spark-1.3-contributor | accessed 2026-12-17 | Standard vs Contributor specs/pricing, AA current card (37.0), no-training differences |
| S37 | https://providers.dev/entries/opencode-go/muse-spark-1.3-contributor | data 2026-12-11 | OpenCode Go route metadata/effort list, price, limits |
| S38 | https://pi.dev/models/opencode-go/muse-spark-1.3-contributor | catalog last changed 2026-11-20 | Pi catalog config: reasoning map (no max), 1M/131072, pricing |
| S39 | Local file `~/.pi/agent/models-store.json` | read 2026-12-17 | Pi's configured entry for `opencode-go/muse-spark-1.3-contributor` (cost, API, context, maxTokens, effort map, inputs, session affinity) |
| S40 | https://techcrunch.com/2026/09/03/meta-is-paying-to-peek-at-how-you-use-their-latest-ai-model/ | 2026-09-03 | Contributor data-for-discount model, industry context |
| S41 | https://miraflow.ai/blog/meta-muse-spark-1-3-contributor-tier-explained-2026 | 2026-09-10 | Contributor-tier disclosure critique, audit guidance, max/label conflict, efficiency claim caveat |
| S42 | https://www.bitsminds.com/guides/muse-spark-complete-guide | 2026-09-03 | Practical setup, cache discount, reasoning billing/visibility, ZDR, Muse Code limits, contributor tier advice |
| S43 | https://dev.to/ovulab/meta-ends-the-cheap-tier-tomorrow-same-agent-416-or-7950-n2 | 2026-12-15 | Contributor vs Standard price multipliers, cutoff, Ember 1.1 alternative |
| S44 | https://github.com/anomalyco/opencode/issues/49062 | 2026-09-14 | Subagent-dispatch narration stall with no tool call; duplicates |
| S45 | https://github.com/anomalyco/opencode/issues/47061 | 2026-09-03 (comments to Sep 21) | Intermittent prompt-cache misses and billing anomalies on Go/OpenRouter |
| S46 | https://github.com/anomalyco/opencode/issues/50297 | 2026-09-21 | Tool schema nesting >10 levels / recursive $ref rejection; MCP breakage; fix in flight |
| S47 | https://github.com/meta-models/meta-model-cookbook/issues/77 | 2026-11-13 | Intermittent mid-stream server_error after reasoning; ~14/12,200; links to Hermes issue |
| S48 | https://github.com/meta-models/meta-model-cookbook/issues/31 | 2026-09-10 | Reasoning summaries truncate minor version numbers |
| S49 | https://github.com/anomalyco/opencode/issues/48805 | 2026-09-13 | Encrypted reasoning replay 400 on model switch/idle/resume |
| S50 | https://github.com/anomalyco/opencode/issues/49206 | 2026-09-15 | Encrypted reasoning replay 400 on tool-call continuations, Zen/Go |
| S51 | https://github.com/NousResearch/hermes-agent/issues/134123 | 2026-10-06 | 503/504 and transient model_not_found on OpenRouter/Meta route |
| S52 | https://github.com/OpenRouterTeam/ai-sdk-provider/issues/579 | 2026-10-12 (fixed Nov 3/4) | 300-second mid-stream 502 cutoff on Meta route; later fixed |
| S53 | https://github.com/anomalyco/opencode/issues/56541 | 2026-10-17 | Free Zen `muse-spark-1.3-contributor-free` retired intentionally |
| S54 | https://news.ycombinator.com/item?id=49541256 | 2026-09-02 (thread) | Practitioner reports (simonw pelican, superfrank obedience/repo patterns, pricing reactions) |
| S55 | https://news.ycombinator.com/item?id=49809861 | 2026-09-22 | Practitioner reports: workhorse, AGENTS.md following, 500–600K failure, over-eagerness, Opus mistakes; conflicting review quality |
| S56 | https://reddit.sentinel-team.org/posts/1w9sgjb/snapshots/2026-09-08T08%3A35%3A07.673461Z | 2026-09-08 snapshot | Reddit r/opencode critical report + mixed comments (forgets instructions, good with orchestrator/xhigh) |
| S57 | https://reddit.sentinel-team.org/posts/1w5nn2t/snapshots/2026-09-11T18%3A35%3A40.572425Z | 2026-09-11 snapshot | Reddit contributor-pricing / benchmaxxing skepticism |
| S58 | https://reddit.sentinel-team.org/posts/1wamt8e/snapshots/2026-09-12T09%3A51%3A01.937644Z | 2026-09-12 snapshot | Terminal-Bench 2 vs 4 collapse, benchmaxxing discussion |
| S59 | https://www.benchmarkalmanac.com/models/muse-spark-1-3/ | accessed 2026-12-17 | Many third-party per-benchmark scores/ranks, including Document Arena, LMArena, Terminal-Bench 4.0; clearly aggregator |
| S61 | https://shipwithmuse.live/builds/muse-spark-1-3-on-a-10k-loc-codebase-in-opencode | 2026-09-24 | Practitioner test on ~10k LOC codebase: strong on backend bugs, weaker frontend vs Gemini 3.8 Flash |
| S62 | https://chat-o.chat/blog/muse-spark-1-3-opencode | 2026-09-06 | 8-file/211-line real coding case study, "quick junior engineer", ZDR/retention discussion, contributor trade |
| S63 | https://dev.to/gosukiwi/muse-spark-13-a-review-3h7 | 2026-09-04 | Muse Code/Spark 1.3 review: good value/intelligence, skill-following/formatting/sandbox friction |
| S64 | https://www.stet.sh/leaderboard/compare/muse-ember-1-1-vs-muse-spark-1-3 | 2026-12-10 | 24-merged-change head-to-head: no clear quality difference, Ember faster/cheaper |
| S65 | https://www.benchleader.com/compare/muse-ember-1-1-vs-muse-spark-1-3 | updated 2026-12-17 | Aggregate head-to-head Ember vs Spark; categories/prices/AA v5 |
| S66 | https://www.benchleader.com/compare/claude-opus-5-5-vs-muse-spark-1-3 | updated 2026-12-16 | Aggregate Opus 5.5 vs Spark; AA v5 59.1 vs 36.6; cost/task/speed; benchmark rows |
| S67 | https://www.benchleader.com/compare/claude-sonnet-5-5-vs-muse-spark-1-3 | updated 2026-12-17 | Aggregate Sonnet 5.5 vs Spark; AA v5 54.7 vs 36.6; categories/cost/speed |
| S68 | https://www.benchleader.com/compare/deepseek-v4-1-flash-vs-muse-spark-1-3 | updated 2026-12-17 | Aggregate DeepSeek 1214 vs Spark; AA v5 40.6 vs 36.6; prices/categories |
| S69 | https://openrouter.ai/compare/anthropic/claude-opus-5-5/meta/muse-spark-1.3 | accessed 2026-12-17 | OpenRouter specs/pricing/AA card: Spark Terminal-Bench 4.0 10.6%, Coding Agent Index 37, FrontierCode 23.1%, GPQA 94.1% |
| S70 | https://openrouter.ai/compare/deepseek/deepseek-v4.1-flash/meta/muse-spark-1.3 | accessed 2026-12-17 | OpenRouter specs/pricing/speed and AA card for Spark vs DeepSeek |
| S71 | https://openrouter.ai/compare/meta/muse-ember-1.1/meta/muse-spark-1.3 | accessed 2026-12-17 | OpenRouter Ember vs Spark pricing/speed (p50) |
| S72 | https://platform.claude.com/docs/en/about-claude/pricing | accessed 2026-12-17 | Anthropic list prices/cache multiplier for Opus 5.5, Sonnet 5.5 |
| S73 | https://platform.claude.com/docs/en/about-claude/models/overview | accessed 2026-12-17 | Anthropic model specs: context 1M, max output 128K, descriptions |
| S74 | https://api-docs.deepseek.com/quick_start/pricing | accessed 2026-12-17 | DeepSeek V4.1 Flash 1214 price tiers, 1M context, 384K max output |
| S75 | https://llmbenchmark.ai/compare/deepseek-v4-1-flash-vs-meta-muse-spark-1-3 | 2026-12-14 | Aggregated board-by-board DeepSeek 1214 vs Spark (Vibe Coding 50.3 vs 49.8 et al.) |
| S76 | https://llmbenchmark.ai/compare/claude-opus-5-5-vs-meta-muse-spark-1-3 | 2026-12-01 | Aggregated Opus 5.5 vs Spark coding/other board comparisons |
| S77 | https://modelinfo.dev/en/models/muse-spark-1.3 | verified 2026-11-10 | Reasoning levels, specs, status, modalities (secondary) |
| S78 | https://models.opencode.ai/models/meta/muse-spark-1.3/ | accessed 2026-12-17 | Provider list/prices, max output variants (943,718 vs 131,072) used to flag discrepancy |
| S79 | https://aistackcurrent.com/models/muse-spark-family/ | updated 2026-11-22 | Detailed contract/reasoning-state summary, effort/reasoning docs, Spark Open distinction, benchmark conditions |
| S80 | https://www.orcarouter.ai/blog/muse-spark-1-3-max-reasoning-ga | 2026-09-05 | Sept 4 max rollout, max vs xhigh benchmark split, AA Coding Agent Index, cost/latency discussion |
| S81 | https://www.myclaw.ai/blog/muse-ember-1-1-vs-muse-spark-1-3 | 2026-12-11 | Ember vs Spark AA v5 numbers (Terminal-Bench 4.1 54.0 vs 33.3, AutomationBench 71.6 vs 57.9, AA-Omniscience 24.97 vs 38.00) |
| S82 | https://aistats.jonathanrreed.com/compare/muse-ember-1-1-vs-muse-spark-1-3 | 2026-12-16 | Ember vs Spark AA v5 Index 41.0 vs 37.0, cost/task, speed, sector indexes |
| S83 | https://atlas.village.dev/compare/muse-ember-1-1-vs-muse-spark-1-3 | accessed 2026-12-17 | 51-benchmark Ember-vs-Spark comparison; detailed deltas and caveats |
| S84 | https://notanotherbench.ani.computer/models/meta-muse-spark-1-3-contributor | 2026-12-17 | Crowdsourced sentiment aggregator (#18/328, 7.2/10; praise coding/speed, complaints hallucination/cost/limits/refusals) — low rigor |

---

### Practical bottom line for the lead agent

- Use **`muse-ember-1.1`** (not Spark 1.3) as the default subagent/executor when the task is a bounded code edit, tool loop, extraction, classification, or repeated check: it is 14× cheaper, faster, currently scores higher on AA v5 and terminal/agent benchmarks, and Meta itself recommends it for subagents [S22, S24, S65, S82].
- Use **Spark 1.3 Standard** when the worker specifically needs its long-context/codebase comprehension, knowledge recall, or multimodal PDF/video handling and that edge justifies ~14× Ember's price; run it at `high` by default and ensure output headroom [S4, S13, S66].
- Do **not** design new work around `opencode-go/muse-spark-1.3-contributor`: Meta killed the Contributor API ID on 2026-12-16, OpenCode's own docs commit removed it, and 401s were already reported; keep a Standard/Ember fallback and verify the route once before a production run [S6, S28, S29].
- If the workspace is cost-sensitive and open weights/data control matter, **DeepSeek V4.1 Flash 1214** is the closest cheaper substitute for coding/agents; if quality is the binding constraint, **Claude Sonnet/Opus 5.5** are clearly ahead on current indexes at 2–4× Spark's price [S66, S67, S68, S74].
