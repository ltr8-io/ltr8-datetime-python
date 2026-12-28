"""The scans: a range of a text to the fields of a date, a time, a date-time, a duration or a
period, or the fault that refuses it. The form is judged from the left, then the length of the
fraction, then each field from the left, and a duration's magnitude last, as the contract orders
them. The length of a fraction, a duration's magnitude and a period's months are limits.

Nothing here raises a refusal: a scan answers the fields, or a ``SyntaxFault`` or a ``LimitFault``,
so that a quiet read and a check make no exception. A text is a ``str``, or a ``memoryview`` of
octets, whose every octet is a character of its own: one beyond ASCII is no digit, letter or
separator of a form, and is refused where it stands, its index counting octets.

No pattern has a group, so none has a way back to keep or a possessive group that CPython 3.11.0
to 3.11.4 mishandles. A character is looked at through ``str.__getitem__`` or the view's octet
against ASCII's digits and letters, never through the host's classes, and a run of digits is one
``[0-9]*`` run along the text with ``match(text, pos, endpos)``. A part of a larger text is never
sliced but to make an ``int`` of a run already judged.
"""

import re
from typing import NamedTuple, TypeAlias

from ._calendar import days_in_month
from ._errors import FRACTION_DIGITS, DateTimeReason, Limit, SpanReason

_DIGITS = frozenset("0123456789")
_RUN = re.compile("[0-9]*")
_ZEROS = re.compile("0*")
_OCTET_RUN = re.compile(b"[0-9]*")
_OCTET_ZEROS = re.compile(b"0*")

MAX_NANOSECONDS = 2**63 - 1
MIN_MONTHS = -(2**31)
MAX_MONTHS = 2**31 - 1
_SECOND = 10**9
_UNITS = {"W": 604_800 * _SECOND, "D": 86_400 * _SECOND, "H": 3_600 * _SECOND, "M": 60 * _SECOND}

Text: TypeAlias = str | memoryview
"""What a scan reads: a ``str``, or a view of octets, each a character."""

DateFields = tuple[int, int, int]
TimeFields = tuple[int, int, int, int, int, bool]
DateTimeFields = tuple[int, int, int, int, int, int, int, int, bool]


class SyntaxFault(NamedTuple):
    """Why a text is refused for its form or a field: the reason, and its index into the text."""

    reason: DateTimeReason | SpanReason
    at: int


class DigitsFault(NamedTuple):
    """A digit of a count past ``max_digits``, at its place."""

    at: int


class LimitFault(NamedTuple):
    """Why a text is refused for a limit that no option moves: the limit, its figure, the index."""

    limit: Limit
    bound: int
    at: int


ScanFault: TypeAlias = SyntaxFault | LimitFault


def _at(text: Text, position: int) -> str:
    # A memoryview has no subclass, and ``type`` is the cheaper test of a character's text.
    if type(text) is memoryview:
        return chr(text[position])
    # By ``str``'s own method, which a subclass cannot override.
    return str.__getitem__(text, position)


def cut(text: Text, start: int, end: int) -> str:
    """The range as a plain ``str``: of octets, only of a range already found to be ASCII."""
    if type(text) is memoryview:
        return str(text[start:end], "ascii")
    return str.__getitem__(text, slice(start, end))


def _run(text: Text, start: int, end: int) -> int:
    """Where the run of digits that begins at ``start`` ends."""
    found = (
        _OCTET_RUN.match(text, start, end)
        if type(text) is memoryview
        else _RUN.match(text, start, end)
    )
    if found is None:
        raise AssertionError("a run that may be empty did not match")
    end_of_run: int = found.end()
    return end_of_run


def number(text: Text, start: int, stop: int) -> int:
    """
    The value of a run of ASCII digits. Its leading zeros are skipped first, so that no ``int`` is
    made of, or keeps the room of, a long run of them.
    """
    found = (
        _OCTET_ZEROS.match(text, start, stop)
        if type(text) is memoryview
        else _ZEROS.match(text, start, stop)
    )
    if found is None:
        raise AssertionError("a run that may be empty did not match")
    first: int = found.end()
    return int(cut(text, first, stop)) if first < stop else 0


def _two(text: Text, at: int) -> int:
    # Two digits, judged already, so that ``int`` takes ASCII's alone.
    return int(cut(text, at, at + 2))


# The form of a date and of a time of day: ``d`` is a digit, any other is the character itself.
_DATE = "dddd-dd-dd"
_CLOCK = "dd:dd:dd"


