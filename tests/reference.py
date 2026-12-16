"""
A second reading of the five formats, made of one pattern each and the arithmetic of ``Fraction``,
which shares no line with the library: it answers whether a text is read and the value that it is,
and not why a text is refused. ``test_differential.py`` sets the library against it.
"""

import re
from fractions import Fraction

DATE = r"(?P<year>[0-9]{4})-(?P<month>[0-9]{2})-(?P<day>[0-9]{2})"
TIME = (
    r"(?P<hour>[0-9]{2}):(?P<minute>[0-9]{2}):(?P<second>[0-9]{2})"
    r"(?:\.(?P<fraction>[0-9]+))?"
    r"(?P<offset>[Zz]|[+-][0-9]{2}:[0-9]{2})"
)
DATE_RE = re.compile(DATE)
TIME_RE = re.compile(TIME)
DATE_TIME_RE = re.compile(DATE + "[Tt]" + TIME)
NUMBER = r"[0-9]+"
DURATION_RE = re.compile(
    r"(?P<sign>-?)P(?:"
    r"(?P<weeks>[0-9]+)W"
    r"|(?:(?P<days>[0-9]+)D)?(?:T(?:(?P<hours>[0-9]+)H)?(?:(?P<minutes>[0-9]+)M)?"
    r"(?:(?P<seconds>[0-9]+)(?:\.(?P<fraction>[0-9]+))?S)?)?)"
)
PERIOD_RE = re.compile(r"(?P<sign>-?)P(?:(?P<years>[0-9]+)Y)?(?:(?P<months>[0-9]+)M)?")


def _leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _days(year: int, month: int) -> int:
    if month == 2:
        return 29 if _leap(year) else 28
    return 30 if month in (4, 6, 9, 11) else 31


def _date(found: re.Match[str]) -> dict[str, int] | None:
    year, month, day = (int(found[name]) for name in ("year", "month", "day"))
    if not 1 <= month <= 12 or not 1 <= day <= _days(year, month):
        return None
    return {"year": year, "month": month, "day": day}


def _time(found: re.Match[str], z_reading: str) -> dict[str, int | bool] | None:
    hour, minute, second = (int(found[name]) for name in ("hour", "minute", "second"))
    if hour > 23 or minute > 59 or second > 59:
        return None
    fraction = found["fraction"] or ""
    if len(fraction) > 9:
        return None
    nanosecond = int(fraction.ljust(9, "0")) if fraction else 0
    offset = found["offset"]
    if offset in ("Z", "z"):
        # RFC 9557 section 2.2 reads Z as the unknown offset, and RFC 3339 as first written as a 0.
        minutes, unknown = 0, z_reading == "rfc9557"
    else:
        hours, past = int(offset[1:3]), int(offset[4:6])
        if hours > 23 or past > 59:
            return None
        minutes = (hours * 60 + past) * (-1 if offset[0] == "-" else 1)
        unknown = offset == "-00:00"
        minutes = 0 if unknown else minutes
    return {
        "hour": hour,
        "minute": minute,
        "second": second,
        "nanosecond": nanosecond,
        "offset_minutes": minutes,
        "unknown_offset": unknown,
    }


def read_date(text: str) -> dict[str, int] | None:
    found = DATE_RE.fullmatch(text)
    return None if found is None else _date(found)


def read_time(text: str, z_reading: str = "rfc9557") -> dict[str, int | bool] | None:
    found = TIME_RE.fullmatch(text)
    return None if found is None else _time(found, z_reading)


def read_date_time(text: str, z_reading: str = "rfc9557") -> dict[str, int | bool] | None:
    found = DATE_TIME_RE.fullmatch(text)
    if found is None:
        return None
    date, time = _date(found), _time(found, z_reading)
    return None if date is None or time is None else {**date, **time}


def read_duration(text: str, limit: int = 64) -> int | None:
    if len(text.encode("utf-8", "surrogatepass")) > limit:
        return None
    found = DURATION_RE.fullmatch(text)
    if found is None:
        return None
    parts = {name: value for name, value in found.groupdict().items() if value}
    if not {"weeks", "days", "hours", "minutes", "seconds"} & parts.keys():
        return None
    # A "T" with nothing after it is no component.
    if text.endswith("T"):
        return None
    fraction = found["fraction"] or ""
    if len(fraction) > 9:
        return None
    seconds = Fraction(int(parts.get("seconds", 0))) + (
        Fraction(int(fraction), 10 ** len(fraction)) if fraction else 0
    )
    total = (
        604_800 * int(parts.get("weeks", 0))
        + 86_400 * int(parts.get("days", 0))
        + 3_600 * int(parts.get("hours", 0))
        + 60 * int(parts.get("minutes", 0))
        + seconds
    ) * 10**9
    if total > 2**63 - 1:
        return None
    return int(-total if found["sign"] else total)


def read_period(text: str, limit: int = 64) -> int | None:
    if len(text.encode("utf-8", "surrogatepass")) > limit:
        return None
    found = PERIOD_RE.fullmatch(text)
    if found is None or not (found["years"] or found["months"]):
        return None
    total = 12 * int(found["years"] or 0) + int(found["months"] or 0)
    if found["sign"]:
        return -total if total <= 2**31 else None
    return total if total <= 2**31 - 1 else None
