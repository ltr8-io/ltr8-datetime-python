"""The five values: a date, a time with its offset, a date-time, a duration and a period."""

import datetime as host
import sys
from typing import Any, Literal, Self, final

from ltr8.unicode_units import is_longer_than_code_points, is_shorter_than_code_points

from ._calendar import days_from_civil, days_in_month
from ._errors import DateTimeParserError, SpanParserError, span_constraint
from ._scan import (
    MAX_MONTHS,
    MAX_NANOSECONDS,
    MIN_MONTHS,
    read_date,
    read_date_time,
    read_duration,
    read_period,
    read_time,
    span,
)

_MINUTE = host.timedelta(minutes=1)
_NANOSECONDS_A_DAY = 86_400 * 10**9
_NANOSECONDS_A_MINUTE = 60 * 10**9
ZReading = Literal["rfc9557", "rfc3339"]
"""How ``Z`` is read and written: RFC 9557's, the default, or RFC 3339 as first written."""
ZeroOffset = Literal["known", "unknown"]
"""What a host value of offset 0 says: a known 0, or the unknown offset."""
MAX_LENGTH = 64
UPPER_BOUND = 8 * MAX_LENGTH


def _whole(name: str, given: object) -> int:
    """An integer field as a plain ``int``: a ``bool`` is no number, and a subclass may lie."""
    if not isinstance(given, int) or isinstance(given, bool):
        raise TypeError(f"{name} must be an int, not {type(given).__name__}")
    return int.__index__(given)


def _check(holds: bool, message: str) -> None:
    if not holds:
        raise ValueError(message)


def z_reading_of(given: object) -> ZReading:
    """The reading that the argument names, as a plain ``str``, or the refusal of it."""
    if not isinstance(given, str):
        raise TypeError(f"z_reading must be a str, not {type(given).__name__}")
    # Compared as the plain strings that they are, and answered as a literal of the library's own.
    if str.__eq__(given, "rfc9557"):
        return "rfc9557"
    if str.__eq__(given, "rfc3339"):
        return "rfc3339"
    raise ValueError("z_reading is not 'rfc9557' or 'rfc3339'")


def _zero_offset_of(given: object) -> bool:
    """Whether the argument says that a zero offset is the unknown offset."""
    if not isinstance(given, str):
        raise TypeError(f"zero_offset must be a str, not {type(given).__name__}")
    if str.__eq__(given, "known"):
        return False
    if str.__eq__(given, "unknown"):
        return True
    raise ValueError("zero_offset is not 'known' or 'unknown'")


def _offset_text(offset_minutes: int, unknown: bool, z_reading: ZReading) -> str:
    rfc9557 = z_reading == "rfc9557"
    if unknown:
        return "Z" if rfc9557 else "-00:00"
    if offset_minutes == 0 and not rfc9557:
        return "Z"
    hours, minutes = divmod(abs(offset_minutes), 60)
    return f"{'-' if offset_minutes < 0 else '+'}{hours:02d}:{minutes:02d}"


def _clock_text(hour: int, minute: int, second: int, nanosecond: int) -> str:
    text = f"{hour:02d}:{minute:02d}:{second:02d}"
    if nanosecond:
        text += "." + f"{nanosecond:09d}".rstrip("0")
    return text


def _check_clock(
    hour: object,
    minute: object,
    second: object,
    nanosecond: object,
    offset: object,
    unknown: object,
) -> tuple[int, int, int, int, int, bool]:
    fields = (
        _whole("hour", hour),
        _whole("minute", minute),
        _whole("second", second),
        _whole("nanosecond", nanosecond),
        _whole("offset_minutes", offset),
    )
    if not isinstance(unknown, bool):
        raise TypeError(f"unknown_offset must be a bool, not {type(unknown).__name__}")
    _check(0 <= fields[0] <= 23, "hour is not 0 to 23")
    _check(0 <= fields[1] <= 59, "minute is not 0 to 59")
    _check(0 <= fields[2] <= 59, "second is not 0 to 59, and a leap second is refused")
    _check(0 <= fields[3] <= 999_999_999, "nanosecond is not 0 to 999999999")
    _check(-1439 <= fields[4] <= 1439, "offset_minutes is not -1439 to 1439")
    _check(not unknown or fields[4] == 0, "unknown_offset is true, and offset_minutes is not 0")
    return (*fields, bool(unknown))


def _utc_time_of_day(
    hour: int, minute: int, second: int, nanosecond: int, offset_minutes: int
) -> int:
    """The nanoseconds of the time of day at UTC, modulo a day."""
    local = ((hour * 60 + minute) * 60 + second) * 10**9 + nanosecond
    return (local - offset_minutes * _NANOSECONDS_A_MINUTE) % _NANOSECONDS_A_DAY


