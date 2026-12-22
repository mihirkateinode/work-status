"""Read-only Redmine REST client: GET requests only.

The API key travels in the X-Redmine-API-Key header (never in a URL) and is never logged.
Timeouts, connection errors, 429 and 5xx answers are retried with backoff; 401 is an AuthError.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from ..errors import AuthError, NetworkError, RedmineError


class Redmine:
    PAGE_SIZE = 100

    def __init__(self, url, api_key, timeout=30, retries=3, backoff=1.0, session_factory=requests.Session,
                 page_workers=1):
        self.url = url.rstrip("/")
        self.page_workers = page_workers     # pages of one list fetched at the same time
        self._api_key = api_key
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self._session_factory = session_factory
        self._local = threading.local()
        self._user_names = {}

    def _session(self):
        # one session per thread: requests.Session is not guaranteed to be thread safe
        if not hasattr(self._local, "session"):
            session = self._session_factory()
            session.headers["X-Redmine-API-Key"] = self._api_key
            self._local.session = session
        return self._local.session

    def get(self, path, params=None):
        url = f"{self.url}{path}"
        last_error = None
        for attempt in range(self.retries):
            if attempt:
                time.sleep(self.backoff * 2 ** (attempt - 1))
            try:
                response = self._session().get(url, params=params, timeout=self.timeout)
            except requests.Timeout:
                last_error = NetworkError(f"Redmine timed out after {self.timeout}s: {path}")
                continue
            except requests.ConnectionError:
                last_error = NetworkError(f"cannot reach {self.url} (is the VPN connected?): {path}")
                continue
            if response.status_code == 401:
                raise AuthError("Redmine rejected the API key (HTTP 401): check REDMINE_API_KEY")
            if response.status_code == 429 or response.status_code >= 500:
                last_error = RedmineError(f"Redmine answered HTTP {response.status_code}: {path}")
                continue
            if response.status_code != 200:
                raise RedmineError(f"Redmine answered HTTP {response.status_code}: {path}")
            try:
                return response.json()
            except ValueError:
                raise RedmineError(f"Redmine sent a non-JSON answer (login page or proxy?): {path}")
        raise last_error

    def get_all(self, path, params, key):
        """Every item of a paginated list endpoint.

        The first page gives total_count; the other pages are then fetched `page_workers` at a
        time (Redmine answers each page in several seconds, so this is most of a search's time).
        The page size is what Redmine actually returned, in case the server caps `limit`."""
        first = self.get(path, {**params, "limit": self.PAGE_SIZE, "offset": 0})
        items = list(first.get(key, []))
        total, page_size = first.get("total_count", len(items)), len(items)
        if not page_size or page_size >= total:
            return items
        offsets = range(page_size, total, page_size)

        def page(offset):
            return self.get(path, {**params, "limit": page_size, "offset": offset}).get(key, [])

        with ThreadPoolExecutor(max_workers=max(1, self.page_workers)) as pool:
            for batch in pool.map(page, offsets):        # results come back in offset order
                items.extend(batch)
        return items

    def current_user(self):
        return self.get("/users/current.json")["user"]

    def statuses(self):
        return {s["id"]: s["name"] for s in self.get("/issue_statuses.json")["issue_statuses"]}

    def issues(self, **filters):
        return self.get_all("/issues.json", filters, "issues")

    def issue_with_journals(self, issue_id):
        return self.get(f"/issues/{issue_id}.json", {"include": "journals"})["issue"]

    def user_name(self, user_id):
        if user_id not in self._user_names:
            try:
                user = self.get(f"/users/{user_id}.json")["user"]
                self._user_names[user_id] = f"{user['firstname']} {user['lastname']}".strip()
            except (RedmineError, KeyError):
                self._user_names[user_id] = f"user #{user_id}"
        return self._user_names[user_id]
