# Model shorthand map

The human assigns models per ticket by shorthand and changes them often. Resolve every assignment through this table at spawn time. Never reuse an earlier resolution, and never pick an equivalent on your own.

| Shorthand | Harness | Provider | Model | Thinking |
|---|---|---|---|---|
| `ember` / `muse` | `pi-bare` | `opencode-go` | `muse-ember-1.1` | `xhigh` default, never lower; human rarely overrides |
| `opus` | `claude-bare` | — | `claude-opus-5-6` | human specifies every time; ask if missing |
| `sonnet` | `claude-bare` | — | `claude-sonnet-5-6` | human specifies every time; ask if missing |
| `deepseek` / `dsf` | `pi-bare` | `opencode-go` | `deepseek-v4.1-flash` | `max` default; human may override |

Columns:

- **Harness**: the Paseo agent provider (`pi-bare`, `claude-bare`, `codex`, …), i.e. the agent program that runs the session.
- **Provider**: the billing route inside the harness (`opencode-go`, `openrouter`, …). `—` means the harness has only one.
- **Model**: the model id on that route.
- **Thinking**: the Paseo `thinkingOptionId`.

## Resolving an assignment

1. Look up the shorthand. A model the human names that isn't in the table is a full pin: resolve it the same way, never by analogy to a row.
2. Find the exact spawn values with Paseo discovery: `list_providers` (is the harness available, does it have modes), `list_models` for the harness (exact model id, thinking options), `inspect_provider` when you need mode or feature details. If the table entry has no exact match (renamed, new version, different id format), pick the closest match on the same harness and provider, and flag it.
3. Before the first spawn of each assignment, confirm all four fields with the human: harness, provider, model, thinking. Show the exact strings you will pass. A closest-match substitution always needs explicit approval.
4. After every spawn, check that the `create_agent` response shows the confirmed provider/model/thinking. Labels don't prove the settings took.

## Rules

- Workers, reviewers, and rebase sessions always run on the bare harnesses. A bare agent loads no global or project `AGENTS.md`/`CLAUDE.md`, only the machine's `~/.agents/subagents.md`, so it works from its role file and brief alone. Whatever it needs from the project's instructions, the brief has to name (`orchestrator.md`, **Before launching a ticket**). If a host has no bare harness, ask the human; don't fall back to `claude` or `pi`.
- Billing routes matter. The same model is often listed under several providers (`opencode-go/*`, `openrouter/*`, direct, …) with different cost and quota. Spawn on the mapped route. Never swap to a same-name model on another route without explicit approval.
- `create_agent.provider` is `<harness>/<model id exactly as list_models shows it>`. For `pi-bare` the model id carries the provider prefix, so `ember` spawns as `pi-bare/opencode-go/muse-ember-1.1`. `claude-bare` has no prefix, so `sonnet` spawns as `claude-bare/claude-sonnet-5-6`.
- `opus` and `sonnet` always run on `claude-bare`, never through a Pi harness, even though Pi lists the same models.
- Always pass `settings.thinkingOptionId` explicitly. Harness defaults can be low (Codex defaults to `low`).
- Set `settings.modeId` only when the harness has modes. `pi-bare` has none. For `claude-bare`, pass `auto` unless the human says otherwise.
- Codex modes (only when a codex model is assigned): `auto` / `auto-review` stall on per-action approvals, each one waking you; `full-access` never prompts. Reviewer read-only is enforced by the brief and the single writable path, not by mode.
