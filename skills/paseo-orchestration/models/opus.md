# Claude Opus 5.5

`opus` · `claude-opus-5-5` · released 2026-09-22 · written 2026-12-17; treat
as stale after about a month. Marks: ✓ = checked against Anthropic's docs,
**ours** = our cobrowser runs, everything else is reported, not verified.

## Verdict

Pick Opus when the work needs judgment that nothing can check by running it:
leading, scoping, ambiguous multi-file changes, integration, hard or final
review, and facts it can't look up. Don't pick it for reading, bulk work, or
anything with a runnable acceptance check; a cheaper model does that at
a quarter to a fortieth of the cost per task. Run it at `medium` or `high`, not `max`. Fable 5.2 is
above it ✓.

## Good for

- **Leads, scoping, open-ended and long-horizon work.** Anthropic's starting
  point for complex work ✓. Sonnet falls behind on exactly this hard tail
  (SWE-bench Pro 89.9 vs 81.3, vendor, `max`).
- **Multi-file changes carried until tests pass.** Anthropic's SWE-bench Pro
  subset: 92.8% solved at `medium`, 95.3% at `high`.
- **Review where a miss is expensive.** CodeRabbit's 13 hardest PRs: 8–10
  caught vs Sonnet 6. **ours**: 0 false positives in 38 review findings; an
  Opus `xhigh` attacker-lens scout found 4 P2s for $14 that six review loops
  missed (different lens and budget, so not the model alone).
- **Facts without retrieval.** AA-Omniscience 65.5% (Sonnet 54%, DeepSeek
  39%, Ember 25%); non-hallucination rate still only 49.7%.
- **Vision and screenshots.** Vals SWE-bench Multimodal 70.2%, first place.

## Bad for / don't use for

- **Reading code to report back.** **ours**: 44% of Opus worker spend (~$171)
  went to turns that only read. Send a scout.
- **Anything a command can check**: leaf modules, tests against a fixed API,
  mechanical edits, bulk extraction. **ours**: DeepSeek did these with zero
  review findings at ~1/55 of Opus's cost per token.
- **Exhaustive bug-finding.** Kodus 30-PR benchmark: 29.8% recall (10th of
  17) at 75% precision. Precise, not exhaustive: add a second lens.
- **Drafting under legal, policy or business constraints without a do-not
  list.** Writer preprint: silently changed lawful instructions in 42.8% of
  145 prompts (Fable 5.2 29.7%, others far lower). Competitor-authored,
  unreplicated, contested.
- **Security-adjacent work, unless you check which model answered.** A cyber
  classifier can silently serve Opus 4.8 instead. In Anthropic's Shade test
  64% of valid responses came from the fallback, and every successful prompt
  injection hit it. An open bug shows benign text tripping it, sticky for the
  session.

## Thinking level

`claude` harness: `low`, `medium` (default ✓), `high`, `xhigh`, `max`. No
`off`; thinking is always on ✓.

- `low`: mechanical work with a known pattern. Matches Sonnet `high` on the
  SWE-bench Pro subset (87.4% vs 87.6%, ~$0.12 per solved task). Not for
  bug-hunting: 34 points below `medium` on Anthropic's defect-search test
  (one report only).
- `medium`: bounded, well-briefed work. FrontierCode peaks here and declines
  above it (vendor). SlopCodeBench: `medium` beat `xhigh` on strict passes
  (28 vs 25 of 196) at 4.2× less cost.
- `high`: when `medium` stops one layer short (fixes the handler, misses the
  call sites), cross-layer work, hard review. $0.30 vs $0.22 per solved task.
- `xhigh`: agentic runs over ~30 minutes. AA index 58 vs 52 at `high`, for
  1.75× the cost.
- `max`: avoid. Willison saw it spend the whole 128K output budget thinking,
  twice, and return nothing; a New Stack test hit the same in 2 of 5 runs.
  +1 AA index over `xhigh` for +66% cost and 384 s to first answer. It obeyed
  instructions planted in pasted text more often (7.4% vs ~2%).
- Retries: re-running only a `low` pass's failures at `high` solved ~97% for
  ~$0.17 per task, beating all-`high` (Anthropic, one report only).

## Cost and speed

- $4 / $20 per 1M ✓, twice Sonnet per token ✓. AA cost per index task:
  `medium` $2.45, `high` $3.46, `xhigh` $6.05, `max` $10.04 (Sonnet `xhigh`
  $4.09, DeepSeek `max` $0.86, Ember `max` $0.08).
- AA time per index task: 6.7 min `medium`, 9.0 `high`, 15.6 `xhigh`, 25.7
  `max`. ~110 tok/s at every level; Anthropic rates it "Moderate", Sonnet
  "Fast".
- **ours**: on our cache-heavy mix Opus cost 1.28× Sonnet per token, not 2×,
  and ~55× DeepSeek. A review round cost $2.41 (Sonnet $2.08).
- **ours**: the `claude` harness runs on Aaron's Claude plan, so the limit is
  quota. 3–4 Opus `xhigh` sessions moved usage 13–20 points per 10 minutes.
  Every Opus helper spends quota the lead and implementers also need.

## Briefing it

