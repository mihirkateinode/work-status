"""work-status TICKET --explain: why a ticket is (or is not) in the report.

Prints the ticket's journal timeline around the window, its state at the end of the window,
whether the report's searches find it, and the reason each section rule matched or failed.
It runs the same searches (limited to this ticket, so it is quick) and the same classify() as the
report, so it cannot disagree with it.
"""

from .. import console, progress
from ..errors import ExitCode
from ..output.render import clean_subject
from ..redmine.search import find_candidates
from ..rules import sections
from ..rules.timeline import build_changes, state_at
from ..window import build_window
from .common import connect_redmine, full_scan_wanted, timeline_line

DAYS_SHOWN_BEFORE = 7      # older journals are counted, not listed


def run(args, settings, numbers):
    window = build_window(settings.timezone, settings.day_end, args.date, args.day_end)
    with progress.step("Connecting to Redmine"):
        redmine = connect_redmine(settings.workers)
    with progress.step("Searching like the report does") as searching:
        found = find_candidates(redmine.client, redmine.me, window.start, settings,
                                full_scan_wanted(args, window), only_ids=numbers, progress=searching)
    for n, number in enumerate(numbers):
        with progress.step(f"Reading ticket #{number}"):
            issue = redmine.client.issue_with_journals(number)    # always fresh, never from the cache
        console.report(("\n" if n else "") + explain(issue, redmine, window, settings, number in found))
    return ExitCode.OK


def explain(issue, redmine, window, settings, found_by_search):
    me, field_id = redmine.me, settings.crawling_field_id
    person = lambda user: "you" if user == me else (redmine.client.user_name(user) if user is not None else "nobody")
    status = lambda s: redmine.status_names.get(s, f"status {s}") if s is not None else "-"

    changes = build_changes(issue, field_id)
    lines = [f"#{issue['id']} {clean_subject(issue['subject'])}", f"window {window.describe()}", ""]
    lines += _timeline(changes, window, person, status)
    lines.append("")

    end_state = state_at(issue, changes, window.end, field_id)
    if end_state is None:
        lines.append("state at the end: the ticket did not exist yet")
    else:
        lines.append(f"state at the end: {status(end_state.status)}, assigned to {person(end_state.assignee)}, "
                     f"crawling status {end_state.crawling or 'empty'!r}")
    lines.append("found by the report's searches: " + ("yes" if found_by_search else
                 "NO: the report never looks at this ticket (not touched by you, not assigned to you, or not "
                 "updated since the window started; for a past date try --full-scan)"))
    lines.append("")

    trace = sections.Trace()
    entry = sections.classify(issue, me, window.bounds, settings, redmine.status_names, trace=trace)
    lines += [f"{'✔' if matched else '✘'} rule {rule:<14} {reason}" for rule, matched, reason in trace.steps]
    lines += ["", _result(entry, found_by_search)]
    return "\n".join(lines) + "\n"


def _timeline(changes, window, person, status):
    first_shown = window.start.timestamp() - DAYS_SHOWN_BEFORE * 86400
    hidden = sum(1 for c in changes if c.when.timestamp() < first_shown)
    lines = [f"  ({hidden} older journals not shown)"] if hidden else []
    for c in changes:
        if c.when.timestamp() < first_shown:
            continue
        what = []
        if c.before.status != c.after.status:
            what.append(f"status {status(c.before.status)} -> {status(c.after.status)}")
        if c.before.assignee != c.after.assignee:
            what.append(f"assignee {person(c.before.assignee)} -> {person(c.after.assignee)}")
        if c.before.crawling != c.after.crawling:
            what.append(f"crawling status {c.before.crawling or 'empty'!r} -> {c.after.crawling or 'empty'!r}")
        lines.append(timeline_line(window, c.when, person(c.author_id), "; ".join(what) or "comment / other fields"))
    if not changes:
        lines.append("  (no journals)")
    lines.append("  ► = inside the window")
    return lines


def _result(entry, found_by_search):
    if entry is None:
        return "result: not reported"
    if not found_by_search:
        return f"result: would be under {entry.section!r}, but the searches do not find it"
    return f"result: under {entry.section!r}"
