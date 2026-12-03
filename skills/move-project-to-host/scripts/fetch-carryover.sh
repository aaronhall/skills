#!/usr/bin/env bash
# fetch-carryover.sh: copy a project's carry-over files from the source host with scp.
# Reads the ```carry-over block in <repo>/HANDOFF.md. Prints names, sizes and counts only;
# never prints file contents. Portable: Linux and macOS (bash 3.2), either side.
#
# Usage: bash fetch-carryover.sh <repo-dir> [--dry-run]
# Exit:  0 all copied (warnings possible) | 1 a copy/verify failed or bad input | 2 SSH to the source failed

set -uo pipefail

usage() { echo "usage: $0 <repo-dir> [--dry-run]" >&2; exit 1; }

trim() { # strip leading/trailing whitespace
	local s=$1
	s="${s#"${s%%[![:space:]]*}"}"
	s="${s%"${s##*[![:space:]]}"}"
	printf '%s' "$s"
}

repo="" dry=0
for a in "$@"; do
	case "$a" in
	--dry-run) dry=1 ;;
	-h | --help) usage ;;
	-*) echo "unknown option: $a" >&2; usage ;;
	*)
		if [[ -z $repo ]]; then repo=$a; else usage; fi
		;;
	esac
done
[[ -n $repo ]] || usage
repo=$(cd "$repo" 2>/dev/null && pwd) || { echo "error: no such dir" >&2; exit 1; }
handoff="$repo/HANDOFF.md"
[[ -f $handoff ]] || { echo "error: $handoff not found" >&2; exit 1; }

# --- parse ---------------------------------------------------------------
fence='```'
host="" src_path="" src_home="" entries=() found=0 in=0
while IFS= read -r line || [[ -n $line ]]; do
	line=$(trim "$line")
	if ((in == 0)); then
		[[ $line == "${fence}carry-over" ]] && { in=1; found=1; }
		continue
	fi
	[[ $line == "$fence"* ]] && break
	[[ -z $line || $line == \#* ]] && continue
	case "$line" in
	"host "*) host=$(trim "${line#host }") ;;
	"path "*) src_path=$(trim "${line#path }") ;;
	"home "*) src_home=$(trim "${line#home }") ;;
	*) entries+=("$line") ;;
	esac
done <"$handoff"

((found)) || { echo "error: no ${fence}carry-over block in $handoff" >&2; exit 1; }
[[ -n $host ]] || { echo "error: carry-over block has no 'host' line" >&2; exit 1; }
[[ $src_path == /* ]] || { echo "error: carry-over 'path' must be absolute, got: '$src_path'" >&2; exit 1; }
src_path=${src_path%/}
src_home=${src_home%/}
# What counts as a source-specific path inside carried files.
needle=${src_home:-$src_path}/

bad=0
for e in ${entries[@]+"${entries[@]}"}; do
	if [[ $e == /* || $e == \~* || /$e/ == */../* || /$e/ == */./* ]]; then
		echo "error: entry must be a plain relative path: '$e'" >&2
		bad=1
	fi
done
((bad)) && exit 1

echo "host: $host"
echo "source path: $src_path"
echo "source home: ${src_home:-(not given; counting mentions of the source path)}"
echo "local repo: $repo"
echo "entries: ${#entries[@]}"
for e in ${entries[@]+"${entries[@]}"}; do echo "  $e"; done
((${#entries[@]})) || { echo "nothing to carry over"; exit 0; }
((dry)) && exit 0

# --- connect (one multiplexed connection => at most one agent approval) --
ctl=$(mktemp -d)
ssh_opts=(-o BatchMode=yes -o ConnectTimeout=10 -o ControlMaster=auto -o "ControlPath=$ctl/%C" -o ControlPersist=120)
cleanup() { ssh "${ssh_opts[@]}" -O exit "$host" >/dev/null 2>&1; rm -rf "$ctl"; }
trap cleanup EXIT

if ! ssh "${ssh_opts[@]}" "$host" true 2>/dev/null; then
	echo "FAIL ssh: cannot reach $host non-interactively."
	echo "     One-time setup: $(cd "$(dirname "$0")/.." && pwd)/setup.md"
	exit 2
fi
remote() { ssh "${ssh_opts[@]}" "$host" "$@"; }

if ! remote "test -d $(printf '%q' "$src_path")"; then
	echo "FAIL source path does not exist on $host: $src_path"
	exit 1
fi

# --- copy ----------------------------------------------------------------
fails=0 warns=0
for e in "${entries[@]}"; do
	is_dir=0
	[[ $e == */ ]] && is_dir=1
	rel=${e%/}
	src="$src_path/$rel"
	dest="$repo/$rel"
	q=$(printf '%q' "$src")

	if [[ -e $dest || -L $dest ]]; then
		echo "SKIP exists: $rel (already in the clone, probably tracked; not overwritten)"
		warns=$((warns + 1))
		continue
	fi

	kind=$(remote "if [ -d $q ]; then echo dir; elif [ -f $q ]; then echo file; else echo missing; fi")
	if [[ $kind == missing || -z $kind ]]; then
		echo "FAIL missing on source: $rel"
		fails=$((fails + 1))
		continue
	fi
	if [[ $kind == dir && $is_dir == 0 ]] || [[ $kind == file && $is_dir == 1 ]]; then
		echo "FAIL type mismatch: $rel is a $kind on the source (directories need a trailing /)"
		fails=$((fails + 1))
		continue
	fi

	mkdir -p "$(dirname "$dest")"
	if ((is_dir)); then
		scp "${ssh_opts[@]}" -rpq -- "$host:$src" "$(dirname "$dest")/" || {
			echo "FAIL scp: $rel"; fails=$((fails + 1)); continue
		}
		want=$(remote "find $q -type f | wc -l" | tr -d '[:space:]')
		got=$(find "$dest" -type f | wc -l | tr -d '[:space:]')
		chmod -R go-rwx "$dest"
		measure="files=$got"
		srcpaths=$(grep -rlIF -- "$needle" "$dest" 2>/dev/null | wc -l | tr -d '[:space:]')
	else
		scp "${ssh_opts[@]}" -pq -- "$host:$src" "$dest" || {
			echo "FAIL scp: $rel"; fails=$((fails + 1)); continue
		}
		want=$(remote "wc -c < $q" | tr -d '[:space:]')
		got=$(wc -c <"$dest" | tr -d '[:space:]')
		chmod go-rwx "$dest"
		measure="bytes=$got"
		srcpaths=$(grep -cIF -- "$needle" "$dest" 2>/dev/null)
		srcpaths=${srcpaths:-0}
	fi

	if [[ $want != "$got" ]]; then
		echo "FAIL verify: $rel (source=$want local=$got)"
		fails=$((fails + 1))
		continue
	fi

	ignored=yes
	git -C "$repo" check-ignore -q -- "$rel" || ignored=NO
	echo "OK   $rel  $measure  mode=$(ls -ld "$dest" | awk '{print $1}')  ignored=$ignored  srcpaths=$srcpaths"

	if [[ $ignored == NO ]]; then
		echo "WARN not-ignored: $rel (add it to .gitignore before any git add -A)"
		warns=$((warns + 1))
	fi
	if [[ $srcpaths != 0 ]]; then
		echo "WARN srcpaths: $rel mentions ${needle} ($srcpaths); the human edits it by hand"
		warns=$((warns + 1))
	fi
done

echo
echo "done: $((${#entries[@]} - fails)) ok/skipped, $fails failed, $warns warnings. No contents were printed."
((fails == 0))
