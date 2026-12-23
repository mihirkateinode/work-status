"""work-status TICKET --explain."""

import fakes
from fakes import ASHISH, IN_PROGRESS, ME, RESOLVED, FakeRedmine, issue, journal, status, use_redmine
from work_status import cli
from work_status.commands import explain_ticket
from work_status.commands.common import RedmineSession
from work_status.window import ReportWindow, day_bounds


def window(day_end="24:00"):
    start, end = day_bounds(fakes.DAY, fakes.IST, day_end)
    return ReportWindow(fakes.DAY, start, end, fakes.IST, is_today=False)


def reopened_ticket():
    """Like #1161968 on 21/12: resolved 16:38 IST, reopened by Ashish 18:23 IST."""
    return issue(1161968, IN_PROGRESS, ME, subject="product_unspsc \t tag missing", journals=[
        journal("2026-12-21T11:08:00Z", ME, status(IN_PROGRESS, RESOLVED)),
        journal("2026-12-21T12:53:00Z", ASHISH, status(RESOLVED, IN_PROGRESS)),
    ])


def explain(data, day_end="24:00", found=True):
    session = RedmineSession(FakeRedmine(), ME, fakes.STATUS_NAMES)
    return explain_ticket.explain(data, session, window(day_end), fakes.settings(), found)


def test_reopened_ticket_is_in_progress_for_the_whole_day():
    text = explain(reopened_ticket())
    assert text.startswith("#1161968 product_unspsc tag missing\nwindow 21/12 00:00:00 -> 22/12 00:00:00 Asia/Kolkata")
    assert "► 21/12 16:38:00  you" in text and "status In Progress -> Resolved" in text
    assert "► 21/12 18:23:00  Ashish Ghadge" in text
    assert "✘ rule 1 Resolved     moved to Resolved at 16:38:00 21/12, but moved on to In Progress at 18:23:00 21/12" in text
    assert "✔ rule 3 In Progress" in text
    assert text.rstrip().endswith("result: under 'In Progress - needs review'")


def test_with_an_18_00_window_the_reopen_is_after_it():
    text = explain(reopened_ticket(), day_end="18:00")
    assert "(after the window)" in text and text.rstrip().endswith("result: under 'Resolved'")


def test_says_when_the_searches_miss_the_ticket():
    text = explain(issue(5, 1, ME), found=False)
    assert "found by the report's searches: NO" in text
    assert "would be under 'Pending', but the searches do not find it" in text


def test_command_searches_only_the_asked_tickets(monkeypatch, capsys):
    fake = use_redmine(monkeypatch, FakeRedmine([reopened_ticket(), issue(7, 1, ME)]))
    assert cli.run(["1161968", "--explain", "--date", "2026-12-21"]) == 0
    assert all(s.get("issue_id") == "1161968" for s in fake.searches)        # quick: limited to the ticket
    assert fake.downloads == [1161968]
    assert "found by the report's searches: yes" in capsys.readouterr().out
