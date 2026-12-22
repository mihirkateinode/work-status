"""Settings: the shared config/sections.toml, with the personal file on top of it.

The personal file (~/.config/work-status/config.toml, optional) lists only the keys a developer
wants different; tables are merged key by key. A key that is not known is refused, naming the file,
so a typo never goes unnoticed.
"""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from .errors import ConfigError

STATUS_GROUPS = ("new", "in_progress", "resolved", "rejected", "other", "closed",
                 "closed_after_resolved", "closed_after_rejected")


def _flag(value):
    if not isinstance(value, bool):
        raise ValueError(f"must be true or false, got {value!r}")
    return value


# top-level key in the file -> (Settings attribute, converter)
SCALARS = {
    "timezone": ("timezone", str),
    "day_end": ("day_end", str),
    "github_repo": ("github_repo", str),
    "save_dir": ("save_dir", str),
    "save_filename": ("save_filename", str),
    "save": ("save", _flag),
    "clipboard": ("clipboard", _flag),
    "greeting": ("greeting", str),
    "intro": ("intro", str),
    "cache_dir": ("cache_dir", str),
    "cache_days": ("cache_days", int),
    "crawling_status_field_id": ("crawling_field_id", int),
    "workers": ("workers", int),
}

# every key a settings file may contain; None = a free-form table
ALLOWED_KEYS = {
    "": set(SCALARS) | {"statuses", "crawling_status"},
    "statuses": set(STATUS_GROUPS),
    "crawling_status": {"needs_review_heading", "headings", "order"},
    "crawling_status.headings": None,
    "crawling_status.order": {"headings"},
}


@dataclass
class Settings:
    timezone: str = "Asia/Kolkata"
    day_end: str = "24:00"                      # past dates end here; today ends now
    github_repo: str = "intelligence-node-github/crawler"
    save_dir: str = str(paths.PROJECT_DIR / "reports")
    save_filename: str = "%d-%B-%Y.txt"
    save: bool = False                          # save only with --save
    clipboard: bool = True                      # copy to the Windows clipboard
    greeting: str = "Hello sir,"
    intro: str = "Today's work,"
    cache_dir: str = "~/.cache/work-status/journals"
    cache_days: int = 14
    crawling_field_id: int = 61
    workers: int = 4
    # Redmine status ids per group (see config/sections.toml)
    new: list = field(default_factory=lambda: [1])
    in_progress: list = field(default_factory=lambda: [2, 12])
    resolved: list = field(default_factory=lambda: [3])
    rejected: list = field(default_factory=lambda: [6])
    other: list = field(default_factory=list)
    closed: list = field(default_factory=lambda: [5, 14, 17])
    closed_after_resolved: list = field(default_factory=lambda: [5, 17])
    closed_after_rejected: list = field(default_factory=lambda: [14])
    # crawling status -> heading
    needs_review_heading: str = "In Progress - needs review"
    crawling_headings: dict = field(default_factory=dict)      # lower-case value -> heading
    heading_order: list = field(default_factory=list)

    @property
    def known_statuses(self):
        return set().union(*(getattr(self, group) for group in STATUS_GROUPS))


def settings_files(shared=paths.SHARED_SETTINGS, personal=None):
    """The files that make up the settings, shared first."""
    personal = paths.personal_settings() if personal is None else Path(personal)
    return [Path(shared)] + ([personal] if personal.is_file() else [])


def load_settings(shared=paths.SHARED_SETTINGS, personal=None):
    raw = {}
    for file in settings_files(shared, personal):
        raw = _merge(raw, _read(file))
    return _build(raw)


def _read(path):
    try:
        with open(path, "rb") as f:
            raw = tomllib.load(f)
    except FileNotFoundError:
        raise ConfigError(f"settings file not found: {path}")
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"settings file {path} is not valid TOML: {e}")
    _check_keys(raw, path)
    return raw


def _check_keys(table, path, prefix=""):
    allowed = ALLOWED_KEYS.get(prefix)
    if allowed is None:
        return
    for key, value in table.items():
        name = f"{prefix}.{key}" if prefix else key
        if key not in allowed:
            raise ConfigError(f"unknown setting {name!r} in {path} (allowed here: {', '.join(sorted(allowed))})")
        if isinstance(value, dict):
            _check_keys(value, path, name)


def _merge(base, override):
    """Tables are merged key by key; any other value in `override` replaces the one in `base`."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _build(raw):
    s = Settings()
    for key, (attribute, convert) in SCALARS.items():
        if key in raw:
            try:
                setattr(s, attribute, convert(raw[key]))
            except (TypeError, ValueError) as e:
                raise ConfigError(f"setting {key!r}: {e}")
    for group in STATUS_GROUPS:
        if group in raw.get("statuses", {}):
            try:
                setattr(s, group, [int(x) for x in raw["statuses"][group]])
            except (TypeError, ValueError):
                raise ConfigError(f"setting 'statuses.{group}' must be a list of status ids")

    save_dir = Path(s.save_dir).expanduser()
    s.save_dir = str(save_dir if save_dir.is_absolute() else paths.PROJECT_DIR / save_dir)

    crawling = raw.get("crawling_status", {})
    s.needs_review_heading = crawling.get("needs_review_heading", s.needs_review_heading)
    s.crawling_headings = {k.strip().lower(): v for k, v in crawling.get("headings", {}).items()}
    s.heading_order = list(crawling.get("order", {}).get("headings", []))
    return s
