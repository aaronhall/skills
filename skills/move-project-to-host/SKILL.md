---
name: move-project-to-host
description: Explicit-only. Moves a project from one machine to another through GitHub, for example from a laptop used for planning to a workstation that runs long agent orchestration. The send half (on the source) inventories files, writes HANDOFF.md, commits and pushes. The receive half (on the destination) clones, copies local-only files over scp without reading them, fixes machine-specific paths, installs dependencies, and optionally registers the project with Paseo. Load only when the human invokes it by command.
disable-model-invocation: true
---

# Move a project to another host

**Guard.** Only the human starts a move, by invoking this skill. If you got here any other way, stop.

## Pick your half

- `send` → you're on the **source** machine, where the project lives now. Read `send.md` in full and follow it.
- `receive <owner>/<repo>` → you're on the **destination** machine. Read `receive.md` in full and follow it.

If the human didn't say which half, ask. Don't guess from the OS or the current directory. Don't read the other half's file. Resolve this skill's directory to an absolute path once (the directory containing this `SKILL.md`, symlinks resolved). The scripts below live under it.

## Per-machine config

Machine-specific values live in `${XDG_CONFIG_HOME:-$HOME/.config}/move-project-to-host/config`, outside this repo. It's plain `key=value` lines; `#` starts a comment. Read it at the start if it exists.

| Key | Used by | Meaning | If missing |
|---|---|---|---|
| `github_owner` | send | GitHub user or org that owns new repos. | `gh api user --jq .login`, confirmed with the human |
| `source_ssh_host` | send | The SSH host (alias or hostname) the *destination* uses to reach this machine. Written into the handoff. | ask |
| `git_ssh_auth_sock` | both | SSH agent socket for git remote operations, for when the default agent fails (for example, a password manager's agent). | none |
| `projects_dir` | receive | Where clones go. | `~/projects` |
| `notes` | both | Free text the agent should follow on this machine: package-manager policy, services, anything else. | none |

If a value you need is missing, ask the human. Then offer to save it to the config file. Never put secrets in this file.

## Rules (both halves)

1. **Git/GitHub is the only channel for project content.** Everything the project needs goes into the repo, except files that must not be on GitHub (secrets, local data). Those are the *carry-over files*. They're listed by path in `HANDOFF.md` and the destination copies them with scp.
2. **Never read a carry-over file, or any file flagged `[secret?]`.** That rules out `cat`, `head`, `less`, the Read tool, `grep` that prints matching lines, `diff`, `source`, opening it in an editor, and printing environment variables loaded from it. You may use names, sizes, `stat`, `git check-ignore`, and `grep -c` or `grep -l` (counts and file names only). If you need to know what's inside one, ask the human.
3. **Leave the source copy alone**, apart from committing and pushing. Don't rename, delete, or clean it up.
4. **Don't start orchestration.** The move ends with the project ready on the destination. Don't launch agents, workspaces, or schedules. The human picks models and starts orchestration.
5. **The project's own instructions win.** Where `AGENTS.md`, `CLAUDE.md`, or similar conflict with this skill, tell the human; don't resolve it silently.

## Files

| File | Who reads it | Purpose |
|---|---|---|
| `send.md` | source session | Send-half steps. |
| `receive.md` | destination session | Receive-half steps. |
| `handoff-template.md` | source session | Template for the `HANDOFF.md` committed to the repo. |
| `setup.md` | the human, once | One-time SSH setup so the destination can scp from the source. |
| `scripts/inventory.sh` | source session | Lists uncommitted, untracked, and ignored files with classifications. Prints names only, never contents. Runs on macOS bash 3.2 and Linux. |
| `scripts/fetch-carryover.sh` | destination session | Copies the `HANDOFF.md` carry-over list from the source with scp, checks sizes, tightens permissions. Prints names, sizes, and counts only. Runs on macOS bash 3.2 and Linux. |