def _form(text: Text, at: int, end: int, shape: str) -> SyntaxFault | None:
    """Judges ``shape`` from ``at``: DIGIT, SEPARATOR or END at the first character that is not."""
    for place, expected in enumerate(shape, at):
        if place >= end:
            return SyntaxFault("END", end)
        character = _at(text, place)
        if expected == "d":
            if character not in _DIGITS:
                return SyntaxFault("DIGIT", place)
        elif character != expected:
            return SyntaxFault("SEPARATOR", place)
    return None


class _Time(NamedTuple):
    """Where the parts of a time of day are, once its form is judged."""

    fraction_start: int
    fraction_end: int
    offset: int
    stop: int


def _time_form(text: Text, at: int, end: int) -> _Time | SyntaxFault:
    """The form of ``dd:dd:dd``, a fraction and an offset from ``at``, judged from the left."""
    fault = _form(text, at, end, _CLOCK)
    if fault is not None:
        return fault
    place = at + 8
    if place >= end:
        return SyntaxFault("END", end)
    start = stop = place
    if _at(text, place) == ".":
        start = place + 1
        if start >= end:
            return SyntaxFault("END", end)
        if _at(text, start) not in _DIGITS:
            return SyntaxFault("DIGIT", start)
        stop = _run(text, start, end)
        if stop >= end:
            return SyntaxFault("END", end)
    character = _at(text, stop)
    if character in "Zz":
        return _Time(start, stop, stop, stop + 1)
    if character not in "+-":
        return SyntaxFault("OFFSET", stop)
    fault = _form(text, stop + 1, end, "dd:dd")
    if fault is not None:
        return fault
    return _Time(start, stop, stop, stop + 6)


def _nanoseconds(text: Text, form: _Time) -> int:
    """The nanoseconds of the fraction, whose length is judged already: at most 9 digits."""
    digits = cut(text, form.fraction_start, form.fraction_end)
    return int(digits.ljust(9, "0")) if digits else 0


def _clock(text: Text, at: int, form: _Time, z_unknown: bool) -> TimeFields | SyntaxFault:
    """
    The fields of a time of day from the left: hour, minute, second, offset hour, minute.
    ``z_unknown`` is whether ``Z`` and ``z`` are the unknown offset, as RFC 9557 reads them.
    """
    hour = _two(text, at)
    if hour > 23:
        return SyntaxFault("HOUR", at)
    minute = _two(text, at + 3)
    if minute > 59:
        return SyntaxFault("MINUTE", at + 3)
    second = _two(text, at + 6)
    if second == 60:
        return SyntaxFault("LEAP_SECOND", at + 6)
    if second > 60:
        return SyntaxFault("SECOND", at + 6)
    nanosecond = _nanoseconds(text, form)
    offset_minutes = 0
    unknown = False
    sign = _at(text, form.offset)
    if sign not in "+-":
        unknown = z_unknown
    else:
        zone_hour = _two(text, form.offset + 1)
        if zone_hour > 23:
            return SyntaxFault("OFFSET_HOUR", form.offset + 1)
        zone_minute = _two(text, form.offset + 4)
        if zone_minute > 59:
            return SyntaxFault("OFFSET_MINUTE", form.offset + 4)
        offset_minutes = zone_hour * 60 + zone_minute
        if sign == "-":
            unknown = offset_minutes == 0
            offset_minutes = -offset_minutes
    return hour, minute, second, nanosecond, offset_minutes, unknown


def _calendar(text: Text, at: int) -> DateFields | SyntaxFault:
    """The fields of a date, month and day judged from the left."""
    year = int(cut(text, at, at + 4))
    month = _two(text, at + 5)
    if not 1 <= month <= 12:
        return SyntaxFault("MONTH", at + 5)
    day = _two(text, at + 8)
    if not 1 <= day <= days_in_month(year, month):
        return SyntaxFault("DAY", at + 8)
    return year, month, day


def scan_date(text: Text, start: int, end: int) -> DateFields | SyntaxFault:
    """The fields of the date that the range is."""
    fault = _form(text, start, end, _DATE)
    if fault is not None:
        return fault
    if start + 10 < end:
        return SyntaxFault("TRAILING", start + 10)
    return _calendar(text, start)


def scan_time(text: Text, start: int, end: int, z_unknown: bool) -> TimeFields | ScanFault:
    """
    The fields of the time with its offset that the range is. ``z_unknown`` says that ``Z`` is the
    unknown offset, which is the reading of RFC 9557; it moves no refusal.
    """
    form = _time_form(text, start, end)
    if isinstance(form, SyntaxFault):
        return form
    if form.stop < end:
        return SyntaxFault("TRAILING", form.stop)
    # The fraction's length is judged before any field, whatever the fields are.
    if form.fraction_end - form.fraction_start > FRACTION_DIGITS:
        return LimitFault("FRACTION_LENGTH", FRACTION_DIGITS, form.fraction_start + 9)
    return _clock(text, start, form, z_unknown)


