"""work-status PR --prs --explain: a PR's history, and whether it is in "PRs checked" and why.

The verdict comes from the same select_prs() the report uses, so it cannot disagree with it.
"""

from .. import console, progress
from ..errors import ExitCode
from ..github import prs
from ..github.gh import current_login, find_gh
from ..github.pr_history import fetch_pr, history
from ..rules.timeline import parse_time
from ..window import build_window
from .common import timeline_line


def run(args, settings, numbers):
    window = build_window(settings.timezone, settings.day_end, args.date, args.day_end)
    gh = find_gh()
    with progress.step("Connecting to GitHub"):
        login = current_login(gh)
    for n, number in enumerate(numbers):
        with progress.step(f"Reading PR #{number}"):
            node = fetch_pr(settings.github_repo, number, gh)
        console.report(("\n" if n else "") + explain(node, login, window))
    return ExitCode.OK


def explain(node, login, window):
    me = lambda who: "you" if who == login else who
    author = (node.get("author") or {}).get("login") or "?"
    lines = [f"PR #{node['number']} {node.get('title', '')}", node["url"],
             f"author {me(author)}, state {node.get('state', '?').lower()}", f"window {window.describe()}", ""]

    lines += [timeline_line(window, e.when, e.who, e.what) for e in history(node, display=me)]
    total = (node.get("history") or {}).get("totalCount", 0)
    if total > len((node.get("history") or {}).get("nodes", [])):
        lines.append(f"  (only the first {len(node['history']['nodes'])} of {total} events are shown)")
    lines += ["  ► = inside the window", ""]

    lines += _rule_lines(node, login, window)
    checked = prs.select_prs([node], login, window.start, window.end)
    lines += ["", "result: in 'PRs checked'" if checked else "result: not in 'PRs checked'"]
    return "\n".join(lines) + "\n"


def _rule_lines(node, login, window):
    """The three conditions of the PRs checked rule, each with ✔ or ✘."""
    mine = prs.authored_by(node, login)
    requested = prs.review_requested_from(node, login)
    action = prs.my_action_in_window(node, login, window.start, window.end)
    return [
        _mark(not mine, "someone else's PR", "it is your own PR" if mine else "opened by someone else"),
        _mark(requested, "review asked of you",
              "your review was requested" if requested else "your review was never requested"),
        _mark(bool(action), "you merged/closed",
              f"you {action[0]} it at {window.local(action[1])}" if action else _no_action_reason(node, login, window)),
    ]


def _mark(ok, rule, reason):
    return f"{'✔' if ok else '✘'} {rule:<20} {reason}"


def _no_action_reason(node, login, window):
    events = (node.get("actions") or {}).get("nodes", [])
    if not events:
        return "it is not merged or closed"
    last = events[-1]
    actor = (last.get("actor") or {}).get("login") or "?"
    verb = "merged" if last.get("__typename") == "MergedEvent" else "closed"
    who = "you" if actor == login else actor
    return f"{verb} by {who} at {window.local(parse_time(last['createdAt']))}, not by you inside the window"
