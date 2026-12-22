"""--with-comments: my last public comment of the day under each ticket."""

from fakes import ASHISH, ME, WINDOW, FakeRedmine, issue, journal, status, use_redmine
from work_status import cli
from work_status.rules.comments import my_last_comment, one_line

IN_DAY, LATER, BEFORE = "2026-12-21T06:00:00Z", "2026-12-21T09:00:00Z", "2026-12-19T10:00:00Z"


def commented(*notes):
    """A journal per (when, author, text, private)."""
    journals = []
    for when, author, text, private in notes:
        j = journal(when, author)
        j["notes"], j["private_notes"] = text, private
        journals.append(j)
    return issue(1, 2, ME, journals)


def test_my_last_public_comment_in_the_window():
    data = commented((BEFORE, ME, "old comment", False),
                     (IN_DAY, ME, "fixed the\nparser,   deployed", False),
                     (LATER, ASHISH, "thanks", False),
                     (LATER, ME, "internal: check logs", True))
    assert my_last_comment(data, ME, *WINDOW) == "fixed the parser, deployed"


def test_no_comment_that_day():
    assert my_last_comment(commented((BEFORE, ME, "old", False)), ME, *WINDOW) is None
    assert my_last_comment(commented((IN_DAY, ME, "", False)), ME, *WINDOW) is None


def test_long_comment_is_cut():
    assert one_line("a " * 300, limit=20) == "a a a a a a a a a a…"


def test_report_with_comments(monkeypatch, capsys):
    data = commented((IN_DAY, ME, "changes live, monitoring", False))
    data["journals"].append(journal(IN_DAY, ME, status(2, 3)))
    data["status"] = {"id": 3}
    use_redmine(monkeypatch, FakeRedmine([data]))

    assert cli.run(["--date", "2026-12-21", "--no-copy"]) == 0
    assert "Comment:" not in capsys.readouterr().out                 # only when asked

    assert cli.run(["--date", "2026-12-21", "--no-copy", "--withcomments"]) == 0
    assert "Resolved:\n1. #1 - Subject 1\nComment: changes live, monitoring\n" in capsys.readouterr().out