def _no_subclass(cls: type) -> None:
    raise TypeError(f"a {cls.__name__} cannot be subclassed")


def _host_offset(value: host.time | host.datetime) -> int:
    """The offset of a host's time or date-time in minutes, which it must have and hold whole."""
    # By the host's own method, which a subclass cannot override.
    offset = (
        host.datetime.utcoffset(value)
        if isinstance(value, host.datetime)
        else host.time.utcoffset(value)
    )
    if offset is None:
        raise ValueError("the value has no offset, and the library's values all have one")
    if offset % _MINUTE:
        raise ValueError("the offset is not a whole number of minutes")
    return offset // _MINUTE


def _host_zone(offset_minutes: int) -> host.timezone:
    return host.timezone(host.timedelta(minutes=offset_minutes))


@final
class Date:
    """
    A calendar date of the proleptic Gregorian calendar, RFC 3339 section 5.6's ``full-date``:
    a year 0000 to 9999, a month and a day. It is immutable and hashable. ``==`` compares the
    three, and the order is the calendar's, so that ``<`` and its like are defined.

    The standard library's ``datetime.date`` begins at year 1, so the library has a type of its
    own: ``to_date`` and ``from_date`` convert, and refuse what they cannot hold.

    Raises:
        TypeError: if a field is no ``int``, which a ``bool`` is not.
        ValueError: if the fields make no date: a year outside 0 to 9999, a month outside 1 to 12,
            or a day that the month does not have, year 0 a leap year.
    """

    __slots__ = ("_day", "_month", "_year")

    _year: int
    _month: int
    _day: int

    def __init_subclass__(cls, **kwargs: object) -> None:
        # ``@final`` binds a type checker alone: a subclass could change what ``==`` reads.
        _no_subclass(cls)

    def __new__(cls, year: int, month: int, day: int) -> Self:
        fields = (_whole("year", year), _whole("month", month), _whole("day", day))
        _check(0 <= fields[0] <= 9999, "year is not 0 to 9999")
        _check(1 <= fields[1] <= 12, "month is not 1 to 12")
        _check(1 <= fields[2] <= days_in_month(fields[0], fields[1]), "day is not in the month")
        return cls._of(*fields)

    @classmethod
    def _of(cls, year: int, month: int, day: int) -> Self:
        """A date of fields that are judged already."""
        date = object.__new__(cls)
        object.__setattr__(date, "_year", year)
        object.__setattr__(date, "_month", month)
        object.__setattr__(date, "_day", day)
        return date

    @classmethod
    def parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self:
        """
        Reads a date, ``YYYY-MM-DD``, as RFC 3339 section 5.6 writes ``full-date``: ASCII digits
        alone, a month 01 to 12 and a day that the month has, year 0000 a leap year.

        ``pos`` and ``endpos`` read a part of a larger text with no copy of the rest, as
        ``re.Pattern.match`` takes them: a negative one is 0 and one past the text is its end. The
        whole part has to be a date, and an index counts from the start of the text.

        Raises:
            DateTimeSyntaxError: if the text is no date.
            TypeError: if the text is not a ``str``, which bytes are not, or an index is no
                ``int``.
        """
        return cls._of(*read_date(text, *span(text, pos, endpos)))

    @classmethod
    def try_parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self | None:
        """As ``parse``, with None in place of the refusal. A wrong type still raises."""
        try:
            return cls.parse(text, pos, endpos)
        except DateTimeParserError:
            return None

    @classmethod
    def is_valid(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return cls.try_parse(text, pos, endpos) is not None

    @classmethod
    def from_date(cls, value: host.date, /) -> Self:
        """
        The date of a ``datetime.date``.

        Raises:
            TypeError: if the value is no ``datetime.date``, a ``datetime.datetime`` included: it
                is a ``date`` by inheritance, and its time would be dropped.
        """
        if not isinstance(value, host.date) or isinstance(value, host.datetime):
            raise TypeError(f"a datetime.date is wanted, not a {type(value).__name__}")
        # Each field is read by the host's own descriptor, which a subclass cannot override, and
        # the value is made by the constructor that checks it.
        return cls(
            host.date.year.__get__(value),
            host.date.month.__get__(value),
            host.date.day.__get__(value),
        )

    def to_date(self) -> host.date:
        """
        The ``datetime.date``.

        Raises:
            ValueError: for year 0000, which ``datetime.date`` does not begin so early to hold.
        """
        _check(self._year >= host.MINYEAR, "datetime.date has no year before 1")
        return host.date(self._year, self._month, self._day)

    @property
    def year(self) -> int:
        """The year, 0 to 9999."""
        return self._year

    @property
    def month(self) -> int:
        """The month, 1 to 12."""
        return self._month

    @property
    def day(self) -> int:
        """The day of the month."""
        return self._day

    def __str__(self) -> str:
        """The text, ``YYYY-MM-DD``."""
        return f"{self._year:04d}-{self._month:02d}-{self._day:02d}"

    def __repr__(self) -> str:
        return f"Date({self._year}, {self._month}, {self._day})"

    def _key(self) -> tuple[int, int, int]:
        return self._year, self._month, self._day

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Date):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((Date, *self._key()))

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Date):
            return NotImplemented
        return self._key() < other._key()

    def __le__(self, other: object) -> bool:
        if not isinstance(other, Date):
            return NotImplemented
        return self._key() <= other._key()

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, Date):
            return NotImplemented
        return self._key() > other._key()

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, Date):
            return NotImplemented
        return self._key() >= other._key()

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a Date does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a Date does not change")

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: object) -> Self:
        return self

    def __reduce__(self) -> tuple[Any, ...]:
        # Made again by the class, so that a pickle makes no date that the class does not.
        return Date, self._key()


