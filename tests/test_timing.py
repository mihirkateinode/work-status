"""--time: the step table and the stats file."""

from work_status import paths, timing


def test_timer_table():
    ticks = iter([0.0, 1.0, 31.0, 31.5])
    t = timing.Timer(clock=lambda: next(ticks))
    t.step("setup", "login")
    t.step("searches", "Redmine searches", "345 tickets")
    t.step("prs", "GitHub PRs")
    assert t.total == 31.5 and t.seconds("searches") == 30.0
    assert t.table().splitlines() == [
        "time taken: 31.5 s",
        "  login                1.0 s    3%",
        "  Redmine searches    30.0 s   95%  345 tickets",
        "  GitHub PRs           0.5 s    2%",
    ]


def test_rows_are_appended_with_one_header():
    timing.append_row({"label": "a", "seconds": "1.0"})
    timing.append_row({"label": "b", "seconds": "2.0"})
    rows = timing.read_rows()
    assert [r["label"] for r in rows] == ["a", "b"] and rows[0]["when_utc"]
    assert paths.STATS_FILE.read_text().count("when_utc") == 1
