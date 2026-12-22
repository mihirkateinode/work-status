"""work-status --check."""

import pytest

from work_status import paths
from work_status.commands import check


@pytest.fixture(autouse=True)
def no_tools(monkeypatch, tmp_path):
    """No .env, no gh, no clip.exe: nothing here may reach Redmine, GitHub or Windows."""
    monkeypatch.setattr(paths, "ENV_FILE", tmp_path / "missing.env")
    monkeypatch.setattr(check.clipboard, "find_clip", lambda: None)

    def no_gh():
        raise check.GitHubError("gh is not installed or not on PATH")
    monkeypatch.setattr(check, "find_gh", no_gh)


def test_missing_credentials_and_tools_are_reported():

    state = check.run_checks(paths.SHARED_SETTINGS, env={})
    marks = {name: mark for mark, name, _ in state.lines}
    assert marks["settings"] == check.OK
    assert marks["key"] == check.BAD                     # must be fixed
    assert marks["github"] == check.NOTE                 # only needed for --prs: not a failure
    assert marks["clipboard"] == check.BAD
    assert "redmine" not in marks                        # cannot be checked without a key
    assert state.failed


def test_output_and_exit_code():
    lines = []

    class Args:
        config = str(paths.SHARED_SETTINGS)
    code = check.run(Args(), out=lines.append, env={})
    assert code == 1 and lines[-1] == "some checks failed: fix the ✘ lines above"
    assert any(line.startswith("✘ key        Redmine credentials missing") for line in lines)
