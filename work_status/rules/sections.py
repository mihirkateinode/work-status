"""Section rules. Each ticket goes in the first section whose rule matches:

1. Resolved / Rejected: moved to that status in the window, by me or while assigned to me, and
   still in it (or closed from it: Resolved -> Closed) at the end, even if reassigned afterwards.
2. Reassigned: taken off me in the window and not back with me at the end. It names the person it
   went to from me; who they pass it on to afterwards is not followed.
   A ticket not assigned to me at the end, and not taken off me, is not mine: not reported.
3. In Progress / Started Work, assigned to me at the end: heading = its crawling status.
   Other open statuses (On Hold, ...) assigned to me: heading = the status name.
4. Pending: New, assigned to me at the end.
Anything else (closed, or Resolved/Rejected on an earlier day and untouched) is not reported.

Every rule also says why it matched or not (Trace), which is what --explain prints.
"""

from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

from .timeline import build_changes, state_at

RESOLVED = "Resolved"
REASSIGNED = "Reassigned"
REJECTED = "Rejected"
PENDING = "Pending"

NOT_REPORTED = object()     # a rule's answer when the ticket is certainly not in the report


@dataclass
class Entry:
    issue_id: int
    subject: str
    section: str          # RESOLVED, REJECTED, REASSIGNED, PENDING or an In Progress heading
    kind: str             # "resolved", "rejected", "reassigned", "in_progress", "other", "pending"
    sort_key: tuple
    reassigned_to: int | None = None
    note: str | None = None       # --with-comments: my last comment that day


@dataclass
class Trace:
    """(rule, matched, reason) per rule tried, for --explain."""
    steps: list = field(default_factory=list)

    def note(self, rule, matched, reason):
        self.steps.append((rule, matched, reason))


@dataclass
class Ticket:
    """One ticket as the rules see it."""
    issue: dict
    me: int
    start: object
    end: object
    settings: object
    status_names: dict
    changes: list
    end_state: object        # State at the end of the window (None: created after it)
    trace: Trace

    @property
    def changes_in_window(self):
        return [c for c in self.changes if self.start <= c.when < self.end]

    def status_name(self, status):
        return self.status_names.get(status, f"status {status}")

    def at(self, when):
        return when.astimezone(ZoneInfo(self.settings.timezone)).strftime("%H:%M:%S %d/%m")

    def entry(self, section, kind, sort_key, **extra):
        return Entry(self.issue["id"], self.issue["subject"], section, kind, sort_key, **extra)


def classify(issue, me, window, settings, status_names, trace=None):
    """The report entry for one ticket, or None when it does not belong in the report."""
    start, end = window
    field_id = settings.crawling_field_id
    changes = build_changes(issue, field_id)
    ticket = Ticket(issue, me, start, end, settings, status_names, changes,
                    state_at(issue, changes, end, field_id), trace if trace is not None else Trace())
    if ticket.end_state is None:
        ticket.trace.note("ticket", False, "created after the end of the window")
        return None

    for rule in (resolved_rule, rejected_rule, reassigned_rule, open_status_rule, pending_rule):
        answer = rule(ticket)
        if answer is NOT_REPORTED:
            return None
        if answer is not None:
            return answer
    return None


# ---- rule 1: Resolved / Rejected ------------------------------------------------------------

def resolved_rule(ticket):
    s = ticket.settings
    return _moved_to_and_stayed(ticket, RESOLVED, "resolved", s.resolved, s.closed_after_resolved)


def rejected_rule(ticket):
    s = ticket.settings
    return _moved_to_and_stayed(ticket, REJECTED, "rejected", s.rejected, s.closed_after_rejected)


def _moved_to_and_stayed(ticket, section, kind, status_ids, closed_ids):
    """Moved to `status_ids` in the window by me / while mine, and after that move (until the end
    of the window) only moved on to the same kind or its closed statuses."""
    rule = f"1 {section}"
    allowed = status_ids + closed_ids
    moves = [i for i, c in enumerate(ticket.changes)
             if ticket.start <= c.when < ticket.end and _status_moved(c) and c.after.status in status_ids]

    if ticket.end_state.status not in allowed:
        left = _first_move_away(ticket, moves[-1], allowed) if moves else None
        if left:
            reason = (f"moved to {section} at {ticket.at(ticket.changes[moves[-1]].when)}, but moved on to "
                      f"{ticket.status_name(left.after.status)} at {ticket.at(left.when)}")
        else:
            reason = f"status at the end is {ticket.status_name(ticket.end_state.status)}"
        ticket.trace.note(rule, False, reason)
        return None

    reason = f"no move to {section} in the window (it was {ticket.status_name(ticket.end_state.status)} already)"
    for i in reversed(moves):
        move = ticket.changes[i]
        mine = ticket.me in (move.author_id, move.before.assignee, move.after.assignee)
        left = _first_move_away(ticket, i, allowed)
        if not mine:
            reason = f"moved to {section} at {ticket.at(move.when)} by someone else, not assigned to you"
        elif left:
            reason = (f"moved to {section} at {ticket.at(move.when)}, but moved on to "
                      f"{ticket.status_name(left.after.status)} at {ticket.at(left.when)}")
        else:
            by = "by you" if move.author_id == ticket.me else "while assigned to you"
            ticket.trace.note(rule, True, f"moved to {section} at {ticket.at(move.when)} {by}")
            return ticket.entry(section, kind, (move.when, ticket.issue["id"]))
    ticket.trace.note(rule, False, reason)
    return None


