
"""The report text: format, order, numbering, hidden sections, titles."""

from fakes import DAY, settings
from work_status.github.prs import CheckedPR
from work_status.output.render import clean_subject, render
from work_status.rules.sections import Entry


def entry(issue_id, section, kind, order=0, to=None, subject=None):
    return Entry(issue_id, subject or f"Subject {issue_id}", section, kind, (order, issue_id), to)


def test_format_order_numbering_and_hidden_sections():
    entries = [
        entry(5, "Pending", "pending"),
        entry(4, "Rejected", "rejected"),
        entry(3, "Reassigned", "reassigned", to=130),
        entry(9, "In Progress - needs review", "in_progress"),
        entry(2, "Changes live and monitoring it", "in_progress"),
        entry(7, "Analysis is in progress", "in_progress"),
        entry(8, "On Hold", "other"),
        entry(1, "Resolved", "resolved", order=2),
        entry(6, "Resolved", "resolved", order=1),
    ]
    prs = [CheckedPR(84489, "https://github.com/intelligence-node-github/crawler/pull/84489", None),
           CheckedPR(84460, "https://github.com/intelligence-node-github/crawler/pull/84460", None)]
    text = render(DAY, entries, prs, settings(), lambda uid: {130: "Ashish Ghadge"}[uid])
    assert text == """21/12/2026
Hello sir,
Today's work,

Resolved:
1. #6 - Subject 6
2. #1 - Subject 1

Changes live and monitoring it:
3. #2 - Subject 2

Analysis is in progress:
4. #7 - Subject 7

In Progress - needs review:
5. #9 - Subject 9

On Hold:
6. #8 - Subject 8

Reassigned:
7. #3 - Subject 3 (to Ashish Ghadge)

Rejected:
8. #4 - Subject 4

Pending:
9. #5 - Subject 5

PRs checked:
1. https://github.com/intelligence-node-github/crawler/pull/84489
2. https://github.com/intelligence-node-github/crawler/pull/84460
"""


def test_empty_sections_are_hidden_and_subjects_kept_exactly():
    subject = '[Host Health] www.dior.com_id_fashion - success rate 39% (1d, 1,729 / 4,384) / 48% (7d)'
    text = render(DAY, [entry(1, "Resolved", "resolved", subject=subject)], [], settings())
    assert text == f"21/12/2026\nHello sir,\nToday's work,\n\nResolved:\n1. #1 - {subject}\n"


def test_no_activity_prints_only_the_header():
    assert render(DAY, [], [], settings()) == "21/12/2026\nHello sir,\nToday's work,\n"


def test_titles_are_cleaned_for_display():
    assert clean_subject("item availability mismatch (oos) in host :- \t\t  www.grainger.com_hds") \
        == "item availability mismatch (oos) in host :- www.grainger.com_hds"
    assert clean_subject("Groups Mismatch |  www.stopandshop.com_omd ") == "Groups Mismatch | www.stopandshop.com_omd"
    assert clean_subject(None) == ""
    text = render(DAY, [entry(1, "Resolved", "resolved", subject="a \t b ")], [], settings())
    assert "1. #1 - a b\n" in text
