#!/usr/bin/env bash
# inventory.sh: list what a repo would and wouldn't send to GitHub, before moving it to another host.
# Prints paths, sizes and counts only. Never prints file contents.
# Must run on macOS's stock bash 3.2 and BSD userland: no mapfile, no assoc arrays, no ${x,,}.
#
# Usage: bash inventory.sh [repo-dir]

set -u

dir=${1:-.}
cd "$dir" 2>/dev/null || { echo "error: cannot cd to $dir" >&2; exit 1; }
root=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "error: not a git repo: $dir" >&2; exit 1; }
cd "$root" || exit 1

shopt -s nocasematch

# Ignored paths that are rebuilt by tooling and never move.
is_regen() {
	case "/$1" in
	*/node_modules|*/node_modules/*|*/.pnpm-store/*|*/bower_components/*) return 0 ;;
	*/.venv|*/.venv/*|*/venv/*|*/__pycache__/*|*.pyc|*/.pytest_cache/*|*/.mypy_cache/*|*/.ruff_cache/*|*/.tox/*|*/.nox/*|*.egg-info/*) return 0 ;;
	*/dist/*|*/build/*|*/target/*|*/out/*|*/.next/*|*/.nuxt/*|*/.svelte-kit/*|*/.output/*|*/.vercel/*) return 0 ;;
	*/.turbo/*|*/.parcel-cache/*|*/.vite/*|*/.cache/*|*/coverage/*|*/.nyc_output/*|*/.gradle/*|*/.terraform/*) return 0 ;;
	*/.DS_Store|*/.eslintcache|*.tsbuildinfo|*.log|*/logs/*|*/tmp/*|*/.tmp/*) return 0 ;;
	esac
	return 1
}

# Templates that are normally committed.
is_template() {
	case "${1##*/}" in
	*.example|*.sample|*.template|*.dist|*.example.*|*.sample.*|*.template.*) return 0 ;;
	esac
	return 1
}

# Names that look like credentials. Matching is case-insensitive (nocasematch).
is_secret() {
	local p=${1%/}
	local b=${p##*/}
	is_template "$b" && return 1
	case "$b" in
	.env|.env.*|*.env|*.env.*|.envrc|.dev.vars|.secrets|.secrets.*) return 0 ;;
	*.pem|*.key|*.p12|*.pfx|*.jks|*.keystore|*.kdbx|id_rsa*|id_ed25519*|id_ecdsa*) return 0 ;;
	*secret*|*credential*|*token*|*.tfvars|*.tfstate|*.tfstate.*) return 0 ;;
	.npmrc|.pypirc|.netrc|auth.json|*service-account*|*serviceaccount*|.htpasswd) return 0 ;;
	esac
	return 1
}

is_data() {
	case "${1%/}" in
	*.db|*.sqlite|*.sqlite3|*.duckdb|*.db-wal|*.db-shm|*.sqlite-wal|*.sqlite-shm) return 0 ;;
	esac
	return 1
}

tags() {
	local t=""
	is_secret "$1" && t="$t [secret?]"
	is_template "${1%/}" && t="$t [template]"
	is_data "$1" && t="$t [data]"
	printf '%s' "$t"
}

size_of() { # human-ish size via du -sk (works for files and dirs on BSD and GNU)
	local k
	k=$(du -sk "$1" 2>/dev/null | cut -f1)
	[ -z "$k" ] && { printf '?'; return; }
	if [ "$k" -ge 1048576 ]; then printf '%dG' $((k / 1048576))
	elif [ "$k" -ge 1024 ]; then printf '%dM' $((k / 1024))
	else printf '%dK' "$k"; fi
}

tracked=()
untracked=()
regen=()
candidates=()

while IFS= read -r -d '' entry; do
	xy=${entry:0:2}
	p=${entry:3}
	case "$xy" in
	R* | C*) IFS= read -r -d '' _orig ;; # rename/copy: next NUL field is the source path
	esac
	case "$xy" in
	'??') untracked+=("$p") ;;
	'!!') if is_regen "$p"; then regen+=("$p"); else candidates+=("$p"); fi ;;
	*) tracked+=("$xy $p") ;;
	esac
done < <(git status --porcelain=v1 -z --ignored 2>/dev/null)

echo "# Inventory: $root"
echo "# Paths, sizes and counts only. No file contents were read."
echo

if head=$(git rev-parse --short HEAD 2>/dev/null); then
	echo "HEAD: $head on $(git rev-parse --abbrev-ref HEAD)"
else
	echo "HEAD: no commits yet"
fi
echo "origin: $(git remote get-url origin 2>/dev/null || echo '(none)')"
echo

echo "## Tracked changes (${#tracked[@]})"
for e in ${tracked[@]+"${tracked[@]}"}; do echo "  $e"; done
echo

echo "## Untracked, not ignored (${#untracked[@]}): \`git add -A\` would commit these"
for p in ${untracked[@]+"${untracked[@]}"}; do echo "  $p  ($(size_of "$p"))$(tags "$p")"; done
echo

echo "## Ignored, candidates (${#candidates[@]}): only reach the destination via the carry-over list"
for p in ${candidates[@]+"${candidates[@]}"}; do echo "  $p  ($(size_of "$p"))$(tags "$p")"; done
echo

echo "## Ignored, regenerable (${#regen[@]}): never moved"
for p in ${regen[@]+"${regen[@]}"}; do echo "  $p"; done
echo

echo "## Large files (> 50 MB) that would be committed"
large=$(git ls-files -z --cached --others --exclude-standard 2>/dev/null |
	xargs -0 du -k 2>/dev/null | awk -F'\t' '$1 > 51200 { printf "  %s  (%dM)\n", $2, $1 / 1024 }')
if [ -n "$large" ]; then echo "$large"; else echo "  (none)"; fi
echo

echo "## Branches (upstream, ahead/behind)"
nb=0
while IFS=$'\t' read -r b u t; do
	[ -z "$b" ] && continue
	nb=$((nb + 1))
	if [ -z "$u" ]; then
		echo "  $b  ->  (no upstream)"
	else
		echo "  $b  ->  $u ${t:-[in sync]}"
	fi
done < <(git for-each-ref --format='%(refname:short)%09%(upstream:short)%09%(upstream:track)' refs/heads 2>/dev/null)
[ "$nb" -eq 0 ] && echo "  (none)"
echo

echo "## Home-dir paths ($HOME/) in tracked + untracked files: file:count"
homepaths=$(git grep --untracked -I -F -c -e "$HOME/" 2>/dev/null | sed 's/^/  /')
if [ -n "$homepaths" ]; then echo "$homepaths"; else echo "  (none)"; fi
