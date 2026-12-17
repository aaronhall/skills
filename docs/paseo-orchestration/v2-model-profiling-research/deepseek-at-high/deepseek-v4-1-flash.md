# DeepSeek-V4.1-Flash-1214 (DeepSeek) — model profile for subagent selection

Research date: 2026-12-17. Model researched: `DeepSeek-V4.1-Flash-1214`, served in Pi via
`opencode-go/deepseek-v4.1-flash` (brief says this route serves 1214; OpenCode's Go console also
lists the model as "DeepSeek V4.1 Flash 1214", see `S23`, `S24`).

Evidence tags used throughout:
- **verified** = official docs / vendor model card / reproducible measurement I read directly
- **reported** = credible third-party or practitioner account
- **inferred** = my reading, clearly unproven

Snapshot hygiene: V4.1 Flash exists in three published checkpoints —
`DeepSeek-V4.1-Flash` (2026-09-10), `DeepSeek-V4.1-Flash-1017` (2026-10-17) and
`DeepSeek-V4.1-Flash-1214` (2026-12-14) (`S1`, `S16`, `S24`). Sources that describe 1017 or the
September model are flagged as such below and never merged into 1214 numbers.

---

## 1. Summary

- **Pick it for**: high-volume, well-specified agent work where cost and throughput dominate —
  reading/editing code, running a terminal loop, parallel tool calls, bulk "worker" tasks under a
  stronger planner, and cheap long-context passes (1M context, 98–99% cache discount). On
  Artificial Analysis it scores **41 (Max)** at **$0.86/task** vs Claude Opus 5.5 at **59** for
  $10.04/task (`S17`). It is the cheapest credible 1M-context agent model with vision.
- **Pick it at `high` by default** and only reach for `max` when the task is long-horizon
  terminal/agentic work. On DeepSeek's own chart, `max` lifts Terminal-Bench 4.1 from ~51% to 61%
  for ~8 extra minutes/task, but on DeepSWE it is flat versus `high` (82.9 vs 83.2) and on small
  tasks `max` roughly doubles thinking tokens for the same answer (`S16`, `S20`).
