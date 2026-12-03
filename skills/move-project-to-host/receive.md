# Receive half (destination machine)

You're on the destination machine, in a session the human started. The job: clone the repo the source pushed, copy the carry-over files from the source without reading them, fix anything specific to the source machine, install dependencies, optionally register the project with Paseo, and report. The rules in `SKILL.md` apply throughout. Don't start orchestration.

Input: the GitHub repo (`owner/name` or URL). The checkout goes to `<projects_dir>/<name>` (per-machine config; the default is `~/projects`).

## 1. Preflight

- Read the per-machine config (see `SKILL.md`).
- `gh auth status` and `ssh -T git@github.com`. "successfully authenticated" means it works, even though the exit code is 1. If it fails and `git_ssh_auth_sock` is set, retry with `SSH_AUTH_SOCK=<that>`. If that works, prefix every remote git operation in this run with it.
- `<projects_dir>/<name>` must not exist. If it does, stop and ask the human. Don't clone over it or merge into it.
- If `paseo` is installed, run `paseo project ls`. If a project already points at that path or uses that name, note it for the report.

## 2. Clone

```sh
gh repo clone <owner>/<name> <projects_dir>/<name>
```

Work inside the checkout from here on. Read `HANDOFF.md` in full. If it's missing, stop and ask: the send half didn't run, or it pushed a different branch. If the handoff names a branch other than the default, check it out (`git switch <branch>`).

## 3. Carry-over files

If the carry-over block lists any paths, run:

```sh
bash <skillDir>/scripts/fetch-carryover.sh <projects_dir>/<name>
```

The script copies each path over scp (one multiplexed SSH connection), checks file sizes or file counts against the source, applies `chmod go-rwx`, and prints one line per path. It never prints contents. Add `--dry-run` to only parse and print the list.

- **Exit 2** means it can't SSH to the source. Show the human `<skillDir>/setup.md`. Wait until they say it's done, then re-run.
- **`SKIP exists`**: the path already exists in the clone, so it's probably tracked. Tell the human. Don't overwrite it.
- **`WARN not-ignored`**: git doesn't ignore this path in the clone, so a later `git add -A` would commit it. Add it to `.gitignore` now.
- **`srcpaths=N`** with N > 0: the file mentions the source's home dir N times (for a directory, N files do). You can't edit it without reading it, so list it for the human to fix by hand.
- **`FAIL`**: report it. Don't work around it by reading or recreating the file.

## 4. Source → destination fixes (tracked files)

Search the tracked files for the source's home dir (the `home` line in the carry-over block):

```sh
git grep -n -I -F -e '<source home>/'
```

Also check the handoff's *Source-specific notes* for OS-specific tools, paths, or sockets. In code and config, make each hit portable, or map it to the destination's equivalent. Prose that describes the source machine can stay. Commit these fixes, together with any `.gitignore` changes from step 3, and push.

## 5. Toolchain and dependencies

- Compare the handoff's toolchain versions against this machine. If a tool is missing, or a major version differs, tell the human. Follow the package policy in the config's `notes`, if there is one. Don't install tools without asking.
- Install dependencies with whichever manager the lockfile belongs to: `pnpm install --frozen-lockfile`, `npm ci`, `yarn install --immutable`, `uv sync`, `cargo fetch`, `go mod download`, `bundle install`. If there's no lockfile, use the handoff's install command.
- Run the handoff's verify command. Fix environment problems (missing tools, paths). Report project failures (tests, types); don't fix them. That's orchestration work.

## 6. Paseo (if this machine uses it)

If `paseo` is installed:

```sh
paseo project create <projects_dir>/<name>
paseo project ls
```

Record the project ID. Never run `paseo daemon restart` from inside a Paseo session, because it kills the session and its agents. If a restart seems necessary (for example, a provider's model list is stale), tell the human to do it from a plain terminal.

## 7. Report

Tell the human:

- Path, branch, HEAD SHA, Paseo project ID (if registered).
- Each carry-over path and its result, plus any `srcpaths` files they need to edit by hand.
- The source → destination fixes you made (with the commit SHA) and any left for them.
- Toolchain gaps, dependency install result, verify result.
- The handoff's *Next steps* and *Open questions*, condensed.
- That `HANDOFF.md` stays at the repo root until orchestration has absorbed it. After that it should be deleted (git history keeps it), so it doesn't go stale and mislead later agents.

Stop there. The human starts orchestration and picks the models.
