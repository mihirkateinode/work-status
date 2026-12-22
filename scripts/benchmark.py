#!/usr/bin/env python3
"""Time work-status runs and keep the results, to compare versions or options.

    python3 scripts/benchmark.py run --label "redmine only" --runs 3 -- --no-copy
    python3 scripts/benchmark.py run --label "with PRs" --runs 3 -- --prs --no-copy
    python3 scripts/benchmark.py run --label "old version" --launcher /path/to/old/bin/work-status
    python3 scripts/benchmark.py summary

Each run is a real `work-status --time ...`; its step times are read from the --time table and
appended to stats/benchmarks.csv (the same file `work-status --time` writes to).
`summary` prints the average per label. The report text itself is thrown away.
"""

import argparse
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
from work_status.timing import append_row, read_rows  # noqa: E402

TICKETS = re.compile(r"(\d+) tickets checked")
CACHE = re.compile(r"(\d+) downloaded, (\d+) from cache")
STEPS = {"searches_s": "Redmine searches", "histories_s": "ticket histories", "prs_s": "GitHub PRs"}


def run(args):
    launcher = args.launcher or str(PROJECT_DIR / "bin" / "work-status")
    env = {**os.environ, "WORK_STATUS_NO_RECORD": "1"}          # this script writes the row itself
    for i in range(args.runs):
        started = time.monotonic()
        done = subprocess.run([sys.executable, launcher, "--time", *args.extra],
                              capture_output=True, text=True, env=env)
        row = parse_run(done.stderr)
        row.update(label=args.label, args=" ".join(args.extra), exit_code=done.returncode,
                   seconds=f"{time.monotonic() - started:.1f}")
        append_row(row)
        print(f"[{args.label}] run {i + 1}/{args.runs}: {row['seconds']} s, {row['tickets_checked']} tickets, "
              f"{row['downloaded']} downloaded, {row['from_cache']} from cache, exit {done.returncode}")
        if done.returncode != 0:
            print(done.stderr.strip()[-500:], file=sys.stderr)


def parse_run(stderr):
    """Counts and step times from a `work-status --time` run's stderr."""
    tickets, cache = TICKETS.search(stderr), CACHE.search(stderr)
    row = {"tickets_checked": tickets.group(1) if tickets else "",
           "downloaded": cache.group(1) if cache else "",
           "from_cache": cache.group(2) if cache else ""}
    for key, name in STEPS.items():
        step = re.search(rf"^  {name}\s+([\d.]+) s", stderr, re.M)
        row[key] = step.group(1) if step else ""
    return row


def summary(_args):
    rows = read_rows()
    if not rows:
        print("no results yet")
        return
    print("| label | runs | average s | min s | max s | tickets | downloaded | from cache "
          "| searches s | histories s | PRs s |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for label in dict.fromkeys(r["label"] for r in rows):
        group = [r for r in rows if r["label"] == label and r["exit_code"] == "0"]
        if group:
            print("| " + " | ".join([label, str(len(group))] + _stats(group)) + " |")


def _stats(group):
    seconds = [float(r["seconds"]) for r in group]
    count = lambda key: str(round(statistics.mean(int(r[key] or 0) for r in group)))
    step = lambda key: (f"{statistics.mean(float(r[key]) for r in group if r.get(key)):.1f}"
                        if any(r.get(key) for r in group) else "-")
    return [f"{statistics.mean(seconds):.1f}", f"{min(seconds):.1f}", f"{max(seconds):.1f}",
            count("tickets_checked"), count("downloaded"), count("from_cache"),
            step("searches_s"), step("histories_s"), step("prs_s")]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    timed = commands.add_parser("run", help="time some runs")
    timed.add_argument("--label", required=True)
    timed.add_argument("--runs", type=int, default=3)
    timed.add_argument("--launcher", help="work-status launcher to time (default: this project's)")
    timed.add_argument("extra", nargs=argparse.REMAINDER, help="arguments for work-status, after --")
    commands.add_parser("summary", help="average per label")
    args = parser.parse_args()
    if args.command == "run":
        args.extra = args.extra[1:] if args.extra[:1] == ["--"] else args.extra
        run(args)
    else:
        summary(args)


if __name__ == "__main__":
    main()
