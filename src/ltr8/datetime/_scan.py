"""The reads: a range of a text to the fields of a date, a time, a date-time, a duration or a
period, or the refusal. The form is judged from the left, then the length of the fraction, then each
field from the left, and a duration's magnitude last, as the contract orders them. The length of a
fraction, a duration's magnitude and a period's months are limits.

No pattern has a group, so none has a way back to keep or a possessive group that CPython 3.11.0
to 3.11.4 mishandles. A character is looked at through ``str.__getitem__`` against ASCII's digits
and letters, never through the host's classes, and a run of digits is one ``[0-9]*`` run along the
text with ``match(text, pos, endpos)``. A part of a larger text is never sliced.
"""

import re
from operator import index

from ._calendar import days_in_month
from ._errors import FRACTION_DIGITS, date_time_limit, span_limit, span_syntax, syntax

_DIGITS = frozenset("0123456789")
_RUN = re.compile("[0-9]*")
_ZEROS = re.compile("0*")

MAX_NANOSECONDS = 2**63 - 1
MIN_MONTHS = -(2**31)
MAX_MONTHS = 2**31 - 1
_SECOND = 10**9
_UNITS = {"W": 604_800 * _SECOND, "D": 86_400 * _SECOND, "H": 3_600 * _SECOND, "M": 60 * _SECOND}

DateFields = tuple[int, int, int]
TimeFields = tuple[int, int, int, int, int, bool]
DateTimeFields = tuple[int, int, int, int, int, int, int, int, bool]


def span(text: str, pos: int, endpos: int) -> tuple[int, int]:
    """
    The range of ``text`` that ``pos`` and ``endpos`` give, each held to the text as ``re`` holds
    it. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``.
    """
    if not isinstance(text, str):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    # By ``str``'s own method, which a subclass cannot override.
    size = str.__len__(text)
    start = min(max(index(pos), 0), size)
    return start, max(min(index(endpos), size), start)


def _at(text: str, position: int) -> str:
    # By ``str``'s own method, which a subclass cannot override.
    return str.__getitem__(text, position)


def _cut(text: str, start: int, end: int) -> str:
    """The range as a plain ``str``."""
    return str.__getitem__(text, slice(start, end))


def _run(text: str, start: int, end: int) -> int:
    """Where the run of digits that begins at ``start`` ends."""
    found = _RUN.match(text, start, end)
    if found is None:
        raise AssertionError("a run that may be empty did not match")
    return found.end()


def _number(text: str, start: int, stop: int) -> int:
    """
    The value of a run of ASCII digits. Its leading zeros are skipped first, so that no ``int`` is
    made of, or keeps the room of, a long run of them.
    """
    found = _ZEROS.match(text, start, stop)
    if found is None:
        raise AssertionError("a run that may be empty did not match")
    first = found.end()
    return int(_cut(text, first, stop)) if first < stop else 0


def _two(text: str, at: int) -> int:
    # Two digits, judged already, so that ``int`` takes ASCII's alone.
    return int(_cut(text, at, at + 2))


# The form of a date and of a time of day: ``d`` is a digit, any other is the character itself.
_DATE = "dddd-dd-dd"
_CLOCK = "dd:dd:dd"


def _form(text: str, at: int, end: int, shape: str) -> None:
    """Judges ``shape`` from ``at``: DIGIT, SEPARATOR or END at the first character that is not."""
    for place, expected in enumerate(shape, at):
        if place >= end:
            raise syntax("END", end)
        character = _at(text, place)
        if expected == "d":
            if character not in _DIGITS:
                raise syntax("DIGIT", place)
        elif character != expected:
            raise syntax("SEPARATOR", place)


class _Time:
    """Where the parts of a time of day are, once its form is judged."""

    __slots__ = ("fraction_end", "fraction_start", "offset", "stop")

    def __init__(self, fraction_start: int, fraction_end: int, offset: int, stop: int) -> None:
        self.fraction_start = fraction_start
        self.fraction_end = fraction_end
        self.offset = offset
        self.stop = stop


def _time_form(text: str, at: int, end: int) -> _Time:
    """The form of ``dd:dd:dd``, a fraction and an offset from ``at``, judged from the left."""
    _form(text, at, end, _CLOCK)
    place = at + 8
    if place >= end:
        raise syntax("END", end)
    start = stop = place
    if _at(text, place) == ".":
        start = place + 1
        if start >= end:
            raise syntax("END", end)
        if _at(text, start) not in _DIGITS:
            raise syntax("DIGIT", start)
        stop = _run(text, start, end)
        if stop >= end:
            raise syntax("END", end)
    character = _at(text, stop)
    if character in "Zz":
        return _Time(start, stop, stop, stop + 1)
    if character not in "+-":
        raise syntax("OFFSET", stop)
    _form(text, stop + 1, end, "dd:dd")
    return _Time(start, stop, stop, stop + 6)


