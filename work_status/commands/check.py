"""work-status --check: test the setup and say exactly what to fix.

One line per check: ✔ fine, ✘ must be fixed (exit code 1), ! worth knowing (does not fail).
Read-only towards Redmine and GitHub. Never prints the API key.
"""

import os
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .. import paths
from ..credentials import credentials_source, load_credentials, readable_by_others
from ..errors import AuthError, ExitCode, GitHubError, WorkStatusError
from ..github.gh import current_login, find_gh, run_gh
from ..output import clipboard
from ..redmine.client import Redmine
from ..settings import load_settings, settings_files

OK, BAD, NOTE = "✔", "✘", "!"


@dataclass
class CheckState:
    """What the checks learn as they go (a later check can need an earlier result)."""
    shared_settings: Path
    env: dict | None = None
    settings: object = None
    client: Redmine | None = None
    me: int | None = None
    lines: list = field(default_factory=list)

    def add(self, mark, name, text):
        self.lines.append((mark, name, text))

    @property
    def failed(self):
        return any(mark == BAD for mark, _, _ in self.lines)


def run(args, out=print, env=None):
    state = run_checks(Path(args.config), env)
    for mark, name, text in state.lines:
        out(f"{mark} {name:<10} {text}")
    out("")
    out("some checks failed: fix the ✘ lines above" if state.failed else "all good")
    return ExitCode.CONFIG if state.failed else ExitCode.OK


def run_checks(shared_settings, env=None):
    state = CheckState(shared_settings, env)
    for check in (check_python, check_settings, check_credentials, check_redmine, check_statuses,
                  check_crawling_field, check_github, check_folders, check_clipboard, check_shell):
        check(state)
    return state


def check_python(state):
    version = sys.version.split()[0]
    if sys.version_info >= (3, 11):
        state.add(OK, "python", version)
    else:
        state.add(BAD, "python", f"{version}: 3.11 or newer is needed")


def check_settings(state):
    try:
        state.settings = load_settings(state.shared_settings)
    except WorkStatusError as e:
        state.add(BAD, "settings", str(e))
        return
    files = settings_files(state.shared_settings)
    note = "" if len(files) > 1 else f"  (no personal file {paths.personal_settings()}, that is fine)"
    state.add(OK, "settings", " + ".join(str(f) for f in files) + note)


def check_credentials(state):
    try:
        url, key = load_credentials(state.env)
    except WorkStatusError as e:
        state.add(BAD, "key", str(e))
        return
    from_env = credentials_source(state.env) == "environment"
    detail = f"API key from {'the environment (REDMINE_API_KEY)' if from_env else paths.ENV_FILE}, Redmine {url}"
    if not from_env and readable_by_others(paths.ENV_FILE):
        state.add(BAD, "key", f"{detail}; others can read it: run chmod 600 {paths.ENV_FILE}")
    else:
        state.add(OK, "key", detail)
    state.client = Redmine(url, key, retries=1)


def check_redmine(state):
    if not state.client:
        return
    try:
        user = state.client.current_user()
    except AuthError:
        state.add(BAD, "redmine", "the API key was refused (HTTP 401): put a valid key in .env "
                                  "(Redmine > My account > API access key)")
        return
    except WorkStatusError as e:
        state.add(BAD, "redmine", str(e))
        return
    state.me = user["id"]
    name = f"{user.get('firstname', '')} {user.get('lastname', '')}".strip()
    state.add(OK, "redmine", f"reachable, key accepted: {name} (id {state.me})")


def check_statuses(state):
    if state.me is None or not state.settings:
        return
    try:
        names = state.client.statuses()
    except WorkStatusError as e:
        state.add(BAD, "statuses", str(e))
        return
    missing = sorted(set(names) - state.settings.known_statuses)
    if missing:
        state.add(BAD, "statuses", "not in config/sections.toml [statuses] (their tickets would be skipped "
                                   "with a warning): " + ", ".join(f"{names[i]} ({i})" for i in missing))
    else:
        state.add(OK, "statuses", f"all {len(names)} Redmine statuses are mapped in the config")


def check_crawling_field(state):
    if state.me is None or not state.settings:
        return
    field_id = state.settings.crawling_field_id
    try:
        sample = state.client.get("/issues.json", {"assigned_to_id": state.me, "status_id": "*", "limit": 25})["issues"]
    except (WorkStatusError, KeyError) as e:
        state.add(BAD, "field", str(e))
        return
    fields = {cf.get("id") for issue in sample for cf in issue.get("custom_fields", [])}
    if not sample:
        state.add(NOTE, "field", "no tickets assigned to you, so the crawling status field cannot be checked")
    elif field_id in fields:
        state.add(OK, "field", f"crawling status field {field_id} is readable")
    else:
        state.add(BAD, "field", f"custom field {field_id} is not on your tickets: check crawling_status_field_id")


def check_github(state):
    """Only needed for --prs, so problems here are notes, not failures."""
    if not state.settings:
        return
    try:
        gh = find_gh()
        login = current_login(gh)
        run_gh(["api", f"repos/{state.settings.github_repo}", "--jq", ".full_name"], gh)
    except GitHubError as e:
        state.add(NOTE, "github", f"{e}  (only needed for --prs; run gh auth login)")
        return
    state.add(OK, "github", f"gh logged in as {login}, {state.settings.github_repo} readable (for --prs)")


def check_folders(state):
    if not state.settings:
        return
    for name, folder in (("save dir", Path(state.settings.save_dir)),
                         ("cache dir", Path(state.settings.cache_dir).expanduser())):
        state.add(*_writable(name, folder))


def check_clipboard(state):
    if not state.settings:
        return
    if not state.settings.clipboard:
        state.add(NOTE, "clipboard", "off in the settings (clipboard = false)")
    elif clipboard.find_clip():
        state.add(OK, "clipboard", clipboard.find_clip())
    else:
        state.add(BAD, "clipboard", "clip.exe not found: set clipboard = false in your personal settings")


def check_shell(state):
    bashrc = Path("~/.bashrc").expanduser()
    if bashrc.is_file() and "work-status()" in bashrc.read_text(errors="replace"):
        state.add(OK, "shell", f"work-status function found in {bashrc}")
    else:
        state.add(NOTE, "shell", f"no work-status function in {bashrc}: run scripts/install.sh, or call bin/work-status")


def _writable(name, folder):
    existing = folder
    while not existing.exists() and existing != existing.parent:
        existing = existing.parent
    if not os.access(existing, os.W_OK):
        return BAD, name, f"{folder} is not writable"
    if not folder.is_dir():
        return OK, name, f"{folder} (created on first use)"
    try:
        with tempfile.TemporaryFile(dir=folder):
            pass
    except OSError as e:
        return BAD, name, f"{folder}: {e}"
    return OK, name, f"{folder} writable"
