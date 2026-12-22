"""Running the GitHub CLI (gh). Only read calls are made (searches, GraphQL queries)."""

import json
import os
import shutil
import subprocess

from ..errors import GitHubError

TIMEOUT = 90   # seconds per gh call


def find_gh():
    """gh's path. Cron has a short PATH, so also look where snap and apt install it."""
    for candidate in (shutil.which("gh"), "/snap/bin/gh", "/usr/bin/gh", "/usr/local/bin/gh"):
        if candidate and os.path.exists(candidate):
            return candidate
    raise GitHubError("gh is not installed or not on PATH (https://cli.github.com)")


def run_gh(args, gh=None):
    """gh's stdout; GitHubError when it fails or times out."""
    gh = gh or find_gh()
    try:
        result = subprocess.run([gh, *args], capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise GitHubError(f"gh timed out after {TIMEOUT}s")
    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        raise GitHubError(f"gh failed: {lines[0] if lines else 'exit ' + str(result.returncode)}")
    return result.stdout


def graphql(query, gh=None, **variables):
    """The `data` of a GraphQL answer. Ints are sent typed (-F), everything else as strings (-f)."""
    args = ["api", "graphql", "-f", f"query={query}"]
    for name, value in variables.items():
        if value is None:
            continue
        args += ["-F" if isinstance(value, int) else "-f", f"{name}={value}"]
    try:
        answer = json.loads(run_gh(args, gh))
    except ValueError:
        raise GitHubError("unexpected (non-JSON) answer from the GitHub API")
    if answer.get("errors"):
        raise GitHubError(f"GitHub API: {answer['errors'][0].get('message', answer['errors'][0])}")
    return answer.get("data") or {}


def current_login(gh=None):
    login = run_gh(["api", "user", "--jq", ".login"], gh).strip()
    if not login:
        raise GitHubError("gh is not logged in: run gh auth login")
    return login
