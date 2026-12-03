# Send half (source machine)

You're on the source machine, where the project lives now. The job: put everything the project needs on GitHub, write `HANDOFF.md` so the destination session can pick up where this one left off, and list the local-only files the destination will copy with scp. The rules in `SKILL.md` apply throughout. The most important one: never read a carry-over or `[secret?]` file.

Work from the project root (or the path the human gave). The GitHub repo name defaults to the directory name.

## 1. Preflight

- Read the per-machine config (see `SKILL.md`). You need `github_owner` and `source_ssh_host`. If either is missing, ask the human now.
- `git rev-parse --show-toplevel`. If this isn't a git repo, tell the human and, once they confirm, run `git init -b main`. Before anything is staged, write a `.gitignore` suited to the stack, at least for dependency dirs, build output, `.env*` (with `!.env.example`), and OS junk like `.DS_Store`.
- `gh auth status`.
- `ssh -T git@github.com`. "successfully authenticated" means it works, even though the exit code is 1. If it fails and `git_ssh_auth_sock` is set, retry with `SSH_AUTH_SOCK=<that>`. If that works, prefix every remote git operation in this run with it. If it still fails, stop and ask.
- `git remote get-url origin`. If there's no origin, run `gh repo view <owner>/<name>`. If that repo already exists, stop and ask the human whether it's the same project.

## 2. Inventory

Run `bash <skillDir>/scripts/inventory.sh`. It prints these sections, as paths only:

- **Tracked changes**: modified, staged, or deleted tracked files.
- **Untracked**: not ignored, so `git add -A` would commit them.
- **Ignored, regenerable**: dependency dirs, build output, caches. These never move.
- **Ignored, candidates**: everything else that's ignored. The destination only gets these if they go on the carry-over list.
- **Large files** (over 50 MB): GitHub rejects files over 100 MB.
- **Branches**, with their upstream and how far ahead/behind they are.
- **Home-dir paths**: tracked and untracked files that contain this machine's `$HOME/`, with counts.

Tags: `[secret?]` means the name looks like a credential (`.env`, `*.pem`, `*credential*`, …). `[template]` means `.env.example` and similar, which normally get committed. `[data]` means a local database file.

## 3. Decide with the human (one message)

Show the inventory and propose a decision for every non-regenerable item:

- **Tracked changes** → commit.
- **Untracked** → commit, with two exceptions. `[secret?]` and `[data]` items go in `.gitignore` and on the carry-over list. Generated or large items go in `.gitignore` and are left behind.
- **Ignored candidates** → carry over `[secret?]` and `[data]` items the project needs to run. Leave the rest behind unless the human says otherwise.
- **Unpushed branches** → push the current branch. Ask about the others.

Never stage a `[secret?]` file unless the human explicitly says yes. If you're unsure whether a `[template]` file holds real values, ask instead of opening it.

## 4. Portable paths

Take each file from the inventory's *Home-dir paths* section that's going to be committed. In code and config, replace absolute paths under this machine's home with relative paths, `$HOME`, or `~`. In prose docs, a literal path is fine only if it's clearly describing this machine. Show the human the diff. Leave carry-over files alone: the destination's script counts home-dir paths in them and the human edits those by hand.

## 5. Write HANDOFF.md

Copy `<skillDir>/handoff-template.md` to `HANDOFF.md` at the repo root and fill it in. The destination session starts with no memory of this conversation, so this file is all it gets. Put in what the repo doesn't already say: decisions and why, rejected options, open questions, what to do first. Point to existing docs rather than copying them.

- **Toolchain**: record versions only for tools the project uses (`node -v`, `pnpm -v`, `python3 --version`, `uv --version`, `rustc --version`, `go version`, …).
- **Verify**: record the command that proves the checkout works (tests, typecheck, lint). If there isn't one yet, say so.
- **Source-specific notes**: anything tied to this machine (OS-only tools, local services, socket paths, env differences).
- **Carry-over block**: keep the fence info string `carry-over` exactly, because the destination script parses it.
  - `host`: `source_ssh_host`.
  - `path`: this checkout's absolute path.
  - `home`: this machine's `$HOME`.
  - Then one relative path per line, with a trailing `/` for directories. Paths only, never contents. If there's nothing to carry, keep just the `host`, `path`, and `home` lines.

Show the human the finished `HANDOFF.md` before committing.

## 6. GitHub repo

If there's no origin: confirm `<github_owner>/<name>` and visibility with the human (private by default), then run:

```sh
gh repo create <github_owner>/<name> --private --source . --remote origin
```

## 7. Commit and push

1. Stage with `git add -A`, then read `git status`. Nothing tagged `[secret?]` or `[data]` may be staged without the human's explicit yes. If one is, unstage it, fix `.gitignore`, and re-check.
2. If `gitleaks` is installed, scan the staged changes with redaction on (`gitleaks git --pre-commit --staged --redact`; on versions before 8.19 it's `gitleaks protect --staged --redact`). Stop on any finding.
3. Commit (for example `Prepare move: HANDOFF.md`). Push the current branch with `-u`, plus any other branches the human chose. Push tags if there are any.

## 8. Verify

- `git status --porcelain` shows nothing that isn't ignored.
- `git rev-list --count @{u}..HEAD` is `0` on every pushed branch.
- `gh repo view <github_owner>/<name> --json url,visibility,defaultBranchRef`.
- If the carry-over list isn't empty, check that this machine accepts SSH (`nc -z localhost 22`). If it doesn't, point the human to `setup.md`. The destination can't copy the files without it.

## 9. Report

Tell the human:

- Repo URL, visibility, branch, and HEAD SHA.
- The carry-over list, as paths.
- What was left behind and why.
- Whether SSH is ready.
- The exact command to run on the destination: `/skill:move-project-to-host receive <github_owner>/<name>`.
