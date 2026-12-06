#!/usr/bin/env bash
# Shared test environment for every checkout and worktree of this repo.
#
# One Python venv (and one frontend node_modules) per *requirement set* lives
# outside the worktrees, by default under ~/.cache/ha-openwrt-router/.  The
# requirement set is read from the same place CI reads it: the
# "pip install homeassistant ..." line of .github/workflows/tests.yaml, plus
# pytest-xdist for local parallel runs.  When that line (or the Python
# version) changes, the hash changes and a fresh venv is built next to the
# old one, so nothing goes stale silently and running test sessions are not
# disturbed.  Builds are serialised with flock.
#
# The venv contains no copy of this project: the code under test is always
# loaded from the worktree that runs the tests (pytest.ini: pythonpath = .).
#
# Usage:
#   scripts/test-env.sh python      ensure the venv, print its python path
#   scripts/test-env.sh node        ensure node_modules, link it into the
#                                   frontend of this worktree, print its path
#   scripts/test-env.sh info        show paths, versions and age
#   scripts/test-env.sh rebuild     rebuild the venv for this requirement set
#                                   (CI installs the newest releases; do this
#                                   when the local versions fall behind)
#   scripts/test-env.sh prune       remove venvs/node_modules of other
#                                   requirement sets that are not in use
#
# Environment:
#   HA_OPENWRT_TEST_CACHE   base folder (default ~/.cache/ha-openwrt-router)
#   HA_OPENWRT_TEST_PY      Python version (default 3.13, CI also runs 3.14)
set -euo pipefail

REPO=$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)
CACHE=${HA_OPENWRT_TEST_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/ha-openwrt-router}
PY=${HA_OPENWRT_TEST_PY:-3.13}
WORKFLOW="$REPO/.github/workflows/tests.yaml"
FRONTEND="$REPO/custom_components/openwrt_router/frontend/topology"
EXTRA_PY=(pytest-xdist)
SCHEMA=1            # bump to force a rebuild of every venv
STALE_DAYS=14

log() { printf '[test-env] %s\n' "$*" >&2; }
die() { log "FEHLER: $*"; exit 1; }

mkdir -p "$CACHE/locks"

# --- requirement set -------------------------------------------------------

ci_requirements_line() {
	# First "pip install homeassistant ..." line = the main CI test job.
	local line
	line=$(grep -m1 -E '^[[:space:]]*pip install homeassistant[[:space:]]' "$WORKFLOW" || true)
	[ -n "$line" ] || die "keine 'pip install homeassistant'-Zeile in $WORKFLOW gefunden"
	printf '%s\n' "${line#*pip install }"
}

ci_requirements() {
	# shlex keeps quoted specifiers like "pysnmp>=7.1.22,<8" together
	# without running the line through a shell.
	python3 -I -c 'import shlex, sys; print("\n".join(shlex.split(sys.argv[1])))' \
		"$(ci_requirements_line)"
}

py_key() {
	local h
	h=$({ echo "schema=$SCHEMA py=$PY"; ci_requirements; printf '%s\n' "${EXTRA_PY[@]}"; } |
		sha256sum | cut -c1-12)
	echo "py${PY/./}-$h"
}

node_key() {
	local h
	h=$(cat "$FRONTEND/package.json" "$FRONTEND/package-lock.json" | sha256sum | cut -c1-12)
	echo "node-$h"
}

# --- uv --------------------------------------------------------------------

find_uv() {
	if [ -n "${UV:-}" ] && [ -x "$UV" ]; then echo "$UV"; return; fi
	if command -v uv >/dev/null 2>&1; then command -v uv; return; fi
	local own="$CACHE/uv/bin/uv"
	if [ ! -x "$own" ]; then
		(
			flock 9
			if [ ! -x "$own" ]; then
				log "uv fehlt – installiere es einmalig nach $CACHE/uv"
				python3 -m venv "$CACHE/uv"
				"$CACHE/uv/bin/pip" install -q uv
			fi
		) 9>"$CACHE/locks/uv.lock"
	fi
	echo "$own"
}

# --- python venv -----------------------------------------------------------

