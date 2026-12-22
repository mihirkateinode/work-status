"""Journal cache: unchanged tickets come from the saved copy, anything else is downloaded again."""

import json
import os
import time

import pytest
from datetime import datetime, timedelta, timezone

import fakes as helpers
from fakes import FakeRedmine, use_redmine
from work_status import cli
from work_status.redmine.cache import JournalCache
from work_status.redmine.histories import load_histories

@pytest.fixture
def folder(tmp_path):
    return tmp_path / "journals"


NOW = datetime(2026, 12, 22, 13, 0, tzinfo=timezone.utc)


class Client:
    """Fake Redmine: serves issue histories and counts downloads."""

    def __init__(self, issues):
        self.issues = {i["id"]: i for i in issues}
        self.downloads = []

    def issue_with_journals(self, issue_id):
        self.downloads.append(issue_id)
        return json.loads(json.dumps(self.issues[issue_id]))   # a fresh copy, like a real download


def tickets():
    return [helpers.issue(n, helpers.IN_PROGRESS, helpers.ME, updated_on="2026-12-22T10:00:00Z")
            for n in (1, 2, 3)]


def search_results(client):
    """What find_candidates returns: list entries with each ticket's current updated_on."""
    return {i: {"id": i, "updated_on": issue["updated_on"]} for i, issue in client.issues.items()}


def load(client, cache, now=NOW):
    h = load_histories(client, search_results(client), 2, cache, now=lambda: now)
    return h.issues, h.failures, h.downloaded, h.from_cache


def test_second_run_with_nothing_changed_downloads_nothing(folder):
    client, cache = Client(tickets()), JournalCache(folder)
    first, failures, downloaded, from_cache = load(client, cache)
    assert (downloaded, from_cache, failures) == (3, 0, {})
    client.downloads.clear()
    second, failures, downloaded, from_cache = load(client, cache)
    assert (downloaded, from_cache) == (0, 3) and client.downloads == []
    assert second == first


def test_only_the_changed_ticket_is_downloaded_again(folder):
    client, cache = Client(tickets()), JournalCache(folder)
    load(client, cache)
    client.downloads.clear()
    # ticket 2 resolved at 18:35 IST: Redmine changes its updated_on
    client.issues[2]["status"] = {"id": helpers.RESOLVED, "name": "Resolved"}
    client.issues[2]["updated_on"] = "2026-12-22T13:05:00Z"
    issues, _, downloaded, from_cache = load(client, cache, now=NOW + timedelta(minutes=10))
    assert client.downloads == [2] and (downloaded, from_cache) == (1, 2)
    assert issues[2]["status"]["id"] == helpers.RESOLVED


def test_copy_taken_within_a_minute_of_a_change_is_not_trusted(folder):
    client, cache = Client(tickets()), JournalCache(folder)
    load(client, cache, now=datetime(2026, 12, 22, 10, 0, 30, tzinfo=timezone.utc))  # 30 s after updated_on
    client.downloads.clear()
    load(client, cache)
    assert sorted(client.downloads) == [1, 2, 3]      # downloaded again; now settled
    client.downloads.clear()
    load(client, cache)
    assert client.downloads == []


def test_damaged_copy_is_downloaded_again_with_a_warning(folder):
    client, cache = Client(tickets()), JournalCache(folder)
    first = load(client, cache)[0]
    (folder / "2.json").write_text('{"updated_on": "2026-12-22T10:00:00Z", "issue": {"id": 2, ')
    (folder / "3.json").write_text(json.dumps({"updated_on": "2026-12-22T10:00:00Z",
                                                 "fetched_at": NOW.isoformat(), "issue": {"id": 99}}))
    client.downloads.clear()
    cache.problems.clear()
    issues, _, downloaded, _ = load(client, cache)
    assert sorted(client.downloads) == [2, 3] and issues == first
    assert len(cache.problems) == 2 and "#2" in cache.problems[0]


def test_failed_download_is_never_covered_by_an_old_copy(folder):
    client, cache = Client(tickets()), JournalCache(folder)
    load(client, cache)
    client.issues[1]["updated_on"] = "2026-12-22T12:00:00Z"
    from work_status.errors import RedmineError

    def broken(issue_id):
        raise RedmineError("HTTP 502")
    client.issue_with_journals = broken
    issues, failures, _, _ = load(client, cache)
    assert list(failures) == [1] and 1 not in issues


def test_old_copies_are_pruned(folder):
    client, cache = Client(tickets()), JournalCache(folder, max_age_days=14)
    load(client, cache)
    old = time.time() - 15 * 86400
    os.utime(folder / "1.json", (old, old))
    (folder / ".2-leftover.tmp").write_text("x")
    os.utime(folder / ".2-leftover.tmp", (old, old))
    assert cache.prune() == 2
    assert sorted(p.name for p in folder.iterdir()) == ["2.json", "3.json"]


def test_report_is_the_same_with_and_without_the_cache(monkeypatch, capsys):
    resolved = helpers.issue(30, helpers.RESOLVED, helpers.ME, subject="fixed",
                             journals=[helpers.journal("2026-12-22T09:00:00Z", helpers.ME, helpers.status(2, 3))])
    progress = helpers.issue(31, helpers.IN_PROGRESS, helpers.ME, subject="working",
                             updated_on="2026-12-22T08:00:00Z")
    fake = use_redmine(monkeypatch, FakeRedmine([resolved, progress]))
    args = ["--date", "2026-12-22", "--day-end", "18:00", "--no-copy", "--time"]

    assert cli.run(args + ["--no-cache"]) == 0
    plain = capsys.readouterr()
    assert "2 downloaded, 0 from cache (cache off)" in plain.err
    assert cli.run(args) == 0                                    # fills the cache
    capsys.readouterr()
    fake.downloads.clear()
    assert cli.run(args) == 0                                    # served from the cache
    cached = capsys.readouterr()
    assert fake.downloads == [] and "0 downloaded, 2 from cache" in cached.err
    assert cached.out == plain.out and "1. #30 - fixed" in plain.out