@final
class OffsetTime:
    """
    A time of day with its offset, RFC 3339 section 5.6's ``full-time``: an hour, a minute, a
    second 0 to 59, a fraction of up to nine digits kept as ``nanosecond``, and the offset as it
    was written, in minutes east of UTC from -1439 to 1439. It is immutable and hashable.

    ``unknown_offset`` is a time known in UTC whose local offset is not known: it holds
    ``offset_minutes`` 0. RFC 9557 section 2.2 reads ``Z`` so, and ``-00:00`` too, and ``+00:00`` as
    a known 0, which says that UTC is the preferred reference. That is how ``parse`` reads, and
    ``str`` writes the unknown offset ``Z`` and a known 0 ``+00:00``. RFC 3339 as first written
    reads ``Z`` as a known 0: ``OffsetTimeParser(z_reading="rfc3339")`` reads so, and ``text``
    writes so.

    ``==`` compares what was written: ``10:00:00Z`` and ``11:00:00+01:00`` are one time of day and
    two values, and so are ``Z`` and ``+00:00``. The order is ``compare_times``, which answers that
    such a pair is level. A leap second is refused.

    Raises:
        TypeError: if a field is no ``int`` or ``unknown_offset`` no ``bool``.
        ValueError: if the fields make no time.
    """

    __slots__ = ("_hour", "_minute", "_nanosecond", "_offset", "_second", "_unknown")

    _hour: int
    _minute: int
    _second: int
    _nanosecond: int
    _offset: int
    _unknown: bool

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __new__(
        cls,
        hour: int,
        minute: int,
        second: int,
        nanosecond: int = 0,
        *,
        offset_minutes: int,
        unknown_offset: bool = False,
    ) -> Self:
        return cls._of(
            *_check_clock(hour, minute, second, nanosecond, offset_minutes, unknown_offset)
        )

    @classmethod
    def _of(
        cls,
        hour: int,
        minute: int,
        second: int,
        nanosecond: int,
        offset_minutes: int,
        unknown_offset: bool,
    ) -> Self:
        """A time of fields that are judged already."""
        time = object.__new__(cls)
        for name, field in zip(
            ("_hour", "_minute", "_second", "_nanosecond", "_offset", "_unknown"),
            (hour, minute, second, nanosecond, offset_minutes, unknown_offset),
            strict=True,
        ):
            object.__setattr__(time, name, field)
        return time

    @classmethod
    def parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self:
        """
        Reads a time with its offset, ``HH:MM:SS``, a fraction of one to nine digits where a ``.``
        follows, and ``Z``, ``z`` or ``+HH:MM`` or ``-HH:MM``, as RFC 3339 section 5.6 writes
        ``full-time``. The offset runs to ``23:59``. ``Z``, ``z`` and ``-00:00`` are the unknown
        offset, and ``+00:00`` is a known 0, as RFC 9557 section 2.2 reads them;
        ``OffsetTimeParser`` takes ``z_reading`` to read as RFC 3339 does. Second 60 is refused, as
        a leap second, and ten fraction digits or more are refused.

        ``pos`` and ``endpos`` read a part of a larger text, as ``Date.parse`` does.

        Raises:
            DateTimeSyntaxError: if the text is no time.
            TypeError: if the text is not a ``str``, or an index is no ``int``.
        """
        return cls._of(*read_time(text, *span(text, pos, endpos)))

    @classmethod
    def try_parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self | None:
        """As ``parse``, with None in place of the refusal. A wrong type still raises."""
        try:
            return cls.parse(text, pos, endpos)
        except DateTimeParserError:
            return None

    @classmethod
    def is_valid(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return cls.try_parse(text, pos, endpos) is not None

    @classmethod
    def from_time(cls, value: host.time, /, *, zero_offset: ZeroOffset) -> Self:
        """
        The time of a ``datetime.time`` that has an offset, to the nanosecond of its microsecond.
        The offset is the one ``value.utcoffset()`` answers.

        A ``datetime.time`` holds no mark of the unknown offset, so ``zero_offset`` is the
        caller's, with no default: ``"known"`` or ``"unknown"`` says what an offset of 0 is, whether
        it is ``timezone.utc``, ``timezone(timedelta(0))`` or a zone that is at 0. It is judged and
        moves nothing where the offset is not 0, which is known.

        Raises:
            TypeError: if the value is no ``datetime.time``, or ``zero_offset`` no ``str``.
            ValueError: if it has no offset, or an offset that is not whole minutes, or
                ``zero_offset`` is neither ``"known"`` nor ``"unknown"``.
        """
        if not isinstance(value, host.time):
            raise TypeError(f"a datetime.time is wanted, not a {type(value).__name__}")
        unknown = _zero_offset_of(zero_offset)
        offset = _host_offset(value)
        return cls(
            host.time.hour.__get__(value),
            host.time.minute.__get__(value),
            host.time.second.__get__(value),
            host.time.microsecond.__get__(value) * 1000,
            offset_minutes=offset,
            unknown_offset=unknown and offset == 0,
        )

    def to_time(self) -> host.time:
        """
        The ``datetime.time`` with the offset. An unknown offset is answered as UTC, which is the
        same instant, and the mark that it was unknown is lost.

        Raises:
            ValueError: if the nanosecond is not a whole number of microseconds, which is all that
                ``datetime.time`` holds.
        """
        _check(self._nanosecond % 1000 == 0, "datetime.time holds no digit past the microsecond")
        return host.time(
            self._hour,
            self._minute,
            self._second,
            self._nanosecond // 1000,
            tzinfo=_host_zone(self._offset),
        )

    @property
    def hour(self) -> int:
        """The hour, 0 to 23."""
        return self._hour

    @property
    def minute(self) -> int:
        """The minute, 0 to 59."""
        return self._minute

    @property
    def second(self) -> int:
        """The second, 0 to 59."""
        return self._second

    @property
    def nanosecond(self) -> int:
        """The fraction of the second in nanoseconds, 0 to 999999999."""
        return self._nanosecond

    @property
    def offset_minutes(self) -> int:
        """The offset as written, in minutes east of UTC, -1439 to 1439."""
        return self._offset

    @property
    def unknown_offset(self) -> bool:
        """Whether the offset is the unknown offset, which holds ``offset_minutes`` 0."""
        return self._unknown

    def text(self, z_reading: ZReading = "rfc9557") -> str:
        """
        The text, with a fraction in the fewest digits that state it, written under ``z_reading``:
        under ``"rfc9557"``, the default, the unknown offset is ``Z`` and a known 0 is ``+00:00``;
        under ``"rfc3339"``, a known 0 is ``Z`` and the unknown offset is ``-00:00``. A value does
        not keep the reading it was read under, so pass the parser's to give back the meaning of
        the text.

        Raises:
            TypeError: if ``z_reading`` is no ``str``.
            ValueError: if it is neither ``"rfc9557"`` nor ``"rfc3339"``.
        """
        clock = _clock_text(self._hour, self._minute, self._second, self._nanosecond)
        return clock + _offset_text(self._offset, self._unknown, z_reading_of(z_reading))

    def __str__(self) -> str:
        """The text under ``rfc9557``: ``text()``."""
        return self.text()

    def __repr__(self) -> str:
        more = ", unknown_offset=True" if self._unknown else ""
        return (
            f"OffsetTime({self._hour}, {self._minute}, {self._second}, {self._nanosecond}, "
            f"offset_minutes={self._offset}{more})"
        )

    def _key(self) -> tuple[int, int, int, int, int, bool]:
        return (
            self._hour,
            self._minute,
            self._second,
            self._nanosecond,
            self._offset,
            self._unknown,
        )

    def _utc(self) -> int:
        return _utc_time_of_day(
            self._hour, self._minute, self._second, self._nanosecond, self._offset
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OffsetTime):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((OffsetTime, *self._key()))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an OffsetTime does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an OffsetTime does not change")

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: object) -> Self:
        return self

    @classmethod
    def _restore(
        cls, hour: int, minute: int, second: int, nanosecond: int, offset: int, unknown: bool
    ) -> Self:
        # Made again by the class, so that a pickle makes no time that the class does not.
        return cls(hour, minute, second, nanosecond, offset_minutes=offset, unknown_offset=unknown)

    def __reduce__(self) -> tuple[Any, ...]:
        return OffsetTime._restore, self._key()


