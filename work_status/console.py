"""Messages for the user. The report goes to stdout; everything else goes to stderr."""

import sys

from . import progress


def info(message):
    progress.clear_for_message()
    print(message, file=sys.stderr)


def warn(message):
    progress.clear_for_message()
    print(f"warning: {message}", file=sys.stderr)


def error(message):
    progress.clear_for_message()
    print(f"error: {message}", file=sys.stderr)


def report(text):
    progress.clear_for_message()
    sys.stdout.write(text)
    sys.stdout.flush()
