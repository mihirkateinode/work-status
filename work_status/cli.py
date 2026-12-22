"""work-status: my daily work status from Redmine (and, with --prs, GitHub).

    work-status                         today's report: Redmine tickets only
    work-status --prs                   ... plus the PRs checked section
    work-status --prs --save            ... and save it to reports/
    work-status --with-comments         ... with your last comment of the day under each ticket
    work-status --date 2026-12-21       a past day
    work-status 1161968 --explain       why a ticket is (or is not) in the report
    work-status 84622 --prs --explain   a PR's history, and whether it is in PRs checked
    work-status --check                 test the setup
    work-status --time                  how long each step took (kept in stats/)

The report goes to stdout; warnings and progress to stderr.
"""

import argparse
import sys

from . import paths
from .commands import check, explain_pr, explain_ticket, report
from .console import error
from .errors import ConfigError, WorkStatusError
from .settings import load_settings


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="work-status", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("numbers", nargs="*", type=int, metavar="NUMBER",
                        help="ticket number(s) to explain; PR number(s) with --prs")

    what = parser.add_argument_group("what to show")
    what.add_argument("--prs", action="store_true",
                      help="also check GitHub: add the PRs checked section (about 35 s more); "
                           "with --explain, the numbers are PR numbers")
    what.add_argument("--with-comments", "--withcomments", dest="with_comments", action="store_true",
                      help="under each ticket, your last comment on it that day (private notes never)")
    what.add_argument("--explain", nargs="*", type=int, metavar="NUMBER",
                      help="explain ticket(s) (or PRs with --prs) instead of printing the report")
    what.add_argument("--check", action="store_true", help="test the setup and say what to fix")
    what.add_argument("--time", action="store_true",
                      help="after the report, show how long each step took, and keep it in stats/benchmarks.csv")

    window = parser.add_argument_group("which day")
    window.add_argument("--date", help="report date YYYY-MM-DD (default: today)")
    window.add_argument("--day-end", help="end of the report day, HH:MM "
                                          "(default: now for today, the whole day for past dates)")
    window.add_argument("--full-scan", action="store_true", default=None,
                        help="check every ticket updated since the day started, to also catch tickets "
                             "someone else took off you (default for today)")
    window.add_argument("--no-full-scan", dest="full_scan", action="store_false",
                        help="faster: only tickets you touched or that are assigned to you")

    output = parser.add_argument_group("where the report goes")
    output.add_argument("--save", dest="save", action="store_true", default=None,
                        help="save it to reports/DD-Month-YYYY.txt (replacing that day's file)")
    output.add_argument("--no-save", dest="save", action="store_false", help="do not save it")
    output.add_argument("--copy", dest="copy", action="store_true", default=None,
                        help="copy it to the Windows clipboard (the default)")
    output.add_argument("--no-copy", dest="copy", action="store_false", help="do not touch the clipboard")
    output.add_argument("--allow-partial", action="store_true",
                        help="print/save even if some tickets could not be loaded (marked INCOMPLETE)")

    other = parser.add_argument_group("other")
    other.add_argument("--no-cache", action="store_true",
                       help="download every ticket history again (neither read nor write the cache)")
    other.add_argument("--config", default=str(paths.SHARED_SETTINGS), help="shared settings file")
    return parser.parse_args(argv)


def explain_numbers(args):
    """The numbers to explain: `work-status 123 --explain` and `work-status --explain 123` both work."""
    numbers = list(dict.fromkeys(args.numbers + (args.explain or [])))
    if args.explain is None:
        if numbers:
            raise ConfigError("numbers are only used with --explain, e.g. work-status 1161968 --explain")
        return None
    if not numbers:
        raise ConfigError("--explain needs a number, e.g. work-status 1161968 --explain "
                          "(or work-status 84622 --prs --explain for a PR)")
    return numbers


def run(argv=None):
    raw_args = list(sys.argv[1:] if argv is None else argv)
    args = parse_args(raw_args)
    if args.check:
        return check.run(args)
    numbers = explain_numbers(args)
    settings = load_settings(args.config)
    if numbers and args.prs:
        return explain_pr.run(args, settings, numbers)
    if numbers:
        return explain_ticket.run(args, settings, numbers)
    return report.run(args, settings, raw_args)


def main():
    try:
        code = run()
    except WorkStatusError as e:
        error(str(e))
        code = e.exit_code
    except KeyboardInterrupt:
        code = 130
    sys.exit(int(code))
