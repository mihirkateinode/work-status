"""Loaders: while a slow step runs, a spinner with the step's name, a bar, live count and seconds:

    ⠼ Reading ticket histories  [█████████████████░░░]  356/362  2s
    ⠦ Checking your PRs on GitHub  [░░░░░░████░░░░░░░░░░]  12s

A step with a known total fills its bar; one without (login, GitHub) slides a block back and forth.

Shown on stderr, and only when stderr is a terminal: never in cron, pipes, saved reports or tests,
and never on stdout (the report). The line is erased when the step ends, so the output is the same
as without it. Set WORK_STATUS_NO_PROGRESS=1 to turn it off.

    with progress.step("Searching Redmine", total=4) as step:
        ... step.advance() each time one part is done ...
"""

import os
import sys
import threading
import time

FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
INTERVAL = 0.1            # seconds between frames
BAR_WIDTH = 20
FULL, EMPTY = "█", "░"
SLIDER = 4                # width of the sliding block when the total is unknown

_lock = threading.Lock()  # one writer at a time: the spinner thread and console messages
_active = None            # the step being shown, if any


def enabled(stream=None):
    stream = stream or sys.stderr
    return (hasattr(stream, "isatty") and stream.isatty()
            and os.environ.get("TERM") != "dumb" and os.environ.get("WORK_STATUS_NO_PROGRESS") != "1")


class Step:
    """One loader line. Safe to advance from several threads."""

    def __init__(self, text, total=None, stream=None):
        self.text, self.total, self.done = text, total, 0
        self.stream = stream or sys.stderr
        self.shown = enabled(self.stream)
        self._started = time.monotonic()
        self._stop = threading.Event()
        self._thread = None

    def set_total(self, total):
        with _lock:
            self.total = total

    def advance(self, count=1):
        with _lock:
            self.done += count

    def __enter__(self):
        global _active
        if self.shown:
            _active = self
            self._thread = threading.Thread(target=self._spin, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *exc):
        global _active
        if self._thread:
            self._stop.set()
            self._thread.join()
            with _lock:
                _erase(self.stream)
                _active = None
        return False

    def line(self, frame, tick=0):
        """One loader line; `tick` (the frame number) moves the sliding bar."""
        seconds = f"{time.monotonic() - self._started:.0f}s"
        if self.total:
            return f"{frame} {self.text}  [{filled_bar(self.done, self.total)}]  {self.done}/{self.total}  {seconds}"
        return f"{frame} {self.text}  [{sliding_bar(tick)}]  {seconds}"

    def _spin(self):
        i = 0
        while not self._stop.wait(0 if i == 0 else INTERVAL):
            with _lock:
                _erase(self.stream)
                self.stream.write(self.line(FRAMES[i % len(FRAMES)], tick=i))
                self.stream.flush()
            i += 1


def filled_bar(done, total, width=BAR_WIDTH):
    """[██████░░░░] for done/total."""
    full = min(width, done * width // total) if total else 0
    return FULL * full + EMPTY * (width - full)


def sliding_bar(tick, width=BAR_WIDTH, size=SLIDER):
    """A block that moves right, then back left, one cell per frame."""
    span = width - size
    position = tick % (2 * span)
    if position > span:
        position = 2 * span - position
    return EMPTY * position + FULL * size + EMPTY * (width - size - position)


class NoProgress:
    """Stands in for a Step when nobody shows progress (the default for library calls)."""

    def set_total(self, total):
        pass

    def advance(self, count=1):
        pass


def step(text, total=None):
    return Step(text, total)


def clear_for_message():
    """Erase the loader line before another message is printed (console.py calls this);
    the spinner draws it again on its next frame."""
    with _lock:
        if _active is not None:
            _erase(_active.stream)


def _erase(stream):
    stream.write("\r\033[K")
    stream.flush()