@final
class OffsetDateTime:
    """
    A date-time with its offset, RFC 3339 section 5.6's ``date-time``: the fields of a ``Date`` and
    of an ``OffsetTime``. It is immutable and hashable. ``==`` compares what was written, so that
    ``2026-01-01T10:00:00Z`` and ``2026-01-01T11:00:00+01:00``, one instant, are two values, and so
    are ``Z`` and ``+00:00``, which differ in the offset, unknown or known; the order is
    ``compare_date_times``, which answers that they are level. ``parse`` and ``text`` read and write
    ``Z`` as RFC 9557 does, and ``OffsetDateTimeParser`` and ``text`` take ``z_reading`` for RFC
    3339's reading (see ``OffsetTime``). ``epoch_nanoseconds`` is
    the instant, which takes more than 64 bits over years 0000 to 9999. A leap second is refused.

    The standard library's ``datetime.datetime`` begins at year 1 and holds six places of a second,
    so the library has a type of its own: ``to_datetime`` and ``from_datetime`` convert, and refuse
    what they cannot hold.

    Raises:
        TypeError: if a field is no ``int`` or ``unknown_offset`` no ``bool``.
        ValueError: if the fields make no date-time.
    """

    __slots__ = (
        "_day",
        "_hour",
        "_minute",
        "_month",
        "_nanosecond",
        "_offset",
        "_second",
        "_unknown",
        "_year",
    )

    _year: int
    _month: int
    _day: int
    _hour: int
    _minute: int
    _second: int
    _nanosecond: int
    _offset: int
    _unknown: bool

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __new__(
        cls,
        year: int,
        month: int,
        day: int,
        hour: int,
        minute: int,
        second: int,
        nanosecond: int = 0,
        *,
        offset_minutes: int,
        unknown_offset: bool = False,
    ) -> Self:
        date = Date(year, month, day)
        time = _check_clock(hour, minute, second, nanosecond, offset_minutes, unknown_offset)
        return cls._of(date.year, date.month, date.day, *time)

    @classmethod
    def _of(
        cls,
        year: int,
        month: int,
        day: int,
        hour: int,
        minute: int,
        second: int,
        nanosecond: int,
        offset_minutes: int,
        unknown_offset: bool,
    ) -> Self:
        """A date-time of fields that are judged already."""
        value = object.__new__(cls)
        for name, field in zip(
            (
                "_year",
                "_month",
                "_day",
                "_hour",
                "_minute",
                "_second",
                "_nanosecond",
                "_offset",
                "_unknown",
            ),
            (year, month, day, hour, minute, second, nanosecond, offset_minutes, unknown_offset),
            strict=True,
        ):
            object.__setattr__(value, name, field)
        return value

    @classmethod
    def parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self:
        """
        Reads a date-time, a date, ``T`` or ``t``, and a time with its offset, as RFC 3339 section
        5.6 writes ``date-time``. See ``Date.parse`` and ``OffsetTime.parse``.

        Raises:
            DateTimeSyntaxError: if the text is no date-time.
            TypeError: if the text is not a ``str``, or an index is no ``int``.
        """
        return cls._of(*read_date_time(text, *span(text, pos, endpos)))

    @classmethod
    def try_parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self | None:
        """As ``parse``, with None in place of the refusal. A wrong type still raises."""
        try:
            return cls.parse(text, pos, endpos)
        except DateTimeParserError:
            return None

    @classmethod
    def is_valid(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return cls.try_parse(text, pos, endpos) is not None

    @classmethod
    def from_datetime(cls, value: host.datetime, /, *, zero_offset: ZeroOffset) -> Self:
        """
        The date-time of a ``datetime.datetime`` that has an offset, to the nanosecond of its
        microsecond. The offset is the one ``value.utcoffset()`` answers.

        A ``datetime.datetime`` holds no mark of the unknown offset, so ``zero_offset`` is the
        caller's, with no default: ``"known"`` or ``"unknown"`` says what an offset of 0 is, whether
        it is ``timezone.utc``, ``timezone(timedelta(0))`` or a zone that is at 0. It is judged and
        moves nothing where the offset is not 0, which is known.

        Raises:
            TypeError: if the value is no ``datetime.datetime``, or ``zero_offset`` no ``str``.
            ValueError: if it has no offset, or an offset that is not whole minutes, or
                ``zero_offset`` is neither ``"known"`` nor ``"unknown"``.
        """
        if not isinstance(value, host.datetime):
            raise TypeError(f"a datetime.datetime is wanted, not a {type(value).__name__}")
        unknown = _zero_offset_of(zero_offset)
        offset = _host_offset(value)
        return cls(
            host.date.year.__get__(value),
            host.date.month.__get__(value),
            host.date.day.__get__(value),
            host.datetime.hour.__get__(value),
            host.datetime.minute.__get__(value),
            host.datetime.second.__get__(value),
            host.datetime.microsecond.__get__(value) * 1000,
            offset_minutes=offset,
            unknown_offset=unknown and offset == 0,
        )

    def to_datetime(self) -> host.datetime:
        """
        The ``datetime.datetime`` with the offset. An unknown offset is answered as UTC, which is
        the same instant, and the mark that it was unknown is lost.

        Raises:
            ValueError: for year 0000, which ``datetime.datetime`` does not hold, or a nanosecond
                that is not a whole number of microseconds.
        """
        _check(self._year >= host.MINYEAR, "datetime.datetime has no year before 1")
        _check(
            self._nanosecond % 1000 == 0, "datetime.datetime holds no digit past the microsecond"
        )
        return host.datetime(
            self._year,
            self._month,
            self._day,
            self._hour,
            self._minute,
            self._second,
            self._nanosecond // 1000,
            tzinfo=_host_zone(self._offset),
        )

    @property
    def year(self) -> int:
        """The year, 0 to 9999."""
        return self._year

    @property
    def month(self) -> int:
        """The month, 1 to 12."""
        return self._month

    @property
    def day(self) -> int:
        """The day of the month."""
        return self._day

    @property
    def hour(self) -> int:
        """The hour, 0 to 23."""
        return self._hour

    @property
    def minute(self) -> int:
        """The minute, 0 to 59."""
        return self._minute

    @property
    def second(self) -> int:
        """The second, 0 to 59."""
        return self._second

    @property
    def nanosecond(self) -> int:
        """The fraction of the second in nanoseconds, 0 to 999999999."""
        return self._nanosecond

    @property
    def offset_minutes(self) -> int:
        """The offset as written, in minutes east of UTC, -1439 to 1439."""
        return self._offset

    @property
    def unknown_offset(self) -> bool:
        """Whether the offset is the unknown offset, which holds ``offset_minutes`` 0."""
        return self._unknown

    def epoch_nanoseconds(self) -> int:
        """
        The instant, in nanoseconds from 1970-01-01T00:00:00Z, negative before it. It is an
        ``int`` of any size: years 0000 to 9999 are 3.2 x 10^20 of them, past 64 bits.
        """
        days = days_from_civil(self._year, self._month, self._day)
        local = ((days * 24 + self._hour) * 60 + self._minute) * 60 + self._second
        return local * 10**9 + self._nanosecond - self._offset * _NANOSECONDS_A_MINUTE

    def text(self, z_reading: ZReading = "rfc9557") -> str:
        """
        The text, with ``T`` and ``Z`` in upper case and a fraction in the fewest digits, written
        under ``z_reading`` as ``OffsetTime.text`` writes its offset.

        Raises:
            TypeError: if ``z_reading`` is no ``str``.
            ValueError: if it is neither ``"rfc9557"`` nor ``"rfc3339"``.
        """
        date = f"{self._year:04d}-{self._month:02d}-{self._day:02d}"
        clock = _clock_text(self._hour, self._minute, self._second, self._nanosecond)
        return f"{date}T{clock}{_offset_text(self._offset, self._unknown, z_reading_of(z_reading))}"

    def __str__(self) -> str:
        """The text under ``rfc9557``: ``text()``."""
        return self.text()

    def __repr__(self) -> str:
        more = ", unknown_offset=True" if self._unknown else ""
        return (
            f"OffsetDateTime({self._year}, {self._month}, {self._day}, {self._hour}, "
            f"{self._minute}, {self._second}, {self._nanosecond}, offset_minutes={self._offset}"
            f"{more})"
        )

    def _key(self) -> tuple[int, int, int, int, int, int, int, int, bool]:
        return (
            self._year,
            self._month,
            self._day,
            self._hour,
            self._minute,
            self._second,
            self._nanosecond,
            self._offset,
            self._unknown,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OffsetDateTime):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((OffsetDateTime, *self._key()))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an OffsetDateTime does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an OffsetDateTime does not change")

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: object) -> Self:
        return self

    @classmethod
    def _restore(
        cls,
        year: int,
        month: int,
        day: int,
        hour: int,
        minute: int,
        second: int,
        nanosecond: int,
        offset: int,
        unknown: bool,
    ) -> Self:
        # Made again by the class, so that a pickle makes no date-time that the class does not.
        return cls(
            year,
            month,
            day,
            hour,
            minute,
            second,
            nanosecond,
            offset_minutes=offset,
            unknown_offset=unknown,
        )

    def __reduce__(self) -> tuple[Any, ...]:
        return OffsetDateTime._restore, self._key()


