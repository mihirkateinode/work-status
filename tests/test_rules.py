from work_status.rules.sections import PENDING, REASSIGNED, REJECTED, RESOLVED, classify
from work_status.rules.timeline import build_changes, parse_time, state_at

from fakes import (ASHISH, BOT, CLOSED, IN_PROGRESS, ME, NEW, ON_HOLD, REJECTED as REJ, RESOLVED as RES,
                     STARTED, STATUS_NAMES, WINDOW, assign, crawling, issue, journal, settings, status)

IN_DAY = "2026-12-21T06:00:00Z"
LATER_IN_DAY = "2026-12-21T09:00:00Z"
BEFORE_DAY = "2026-12-19T10:00:00Z"
AFTER_DAY = "2026-12-22T05:00:00Z"


def run(data):
    return classify(data, ME, WINDOW, settings(), STATUS_NAMES)


# ---- timeline -------------------------------------------------------------------------------

def test_timeline_rebuilds_old_states_from_current_values():
    data = issue(1, RES, ASHISH, [
        journal(BEFORE_DAY, ME, status(NEW, IN_PROGRESS), crawling("Unknown", "Changes live and monitoring it")),
        journal(AFTER_DAY, ME, status(IN_PROGRESS, RES), assign(ME, ASHISH)),
    ], crawling_value="Changes live and monitoring it")
    changes = build_changes(data, 61)
    assert changes[0].before.status == NEW and changes[0].before.assignee == ME
    end_of_day = state_at(data, changes, WINDOW[1], 61)
    assert (end_of_day.status, end_of_day.assignee) == (IN_PROGRESS, ME)
    assert end_of_day.crawling == "Changes live and monitoring it"


def test_ticket_created_after_the_day_is_ignored():
    assert run(issue(1, NEW, ME, created=AFTER_DAY)) is None


# ---- rule 1: resolved / rejected ------------------------------------------------------------

def test_resolved_by_me_today():
    entry = run(issue(1, RES, ME, [journal(IN_DAY, ME, status(IN_PROGRESS, RES))]))
    assert entry.section == RESOLVED


def test_resolved_by_bot_while_assigned_to_me():
    entry = run(issue(1, RES, ME, [journal(IN_DAY, BOT, status(IN_PROGRESS, RES))]))
    assert entry.section == RESOLVED


def test_resolved_by_someone_else_on_a_ticket_not_mine_is_ignored():
    assert run(issue(1, RES, ASHISH, [journal(IN_DAY, ASHISH, status(IN_PROGRESS, RES))])) is None


def test_resolved_then_reassigned_same_day_stays_resolved():
    entry = run(issue(1, RES, ASHISH, [
        journal(IN_DAY, ME, status(IN_PROGRESS, RES)),
        journal(LATER_IN_DAY, ME, assign(ME, ASHISH)),
    ]))
    assert entry.section == RESOLVED  # rule 1 wins over rule 2


def test_resolved_then_reopened_same_day_is_not_resolved():
    entry = run(issue(1, IN_PROGRESS, ME, [
        journal(IN_DAY, BOT, status(IN_PROGRESS, RES)),
        journal(LATER_IN_DAY, BOT, status(RES, IN_PROGRESS)),
    ]))
    assert entry.kind == "in_progress"


def test_resolved_today_but_reopened_the_next_day_counts_as_resolved():
    entry = run(issue(1, IN_PROGRESS, ME, [
        journal(IN_DAY, BOT, status(IN_PROGRESS, RES)),
        journal(AFTER_DAY, BOT, status(RES, IN_PROGRESS)),
    ]))
    assert entry.section == RESOLVED


def test_resolved_on_an_earlier_day_is_left_out():
    data = issue(1, RES, ME, [journal(BEFORE_DAY, ME, status(IN_PROGRESS, RES)),
                              journal(IN_DAY, ME, crawling("Unknown", "Changes live and monitoring it"))])
    assert run(data) is None


def test_rejected_today():
    assert run(issue(1, REJ, ME, [journal(IN_DAY, ME, status(NEW, REJ))])).section == REJECTED


def test_resolved_then_rejected_same_day_is_rejected():
    entry = run(issue(1, REJ, ME, [journal(IN_DAY, ME, status(IN_PROGRESS, RES)),
                                   journal(LATER_IN_DAY, ME, status(RES, REJ))]))
    assert entry.section == REJECTED


def test_closed_today_is_not_reported():
    assert run(issue(1, CLOSED, ME, [journal(IN_DAY, ME, status(RES, CLOSED))])) is None


# ---- rule 2: reassigned ---------------------------------------------------------------------

