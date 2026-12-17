# Setup file schema (draft)

DRAFT. The shape of `.pi/paseo-orchestration/setup.json` that every
script reads. Its location and contents are still to be settled in Aaron's run-files session (v2
planning B5). Scripts take the file's path as an argument (`--setup`) and
never assume where it lives.

Everything the skill generates lives in `.pi/paseo-orchestration/`, next
to the setup file, so it moves with it if B5 moves it:
`notes/<N>.md` (leads' notes, created by `spawn-args.py`), `reviews/`
(review files, unless `reviews.committed` is true), `merge-log/`,
`wave-state.json` (the orchestrator's state, `poll.py`'s default), and
each script's own files under `<script>/` (`gate/`, `ci-wait/`, `poll/`).
`gate.py`'s slow-gate lock is the one exception: it's host-wide, under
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
      "<role>": { "provider": "claude/claude-opus-5-5",
                  "thinkingOptionId": "xhigh", "modeId": "auto" }
    },
    "stages": [
      { "stage": 1, "kind": "loop", "disposition": "discretion", "cap": 4,
        "reviewer": { "provider": "claude/claude-sonnet-5-5",
                      "thinkingOptionId": "xhigh", "modeId": "auto" } }
    ],
    "roundCap": 4
  },
  "poll": { "interval": 120, "stallAfter": 1200, "noticeGrace": 300,
            "usageThreshold": 90,
            "usageLookahead": 600, "maxLifetime": 43200,
            "usageSources": ["claude", "opencode-go"] }
}
```

`poll` is optional; every key in it has a default (`poll.py --help`), and
command-line flags override it.

- `package.roles` keys are role file names without `.md`: `scoper`,
  `lead`, `scout`, `implementer`, `nit-fixer`, `merger`, `merge-reviewer`,
  `feedback-collector`. Reviewers are per stage, under `stages`, not in
  `roles`.
- `provider` is the exact `create_agent.provider` string (`models.md`).
  `modeId` is present only when the harness has modes.
- `branchPattern` contains `{N}`, replaced by the issue number.