def compare_times(first: OffsetTime, second: OffsetTime, /) -> int:
    """
    The order of two times of day at UTC, the offset as written taken from each, modulo a day:
    -1, 0 or 1. Two times that are level need not be equal: ``10:00:00Z`` and ``11:00:00+01:00``.

    Raises:
        TypeError: if an argument is no ``OffsetTime``.
    """
    if not isinstance(first, OffsetTime) or not isinstance(second, OffsetTime):
        raise TypeError("two OffsetTime are wanted")
    one, other = first._utc(), second._utc()
    return (one > other) - (one < other)


def compare_date_times(first: OffsetDateTime, second: OffsetDateTime, /) -> int:
    """
    The order of two date-times by instant: -1, 0 or 1. Two that are level need not be equal:
    ``2026-01-01T10:00:00Z`` and ``2026-01-01T11:00:00+01:00``.

    Raises:
        TypeError: if an argument is no ``OffsetDateTime``.
    """
    if not isinstance(first, OffsetDateTime) or not isinstance(second, OffsetDateTime):
        raise TypeError("two OffsetDateTime are wanted")
    one, other = first.epoch_nanoseconds(), second.epoch_nanoseconds()
    return (one > other) - (one < other)


def _read_span(text: str, pos: int, endpos: int, least: int, most: int) -> tuple[str, int, int]:
    start, end = span(text, pos, endpos)
    if is_shorter_than_code_points(text, least, start, end):
        raise span_constraint("MIN_LENGTH", least)
    if is_longer_than_code_points(text, most, start, end):
        raise span_constraint("MAX_LENGTH", most)
    return text, start, end


