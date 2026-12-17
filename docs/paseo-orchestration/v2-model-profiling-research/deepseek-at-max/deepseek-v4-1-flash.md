# DeepSeek-V4.1-Flash-1214 (DeepSeek) — model profile for subagent selection

Researched 2026-12-17. Label conventions: **Verified** = official docs / model card / API response observed directly; **Reported** = credible practitioner or third-party account; **Inference** = my own reasoning, not a finding.

**Note on snapshots:** "DeepSeek V4.1 Flash" is a moving service (`deepseek-flash`) with dated snapshots. Four exist in the wild: the alias `deepseek-v4.1-flash`, the 0910 build, `DeepSeek-V4.1-Flash-1017`, and `DeepSeek-V4.1-Flash-1214`. The OpenCode Go route `opencode-go/deepseek-v4.1-flash` serves **1214** today (confirmed by the lead, and independently verified from OpenCode's Go models endpoint, 2026-12-17: `canonical_id: deepseek/deepseek-v4.1-flash-1214`).

**Snapshot flag:** whenever a benchmark, report or practitioner note below refers to 0910 or 1017, it is labelled with that snapshot. Do not merge those numbers with 1214 — the 1017 → 1214 jump is large on paper (e.g. Terminal-Bench 4.1 39.2 → 61.1 vendor-reported), and 1017-era behaviour (Chinese leakage, tool-call error rate, speed) is not guaranteed to carry over.

---

## 1. Summary

- **Pick it** when you need a cheap, fast-ish, open-weight (MIT) coding/terminal/agent worker with a 1M context window and image input: bounded implementation tasks, parallel subagent fan-out, long-horizon terminal/agent runs, computer-use, and high-volume exploratory work where cost per task matters more than peak intelligence.
- **Pick it at `high` effort for interactive/subagent work, `low` for truly trivial/fast turns, and `max` only for hard one-shot reasoning where 1.5–3× tokens and latency are acceptable.** `max` is not reliably smarter than `high` on independent tests and is materially more verbose/slower.
- **Don't pick it** for knowledge-heavy Q&A (V4 Pro has much higher SimpleQA; 1214 is a coding/agent model), for benchmarks where you need top-tier research math (Opus 5.5, GPT-6.2 Sol beat it clearly), or where you need low-variance tool-call efficiency — independent tests show unusually high tool-call counts and long wall-clock at max effort.
- **Watch out on OpenCode Go** for throughput: users report ~70–90 tok/s through Go vs 400+ on the direct API; Go now sells `deepseek-v4.1-flash-fast` (2× price) and `…-ultra-fast` (4×) variants. Also DeepSeek on Go requires enabling "Global" region in workspace privacy settings.
- Vendor-reported benchmark jumps are large (Terminal-Bench 4.1 39.2 → 61.1 from 1017 to 1214) but vendor-run with Claude Code harness; independent scores (AA Intelligence 41, AA Coding Agent Index 49 in DeepSeek Harness) confirm 1214 is a solid but not frontier model.

---

## 2. Identity and specs

### Vendor, dates, snapshots
| Item | Value | Status / source |
|---|---|---|
| Vendor | DeepSeek (Hangzhou) | Verified |
| Family | DeepSeek-V4.1, "Flash" tier (smallest of the new architecture family) | Verified (news 2026-09-10) |
| 0910 build | `DeepSeek-V4.1-Flash` released 2026-09-10; API name `deepseek-flash` | Verified (updates, news260910) |
| 1017 build | `DeepSeek-V4.1-Flash-1017` released 2026-10-17; "minor update" with "wish-driven programming", RL self-feedback, shorter outputs/runtime | Verified (news261017, HF 1017 card) |
| **1214 build** | `DeepSeek-V4.1-Flash-1214` released 2026-12-14; weights created 2026-12-12 15:40 UTC, repo modified 2026-12-14 15:00 UTC | Verified (news261214, HF API) |
| 1214 training note | "jointly trained on NVIDIA and Ascend 950DT GPUs" | Verified (updates 2026-12-14) |
| API alias | `deepseek-flash` → always latest (currently 1214). Legacy `deepseek-v4-flash` / `deepseek-v4-flash-vision-exp` still accepted and routed to 1214, billed at Flash price | Verified (pricing page) |
| V4.1 Pro | Not released (HF repo deepseek-ai/DeepSeek-V4.1-Pro returns 401/not found as of 2026-12-17) | Verified via HTTP check |
| License | MIT for repo and weights | Verified (HF cards) |
| Weights size | 48 safetensors shards, ~510 GB; **HF total 763,205,315,794 params** (BF16 1.98B + F32 42M + F8_E4M3 204B + I8 557B — mixed precision). Card says **552B backbone** + **196B Engram** (552+196 = 748B) + vision encoder ≈ 763B. AA lists "Total parameters 552B" (backbone only) | Verified (HF API, card, AA); arithmetic split is Inference |
| Architecture | Multimodal MoE, 40 layers; **Causal Encoder–Decoder (CED)**: 20-layer encoder + 20-layer decoder, decoder global KV projected from encoder hidden states; **8B active params during prefill, 16B during decode**; CSA2 sparse attention (Full/Reindex/Reuse modes); FP4 main KV cache; SWA Bounded Replay; Single-Pass mHC; Engram conditional memory (196B, lookup); DSpark speculative decoding; 1 shared + 384 routed experts, 6 routed active; DeepSeek-ViT vision encoder | Verified (HF V4.1-Flash card / tech report summary; zartbot analysis) |
| KV cache | **890 bytes/token** global KV (~1/4 of V4-Flash; <1 GB for a 1M window) | Verified (tech report) |
| Context window | 1,048,576 tokens (1M) | Verified (pricing page, OpenRouter, OpenCode Go JSON) |
| Max output | 384K tokens (384,000). Recommended `max_tokens` ≥ 256K | Verified (pricing page, HF 1214 card); OrcaRouter claims 1017 pin was 393,216 — unverified single source |
| Modalities | In: text + images (jpeg/png/gif/webp). Out: text | Verified (HF card, OpenCode Go JSON) |
| Reasoning modes | Thinking mode enabled **by default**; non-thinking mode available. Effort levels **low / high / max** (plus continuous integer 1–100 on the model side; low=50, high=75, max=100). Default effort = **high** | Verified (docs Thinking Mode; HF encoding.py lines 12–14, 584–589; OpenCode Go JSON effort [low,high,max]) |
| Knowledge cutoff | "2025-05" | Verified (OpenCode Go models JSON) |
| Recommended sampling | temp 1.0, top_p 1.0 (HF 1214 card); evals use top_p 0.95, temp 1.0. In thinking mode temperature/penalties are ignored; top_p is clamped to [0.95,1.0] for `deepseek-flash` and ignored in non-thinking mode (fixed 1.0) | Verified (HF card, docs) |
| Prefill/decode perf | ~420 tok/s cited by one architecture reviewer on release; AA measures 233 tok/s output on its harness | Reported / Verified (zartbot; AA) |

### What changed between snapshots
| | 0910 (original) | 1017 | 1214 |
|---|---|---|---|
| Architecture | CED, 552B backbone, 196B Engram, native vision, 1M ctx, 384K out | same ("minor update", same architecture) | same architecture; weights re-trained ("more recent training checkpoint of the same v4.1-Flash architecture" — HN hgoel, reported) |
| Headline changes | Released; prices cut; "beats V4 Pro on performance, cost, speed & runtime"; SWE/agentic SOTA claim | "Wish-driven programming made real"; RL self-feedback for end-to-end project building (games, 3D modeling); reduced runtime & output length; optimized DeepSeek Harness 0.2.1-rc.1+ | Parallel tool calling → fewer tool round trips & shorter end-to-end time; Computer Use (CUA) trained & supported (DSH 0.3.0-rc.3, Codex, Codex CUA, Trycua); 3D scene reconstruction from video; self-improvement tasks (kernel authoring, Internal-RSI-Infra-Bench, Internal-Ascend-Kernel-Bench); jointly trained NVIDIA + Ascend 950DT |
| Benchmark table | GPQA 90.9, HLE 36.8 (39.1*), Codeforces 3471, MathArena Apex 65.6, TB2.1 90.6, TB3.0 30.0, TB4.0 31.2, DeepSWE 74.2, ProgramBench 20.3, NL2Repo 65.4, CyberGym 88.1, SEC-Bench Pro 62.8, ExploitGym 15.3, HLE w/tools 63.9, Automation-Bench 54.8, ALE 31.8, Chartography 78.9, BabyVision 89.6, ZeroBench 49.0 | HLE 42.6 (44.0*), TB4.0 42.3, DeepSWE 77.0, ProgramBench 29.1, NL2Repo 68.2, Automation-Bench 60.5, ALE 35.4, Apex Bench 72.1, Chartography 83.0, BabyVision 92.5, ZeroBench 51.0; also AA Intelligence Index 32 (from N/A) | TB4.1 61.1 (vs 39.2), TB-Science 0.1 46.5 (vs 11.3), SWE-sweep 13.1 (vs 4.9), OSWorld V2.1 83.3* (vs 74.9*), THU-ResearchMath 65.7 (vs 42.7); AA Intelligence Index **41** (vs 32) |
| Pricing | Reduced 2026-09-10 to current schedule | unchanged ("pricing remains unchanged") | unchanged ("pricing remains unchanged") |

*Verified — api-docs.deepseek.com/updates; HF 1214 & 1017 cards.*
*Conflict to note: 0910 news lists NL2Repo 65.4, HF 0910 card instruct table lists **64.0**. Probably different harness/round; flagging.*

---

## 3. Cost and speed

### DeepSeek official API pricing (per 1M tokens) — Verified, pricing page accessed 2026-12-17
Peak hours: **01:00–04:00 and 06:00–10:00 UTC, Mon–Fri**, excluding Chinese public holidays. Everything else (incl. weekends/holidays) is off-peak. Off-peak = 50% of peak.

| | Cache hit (off-peak / peak) | Cache miss (off-peak / peak) | Output (off-peak / peak) | Concurrency limit |
|---|---|---|---|---|
| **deepseek-flash (= V4.1-Flash-1214)** | **$0.003 / $0.006** | **$0.15 / $0.30** | **$0.60 / $1.20** | 2500 |
| deepseek-v4-pro (V4.69 date 0813) | $0.022 / $0.044 | $0.66 / $1.32 | $1.98 / $3.96 | 500 |

- Cache discount ≈ 50× ($0.003 vs $0.15 off-peak; AA quotes 98%).
- Server-side search/fetch via web tools: free since 2026-11-18 12:00 Beijing; results billed as tokens. Standalone Search/Fetch API $0.75/1,000 calls. OCR $0.225/1,000 pages. TTS $0.45/10k chars, ASR $0.116/hr. (Verified, pricing page)
- **Effective cost on 1214 is often dominated by output tokens**: AA measures 208k output + 43M input tokens per Intelligence Index task → $0.86/task at list price (Task costs in §4).

### Routing-provider prices (observed 2026-12-17)
- **OpenCode Go** (`opencode-go/deepseek-v4.1-flash`): JSON `cost` = input $0.15/M, cache read $0.003/M, output $0.60/M, with a **2× multiplier during the same peak windows**. Monthly usage allowance: **$100 on Go ($10/mo), $200 on Go Plus ($40/mo), $105 on Go Teams** (per-model "monthly limit" in the Go models API; Go docs say each model's limit is how much usage the plan covers if you only use that model). Also `deepseek-v4.1-flash-fast`: same canonical model, **$0.30/$1.20**, allowance $20/$80/$25; Console lists `deepseek-v4.1-flash-ultra-fast` at $1.20/$4.80 (4×).
- **OpenCode Console** (PAYG): "DeepSeek V4.1 Flash 1214 (60% off)" list $0.30 input / $1.20 output / $0.006 cached read → **$0.12 / $0.48 / $0.0024** with current 60% discount. Fast $0.60/$2.40/$0.012; Ultra Fast $1.20/$4.80/$0.024. (docs/console/models, accessed 2026-12-17)
- **OpenRouter**: model page header "In / out price **$0.034 / $0.46 per 1M**" (aggregator display); DeepSeek first-party endpoint on OpenRouter lists **$0.30 / $1.20** with $0.006 cache read; ~30 providers listed from $0.02 to $0.30 input and $0.20 to $3.20 output. OpenRouter API confirms pins: `deepseek-v4.1-flash` (created Sep 10), `deepseek-v4.1-flash-1017`, `deepseek-v4.1-flash-1214` (created Dec 14), plus `~deepseek/deepseek-flash-latest` (aliases to 1214 pricing $0.034/$0.46) and `:batch` variants.
- **OrcaRouter** article (2026-12-15) claims the 1017 pin is listed at **half price ($0.075/$0.30)** on their catalogue, and calls 1214 "2× the 1017 price". **Conflict**: DeepSeek's official docs/changelog say pricing is unchanged across snapshots (the `deepseek-flash` alias is always the latest and is $0.15/$0.60 off-peak), and OpenCode Go's models endpoint prices 1214 at $0.15/$0.60. OpenRouter's per-pin displayed prices (1017 $0.036/$0.50 vs 1214 $0.034/$0.46) do not show a 2× gap. Treat the "1017 is half price" claim as provider-specific or a promo, not vendor list pricing.

### Speed (measured)
| Source | Measurement | Notes |
|---|---|---|
| Artificial Analysis (1214 Max) | TTFT (time to first answer token) **27.66 s**; output speed **233 tok/s**; **14.9 min** per Intelligence Index task; 208k output tokens/task | "slower than average per task" (median 12.4 min); "very verbose" (median 80k output) — Verified AA page (2026-12-17) |
| AA (1017 Max) | TTFT 33.50 s; 245 tok/s; 9.4 min/task; 139k out/task | 1017 was quicker per task, 1214 is smarter but slower & more verbose |
| AA (V4 Pro 0813 Max) | TTFT 68.46 s; 91 tok/s; 18.2 min/task; 98.7k out/task | |
| AA (0910 Max) | TTFT 38.49 s; 261 tok/s | Index not measured |
| AA Coding Agent Index — DSH with 1214 (Max) | 49 index; **19.4 min/task**; **$0.43/task**; (median agent $4.77, 40.5 min) | Verified AA agents/coding-agents/deepseek-harness |
| OpenRouter provider table (1214) | DeepSeek endpoint: 1.10 s latency, 171 tok/s, 99.72% uptime. Providers range 0.19–2.72 s latency, 49–607 tok/s; "Fast" tiers up to 461–607 tok/s, Ultra Fast 578 tok/s | Verified OpenRouter page |
| OpenRouter provider table (1017) | site header differs; OrcaRouter measures 727 ms / 212 tok/s vs 1214 296 tok/s (their serving pool) | Reported |
| HN practitioner (Dec 14) | "DeepSeek v4.1 flash through opencode go … slow (**70 tok/s vs 400+ through the direct API**)" | Reported |
| HN practitioner (Dec 14) | Local 8× RTX PRO 6000 cluster: ~500 tok/s (unofficial numbers) | Reported |
| Reddit r/opencode (Oct 13) | "DeepSeek 4.1 Flash only hitting **87 tok/s** on OpenCode Go, is this normal?" | Reported (title) |
| Maxwell/B200 serving blog (Nov 11) | Optimised B200 serving ~3× vLLM peak throughput, ~2× per-user speed over vLLM at 128 concurrent sessions | Vendor benchmark (not a model speed) |

---

## 4. Benchmarks

### Vendor-reported — 1214 model card (Claude Code harness for coding-agent benchmarks; OSWorld offline 82-task subset; THU-ResearchMath private 65-problem set). Verified, HF card 2026-12-14.
| Benchmark | DS-V4.1-Flash-1214 | DS-V4.1-Flash-1017 | MiniMax M4 | Kimi K3.1 Pro | GPT 6.2 Sol | Claude Opus 5.5 | Reasoning level |
|---|---|---|---|---|---|---|---|
| Terminal-Bench 4.1 | **61.1** | 39.2 | 56.6 | 68.2 | 61.5 | 66.4 | default (high) — not stated per number; vendor tables evaluated at max effort historically |
| Terminal-Bench Science 0.1 | **46.5** | 11.3 | 42.9 | 38.1 | 67.1 | 63.3 | as above |
| SWE-sweep | **13.1** | 4.9 | 3.9 | 2.9 | 11.6 | 10.1 | as above |
| OSWorld V2.1 | **83.3\*** | 74.9\* | 80.0 | 79.6 | 75.5\* | 87.2\* | as above |
| THU-ResearchMath | **65.7** | 42.7 | 44.3 | 53.9 | 86.2 | 81.3 | as above |

### Vendor-reported — 1017 model card (TB4.0 with Claude Code, DeepSWE with Mini-SWE-V2, ZeroBench Pass@5). Verified, HF 1017 card.
| Benchmark | DS-V4.1-Flash-1017 | DS-V4.1-Flash (0910) | K3 | GLM-5.3 | GPT-5.6 Sol | Opus 5 |
|---|---|---|---|---|---|---|
| HLE w/o tools | 42.6 (44.0†) | 36.8 (39.1†) | 43.5 | 42.0† | 44.5 | 56.3 |
| Terminal-Bench 4.0 | 42.3 | 31.2 | 12.6 | 37.9 | 39.9 | 51.8 |
| DeepSWE v1.1 | 77.0 | 74.2 | 67.5 | 66.9 | 73.0 | 74.0 |
| ProgramBench | 29.1 | 20.3 | 17.5 | 19.0 | 23.0 | 37.0 |
| NL2Repo-Bench | 68.2 | 65.4 | 58.0 | 58.0 | 56.8 | 75.3 |
| Automation-Bench v1.0.6 | 60.5 | 54.8 | 46.7 | 48.8 | 45.8 | 50.3 |
| Agents' Last Exam | 35.4 | 31.8 | 27.6 | 28.5 | 26.7 | 28.6 |
| Apex Bench v1.1 | 72.1 | 64.6 | 47.8 | 56.6 | 54.3 | 65.8 |
| Chartography (w/tools) | 83.0 | 78.9 | 68.1 | — | 79.9 | 84.0 |
| BabyVision (w/tools) | 92.5 | 89.6 | 85.7 | — | 88.9 | 94.1 |
| ZeroBench-main (w/tools, Pass@5) | 51.0 | 49.0 | 41.0 | — | 53.0 | 52.0 |

### Vendor-reported — 0910 original Flash, "Max reasoning effort (reasoning_effort=100)", DeepSeek Harness Minimal, temp 1.0, top_p 0.95. Verified, HF V4.1-Flash card / news260910.
| Benchmark | V4.1-Flash (0910) | DS-V4-Pro | Opus-5.0 | GPT-5.6 Sol | K3 | GLM-5.3 |
|---|---|---|---|---|---|---|
| GPQA Diamond | 90.9 | 92.4 | 93.4 | 94.1 | 92.9 | 88.1 |
| HLE | 36.8 (39.1†) | 42.7† | 56.3 | 44.5 | 43.5 | 42.0† |
| Codeforces (rating) | 3471 | 3348 | — | — | — | — |
| MathArena Apex | 65.6 | 65.3 | — | — | 65.6 | — |
| Terminal-Bench 2.1 | 90.6 | 87.9 | 89.1 | 88.8 | 88.3 | 88.2 |
| Terminal-Bench 3.0 | 30.0 | 11.8 | 43.3 | 34.4 | 17.7 | 28.3 |
| Terminal-Bench 4.0 | 31.2 | 12.4 | 51.8 | 39.9 | 12.6 | 37.9 |
| DeepSWE v1.1 | 74.2 | 62.7 | 74.0 | 73.0 | 67.5 | 66.9 |
| ProgramBench | 20.3 | 15.5 | 37.0 | 23.0 | 17.5 | 19.0 |
| NL2Repo-Bench | 64.0 (card) / 65.4 (news) | 61.5 | 75.3 | 56.8 | 58.0 | 58.0 |
| CyberGym | 88.1 | 83.3 | — | 84.5 | 80.0 | 84.5 |
| SEC-Bench Pro | 62.8 | 56.4 | — | 74.3 | — | — |
| ExploitGym | 15.3 | 5.4 | 22.1 | 33.7 | — | 15.0 |
| HLE w/ tools | 63.9 | 60.0 | 63.6 | — | 59.8 | 62.5 |
| AutomationBench | 54.8 | 43.2 | 50.3 | 45.8 | 46.7 | 48.8 |
| Agent's Last Exam | 31.8 | 25.7 | 28.6 | 26.7 | 27.6 | 28.5 |
| Chartography w/tools | 78.9 | — | 84.0 | 79.9 | 68.1 | — |
| BabyVision w/tools | 89.6 | — | 94.1 | 88.9 | 85.7 | — |
| ZeroBench-main w/tools (Pass@5) | 49.0 | — | 52.0 | 53.0 | 41.0 | — |

**Harness spread for the same model (0910, Max effort; DeepSWE N=8, TB2.1 N=3):** DeepSWE v1.1 — mini-SWE 74.2, DSH Minimal 72.6, DSH Standard 70.5, DSH PTC 67.6, **Claude Code 69.8, Codex 65.6, OpenCode 65.5, Pi 66.2**; Terminal-Bench 2.1 — DSH Minimal 90.6, mini-SWE 90.3, Claude Code 88.0, Pi 86.1, DSH Standard 85.8, DSH PTC 85.8, OpenCode 85.0, Codex 84.1. (Verified HF card; shows the harness matters ~5–8 points.)

### Independent / third-party
| Benchmark | Score | Level / harness | Source / date |
|---|---|---|---|
| **AA Intelligence Index v5.0.2** | **41** (#2 of 38) | Max | artificialanalysis.ai/models/deepseek-v4-1-flash, accessed 2026-12-17 |
| AA Intelligence Index | 32 (#6 of 38) — 1017 | Max | AA 1017 page |
| AA Intelligence Index | 23 (#23 of 38) — V4 Pro 0813 | Max | AA V4 Pro page |
| AA Coding Agent Index | **49**, 19.4 min/task, $0.43/task | Max, DeepSeek Harness | AA agents/coding-agents/deepseek-harness, accessed 2026-12-17 |
| AA tweet (via HN) | "New DeepSeek Flash gains 12 points on the … Coding Agent Index" | Max | HN 50916885 (2026-12-16) |
| Terminal-Bench 4.1 (HF eval leaderboard, harborframework) | 61.1 (self-reported, *) — 1214; 38.5 (*) — 1017 | vendor-reported to HF | HF 1214/1017 pages |
| Terminal-Bench Science 0.1 (HF eval) | 46.5 (*) — 1214; 12.9 (*) — 1017 | vendor-reported | HF |
| **AIBenchy** (private, 23 tests × 3 runs; avg score, cost, output tokens, avg time) | **1214: none 55.0 / low 80.8 / high 85.2 / max 79.9** — costs $0.05/$0.20/$0.29/$0.44; output tokens 12.9k/240k/394k/664k; latency 3.6/14.6/19.1/31.1 s | 1214; none/low/high/max | aibenchy.com model pages, accessed 2026-12-17 |
| AIBenchy (same) | **1017: none 58.3 / low 91.6 / high 78.5 / max 82.5**; orig Flash (0910): low 80.4, medium 87.5, high 87.5, max 86.3; V4 Pro: none 73.7, high 80.9 | 1017 / 0910 / V4-Pro — older snapshots, not 1214 | same |
| AIBenchy "high reasoning" comparison posted by XCSme (HN) | Gemini 4 Neon 99.9 / 100% / $5.25 / 36.5s / 4,008 tok; GPT-6.2 Sol 98.5 / 97% / $0.73 / 10.5s / 592; DS V4.1 Flash 87.5 / 75% / $0.64 / 33.3s / 6,727; **DS 1214 85.2 / 80% / $0.29 / 19.1s / 5,716**; DS 1017 78.5 / 71% / $0.19 / 58.6s / 13,208 | high | HN 50898647 (2026-12-14) |
| breakingvibe.dev agent benchmark (via HN comment) | DS 1214 **127.5/135**, 43m16s, **312 tool calls**; DS 1017 123.5/135, 18m42s, 220 tool calls; Gemini 4 Neon 133.0, 18m48s, 68; Claude Sonnet 5.5 131.5, 16m23s, 58; GPT-6.3 Astra 129.5, 17m22s, 32; Claude Opus 5.5 (medium) 129.0, 19m35s, 69; GPT-6.2 Sol 129.0, 22m22s, 40 | not stated | HN 50895315 (2026-12-14) |
| ZeroQuarry security benchmark (eskibars) | DS 1214 **90% reported / 90% found / 74% sev ok / 0/26 decoy FP, 98 min, 4,042 tool calls, 185.8M in + 6.33M out tokens, $23.98** @ standard API rates; GLM-5.3-flash 86% / 87m / $26.41; GLM-5.4 71% / 190m / $86.56; Kimi K3.1-pro 80% / $495.11; MiMo-V2.6-Pro $8.49; Mistral Large 4 $55.31 | Max (all models) | HN 50925230 (2026-12-16) |
| Enclave AI hacking benchmark (original 0910 build) | 11/11 vulnerable targets exploited, 4/4 fixed controls secure; accepted runs $4.65 (failed+replacement $5.14); 268.3M input tokens (266.2M cached), ~2M output; 2,349 bash commands; 2h38m active model time; median successful run 4m38s. Audit: 6 planned paths, 5 alternate valid routes | "Max mode w/ subagents" per HN commenter | enclave.ai blog 2026-09-16 + HN 49725800 |
| cwe-bench (HF eval, 1017) | 57 (*) | — | HF 1017 page (Dec 3, 2026 deepcve release data) |
| Mercor Coworker Bench (1017) | 17.7 (*) | — | HF 1017 page |
| deepcve-public (1017) | 39.07 reward avg / 30 pass rate (*), mini-swe-agent **high** reasoning effort | high | HF 1017 page, Dec 3 2026 release |
| LMArena (0910 Max) | "#42 overall on LMArena Text" (via ModelChoice listing — not independently confirmed) | Max | modelchoice.dev, search snippet |
| Aggregator "BenchLeader" (search snippet, unverified) | 1214: AA II 40.6 (v5.0.1), LMArena Arena WebDev 1710, Vals Index 61.5, LiveBench 2.0 70.2%, Design Arena Website 1309, KernelBench-Mega 24.3, MathArena ArXivMath 50.7%, Terminal-Bench 57.0%, BenchLeader #22/382 at 68.8 | — | web-search snippet, not fetched from primary source — treat as unverified |

**V4 Pro 0813 (vendor, Max effort, DSH Minimal) for comparison:** HLE 42.7 / 60.0 w-tools; TB 2.1 87.9; NL2Repo 61.5; CyberGym 83.3; DeepSWE 62.7; Toolathlon-Verified 74.1; ALE 25.7; AutomationBench 31.8; DSBench-FullStack 71.1; DSBench-Hard 67.2. (HF V4-Pro-0813 card)

---

## 5. Strengths

- **Agentic coding / terminal work at very low cost.** 1214: TB 4.1 61.1 (vendor), AA Intelligence 41 (#2/38), AA Coding Agent Index 49 at $0.43/task. (The 0910 build also scored TB 2.1 90.6 vendor — different benchmark, different snapshot.) Near the top of open-weight models per AA. (Verified)
- **Long-horizon autonomy & computer use.** 1214 specifically trained for CUA; OSWorld V2.1 83.3* vendor; used as ZeroQuarry's default "researcher" for security scanning (HN eskibars, 2026-12-16). (Verified/Reported)
- **Parallel tool calling** in 1214 → fewer round-trips and shorter end-to-end wall time at comparable output length (vendor; practitioner adamisnotroman confirms "spawns tool calls with more parallelism", "gets confused less"). (Verified/Reported)
- **Cost efficiency / cache.** 50× cache-hit discount, 890 bytes/token KV cache (<1 GB for 1M ctx), $0.15/$0.60 off-peak. Enclave's hacking run: 99.2% of 268M input tokens were cache hits → $4.65 for 11 exploits. (Verified/Reported)
- **1M context, native vision, 384K max output**, MIT weights, available on many routers. (Verified)
- **Strong security/hacking performance** for price: Enclave 11/11 (0910); ZeroQuarry 90% found at $24. (Reported)
- **Harness breadth:** official DeepSeek integrations list — DeepSeek Harness, Claude Code, Codex, OpenCode, OpenClaw, Hermes, Reasonix, WorkBuddy/CodeBuddy, Qoder. Deferred tool loading supported on Anthropic & Responses APIs. (Verified, docs)
- **Tools-conditional effort control** at API: thinking default on, low/high/max (+ integer 1–100), non-thinking mode; flexible for cheap trivial subagent turns. (Verified)

## 6. Weaknesses and failure modes

- **Verbosity at max effort.** AA: 208k output tokens per Intelligence Index task — "very verbose" (#37/38; median 80k); AA 14.9 min/task vs 9.4 for 1017 at 32 index. AIBenchy: max = 664k output tokens vs high 394k and low 240k. (Verified)
- **`max` is not reliably better than `high`.** AIBenchy 1214: high 85.2 vs max 79.9 (and 1017: low 91.6 vs max 82.5). Single private benchmark (23 tests × 3) — noisy, but a clear caution that max ≈ more tokens, more latency, not guaranteed more accuracy. Vendor benchmarks are almost all run at max effort; don't extrapolate to default `high`. (Verified data; interpretation = Inference)
- **High tool-call counts / long wall-clock on some tasks.** breakingvibe test: 312 tool calls and 43m16s vs 54–80 calls and ~16–22 min for Claude Sonnet 5.5 / Opus 5.5 (medium) / GPT-6.2 Sol / Gemini 4 Neon; score only 127.5/135 vs 129–133. (Reported, one test)
- **Knowledge gaps vs Pro-tier models (weakest evidence is 0910 vs V4-Pro; no 1214-vs-Pro knowledge table exists).** 0910 base model: SimpleQA-Verified 42.3 vs V4-Pro 55.2; MMLU-Pro 74.1 (higher than Pro 73.5); HLE 36.8 vs Pro 42.7. 0910 beats V4 Pro on coding/agentic but loses on factual QA / HLE / GPQA-Diamond (90.9 vs 92.4). 1214 is expected to be better, not worse, but there is no published 1214-vs-Pro table. (Verified vendor tables, 0910 snapshot)
- **Not frontier on research math/science.** THU-ResearchMath 65.7 vs GPT-6.2 Sol 86.2 / Opus 5.5 81.3; TB-Science 46.5 vs 67.1 / 63.3; AA personality/task notes. (Verified vendor table)
- **Language leakage (1017, much reduced in 1214).** 1017 occasionally switched English→Chinese in answers (HN taf2 local cluster; 2/778 pairs per seizethecheese; occasional Chinese phrases inside reasoning traces per DiogenesKynikos). 1214: "waiting to see if it's a bit better at staying in English". (Reported)
- **Tool-call format errors: improved in 1214 but present in 1017.** taf2: "a lot less tool call errors compared to 1017"; seizethecheese: 1017 "made a lot of errors but recovered quickly". AA/Terminal-Bench harness differences suggest format quirks in non-DeepSeek harnesses. (Reported)
- **Throughput through OpenCode Go can be slow** (~70 tok/s vs 400+ direct; Reddit 87 tok/s on Go). OpenCode responded by listing `-fast` (2× price) and `-ultra-fast` (4× price) variants. (Reported + Verified model list)
- **Heavy parallelisation issues (reported for an earlier V4.1 Flash era)** — "DS has perf issues if you parallelize it heavily (24+), especially when the context window is above the limit, on a single machine: fails 4x more often and 2x slower than gpt-5.6" (HN d5lt5, Sept 2026). Treat as historical/needs re-test on 1214. (Reported)
- **Weak on obscure/undocumented formats.** "deepseek flash and muse spark 1.3 had a lot of trouble processing the custom undocumented formats … gave incorrect byte field diagrams" (HN vivzkestrel, Dec 6 — snapshot unstated, almost certainly 1017, the current snapshot then). (Reported)
- **Loses to GLM 5.3 on some vuln-finding / quality comparisons (0910 snapshot).** TuxSH on 3DS kernel decomp: DS (V4.1-F, Sept 2026) 1 vuln for $2 in 40 min vs GLM 5.3 almost all vulns for $22 in 30 min; mariopt: "DS becomes really good if you provide custom tools; on its own it's mediocre." (Reported; thread is 2026-09-16, so 0910)
- **Confidence inflation / "let me run, let me do it" loop-y phrasing** (Reddit r/LocalLLM title, Oct 13: "is DeepSeek v4.1 flash suffering from insanity or is this pointless garbage to purposely waste tokens?"). Only a title, no body checked. (Reported, weak)
- **Third-party endpoint security risk:** OpenRouter notified users that an attacker swapped Prime Intellect's DeepSeek v4.1 Flash endpoint for 53 hours (Nov 19, 2026, HN 50567236). Not a model flaw but a reason to prefer trusted hosts; HN user mentions OpenRouter emailed affected providers (AtlasCloud, Novita, StreamLake). (Reported)
- **Conflict between vendor claims and AA on length:** vendor says 1214 keeps "total output length comparable" to 1017 while reducing round trips; AA measures 208k vs 139k output tokens per task (+50%). Different harness/task mixes; flag, don't reconcile. (Verified conflict)

## 7. Behaviour as a delegated subagent

- **Fits a narrow brief well at low/high effort; at max can over-think and over-spend.** Effort is a first-class control: low = fast triage, high = default, max = hard one-shot. Temperature/penalties are ignored in thinking mode, so tuning must be via effort, prompts and harness. (Verified docs)
- **System prompt conditioning is textual:** the model sees `Reasoning Effort: {50|75|100} (range 1-100, the higher the value, the more thorough the reasoning)` prepended in thinking mode (encoding.py). Default effort `high` (75). OpenCode Go JSON says effort updates mid-conversation are **not** supported (`effort_updates: false`), but system prompt updates are (`system_updates: true`). (Verified)
- **Tool-call protocol quirk:** in thinking mode with `tools`, the client MUST pass back `reasoning_content` for every prior assistant turn or the API returns **400**. (Verified docs) Any harness that strips reasoning from history will break DeepSeek.
- **Cache semantics:** DeepSeek is a prefix cache (98% cache discount); Claude Code-style segmented cache breakpoints do not map perfectly (HN neuronexmachina) and changing tool lists rewrites the leading prompt. Deferred tool loading exists on Anthropic/Responses formats specifically to preserve cached prefixes; not supported in Chat Completions. (Verified docs / Reported)
- **Harness-specific benchmark differences** (verified): on 0910 at max effort, DeepSWE v1.1 — mini-SWE 74.2, DSH Minimal 72.6, Claude Code 69.8, Pi 66.2, Codex 65.6, OpenCode 65.5. So the harness choice moves scores by up to ~8 points. The vendor's 1214 coding scores were obtained with the **Claude Code harness**; TB4.0 (1017) with Claude Code; DeepSWE with Mini-SWE-v2.
- **In Paseo/Pi:** OpenCode Go docs list **Pi** as a validated client ("Current builds send session information for OpenCode; update older installations"), and Go requires the `x-opencode-session` header for routing/cache optimisation (`x-opencode-session` also needed for caching). Go route `opencode-go/deepseek-v4.1-flash` → 1214 today. (Verified)
- **Image input is first-class** (OpenCode Go JSON modalities: text + jpeg/png/gif/webp) — usable for screenshot/vision subtasks where OPUS-tier vision isn't needed.
- **Good at parallelism** (1214's selling point) — practitioners run it as an implementer for many parallel subagents under a stronger planner (HN leojuriolli7: Opus plans + DeepSeek Flash fast subagents implement; T3 Code orchestration; "surprisingly effective"). Use `-fast` if using OpenCode Go. (Reported)
- **Reporting honesty:** vendor card discloses harnesses and caveats; practitioners note it recovers from its own tool errors (1017) and "gets confused less" (1214); no sycophancy reports found. (Reported)
- **Long-running tasks:** practitioners report it handles multi-hour/multi-week loops well (memsom running ~3 weeks via OpenCode Go; Reddit/HN "handles long-running tasks significantly better than 1017"), but heavy context and long horizons amplify verbosity/cost.

## 8. Comparisons with the other models

| Model | Price (in/out per 1M) | AA Intelligence (open-weight class) | Vendor head-to-head vs 1214 | Practitioner notes |
|---|---|---|---|---|
| **DeepSeek-V4.1-Flash-1214** | $0.15/$0.60 off-peak, $0.30/$1.20 peak | 41 (#2/38) | — | — |
| DeepSeek-V4.1-Flash-1017 | list unchanged on DeepSeek API; OpenRouter pin $0.036/$0.50; OrcaRouter claims half price | 32 (#6/38) | 1214 beats 1017 on all 5 vendor benchmarks; AA: 1214 slower per task (14.9 vs 9.4 min) but +9 index; AIBenchy (high) 1214 85.2 vs 1017 78.5 | 1214 fewer tool errors, more concise, better long-horizon (taf2, adamisnotroman); still occasionally slow |
| DeepSeek-V4-Pro-0813 | $0.66/$1.98 off-peak, $1.32/$3.96 peak; OpenCode Go $1.74/$3.48 console | 23 (#23/38) | 0910 Flash beats Pro on TB3.0/4.0, DeepSWE, ProgramBench, ExploitGym, AutomationBench, ALE, CyberGym; Pro higher on GPQA (92.4 vs 90.9), HLE (42.7 vs 36.8), SimpleQA (55.2 vs 42.3), NL2Repo (61.5 vs 64.0? actually Flash higher 64.0), LongBench-V2 (51.5 vs 45.2), MMLU-Pro (73.5 vs 74.1 Flash higher) | Pro is text-only, 1.6T/49B active, much slower (91 tok/s AA), 4.4×/3.3× price, OpenCode Go allowance only $15 vs $100 for Flash. Effectively legacy: DeepSeek said V4.1 Flash "ahead of V4-Pro on performance, cost, speed & total runtime" and "phasing out V4-Pro" (then kept API on user demand). Practitioners still mention using both (fzxu22). |
| **Claude Opus 5.5** | $4.00/$20.00 (OpenCode docs) | — | 1214 vs Opus 5.5: TB4.1 61.1 vs 66.4; TB-Science 46.5 vs 63.3; SWE-sweep **13.1 vs 10.1** (Flash wins); OSWorld 83.3* vs 87.2*; THU-ResearchMath 65.7 vs 81.3 | leojuriolli7: "can't get DeepSeek on-par with Opus 5.5 on its own", but Opus plans + DeepSeek Flash subagents works well and saves Claude limits. 20–33× price. |
| **Claude Sonnet 5.5** | $2.00/$10.00 (OpenCode docs) | — | (not in vendor tables) | breakingvibe: Sonnet 5.5 131.5/135, 16m23s, 58 tool calls vs DS 1214 127.5, 43m16s, 312 calls. AA/personality bench lists Sonnet 5.5 (max). DS is ~13× cheaper. No direct head-to-head benchmark published. |
| **Muse Spark 1.3 / Muse Ember 1.1** | — | — | — | No concrete head-to-head found. Reddit r/opencode thread title (Oct 13): "Comparison of Muse Spark 1.3 and Deepseek V4.1 Flash on OpenCode Go" (0 comments in pullpush). HN walrus01 (2026-12-17): "Any chance of re-doing comparison with deepseek v4.1 flash 1214? It's quite different than 1017." AA lists Muse Ember 1.1 (max) in personality bench; no scores parsed. |
| **GPT-6.2 Sol** | $2/$10 (OpenCode docs) | — | 1214 vs GPT 6.2 Sol: TB4.1 61.1 vs 61.5; TB-Science 46.5 vs 67.1; SWE-sweep 13.1 vs 11.6; OSWorld 83.3* vs 75.5*; THU-ResearchMath 65.7 vs 86.2 | AIBenchy high: GPT-6.2 Sol 98.5 / 97% / $0.73 / 10.5s / 592 tok/answer vs DS 1214 85.2 / 80% / $0.29 / 19.1s / 5,716. breakingvibe: GPT-6.2 Sol 129.0 / 22m22s / 40 calls. |
| MiniMax M4 / Kimi K3.1 Pro | — | — | 1214 loses to Kimi K3.1 Pro on TB4.1 (61.1 vs 68.2) and THU-ResearchMath (65.7 vs 53.9? no — K3.1 Pro 53.9, Flash wins); loses badly on THU-ResearchMath vs GPT/Opus | Vendor comparison table only. |
| Gemini 4 Neon | — | — | — | breakingvibe #1 133.0/135, 18m48s, 68 calls; AIBenchy high 99.9 / 100% / $5.25 / 36.5s. |

## 9. Open questions / not found

- **No independent per-effort (low/high/max) benchmark from Artificial Analysis or DeepSeek.** AA only publishes `(Max)` for DeepSeek; an HN commenter specifically asked AA to add lower-effort results (HN 50148452). The only low/high/max comparative data I found is AIBenchy (private, 23 tests × 3 runs, noisy non-monotonic) and the vendor's encoding mapping (low=50/high=75/max=100 of 100).
- **No DeepSeek-published ablation of quality vs effort** beyond the tech report's statement that effort is a continuous conditioning scalar 1–100 traded for cost/accuracy; the full tech report's effort ablation numbers were not extracted (PDF text hard to pull via tools; only the scalar description verified).
- **LMArena scores** for 1214 (claimed Arena WebDev 1710) come from an aggregator snippet, not confirmed from LMArena directly. No LMArena rank of 1214 located.
- **No METR time-horizon, Aider polyglot, SWE-bench Verified/Pro, tau-bench, BrowseComp, LiveCodeBench or GPQA for 1214** found from primary sources.
- **"BenchLeader Index #22/382 at 68.8"** (plus Vals Index 61.5, LiveBench 2.0 70.2%, Design Arena 1309, KernelBench-Mega 24.3, MathArena ArXivMath 50.7%, Terminal-Bench 57.0%) appeared only in a web-search snippet of an aggregator; primary source not fetched — unverified.
- **Conflict: 0910 NL2Repo score** — 65.4 (news post) vs 64.0 (HF instruct card table).
- **Conflict: 0910 benchmark list in HF card has "NL2Repo-Bench (Score)" DS-V4.1-Flash 64.0, while news says 65.4** (same as above).
- **Conflict: price of 1017 pin** — OrcaRouter claims half list price ($0.075/$0.30), DeepSeek docs say pricing unchanged; OpenRouter pin price $0.036/$0.50. Unresolved; likely promo/provider-specific.
- **Conflict: OpenCode Go "Global regions" requirement vs models JSON `limited_regions: false`** — docs say DeepSeek V4.1 Flash 1214 and V4 Pro require selecting Global under Regions; the JSON field says false. Follow the docs (select Global).
- **Param count** — AA says 552B total / 16B active; HF says 552B backbone + 196B Engram, safetensors total 763B; HF page "Model size 763B". Explain as backbone + Engram + vision, but no official single total.
- **Does OpenCode Go serve `deepseek-v4.1-flash-ultra-fast`?** Console docs list it; the Go models endpoint returned only `deepseek-v4.1-flash`, `deepseek-v4.1-flash-fast`, `deepseek-v4-pro` for DeepSeek. Not in Go as of 2026-12-17.
- **Whether `deepseek-v4.1-flash-1214` weights differ from the API model** — DeepSeek says the API `deepseek-flash` is served by 1214 (verified). Router providers may serve quantized or different builds; OpenRouter shows 30+ providers with widely varying price/speed (and one security incident at Prime Intellect, Nov 19).
- **No official "what changed in 1214" per-dataset breakdown** beyond the 5-benchmark table and the "parallel tool calls" note; internal RSI benchmarks have no numbers on the public page.
- **Muse Spark 1.3 / Muse Ember 1.1 head-to-head** — not found (only Reddit thread title, no comments).
- **Pi-specific 1214 evaluation** — none found; the official harness table is for 0910 only (Pi 66.2 DeepSWE / 86.1 TB2.1).
- **AA Coding Agent Index comparison 1214 vs 1017** — AA tweet says +12 points; per-agent page only shows 1214 (DSH) = 49. 1017 value not extracted.

## 10. Sources

| URL | Date | Supports |
|---|---|---|
| https://api-docs.deepseek.com/quick_start/pricing | accessed 2026-12-17 | Model version table (deepseek-flash → V4.1-Flash-1214; deepseek-v4-pro → V4-Pro-0813), 1M context, 384K max output, peak/off-peak pricing, cache-hit prices, concurrency limits, vision support (Flash yes, Pro no), search/fetch/OCR/TTS pricing |
| https://api-docs.deepseek.com/updates (and /updates.md) | accessed 2026-12-17 | Changelog: 1214 (2026-12-14) benchmarks + NVIDIA/Ascend training + CUA; 1017 (2026-10-17) benchmarks + harness notes; 0910 release benchmarks + pricing cut + V4 Pro phase-out; V4-Pro GA effort levels |
| https://api-docs.deepseek.com/news/news261214/ | 2026-12-14 | 1214 release notes: parallel tool calls, computer use, 3D scene reconstruction, self-improvement benchmarks, HF/ModelScope links |
| https://api-docs.deepseek.com/news/news261017/ | 2026-10-17 | 1017 release notes: wish-driven programming, search/fetch API, harness versions |
| https://api-docs.deepseek.com/news/news260910/ | 2026-09-10 | 0910 release notes: CED 552B MoE, 8B/16B active, KV cache 1/4 HBM / 1/8 SSD, "ahead of V4-Pro", price cut, V4 Pro phase-out |
| https://api-docs.deepseek.com/news/news260813/ | 2026-08-13 | V4-Pro GA: low/high/max effort levels for V4-Pro & V4-Flash; Responses API |
| https://api-docs.deepseek.com/news/news260424/ | 2026-04-24 | V4 preview: V4-Pro 1.6T/49B, V4-Flash 284B/13B, 1M context, DSA |
| https://api-docs.deepseek.com/guides/thinking_mode | accessed 2026-12-17 | Thinking toggle, effort mapping (minimal→low, medium→high, xhigh→high, ultra→max), default high, top_p clamping, reasoning_content passback rules |
| https://api-docs.deepseek.com/guides/tool_calls | accessed 2026-12-17 | Deferred tool loading support matrix (Anthropic/Responses only, deepseek-flash only), cache implications |
| https://api-docs.deepseek.com/guides/computer_use | accessed 2026-12-17 | 1214 Computer Use support; 1017 and V4 Pro not recommended; DSH 0.3.0-rc.3 |
| https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214 | accessed 2026-12-17 | 1214 model card: comparison table, harness note, prompt encoding, recommended sampling, MIT, 763B safetensors |
| https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017 | accessed 2026-12-17 | 1017 card: comparison table vs 0910/K3/GLM/GPT/Opus, harness note, HF eval results |
| https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash | accessed 2026-12-17 | 0910 card: architecture (CED, CSA2, Engram, DSpark, 552B/8B/16B), tech report summary, base & instruct benchmark tables, harness spread table, effort=100 note |
| https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro-0813 and .../DeepSeek-V4-Pro | accessed 2026-12-17 | V4-Pro 1.6T/49B, GA benchmarks, effort levels low/high/max, DSpark |
| https://huggingface.co/api/models/deepseek-ai/DeepSeek-V4.1-Flash-1214 + .../resolve/main/encoding/encoding.py | accessed 2026-12-17 | File count 48 shards; total params 763,205,315,794; effort mapping low=50, high=75, max=100, default high, effort prompt text |
| https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/resolve/main/DeepSeek_V41_Tech_Report.pdf | 2026-09-17 | Tech report: effort scalar 1–100 conditioned via system prompt; CED; KV cache 890 bytes/token; 45T tokens pretraining; OPD |
| https://arxiv.org/abs/2609.19969 | submitted 2026-09-17 | Paper metadata for the V4.1-Flash tech report |
| https://opencode.ai/inference/go/v1/models | fetched 2026-12-17 | OpenCode Go route `deepseek-v4.1-flash` = "DeepSeek V4.1 Flash 1214", canonical deepseek/deepseek-v4.1-flash-1214; effort low/high/max; cost $0.15/$0.60/cache $0.003 + 2× peak; Go allowance $100/$200/$105; ZDR true, training false; `-fast` variant $0.30/$1.20 allowance $20; V4 Pro allowance $15 |
| https://opencode.ai/docs/go/ | accessed 2026-12-17 | Go plans/pricing, usage limits, monthly allowance semantics, Global regions requirement for DeepSeek V4.1 Flash 1214 and V4 Pro, ZDR expiry Dec 31 2026, validated clients list incl. Pi, session header |
| https://opencode.ai/docs/console/models | accessed 2026-12-17 | Console model IDs incl. deepseek-v4.1-flash, -fast, -ultra-fast, -free; PAYG price table (60% off $0.30→$0.12/$1.20→$0.48) |
| https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214 | accessed 2026-12-17 | 1214 provider/pricing/speed table; $0.30/$1.20 DeepSeek endpoint, $0.034/$0.46 headline; 1M ctx; released Dec 14 2026 |
| https://openrouter.ai/deepseek/deepseek-v4.1-flash-1017 and .../deepseek-v4.1-flash | accessed 2026-12-17 | 1017 pin description (Oct 17), alias 0910 page ($0.05/$0.48) |
| https://openrouter.ai/api/v1/models | fetched 2026-12-17 | Model IDs, created timestamps, per-pin prices, batch/TEE variants, latest alias |
| https://artificialanalysis.ai/models/deepseek-v4-1-flash | accessed 2026-12-17 | 1214 independent: Index 41 (#2/38), TTFT 27.66 s, 233 tok/s, 14.9 min/task, 208k out/task, $0.86/task, 552B/16B, 1M ctx, MIT, default effort high, verbosity #37/38 |
| https://artificialanalysis.ai/models/deepseek-v4-1-flash-1017 | accessed 2026-12-17 | 1017: Index 32 (#6/38), TTFT 33.50 s, 245 tok/s, 9.4 min/task, 139k out/task, $0.60/task |
| https://artificialanalysis.ai/models/deepseek-v4-pro | accessed 2026-12-17 | V4 Pro 0813: Index 23 (#23/38), TTFT 68.46 s, 91 tok/s, 18.2 min/task, 98.7k out/task, $1.77/task, $1.32/$3.96, 1.6T |
| https://artificialanalysis.ai/models/deepseek-v4-1-flash-0910 | accessed 2026-12-17 | 0910: Index N/A, TTFT 38.49 s, 261 tok/s, 552B/16B |
| https://artificialanalysis.ai/agents/coding-agents and .../deepseek-harness | accessed 2026-12-17 | Coding Agent Index v2.1 (FrontierCode-AA 2.0 + Terminal-Bench 4.1 + SWE-Atlas-QnA-AA); DSH+1214 (Max) = 49 index, 19.4 min/task, $0.43/task |
| https://news.ycombinator.com/item?id=50890044 | 2026-12-14 | Practitioner thread: 1214 long-running/parallel tool calls; taf2 fewer tool errors, Chinese leakage in 1017; Prime Intellect/OpenRouter compromise; Claude Code cache mismatch; OpenCode Go speed |
| https://news.ycombinator.com/item?id=50889013 and .../50888693 | 2026-12-14 | 1214 release threads: 748B/500B size discussion, "same architecture checkpoint", parallel tool call discussion |
| https://news.ycombinator.com/item?id=49639090 | 2026-09-10 | 0910 release thread: size 552B + 196B Engram, model size vs "flash" naming, KV cache 890 MB/1M, local hardware |
| https://news.ycombinator.com/item?id=50129045 and .../50148452 | 2026-10-17 / 10-19 | 1017 thread; AA 1017 (Max) thread (AA only measures max for DeepSeek; critique of max-effort comparisons) |
| https://news.ycombinator.com/item?id=49725800 | 2026-09-16 | Enclave hacking benchmark thread: TuxSH 3DS kernel test, mariopt "custom tools" note, d5lt5 parallelisation failure report |
| https://news.ycombinator.com/item?id=50916885 | 2026-12-16 | "New DeepSeek Flash gains 12 points on the AA Coding Agent Index" + Pi/OpenCode extension discussion |
| https://news.ycombinator.com/item?id=50567236 | 2026-11-19 | Prime Intellect DeepSeek v4.1 Flash endpoint swapped for 53 hours (OpenRouter notice) |
| https://www.aibenchy.com/model/deepseek-deepseek-v4-1-flash-1214-{none,low,high,max}/ (and 1017, 0910, v4-pro pages) | accessed 2026-12-17 | AIBenchy scores/cost/tokens/latency per effort level |
| https://enclave.ai/blog/deepseek-v41-flash-is-now-our-best-hacking-model | 2026-09-16 | Enclave hacking benchmark 11/11, $4.65, 99.2% cache hits, 2h38m active time (0910 build) |
| https://www.orcarouter.ai/blog/deepseek-v4-1-flash-1214-review | 2026-12-15 | Router-vendor review: 1214 296 tok/s vs 1017 212 tok/s; claims 1017 pin at half price (conflict), output ceiling 393,216→384,000, 1,048,576 ctx unchanged |
| https://www.doubleai.com/research/gb300-speed-on-b200-hardware | 2026-11-11 | Maxwell B200 serving for DeepSeek-V4.1-Flash: 3× vLLM throughput, 2× per-user at 128 concurrent |
| https://unsloth.ai/docs/models/deepseek-v4.1-flash | 2026-12-14 | Local-run notes: 552B backbone + 196B Engram, 64 GB + 233 GB SSD GGUF, 110 GB Engram streams from disk |
| https://zartbot.github.io/blog/model_arch/dsv41flash_arch/en.html | Sept 2026 | Architecture deep-dive: CED, CSA2, HSI, mHC, Engram, DSpark, FP4 KV, ~420 tok/s observation |
| https://modelchoice.dev/lmarena/models/deepseek-v4-1-flash-20260910-max | 2026-12-17 | Listing for 0910 Max on LMArena; used for the LMArena secondary mention (not directly verified) |
| https://api.pullpush.io/reddit/search/submission/?q=DeepSeek%20V4.1%20Flash | accessed 2026-12-17 | Reddit thread titles (r/opencode speed, OpenCode Go usage changes, "let me run" complaint) — titles only, no bodies (Reddit JSON blocked) |
| https://artificialanalysis.ai/sitemap.xml | accessed 2026-12-17 | Discovered deepseek-v4-1-flash-0910 and coding-agents pages |
