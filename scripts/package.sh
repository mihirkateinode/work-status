#!/usr/bin/env bash
# Make a zip of the project to give to a colleague, WITHOUT your secrets or your data:
# no .env (your API key), no reports/, no stats/benchmarks.csv, no caches.
#   scripts/package.sh            -> ~/work-status.zip
#   scripts/package.sh /some/dir  -> /some/dir/work-status.zip
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # the project folder
OUT_DIR="${1:-$HOME}"
OUT="$OUT_DIR/work-status.zip"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

mkdir "$STAGE/work-status"
# copy only what a colleague needs
for item in bin config docs scripts tests work_status \
            .env.example .gitignore AGENTS.md README.md flowCode.md pyproject.toml requirements.txt stats/performance.md; do
    if [ -e "$DIR/$item" ]; then
        mkdir -p "$STAGE/work-status/$(dirname "$item")"
        cp -r "$DIR/$item" "$STAGE/work-status/$item"
    fi
done
find "$STAGE" \( -name __pycache__ -o -name .pytest_cache -o -name '*.pyc' \) -prune -exec rm -rf {} +

# safety net: refuse to package anything that looks like a real key
if [ -e "$STAGE/work-status/.env" ] || grep -rqiE 'REDMINE_API_KEY=[0-9a-f]{20,}' "$STAGE"; then
    echo "✘ a real API key would be packaged: not creating $OUT" >&2
    exit 1
fi

rm -f "$OUT"
(cd "$STAGE" && python3 -m zipfile -c "$OUT" work-status)
echo "✔ $OUT  (no .env, no reports, no stats data)"
echo "  Your colleague: unzip it in their WSL home and run  ~/work-status/scripts/install.sh"
