# skills

Personal collection of agent skills. Install any of them with the
[`skills` CLI](https://github.com/vercel-labs/skills):

```sh
# list what's available
npx skills add aaronhall/skills -l

# install one skill globally (all detected agents)
npx skills add -g aaronhall/skills -s <skill-name>

# update
npx skills update <skill-name>
```

## Skills

| Skill | What it is |
|---|---|
| `paseo-orchestration` | Explicit-only orchestrator role for Paseo multi-agent workflows: per-ticket worker and reviewer agents in isolated worktrees, review loop, merge gate. Invoke with `/skill:paseo-orchestration`; on Claude, start the session with the `claude-po-orchestrator` provider. Never loads automatically. |
| `move-project-to-host` | Explicit-only. Copies a project to another machine over SSH (`rsync`, including `.git` and `.env`), then tries to install dependencies there, after you OK a summary. Run `/skill:move-project-to-host <host> [dest-path]` on the machine that has the project. |
| `opus-directs-deepseek` | Explicit-only, experimental, Opus 5.6 only. Opus directs one task of any kind (code, research, a report, an answer): it plans, decomposes, delegates the subtasks to DeepSeek subagents, reviews and fixes what comes back, and stitches the final result. Logs each run to `~/.local/state/opus-directs-deepseek/ledger.jsonl`. |

## Notes

- Pi reads the universal store `~/.agents/skills/` natively (as well as
`~/.pi/agent/skills/`), so `npx skills add` covers Pi with no manual
symlink step — interactive install lists Pi under Universal. Verify with
`npx skills ls -g` or `ls ~/.agents/skills/`. Older `~/.pi/agent/skills/`
symlinks still work but are redundant; safe to remove them.

## Adding a skill

Each skill is a subdir of `skills/` containing a `SKILL.md` (Agent Skills
spec) plus whatever it needs (`scripts/`, `references/`, `assets/`). For
Codex, add `agents/openai.yaml` with `policy: allow_implicit_invocation:
false` for explicit-only skills; for pi, `disable-model-invocation: true`
in the `SKILL.md` frontmatter does the same. After pushing, install with
the commands above — no release step.