@final
class Duration:
    """
    An exact length of time of XML Schema 1.1 Part 2 section 3.4.27's ``dayTimeDuration``, with
    RFC 3339 Appendix A's ``dur-week``: a signed count of nanoseconds, from -(2^63 - 1) to 2^63 - 1.
    It is immutable and hashable, and ``==`` and the order are the count's, so that ``PT60M`` and
    ``PT1H`` are equal.

    A duration holds no calendar unit: a day is 24 hours and a week 168. The text written is in
    hours, which carry every day and week, so that no unit is mistaken for a calendar day.

    ``datetime.timedelta`` holds microseconds, so the library has a type of its own:
    ``to_timedelta`` and ``from_timedelta`` convert, and refuse what they cannot hold.

    Raises:
        TypeError: if the count is no ``int``.
        ValueError: if it is outside the range.
    """

    __slots__ = ("_nanoseconds",)

    _nanoseconds: int

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __new__(cls, nanoseconds: int) -> Self:
        count = _whole("nanoseconds", nanoseconds)
        _check(-MAX_NANOSECONDS <= count <= MAX_NANOSECONDS, "nanoseconds is past 2^63 - 1")
        return cls._of(count)

    @classmethod
    def _of(cls, nanoseconds: int) -> Self:
        """A duration of a count that is judged already."""
        duration = object.__new__(cls)
        object.__setattr__(duration, "_nanoseconds", nanoseconds)
        return duration

    @classmethod
    def parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self:
        """
        Reads a duration: an optional ``-``, ``P``, then a week alone, or a day and a time part,
        or a time part alone, ``T`` and hours, minutes and seconds in that order, the seconds
        alone with a fraction of one to nine digits. A component may be left out whatever follows
        it (``PT1H1S``), the week stands alone, and ``P1DT`` is refused. Letters are upper case.

        The text is held to the default maximum, 64 code points, before any character is read:
        ``DurationParser`` raises it, to 512 at most. ``pos`` and ``endpos`` read a part of a
        larger text, as ``Date.parse`` does, and the length is the part's.

        Raises:
            SpanSyntaxError: if the text is no duration.
            SpanConstraintError: if it is of more code points than the default maximum.
            TypeError: if the text is not a ``str``, or an index is no ``int``.
        """
        return cls._of(read_duration(*_read_span(text, pos, endpos, 0, MAX_LENGTH)))

    @classmethod
    def try_parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return cls.parse(text, pos, endpos)
        except SpanParserError:
            return None

    @classmethod
    def is_valid(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return cls.try_parse(text, pos, endpos) is not None

    @classmethod
    def from_timedelta(cls, value: host.timedelta, /) -> Self:
        """
        The duration of a ``datetime.timedelta``.

        Raises:
            TypeError: if the value is no ``datetime.timedelta``.
            ValueError: if it is past 2^63 - 1 nanoseconds either side of zero.
        """
        if not isinstance(value, host.timedelta):
            raise TypeError(f"a datetime.timedelta is wanted, not a {type(value).__name__}")
        return cls(value // host.timedelta(microseconds=1) * 1000)

    def to_timedelta(self) -> host.timedelta:
        """
        The ``datetime.timedelta``.

        Raises:
            ValueError: if the count is not a whole number of microseconds, which is all that
                ``datetime.timedelta`` holds.
        """
        _check(
            self._nanoseconds % 1000 == 0, "datetime.timedelta holds no digit past the microsecond"
        )
        return host.timedelta(microseconds=self._nanoseconds // 1000)

    @property
    def nanoseconds(self) -> int:
        """The signed count of nanoseconds."""
        return self._nanoseconds

    def __str__(self) -> str:
        """The text: hours, minutes and seconds, zero components left out, ``PT0S`` for zero."""
        magnitude = abs(self._nanoseconds)
        hours, rest = divmod(magnitude, 3_600 * 10**9)
        minutes, rest = divmod(rest, 60 * 10**9)
        seconds, fraction = divmod(rest, 10**9)
        text = ("-" if self._nanoseconds < 0 else "") + "P"
        if not magnitude:
            return text + "T0S"
        text += "T"
        if hours:
            text += f"{hours}H"
        if minutes:
            text += f"{minutes}M"
        if seconds or fraction:
            text += f"{seconds}"
            if fraction:
                text += "." + f"{fraction:09d}".rstrip("0")
            text += "S"
        return text

    def __repr__(self) -> str:
        return f"Duration({self._nanoseconds})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Duration):
            return NotImplemented
        return self._nanoseconds == other._nanoseconds

    def __hash__(self) -> int:
        return hash((Duration, self._nanoseconds))

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Duration):
            return NotImplemented
        return self._nanoseconds < other._nanoseconds

    def __le__(self, other: object) -> bool:
        if not isinstance(other, Duration):
            return NotImplemented
        return self._nanoseconds <= other._nanoseconds

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, Duration):
            return NotImplemented
        return self._nanoseconds > other._nanoseconds

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, Duration):
            return NotImplemented
        return self._nanoseconds >= other._nanoseconds

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a Duration does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a Duration does not change")

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: object) -> Self:
        return self

    def __reduce__(self) -> tuple[Any, ...]:
        return Duration, (self._nanoseconds,)


