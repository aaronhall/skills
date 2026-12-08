---
name: move-project-to-host
description: Explicit-only. Copies a project to another machine over SSH with rsync, including files git ignores that the project needs (such as .env), then installs its dependencies there. Confirms with the human first. Load only when the human invokes it by command.
disable-model-invocation: true
---

# Move a project to another host

Typical use: a project started on a laptop moves to an always-on server, to be hosted or developed further there. Keep it quick: work things out yourself and ask for one OK.

- **Source**: the machine you are running on, which has the project.
- **Destination**: the SSH host that receives the copy.

Input: the destination SSH host (ask if missing). The project is the current directory, and it goes to the same location relative to the home directory on the destination (`~/projects/foo` → `~/projects/foo`), unless the human says otherwise.

## 1. Look, then confirm

Look at the project and the destination, without changing either.

**First, check that you aren't in a linked git worktree.** It is one if these two lines differ:

```sh
git rev-parse --path-format=absolute --git-dir --git-common-dir
```

A copy of a linked worktree is a broken repository. Copy the main checkout instead (the first entry of `git worktree list`), and say so in the summary.

Then work out:

- **What to copy.** Everything the project needs, including `.git`, uncommitted work, and ignored files such as `.env`, keys and local databases. Skip what gets recreated on the destination: installed dependencies, virtualenvs, caches, build output. `git status --short --ignored` and `du -sh` help. Before skipping a folder, check that it holds nothing that exists only there. You don't need to open credential files.
- **How to install**, going by the project's README and manifests.
- **The destination.** Can you SSH to it, and is there already something at that path?
- **Other worktrees** (`git worktree list`). Those outside the project folder are not copied. Their branches and commits are in `.git` and come along, but uncommitted changes don't, and commits on a detached HEAD get lost. Name any worktree in either state, so the human can commit first or leave it behind.
- **Problems.** For example, paths under the source's home directory that will break on the destination.

Then send a **concise** summary: source → destination, what you'll skip, which ignored files you'll copy, the install commands, and any worktree or other problems. **End your turn and wait for an OK.** If something is already at the destination, say that you would overwrite files that differ.

## 2. Copy

```sh
ssh <host> 'mkdir -p <dest>'
rsync -az --exclude=<pattern> ... <project-dir>/ <host>:<dest>/
```

Never use `--delete` or `--remove-source-files`. This is a copy: the source stays as it is.

If the source has other worktrees, the copied `.git` still points at source paths. Fix that **on the destination only**: repair the worktrees inside the project folder, then prune the rest, in that order.

```sh
ssh <host> 'cd <dest> && git worktree repair <inside-worktree-path>... && git worktree prune'
```

Skip the `repair` part if no worktree is inside the project folder.

## 3. Install

Run the install commands on the destination, in an interactive login shell so that version managers are on `PATH`:

```sh
ssh <host> '"$SHELL" -lic "cd <dest> && <install command>"'
```

If a tool is missing or an install fails, report it. Don't install system tools, change project files or start services without asking.

## 4. Report

Briefly: where the project is on the destination, what installed, what failed, and anything left for the human to do.
