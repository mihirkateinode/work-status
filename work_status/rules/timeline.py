"""Rebuild a ticket's history (status, assignee, crawling status) from its journals.

Redmine gives the current values and, per journal, the old and new value of each changed field.
Walking the journals backwards from the current values gives the state before and after every
journal, so the state at any moment (e.g. the end of the report day) can be read off.
"""

from dataclasses import dataclass, replace
from datetime import datetime


@dataclass(frozen=True)
class State:
    status: int | None
    assignee: int | None
    crawling: str


@dataclass(frozen=True)
class Change:
    when: datetime
    author_id: int | None
    before: State
    after: State


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _to_id(value):
    if value in (None, ""):
        return None
    return int(value)


def current_state(issue, crawling_field_id):
    crawling = ""
    for cf in issue.get("custom_fields", []):
        if cf.get("id") == crawling_field_id:
            crawling = cf.get("value") or ""
    return State(
        status=issue["status"]["id"],
        assignee=(issue.get("assigned_to") or {}).get("id"),
        crawling=crawling,
    )


def _undo(state, journal, crawling_field_id):
    """The state just before this journal, given the state just after it."""
    for detail in journal.get("details", []):
        prop, name, old = detail.get("property"), detail.get("name"), detail.get("old_value")
        if prop == "attr" and name == "status_id":
            state = replace(state, status=_to_id(old))
        elif prop == "attr" and name == "assigned_to_id":
            state = replace(state, assignee=_to_id(old))
        elif prop == "cf" and str(name) == str(crawling_field_id):
            state = replace(state, crawling=old or "")
    return state


def build_changes(issue, crawling_field_id):
    """One Change per journal, oldest first."""
    journals = sorted(issue.get("journals", []), key=lambda j: (j["created_on"], j["id"]))
    state = current_state(issue, crawling_field_id)
    changes = []
    for journal in reversed(journals):
        before = _undo(state, journal, crawling_field_id)
        changes.append(Change(
            when=parse_time(journal["created_on"]),
            author_id=(journal.get("user") or {}).get("id"),
            before=before,
            after=state,
        ))
        state = before
    changes.reverse()
    return changes


def state_at(issue, changes, moment, crawling_field_id):
    """State of the ticket at `moment` (journals created at or after it have not happened yet)."""
    if parse_time(issue["created_on"]) >= moment:
        return None  # the ticket did not exist yet
    state = current_state(issue, crawling_field_id)
    for change in reversed(changes):
        if change.when < moment:
            break
        state = change.before
    return state