- **Widens scope, "improves" instructions** (Writer; GitHub #97117: a
  5-item task grew to 8+ subagents and out-of-scope deploy edits). Explicit
  do-not rules restored full compliance in the Writer study. Brief: "Do not:
  <list>. If you think a rule is wrong, list it under 'Suggested changes';
  don't apply it."
- **Ends a turn with a progress report instead of finishing** (Anthropic's
  guide). Brief: "Done means <command> passes and <state>. Keep going until
  then; stop and ask only if you can't continue or before anything
  destructive." Lead: treat a text-only ending as a report, send one
  continuation naming what's left, give up after 2–3.
- **Subagent count misjudged both ways.** Public reports: 24 rollouts where 8
  were asked. **ours**: workers delegated late (at 212–334K context) or never,
  after reading everything themselves. Brief: "Send scouts for reading from
  your first step. At most <N> subagents."
- **Over-produces code, leaves scratch files** (SlopCodeBench: 41K lines of
  temp files in one run). Brief: a size limit, "no unrequested tests, docs or
  refactors", "delete scratch files".
- **Under-grades severity in review** (**ours**: five findings that would
  have made an implementer build the wrong thing were filed P3). Brief:
  "Fail-open on an invariant, or text that would make an implementer build
  the wrong thing, is at least P2."
- **Invents its own rules on long runs and turns overcautious** (Anthropic,
  via Model Behavior Reports). If it starts refusing, ask it to list its
  self-made rules and drop them.
- Give a time budget ("elapsed 340 s of 1200 s"); it responds well. Drop
  "think carefully" lines. Tag pasted untrusted text as coming from elsewhere.

## Checking its work

Trust it more than the cheap models, but "done" and "verified" are still
claims: GitHub reports show "works/verified" without checking, and wrong
`file:line` citations in a review. One routing study counted 5 wrong claims in
Opus scanner reports against 2 in Haiku's.

- Re-run the proving command yourself; spot-check `file:line` before acting.
- Read `git status` and the diff for scratch files and out-of-scope edits.
- Re-grade review severity against your rubric (**ours**).
- For anything security-flavored, confirm Opus 5.5 answered, not a fallback.

## Versus the other models

- **vs Sonnet.** Close on averaged benchmarks (GDPval-AA 1846 vs 1844); Opus
  leads on the hard tail (above). AA's numbers say: if you'd push Sonnet past
  `high`, use Opus. Opus `high` (52, $3.46) beats Sonnet `xhigh` (50, $4.09);
  Opus `xhigh` (58, $6.05) beats Sonnet `max` (55, $10.02). Practitioner runs
  conflict: at `max` Sonnet went 15/15 vs Opus 13/15 for 42% less (both Opus
  misses were budget exhaustion); one bug fix at `medium` cost $2.62 on Sonnet
  vs $9.05 on Opus, both passing. Clear spec plus a test: Sonnet `high`.
  Ambiguity or the hard case: Opus.
- **vs DeepSeek and Ember.** No direct head-to-heads. If a command can judge
  the result, use the cheap model and keep Opus for review or integration.
  Opus earns its cost where nothing runnable checks the work, and on
  knowledge (66% vs 39% vs 25%).
- **Escalation.** Move to Fable 5.2 only when Opus at `xhigh`/`max` falls
  short ✓ (claude.dev: after `xhigh` fails the same problem twice). On the
  SWE-bench Pro subset Opus `xhigh` matched Fable `high` at about half the
  cost.

## Gaps

- No METR time-horizon number: no measured ceiling on unattended run length.
- Opus vs Sonnet as a code reviewer is unmeasured in our runs (A7 confounded
  model and task; it proposes a blind A/B).
- Long context: AA lists Opus behind on AA-LCR, and one Reddit tester saw
  mild degradation near 200K. Nothing measured 500K+.
- How the `claude` harness surfaces the text-only ending, and whether `max`
  hits the same 128K cap there, is undocumented.
- Post-launch "nerf" claims are unresolved; one 85-day series found none.

## Sources

Full reports: `docs/paseo-orchestration/v2-model-profiling-research/`
`deepseek-at-max/opus-5-5.md` and `deepseek-at-high/opus-5-5.md` in the
skills repo (not shipped in installs). Ours: `key-research-findings.md`, A6,
A7.

- AA model page, read 2026-12-17: https://artificialanalysis.ai/models/claude-opus-5-5
- Anthropic cost guide, Sep 2026 runs: https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence
- Anthropic prompting guide, 2026-09-22: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5
- Willison on `max`, 2026-09-22: https://simonwillison.net/2026/Sep/22/opus-and-sol-and-luna/
- SlopCodeBench, 2026-10-15: https://github.com/humanlayer/advanced-context-engineering-for-coding-agents/blob/main/benchmarking-new-models-on-slop-code-bench.md
- Writer preprint, 2026-12-02: https://arxiv.org/abs/2612.03914
- Kodus review benchmark, 2026-12-16: https://kodus.io/en/gpt-astra-vs-claude/
- New Stack Sonnet vs Opus, 2026-10-08: https://thenewstack.io/claude-sonnet-5-5-vs-opus-5-5/