@final
class Period:
    """
    A number of calendar months of XML Schema 1.1 Part 2 section 3.4.26's
    ``yearMonthDuration``: a signed count of months, from -2^31 to 2^31 - 1, a year being twelve.
    It is immutable and hashable, and ``==`` and the order are the count's, so that ``P12M`` and
    ``P1Y`` are equal. The standard library has no such type.

    Raises:
        TypeError: if the count is no ``int``.
        ValueError: if it is outside the range.
    """

    __slots__ = ("_months",)

    _months: int

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __new__(cls, months: int) -> Self:
        count = _whole("months", months)
        _check(MIN_MONTHS <= count <= MAX_MONTHS, "months is outside -2^31 to 2^31 - 1")
        return cls._of(count)

    @classmethod
    def _of(cls, months: int) -> Self:
        """A period of a count that is judged already."""
        period = object.__new__(cls)
        object.__setattr__(period, "_months", months)
        return period

    @classmethod
    def parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self:
        """
        Reads a period: an optional ``-``, ``P``, then years and months, or years or months alone.
        Letters are upper case.

        The text is held to the default maximum, 64 code points, before any character is read:
        ``PeriodParser`` raises it, to 512 at most. ``pos`` and ``endpos`` read a part of a larger
        text, as ``Date.parse`` does, and the length is the part's.

        Raises:
            SpanSyntaxError: if the text is no period.
            SpanConstraintError: if it is of more code points than the default maximum.
            TypeError: if the text is not a ``str``, or an index is no ``int``.
        """
        return cls._of(read_period(*_read_span(text, pos, endpos, 0, MAX_LENGTH)))

    @classmethod
    def try_parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return cls.parse(text, pos, endpos)
        except SpanParserError:
            return None

    @classmethod
    def is_valid(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return cls.try_parse(text, pos, endpos) is not None

    @property
    def months(self) -> int:
        """The signed count of months."""
        return self._months

    def __str__(self) -> str:
        """The text: years and months, years carrying every twelve months, ``P0M`` for zero."""
        years, months = divmod(abs(self._months), 12)
        text = ("-" if self._months < 0 else "") + "P"
        if years:
            text += f"{years}Y"
        if months or not years:
            text += f"{months}M"
        return text

    def __repr__(self) -> str:
        return f"Period({self._months})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Period):
            return NotImplemented
        return self._months == other._months

    def __hash__(self) -> int:
        return hash((Period, self._months))

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Period):
            return NotImplemented
        return self._months < other._months

    def __le__(self, other: object) -> bool:
        if not isinstance(other, Period):
            return NotImplemented
        return self._months <= other._months

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, Period):
            return NotImplemented
        return self._months > other._months

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, Period):
            return NotImplemented
        return self._months >= other._months

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a Period does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a Period does not change")

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: object) -> Self:
        return self

    def __reduce__(self) -> tuple[Any, ...]:
        return Period, (self._months,)
