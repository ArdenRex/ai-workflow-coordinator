"""C8: weekday and time-of-day schedules. Pure functions, no database.

A calendar schedule fires on chosen weekdays (Monday = 0 ... Sunday = 6) at a local time of day in an IANA timezone. All stored instants are UTC.
Daylight saving: a local time that does not exist that day (clocks jump forward) fires once at the first moment after the gap; a local time that
happens twice (clocks go back) fires once, the first time. So a day never fires twice and never fires zero times."""
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from typing import Iterable, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo, available_timezones

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MAX_MISSED_REPORTED = 366


class CalendarError(ValueError):
    pass


def weekday_mask(days: Iterable[int]) -> int:
    ds = list(days)
    if not ds or len(ds) > 7 or len(set(ds)) != len(ds) or any(isinstance(d, bool) or not isinstance(d, int) or d < 0 or d > 6 for d in ds):
        raise CalendarError("Choose between one and seven different weekdays.")
    return sum(1 << d for d in ds)


def mask_days(mask: int) -> Tuple[int, ...]:
    return tuple(d for d in range(7) if mask & (1 << d))


def parse_time(value: str) -> int:
    """'HH:MM' (24 hour) -> minutes after midnight."""
    try:
        h, m = value.split(":")
        if len(h) != 2 or len(m) != 2:
            raise ValueError
        h, m = int(h), int(m)
    except (ValueError, AttributeError):
        raise CalendarError("Enter the time as HH:MM, for example 09:00.") from None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise CalendarError("Enter the time as HH:MM, for example 09:00.")
    return h * 60 + m


def format_time(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


@lru_cache(maxsize=1)
def _known() -> frozenset:
    return frozenset(available_timezones())


def zone(name: str) -> ZoneInfo:
    if not isinstance(name, str) or name not in _known():
        raise CalendarError("That timezone is not recognised. Use a name like Asia/Karachi or Europe/London.")
    return ZoneInfo(name)


def _instant(day: date, minutes: int, tz: ZoneInfo) -> datetime:
    """The UTC instant for a local wall time; a time inside a daylight-saving gap moves to just after the gap."""
    local = datetime.combine(day, time(minutes // 60, minutes % 60), tzinfo=tz)       # fold=0: the first occurrence when it happens twice
    return local.astimezone(timezone.utc)                                               # a time inside a gap resolves to the instant just after it


def next_fire(after: datetime, mask: int, minutes: int, tz_name: str) -> datetime:
    """The first scheduled instant strictly after `after` (aware or naive-UTC), in UTC."""
    tz = zone(tz_name)
    after = after.replace(tzinfo=timezone.utc) if after.tzinfo is None else after.astimezone(timezone.utc)
    start = after.astimezone(tz).date()                                                 # today in the schedule's own timezone, not in UTC
    for i in range(0, 10):
        day = start + timedelta(days=i)
        if not mask & (1 << day.weekday()):
            continue
        cand = _instant(day, minutes, tz)
        if cand > after:
            return cand
    raise CalendarError("No upcoming time found.")                                       # unreachable for a non-empty mask


def missed_between(slot: datetime, now: datetime, mask: int, minutes: int, tz_name: str) -> int:
    """How many scheduled instants after `slot` have already passed at `now` (the ones that were not backfilled)."""
    n, cur = 0, slot
    while n < MAX_MISSED_REPORTED:
        cur = next_fire(cur, mask, minutes, tz_name)
        if cur > now:
            break
        n += 1
    return n


def describe(mask: int, minutes: int, tz_name: str) -> str:
    days = mask_days(mask)
    if days == tuple(range(7)):
        which = "Every day"
    elif days == (0, 1, 2, 3, 4):
        which = "Every weekday"
    else:
        which = "Every " + ", ".join(DAY_NAMES[d] for d in days)
    return f"{which} at {format_time(minutes)} ({tz_name})"