def _status_moved(change):
    return change.before.status != change.after.status


def _first_move_away(ticket, index, allowed):
    """The first status change after changes[index], before the window ends, to a status not in `allowed`."""
    for change in ticket.changes[index + 1:]:
        if change.when >= ticket.end:
            return None
        if _status_moved(change) and change.after.status not in allowed:
            return change
    return None


# ---- rule 2: Reassigned ---------------------------------------------------------------------

def reassigned_rule(ticket):
    rule = "2 Reassigned"
    if ticket.end_state.assignee == ticket.me:
        ticket.trace.note(rule, False, "assigned to you at the end")
        return None
    for change in reversed(ticket.changes_in_window):
        if change.before.assignee == ticket.me and change.after.assignee != ticket.me:
            ticket.trace.note(rule, True, f"taken off you at {ticket.at(change.when)}")
            return ticket.entry(REASSIGNED, "reassigned", (change.when, ticket.issue["id"]),
                                reassigned_to=change.after.assignee)
    ticket.trace.note(rule, False, "not assigned to you at the end, and not taken off you in the window"
                                   " -> not your ticket for this day")
    return NOT_REPORTED


# ---- rule 3: In Progress and other open statuses -----------------------------------------------

def open_status_rule(ticket):
    rule = "3 In Progress"
    state, settings = ticket.end_state, ticket.settings
    if state.status in settings.in_progress:
        heading = crawling_heading(state.crawling, settings)
        ticket.trace.note(rule, True, f"{ticket.status_name(state.status)}, crawling status "
                                      f"{state.crawling or 'empty'!r} -> heading {heading!r}")
        return ticket.entry(heading, "in_progress", (ticket.issue["id"],))
    if state.status in settings.other:
        name = ticket.status_name(state.status)
        ticket.trace.note(rule, True, f"other open status -> heading {name!r}")
        return ticket.entry(name, "other", (ticket.issue["id"],))
    ticket.trace.note(rule, False, f"status at the end is {ticket.status_name(state.status)}")
    return None


def crawling_heading(value, settings):
    value = (value or "").strip()
    if not value:
        return settings.needs_review_heading
    return settings.crawling_headings.get(value.lower(), value)


# ---- rule 4: Pending ------------------------------------------------------------------------

def pending_rule(ticket):
    rule = "4 Pending"
    state, settings = ticket.end_state, ticket.settings
    if state.status in settings.new:
        ticket.trace.note(rule, True, "New, assigned to you")
        return ticket.entry(PENDING, "pending", (ticket.issue["id"],))
    reason = f"status at the end is {ticket.status_name(state.status)}, not New -> not reported"
    if state.status in settings.resolved + settings.rejected + settings.closed:
        reason += " (Resolved/Rejected/closed tickets show only on the day they change)"
    ticket.trace.note(rule, False, reason)
    return None


# ---- helpers for the report ------------------------------------------------------------------

def unmapped_status(issue, me, window, settings):
    """The status id when the ticket is assigned to me at the end of the window in a status the
    settings do not know at all (it would otherwise disappear without a word), else None."""
    field_id = settings.crawling_field_id
    end_state = state_at(issue, build_changes(issue, field_id), window[1], field_id)
    if end_state is None or end_state.assignee != me:
        return None
    return None if end_state.status in settings.known_statuses else end_state.status


def section_order(entries, settings):
    """Resolved, In Progress headings, other status headings, Reassigned, Rejected, Pending."""
    progress = {e.section for e in entries if e.kind == "in_progress"}
    listed = [h for h in settings.heading_order if h in progress]
    rest = sorted(h for h in progress if h not in listed and h != settings.needs_review_heading)
    review = [settings.needs_review_heading] if settings.needs_review_heading in progress else []
    others = sorted({e.section for e in entries if e.kind == "other"} - progress)
    order = [RESOLVED] + listed + rest + review + others + [REASSIGNED, REJECTED, PENDING]
    return list(dict.fromkeys(order))
