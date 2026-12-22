"""Saved copies of ticket histories (issue + journals), so unchanged tickets are not downloaded again.

A copy is used only when all of these hold; otherwise the ticket is downloaded again:
  * the ticket's updated_on in today's Redmine search equals the updated_on of the copy
    (Redmine changes updated_on on every save: status, assignee, fields, comments, subject);
  * the copy was downloaded at least SETTLE seconds after that updated_on, because updated_on has
    whole seconds only: a second change in the same second as the download would look unchanged;
  * the file reads back as valid JSON for that ticket.
The cache only skips downloads; it never decides which tickets are in the report.
"""

import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..files import atomic_write

SETTLE = timedelta(seconds=60)


def _parse(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class JournalCache:
    def __init__(self, folder, max_age_days=14, clock=lambda: datetime.now(timezone.utc)):
        self.folder = Path(folder).expanduser()
        self.max_age_days = max_age_days
        self.clock = clock
        self.problems = []      # unreadable copies, reported as warnings
        self._lock = threading.Lock()

    def _path(self, issue_id):
        return self.folder / f"{int(issue_id)}.json"

    def get(self, issue_id, updated_on):
        """The saved issue if it is still current, else None."""
        path = self._path(issue_id)
        try:
            data = json.loads(path.read_text())
            issue = data["issue"]
            if issue["id"] != int(issue_id):
                raise ValueError("copy is for another ticket")
            saved_updated_on, fetched_at = data["updated_on"], _parse(data["fetched_at"])
            _parse(saved_updated_on)
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError) as e:
            with self._lock:
                self.problems.append(f"#{issue_id}: unreadable saved copy ({e}), downloaded again")
            return None
        if saved_updated_on != updated_on:
            return None                                  # changed since the copy was taken
        if fetched_at - _parse(saved_updated_on) < SETTLE:
            return None                                  # copy taken within a minute of a change
        try:
            os.utime(path)                               # recently used: keep it
        except OSError:
            pass
        return issue

    def put(self, issue, fetched_at):
        """Save a freshly downloaded issue (only you can read it: it holds ticket data)."""
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        data = {"updated_on": issue["updated_on"],
                "fetched_at": fetched_at.astimezone(timezone.utc).isoformat(),
                "issue": issue}
        atomic_write(self._path(issue["id"]), json.dumps(data), mode=0o600)

    def prune(self):
        """Delete copies (and leftover temporary files) not used for max_age_days. Returns the count."""
        if not self.folder.is_dir():
            return 0
        cutoff = time.time() - self.max_age_days * 86400
        removed = 0
        for path in self.folder.iterdir():
            if path.suffix in (".json", ".tmp") and path.stat().st_mtime < cutoff:
                try:
                    path.unlink()
                    removed += 1
                except OSError:
                    pass
        return removed
