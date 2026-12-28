"""Redmine credentials: REDMINE_URL / REDMINE_API_KEY from the environment, else the project .env file.

The key is only ever returned to the Redmine client; it is never printed or logged.
"""

import os
import re
import stat
from pathlib import Path

from . import paths
from .console import warn
from .errors import ConfigError

API_KEY_FORMAT = re.compile(r"[0-9a-fA-F]{40}")                 # what Redmine shows under My account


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
    check_key_format(key, "the environment" if env.get("REDMINE_API_KEY") else path)
    return url.rstrip("/"), key


def check_key_format(key, source):
    """Raise ConfigError unless the key is 40 hex characters. The message never contains the key."""
    if API_KEY_FORMAT.fullmatch(key):
        return
    problem = f"it has {len(key)} characters" if len(key) != 40 else "it has characters other than 0-9 and a-f"
    raise ConfigError(
        f"REDMINE_API_KEY in {source} is wrong: {problem}, a Redmine key is exactly 40 hex characters "
        "(0-9, a-f). Copy it again from Redmine > My account > API access key > Show")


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
