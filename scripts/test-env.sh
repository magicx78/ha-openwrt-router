#!/usr/bin/env bash
# Shared test environment for every checkout and worktree of this repo.
#
# One Python venv (and one frontend node_modules) per *requirement set* lives
# outside the worktrees, by default under ~/.cache/ha-openwrt-router/.  The
# requirement set is read from the same place CI reads it: the
# "pip install homeassistant ..." line of .github/workflows/tests.yaml, plus
# pytest-xdist for local parallel runs.  When that line (or the Python
# version, or package-lock.json) changes, the key changes and a fresh build is
# made next to the old one, so nothing goes stale silently.
#
# Layout:  $CACHE/<key>            symlink -> builds/<key>-<timestamp>
#          $CACHE/builds/<...>     one directory per build, never changed
#                                  after it is published; removed only by prune
# Callers always get the resolved build path, so a running test keeps its
# build even when "rebuild" publishes a newer one.  Builds are serialised
# per key with flock.
#
# The venv contains no copy of this project: the code under test is always
# loaded from the worktree that runs the tests (pytest.ini: pythonpath = .).
#
# Usage:
#   scripts/test-env.sh python      ensure the venv, print its python path
#   scripts/test-env.sh node        ensure node_modules, link it into the
#                                   frontend of this worktree, print the link
#   scripts/test-env.sh info        show paths, versions and age
#   scripts/test-env.sh rebuild     build the venv for this requirement set
#                                   again (CI installs the newest releases;
#                                   do this when local versions fall behind)
#   scripts/test-env.sh prune       remove builds no worktree points to and
#                                   no process uses, and leftovers of aborted
#                                   builds
#
# Environment:
#   HA_OPENWRT_TEST_CACHE   base folder (default ~/.cache/ha-openwrt-router)
#   HA_OPENWRT_TEST_PY      Python version (default 3.13, CI also runs 3.14)
set -euo pipefail
shopt -s inherit_errexit

REPO=$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)
CACHE=${HA_OPENWRT_TEST_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/ha-openwrt-router}
PY=${HA_OPENWRT_TEST_PY:-3.13}
EXTRA_PY=(pytest-xdist)
SCHEMA=2 # bump to force new builds everywhere
STALE_DAYS=14
FRONTEND_REL=custom_components/openwrt_router/frontend/topology

log() { printf '[test-env] %s\n' "$*" >&2; }
die() {
	log "FEHLER: $*"
	exit 1
}

mkdir -p "$CACHE/locks" "$CACHE/builds"

# --- requirement set (per checkout, so prune can ask every worktree) --------

ci_requirements_line() { # $1 = checkout root
	local wf=$1/.github/workflows/tests.yaml line
	line=$(grep -m1 -E '^[[:space:]]*pip install homeassistant[[:space:]]' "$wf") ||
		die "keine 'pip install homeassistant'-Zeile in $wf gefunden"
	line=${line#*pip install }
	case "$line" in *\\ | *'#'*) die "CI-Zeile in $wf ist umbrochen oder kommentiert; bitte test-env.sh anpassen" ;; esac
	printf '%s\n' "$line"
}

ci_requirements() { # $1 = checkout root; one requirement per line
	local line out
	line=$(ci_requirements_line "$1")
	# shlex keeps quoted specifiers like "pysnmp>=7.1.22,<8" together
	# without running the line through a shell.
	out=$(python3 -I -c 'import shlex, sys; print("\n".join(shlex.split(sys.argv[1])))' "$line")
	grep -qx homeassistant <<<"$out" || die "CI-Zeile ohne 'homeassistant': $line"
	printf '%s\n' "$out"
}

py_key() { # $1 = checkout root, $2 = python version
	local reqs h
	reqs=$(ci_requirements "$1")
	h=$(printf 'schema=%s py=%s\n%s\n%s\n' "$SCHEMA" "$2" "$reqs" "${EXTRA_PY[*]}" | sha256sum | cut -c1-12)
	echo "py${2/./}-$h"
}

