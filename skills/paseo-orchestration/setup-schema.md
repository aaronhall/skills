# Setup file schema (draft)

DRAFT. The shape of `.pi/paseo-orchestration/setup.json` that every
script reads. Its location and contents are still to be settled in Aaron's run-files session (v2
planning B5). Scripts take the file's path as an argument (`--setup`) and
never assume where it lives.

Everything the skill generates lives in `.pi/paseo-orchestration/`, next
to the setup file, so it moves with it if B5 moves it:
`notes/<N>.md` (leads' notes, created by `spawn_args.py`), `reviews/`
(review files, unless `reviews.committed` is true), `merge-log/`,
`wave-state.json` (the orchestrator's state, `poll.py`'s default), and
each script's own files under `<script>/` (`run_tests/`, `ci_wait/`, `poll/`).
`run_tests.py`'s slow-gate lock is the one exception: it's host-wide, under
`~/.cache/paseo-orchestration/`.

```json
{
  "skillDir": "/abs/path/to/skills/paseo-orchestration",
  "repo": {
    "name": "owner/name",
    "base": "main",
    "branchPattern": "issue-{N}",
    "mainCheckout": "/abs/path/aaron's checkout (never edited)",
    "orchestratorCheckout": "/abs/path/orchestrator's checkout",
    "humanOnly": ["branches or paths agents never touch"]
  },
  "gates": {
    "fast": "shell command, run from the worktree root",
    "slow": "shell command, run from the worktree root",
    "teardown": "shell command, or null",
    "cleanupEvidence": "shell command printing resource counts, or null",
    "parallelSlow": false,
    "ciOnWaveBranches": true
  },
  "definitionOfDone": "free text",
  "conventionsDocs": ["AGENTS.md"],
  "reviews": { "committed": false, "dir": "docs/reviews (only when committed)" },
  "secrets": { "files": [".env"], "copy": "free text: how worktrees get them" },
  "merging": { "strategy": "squash | merge | rebase", "draftPRs": true },
  "package": {
    "name": "A",
    "roles": {
      "<role>": { "model": "opus", "thinking": "xhigh" }
    },
    "stages": [
      { "stage": 1, "kind": "loop", "disposition": "discretion", "cap": 4,
        "reviewer": { "model": "sonnet", "thinking": "high" } }
    ],
    "roundCap": 4,
    "issues": {
      "<N>": { "roles": { "lead": { "model": "sonnet", "thinking": "xhigh" } },
               "stages": [ "...optional: replaces the run's stages for #N" ] }
    }
  },
  "poll": { "interval": 120, "stallAfter": 1200, "noticeGrace": 300,
            "usageThreshold": 90,
            "usageLookahead": 600, "maxLifetime": 43200, "testRunMax": 7200,
            "usageSources": ["claude", "opencode-go"] }
}
```

`poll` is optional; every key in it has a default (`poll.py --help`), and
command-line flags override it.

- `package.roles` keys are role file names without `.md`: `scoper`,
  `lead`, `merger`, `merge-reviewer`, `feedback-collector`. Reviewers are
  per stage, under `stages`, not in `roles`. Scouts and implementers
  aren't in the package: their spawner passes `--model` and `--thinking`.
- `model` is a shorthand from `models/models.json`, and `thinking` one of
  the levels it allows there. `spawn_args.py` resolves both into the
  exact provider, thinking and mode, and refuses anything else.
- `package.issues.<N>` holds Aaron's per-issue choices. For a spawn about
  issue N, a role's entry there wins over `package.roles`, and its
  `stages`, when present, replace the run's (reviewer models and
  dispositions alike). The merger and feedback collector serve the whole
  run and use only the run's entries.
- `poll.testRunMax` (seconds): a test run with no result after this long
  is reported (a hung suite, or one queued behind the host-wide slow lock).
- `poll.usageSources` defaults to the billing sources of every available
  model in `models/models.json`.
- `branchPattern` contains `{N}`, replaced by the issue number.