def _nanoseconds(text: str, form: _Time) -> int:
    """The nanoseconds of the fraction, whose length is judged already: at most 9 digits."""
    digits = _cut(text, form.fraction_start, form.fraction_end)
    return int(digits.ljust(9, "0")) if digits else 0


def _clock(
    text: str, at: int, form: _Time, z_unknown: bool
) -> tuple[int, int, int, int, int, bool]:
    """
    The fields of a time of day from the left: hour, minute, second, offset hour, minute.
    ``z_unknown`` is whether ``Z`` and ``z`` are the unknown offset, as RFC 9557 reads them.
    """
    hour = _two(text, at)
    if hour > 23:
        raise syntax("HOUR", at)
    minute = _two(text, at + 3)
    if minute > 59:
        raise syntax("MINUTE", at + 3)
    second = _two(text, at + 6)
    if second == 60:
        raise syntax("LEAP_SECOND", at + 6)
    if second > 60:
        raise syntax("SECOND", at + 6)
    nanosecond = _nanoseconds(text, form)
    offset_minutes = 0
    unknown = False
    if _at(text, form.offset) not in "+-":
        unknown = z_unknown
    else:
        zone_hour = _two(text, form.offset + 1)
        if zone_hour > 23:
            raise syntax("OFFSET_HOUR", form.offset + 1)
        zone_minute = _two(text, form.offset + 4)
        if zone_minute > 59:
            raise syntax("OFFSET_MINUTE", form.offset + 4)
        offset_minutes = zone_hour * 60 + zone_minute
        if _at(text, form.offset) == "-":
            unknown = offset_minutes == 0
            offset_minutes = -offset_minutes
    return hour, minute, second, nanosecond, offset_minutes, unknown


def _calendar(text: str, at: int) -> DateFields:
    """The fields of a date, month and day judged from the left."""
    year = int(_cut(text, at, at + 4))
    month = _two(text, at + 5)
    if not 1 <= month <= 12:
        raise syntax("MONTH", at + 5)
    day = _two(text, at + 8)
    if not 1 <= day <= days_in_month(year, month):
        raise syntax("DAY", at + 8)
    return year, month, day


def read_date(text: str, start: int, end: int) -> DateFields:
    """The fields of the date that the range is."""
    _form(text, start, end, _DATE)
    if start + 10 < end:
        raise syntax("TRAILING", start + 10)
    return _calendar(text, start)


def read_time(text: str, start: int, end: int, z_unknown: bool = True) -> TimeFields:
    """
    The fields of the time with its offset that the range is. ``z_unknown`` says that ``Z`` is the
    unknown offset, which is the reading of RFC 9557; it moves no refusal.
    """
    form = _time_form(text, start, end)
    if form.stop < end:
        raise syntax("TRAILING", form.stop)
    # The fraction's length is judged before any field, whatever the fields are.
    _judge_fraction(form)
    return _clock(text, start, form, z_unknown)


def read_date_time(text: str, start: int, end: int, z_unknown: bool = True) -> DateTimeFields:
    """The fields of the date-time that the range is, as ``read_time`` reads its time."""
    _form(text, start, end, _DATE)
    if start + 10 >= end:
        raise syntax("END", end)
    if _at(text, start + 10) not in "Tt":
        raise syntax("SEPARATOR", start + 10)
    form = _time_form(text, start + 11, end)
    if form.stop < end:
        raise syntax("TRAILING", form.stop)
    _judge_fraction(form)
    year, month, day = _calendar(text, start)
    return (year, month, day, *_clock(text, start + 11, form, z_unknown))


def _judge_fraction(form: _Time) -> None:
    if form.fraction_end - form.fraction_start > 9:
        raise date_time_limit(form.fraction_start + 9)


class _Part:
    """A component of a span: where its digits are, its unit, and the fraction of a second."""

    __slots__ = ("fraction", "start", "stop", "unit")

    def __init__(self, start: int, stop: int, unit: int, fraction: tuple[int, int] | None) -> None:
        self.start = start
        self.stop = stop
        self.unit = unit
        self.fraction = fraction


def _sign_and_p(text: str, start: int, end: int) -> tuple[bool, int]:
    """Whether the span is negative, and the place after its ``P``."""
    place = start
    if place >= end:
        raise span_syntax("END", end)
    negative = _at(text, place) == "-"
    place += negative
    if place >= end:
        raise span_syntax("END", end)
    if _at(text, place) != "P":
        raise span_syntax("DESIGNATOR", place)
    return negative, place + 1


