# paseo-orchestration v2: evidence research (shared brief)

You are one of nine research agents. Each answers one question from section A
of `v2-planning.md` (in this directory) using data from the latest cobrowser
orchestration runs. Read this file and `v2-planning.md` first.

## Context

- `paseo-orchestration` is a skill (prompts + scripts) that puts a session in
  the orchestrator role: it slices work into tickets, spawns worker and
  reviewer agents through Paseo, relays between them, and merges. The version
  used for cobrowser is commit `abf8c6f`, identical to
  `~/projects/skills/skills/paseo-orchestration` (snapshot copy:
  `skill-at-abf8c6f/`). Read `SKILL.md`, `orchestrator.md`, `worker.md`,
  `reviewer.md`, `packages.md`, `models.md` as needed.
- The skill is a behavioral prototype for "orchard", a future product that
  will mechanize much of this and put a better UI on it. So findings about
  which *patterns* work (and what should become tooling rather than prompt)
  matter more than wording fixes.
- Ignore the older "viceroy" orchestrations. cobrowser is the sample.
- The human (Aaron) no longer reviews code, so review quality is load-bearing.

## Data

- `roster.json`: the 88 Paseo agents from the latest cobrowser runs
  (2026-12-12 to 2026-12-13), from `paseo ls -a -g --json`. Labels carry
  `role` (worker / reviewer / subagent), `issue`, and
  `paseo.parent-agent-id` (who spawned it).
- `usage.json` / `usage.tsv`: one row per agent, built by
  `scripts/build_usage.py`. Fields: transcript path, API calls, `peakCtx`
  (largest single-call context, tokens), token totals, `compactions`
  (auto-compaction events), `paseoCost` (Paseo's cost metric, API-equivalent
  USD), `piCostUsd`, first/last timestamps. Paseo cost sums to ~$542; Aaron
  estimated ~$800 total, so some spend may sit outside this roster (say so if
  you find it, don't chase it).
- Transcripts (the `transcript` field):
  - Claude Code: `~/.claude/projects/<encoded-cwd>/<sessionId>.jsonl`. One
    API response spans several lines (dedupe usage by `message.id`).
    Compaction = a line with `"subtype":"compact_boundary"`.
  - pi: `~/.pi/agent/sessions/<encoded-cwd>/<ts>_<id>.jsonl`; usage on
    `message.usage`.
- Paseo agent records: `~/.paseo/agents/<encoded-cwd>/<agentId>.json`.
  `paseo logs <id>` and `paseo inspect --json <id>` also work.
- Run artifacts in `~/projects/cobrowser/.pi/`: `wave-state.json`,
  `scouts-wave-state.json`, `handoff-*.md` (orchestrator-to-orchestrator
  handoffs), `pause-plan.md`, `briefs/`, `analysis/`, `heartbeat-prompt.txt`,
  `verify/`. Review files: `~/projects/cobrowser/boxes-poc/reviews/`.
- GitHub: the cobrowser repo's issues and PRs (`gh issue view N --comments`,
  `gh pr view N`), run from `~/projects/cobrowser`. Issue #1 is the tracking
  issue.

### The orchestrator sessions (all Claude, cwd `~/projects/cobrowser`)

In order: `964cf4cd` "2a" (opus) → `ee3dd634` "2b" (opus) → `aeacd804`
"2b resume" (sonnet) → `0fc2db20` "2b resume 2" (sonnet) → `352bc1d0`
"paseo issues 26 34" (opus) → `81faa51a` "paseo handoff 26 finish" (opus)
→ `fcba0163` "paseo orchestration issue #1 parallel" (opus). Side sessions
worth knowing: `5b88a7d5`/`b8c93281`/`0f298219` "wave2b takeover",
`3f6085e1` "paseo-orchestration pause", `0b7020fe` "weekly usage
percentage", `ba3d9687` "handoff status session", `12502ee5` "splitting
handoff-26-split.md", `b0f32a64` "paseo #26 model package a xhigh".

## Rules

1. **Read-only.** Do not modify anything outside your own report file: not the
   cobrowser repo, not its worktrees, not GitHub (no comments, labels, edits),
   not Paseo agents (no prompts, archive, or kill). Never send a message to
   any agent from the roster.
2. **Write exactly one file:** `reports/<your-ID>.md` (e.g. `reports/A3.md`).
3. **Off-limits, no exceptions:** `~/terastore` and `~/.mullvad-browser` and
   everything inside them. Don't run recursive commands from `~` that could
   reach them. Don't read dotfiles, `.env` files, keys, or credentials; if you
   hit something sensitive, stop and say so in your report.
4. **Use DeepSeek for context-heavy reading.** Transcripts are large (a worker
   can be 800 API calls). Don't read whole transcripts into your own context.
   Spawn subagents with Paseo `create_agent`, provider
   `pi/opencode-go/deepseek-v4.1-flash`, `settings.thinkingOptionId: "max"`,
   in your own workspace, with `notifyOnFinish`. Give each one a narrow,
   self-contained task (which files, which question, what to return, the
   read-only and off-limits rules above verbatim) and have it return its
   findings as its final response. Archive each once you have its result. Run
   several in parallel when the slices are independent. Prefer `jq`/`python3`
   one-liners yourself for counting; use DeepSeek for reading and judging
   prose. Spot-check anything surprising a subagent tells you against the
   source before you rely on it.
5. **Evidence, not stories.** Every claim cites its source (agent short ID +
   transcript line or timestamp, file path, issue/PR number). Separate
   *verified* from *inferred*. If the data can't answer part of your
   question, say so and name the check that would.

## Report format (`reports/<ID>.md`)

1. **Answer** — 3–6 sentences, plain language, the bottom line.
2. **Evidence** — numbers and quotes with sources. Tables welcome.
3. **Implications for v2** — concrete recommendations, each tagged with the
   `v2-planning.md` item it informs (e.g. `B1`, `E2`), and whether it belongs
   in prompts, in tooling, or in orchard.
4. **Open questions** — what the data couldn't settle.
5. **Method** — what you looked at, which subagents you ran (IDs), and
   roughly what they cost.

Keep it tight: a busy staff engineer should get the point from section 1 and
the shape from section 2. Your final chat response is just: the report path
plus the one-paragraph answer.
