"""Exceptions and exit codes, in one place.

Code raises one of these errors; cli.main() turns it into a message on stderr and its exit code,
so no module has to print errors or pick exit codes itself.
"""

from enum import IntEnum


class ExitCode(IntEnum):
    OK = 0
    CONFIG = 1         # bad settings, credentials or arguments; --check found a problem
    AUTH = 2           # Redmine refused the API key
    REDMINE = 3        # Redmine unreachable or erroring
    INCOMPLETE = 4     # some tickets could not be loaded
    GITHUB = 5         # GitHub needed (--prs --explain) but not available


class WorkStatusError(Exception):
    exit_code = ExitCode.CONFIG


class ConfigError(WorkStatusError):
    exit_code = ExitCode.CONFIG


class RedmineError(WorkStatusError):
    exit_code = ExitCode.REDMINE


class AuthError(RedmineError):
    exit_code = ExitCode.AUTH


class NetworkError(RedmineError):
    exit_code = ExitCode.REDMINE


class GitHubError(WorkStatusError):
    exit_code = ExitCode.GITHUB


class ClipboardError(WorkStatusError):
    pass
