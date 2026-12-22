"""Redmine credentials: REDMINE_URL / REDMINE_API_KEY from the environment, else the project .env file.

The key is only ever returned to the Redmine client; it is never printed or logged.
"""

import os
import stat
from pathlib import Path

from . import paths
from .console import warn
from .errors import ConfigError


def load_credentials(env=None, path=None):
    """(url, api_key). The environment wins over the .env file."""
    env = os.environ if env is None else env
    path = paths.ENV_FILE if path is None else Path(path)
    values = read_env_file(path)
    url = env.get("REDMINE_URL") or values.get("REDMINE_URL")
    key = env.get("REDMINE_API_KEY") or values.get("REDMINE_API_KEY")
    if not url or not key:
        raise ConfigError(
            f"Redmine credentials missing: run scripts/install.sh, or cp {paths.PROJECT_DIR / '.env.example'} "
            f"{path}, fill in REDMINE_API_KEY and run chmod 600 {path} "
            "(or set REDMINE_URL and REDMINE_API_KEY in the environment)")
    return url.rstrip("/"), key


def credentials_source(env=None, path=None):
    """Where the key comes from: "environment", ".env" or None. Never the key itself."""
    env = os.environ if env is None else env
    path = paths.ENV_FILE if path is None else Path(path)
    if env.get("REDMINE_API_KEY"):
        return "environment"
    return ".env" if path.is_file() else None


def readable_by_others(path):
    return bool(Path(path).stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO))


def read_env_file(path):
    """KEY=VALUE lines of a .env file ({} when it does not exist)."""
    path = Path(path)
    if not path.is_file():
        return {}
    if readable_by_others(path):
        warn(f"{path} is readable by other users; run: chmod 600 {path}")
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values
