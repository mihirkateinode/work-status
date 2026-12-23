"""work-status [--date] [--prs]: build the report, print it, save/copy it as asked.

Steps (each one timed for --time):
  1. log in to Redmine            4. sort the tickets into sections
  2. search candidate tickets     5. PRs checked (only with --prs)
  3. load their histories         6. print / save / copy
"""

from .. import console, progress
from ..errors import ExitCode, GitHubError
from ..github.prs import checked_prs
from ..output.deliver import choose_delivery, deliver
from ..output.render import render
from ..redmine.cache import JournalCache
from ..redmine.histories import load_histories
from ..redmine.search import find_candidates
from ..rules import sections
from ..rules.comments import my_last_comment
from ..timing import Timer, record, recording_enabled
from ..window import build_window
from .common import connect_redmine, full_scan_wanted

INCOMPLETE_MARK = "*** INCOMPLETE REPORT: some tickets could not be loaded ***\n"


def run(args, settings, raw_args):
    window = build_window(settings.timezone, settings.day_end, args.date, args.day_end)
    timer = Timer()

    with progress.step("Connecting to Redmine"):
        redmine = connect_redmine(settings.workers)
    timer.step("setup", "settings + Redmine login")

    full_scan = full_scan_wanted(args, window)
    with progress.step("Searching your tickets") as searching:
        candidates = find_candidates(redmine.client, redmine.me, window.start, settings, full_scan,
                                     progress=searching)
    timer.step("searches", "Redmine searches", f"{len(candidates)} tickets")

    cache = None if args.no_cache else JournalCache(settings.cache_dir, settings.cache_days)
    with progress.step("Reading ticket histories") as reading:
        histories = load_histories(redmine.client, candidates, settings.workers, cache, progress=reading)
    timer.step("histories", "ticket histories", f"{histories.downloaded} downloaded, "
               f"{histories.from_cache} from cache" + (" (cache off)" if cache is None else ""))
    _tidy_cache(cache)

    entries = classify_all(histories.issues, redmine, window, settings)
    if args.with_comments:
        _add_comments(entries, histories.issues, redmine.me, window)
    timer.step("sections", "sorting into sections", f"{len(entries)} reported")

    prs = _checked_prs(settings, window) if args.prs else None
    if args.prs:
        timer.step("prs", "GitHub PRs", f"{len(prs)} PRs" if prs is not None else "failed")

    text = render(window.report_date, entries, prs or [], settings, redmine.client.user_name)
    _print_notes(window, full_scan, len(candidates), len(entries), prs)

    code = _deliver(text, histories, window, settings, args)
    if args.time:
        _show_timing(timer, args, raw_args, window, candidates, histories, cache, code)
    return code


def classify_all(issues, redmine, window, settings):
    """The report entries. A ticket in a status the settings do not know is named in a warning,
    never dropped silently."""
    entries, unmapped = [], {}
    for issue in issues.values():
        entry = sections.classify(issue, redmine.me, window.bounds, settings, redmine.status_names)
        if entry:
            entries.append(entry)
            continue
        status = sections.unmapped_status(issue, redmine.me, window.bounds, settings)
        if status is not None:
            unmapped.setdefault(status, []).append(issue["id"])
    for status, ids in sorted(unmapped.items()):
        console.warn(f"status {redmine.status_names.get(status, status)!r} (id {status}) is not in "
                     f"config/sections.toml; not reported: {', '.join('#' + str(i) for i in sorted(ids))}")
    return entries


def _add_comments(entries, issues, me, window):
    """--with-comments: my last public comment of the window under each reported ticket."""
    for entry in entries:
        entry.note = my_last_comment(issues[entry.issue_id], me, window.start, window.end)


def _checked_prs(settings, window):
    """The PRs checked, or None when GitHub failed (the Redmine report still goes out)."""
    try:
        with progress.step("Checking your PRs on GitHub"):
            return checked_prs(settings.github_repo, window.start, window.end)
    except GitHubError as e:
        console.warn(f"PRs checked section left out: {e}")
        return None


def _tidy_cache(cache):
    if cache:
        for problem in cache.problems:
            console.warn(problem)
        cache.prune()


def _print_notes(window, full_scan, checked, reported, prs):
    if not window.is_today:
        moment = (f"the end of {window.report_date:%d/%m/%Y}" if window.ends_after_report_day
                  else window.local(window.end, "%H:%M:%S on %d/%m/%Y"))
        console.warn(f"past date: In Progress and Pending show each ticket's state at {moment}, rebuilt "
                     "from its journals, and the subjects are today's."
                     + ("" if full_scan else " Tickets someone else took off you after that day, that you "
                        "never touched, can be missing: add --full-scan to check every ticket updated since."))
    console.info(f"window {window.describe()}{' (full scan)' if full_scan else ''}: {checked} tickets checked, "
                 f"{reported} reported" + (f", {len(prs)} PRs." if prs is not None else "."))


def _deliver(text, histories, window, settings, args):
    """Print/save/copy a complete report. An incomplete one goes nowhere unless --allow-partial,
    and then it carries the INCOMPLETE mark, so it cannot be sent by mistake."""
    delivery = choose_delivery(args, settings)
    if histories.complete:
        deliver(text, window.report_date, settings, delivery)
        return ExitCode.OK
    for issue_id, error in sorted(histories.failures.items()):
        console.error(f"could not load #{issue_id}: {error}")
    console.error(f"report INCOMPLETE: {len(histories.failures)} tickets could not be loaded")
    if args.allow_partial:
        deliver(INCOMPLETE_MARK + text, window.report_date, settings, delivery)
    return ExitCode.INCOMPLETE


def _show_timing(timer, args, raw_args, window, candidates, histories, cache, code):
    timer.step("output", "print, save, clipboard")
    console.info(timer.table())
    if not recording_enabled():
        return
    kind = ", ".join(["today" if window.is_today else "past date"]
                     + (["with PRs"] if args.prs else []) + (["no cache"] if cache is None else []))
    try:
        path = record(timer, f"work-status --time ({kind})", raw_args, len(candidates),
                      histories.downloaded, histories.from_cache, int(code))
        console.info(f"recorded in {path} (compare: python3 scripts/benchmark.py summary)")
    except OSError as e:
        console.warn(f"timing not recorded: {e}")
