"""The report command end to end, with a fake Redmine (and a fake GitHub where needed)."""

import csv

import pytest

from fakes import ME, FakeRedmine, freeze_now, issue, journal, status, use_redmine
from work_status import cli, paths
from work_status.commands import report
from work_status.errors import ClipboardError, ConfigError, ExitCode, GitHubError, NetworkError
from work_status.github.prs import CheckedPR
from work_status.output import clipboard

PR = CheckedPR(84622, "https://github.com/intelligence-node-github/crawler/pull/84622", None)


@pytest.fixture
def redmine(monkeypatch):
    """One New ticket assigned to me (Pending), with a messy title."""
    return use_redmine(monkeypatch, FakeRedmine([issue(10, 1, ME, subject="new  ticket\t")]))


@pytest.fixture
def github(monkeypatch):
    """A fake PRs checked lookup that records whether it was called."""
    calls = []

    def checked_prs(repo, start, end):
        calls.append(repo)
        return [PR]
    monkeypatch.setattr(report, "checked_prs", checked_prs)
    return calls


def saved_report(isolated, name="21-December-2026.txt"):
    path = isolated["tmp"] / "reports" / name
    return path.read_text() if path.exists() else None


# ---- PRs only with --prs ----------------------------------------------------------------------

def test_github_is_not_called_without_prs(redmine, github, capsys):
    assert cli.run(["--date", "2026-12-21"]) == ExitCode.OK
    out, err = capsys.readouterr()
    assert github == [] and "PRs checked" not in out
    assert out == "21/12/2026\nHello sir,\nToday's work,\n\nPending:\n1. #10 - new ticket\n"
    assert "1 tickets checked, 1 reported." in err


def test_prs_adds_the_section(redmine, github, capsys):
    assert cli.run(["--date", "2026-12-21", "--prs"]) == ExitCode.OK
    out, err = capsys.readouterr()
    assert github == ["intelligence-node-github/crawler"]
    assert out.endswith("\nPRs checked:\n1. https://github.com/intelligence-node-github/crawler/pull/84622\n")
    assert "1 reported, 1 PRs." in err


def test_github_failure_still_prints_the_redmine_report(redmine, monkeypatch, capsys):
    def broken(*args):
        raise GitHubError("gh is not logged in")
    monkeypatch.setattr(report, "checked_prs", broken)
    assert cli.run(["--date", "2026-12-21", "--prs"]) == ExitCode.OK
    out, err = capsys.readouterr()
    assert out == "21/12/2026\nHello sir,\nToday's work,\n\nPending:\n1. #10 - new ticket\n"
    assert "PRs checked section left out: gh is not logged in" in err


# ---- save and clipboard -----------------------------------------------------------------------

def test_saved_only_with_save_and_copied_by_default(redmine, github, isolated, capsys):
    assert cli.run(["--date", "2026-12-21"]) == ExitCode.OK
    out, _ = capsys.readouterr()
    assert saved_report(isolated) is None and isolated["copied"] == [out]

    assert cli.run(["--date", "2026-12-21", "--prs", "--save"]) == ExitCode.OK
    out, err = capsys.readouterr()
    assert saved_report(isolated) == out and "PRs checked" in out       # redmine + PRs saved
    assert "saved: " in err and "copied to the clipboard" in err


def test_no_copy(redmine, isolated, capsys):
    assert cli.run(["--date", "2026-12-21", "--no-copy"]) == ExitCode.OK
    assert isolated["copied"] == []


def test_clipboard_failure_is_only_a_warning(redmine, isolated, capsys, monkeypatch):
    def broken(text):
        raise ClipboardError("clip.exe not found")
    monkeypatch.setattr(clipboard, "copy", broken)
    assert cli.run(["--date", "2026-12-21", "--save"]) == ExitCode.OK
    assert "not copied to the clipboard: clip.exe not found" in capsys.readouterr().err
    assert saved_report(isolated) is not None


def test_clipboard_sends_utf16le_with_windows_line_endings(isolated):
    sent = {}

    class Done:
        returncode = 0

    def run(cmd, input, capture_output, timeout):
        sent["data"] = input
        return Done()
    isolated["real_copy"]("a\nb – é\n", clip="clip.exe", run=run)
    assert sent["data"] == "a\r\nb – é\r\n".encode("utf-16-le")


