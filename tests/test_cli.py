"""Arguments, which command runs, and errors -> exit codes."""

import pytest

from work_status import cli
from work_status.commands import check, explain_pr, explain_ticket, report
from work_status.errors import AuthError, ConfigError, ExitCode


@pytest.fixture
def ran(monkeypatch):
    """Replace the commands with recorders: which one ran, with which numbers."""
    calls = []
    monkeypatch.setattr(report, "run", lambda args, settings, raw: calls.append(("report", None)) or 0)
    monkeypatch.setattr(explain_ticket, "run", lambda args, settings, nums: calls.append(("ticket", nums)) or 0)
    monkeypatch.setattr(explain_pr, "run", lambda args, settings, nums: calls.append(("pr", nums)) or 0)
    monkeypatch.setattr(check, "run", lambda args: calls.append(("check", None)) or 0)
    return calls


@pytest.mark.parametrize("argv, expected", [
    ([], ("report", None)),
    (["--prs", "--save"], ("report", None)),
    (["1161968", "--explain"], ("ticket", [1161968])),
    (["--explain", "1161968"], ("ticket", [1161968])),
    (["1161968", "1156358", "--explain"], ("ticket", [1161968, 1156358])),
    (["84622", "--prs", "--explain"], ("pr", [84622])),
    (["--prs", "--explain", "84622"], ("pr", [84622])),
    (["--check"], ("check", None)),
])
def test_each_command_line_runs_the_right_command(ran, argv, expected):
    assert cli.run(argv) == 0 and ran == [expected]


def test_numbers_without_explain_or_explain_without_numbers(ran):
    with pytest.raises(ConfigError, match="only used with --explain"):
        cli.run(["1161968"])
    with pytest.raises(ConfigError, match="needs a number"):
        cli.run(["--explain"])
    assert ran == []


def test_main_turns_errors_into_exit_codes(monkeypatch, capsys):
    def refused(argv=None):
        raise AuthError("Redmine rejected the API key (HTTP 401)")
    monkeypatch.setattr(cli, "run", refused)
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    assert stopped.value.code == ExitCode.AUTH == 2
    assert capsys.readouterr().err == "error: Redmine rejected the API key (HTTP 401)\n"
