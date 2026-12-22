"""Where a finished report goes: stdout always; the reports folder and the clipboard when asked.

Saving and copying are separate from printing so that a failure there (disk, clip.exe) only warns:
the report has been printed already.
"""

from dataclasses import dataclass
from pathlib import Path

from .. import console
from ..errors import ClipboardError
from ..files import atomic_write
from . import clipboard


@dataclass(frozen=True)
class Delivery:
    save: bool          # write reports/DD-Month-YYYY.txt (replacing that day's file)
    copy: bool          # copy to the Windows clipboard


def choose_delivery(args, settings):
    """--save / --no-save and --copy / --no-copy win over the settings."""
    return Delivery(save=settings.save if args.save is None else args.save,
                    copy=settings.clipboard if args.copy is None else args.copy)


def report_path(settings, report_date):
    return Path(settings.save_dir).expanduser() / report_date.strftime(settings.save_filename)


def deliver(text, report_date, settings, delivery):
    console.report(text)
    if delivery.save:
        path = report_path(settings, report_date)
        try:
            atomic_write(path, text)
            console.info(f"saved: {path}")
        except OSError as e:
            console.warn(f"could not save the report to {path}: {e}")
    if delivery.copy:
        try:
            clipboard.copy(text)
            console.info("copied to the clipboard")
        except ClipboardError as e:
            console.warn(f"not copied to the clipboard: {e}")