- **Do NOT pick it for**: research-level math/hard science (vendor's own table shows 65.7 vs 81–86
  for Opus/GPT on THU-ResearchMath), nuanced prose/writing, strict instruction-following on vague
  briefs, knowledge questions (AA-Omniscience accuracy 38.8%, non-hallucination rate only 35.8%),
  or unreliable-subagent duties like honest abstention (it invents tool calls rather than saying "no
  tool fits": 2/6 BFCL abstain, `S19`).
- **Costliest gotcha**: verbosity. 208k output tokens and 43M input tokens per AA task (2.6× the
  median), 14.9 min/task at 233 tok/s (`S17`). Cache-hit discipline in the harness matters more than
  the sticker price: cache hits are ~50× cheaper than misses, and Claude Code's breakpoint caching
  does not match DeepSeek's prefix cache (`S27`).
- **Snapshot caveat**: 1214 is a real retrain (305/321 sampled tensors differ from 1017), not a
  LoRA, and its parallel-tool-calling / vision / computer-use gains are large — but DeepSeek's
  coding-agent numbers for 1214 were measured in the **Claude Code** harness, while 1017's were
  measured in DeepSeek Harness / Mini-SWE (`S1`, `S16`). Cross-snapshot deltas are therefore only
  directionally trustworthy; AA's independent re-run agrees on direction (32→41 on its index).
- **Privacy**: the first-party DeepSeek API trains on prompts by default (opt-out described, no
  ZDR tier; data stored in China) (`S31`). OpenCode Go lists DeepSeek at **0 days retention** with a
  monthly-renewed ZDR agreement valid through 2026-12-31 (`S23`), so routing matters.

---

## 2. Identity and specs

| Item | Value | Source |
|---|---|---|
| Vendor | DeepSeek (Hangzhou DeepSeek AI) | S5, `S31` |
| Model name (API) | `deepseek-flash` (legacy aliases `deepseek-v4-flash`, `deepseek-v4-flash-vision-exp` now route to 1214 and bill at Flash price) | S5 (`verified`) |
| Current checkpoint | **DeepSeek-V4.1-Flash-1214**, released **2026-12-14** (weights committed 06:05 UTC, release commit 11:39 UTC; repo created 12-12) | S1, `S16` (`verified`) |
| Previous checkpoints | `-1017` (2026-10-17), original `V4.1-Flash` (2026-09-10); all three MIT, same 48 weight files | S1, `S16` |
| Architecture | Sparse MoE, 40 `DeepseekV41ForCausalLM` layers, 384 routed + 1 shared expert, 6 routed experts active/token, FP8 with FP4 experts, two Engram n-gram tables (layers 1, 14), vision encoder + MTP draft module. New "Causal Encoder–Decoder" family: 8B active params on input (prefill), 16B on output (decode) | S1, `S16`, `S18` (`verified`) |
| Params | **552B backbone** (AA quotes 552B total / 16B active); **763.2B** total incl. 196.9B Engram + 14.2B MTP + 0.5B vision encoder; **510.3 GB** on disk. AA's "552B" and HF's "763B" are both correct | S17, `S16`, `S18` (`verified`, conflict explained) |
| Context / max output | **1,048,576** tokens context; **384K** max output on API (HF: `max_tokens ≥ 256K`); OpenRouter lists up to ~943K completion | S5, S6 (`verified`) |
| Modalities | Text + **image in** (native vision), text out. V4 Pro is text-only | S5, `S17` (`verified`) |
| Thinking | On by default; default effort **`high`**; levels **low / high / max** (numeric budget 1–100: low=50, high=75, max=100, per chat template). `minimal→low`, `medium→high`, `xhigh→high` (DeepSeek API) / `xhigh=75` (HF template); `none` = thinking off | S5, S6, `S26` (`verified`) |
| License / weights | **MIT**, open weights on Hugging Face & ModelScope | S6, `S16` (`verified`) |
| Recommended sampling | temperature 1.0, top_p 1.0 (thinking mode ignores temp/penalties; flash top_p only honoured 0.95–1.0) | S6, S5 (`verified`) |
| Knowledge cutoff | **not published** on the model card | S6 (`not found`) |
| OpenCode Go ID | `deepseek-v4.1-flash` (Pi provider id), served via `https://opencode.ai/inference/go/openai/v1` | S26 (`verified`) |

### What changed 1017 → 1214 (independent + vendor)

Verified / vendor (`S1`, `S4`, `S6`) and independently diffed (`S16`):
1. **Parallel tool calls** are the headline: "same total output length, fewer tool-call round trips".
   The tool-call *format* is unchanged — parallel calls are learned behaviour (`S16`).
2. **Computer-use / long-horizon agentic** gains (OSWorld 74.9→83.3; TB 4.1 39.2→61.1;
   TB-Science 0.1 11.3→46.5; SWE-sweep 4.9→13.1; THU-ResearchMath 42.7→65.7 — vendor table).
3. **Vision** improved materially: independent little-Dorrit vision benchmark F1 0.428 → **0.614**
   (rank 63 → 37), and an image→HTML eval puts 1214 on the open-weights Pareto front (`S22`, `S32`).
4. **Weights**: architecture, tokenizer, config.json *byte-identical* to 1017; 305 of 321 sampled
   tensors changed (vision encoder, Engram tables, embeddings, experts); only the 16 router
   load-balancing biases are untouched. ZharfAI's inference (unconfirmed by DeepSeek): 1214 was
   trained further from 1017 with the router-balancing rule off (`S16`).
5. **Prompt-encoding hardening**: new `tokenize_prompt` in the reference encoder prevents literal
   control-token text (`<think>`, `｜DSML｜`, `<｜ref｜>`) inside user text / tool results from being
   tokenized as control tokens (prompt-injection defence). **Caveat**: only the reference Python
   encoder does this; the Jinja template cannot, so a host serving 1214 with a plain Jinja template
   does not get the protection (`S16`).
6. Tool results may now carry images in the Jinja template; `generate.py` always ends with EOS (`S16`).
7. Not changed: tokenizer, pricing, API, effort mapping, context window (`S1`, `S16`).
8. Snapshot labelling in the ecosystem lags: Cloudflare aliases `…-1017` to `…-1214` on 2026-12-28
   (`S18`); Pi 1.6.0's provider data still labels the model "DeepSeek V4.1 Flash 1017" (`S26`).

---

## 3. Cost and speed

### DeepSeek first-party API (verified, `S5`, accessed 2026-12-17)
Per 1M tokens, Flash 1214:

| | Off-peak | Peak |
|---|---|---|
| Input, cache hit | $0.003 | $0.006 |
| Input, cache miss | $0.15 | $0.30 |
| Output | $0.60 | $1.20 |

- Peak = Mon–Fri **01:00–04:00 and 06:00–10:00 UTC**, excluding Chinese public holidays; all other
  hours (incl. weekends) off-peak. Off-peak = 50% of peak.
- Concurrency limit 2,500 (Flash) vs 500 (V4 Pro).
- Cache-hit discount is **~98%** (50× cheaper input); AA computes a blended $0.18/M and a
  **$0.86 per Index task** cost at peak rates (`S17`).
- Comparator V4 Pro 0813: cache hit $0.022/$0.044, input $0.66/$1.32, output $1.98/$3.96 (off-peak/peak) — **4.4× the Flash input price, 3.3× the output price** (`S5`).
- Server-side web search / fetch calls are no longer billed separately for model calls (since 2026-11-18); results are billed as tokens. Search/Fetch API standalone: $0.75 per 1,000 calls (`S5`).

### Routed prices you can actually pay
| Route | In / Out / cache-read per 1M | Notes | Source |
|---|---|---|---|
| OpenCode **Go** subscription | — | $10/mo Go, $40/mo Go Plus. DeepSeek Flash 1214 allowance: **$100/mo (Go) / $200/mo (Go Plus)** of usage; est. **43,300 / 86,700 requests per 5 h**. V4 Pro: 1,040 / 4,180 req/5h, $15/$60. Shared allowance across models | S24 (`verified`) |
| OpenCode **Models** PAYG | $0.12 / $0.48 / $0.0024 (60% off list; list $0.30/$1.20/$0.006) | V4 Pro PAYG $1.74/$3.48; Opus 5.5 $4/$20; Sonnet 5.5 $2/$10 | S25 |
| OpenRouter | headline "$0.034 / $0.46"; provider spread **$0.02–$0.80 in, $0.22–$3.20 out**; most providers settle at $0.15/$0.60 (matching DeepSeek off-peak) | 20+ endpoints; `:batch` $0.05/$0.20; cheapest in practice: Together Spot ($0.06/$0.24), Fireworks ($0.075–$0.15 out $0.30–0.60), DeepInfra ($0.098/$0.294) | S38 |
| Cloudflare Workers AI | $0.30 in / $0.006 cached / $1.20 out | 20 rpm default (50 rpm with prepaid gateway) | S18 |
| Pi (`opencode-go` provider data) | records cost as **$0.15 / $0.60 / $0.003** (DeepSeek off-peak list) | Pi's cost display is off-peak list price, not the Go bundle | S26 |

### Measured latency / throughput
- **Artificial Analysis** (DeepSeek API, Max): output speed **233 tok/s**, time-to-first-answer-token
  **27.66 s**, **14.9 min per Index task**; median for its class 12.4 min (slower than average).
  For comparison 1017 (Max): 245 tok/s, 33.5 s, **9.4 min/task**; V4 Pro 0813 (Max): 91 tok/s,
  68.5 s, 18.2 min/task (`S17`, `S15b`, `S15c`).
- **AA time-per-task** is worse for 1214 than 1017 (14.9 vs 9.4 min) despite the vendor "faster" claim ($0.86 vs $0.60/task; see §6 for reconciliation).
- **OpenRouter provider telemetry (2026-12-17)**: latency 0.19–2.5 s (first token), throughput
  50–583 tok/s. Fastest: Baseten Fast 581, Fireworks Ultrafast 583, Modal Fast 490; typical
  mid-tier: Baseten 181–203, CoreWeave 185–191, Fireworks 158–172, Parasail 150–166, Reka 139,
  Cloudflare 114–117, DeepInfra 67–70 (`S38`).
- **HF/OpenRouter inference endpoints** (same table, smaller set): Baseten 432 ms TTFT / 161 tok/s;
  CoreWeave 782 ms / 191 tok/s; Fireworks 994 ms / 162 tok/s (`S6` embedded JSON).
- **Self-host**: 8× RTX PRO 6000 ≈ 500 tok/s generation / 16k prefill (`S28`, practitioner);
  weights are a 510 GB download, ~310 GB VRAM if Engram tables are streamed from SSD (`S18b`).

---

## 4. Benchmarks

### 4a. Vendor numbers — 1214 (DeepSeek, 2026-12-14, `S1`, `S6`)
Coding-agent rows were run in the **Claude Code harness**; reasoning effort is not stated,
but the vendor Pareto chart places `max` at 61.1 on TB 4.1, matching the table (so the table is
`max`). OSWorld `*` = offline 82-task subset.

| Benchmark | 1214 | 1017 | MiniMax M4 | Kimi K3.1 Pro | GPT-6.2 Sol | Claude Opus 5.5 |
|---|---|---|---|---|---|---|
| Terminal-Bench 4.1 | **61.1** | 39.2 | 56.6 | 68.2 | 61.5 | 66.4 |
| Terminal-Bench Science 0.1 | **46.5** | 11.3 | 42.9 | 38.1 | 67.1 | 63.3 |
| SWE-sweep | **13.1** | 4.9 | 3.9 | 2.9 | 11.6 | 10.1 |
| OSWorld V2.1* | **83.3** | 74.9 | 80.0 | 79.6 | 75.5 | 87.2 |
| THU-ResearchMath (private, 65 problems) | **65.7** | 42.7 | 44.3 | 53.9 | 86.2 | 81.3 |

Also announced but **no numbers published**: Internal-RSI-Infra-Bench and Internal-Ascend-Kernel-Bench
(`S4`). Note: other tables circulating (e.g. HN `S27b`) list slightly different competitor numbers
(Opus 5.5 TB4.1 65.8, OSWorld 81.8; Sonnet 5.5 TB4.1 63.9, SWE-sweep 3.1). Treat vendor comparison
columns as approximate and not measured under one protocol.

### 4b. Vendor chart: reasoning-effort levels on 1214 vs 1017 (ZharfAI pixel-read of the vendor PNG, 2026-12-14, `S16`)

| Benchmark | 1214 low | 1214 high | 1214 max | 1017 low | 1017 high | 1017 max |
|---|---|---|---|---|---|---|
| DeepSWE v1.1 (score / min per task) | 80.5 / 14 | 83.2 / 19 | 82.9 / 22 | 74.3 / 28 | 76.1 / 34 | 80.5 / 47 |
| Terminal-Bench 4.1 | 47.6 / 40 | 51.3 / 50 | 61.1 / 58 | 33.3 / 67 | 33.4 / 82 | 39.2 / 88 |

(vendor did not publish the underlying numbers; Zharf's read is accurate to ≈0.2 pts / 1 min;
the X-post version of 1017 differs slightly, 38.9 vs 39.2.)

### 4c. Independent benchmarks

**Artificial Analysis (measured, accessed 2026-12-17, `S17`, `S15b`, `S15c`, `S15d`)**

| Benchmark | 1214 (Max) | 1017 (Max) | 1017 (high) | 1017 (non-reasoning) | V4 Pro 0813 (Max) |
|---|---|---|---|---|---|
| AA Intelligence Index v5.0.2 | **41** (#2/38 open >150B; #22/78 per aggregator) | 32 | 29 | 19 | 23 (high 21, non-reasoning 13) |
| Terminal-Bench 4.1 | 53.0% | 32.3% | – | – | 14.1% |
| Terminal-Bench-Science 0.1 | 30.5% | 12.9% | – | – | 5.7% |
| AutomationBench-AA | 73.4% | 66.6% | – | – | 56.7% |
| AA-Briefcase v1.1 (agentic knowledge work, Elo) | 1636 | 1570 | – | – | 1250 |
| FrontierCode-AA 2.0 | 28.4% | 28.2% | – | – | 17.1% |
| GDP.pdf | 22.8% | 17.2% | – | – | 11.4% |
| HLE-Diamond | 33.1% | 25.3% | – | – | 19.5% |
| CritPt v2 (hard) | 42.0% | 25.0% | – | – | 23.5% |
| MLCR-AA (medical long context) | 32.2% | 26.7% | – | – | – |
| AA-Omniscience accuracy | 38.77% | 39.60% | – | – | 45.20% |
| AA-Omniscience non-hallucination rate | 35.82% | 35.93% | – | – | 5.90% |
| FrontierPhysics | 3.1% | 1.1% | – | – | – |
| GPQA Diamond | not measured | not measured | – | – | 92.8% |
| HLE (full) | not measured | 43.3% | – | – | 41.0% |
| Terminal-Bench 4.0 | not measured | 33.8% | – | – | 14.1% |
| AA-LCR v1.1 (long context) | not measured | 82.7% | – | – | 80.3% |
| Output tokens/task | **208k** (median 80k) | 139k | – | – | 98.7k |
| Cost/task | $0.86 | $0.60 | – | – | $1.77 |
| Time/task | 14.9 min | 9.4 min | – | – | 18.2 min |

**Other independent results (`S19`, `S21`, `S22`, `S35`)**

| Benchmark | Score (effort) | Source / date |
|---|---|---|
| breakingVibe sealed agentic coding + security audit (/135) | **127.5** (high), security 60/66, hardening 36/36, backend 13.5/15, E2E 18/18; **43m16s, 312 steps** | breakingvibe.dev v4.4, updated 2026-12-14 |
| — same, 1017 (high) | 123.5, 18m42s, 220 steps | same |
| — Claude Sonnet 5.5 (high) / Opus 5.5 (medium) | 131.5 (16m23s, 58 steps) / 129.0 (19m35s, 69 steps) | same |
| little-Dorrit vision F1 (OpenRouter, 2-shot) | **0.6139** (high; rank 37) vs 1017 0.4280, Sept 0.3274 | dorrit.pairsys.ai, 2026-12-14 |
| LiveBench 2.0 overall / reasoning / coding | 70.2% / **91.1% (#4/29)** / 67.3% | llmbenchmark.ai agg., 2026-12-17 |
| LiveBench browser / long-agentic / research / data analysis / design | 70.8% / 45.8% / 82.4% / 79.4% / 77.3% | same |
| Vibe Code Bench (Vals, OpenHands) | 72.9% | same |
| LMArena WebDev Elo (Max) | 1710 (#73/100); HTML 1727, React 1741 | same |
| Design Arena websites / 3D / game dev | 1369 / 1369 / 1313 Elo | same |
| MathArena | 41.5% (max) | same |
| Vals Index / ALE-Bench | 61.5% / 1966.4 (max) | same |
| Harvey's Legal Agent / Tax Agent Bench / Legal Research Bench | 15.8% / 41.8% / 44.2% | same |
| LLMBenchmark Index | 62.7 ±6.5, #61/125 overall; coding 71.0 (#19/101); agentic 55.8 (#13/29) | same |
| Enclave AI-hacking benchmark (11 targets) | 11/11 code execution, $4.65, 268.3M input tokens (266.2M cached), 2.35k Bash cmds, ~2h38m model time — **September V4.1 Flash, not 1214** | enclave.ai, 2026-09-16 |
| AIME 2024 / MATH-500 / BFCL (1017, default effort) | 29/30, 30/30, 41/66 — **1017, not 1214** | sference.com, 2026-10-17 |
| Independent handbook (breakingVibe competitor list) | 1017 (high) 123.5 vs 1214 (high) 127.5, and 1214 2.3× slower wall-clock | 2026-12-14 |

---

## 5. Strengths (with the evidence behind each)

1. **Cheap agentic coding at scale** — AA 41 at $0.86/task, 1214 beats V4 Pro (23, $1.77) on every
   AA arena; vendor claim "rival open-source models several times its size, trails leading
   proprietary models" matches the independent picture (`S17`, `S6`, `S1`).
2. **Parallel tool calls / long-horizon agent loops** — vendor and practitioner agreement:
   "handles long-running tasks significantly better than 1017 … less time waiting for failed tool
   calls. It just gets confused less" (HN, 2026-12-14, `S27`, `S29`); "a lot less tool call errors
   compared to 1017 … responses more concise" (local 8×PRO6000 user, `S29`).
3. **Best-in-class structured tool use for its price** — BFCL 41/66 in a 3-model comparison, but
   the only limiting suite is *parallel-multiple* across different functions (3/12, same for GLM),
   single-call 15/18, parallel-same 12/12 (`S19`, on 1017).
4. **Vision** — native image input, F1 0.43→0.61 jump 1017→1214; Image→HTML eval: "by far the best
   open-weight score … first open-weight model on the Pareto front" (reported, `S22`, `S27`).
   Also useful for screenshots/computer use (`S1`, `S4`).
5. **Long context, cheaply** — 1M ctx; AA-LCR 82.7% on 1017; practitioners routinely run 300k-token
   requests on it (`S16`, `S15b`, `S28`). KV cache is 1/4 the HBM, 1/8 the SSD of the prior
   generation; cache hits 50× cheaper than misses (`S3`).
6. **Computer use** — OSWorld 83.3 (vendor, max) is close to Opus 5.5's 87.2; requires an agent
   framework (DeepSeek Harness, Codex, Claude Code, OpenCode) and gives per-app approval (`S1`, `S4`).
7. **Political / refusal-wise permissive** — practitioners cite not getting blocked on security /
   cyber topics and being able to read its CoT; useful for security review work (`S27`, `S21`).
8. **Speed** — 233 tok/s and ~0.2–1 s provider first-token latency make it feel fast in an
   interactive loop (`S17`, `S38`).

---

## 6. Weaknesses and failure modes

1. **Verbosity** — the single most-cited complaint. AA: 208k output tokens/task, 2.6× median,
   "very verbose", ranked **37/38** on verbosity; "walls of text, winding explanations, irrelevant
   details" for summaries / commit messages (`S17`, `S27`). All those extra tokens are thinking +
   output and are billed.
2. **Slowness per task at max** — 14.9 min per AA task (slower than class median); independent
   breakingVibe run saw 1214 take **43 min / 312 steps** where 1017 took 19 min / 220 steps and
   Claude Sonnet took 16 min / 58 steps (`S17`, `S22`). User reports: "max is overly verbose to the
   point of being detrimental"; max ≈ 2× tokens for little gain; SVG-pelican test 11 min (max) vs
   1 min (high) (`S27`, `S27b`, `S20`).
3. **Hallucination / knowledge** — AA-Omniscience accuracy 38.8%, non-hallucination 35.8% (i.e.
   most "unknowns" are answered confidently); "it also hallucinates a shit ton" (HN). It also
   invents a tool call rather than abstaining: BFCL abstain 2/6 (`S17`, `S27`, `S19`).
4. **Weak hard reasoning / science / math** — vendor's own table is the clearest evidence:
   THU-ResearchMath 65.7 vs 86.2 (GPT-6.2 Sol) and 81.3 (Opus 5.5); TB-Science 46.5 vs 67.1;
   FrontierPhysics 3.1%; CritPt 42%. "It will lag a frontier model in general intelligence …
   for chemistry/bio you're better off with Astra/Opus" (`S6`, `S17`, `S27`).
5. **Writing quality** — "utterly unsophisticated when it comes to writing"; roleplay bad; prose
   "full of AI smells" and repetitive; this is one of the most consistent criticisms across threads
   (`S27`, `S29`). It is a coding/agent model, not a writer.
6. **Instruction following / ambiguity** — reported poor at nuanced instructions ("'maybe' is
   interpreted as 'always' or 'never'"), weak at orchestration and reading harness docs ("had to
   practically beg it to read documentation on spawning subagents using different roles" in omp)
   (`S27`, 1017-era).
7. **Over-editing / scope** — not directly quantified; practitioners describe it as literal
   (takes "nevers" literally) and recommend explicit briefs; no concrete over-editing case found.
8. **Mixed-language output** — occasional Chinese phrases inside English reasoning traces (common
   on 1017, improved on 1214; one user reports "more concise, staying in English better") (`S29`).
9. **Quantised/local degeneration** — loops if the quantization/parameters are wrong; fine on
   official weights and good quants (`S27`).
10. **Knowledge staleness** — "knowledge of standard tools (Git, PHP) seems stuck in 2025"
    (reported for 1214 on HN, `S27`). Knowledge cutoff not published. Mitigate with skills / docs /
    Context7.
11. **Cost blowouts if you ignore thinking-token accounting** — max_tokens must be ≥256K because
    *thinking* counts against it; at 64k cap a build task hit `finish_reason: length` after
    50,140 thinking tokens (that was 1214) (`S20`, `S6`). Also cheap local quants from unknown
    OpenRouter providers may be smaller quantizations and "cause lots more tokens for the same task"
    (`S27`).
12. **Benchmark-inflation suspicion** — +30 pp jumps across benchmarks in a 2-month span after
    earlier "nowhere near the top" results on freshly released boards; ReverseBench says DeepSeek
    1017 scored 0% recitation (i.e. not a memoriser); treat vendor numbers with the harness caveat
    (`S27`).

---

## 7. Behaviour as a delegated subagent

What an orchestrator should expect when handing a bounded task to `deepseek-v4.1-flash` in Pi:

**Strengths in harness**
- Very good at *well-specified* loops (terminal, file edits, running tests, bulk sweeps). Delegated
  workers on cheap tasks and under an Opus/Claude planner are the most common positive pattern
  ("Opus orchestrator + dozens of DeepSeek subagents", `S27`; "Chief/Builder/Reviewer swarms for
  multiple days … DS comes out tops for speed and price, Opus still smartest" `S27b`).
- Writes complete, multi-step plans and implements them; conducts parallel tool calls natively;
  "it just gets confused less" (1214).
- Cheap enough that per-task retries are affordable; caching discipline in the harness keeps a
  3-hour session at ~$0.40 (direct DeepSeek API, Pi, `S27b`).

**Gotchas you must handle in the harness (all verified)**
1. **Pi thinking levels for this model are only `low`, `high`, `max`** (Pi 1.6.0
   `thinkingLevelMap: {off:null, minimal:null, low:"low", medium:null, high:"high", xhigh:null,
   max:"max"}`). Pi's level clamping walks *upwards*: a subagent profile set to `xhigh` on this
   model runs at **`max`**; `medium` → `high`; `off` → `low`. So do not copy a "spark" profile's
   `xhigh` onto a DeepSeek subagent unless you intend max (`S26`).
2. **Parallel tool-call handling**: the client loop must execute *all* tool calls in one assistant
   turn and send all results back; a loop that reads only the first call silently drops the rest
   (`S18b`, `S20`).
3. **`reasoning_content` must be echoed back** on every subsequent request when `tools` are
   present (DeepSeek API 400 otherwise). Pi's provider config sets
   `requiresReasoningContentOnAssistantMessages: true` (`S5`, `S26`).
4. **max_tokens must be large (≥256K)** because thinking tokens count; small caps truncate
   mid-output (`S20`, `S6`).
5. **Prompt caching**: DeepSeek is prefix-cached; Claude Code's breakpoint caching mismatches it.
   Pi and DeepSeek Harness get >99% cache-hit rates in reported use; OpenCode Go requires the
   client to send a stable `x-opencode-session` per conversation for routing/cache affinity (Pi
   does) (`S27`, `S23`).
6. **DeepSeek Anthropic-compatible endpoint** exists (`https://api.deepseek.com/anthropic`) so
   Claude Code works without adapters; OpenCode Go lists Claude Code, Codex, Hermes, Pi and
   OpenClaw as validated clients (`S5`, `S23`).
7. **OpenCode Go region gate**: DeepSeek endpoints are China-hosted; Go's default allows only
   Europe+US, so an owner must enable **Global** in workspace privacy settings for DeepSeek Flash
   1214 / V4 Pro (`S23`).
8. **Data policy**: first-party DeepSeek API trains on prompts by default (`S31`); OpenCode Go
   lists DeepSeek at 0-day retention under a ZDR agreement valid through 2026-12-31, renewed
   monthly (`S23`); OpenRouter providers differ — choose one with no-training terms.

**Behavioural watch-list for a delegated subagent**
- It is **literal**: a vague "maybe" becomes "always". Write bulletproof briefs with explicit
  scope, file paths, and acceptance criteria.
- It **over-explains in return messages**; a subagent's "report back" may be 3–5× longer than
  needed. Ask for "≤N lines, bullets only" or have a separate cheap summariser.
- It is **literal about tool availability**: it will call a tool rather than answer without one
  (BFCL abstain 2/6). Keep tool lists tight and tell it that answering without a tool is allowed.
- It **reaches for extra exploration** under `max`; that is a feature on long terminal work and a
  cost leak on trivial jobs. `low` is a real option for bounded edits (low: ~3.1 s / 434 tok vs
  max 5.0 s / 926 tok on a bug-fix prompt, `S20`; lhl runs "low (25/100)" daily for 1/3–1/2 the
  tokens of max, `S27b`).
- **Vision subagent** is worth using (0.61 F1; strong page-to-HTML), but on image tasks it still
  defaults to cautious description unless told to go deeper (`S27`).
- It is **not a good code reviewer** relative to frontier models in the one concrete comparison
  found: 20 min to find one relevant P1 + one irrelevant P2 (vs GPT-6.1 Sol 4m30s, two relevant P1,
  one P2), and a PR-review regression vs 1017 in another test (reported, `S27b`).
- It will **occasionally reply in Chinese** (rare now, mostly in reasoning traces).
- It **will not refuse** cyber/security tasks (a positive for pen-testing, a risk for safety review).

---

## 8. Comparisons with the other models (as of 2026-12-17)

**Artificial Analysis snapshot (`S15d`)** — same index, same effort protocol unless noted:

| Model | AA Index | $/task | min/task | TTFT-answer |
|---|---|---|---|---|
| Claude Opus 5.5 (Max, default fallback) | 59 | $10.04 | 25.7 | 384 s |
| Claude Sonnet 5.5 (Max) | 55 | $10.02 | 32.6 | 269 s |
| GPT-6.2 Sol Max | 57 | $1.01 | 10.1 | 122 s |
| Kimi K3.1 Pro | 47 | $3.68 | 37.0 | 180 s |
| MiniMax-M4 Max | 47 | $1.74 | 30.0 | 130 s |
| GLM-5.4 Max | 42 | $5.08 | 13.3 | 42 s |
| Muse Ember 1.1 Max | **41** | **$0.0773** | **8.8** | 22.3 s |
| **DeepSeek V4.1 Flash 1214 Max** | **41** | **$0.86** | **14.9** | 27.7 s |
| Step 5 | 40 | $1.48 | 7.0 | 36 s |
| Claude Haiku 5.5 Max | 37 | $1.87 | 14.8 | 226 s |
| Muse Spark Open (Xhigh) | 25 | $1.77 | 6.3 | 10.9 s |
| DeepSeek V4 Pro 0813 Max | 23 | $1.77 | 18.2 | 68.5 s |

**vs DeepSeek V4 Pro (0813)** — the question the brief asks:
- *Specs*: V4 Pro is 1.6T total / 49B active, **text only** (no vision), 1M ctx / 384K out, same
  low/high/max effort levels, MIT, 1M context (`S5`, `S15c`).
- *Price*: Flash is 4.4× cheaper on input, 3.3× cheaper on output ($0.60 vs $1.98 off-peak output;
  $0.30 vs $1.32 off-peak input at full rate; cache hit $0.003 vs $0.022) (`S5`).
- *Speed*: Flash 233 tok/s vs Pro 91 tok/s; TTFT-answer 27.7 s vs 68.5 s; 14.9 min vs 18.2 min/task.
- *Quality*: On AA's index Flash 1214 (41) crushes Pro 0813 (23). On AA sub-benchmarks: Flash
  leads TB4.1 53.0 vs 14.1, TB-Science 30.5 vs 5.7, AutomationBench 73.4 vs 56.7, FrontierCode 28.4
  vs 17.1, AA-Briefcase 1636 vs 1250, HLE-Diamond 33.1 vs 19.5, CritPt v2 42.0 vs 23.5. Pro's only
  wins: AA-Omniscience accuracy 45.2 vs 38.8 (Pro reaches more, but hallucinates far more: 5.9%
  non-hallucination vs 35.8%), GPQA Diamond 92.8 (Flash not measured on 1214), HLE full 41.0.
- *Vendor narrative*: DeepSeek's own 2026-09-10 post said V4.1 Flash is ahead of V4 Pro on
  performance, cost, speed and total runtime, and announced V4 Pro phase-out for Sep 14; after user
  demand they kept V4 Pro alive (separate note 2026-08-13 in S1) and it is still a first-class
  model on both DeepSeek and OpenCode Go (`S3`, `S1`, `S24`). Bottom line: **use Flash 1214 for
  everything except possibly the most knowledge-heavy text-only reasoning, where Pro is not clearly
  better anyway.**
- *Go economics*: V4 Pro is **so much slower per request** that it is capped at 1,040 requests/5h and
  $15/mo on Go vs DeepSeek Flash 1214 at 43,300/5h and $100/mo (`S24`).

**vs Claude Opus 5.5** — AA 59 vs 41; ~11.7× the cost per task; slower per token but far better
knowledge/reasoning/prose. Head-to-head independent coding data: breakingVibe 129.0 (medium) vs
127.5 (high) of 135 with Opus finding the E2E and hardening edge; vendor: Opus wins TB4.1
66.4 vs 61.1, TB-Science 63.3 vs 46.5, THU-ResearchMath 81.3 vs 65.7, OSWorld 87.2 vs 83.3, but
**Flash wins SWE-sweep 13.1 vs 10.1**. Practitioner consensus: Opus is the smarter reviewer/planner
(and refuses less-constrained tasks never; Flash is used as the cheap worker under Opus).

**vs Claude Sonnet 5.5** — AA 55 vs 41, same ~$10/task on AA (Sonnet's AA cost is inflated by
thinking-token volume & price), Sonnet is slower/task (32.6 min). BreakingVibe: Sonnet 131.5 vs
Flash 127.5 with 58 vs 312 steps and 16 vs 43 min. Reported HN table: Sonnet 5.5 TB4.1 63.9,
SWE-sweep 3.1. Sonnet is the better instruction-follower and writer; Flash is ~10× cheaper.

**vs Muse Ember 1.1** — same AA Index (41) but Ember is **$0.0773/task (11× cheaper)**, 8.8 min vs
14.9 min, 22.3 s vs 27.7 s TTFT; 1M context. Ember is Meta-based, limited to permitted regions on
OpenCode Go, 30-day retention (vs DeepSeek 0 days there). On the AA board Ember wins on cost/time
and ties on the composite; pick DeepSeek for terminal-heavy coding + vision breadth, Muse Ember when
price-per-quality dominates. (Muse Ember 1.1 is region-limited and "New" on Go.)

**vs Muse Spark 1.3** — The AA leaderboard shows "Muse Spark Open Xhigh 25, $1.77/task, 6.3 min,
10.9 s TTFT" (open-weights variant); a third-party summary (kamol.dev, not read directly, blocked)
claims Muse Spark 1.3 scores 37 (max) on AA with 2 effort levels. In Go, Muse Spark 1.3 Contributor
is $60/$120 monthly allowance (vs $100/$200 for DeepSeek Flash) and 45,300 req/5h — comparable
access, ~1.7× lower price per request. Spark is faster per task (6–9 min) but the index gap
(≤ ~37 vs 41) and heavy-agent coding, where Flash 1214 is a dedicated agentic model, make Flash the
safer coding worker; Spark the cheaper generalist. **Caveat: Spark 1.3 numbers come from an
aggregator and one blocked page this run — treat as low confidence.**

---

## 9. Open questions / not found

- **AA has not published low/high breakdown for 1214** (only Max = 41). For 1017 it has max 32 /
  high 29 / non-reasoning 19; for V4 Pro 0813 max 23 / high 21 / non-reasoning 13. So the
  effort-level picture for 1214 comes only from DeepSeek's chart (pixel-read by ZharfAI) and
  practitioner tests.
- **No METR time-horizon numbers** for this model (looked: HN, AA, llmbenchmark, vendor; not found).
- **No LMArena text/chat ranking** yet (only WebDev 1710 Elo). LLMBenchmark: "LMArena Text Not yet
  published".
- **No SWE-bench Verified/Pro, Aider polyglot, GPQA Diamond, LiveCodeBench (1214)**. No
  independent reproduction of DeepSWE v1.1 83.2 / THU-ResearchMath 65.7 / SWE-sweep 13.1.
- **Knowledge cutoff** not published.
- **Exact output-token counts per effort on 1214** not published (only score/time chart). V4 Pro
  has AA per-effort numbers; 1214 doesn't.
- **Conflicting price figures in the wild**: llmbenchmark.ai quotes a "median of 46 OpenRouter
  providers" $0.10/$0.50 per 1M; sference's 1017 blog quotes $0.50/$1.50/$0.05 (likely their own
  hosted price, not DeepSeek's list). DeepSeek list is $0.15/$0.60/$0.003 off-peak and
  $0.30/$1.20/$0.006 peak.
- **Conflicting speed claims**: vendor says wall-clock time fell; AA (14.9 vs 9.4 min/task at Max)
  and breakingVibe (43 vs 19 min) both measured 1214 *slower* at `high`/`max`. Likely cause:
  different effort default/protocol + higher output volume; ZharfAI chart itself shows max is slower
  than high. Not resolved by an apples-to-apples test yet.
- **Conflicting parameter counts**: 552B (backbone) vs 763.2B (safetensors incl. 196.9B Engram +
  14.2B MTP + 0.5B vision) — reconciled by ZharfAI and ImportStatic; AA lists 552B/16B.
- **Vendor comparison columns for competitors are not from a single protocol** (Opus 5.5 TB4.1
  appears as 66.4 in the model card and 65.8 in another table; OSWorld 87.2 vs 81.8). Do not quote
  those deltas as fact.
- **Does a non-reference (Jinja) server get the 1214 prompt-tokenisation hardening?** ZharfAI
  says no — so self-hosted/other-provider behaviour may differ from DeepSeek's own stack.
- **Exact retention/training terms of each OpenRouter provider** for 1214 not enumerated here.
- **AA's 1214 page shows "Reasoning: Yes" but no per-effort variant pages** at the time of
  writing.

---

## 10. Sources

| # | URL | Date | Supports |
|---|---|---|---|
| S1 | https://api-docs.deepseek.com/updates | 2026-12-14 entry (page accessed 2026-12-17) | Changelog: 1214/1017/Sept/V4-Pro releases, benchmark rows, effort levels, pricing text |
| S2 | https://api-docs.deepseek.com/quick_start/pricing | accessed 2026-12-17 | Prices, 1M ctx, 384K out, vision flag, peak/off-peak, concurrency, deprecated aliases |
| S3 | https://api-docs.deepseek.com/news/news260910/ | 2026-09-10 | V4.1 Flash release: 552B MoE, 8B/16B active, KV cache compression, V4-Pro phase-out plan |
| S4 | https://api-docs.deepseek.com/news/news261214/ | 2026-12-14 | 1214 release note: "more autonomy, less effort", computer use, RSI benchmarks, HF/ModelScope links |
| S5 | https://api-docs.deepseek.com/guides/thinking_mode | accessed 2026-12-17 | Effort mapping table (low/high/max, minimal→low, medium→high, xhigh→high), top_p rules, reasoning_content echo requirement |
| S6 | https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214 | created 2026-12-12, last modified 2026-12-14 | Model card: benchmark comparison table, MIT, HuggingFace access, sampling params, citation ("Pushing the Limits of KV Cache Compression"), 763B safetensors |
| S7 | https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017 | 2026-10-17 | 1017 model card + benchmark table |
| S8 | https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro-0813 | 2026-08-13 | V4 Pro 0813 model card, benchmark table, max-effort + DeepSeek Harness footnote |
| S15b | https://artificialanalysis.ai/models/deepseek-v4-1-flash-1017 | accessed 2026-12-17 | AA 1017: 32/29/19 index by effort, time 9.4 min, cost $0.60, per-benchmark list |
| S15c | https://artificialanalysis.ai/models/deepseek-v4-pro | accessed 2026-12-17 | AA V4 Pro 0813: 23/21/13 by effort, 18.2 min, $1.77, benchmark list, 1.6T/49B |
| S15d | https://artificialanalysis.ai/leaderboards/models | accessed 2026-12-17 | AA leaderboard rows (index, cost/task, min/task, TTFT) for all compared models |
| S16 | https://zharf.ai/en/blog/deepseek-v4-1-flash-1214-weights-diff | 2026-12-14 | Independent weights diff 1017→1214; three snapshots; effort-level chart pixel-read; prompt-tokenisation hardening |
| S17 | https://artificialanalysis.ai/models/deepseek-v4-1-flash | accessed 2026-12-17 | AA 1214 (Max): index 41, cost/timing/verbosity, benchmark list, 552B/16B, MIT |
| S18 | https://developers.cloudflare.com/changelog/post/2026-12-14-deepseek-v4.1-flash-1214-workers-ai/ | 2026-12-14 | 552B backbone 8B/16B active; pricing; reasoning default high; 1,048,576 ctx; 1017→1214 alias on 12-28 |
| S18b | https://importstatic.com/ai/deepseek-flash-1214-weights-memory | 2026-12-15 | 510.3 GB weight breakdown, Engram 202.8 GB, client bugs (only-first-tool-call, reasoning_content) |
| S19 | https://sference.com/blog/deepseek-v41f-1017-benchmark | 2026-10-17 | 1017 vs prior weights: AIME/MATH/BFCL tokens & correctness, effort budget behaviour, BFCL weak spots (on 1017) |
| S20 | https://dev.to/aditi_gupta_8d81622a592aa/deepseek-v41-flash-1214-api-settings-costs-and-gotchas-i8m | 2026-12-16 | max_tokens ≥256K gotcha, low vs max timing/tokens, parallel tool-call batch, price table |
| S21 | https://enclave.ai/blog/deepseek-v41-flash-is-now-our-best-hacking-model | 2026-09-16 | AI-hacking benchmark 11/11 for Sept V4.1 Flash; $4.65; cache strategy |
| S22 | https://dorrit.pairsys.ai | accessed 2026-12-17 (entry dated 2026-12-14) | Vision F1: 1214 0.6139 vs 1017 0.4280 vs Sept 0.3274, at high effort via OpenRouter |
| S23 | https://opencode.ai/docs/go/ | accessed 2026-12-17 | Go plans $10/$40; validated clients (Pi); DeepSeek needs Global region; privacy (DeepSeek 0 days*, ZDR through 2026-12-31); session header, 5h/weekly/monthly limits |
| S24 | https://console.opencode.ai/go | accessed 2026-12-17 | Per-model Go allowances: DeepSeek V4.1 Flash 1214 43,300/86,700 req/5h, $100/$200 month; V4 Pro 1,040/4,180, $15/$60 |
| S25 | https://opencode.ai/models | accessed 2026-12-17 | OpenCode Models PAYG price: 1214 60% off $0.12/$0.48/$0.0024; V4 Pro $1.74/$3.48; Opus 5.5 $4/$20 |
| S26 | `/Users/aaron/.pi/agent/install/releases/1.6.0/node_modules/@earendil-works/pi-ai/dist/providers/data/opencode-go.json` (local install) | read 2026-12-17 | Pi's opencode-go entry: id `deepseek-v4.1-flash`, name "DeepSeek V4.1 Flash 1017", thinkingLevelMap low/high/max only, cost 0.15/0.60/0.003, 1M ctx, 384K max, compat flags |
| S27 | https://news.ycombinator.com/item?id=50889013 (also read via HN Algolia items API, top ~2 comment levels, keyword-filtered) | 2026-12-14 | Practitioner reports (1214 thread): verbosity, speed, reliability, orchestration weakness, caching, privacy, writing, coding-vs-frontier; effort anecdotes |
| S27b | https://news.ycombinator.com/item?id=50129045 and https://news.ycombinator.com/item?id=50148452 | 2026-10-17 / 2026-10-19 | 1017 HN threads: effort-dial anecdotes (max vs high), PR-review benchmark, subagent/swarm experience, AA 1017 (Max) critique |
| S28 | https://news.ycombinator.com/item?id=50890044 | 2026-12-14 | "After an hour of use": parallel tool calls, long-run improvement, breaking-vibe numbers, caching mismatch, local 500 tok/s |
| S29 | https://hn.algolia.com/api/v1/items/50890044 | 2026-12-14 | "after an hour of use" thread (same as S28 id; kept separate for cross-refs to local-user reports) |
| S30 | https://hn.algolia.com/api/v1/search?query=DeepSeek%20V4.1%20Flash&tags=story | accessed 2026-12-17 | Story list/IDs for HN threads used (50889013, 50890044, 50129045, 50148452, 49624603, 49725800, 49735410, 50751970) |
| S31 | https://meetily.ai/llm-privacy/deepseek | last verified 2026-06-29 | DeepSeek privacy: training on API prompts by default, opt-out, no ZDR, China storage |
| S32 | https://linen.ai/evals/deepseek-v4-flash-1214 (via HN comment; page JS-only, only title returned) | referenced 2026-12-14 | Image→HTML eval: "best open-weight score, first open-weight model on the Pareto front" — claim from HN comment only, page not independently read |
| S33 | https://api-docs.deepseek.com/news/news261017/ | 2026-10-17 | 1017 release note: Search/Fetch APIs, DeepSeek Harness 0.2.1-rc.1 |
| S34 | https://breakingvibe.dev | updated 2026-12-14 | breakingVibe sealed agentic coding + security benchmark scores, times, step counts |
| S35 | https://llmbenchmark.ai/models/deepseek-v4-1-flash-1214 | accessed 2026-12-17 | Aggregate of independent boards (LiveBench, LMArena, Design Arena, MathArena, Vals, LLMBenchmark Index) |
| S36 | https://news.kamol.dev/models/muse-spark-1-3 | blocked (Anubis challenge) | Only a search snippet was available for Muse Spark 1.3 AA numbers; low confidence |
| S37 | https://github.com/deepseek-ai/deepseek-harness | accessed 2026-12-17 | DeepSeek's open harness (ecosystem context; DeepSeek also publishes deepseek-recipe, deepinfer) |
| S38 | https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214 | accessed 2026-12-17 | Provider price/latency/throughput table, model blurb, $0.034/$0.46 headline, context 1.0M |
| S39 | https://models.dev/models/deepseek/deepseek-v4.1-flash-1214/ | accessed 2026-12-17 | Specs/pricing aggregation (cross-check) |
| S40 | https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214/commit/8108c1f477ea07125394e8be834696f6f9b13cfe | 2026-12-14 | Release commit (referenced by S16) |

---

### Practical recommendation for the orchestrator (inferred)

- Default subagent profile on `opencode-go/deepseek-v4.1-flash` in Pi: **`high`**, capped at
  small tasks; use **`low`** for bounded single-file edits, log greps, and bulk classification;
  reserve **`max`** for long terminal/agentic tasks and only when the budget allows 2–4× tokens and
  time. Never set `xhigh` (Pi silently maps it to `max`).
- Pair it with a stronger planner/reviewer (Opus 5.5, Sonnet 5.5, or the orchestrator itself) and
  treat DeepSeek as the implementer, not the reviewer or the spec author.
- Always give it: explicit file paths, acceptance tests, "answer without a tool if none fits",
  output-length caps, and a reminder to finish with a short summary. Keep `max_tokens ≥ 256K`,
  keep the prefix (system + tools) stable for cache hits, and verify the harness handles multiple
  tool calls per turn and echoes `reasoning_content`.
- Do not route it through Claude Code if you can avoid it (cache-breakpoint mismatch); Pi /
  OpenCode / DeepSeek Harness get better hit rates.
