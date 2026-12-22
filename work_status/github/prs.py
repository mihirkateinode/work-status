"""PRs checked: PRs by others where my review was requested and that I merged or closed in the window.

Only with --prs. PRs I closed without a review request, and my own PRs, are not listed.
"""

from dataclasses import dataclass

from ..errors import GitHubError
from ..rules.timeline import parse_time
from .gh import current_login, find_gh, graphql

# The fields the rule needs; shared by the search below and the single-PR query in pr_history.py.
PR_FIELDS = """
fragment PrFields on PullRequest {
  number
  url
  author { login }
  reviewRequests(first: 50) { nodes { requestedReviewer { ... on User { login } } } }
  requested: timelineItems(first: 100, itemTypes: [REVIEW_REQUESTED_EVENT]) {
    nodes { ... on ReviewRequestedEvent { requestedReviewer { ... on User { login } } } }
  }
  actions: timelineItems(last: 50, itemTypes: [MERGED_EVENT, CLOSED_EVENT]) {
    nodes {
      __typename
      ... on MergedEvent { actor { login } createdAt }
      ... on ClosedEvent { actor { login } createdAt }
    }
  }
}
"""

SEARCH_QUERY = PR_FIELDS + """
query($q: String!, $cursor: String) {
  search(query: $q, type: ISSUE, first: 50, after: $cursor) {
    pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest { ...PrFields } }
  }
}
"""

SEARCHES = ("user-review-requested:@me", "involves:@me")


@dataclass
class CheckedPR:
    number: int
    url: str
    when: object        # when I merged or closed it (UTC)


def checked_prs(repo, start, end, gh=None):
    """The PRs checked in [start, end), oldest action first."""
    gh = gh or find_gh()
    login = current_login(gh)
    since = start.date().isoformat()     # UTC date of the window start: a lower bound, filtered exactly later
    nodes = []
    for qualifier in SEARCHES:
        nodes += _search(f"repo:{repo} is:pr {qualifier} updated:>={since}", gh)
    return select_prs(nodes, login, start, end)


def _search(query, gh):
    nodes, cursor = [], None
    while True:
        data = graphql(SEARCH_QUERY, gh, q=query, cursor=cursor)
        try:
            search = data["search"]
            nodes += search["nodes"]
            if not search["pageInfo"]["hasNextPage"]:
                return nodes
            cursor = search["pageInfo"]["endCursor"]
        except (KeyError, TypeError):
            raise GitHubError("unexpected answer from the GitHub API")


def select_prs(nodes, login, start, end):
    """The rule, applied to PR nodes (search hits that are not PRs are skipped, duplicates merged)."""
    found = {}
    for node in nodes:
        if not node or "number" not in node:
            continue
        action = my_action_in_window(node, login, start, end)
        if not authored_by(node, login) and review_requested_from(node, login) and action:
            kept = found.get(node["number"])
            if kept is None or action[1] < kept.when:
                found[node["number"]] = CheckedPR(node["number"], node["url"], action[1])
    return sorted(found.values(), key=lambda pr: (pr.when, pr.number))


def authored_by(node, login):
    return (node.get("author") or {}).get("login") == login


def review_requested_from(node, login):
    """Requested now (reviewRequests) or at some point (a ReviewRequestedEvent in the timeline)."""
    requests = (node.get("reviewRequests") or {}).get("nodes", []) + (node.get("requested") or {}).get("nodes", [])
    return any(((r or {}).get("requestedReviewer") or {}).get("login") == login for r in requests)


def my_action_in_window(node, login, start, end):
    """("merged" | "closed", when) for the first merge/close by me in [start, end), else None."""
    for event in (node.get("actions") or {}).get("nodes", []):
        actor = (event.get("actor") or {}).get("login")
        when = parse_time(event["createdAt"]) if event.get("createdAt") else None
        if actor == login and when and start <= when < end:
            return ("merged" if event.get("__typename") == "MergedEvent" else "closed"), when
    return None
