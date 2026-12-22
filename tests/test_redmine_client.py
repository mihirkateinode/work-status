"""The read-only Redmine client: pagination, the key header, errors and retries."""

import pytest
import requests

from work_status.errors import AuthError, NetworkError, RedmineError
from work_status.redmine.client import Redmine


class FakeResponse:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    """Plays back a list of responses (or exceptions); records the requests."""

    def __init__(self, script):
        self.script = list(script)
        self.headers = {}
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {}), timeout))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def client(script):
    session = FakeSession(script)
    return Redmine("https://redmine.example", "secret-key", backoff=0, session_factory=lambda: session), session


def test_pagination_reads_every_page():
    pages = [FakeResponse(200, {"issues": [{"id": i} for i in range(100)], "total_count": 230}),
             FakeResponse(200, {"issues": [{"id": i} for i in range(100, 200)], "total_count": 230}),
             FakeResponse(200, {"issues": [{"id": i} for i in range(200, 230)], "total_count": 230})]
    c, session = client(pages)
    assert len(c.issues(status_id="*")) == 230
    assert [call[1]["offset"] for call in session.calls] == [0, 100, 200]
    assert all(call[2] == 30 for call in session.calls)  # a timeout on every request


def test_api_key_is_sent_as_header_not_in_the_url():
    c, session = client([FakeResponse(200, {"user": {"id": 573}})])
    c.current_user()
    assert session.headers["X-Redmine-API-Key"] == "secret-key"
    assert "secret-key" not in session.calls[0][0] and "secret-key" not in str(session.calls[0][1])


def test_bad_api_key():
    c, _ = client([FakeResponse(401)])
    with pytest.raises(AuthError) as e:
        c.current_user()
    assert "secret-key" not in str(e.value)


def test_network_down_retries_then_explains():
    c, session = client([requests.ConnectionError("x")] * 3)
    with pytest.raises(NetworkError, match="VPN"):
        c.current_user()
    assert len(session.calls) == 3


def test_timeout_then_success():
    c, _ = client([requests.Timeout("slow"), FakeResponse(200, {"user": {"id": 1}})])
    assert c.current_user()["id"] == 1


def test_server_error_is_retried_and_reported():
    c, _ = client([FakeResponse(502)] * 3)
    with pytest.raises(RedmineError, match="HTTP 502"):
        c.current_user()


def test_html_login_page_is_an_error():
    c, _ = client([FakeResponse(200, None)])
    with pytest.raises(RedmineError, match="non-JSON"):
        c.current_user()


def test_unknown_user_name_falls_back_to_id():
    c, _ = client([FakeResponse(404)])
    assert c.user_name(42) == "user #42"


class PagedSession:
    """Answers /issues.json by offset (any order, any thread), like Redmine; records the offsets."""

    def __init__(self, total, page_size=100):
        self.total, self.page_size = total, page_size
        self.headers, self.offsets = {}, []

    def get(self, url, params=None, timeout=None):
        offset = params["offset"]
        self.offsets.append(offset)
        size = min(params["limit"], self.page_size)              # a server may cap the page size
        ids = range(offset, min(offset + size, self.total))
        return FakeResponse(200, {"issues": [{"id": i} for i in ids], "total_count": self.total})


def test_pages_are_fetched_in_parallel_and_kept_in_order():
    session = PagedSession(352)
    c = Redmine("https://r", "k", session_factory=lambda: session, page_workers=4)
    assert [i["id"] for i in c.issues(status_id="*")] == list(range(352))
    assert sorted(session.offsets) == [0, 100, 200, 300]


def test_server_capping_the_page_size_is_followed():
    session = PagedSession(60, page_size=25)                      # asks for 100, gets 25
    c = Redmine("https://r", "k", session_factory=lambda: session, page_workers=3)
    assert [i["id"] for i in c.issues()] == list(range(60))
    assert sorted(session.offsets) == [0, 25, 50]
