# Models

Which model gets a piece of work. Read the rules and the picking table
here, pick one to three candidates, then read each candidate's file in full
before you decide. Don't read every model file. This guide is for the
helpers you pick; the run's roles (leads, reviewers, the merger) take
their models from a package (`packages.md`), which can overrule it.

You choose a shorthand and a thinking level; `spawn_args.py` turns them
into exact spawn values from `models.json` and refuses a model or level it
doesn't allow. Never write a provider string yourself. After a spawn, check
that the `create_agent` response shows the provider and thinking the script
rendered.

| Shorthand | Model | Pick it for | File |
|---|---|---|---|
| `opus` | Claude Opus 5.5 | Leads, scoping, hard or open-ended work, final review. Widens scope unless told not to. | `opus.md` |
| `sonnet` | Claude Sonnet 5.5 | Bounded work that needs judgment, routine review. Falls behind Opus on the hard tail. | `sonnet.md` |
| `deepseek` (`dsf`) | DeepSeek V4.1 Flash 1214 | Scouting, checkable implementation, long terminal loops, at a fraction of Claude's cost per task. Weak reviewer, unreliable "verified". Most of our own run evidence. | `deepseek.md` |
| `ember` | Muse Ember 1.1 | The cheapest option for bounded, checkable work. Evidence is thin (released 2026-12-08). | `ember.md` |

Written 2026-12-17. Models and routes change monthly: treat anything older
than about a month as stale, and say so when you rely on it.

**Evidence.** Mostly web research (benchmarks, vendor docs, practitioner
reports), not our own runs. ✓ means checked against the vendor's docs.
**ours** means our own cobrowser runs. Everything else is reported: good
enough to choose a model, not to quote as fact.

## Rules for every model

1. **Compare cost per task, not price per token.** Models differ
   several-fold in tokens spent on the same task. Sonnet is half Opus's
   price per token ✓ but at `max` costs the same per task.
2. **Don't default to the top thinking level.** For all four models, the
   top level was reported no better than the one below it on most work, at
   1.5–3× the time and cost, and it can spend the whole output budget
   thinking and return nothing. Use it only for long, hard agentic runs,
   after the level below failed.
3. **A cheap model's "done" or "verified" is a claim, not evidence.**
   DeepSeek and Ember report unfinished or unchecked work as done
   (**ours**: a DeepSeek scout reported "all citations verified" with 34
   wrong line numbers). Re-run the proving command yourself, and check a
   cited `file:line` before acting on it. Opus and Sonnet are better here,
   not exempt.
4. **Delegate work that is big or splits cleanly.** In Anthropic's own
   measurement ✓, an Opus lead with Sonnet subagents matched Opus alone at
   about a third less cost, but only on work bigger than one context
   window. On one dependent chain that fits in one context, the lead's own
   model at lower effort won. Cheap models change the arithmetic (per task,
   DeepSeek costs a half to a twelfth of Sonnet, Ember a twentieth or
   less), but the coordination cost stays.
5. **Give cheap models checkable work.** **ours**: DeepSeek did well on leaf
   modules with a committed interface and acceptance it could run, and
   badly on behavior-heavy code it couldn't run. Reports say the same of
   Ember. If nothing can check the result by running something, it goes to
   Opus or Sonnet.
6. **Put the whole brief in the prompt**: the goal, the files in scope, a
   "do not" list, the command that proves it works, a named finish line
   ("done means X passes"), and the report format you want back. Ember
   skips skills, and `AGENTS.md` lines barely change what it does.
7. **Security work on Claude can silently run on an older model.** Opus 5.5
   and Sonnet 5.5 fall back to Opus 4.8 / Sonnet 5 when a cyber classifier
   trips, without failing the request. For security work, check which
   model answered.
8. **The route decides where the code goes** (reported). OpenCode Go keeps
   nothing for DeepSeek under a zero-retention agreement that runs to
   2026-12-31, and keeps Ember prompts 30 days. DeepSeek's direct API
   trains on prompts and stores them in China. Check before sending
   private code.
9. **If you'd push Sonnet past `high`, use Opus instead.** Opus `high`
   scores above Sonnet `xhigh` for less per task, and Opus `xhigh` above
   Sonnet `max`.

## Picking a model

| The work | First choice | Thinking | Why |
|---|---|---|---|
| Read code and report back with `file:line` (scout) | `deepseek` or `ember` | DeepSeek `high`, Ember `xhigh` | Cheap, reads thoroughly. Verify the claims you'll act on. |
| Leaf module, parser, tests against a fixed API, mechanical refactor | `deepseek` or `ember` | DeepSeek `high`, Ember `xhigh` | Checkable by running it. **ours** for DeepSeek. |
| Long terminal or agent loop with a clear end state | `deepseek` | `max` | The one case where `max` measurably helps it. |
| Bounded implementation that needs judgment the tests won't catch | `sonnet` | `high` | Near Opus on average tasks, at lower cost per task. `medium` scored 15 points lower on Anthropic's agentic coding test. |
| Routine review pass | `sonnet` | `high` | Reported good per-PR reviewer. Ember is a cheap first pass with high recall whose findings need triage (56% precision). |
| Hard review, security review, the last review stage | `opus` | `high` | Ahead on the hardest cases, but precise rather than exhaustive (mid-pack recall on a 30-PR benchmark). Never a cheap model alone. |
| Ambiguous, open-ended, multi-file or long-horizon work; integration; leading; scoping | `opus` | `medium`–`high`, `xhigh` for runs over ~30 min | Sonnet falls behind exactly here. |
| Anything that leans on facts it can't look up | `opus` | `high` | Closed-book accuracy: Opus 66%, Sonnet 54%, DeepSeek 39%, Ember 25%. |

## Cost and capability

Artificial Analysis Intelligence Index v5 and its measured cost per index
task, as reported. Rough tiers, not a ranking. On our OpenCode Go plan the
cheap models draw on a monthly allowance, so their real limit is quota,
not dollars.

| Model | Effort | Index | Cost per task | List price, in / out per 1M |
|---|---|---|---|---|
| Opus 5.5 | max | 59 | $10.04 | $4 / $20 ✓ |
| Opus 5.5 | xhigh | 58 | $6.05 | |
| Opus 5.5 | high | 52 | $3.46 | |
| Sonnet 5.5 | max | 55 | $10.02 | $2 / $10 ✓ |
| Sonnet 5.5 | xhigh | 50 | $4.09 | |
| Sonnet 5.5 | high | 41 | $1.64 | |
| DeepSeek V4.1 Flash 1214 | max | 41 | $0.86 | $0.15 / $0.60 off-peak, 2× peak |
| Muse Ember 1.1 | max | 41 | $0.08 | $0.07 / $0.35 |
