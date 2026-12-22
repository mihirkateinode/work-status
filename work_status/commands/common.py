"""Steps shared by the commands."""

from dataclasses import dataclass

from ..credentials import load_credentials
from ..redmine.client import Redmine


@dataclass
class RedmineSession:
    client: Redmine
    me: int                 # my Redmine user id (the owner of the API key)
    status_names: dict      # status id -> name


def connect_redmine(workers=1):
    """Log in with the configured key: who am I, and what are the status names.
    `workers`: how many pages of one search are fetched at the same time."""
    client = Redmine(*load_credentials(), page_workers=workers)
    return RedmineSession(client, client.current_user()["id"], client.statuses())


def full_scan_wanted(args, window):
    """--full-scan / --no-full-scan; by default on for today, off for past dates (slower there)."""
    return args.full_scan if args.full_scan is not None else window.is_today


def timeline_line(window, when, who, what):
    """One line of an --explain timeline; ► marks events inside the window."""
    inside = window.contains(when)
    where = "" if inside else ("  (before the window)" if when < window.start else "  (after the window)")
    return f"{'► ' if inside else '  '}{window.local(when)}  {who:<20} {what}{where}"