build_py() { # $1 = target dir (must not exist yet)
	local dir=$1 uv
	uv=$(find_uv)
	local -a reqs
	mapfile -t reqs < <(ci_requirements)
	log "baue Python $PY-Umgebung $(basename "$dir") (${reqs[*]} ${EXTRA_PY[*]})"
	"$uv" venv -q --relocatable --python "$PY" "$dir"
	"$uv" pip install -q --python "$dir/bin/python" "${reqs[@]}" "${EXTRA_PY[@]}"
	{
		echo "built=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
		echo "python=$("$dir/bin/python" -c 'import platform; print(platform.python_version())')"
		echo "requirements=$(ci_requirements_line)"
		"$uv" pip freeze --python "$dir/bin/python" |
			grep -iE '^(homeassistant|pytest|pytest-asyncio|pytest-xdist|ruff|aiohttp|asyncssh|pysnmp)=='
	} >"$dir/.ready"
}

ensure_py() { # $1 = "force" to rebuild
	local key dir
	key=$(py_key)
	dir="$CACHE/$key"
	if [ "${1:-}" != force ] && [ -f "$dir/.ready" ]; then
		warn_if_stale "$dir"
		echo "$dir/bin/python"
		return
	fi
	(
		flock 9
		if [ "${1:-}" = force ] || [ ! -f "$dir/.ready" ]; then
			rm -rf "$dir.new"
			build_py "$dir.new"
			# Swap in one step; a running pytest keeps its open files.
			if [ -e "$dir" ]; then mv "$dir" "$dir.old.$$"; fi
			mv "$dir.new" "$dir"
			rm -rf "$dir.old.$$"
		fi
	) 9>"$CACHE/locks/$key.lock"
	echo "$dir/bin/python"
}

warn_if_stale() {
	local ready=$1/.ready age
	age=$(($(date +%s) - $(stat -c %Y "$ready")))
	if [ "$age" -gt $((STALE_DAYS * 86400)) ]; then
		log "Hinweis: Umgebung ist $((age / 86400)) Tage alt; die CI installiert die neuesten Versionen."
		log "         Neu bauen mit: scripts/test-env.sh rebuild"
	fi
}

# --- frontend node_modules -------------------------------------------------

ensure_node() {
	local key dir link
	key=$(node_key)
	dir="$CACHE/$key"
	link="$FRONTEND/node_modules"
	if [ ! -f "$dir/.ready" ]; then
		(
			flock 9
			if [ ! -f "$dir/.ready" ]; then
				rm -rf "$dir.new"
				mkdir -p "$dir.new"
				cp "$FRONTEND/package.json" "$FRONTEND/package-lock.json" "$dir.new/"
				log "installiere Frontend-Abhängigkeiten nach $key (npm ci --legacy-peer-deps)"
				(cd "$dir.new" && npm ci --legacy-peer-deps --no-audit --no-fund --loglevel=error >&2)
				date -u +%Y-%m-%dT%H:%M:%SZ >"$dir.new/.ready"
				mv "$dir.new" "$dir"
			fi
		) 9>"$CACHE/locks/$key.lock"
	fi
	if [ -L "$link" ] || [ ! -e "$link" ]; then
		ln -sfn "$dir/node_modules" "$link"
	else
		log "Hinweis: $link ist ein eigener Ordner dieses Worktrees und wird benutzt wie er ist."
		log "         Für die gemeinsame Kopie: Ordner löschen und erneut aufrufen."
	fi
	echo "$link"
}

# --- maintenance -----------------------------------------------------------

info() {
	local key=$(py_key) nkey=$(node_key)
	echo "Repo (Code unter Test): $REPO"
	echo "Cache:                  $CACHE"
	echo "Python-Umgebung:        $CACHE/$key $([ -f "$CACHE/$key/.ready" ] || echo '(noch nicht gebaut)')"
	[ -f "$CACHE/$key/.ready" ] && sed 's/^/    /' "$CACHE/$key/.ready"
	echo "Frontend-Module:        $CACHE/$nkey $([ -f "$CACHE/$nkey/.ready" ] || echo '(noch nicht installiert)')"
	true
}

prune() {
	# Removes builds of other requirement sets.  A build is skipped when its
	# lock is held (being built) or a process still runs from it.
	local keep_py keep_node d name
	keep_py=$(py_key)
	keep_node=$(node_key)
	for d in "$CACHE"/py*-* "$CACHE"/node-*; do
		[ -d "$d" ] || continue
		name=$(basename "$d")
		case "$name" in "$keep_py" | "$keep_node") continue ;; esac
		if pgrep -f -- "$d/" >/dev/null 2>&1; then
			log "behalte $name (wird gerade benutzt)"
			continue
		fi
		(
			flock -n 9 || { log "behalte $name (gesperrt)"; exit 0; }
			log "entferne $name"
			rm -rf "$d"
		) 9>"$CACHE/locks/${name%%.*}.lock"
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
