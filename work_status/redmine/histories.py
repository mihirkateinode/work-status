"""Load each candidate ticket's history (issue + journals): from the cache when it has not
changed, else downloaded (several at a time)."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from ..console import warn
from ..errors import AuthError, RedmineError
from ..progress import NoProgress
from ..window import now_utc


@dataclass
class Histories:
    issues: dict = field(default_factory=dict)        # id -> issue with journals
    failures: dict = field(default_factory=dict)      # id -> error, for tickets that could not be loaded
    downloaded: int = 0
    from_cache: int = 0

    @property
    def complete(self):
        return not self.failures


def load_histories(client, candidates, workers, cache=None, now=now_utc, progress=None):
    """`candidates` is {id: search result with updated_on}. A failed download is recorded in
    `failures` and never replaced by an old cached copy. A refused API key stops everything.
    `progress` (a progress.Step) counts tickets as they are loaded."""
    progress = progress or NoProgress()
    progress.set_total(len(candidates))
    result = Histories()
    to_download = []
    for issue_id in sorted(candidates):
        saved = cache.get(issue_id, candidates[issue_id].get("updated_on")) if cache else None
        if saved is None:
            to_download.append(issue_id)
        else:
            result.issues[issue_id] = saved
    result.from_cache = len(candidates) - len(to_download)
    result.downloaded = len(to_download)
    progress.advance(result.from_cache)

    def download(issue_id):
        fetched_at = now()
        try:
            issue = client.issue_with_journals(issue_id)
        except AuthError:
            raise
        except RedmineError as e:
            return issue_id, None, e
        finally:
            progress.advance()
        if cache:
            _save_copy(cache, issue, fetched_at)
        return issue_id, issue, None

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for issue_id, issue, error in pool.map(download, to_download):
            if error is None:
                result.issues[issue_id] = issue
            else:
                result.failures[issue_id] = error
    return result


def _save_copy(cache, issue, fetched_at):
    try:
        cache.put(issue, fetched_at)
    except (OSError, KeyError, TypeError) as e:          # a cache problem must never fail the report
        warn(f"could not save a copy of #{issue.get('id')}: {e}")