node_key() { # $1 = checkout root
	local h
	h=$({
		echo "schema=$SCHEMA"
		cat "$1/$FRONTEND_REL/package.json" "$1/$FRONTEND_REL/package-lock.json"
	} | sha256sum | cut -c1-12)
	echo "node-$h"
}

# --- publishing ------------------------------------------------------------

new_build_dir() { # $1 = key
	echo "$CACHE/builds/$1-$(date -u +%Y%m%dT%H%M%SZ)-$$"
}

publish() { # $1 = key, $2 = finished build dir; atomic pointer swap
	ln -sfn "$2" "$CACHE/.$1.tmp.$$"
	mv -T "$CACHE/.$1.tmp.$$" "$CACHE/$1"
}

current() { # $1 = key; resolved build dir or empty
	local d
	d=$(readlink -f "$CACHE/$1" 2>/dev/null) || return 0
	if [ -f "$d/.ready" ]; then echo "$d"; fi
}

# --- uv --------------------------------------------------------------------

find_uv() {
	if [ -n "${UV:-}" ] && [ -x "$UV" ]; then
		echo "$UV"
		return
	fi
	if command -v uv >/dev/null 2>&1; then
		command -v uv
		return
	fi
	local own="$CACHE/uv/bin/uv"
	if [ ! -x "$own" ]; then
		(
			flock 9
			if [ ! -x "$own" ]; then
				log "uv fehlt – installiere es einmalig nach $CACHE/uv"
				rm -rf "$CACHE/uv"
				python3 -m venv "$CACHE/uv"
				"$CACHE/uv/bin/pip" install -q uv
			fi
		) 9>"$CACHE/locks/uv.lock"
	fi
	echo "$own"
}

# --- python venv -----------------------------------------------------------

build_py() { # $1 = target dir
	local dir=$1 uv reqs
	local -a req_list
	uv=$(find_uv)
	reqs=$(ci_requirements "$REPO")
	mapfile -t req_list <<<"$reqs"
	log "baue Python $PY-Umgebung $(basename "$dir") (${req_list[*]} ${EXTRA_PY[*]})"
	"$uv" venv -q --python "$PY" "$dir"
	"$uv" pip install -q --python "$dir/bin/python" "${req_list[@]}" "${EXTRA_PY[@]}"
	"$dir/bin/python" -c 'import homeassistant, pytest, xdist' || die "Umgebung unvollständig"
	{
		echo "built=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
		echo "python=$("$dir/bin/python" -c 'import platform; print(platform.python_version())')"
		echo "requirements=$(ci_requirements_line "$REPO")"
		"$uv" pip freeze -q --python "$dir/bin/python" |
			grep -iE '^(homeassistant|pytest|pytest-asyncio|pytest-xdist|ruff|aiohttp|asyncssh|pysnmp)=='
	} >"$dir/.ready"
}

ensure_py() { # $1 = "force" to build again
	local key dir
	key=$(py_key "$REPO" "$PY")
	dir=$(current "$key")
	if [ "${1:-}" != force ] && [ -n "$dir" ]; then
		warn_if_stale "$dir"
		echo "$dir/bin/python"
		return
	fi
	(
		flock 9
		dir=$(current "$key")
		if [ "${1:-}" = force ] || [ -z "$dir" ]; then
			dir=$(new_build_dir "$key")
			build_py "$dir" || {
				rm -rf "$dir"
				exit 1
			}
			publish "$key" "$dir"
		fi
	) 9>"$CACHE/locks/$key.lock"
	dir=$(current "$key")
	[ -n "$dir" ] || die "Python-Umgebung $key nicht verfügbar"
	echo "$dir/bin/python"
}

warn_if_stale() {
	local age
	age=$(($(date +%s) - $(stat -c %Y "$1/.ready")))
	if [ "$age" -gt $((STALE_DAYS * 86400)) ]; then
		log "Hinweis: Umgebung ist $((age / 86400)) Tage alt; die CI installiert die neuesten Versionen."
		log "         Neu bauen mit: scripts/test-env.sh rebuild"
	fi
}

# --- frontend node_modules -------------------------------------------------

