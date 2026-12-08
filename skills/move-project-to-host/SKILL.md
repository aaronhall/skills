---
name: move-project-to-host
description: Explicit-only. Copies a project to another machine over SSH with rsync, including files git ignores that the project needs (such as .env), then installs its dependencies there. Confirms with the human first. Load only when the human invokes it by command.
disable-model-invocation: true
---

# Move a project to another host

Typical use: a project started on a laptop moves to an always-on server, to be hosted or developed further there. Run this on the machine that has the project. Keep it quick: work things out yourself and ask for one OK.

Input: the destination SSH host (ask if missing). The project is the current directory, and it goes to the same location relative to the home directory (`~/projects/foo` → `~/projects/foo`), unless the human says otherwise.

## 1. Look, then confirm

Look at the project and the destination, without changing either:

- **What to copy.** Everything the project needs, including `.git`, uncommitted work, and ignored files such as `.env`, keys and local databases. Skip what gets recreated on the destination: installed dependencies, virtualenvs, caches, build output. `git status --short --ignored` and `du -sh` help. Before skipping a folder, check that it holds nothing that exists only there. You don't need to open credential files.
- **How to install**, going by the project's README and manifests.
- **The destination.** Can you SSH to it, and is there already something at that path?
- **Problems.** For example, extra git worktrees (not copied), or paths to this machine's home directory that will break there.

Then send a **concise** summary: source → destination, what you'll skip, which ignored files you'll copy, the install commands, and any problems. **End your turn and wait for an OK.** If something is already at the destination, say that you would overwrite files that differ.

## 2. Copy

```sh
ssh <host> 'mkdir -p <dest>'
rsync -az --exclude=<pattern> ... <project-dir>/ <host>:<dest>/
```

Never use `--delete` or `--remove-source-files`. This is a copy: the source stays as it is.

## 3. Install

Run the install commands on the destination, in an interactive login shell so that version managers are on `PATH`:

```sh
ssh <host> '"$SHELL" -lic "cd <dest> && <install command>"'
```

If a tool is missing or an install fails, report it. Don't install system tools, change project files or start services without asking.

## 4. Report

Briefly: where the project is now, what installed, what failed, and anything left for the human to do.
