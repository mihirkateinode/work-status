"""PRs checked: the rule, and --prs --explain for one PR."""

from datetime import datetime, timezone

from fakes import IST, WINDOW
from work_status.commands import explain_pr
from work_status.github.pr_history import history
from work_status.github.prs import select_prs
from work_status.window import ReportWindow


# ---- PRs checked ----------------------------------------------------------------------------

def pr(number, author, requested, actions):
    return {
        "number": number, "url": f"https://x/pull/{number}", "author": {"login": author},
        "reviewRequests": {"nodes": [{"requestedReviewer": {"login": r}} for r in requested]},
        "requested": {"nodes": []},
        "actions": {"nodes": [{"__typename": t, "actor": {"login": a}, "createdAt": w} for t, a, w in actions]},
    }


def test_pr_rule_requested_and_merged_or_closed_by_me_on_the_day():
    in_day, other_day = "2026-12-21T07:17:07Z", "2026-12-22T07:00:00Z"
    nodes = [
        pr(1, "slavcho", ["me"], [("MergedEvent", "me", in_day), ("ClosedEvent", "me", in_day)]),  # merged
        pr(2, "slavcho", ["me"], [("ClosedEvent", "me", "2026-12-21T10:50:19Z")]),                # closed
        pr(3, "aghadge", ["me"], [("MergedEvent", "aghadge", in_day)]),        # merged by someone else
        pr(4, "slavcho", [], [("MergedEvent", "me", in_day)]),                 # review not requested
        pr(5, "slavcho", ["me"], [("MergedEvent", "me", other_day)]),          # another day
        pr(6, "me", ["me"], [("MergedEvent", "me", in_day)]),                  # my own PR
        {},                                                                    # non-PR search hit
    ]
    nodes.append(nodes[0])                                                     # found by both searches
    found = select_prs(nodes, "me", *WINDOW)
    assert [p.number for p in found] == [1, 2]


def test_pr_review_request_seen_in_timeline_counts():
    node = pr(7, "slavcho", [], [("ClosedEvent", "me", "2026-12-21T07:00:00Z")])
    node["requested"] = {"nodes": [{"requestedReviewer": {"login": "me"}}]}
    assert [p.number for p in select_prs([node], "me", *WINDOW)] == [7]


def test_pr_ist_boundary():
    node = pr(8, "slavcho", ["me"], [("MergedEvent", "me", "2026-12-21T18:30:00Z")])  # 00:00 IST 22/12
    assert select_prs([node], "me", *WINDOW) == []
    assert WINDOW[1] == datetime(2026, 12, 21, 18, 30, tzinfo=timezone.utc)


# ---- --prs --explain ------------------------------------------------------------------------

def window_21_12():
    start, end = WINDOW
    return ReportWindow(datetime(2026, 12, 21).date(), start, end, IST, is_today=False)


def pr_with_history(merged_by="me", requested=True):
    """Like a fetch_pr() answer: PrFields plus title/state/createdAt and the history items."""
    node = pr(84622, "slavcho", ["me"] if requested else [], [("MergedEvent", merged_by, "2026-12-21T07:17:07Z")])
    node.update(title="Fix dior_id parser", state="MERGED", createdAt="2026-12-20T09:00:00Z")
    node["history"] = {"totalCount": 4, "nodes": [
        {"__typename": "PullRequestCommit", "commit": {"committedDate": "2026-12-20T08:55:00Z",
                                                        "messageHeadline": "fix parser", "author": {"user": {"login": "slavcho"}}}},
        {"__typename": "ReviewRequestedEvent", "createdAt": "2026-12-20T09:01:00Z", "actor": {"login": "slavcho"},
         "requestedReviewer": {"login": "me"}} if requested else
        {"__typename": "IssueComment", "createdAt": "2026-12-20T09:01:00Z", "author": {"login": "slavcho"}},
        {"__typename": "PullRequestReview", "createdAt": "2026-12-21T07:10:00Z", "author": {"login": "me"},
         "state": "APPROVED"},
        {"__typename": "MergedEvent", "createdAt": "2026-12-21T07:17:07Z", "actor": {"login": merged_by}},
    ]}
    return node


def test_pr_history_is_in_time_order_in_plain_words():
    events = history(pr_with_history())
    assert [(e.who, e.what) for e in events] == [
        ("slavcho", "commit: fix parser"),
        ("slavcho", "opened the PR"),
        ("slavcho", "requested a review from me"),
        ("me", "reviewed: approved"),
        ("me", "merged it"),
    ]


def test_explain_pr_in_prs_checked():
    text = explain_pr.explain(pr_with_history(), "me", window_21_12())
    assert text.startswith("PR #84622 Fix dior_id parser\nhttps://x/pull/84622\nauthor slavcho, state merged")
    assert "► 21/12 12:47:07  you                  merged it" in text            # 07:17 UTC = 12:47:07 IST
    assert "  20/12 14:31:00  slavcho              requested a review from you  (before the window)" in text
    assert "► 21/12 12:40:00  you                  reviewed: approved" in text
    assert "✔ someone else's PR    opened by someone else" in text
    assert "✔ review asked of you  your review was requested" in text
    assert "✔ you merged/closed    you merged it at 21/12 12:47:07" in text
    assert text.rstrip().endswith("result: in 'PRs checked'")


def test_explain_pr_merged_by_someone_else():
    text = explain_pr.explain(pr_with_history(merged_by="aghadge"), "me", window_21_12())
    assert "✘ you merged/closed    merged by aghadge at 21/12 12:47:07, not by you inside the window" in text
    assert text.rstrip().endswith("result: not in 'PRs checked'")


def test_explain_pr_without_review_request():
    text = explain_pr.explain(pr_with_history(requested=False), "me", window_21_12())
    assert "✘ review asked of you  your review was never requested" in text
    assert text.rstrip().endswith("result: not in 'PRs checked'")
