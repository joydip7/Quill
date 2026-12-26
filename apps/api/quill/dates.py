"""Finding dates in plain text, and saying them. Used when there is no AI, and for speech."""

import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

END_OF_DAY = time(23, 59)
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_MONTH = rf"(?P<{{0}}>{'|'.join(_MONTHS)})[a-z]*"
_DATE = re.compile(
    r"\b(?:(?P<near>today|tonight|tomorrow)"
    rf"|(?:(?:{'|'.join(_DAYS)})[a-z]*,? )?(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?(?: of)?"
    rf" {_MONTH.format('m1')}(?:,? (?P<y1>20\d\d))?"
    rf"|{_MONTH.format('m2')} (?P<d2>\d{{1,2}})(?:st|nd|rd|th)?(?:,? (?P<y2>20\d\d))?"
    rf"|(?P<day>{'|'.join(_DAYS)})(?:day|sday|nesday|rsday|urday)?)\b",
    re.IGNORECASE,
)
_TIME = re.compile(r"\b(?P<h>\d{1,2})(?:[:.](?P<m>\d\d))? ?(?P<half>am|pm)\b", re.IGNORECASE)


def _date_of(match: re.Match, base: datetime):
    if match["near"]:
        return base.date() + timedelta(days=match["near"].lower() == "tomorrow")
    if match["day"]:
        ahead = (_DAYS.index(match["day"].lower()) - base.weekday()) % 7
        return base.date() + timedelta(days=ahead)
    number, month = match["d1"] or match["d2"], match["m1"] or match["m2"]
    year = match["y1"] or match["y2"]
    try:
        found = base.date().replace(int(year or base.year), _MONTHS.index(month.lower()) + 1, 1)
        found = found.replace(day=int(number))
        if not year and found < base.date() - timedelta(days=60):
            found = found.replace(year=found.year + 1)
    except ValueError:
        return None
    return found


def find_when(text: str, base: datetime) -> datetime | None:
    """The first date in the text, with a time if one is close to it. `base` is local."""
    for match in _DATE.finditer(text):
        day = _date_of(match, base)
        if day is None:
            continue
        around = text[max(0, match.start() - 15) : match.end() + 15]
        clock = _TIME.search(around)
        at = END_OF_DAY
        if clock and 1 <= int(clock["h"]) <= 12 and int(clock["m"] or 0) < 60:
            hour = int(clock["h"]) % 12 + (12 if clock["half"].lower() == "pm" else 0)
            at = time(hour, int(clock["m"] or 0))
        return datetime.combine(day, at, base.tzinfo)
    return None


def parse_local(value: str | None, zone: ZoneInfo) -> datetime | None:
    """A date the AI wrote, as 2026-12-31 or 2026-12-31T16:00 in the person's own time."""
    try:
        found = datetime.fromisoformat(value) if value else None
    except ValueError:
        return None
    if found and len(value) <= 10:
        found = datetime.combine(found, END_OF_DAY)
    return found.replace(tzinfo=zone) if found and found.tzinfo is None else found


def say_when(moment: datetime, now: datetime, zone: ZoneInfo) -> str:
    """Such as "today at 6 PM", "tomorrow", "Thursday at 4 PM" or "3 January"."""
    local, today = moment.astimezone(zone), now.astimezone(zone).date()
    days = (local.date() - today).days
    if days in (-1, 0, 1):
        day = ("yesterday", "today", "tomorrow")[days + 1]
    elif 1 < days < 7:
        day = f"{local:%A}"
    else:
        day = f"{local:%-d %B}"
    if local.time().replace(second=0, microsecond=0) == END_OF_DAY:
        return day
    clock = f"{local:%-I:%M %p}".replace(":00", "")
    return f"{day} at {clock}"
