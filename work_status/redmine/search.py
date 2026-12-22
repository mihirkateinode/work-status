"""Which tickets might belong in the report (the "candidates").

The searches decide which tickets the report looks at; the section rules then decide where each
one goes. A ticket the searches miss can never be in the report, so they are deliberately wide.
"""


def find_candidates(client, me, window_start, settings, full_scan, only_ids=None):
    """Every ticket that might belong in the report, as {id: search result}.

    Each search result carries the ticket's updated_on, which the history cache compares.
    `only_ids` limits every search to these tickets (fast; used by --explain).
    """
    since = f">={window_start.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    restrict = {"issue_id": ",".join(str(i) for i in only_ids)} if only_ids else {}
    shows_every_day = set(settings.new + settings.in_progress + settings.other)

    searches = [
        # tickets I ever touched, updated since the window started
        (dict(status_id="*", updated_by=me, updated_on=since), None),
        # assigned to me now, updated since the window started
        (dict(status_id="*", assigned_to_id=me, updated_on=since), None),
        # my open tickets: In Progress and Pending show up every day, even when untouched
        (dict(status_id="open", assigned_to_id=me), shows_every_day),
    ]
    if full_scan:
        # everything updated since: also finds tickets someone else took off me without my touching them
        searches.append((dict(status_id="*", updated_on=since), None))

    found = {}
    for filters, keep_statuses in searches:
        for issue in client.issues(**filters, **restrict):
            if keep_statuses is not None and issue["status"]["id"] not in keep_statuses and issue["id"] not in found:
                continue
            found[issue["id"]] = issue
    return found