def scan_date_time(text: Text, start: int, end: int, z_unknown: bool) -> DateTimeFields | ScanFault:
    """The fields of the date-time that the range is, as ``scan_time`` reads its time."""
    fault = _form(text, start, end, _DATE)
    if fault is not None:
        return fault
    if start + 10 >= end:
        return SyntaxFault("END", end)
    if _at(text, start + 10) not in "Tt":
        return SyntaxFault("SEPARATOR", start + 10)
    form = _time_form(text, start + 11, end)
    if isinstance(form, SyntaxFault):
        return form
    if form.stop < end:
        return SyntaxFault("TRAILING", form.stop)
    if form.fraction_end - form.fraction_start > FRACTION_DIGITS:
        return LimitFault("FRACTION_LENGTH", FRACTION_DIGITS, form.fraction_start + 9)
    date = _calendar(text, start)
    if isinstance(date, SyntaxFault):
        return date
    clock = _clock(text, start + 11, form, z_unknown)
    if isinstance(clock, SyntaxFault):
        return clock
    return (*date, *clock)


class _Part(NamedTuple):
    """A component of a span: where its digits are, its unit, and the fraction of a second."""

    start: int
    stop: int
    unit: int
    fraction: tuple[int, int] | None


def _sign_and_p(text: Text, start: int, end: int) -> tuple[bool, int] | SyntaxFault:
    """Whether the span is negative, and the place after its ``P``."""
    place = start
    if place >= end:
        return SyntaxFault("END", end)
    negative = _at(text, place) == "-"
    place += negative
    if place >= end:
        return SyntaxFault("END", end)
    if _at(text, place) != "P":
        return SyntaxFault("DESIGNATOR", place)
    return negative, place + 1


def _date_part(text: Text, place: int, end: int, parts: list[_Part]) -> bool | SyntaxFault:
    """
    A duration's week or day, from the digits at ``place``. Answers whether the text holds more,
    which is a ``T`` at the place after it.
    """
    stop = _run(text, place, end)
    if stop >= end:
        return SyntaxFault("END", end)
    designator = _at(text, stop)
    if designator in "YM":
        return SyntaxFault("COMPONENT", stop)
    if designator not in "WD":
        return SyntaxFault("DESIGNATOR", stop)
    parts.append(_Part(place, stop, _UNITS[designator], None))
    place = stop + 1
    if place >= end:
        return False
    if designator == "W":
        return SyntaxFault("TRAILING", place)
    if _at(text, place) != "T":
        return SyntaxFault("DESIGNATOR", place)
    return True


def _time_parts(text: Text, place: int, end: int, parts: list[_Part]) -> SyntaxFault | None:
    """The hours, minutes and seconds of a duration from the first digit at ``place``."""
    rank = 0
    while True:
        if _at(text, place) not in _DIGITS:
            return SyntaxFault("DIGIT", place)
        stop = _run(text, place, end)
        if stop >= end:
            return SyntaxFault("END", end)
        designator = _at(text, stop)
        if designator == ".":
            fraction = stop + 1
            if fraction >= end:
                return SyntaxFault("END", end)
            if _at(text, fraction) not in _DIGITS:
                return SyntaxFault("DIGIT", fraction)
            fraction_end = _run(text, fraction, end)
            if fraction_end >= end:
                return SyntaxFault("END", end)
            if _at(text, fraction_end) != "S":
                return SyntaxFault("DESIGNATOR", fraction_end)
            parts.append(_Part(place, stop, _SECOND, (fraction, fraction_end)))
            stop = fraction_end
            designator = "S"
        elif designator not in "HMS":
            return SyntaxFault("DESIGNATOR", stop)
        else:
            order = "HMS".index(designator) + 1
            if order <= rank:
                return SyntaxFault("ORDER", stop)
            rank = order
            parts.append(_Part(place, stop, _UNITS.get(designator, _SECOND), None))
        place = stop + 1
        if place >= end:
            return None
        if designator == "S":
            return SyntaxFault("TRAILING", place)


