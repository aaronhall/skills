---
name: move-project-to-host
description: Explicit-only. Copies a project directory to another machine over SSH with rsync (including .git and local files such as .env), then tries to install its dependencies there. Load only when the human invokes it by command.
disable-model-invocation: true
---

# Move a project to another host

Run this on the machine that has the project. You need SSH access to the destination.

Input: the destination SSH host, and optionally a destination path. If the host wasn't given, ask. The project is the current directory unless the human names another.

## 1. Copy

`<skillDir>` is the directory containing this file.

```sh
bash <skillDir>/scripts/copy-project.sh <host> <project-dir> [dest-path]
```

Without `dest-path`, the project goes to the same location relative to the home directory (`~/projects/foo` → `~/projects/foo`).

- The copy includes `.git` (so uncommitted changes and stashes come along) and ignored files such as `.env`. Dependency directories and caches are skipped. You don't need to open any of these files.
- **Exit 3**: the destination already has files. Ask the human before re-running with `--resume`, which overwrites files that differ.
- **Exit 2**: SSH failed. Report the error. Don't change SSH keys or server settings.
- **`WARN` about worktrees**: pass it on to the human.

## 2. Install dependencies

On the destination, run the install command for each lockfile or manifest in the project (`pnpm install --frozen-lockfile`, `npm ci`, `uv sync`, `cargo fetch`, and so on). Use an interactive login shell so that version managers are on `PATH`:

```sh
ssh <host> '"$SHELL" -lic "cd <dest-path> && <install command>"'
```

If a tool is missing or an install fails, report it. Don't install system tools or change project files without asking.

## 3. Report

- Destination host and path.
- What installed, what failed, and the error.
- Any warnings from the copy, and any absolute paths under the source's home that you noticed and that will break on the destination.

Leave the source copy in place.