ensure_node() {
	local key dir link
	key=$(node_key "$REPO")
	link="$REPO/$FRONTEND_REL/node_modules"
	dir=$(current "$key")
	if [ -z "$dir" ]; then
		(
			flock 9
			if [ -z "$(current "$key")" ]; then
				dir=$(new_build_dir "$key")
				mkdir -p "$dir"
				cp "$REPO/$FRONTEND_REL/package.json" "$REPO/$FRONTEND_REL/package-lock.json" "$dir/"
				log "installiere Frontend-Abhängigkeiten nach $(basename "$dir") (npm ci --legacy-peer-deps)"
				(cd "$dir" && npm ci --legacy-peer-deps --no-audit --no-fund --loglevel=error >&2) || {
					rm -rf "$dir"
					exit 1
				}
				date -u +%Y-%m-%dT%H:%M:%SZ >"$dir/.ready"
				publish "$key" "$dir"
			fi
		) 9>"$CACHE/locks/$key.lock"
		dir=$(current "$key")
		[ -n "$dir" ] || die "Frontend-Module $key nicht verfügbar"
	fi
	if [ -L "$link" ] || [ ! -e "$link" ]; then
		# Link to the resolved build, so prune can see who uses it.
		ln -sfn "$dir/node_modules" "$link"
	else
		log "Hinweis: $link ist ein eigener Ordner dieses Worktrees und wird benutzt wie er ist."
		log "         Für die gemeinsame Kopie: Ordner löschen und erneut aufrufen."
	fi
	echo "$link"
}

# --- maintenance -----------------------------------------------------------

info() {
	local key nkey d
	key=$(py_key "$REPO" "$PY")
	nkey=$(node_key "$REPO")
	echo "Repo (Code unter Test): $REPO"
	echo "Cache:                  $CACHE"
	d=$(current "$key")
	echo "Python-Umgebung:        $key -> ${d:-(noch nicht gebaut)}"
	if [ -n "$d" ]; then sed 's/^/    /' "$d/.ready"; fi
	d=$(current "$nkey")
	echo "Frontend-Module:        $nkey -> ${d:-(noch nicht installiert)}"
}

prune() {
	# Keep: the current build of every key some worktree of this repo needs
	# (Python 3.13 and 3.14, its node lock), every build a worktree's
	# node_modules links to, and every build a process runs from.
	local -A keep=()
	local wt k d name
	while read -r wt; do
		[ -f "$wt/.github/workflows/tests.yaml" ] || continue
		for k in $(py_key "$wt" 3.13 2>/dev/null) $(py_key "$wt" 3.14 2>/dev/null) \
			$(node_key "$wt" 2>/dev/null); do
			d=$(current "$k")
			if [ -n "$d" ]; then keep[$d]=1; fi
		done
		d=$(readlink -f "$wt/$FRONTEND_REL/node_modules" 2>/dev/null || true)
		if [ -n "$d" ]; then keep[${d%/node_modules}]=1; fi
	done < <(git -C "$REPO" worktree list --porcelain | sed -n 's/^worktree //p')

	for d in "$CACHE"/builds/*; do
		[ -d "$d" ] || continue
		name=$(basename "$d")
		if [ -n "${keep[$d]:-}" ]; then continue; fi
		if pgrep -f -- "$d/" >/dev/null 2>&1; then
			log "behalte $name (wird gerade benutzt)"
			continue
		fi
		k=${name%-*-*}
		(
			# Skip a build that is just being made under this key.
			flock -n 9 || {
				log "behalte $name (gesperrt)"
				exit 0
			}
			log "entferne $name"
			rm -rf "$d"
		) 9>"$CACHE/locks/$k.lock"
	done
	# Pointers whose build is gone, and pointer temp files.
	for d in "$CACHE"/py*-* "$CACHE"/node-* "$CACHE"/.*.tmp.*; do
		if [ -L "$d" ] && [ ! -e "$d" ]; then rm -f "$d"; fi
	done
}

case "${1:-python}" in
python) ensure_py ;;
rebuild) ensure_py force ;;
node) ensure_node ;;
info) info ;;
prune) prune ;;
*) die "unbekannter Befehl '$1' (python|node|info|rebuild|prune)" ;;
esac