def scan_duration(text: Text, start: int, end: int) -> int | ScanFault:
    """The signed nanoseconds of the duration that the range is."""
    signed = _sign_and_p(text, start, end)
    if isinstance(signed, SyntaxFault):
        return signed
    negative, place = signed
    if place >= end:
        return SyntaxFault("EMPTY", end)
    parts: list[_Part] = []
    dated = False
    if _at(text, place) != "T":
        if _at(text, place) not in _DIGITS:
            return SyntaxFault("DIGIT", place)
        dated = True
        more = _date_part(text, place, end, parts)
        if isinstance(more, SyntaxFault):
            return more
        if not more:
            return _nanoseconds_of(text, parts, negative)
        place = parts[-1].stop + 1
    place += 1
    if place >= end:
        return SyntaxFault("END" if dated else "EMPTY", end)
    fault = _time_parts(text, place, end, parts)
    if fault is not None:
        return fault
    return _nanoseconds_of(text, parts, negative)


def _nanoseconds_of(text: Text, parts: list[_Part], negative: bool) -> int | LimitFault:
    """The length of the fraction, then the magnitude, of a duration whose form is judged."""
    for part in parts:
        if part.fraction is not None and part.fraction[1] - part.fraction[0] > FRACTION_DIGITS:
            return LimitFault("FRACTION_LENGTH", FRACTION_DIGITS, part.fraction[0] + 9)
    total = 0
    for part in parts:
        total += number(text, part.start, part.stop) * part.unit
        if part.fraction is not None:
            digits = cut(text, part.fraction[0], part.fraction[1])
            total += int(digits.ljust(9, "0"))
        if total > MAX_NANOSECONDS:
            return LimitFault("MAGNITUDE", MAX_NANOSECONDS, part.start)
    return -total if negative else total


def scan_period(text: Text, start: int, end: int) -> int | ScanFault:
    """The signed months of the period that the range is."""
    signed = _sign_and_p(text, start, end)
    if isinstance(signed, SyntaxFault):
        return signed
    negative, place = signed
    if place >= end:
        return SyntaxFault("EMPTY", end)
    if _at(text, place) not in _DIGITS:
        return SyntaxFault("COMPONENT" if _at(text, place) == "T" else "DIGIT", place)
    parts: list[_Part] = []
    years = True
    while True:
        stop = _run(text, place, end)
        if stop >= end:
            return SyntaxFault("END", end)
        designator = _at(text, stop)
        if designator == "Y" and years:
            parts.append(_Part(place, stop, 12, None))
            place = stop + 1
            if place >= end:
                break
            if _at(text, place) not in _DIGITS:
                return SyntaxFault("COMPONENT" if _at(text, place) == "T" else "DIGIT", place)
            years = False
        elif designator == "M":
            parts.append(_Part(place, stop, 1, None))
            place = stop + 1
            if place < end:
                return SyntaxFault("TRAILING", place)
            break
        elif designator == "Y":
            return SyntaxFault("ORDER", stop)
        elif designator in "WD":
            return SyntaxFault("COMPONENT", stop)
        else:
            return SyntaxFault("DESIGNATOR", stop)
    total = 0
    for part in parts:
        total += number(text, part.start, part.stop) * part.unit
        if total > (-MIN_MONTHS if negative else MAX_MONTHS):
            return LimitFault("MONTHS_RANGE", MIN_MONTHS if negative else MAX_MONTHS, part.start)
    return -total if negative else total


def scan_epoch_seconds(
    text: Text, start: int, end: int, leading_zeros: bool, max_digits: int | None
) -> int | SyntaxFault | DigitsFault:
    """
    The count of ``["-"] 1*DIGIT``, with no leading zero unless ``leading_zeros``, and at most
    ``max_digits`` digits, the zeros among them and the sign not: ``DIGIT`` where a digit belongs
    and is not, or at the character after a leading 0 that more follow, and a ``DigitsFault`` at the
    first digit past the bound.
    """
    at = start
    negative = at < end and _at(text, at) == "-"
    if negative:
        at += 1
    if at == end or _at(text, at) not in _DIGITS:
        return SyntaxFault("DIGIT", at)
    if not leading_zeros and _at(text, at) == "0":
        # 0 alone is a count; whatever follows it, a digit among them, is refused where it stands.
        return SyntaxFault("DIGIT", at + 1) if at + 1 < end else 0
    stop = end if max_digits is None else min(end, at + max_digits)
    run = _run(text, at, stop)
    if run < stop:
        return SyntaxFault("DIGIT", run)
    if stop < end:
        return DigitsFault(stop) if _at(text, stop) in _DIGITS else SyntaxFault("DIGIT", stop)
    count = number(text, at, stop)
    return -count if negative else count
