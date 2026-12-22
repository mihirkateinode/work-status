"""--time: how long each step of a run took, printed after the report and kept in stats/benchmarks.csv."""

import csv
import os
import time
from datetime import datetime, timezone

from . import paths
FIELDS = ["when_utc", "label", "args", "seconds", "tickets_checked", "downloaded", "from_cache", "exit_code",
          "searches_s", "histories_s", "prs_s"]


class Timer:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.started = self._last = clock()
        self.steps = []           # (key, name, seconds, note)

    def step(self, key, name, note=""):
        """Close the step that just finished."""
        now = self.clock()
        self.steps.append((key, name, now - self._last, note))
        self._last = now

    def seconds(self, key):
        return sum(s for k, _, s, _ in self.steps if k == key)

    @property
    def total(self):
        return self._last - self.started

    def table(self):
        width = max(len(name) for _, name, _, _ in self.steps)
        lines = [f"time taken: {self.total:.1f} s"]
        for _, name, seconds, note in self.steps:
            share = f"{100 * seconds / self.total:3.0f}%" if self.total else "  -"
            lines.append(f"  {name:<{width}}  {seconds:6.1f} s  {share}  {note}".rstrip())
        return "\n".join(lines)


def record(timer, label, args, tickets, downloaded, from_cache, exit_code, path=None):
    """Append this run to the stats file; returns its path."""
    return append_row({
        "label": label,
        "args": " ".join(args),
        "seconds": f"{timer.total:.1f}",
        "tickets_checked": tickets,
        "downloaded": downloaded,
        "from_cache": from_cache,
        "exit_code": exit_code,
        "searches_s": f"{timer.seconds('searches'):.1f}",
        "histories_s": f"{timer.seconds('histories'):.1f}",
        "prs_s": f"{timer.seconds('prs'):.1f}",
    }, path)


def append_row(row, path=None):
    """Append one row (when_utc is filled in) to the stats CSV, writing the header for a new file."""
    path = paths.STATS_FILE if path is None else path
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists()
    with open(path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow({"when_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), **row})
    return path


def read_rows(path=None):
    path = paths.STATS_FILE if path is None else path
    if not path.exists():
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def recording_enabled():
    # scripts/benchmark.py records its own rows; it sets this so runs are not counted twice
    return os.environ.get("WORK_STATUS_NO_RECORD") != "1"