def test_reassigned_away_today():
    entry = run(issue(1, IN_PROGRESS, ASHISH, [journal(IN_DAY, ME, assign(ME, ASHISH))]))
    assert entry.section == REASSIGNED and entry.reassigned_to == ASHISH


def test_reassigned_by_someone_else_counts():
    entry = run(issue(1, IN_PROGRESS, ASHISH, [journal(IN_DAY, ASHISH, assign(ME, ASHISH))]))
    assert entry.section == REASSIGNED


def test_reassigned_and_back_with_me_by_end_of_day_is_not_reassigned():
    entry = run(issue(1, IN_PROGRESS, ME, [journal(IN_DAY, ME, assign(ME, ASHISH)),
                                           journal(LATER_IN_DAY, ASHISH, assign(ASHISH, ME))]))
    assert entry.kind == "in_progress"


def test_reassigned_away_ignores_an_assignee_change_after_the_day():
    entry = run(issue(1, IN_PROGRESS, BOT, [
        journal(IN_DAY, ME, assign(ME, ASHISH)),
        journal(AFTER_DAY, ASHISH, assign(ASHISH, BOT)),
    ]))
    assert entry.reassigned_to == ASHISH


def test_reassigned_names_who_it_went_to_from_me_not_the_next_assignee():
    entry = run(issue(1, STARTED, BOT, [
        journal(IN_DAY, ME, assign(ME, ASHISH)),
        journal(LATER_IN_DAY, ASHISH, assign(ASHISH, BOT)),
    ]))
    assert entry.section == REASSIGNED and entry.reassigned_to == ASHISH


def test_reassigned_on_an_earlier_day_is_left_out():
    assert run(issue(1, IN_PROGRESS, ASHISH, [journal(BEFORE_DAY, ME, assign(ME, ASHISH))])) is None


# ---- rule 3: in progress --------------------------------------------------------------------

def test_in_progress_heading_comes_from_crawling_status():
    entry = run(issue(1, IN_PROGRESS, ME, crawling_value="Changes live and monitoring it"))
    assert entry.section == "Changes live and monitoring it"


def test_started_work_uses_crawling_status_too():
    assert run(issue(1, STARTED, ME, crawling_value="Analysis is in progress")).section == "Analysis is in progress"


def test_crawling_status_is_normalised_through_the_config():
    entry = run(issue(1, IN_PROGRESS, ME, crawling_value="response issue fixed and monitoring it"))
    assert entry.section == "Response issue fixed and monitoring it"


def test_unknown_or_empty_crawling_status_needs_review():
    assert run(issue(1, IN_PROGRESS, ME, crawling_value="Unknown")).section == "In Progress - needs review"
    assert run(issue(2, IN_PROGRESS, ME, crawling_value="")).section == "In Progress - needs review"
    assert run(issue(3, IN_PROGRESS, ME, crawling_value=None)).section == "In Progress - needs review"


def test_crawling_status_is_read_at_the_end_of_the_day():
    data = issue(1, IN_PROGRESS, ME, [journal(AFTER_DAY, ME, crawling("Response issue and escalated",
                                                                       "Changes live and monitoring it"))],
                 crawling_value="Changes live and monitoring it")
    assert run(data).section == "Response issue and escalated"


def test_other_open_status_uses_its_own_name():
    assert run(issue(1, ON_HOLD, ME)).section == "On Hold"


def test_in_progress_assigned_to_someone_else_is_left_out():
    assert run(issue(1, IN_PROGRESS, ASHISH)) is None


# ---- rule 4: pending ------------------------------------------------------------------------

def test_new_assigned_to_me_is_pending():
    assert run(issue(1, NEW, ME)).section == PENDING


# ---- timezone boundary ----------------------------------------------------------------------

def test_journal_just_before_ist_midnight_belongs_to_the_day():
    # 2026-12-21 23:59:59 IST = 18:29:59Z
    entry = run(issue(1, RES, ME, [journal("2026-12-21T18:29:59Z", ME, status(IN_PROGRESS, RES))]))
    assert entry.section == RESOLVED


def test_journal_at_ist_midnight_belongs_to_the_next_day():
    # 2026-12-22 00:00 IST = 2026-12-21T18:30:00Z: on 21/12 it was still In Progress with me
    entry = run(issue(1, RES, ME, [journal("2026-12-21T18:30:00Z", ME, status(IN_PROGRESS, RES))]))
    assert entry.kind == "in_progress"


def test_journal_after_utc_midnight_but_before_ist_midnight_is_the_previous_day():
    # 2026-12-20T18:30Z = 2026-12-21 00:00 IST -> belongs to 21/12
    assert run(issue(1, RES, ME, [journal("2026-12-20T18:30:00Z", ME, status(IN_PROGRESS, RES))])).section == RESOLVED
    # 2026-12-20T18:29Z = 2026-12-20 23:59 IST -> 20/12, not reported for 21/12
    assert run(issue(2, RES, ME, [journal("2026-12-20T18:29:00Z", ME, status(IN_PROGRESS, RES))])) is None


