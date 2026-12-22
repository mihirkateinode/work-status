"""Where the project's files live. Every other module takes its paths from here."""

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent

SHARED_SETTINGS = PROJECT_DIR / "config" / "sections.toml"     # team settings, in git
ENV_FILE = PROJECT_DIR / ".env"                                 # Redmine credentials, git-ignored
STATS_FILE = PROJECT_DIR / "stats" / "benchmarks.csv"           # --time and scripts/benchmark.py


def personal_settings():
    """The developer's own settings file (optional, outside git)."""
    return Path(os.environ.get("WORK_STATUS_USER_CONFIG", "~/.config/work-status/config.toml")).expanduser()
