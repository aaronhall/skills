# skills

Personal collection of agent skills. Install any of them with the
[`skills` CLI](https://github.com/vercel-labs/skills) (the same tool Paseo
uses for its own skills):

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
| `paseo-orchestration` | Explicit-only orchestrator role for Paseo multi-agent workflows: per-ticket worker and reviewer agents in isolated worktrees, review loop, merge gate. Invoke with `/skill:paseo-orchestration`. Never loads automatically. |

## Adding a skill

Each skill is a subdir of `skills/` containing a `SKILL.md` (Agent Skills
spec) plus whatever it needs (`scripts/`, `references/`, `assets/`). For
Codex, add `agents/openai.yaml` with `policy: allow_implicit_invocation:
false` for explicit-only skills; for pi, `disable-model-invocation: true`
in the `SKILL.md` frontmatter does the same. After pushing, install with
the commands above — no release step.