def test_window_is_ist():
    start, end = WINDOW
    assert start == parse_time("2026-12-20T18:30:00Z") and end == parse_time("2026-12-21T18:30:00Z")


def test_closed_status_is_known_and_not_warned_about():
    from work_status.rules.sections import unmapped_status
    assert unmapped_status(issue(1, CLOSED, ME), ME, WINDOW, settings()) is None
    assert unmapped_status(issue(2, 99, ME), ME, WINDOW, settings()) == 99


# ---- resolved / rejected and then closed the same day ----------------------------------------

AUTO_CLOSED, REJECTED_CLOSED = 17, 14


def test_resolved_then_closed_same_day_counts_as_resolved():
    entry = run(issue(1, CLOSED, ME, [journal(IN_DAY, ME, status(IN_PROGRESS, RES)),
                                      journal(LATER_IN_DAY, ASHISH, status(RES, CLOSED))]))
    assert entry.section == RESOLVED


def test_resolved_then_auto_closed_same_day_counts_as_resolved():
    entry = run(issue(1, AUTO_CLOSED, ME, [journal(IN_DAY, BOT, status(IN_PROGRESS, RES)),
                                           journal(LATER_IN_DAY, BOT, status(RES, AUTO_CLOSED))]))
    assert entry.section == RESOLVED


def test_rejected_then_rejected_closed_same_day_counts_as_rejected():
    entry = run(issue(1, REJECTED_CLOSED, ME, [journal(IN_DAY, ME, status(NEW, REJ)),
                                               journal(LATER_IN_DAY, ASHISH, status(REJ, REJECTED_CLOSED))]))
    assert entry.section == REJECTED


def test_resolved_reopened_then_closed_same_day_is_not_resolved():
    entry = run(issue(1, CLOSED, ME, [journal(IN_DAY, ME, status(IN_PROGRESS, RES)),
                                      journal("2026-12-21T07:00:00Z", BOT, status(RES, IN_PROGRESS)),
                                      journal(LATER_IN_DAY, ASHISH, status(IN_PROGRESS, CLOSED))]))
    assert entry is None


def test_closed_today_but_resolved_on_an_earlier_day_is_left_out():
    assert run(issue(1, CLOSED, ME, [journal(BEFORE_DAY, ME, status(IN_PROGRESS, RES)),
                                     journal(IN_DAY, ASHISH, status(RES, CLOSED))])) is None


def test_resolved_today_and_closed_the_next_day_counts_as_resolved():
    entry = run(issue(1, CLOSED, ME, [journal(IN_DAY, ME, status(IN_PROGRESS, RES)),
                                      journal(AFTER_DAY, ASHISH, status(RES, CLOSED))]))
    assert entry.section == RESOLVED


# ---- 6 PM day end ---------------------------------------------------------------------------

def test_six_pm_window():
    from work_status.window import day_bounds as day_window
    from fakes import DAY, IST
    start, end = day_window(DAY, IST, "18:00")
    assert start == parse_time("2026-12-20T18:30:00Z")   # 21/12 00:00 IST
    assert end == parse_time("2026-12-21T12:30:00Z")     # 21/12 18:00 IST


def test_change_after_six_pm_is_not_in_the_report():
    from work_status.window import day_bounds as day_window
    from fakes import DAY, IST
    window = day_window(DAY, IST, "18:00")
    # resolved 16:38 IST, reopened 18:23 IST (like #1161968): at 18:00 it is still Resolved
    data = issue(1, IN_PROGRESS, ME, [journal("2026-12-21T11:08:00Z", ME, status(IN_PROGRESS, RES)),
                                      journal("2026-12-21T12:53:00Z", BOT, status(RES, IN_PROGRESS))])
    assert classify(data, ME, window, settings(), STATUS_NAMES).section == RESOLVED
    # resolved at 18:05 IST: after the window
    late = issue(2, RES, ME, [journal("2026-12-21T12:35:00Z", ME, status(IN_PROGRESS, RES))])
    assert classify(late, ME, window, settings(), STATUS_NAMES).kind == "in_progress"


def test_day_end_values():
    import pytest
    from work_status.errors import ConfigError
    from work_status.window import parse_day_end
    assert parse_day_end("18:00") == (18, 0)
    assert parse_day_end("24:00") == (24, 0)
    for bad in ("25:00", "24:30", "6pm", "18:60"):
        with pytest.raises(ConfigError):
            parse_day_end(bad)
