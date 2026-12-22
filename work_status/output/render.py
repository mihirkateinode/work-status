"""The report text that goes to the manager."""

from ..rules.sections import REASSIGNED, section_order


def clean_subject(subject):
    """Tabs, repeated spaces and spaces at the ends -> single spaces (display only)."""
    return " ".join((subject or "").split())


def render(report_date, entries, prs, settings, name_of=lambda user_id: f"user #{user_id}"):
    lines = [report_date.strftime("%d/%m/%Y"), settings.greeting, settings.intro]
    number = 0
    for section in section_order(entries, settings):
        rows = sorted((e for e in entries if e.section == section), key=lambda e: e.sort_key)
        if not rows:
            continue
        lines += ["", f"{section}:"]
        for e in rows:
            number += 1
            line = f"{number}. #{e.issue_id} - {clean_subject(e.subject)}"
            if section == REASSIGNED:
                to = name_of(e.reassigned_to) if e.reassigned_to else "nobody"
                line += f" (to {to})"
            lines.append(line)
            if e.note:
                lines.append(f"Comment: {e.note}")
    if prs:
        lines += ["", "PRs checked:"]
        lines += [f"{i}. {pr.url}" for i, pr in enumerate(prs, 1)]
    return "\n".join(lines) + "\n"