# ---- incomplete reports -------------------------------------------------------------------------

def test_failed_ticket_makes_the_report_incomplete(monkeypatch, isolated, capsys):
    use_redmine(monkeypatch, FakeRedmine([issue(10, 1, ME)], fail={10: NetworkError("is the VPN connected?")}))
    assert cli.run(["--date", "2026-12-21", "--save", "--no-cache"]) == ExitCode.INCOMPLETE
    out, err = capsys.readouterr()
    assert out == "" and "INCOMPLETE" in err and "#10" in err           # nothing that looks complete
    assert saved_report(isolated) is None and isolated["copied"] == []

    assert cli.run(["--date", "2026-12-21", "--save", "--no-cache", "--allow-partial"]) == ExitCode.INCOMPLETE
    out, _ = capsys.readouterr()
    assert out.startswith("*** INCOMPLETE REPORT") and saved_report(isolated) == out


# ---- the window -----------------------------------------------------------------------------------

def test_future_date_is_refused(redmine):
    with pytest.raises(ConfigError, match="in the future"):
        cli.run(["--date", "2999-01-01"])


def test_full_scan_is_on_for_today_and_off_for_past_dates(redmine, capsys):
    full = lambda: any(set(f) == {"status_id", "updated_on"} for f in redmine.searches)
    for args, expected in ((["--no-copy"], True), (["--no-full-scan", "--no-copy"], False),
                           (["--date", "2026-12-21", "--no-copy"], False),
                           (["--date", "2026-12-21", "--full-scan", "--no-copy"], True)):
        redmine.searches.clear()
        assert cli.run(args) == ExitCode.OK and full() is expected, args
    assert "21/12 00:00:00 -> 22/12 00:00:00" in capsys.readouterr().err      # a past date is the whole day


def test_today_runs_until_now(monkeypatch, capsys):
    """A ticket resolved at 18:15 IST is in today's report when it is run at 18:34."""
    late_fix = issue(30, 3, ME, subject="late fix",
                     journals=[journal("2026-12-22T12:45:00Z", ME, status(2, 3))])     # 18:15 IST
    use_redmine(monkeypatch, FakeRedmine([late_fix]))
    freeze_now(monkeypatch, "2026-12-22T13:04:00Z")                                    # 18:34 IST

    assert cli.run(["--no-copy"]) == ExitCode.OK
    out, err = capsys.readouterr()
    assert "Resolved:\n1. #30 - late fix" in out and "22/12 00:00:00 -> 22/12 18:34:00" in err

    assert cli.run(["--day-end", "18:00", "--no-copy"]) == ExitCode.OK           # cut off at 18:00
    out, err = capsys.readouterr()
    assert "In Progress - needs review:\n1. #30" in out and "-> 22/12 18:00:00" in err


# ---- --time -------------------------------------------------------------------------------------------

def test_time_shows_each_step_and_records_the_run(redmine, github, capsys):
    assert cli.run(["--date", "2026-12-21", "--no-copy"]) == ExitCode.OK
    assert "time taken" not in capsys.readouterr().err and not paths.STATS_FILE.exists()

    assert cli.run(["--date", "2026-12-21", "--no-copy", "--time"]) == ExitCode.OK
    out, err = capsys.readouterr()
    assert "1. #10 - new ticket" in out
    for step in ("settings + Redmine login", "Redmine searches", "ticket histories",
                 "sorting into sections", "print, save, clipboard"):
        assert step in err
    assert "GitHub PRs" not in err                                       # not asked for
    rows = list(csv.DictReader(open(paths.STATS_FILE)))
    assert [r["label"] for r in rows] == ["work-status --time (past date)"]

    assert cli.run(["--date", "2026-12-21", "--no-copy", "--time", "--prs"]) == ExitCode.OK
    assert "GitHub PRs" in capsys.readouterr().err
    assert list(csv.DictReader(open(paths.STATS_FILE)))[-1]["label"] == "work-status --time (past date, with PRs)"


def test_benchmark_runs_are_not_recorded_twice(redmine, capsys, monkeypatch):
    monkeypatch.setenv("WORK_STATUS_NO_RECORD", "1")
    assert cli.run(["--date", "2026-12-21", "--no-copy", "--time"]) == ExitCode.OK
    assert "time taken:" in capsys.readouterr().err and not paths.STATS_FILE.exists()
