#!/usr/bin/env bash
# Run the checks of this worktree with the shared test environment
# (scripts/test-env.sh).  The code under test is always the code of the
# worktree this script lives in; GitHub CI stays authoritative.
#
#   scripts/test.sh                       ruff check + ruff format --check + full pytest (-n auto)
#   scripts/test.sh lint                  ruff only (same commands as CI)
#   scripts/test.sh tests/test_api.py -k token   targeted pytest, arguments passed through
#   scripts/test.sh frontend              tsc --noEmit + npm test (shared node_modules) + panel-build
#   scripts/test.sh panel-build           is frontend/dist/ built from the sources? (clean build, needs the npm registry)
#   scripts/test.sh browser [name]        panel flows in a real browser, example data (docs/browser-tests.md)
#   scripts/test.sh info                  where the environment lives and what it contains
#
# HA_OPENWRT_TEST_PY=3.14 scripts/test.sh   runs against Python 3.14 (CI runs both).
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(git -C "$HERE" rev-parse --show-toplevel)
cd "$REPO"

lint() {
	"$PY" -m ruff check custom_components/
	"$PY" -m ruff format --check custom_components/
}

case "${1:-}" in
info)
	exec "$HERE/test-env.sh" info
	;;
frontend)
	"$HERE/test-env.sh" node >/dev/null
	cd custom_components/openwrt_router/frontend/topology
	npx --no-install tsc --noEmit -p .
	npm test
	cd "$REPO"
	node --test tests/panel_build/panel_build.test.mjs
	exec node scripts/check_panel_build.mjs
	;;
panel-build)
	node --test tests/panel_build/panel_build.test.mjs
	exec node scripts/check_panel_build.mjs
	;;
browser)
	"$HERE/test-env.sh" node >/dev/null
	shift
	exec node tests/browser/run.mjs "$@"
	;;
esac

PY=$("$HERE/test-env.sh" python)

case "${1:-}" in
"")
	lint
	exec "$PY" -m pytest tests/ -n "${HA_OPENWRT_TEST_WORKERS:-auto}" -q
	;;
lint)
	lint
	;;
*)
	exec "$PY" -m pytest "$@"
	;;
esac
