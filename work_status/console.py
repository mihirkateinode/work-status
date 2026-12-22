"""Messages for the user. The report goes to stdout; everything else goes to stderr."""

import sys


def info(message):
    print(message, file=sys.stderr)


def warn(message):
    print(f"warning: {message}", file=sys.stderr)


def error(message):
    print(f"error: {message}", file=sys.stderr)


def report(text):
    sys.stdout.write(text)
    sys.stdout.flush()
