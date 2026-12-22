"""Test doubles: fake Redmine issues (same JSON shape as /issues/:id.json?include=journals),
a fake Redmine client, and helpers to plug them into the commands."""

import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from work_status.settings import Settings
from work_status.window import day_bounds

ME, ASHISH, BOT = 573, 130, 431
NEW, IN_PROGRESS, RESOLVED, CLOSED, REJECTED, ON_HOLD, STARTED = 1, 2, 3, 5, 6, 13, 12
IST = ZoneInfo("Asia/Kolkata")
STATUS_NAMES = {1: "New", 2: "In Progress", 3: "Resolved", 5: "Closed", 6: "Rejected",
                12: "Started Work", 13: "On Hold", 99: "Mystery"}

# report day 21/12/2026 in IST = 2026-12-20T18:30Z .. 2026-12-21T18:30Z
DAY = date(2026, 12, 21)
WINDOW = day_bounds(DAY, IST)


def settings():
    s = Settings()
    s.other = [ON_HOLD]
    s.crawling_headings = {
        "unknown": "In Progress - needs review",
        "changes live and monitoring it": "Changes live and monitoring it",
        "response issue fixed and monitoring it": "Response issue fixed and monitoring it",
    }
    s.heading_order = ["Changes live and monitoring it", "Response issue fixed and monitoring it",
                       "Response issue and escalated"]
    return s


def status(old, new):
    return {"property": "attr", "name": "status_id", "old_value": str(old), "new_value": str(new)}


def assign(old, new):
    return {"property": "attr", "name": "assigned_to_id",
            "old_value": None if old is None else str(old), "new_value": None if new is None else str(new)}


def crawling(old, new):
    return {"property": "cf", "name": "61", "old_value": old, "new_value": new}


def journal(when, author, *details, jid=None):
    journal.counter = getattr(journal, "counter", 0) + 1
    return {"id": jid or journal.counter, "user": {"id": author, "name": "x"}, "created_on": when,
            "notes": "", "details": list(details)}


def issue(issue_id, status_id, assignee, journals=(), crawling_value="Unknown",
          created="2026-12-01T00:00:00Z", subject=None, updated_on=None):
    data = {
        "id": issue_id,
        "updated_on": updated_on or max([created] + [j["created_on"] for j in journals]),
        "subject": subject or f"Subject {issue_id}",
        "status": {"id": status_id, "name": STATUS_NAMES.get(status_id, "?")},
        "created_on": created,
        "custom_fields": [{"id": 61, "name": "Crawling status", "value": crawling_value}],
        "journals": list(journals),
    }
    if assignee is not None:
        data["assigned_to"] = {"id": assignee, "name": "x"}
    return data


# ---- fake Redmine client --------------------------------------------------------------------

class FakeRedmine:
    """Serves `issues` for every search and download; records searches and downloads.
    `fail` maps issue id -> exception raised when that ticket is downloaded."""

    def __init__(self, issues=(), statuses=None, fail=None, search=None):
        self.data = {i["id"]: i for i in issues}
        self.status_names = statuses or dict(STATUS_NAMES)
        self.fail = fail or {}
        self.search = search            # optional filter(filters, issue) -> bool
        self.searches, self.downloads = [], []

    def current_user(self):
        return {"id": ME, "firstname": "Mihir", "lastname": "Kate"}

    def statuses(self):
        return self.status_names

    def issues(self, **filters):
        self.searches.append(filters)
        wanted = {int(i) for i in filters["issue_id"].split(",")} if "issue_id" in filters else None
        return [json.loads(json.dumps(i)) for i in self.data.values()
                if (wanted is None or i["id"] in wanted) and (self.search is None or self.search(filters, i))]

    def issue_with_journals(self, issue_id):
        self.downloads.append(issue_id)
        if issue_id in self.fail:
            raise self.fail[issue_id]
        return json.loads(json.dumps(self.data[issue_id]))      # a fresh copy, like a real download

    def user_name(self, user_id):
        return {ASHISH: "Ashish Ghadge"}.get(user_id, f"user #{user_id}")


def use_redmine(monkeypatch, fake):
    """Make the commands talk to `fake` instead of Redmine."""
    from work_status.commands import common
    monkeypatch.setattr(common, "Redmine", lambda *args, **kwargs: fake)
    monkeypatch.setattr(common, "load_credentials", lambda *a, **k: ("https://redmine.example", "key"))
    return fake


def freeze_now(monkeypatch, iso):
    """Pretend the current moment is `iso` (UTC)."""
    from work_status import window
    moment = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    monkeypatch.setattr(window, "now_utc", lambda: moment)
    return moment
