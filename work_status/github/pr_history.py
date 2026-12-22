"""One PR and its history, for --prs --explain."""

from dataclasses import dataclass

from ..errors import GitHubError
from ..rules.timeline import parse_time
from .gh import graphql
from .prs import PR_FIELDS

HISTORY_EVENTS = ("PULL_REQUEST_COMMIT", "REVIEW_REQUESTED_EVENT", "REVIEW_REQUEST_REMOVED_EVENT",
                  "PULL_REQUEST_REVIEW", "ISSUE_COMMENT", "READY_FOR_REVIEW_EVENT",
                  "MERGED_EVENT", "CLOSED_EVENT", "REOPENED_EVENT")

PR_QUERY = PR_FIELDS + """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      ...PrFields
      title
      state
      createdAt
      history: timelineItems(first: 250, itemTypes: [%s]) {
        totalCount
        nodes {
          __typename
          ... on PullRequestCommit { commit { committedDate messageHeadline author { name user { login } } } }
          ... on ReviewRequestedEvent { createdAt actor { login } requestedReviewer { ...Reviewer } }
          ... on ReviewRequestRemovedEvent { createdAt actor { login } requestedReviewer { ...Reviewer } }
          ... on PullRequestReview { createdAt author { login } state }
          ... on IssueComment { createdAt author { login } }
          ... on ReadyForReviewEvent { createdAt actor { login } }
          ... on MergedEvent { createdAt actor { login } }
          ... on ClosedEvent { createdAt actor { login } }
          ... on ReopenedEvent { createdAt actor { login } }
        }
      }
    }
  }
}

fragment Reviewer on RequestedReviewer {
  ... on User { login }
  ... on Team { name }
}
""" % ", ".join(HISTORY_EVENTS)


@dataclass(frozen=True)
class PrEvent:
    when: object       # UTC datetime
    who: str           # login (or name) of whoever did it
    what: str          # plain words, e.g. "requested a review from mihirkateinode"


def fetch_pr(repo, number, gh=None):
    """The PR node (with PrFields, so the PRs checked rule can be applied to it) and its history."""
    owner, _, name = repo.partition("/")
    data = graphql(PR_QUERY, gh, owner=owner, name=name, number=int(number))
    node = (data.get("repository") or {}).get("pullRequest")
    if not node:
        raise GitHubError(f"PR #{number} not found in {repo}")
    return node


def history(node, display=lambda login: login):
    """The PR's events, oldest first: opened, commits, review requests, reviews, comments, merge/close.
    `display` turns a login into the name to show (e.g. "you")."""
    author = (node.get("author") or {}).get("login") or "?"
    events = [PrEvent(parse_time(node["createdAt"]), display(author), "opened the PR")]
    for item in (node.get("history") or {}).get("nodes", []):
        event = _describe(item, display)
        if event:
            events.append(event)
    return sorted(events, key=lambda e: e.when)


# event type -> (field holding who did it, what it means)
EVENT_WORDS = {
    "ReviewRequestedEvent": ("actor", "requested a review from {reviewer}"),
    "ReviewRequestRemovedEvent": ("actor", "removed the review request for {reviewer}"),
    "PullRequestReview": ("author", "reviewed: {state}"),
    "IssueComment": ("author", "commented"),
    "ReadyForReviewEvent": ("actor", "marked it ready for review"),
    "MergedEvent": ("actor", "merged it"),
    "ClosedEvent": ("actor", "closed it"),
    "ReopenedEvent": ("actor", "reopened it"),
}


def _describe(item, display):
    kind = item.get("__typename")
    if kind == "PullRequestCommit":
        return _describe_commit(item.get("commit") or {}, display)
    if kind not in EVENT_WORDS or not item.get("createdAt"):
        return None
    who_field, words = EVENT_WORDS[kind]
    reviewer = item.get("requestedReviewer") or {}
    what = words.format(reviewer=display(reviewer["login"]) if reviewer.get("login") else reviewer.get("name") or "?",
                        state=(item.get("state") or "").lower().replace("_", " "))
    return PrEvent(parse_time(item["createdAt"]), display((item.get(who_field) or {}).get("login") or "?"), what)


def _describe_commit(commit, display):
    if not commit.get("committedDate"):
        return None
    author = commit.get("author") or {}
    login = (author.get("user") or {}).get("login")
    who = display(login) if login else author.get("name") or "?"
    return PrEvent(parse_time(commit["committedDate"]), who, f"commit: {commit.get('messageHeadline', '')}")
