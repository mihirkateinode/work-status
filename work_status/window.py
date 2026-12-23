"""The report window: which moments count as "the report day".

Today:      00:00 -> the moment of the run (so a ticket resolved at 18:15 is in an 18:30 report).
Past date:  00:00 -> day_end from the settings (24:00 = the whole day), or --day-end.
Times are in the configured timezone (Asia/Kolkata); Redmine and GitHub give UTC, so the window
is kept in UTC for comparisons.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .errors import ConfigError


def now_utc():
    """The current moment (a function of its own, so tests can fix it)."""
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class ReportWindow:
    report_date: date
    start: datetime          # UTC, inclusive
    end: datetime            # UTC, exclusive
    tz: ZoneInfo
    is_today: bool

    @property
    def bounds(self):
        return self.start, self.end

    def contains(self, moment):
        return self.start <= moment < self.end

    def local(self, moment, fmt="%d/%m %H:%M:%S"):
        return moment.astimezone(self.tz).strftime(fmt)

    def describe(self):
        return f"{self.local(self.start)} -> {self.local(self.end)} {self.tz.key}"

    @property
    def ends_after_report_day(self):
        return self.end.astimezone(self.tz).date() > self.report_date


def build_window(timezone_name, day_end, date_arg=None, day_end_arg=None, now=None):
    """The window for --date (default today) and --day-end (default: now for today, else day_end)."""
    tz = ZoneInfo(timezone_name)
    now = now or now_utc()
    today = now.astimezone(tz).date()
    try:
        report_date = date.fromisoformat(date_arg) if date_arg else today
    except ValueError:
        raise ConfigError(f"--date must be YYYY-MM-DD, got {date_arg!r}")
    if report_date > today:
        raise ConfigError(f"{report_date} is in the future")

    start, end = day_bounds(report_date, tz, day_end_arg or day_end)
    is_today = report_date == today
    if is_today and not day_end_arg:
        end = now
    return ReportWindow(report_date, start, end, tz, is_today)


def day_bounds(report_date, tz, day_end="24:00"):
    """[00:00, day_end) of `report_date` in `tz`, as UTC datetimes."""
    hours, minutes = parse_day_end(day_end)
    start = datetime.combine(report_date, time(0), tzinfo=tz)
    end = (start.replace(tzinfo=None) + timedelta(hours=hours, minutes=minutes)).replace(tzinfo=tz)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def parse_day_end(value):
    """"18:00" -> (18, 0); "24:00" means the whole day."""
    try:
        hours, minutes = (int(x) for x in value.split(":"))
    except ValueError:
        raise ConfigError(f"day end must be HH:MM, got {value!r}")
    if not (0 <= hours <= 24 and 0 <= minutes < 60) or (hours == 24 and minutes):
        raise ConfigError(f"day end must be between 00:00 and 24:00, got {value!r}")
    return hours, minutes
