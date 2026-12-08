#!/usr/bin/env bash
# copy-project.sh: rsync a project directory to another host over SSH.
# Copies everything, including .git and ignored files such as .env, except
# dependency directories and caches. Never deletes anything on the destination.
# Runs on Linux and macOS (bash 3.2).
#
# Usage: bash copy-project.sh <host> [project-dir] [dest-path] [--resume]
#   project-dir  default: current directory
#   dest-path    absolute, or relative to the destination's home.
#                default: the project's path relative to $HOME
#   --resume     copy into a destination that already has files, overwriting
#                any that differ
# Exit: 0 copied | 1 bad input or copy failed | 2 SSH failed | 3 destination not empty

set -euo pipefail

die() { echo "error: $1" >&2; exit "${2:-1}"; }

resume=0
args=()
for a in "$@"; do
	case "$a" in
	--resume) resume=1 ;;
	-*) die "unknown option: $a" ;;
	*) args+=("$a") ;;
	esac
done
((${#args[@]} >= 1 && ${#args[@]} <= 3)) || die "usage: $0 <host> [project-dir] [dest-path] [--resume]"

host=${args[0]}
src=$(cd "${args[1]:-.}" && pwd -P) || die "no such project dir"
dest=${args[2]:-}
home=$(cd "$HOME" && pwd -P)

[[ $src != "$home" && $src != / ]] || die "refusing to copy $src; pass a project directory"
# A linked worktree's .git is a file pointing into the main checkout, so a copy of it is broken.
[[ ! -f $src/.git ]] || die "$src is a git worktree or submodule; copy the main checkout instead"

if [[ -z $dest ]]; then
	[[ $src == "$home"/* ]] || die "project is outside \$HOME; pass dest-path"
	dest=${src#"$home"/}
fi
dest=${dest#\~/}
dest=${dest%/}
# The path is interpolated into remote shell commands, so allow only plain characters.
[[ $dest =~ ^[A-Za-z0-9._/+@-]+$ && $dest != -* ]] || die "unsupported characters in dest-path: '$dest'"
[[ $dest != . && /$dest/ != */../* ]] || die "dest-path must name a directory: '$dest'"

status=0
ssh -- "$host" "command -v rsync >/dev/null || exit 4
if [ $resume = 0 ] && [ -e '$dest' ] && [ -n \"\$(ls -A '$dest')\" ]; then exit 3; fi
mkdir -p '$dest'" || status=$?
case $status in
0) ;;
3) die "$host:$dest already exists and is not empty (--resume copies into it)" 3 ;;
4) die "rsync is not installed on $host" ;;
255) die "cannot SSH to $host" 2 ;;
*) die "could not prepare $host:$dest" ;;
esac

rsync -az --stats \
	--exclude=node_modules/ --exclude=.venv/ --exclude=__pycache__/ \
	--exclude=.pytest_cache/ --exclude=.mypy_cache/ --exclude=.ruff_cache/ \
	--exclude=.next/ --exclude=.turbo/ \
	"$src/" "$host:$dest/" || die "rsync failed; fix the cause and re-run with --resume"

echo
echo "copied: $src -> $host:$dest"

# Linked worktrees live outside the project directory and are not copied.
if worktrees=$(git -C "$src" worktree list 2>/dev/null); then
	extra=$(printf '%s\n' "$worktrees" | tail -n +2)
	if [[ -n $extra ]]; then
		echo "WARN these worktrees were not copied (nor their uncommitted changes):"
		printf '%s\n' "$extra" | sed 's/^/  /'
	fi
fi