def _date_part(text: str, place: int, end: int, parts: list[_Part]) -> bool:
    """
    A duration's week or day, from the digits at ``place``. Answers whether the text holds more,
    which is a ``T`` at the place after it.
    """
    stop = _run(text, place, end)
    if stop >= end:
        raise span_syntax("END", end)
    designator = _at(text, stop)
    if designator in "YM":
        raise span_syntax("COMPONENT", stop)
    if designator not in "WD":
        raise span_syntax("DESIGNATOR", stop)
    parts.append(_Part(place, stop, _UNITS[designator], None))
    place = stop + 1
    if place >= end:
        return False
    if designator == "W":
        raise span_syntax("TRAILING", place)
    if _at(text, place) != "T":
        raise span_syntax("DESIGNATOR", place)
    return True


def _time_parts(text: str, place: int, end: int, parts: list[_Part]) -> None:
    """The hours, minutes and seconds of a duration from the first digit at ``place``."""
    rank = 0
    while True:
        if _at(text, place) not in _DIGITS:
            raise span_syntax("DIGIT", place)
        stop = _run(text, place, end)
        if stop >= end:
            raise span_syntax("END", end)
        designator = _at(text, stop)
        if designator == ".":
            fraction = stop + 1
            if fraction >= end:
                raise span_syntax("END", end)
            if _at(text, fraction) not in _DIGITS:
                raise span_syntax("DIGIT", fraction)
            fraction_end = _run(text, fraction, end)
            if fraction_end >= end:
                raise span_syntax("END", end)
            if _at(text, fraction_end) != "S":
                raise span_syntax("DESIGNATOR", fraction_end)
            parts.append(_Part(place, stop, _SECOND, (fraction, fraction_end)))
            stop = fraction_end
            designator = "S"
        elif designator not in "HMS":
            raise span_syntax("DESIGNATOR", stop)
        else:
            order = "HMS".index(designator) + 1
            if order <= rank:
                raise span_syntax("ORDER", stop)
            rank = order
            parts.append(_Part(place, stop, _UNITS.get(designator, _SECOND), None))
        place = stop + 1
        if place >= end:
            return
        if designator == "S":
            raise span_syntax("TRAILING", place)


def read_duration(text: str, start: int, end: int) -> int:
    """The signed nanoseconds of the duration that the range is."""
    negative, place = _sign_and_p(text, start, end)
    if place >= end:
        raise span_syntax("EMPTY", end)
    parts: list[_Part] = []
    dated = False
    if _at(text, place) != "T":
        if _at(text, place) not in _DIGITS:
            raise span_syntax("DIGIT", place)
        dated = True
        if _date_part(text, place, end, parts):
            place = parts[-1].stop + 1
        else:
            return _nanoseconds_of(text, parts, negative)
    place += 1
    if place >= end:
        raise span_syntax("END" if dated else "EMPTY", end)
    _time_parts(text, place, end, parts)
    return _nanoseconds_of(text, parts, negative)


def _nanoseconds_of(text: str, parts: list[_Part], negative: bool) -> int:
    """The length of the fraction, then the magnitude, of a duration whose form is judged."""
    for part in parts:
        if part.fraction is not None and part.fraction[1] - part.fraction[0] > 9:
            raise span_limit("FRACTION_LENGTH", FRACTION_DIGITS, part.fraction[0] + 9)
    total = 0
    for part in parts:
        total += _number(text, part.start, part.stop) * part.unit
        if part.fraction is not None:
            digits = _cut(text, part.fraction[0], part.fraction[1])
            total += int(digits.ljust(9, "0"))
        if total > MAX_NANOSECONDS:
            raise span_limit("MAGNITUDE", MAX_NANOSECONDS, part.start)
    return -total if negative else total


def read_period(text: str, start: int, end: int) -> int:
    """The signed months of the period that the range is."""
    negative, place = _sign_and_p(text, start, end)
    if place >= end:
        raise span_syntax("EMPTY", end)
    if _at(text, place) not in _DIGITS:
        raise span_syntax("COMPONENT" if _at(text, place) == "T" else "DIGIT", place)
    parts: list[_Part] = []
    years = True
    while True:
        stop = _run(text, place, end)
        if stop >= end:
            raise span_syntax("END", end)
        designator = _at(text, stop)
        if designator == "Y" and years:
            parts.append(_Part(place, stop, 12, None))
            place = stop + 1
            if place >= end:
                break
            if _at(text, place) not in _DIGITS:
                raise span_syntax("COMPONENT" if _at(text, place) == "T" else "DIGIT", place)
            years = False
        elif designator == "M":
            parts.append(_Part(place, stop, 1, None))
            place = stop + 1
            if place < end:
                raise span_syntax("TRAILING", place)
            break
        elif designator == "Y":
            raise span_syntax("ORDER", stop)
        elif designator in "WD":
            raise span_syntax("COMPONENT", stop)
        else:
            raise span_syntax("DESIGNATOR", stop)
    total = 0
    for part in parts:
        total += _number(text, part.start, part.stop) * part.unit
        if total > (-MIN_MONTHS if negative else MAX_MONTHS):
            raise span_limit("MONTHS_RANGE", MIN_MONTHS if negative else MAX_MONTHS, part.start)
    return -total if negative else total
