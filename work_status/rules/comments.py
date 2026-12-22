"""--with-comments: my last comment on a ticket in the window, as a one-line note for the report.

Only my own comments, only inside the window, never private notes (they are not for the manager).
"""

from .timeline import parse_time

MAX_LENGTH = 200


def my_last_comment(issue, me, start, end):
    """The text of my last public comment on `issue` in [start, end), on one line; None if none."""
    for journal in sorted(issue.get("journals", []), key=lambda j: (j["created_on"], j["id"]), reverse=True):
        if (journal.get("user") or {}).get("id") != me or journal.get("private_notes"):
            continue
        if not start <= parse_time(journal["created_on"]) < end:
            continue
        text = one_line(journal.get("notes"))
        if text:
            return text
    return None


def one_line(text, limit=MAX_LENGTH):
    """Line breaks and repeated spaces -> single spaces, cut at `limit` characters."""
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"
