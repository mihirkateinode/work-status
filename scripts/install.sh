#!/usr/bin/env bash
# One-time setup of work-status for a developer. Safe to run again: every step checks first.
#   1. Python 3.11+ and requests
#   2. .env with your Redmine API key (asked with hidden typing; never printed), chmod 600
#   3. GitHub CLI logged in (for the "PRs checked" section)
#   4. a work-status function in ~/.bashrc (backed up first, never added twice)
#   5. work-status --check
set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # the project folder
BASHRC="$HOME/.bashrc"
ok()   { printf '✔ %s\n' "$*"; }
bad()  { printf '✘ %s\n' "$*"; }
note() { printf '! %s\n' "$*"; }

echo "work-status setup in $DIR"
echo

# 1. Python
if ! command -v python3 >/dev/null; then
    bad "python3 not found: sudo apt install python3"; exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    bad "python3 $(python3 -c 'import platform; print(platform.python_version())') is too old: 3.11 or newer is needed"; exit 1
fi
ok "python3 $(python3 -c 'import platform; print(platform.python_version())')"
if python3 -c 'import requests' 2>/dev/null; then
    ok "requests installed"
else
    bad "the requests package is missing: sudo apt install python3-requests   (or: pip install -r $DIR/requirements.txt)"
    exit 1
fi

# 2. .env
ENV_FILE="$DIR/.env"
if [ -f "$ENV_FILE" ]; then
    chmod 600 "$ENV_FILE"
    ok ".env exists, kept as it is (permissions set to 600)"
else
    cp "$DIR/.env.example" "$ENV_FILE"
    chmod 600 "$ENV_FILE"
    if [ -t 0 ]; then
        echo "Your Redmine API key: Redmine > My account > API access key > Show."
        read -rsp "Paste it here (the input is hidden): " KEY
        echo
        if [ -n "$KEY" ]; then
            # the key goes through stdin, so it is not visible in the process list
            printf '%s' "$KEY" | python3 -c '
import sys
path, key = sys.argv[1], sys.stdin.read().strip()
lines = open(path).read().splitlines()
lines = [f"REDMINE_API_KEY={key}" if l.startswith("REDMINE_API_KEY=") else l for l in lines]
open(path, "w").write("\n".join(lines) + "\n")' "$ENV_FILE"
            unset KEY
            ok ".env created with your key (permissions 600, git-ignored)"
        else
            note ".env created without a key: put it in $ENV_FILE (REDMINE_API_KEY=...)"
        fi
    else
        note ".env created from .env.example: put your key in $ENV_FILE (REDMINE_API_KEY=...)"
    fi
fi

# 3. GitHub CLI
GH="$(command -v gh || true)"
[ -z "$GH" ] && [ -x /snap/bin/gh ] && GH=/snap/bin/gh
if [ -z "$GH" ]; then
    note "GitHub CLI (gh) not found: install it for the PRs section (https://cli.github.com), then run: gh auth login"
elif "$GH" auth status >/dev/null 2>&1; then
    ok "gh logged in"
else
    note "gh is not logged in: run  gh auth login   (needed for the PRs section)"
fi

# 4. shell function
chmod +x "$DIR/bin/work-status"
LINE="work-status() { /usr/bin/env python3 \"$DIR/bin/work-status\" \"\$@\"; }"
if [ -f "$BASHRC" ] && grep -q 'work-status()' "$BASHRC"; then
    ok "~/.bashrc already has a work-status function, not changed:"
    grep -n 'work-status()' "$BASHRC" | sed 's/^/    /'
else
    if [ -f "$BASHRC" ]; then
        BACKUP="$BASHRC.bak-work-status-$(date +%Y%m%d%H%M%S)"
        cp "$BASHRC" "$BACKUP"
        ok "backed up ~/.bashrc to $BACKUP"
    fi
    printf '\n# >>> work-status >>>\n%s\n# <<< work-status <<<\n' "$LINE" >> "$BASHRC"
    ok "added to ~/.bashrc:"
    echo "    $LINE"
    note "open a new terminal (or run: source ~/.bashrc) to use the work-status command"
fi

# 5. self-check
echo
echo "Running work-status --check ..."
echo
python3 "$DIR/bin/work-status" --check
