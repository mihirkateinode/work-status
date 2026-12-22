"""Loaders: shown only on a terminal, erased afterwards, counts from several threads."""

import io
import threading

from work_status import progress


class FakeTerminal(io.StringIO):
    def isatty(self):
        return True


def test_not_shown_when_not_a_terminal():
    stream = io.StringIO()
    with progress.Step("Searching", total=2, stream=stream) as step:
        step.advance()
    assert stream.getvalue() == ""


def test_shown_on_a_terminal_and_erased_at_the_end(monkeypatch):
    monkeypatch.delenv("WORK_STATUS_NO_PROGRESS", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    stream = FakeTerminal()
    with progress.Step("Reading ticket histories", total=3, stream=stream) as step:
        step.advance(3)
        step._stop.wait(0.15)
    out = stream.getvalue()
    assert "Reading ticket histories" in out
    assert out.endswith("\r\033[K")


def test_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("WORK_STATUS_NO_PROGRESS", "1")
    assert not progress.enabled(FakeTerminal())


def test_counts_from_many_threads():
    step = progress.Step("x", total=400, stream=io.StringIO())
    threads = [threading.Thread(target=lambda: [step.advance() for _ in range(100)]) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert step.done == 400
    assert step.line("⠋").startswith("⠋ x  [" + "█" * 20 + "]  400/400")


def test_filled_bar():
    assert progress.filled_bar(0, 4, width=8) == "░░░░░░░░"
    assert progress.filled_bar(1, 4, width=8) == "██░░░░░░"
    assert progress.filled_bar(4, 4, width=8) == "████████"
    assert progress.filled_bar(9, 4, width=8) == "████████"          # never over-full


def test_sliding_bar_goes_right_then_back():
    frames = [progress.sliding_bar(t, width=6, size=2) for t in range(9)]
    assert frames[:5] == ["██░░░░", "░██░░░", "░░██░░", "░░░██░", "░░░░██"]
    assert frames[5:] == ["░░░██░", "░░██░░", "░██░░░", "██░░░░"]


def test_unknown_total_slides():
    step = progress.Step("Checking your PRs on GitHub", stream=io.StringIO())
    assert step.line("⠋", tick=0) != step.line("⠋", tick=3)
    assert "[████░░░" in step.line("⠋", tick=0)
