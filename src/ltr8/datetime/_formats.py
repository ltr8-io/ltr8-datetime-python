"""The formats: the reads and the writes of a date, a time, a date-time, a duration, a period and a
count of seconds, each under one set of options."""

import sys
from collections.abc import Callable
from functools import partial
from typing import Any, ClassVar, Protocol, TypeVar, final

from ltr8.unicode_units import (
    code_point_length,
    is_longer_than_code_points,
    is_shorter_than_code_points,
)

from ._errors import (
    Constraint,
    DateTimeReason,
    DateTimeTextReason,
    Limit,
    SpanReason,
    SpanTextReason,
    date_time_constraint,
    date_time_limit,
    date_time_unwritable,
    epoch_digits,
    epoch_syntax,
    span_constraint,
    span_limit,
    span_syntax,
    span_unwritable,
    syntax,
)
from ._options import MAX_LENGTH as _DEFAULT_MAX_LENGTH
from ._options import (
    STEPS,
    UPPER_BOUND,
    BoundFault,
    Bounds,
    LengthFault,
    Octets,
    byte_view,
    check_str,
    clamp,
    digits,
    field,
    is_str,
    lengths,
    made,
    octets_of,
    refusal,
    whole,
)
from ._scan import (
    MAX_MONTHS,
    MAX_NANOSECONDS,
    MIN_MONTHS,
    DigitsFault,
    LimitFault,
    SyntaxFault,
    Text,
    cut,
    scan_date,
    scan_date_time,
    scan_duration,
    scan_epoch_seconds,
    scan_period,
    scan_time,
)
from ._values import (
    Date,
    Duration,
    EpochInstant,
    OffsetDateTime,
    OffsetTime,
    Period,
    ZReading,
    calendar_fault,
    check_clock,
    clock_fault,
    clock_fields,
    date_fields,
    date_text,
    date_time_text,
    duration_text,
    epoch_nanoseconds,
    period_text,
    time_text,
    utc_time_of_day,
    z_reading_of,
)

T = TypeVar("T")

_END = sys.maxsize
_FAULTS = (SyntaxFault, LimitFault, LengthFault, BoundFault, DigitsFault)
_NANOSECONDS = 10**9


def _no_subclass(cls: type) -> None:
    # ``@final`` binds a type checker alone: a subclass could change what a read and ``==`` read.
    raise TypeError(f"a {cls.__name__} cannot be subclassed")


def _is_fault(found: object) -> bool:
    return isinstance(found, _FAULTS)


def _code_points(text: str | Octets, start: int, end: int) -> int:
    """
    The code points of the range, for a refusal of its length alone: of a ``str`` its length, and of
    octets what they decode to, each maximal subpart of ill-formed UTF-8 one, read through the view
    that ``byte_view`` takes and never through a subclass's methods. The range is decoded once.
    """
    if is_str(text):
        return end - start
    view = byte_view(octets_of(text))
    try:
        return code_point_length(view, start, end)
    finally:
        view.release()


class _Format:
    """What every format does the same: the range, the octets, and what a read answers."""

    __slots__ = ()

    _read_refusal: Any
    _write_refusal: Any

    def _scan(self, text: Text, start: int, end: int) -> Any:
        """The fields the range is, judged by every option, or the fault that refuses it."""
        raise NotImplementedError

    def _judge(
        self, text: str | Octets, pos: int, endpos: int, given: bool = False
    ) -> tuple[Any, int, int, str | None]:
        """
        The fields of the range or its fault, the range, and, where ``given`` and the range is
        read, the range as a plain ``str``. A view of octets is released before it answers.
        """
        if is_str(text):
            start, end = clamp(str.__len__(text), pos, endpos)
            found = self._scan(text, start, end)
            as_given = cut(text, start, end) if given and not _is_fault(found) else None
            return found, start, end, as_given
        view = byte_view(octets_of(text))
        try:
            start, end = clamp(view.nbytes, pos, endpos)
            found = self._scan(view, start, end)
            # A range read is ASCII, whose octets are its characters.
            as_given = cut(view, start, end) if given and not _is_fault(found) else None
        finally:
            view.release()
        return found, start, end, as_given

    def _refused(self, text: str | Octets, start: int, end: int, fault: Any) -> Exception:
        """What the read refusal answers for the fault of the range of ``text``."""
        raise NotImplementedError

    def _read(self, text: str | Octets, pos: int, endpos: int) -> Any:
        found, start, end, _ = self._judge(text, pos, endpos)
        if _is_fault(found):
            raise self._refused(text, start, end, found)
        return found

    def _read_str(self, text: str | Octets, pos: int, endpos: int) -> str:
        found, start, end, as_given = self._judge(text, pos, endpos, given=True)
        if _is_fault(found):
            raise self._refused(text, start, end, found)
        if as_given is None:
            raise AssertionError("a range read has its text")
        return as_given

    def _try_read_str(self, text: str | Octets, pos: int, endpos: int) -> str | None:
        return self._judge(text, pos, endpos, given=True)[3]

    def _try(self, text: str | Octets, pos: int, endpos: int) -> Any:
        found = self._judge(text, pos, endpos)[0]
        return None if _is_fault(found) else found

    def _key(self) -> tuple[object, ...]:
        raise NotImplementedError

    def _given(self) -> dict[str, Any]:
        raise NotImplementedError

    def __eq__(self, other: object) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((type(self), *self._key()))

    def __repr__(self) -> str:
        options = ", ".join(f"{name}={value!r}" for name, value in self._given().items())
        return f"{type(self).__name__}({options})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError(f"a {type(self).__name__} does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"a {type(self).__name__} does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(type(self), **self._given()), ()

    def _refusals(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        library = _LIBRARY[type(self)]
        if self._read_refusal is not library[0]:
            given["read_refusal"] = self._read_refusal
        if self._write_refusal is not library[1]:
            given["write_refusal"] = self._write_refusal
        return given


def _set(fmt: object, **values: object) -> None:
    for name, value in values.items():
        object.__setattr__(fmt, name, value)


def _refusals(
    kind: type,
    read_refusal: object,
    write_refusal: object,
    reads: tuple[str, ...],
    writes: tuple[str, ...],
) -> tuple[Any, Any]:
    library = _LIBRARY[kind]
    reading = library[0] if read_refusal is None else read_refusal
    writing = library[1] if write_refusal is None else write_refusal
    refusal("read_refusal", reading, reads)
    refusal("write_refusal", writing, writes)
    return reading, writing


def _date_fields(year: object, month: object, day: object) -> tuple[int, int, int]:
    """The parts of a date to write: ``int``s, and a month and a day that a date has."""
    fields = date_fields(year, month, day)
    fault = calendar_fault(fields)
    if fault is not None:
        raise ValueError(fault)
    return fields


def _within_years(year: int) -> bool:
    return 0 <= year <= 9999


@final
class DateFormat(_Format):
    """
    Reads a date, RFC 3339 section 5.6's ``full-date``, ``YYYY-MM-DD``, and writes it, under one
    set of options: ASCII digits alone, a month 01 to 12 and a day that the month has, year 0000
    a leap year. It is immutable, holds nothing of a read, and may be shared between threads as
    freely as the refusals it is made with; the library's may. Two formats are equal where their
    options and their refusals are.

    A read takes a ``str``, or octets (``bytes``, a ``bytearray`` or a ``memoryview`` of bytes),
    and ``pos`` and ``endpos``, as ``re.Pattern.match`` takes them, to read a part of a larger one:
    below 0 is 0, past the end is the end. The whole part has to be a date. An index counts code
    points of a ``str`` and octets of octets, from the start of what was given. A refused read
    raises what the format's ``read_refusal`` answers. A read whose name begins ``try_`` answers
    None in place of refusing, and ``is_valid`` a ``bool``; neither calls a refusal or makes an
    exception.

    A write answers the text a read of this format reads back to an equal date, and refuses where
    that read would refuse it, through the format's ``write_refusal``. ``write_str`` answers a text
    as it is given, where ``read_str`` reads it.

    Args:
        min: The first date admitted, a ``Date``, or None.
        exclusive_min: The date that the dates admitted come after, or None.
        max: The last date admitted, or None.
        exclusive_max: The date that the dates admitted come before, or None.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if a bound is no ``Date``, or a refusal lacks a method it must have.
        ValueError: where ``min`` and ``exclusive_min`` are both set, or ``max`` and
            ``exclusive_max``, or the lower bound is after the upper, or at it where either is
            exclusive.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``DateFormat`` raises in place of a value for a text it refuses: each
        method answers the exception, and the format raises it. It is called only where a read
        refuses, never by a quiet read or ``is_valid``, and by position. Each method is handed the
        very object the read was given, the same reference, a ``str`` or the caller's octets, and
        the range read, then the format that refused, then why. Nothing handed is to be kept past
        the call.
        """

        def syntax(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "DateFormat",
            reason: DateTimeReason,
            index: int,
            /,
        ) -> Exception:
            """The exception for a range that is no date: the reason, and its index into
            ``text``, not into the range."""
            ...

        def bound(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "DateFormat",
            constraint: Constraint,
            bound: Date,
            /,
        ) -> Exception:
            """The exception for a date that a bound refuses: the first bound broken, in the
            order ``min``, ``exclusive_min``, ``max``, ``exclusive_max``, and its value."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``DateFormat`` raises in place of a text it refuses: each method answers
        the exception, and the format raises it, called by position and only where a write
        refuses. It is handed text, never the value: ``syntax``, of ``write_str`` alone, the
        caller's own text; ``bound`` the text the write would have answered, made only then;
        ``unwritable`` nothing of the value.
        """

        def syntax(
            self, text: str, fmt: "DateFormat", reason: DateTimeReason, index: int, /
        ) -> Exception:
            """The exception for a text to write as given that the format's read refuses."""
            ...

        def bound(
            self, text: str, fmt: "DateFormat", constraint: Constraint, bound: Date, /
        ) -> Exception:
            """The exception for a date, or a text, that a bound refuses."""
            ...

        def unwritable(self, fmt: "DateFormat", reason: DateTimeTextReason, /) -> Exception:
            """The exception for parts that the form has no text for: ``'YEAR'``, a year
            outside 0000 to 9999."""
            ...

    STANDARD: ClassVar["DateFormat"]
    """The format of no option: RFC 3339's reading, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read: a ``DateTimeSyntaxError`` or a
    ``DateTimeConstraintError``, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write: a ``DateTimeSyntaxError``, a ``DateTimeConstraintError``
    or a ``DateTimeTextError``, holding nothing of the value."""

    __slots__ = ("_bounds", "_read_refusal", "_write_refusal")

    _bounds: Bounds

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        min: Date | None = None,
        exclusive_min: Date | None = None,
        max: Date | None = None,
        exclusive_max: Date | None = None,
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        bounds = Bounds(Date, Date._key, (min, exclusive_min, max, exclusive_max))
        reading, writing = _refusals(
            DateFormat,
            read_refusal,
            write_refusal,
            ("syntax", "bound"),
            ("syntax", "bound", "unwritable"),
        )
        _set(self, _bounds=bounds, _read_refusal=reading, _write_refusal=writing)

    @property
    def min(self) -> Date | None:
        """The first date admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> Date | None:
        """The date that the dates admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> Date | None:
        """The last date admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> Date | None:
        """The date that the dates admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    # The reads.

    def read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> Date:
        """
        The date that the text, or the range of it, is.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``DateTimeSyntaxError`` or a ``DateTimeConstraintError``.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        return Date._of(*self._read(text, pos, endpos))

    def try_read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> Date | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        found = self._try(text, pos, endpos)
        return None if found is None else Date._of(*found)

    def read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str:
        """
        The text, or the range of it, as it was given, judged as ``read`` judges it: a plain
        ``str``, and of octets what they are as ASCII.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        return self._read_str(text, pos, endpos)

    def try_read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        return self._try_read_str(text, pos, endpos)

    def read_value(
        self,
        text: str | Octets,
        value: Callable[[int, int, int], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T:
        """
        What ``value`` makes of the date's fields, handed by position: ``year``, ``month`` and
        ``day``. It is called once, after the whole text is judged, and never for a text refused.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if ``value`` answers None, which no read answers, the text is neither a
                ``str`` nor octets, or an index is no ``int``.
        """
        answer = value(*self._read(text, pos, endpos))
        made(answer)
        return answer

    def try_read_value(
        self,
        text: str | Octets,
        value: Callable[[int, int, int], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        found = self._try(text, pos, endpos)
        if found is None:
            return None
        answer = value(*found)
        made(answer)
        return answer

    def is_valid(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether a read of the text, or the range of it, would answer, and not refuse it."""
        return not _is_fault(self._judge(text, pos, endpos)[0])

    # The writes.

    def write(self, date: Date, /) -> str:
        """
        The text of the date, which a read of this format reads back to an equal date.

        Raises:
            Exception: what the format's ``write_refusal`` answers, by default a
                ``DateTimeConstraintError``, where a bound refuses the date.
            TypeError: if ``date`` is no ``Date``.
        """
        if type(date) is not Date:
            raise TypeError(f"the date must be a Date, not {type(date).__name__}")
        return self._write(date._key())

    def is_writable(self, date: Date, /) -> bool:
        """Whether ``write`` writes the date, and does not refuse it."""
        if type(date) is not Date:
            raise TypeError(f"the date must be a Date, not {type(date).__name__}")
        return self._bounds.broken(date._key()) is None

    def write_value(self, year: int, month: int, day: int, /) -> str:
        """
        The text of a date's fields, as ``read_value`` hands them, so that a caller's own type is
        written as it is read.

        Raises:
            Exception: what the format's ``write_refusal`` answers: its ``unwritable``, by default
                a ``DateTimeTextError`` of ``'YEAR'``, where the year is outside 0000 to 9999;
                and its ``bound``.
            TypeError: if a field is no ``int``, which a ``bool`` is not.
            ValueError: if the month is outside 1 to 12, or the day is not in the month.
        """
        fields = _date_fields(year, month, day)
        if not _within_years(fields[0]):
            raise self._write_refusal.unwritable(self, "YEAR")
        return self._write(fields)

    def is_writable_value(self, year: int, month: int, day: int, /) -> bool:
        """Whether ``write_value`` writes the fields: false where it would raise a
        ``ValueError`` of its own. A wrong type raises."""
        fields = date_fields(year, month, day)
        if calendar_fault(fields) is not None or not _within_years(fields[0]):
            return False
        return self._bounds.broken(fields) is None

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse
                the text: its ``syntax``, handed the text, the reason and the index, or its
                ``bound``.
            TypeError: if the text is no ``str``.
        """
        check_str(text)
        size = str.__len__(text)
        found = self._scan(text, 0, size)
        if isinstance(found, SyntaxFault):
            raise self._write_refusal.syntax(text, self, found.reason, found.at)
        if isinstance(found, BoundFault):
            raise self._write_refusal.bound(
                text, self, found.constraint, self._bounds.of(found.constraint)
            )
        return cut(text, 0, size)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of a ``str``."""
        check_str(text)
        return self.is_valid(text)

    # What the reads and the writes share.

    def _scan(self, text: Text, start: int, end: int) -> Any:
        found = scan_date(text, start, end)
        if isinstance(found, SyntaxFault):
            return found
        broken = self._bounds.broken(found)
        return found if broken is None else BoundFault(broken)

    def _refused(self, text: str | Octets, start: int, end: int, fault: Any) -> Exception:
        if isinstance(fault, SyntaxFault):
            return self._read_refusal.syntax(text, start, end, self, fault.reason, fault.at)  # type: ignore[no-any-return]
        return self._read_refusal.bound(  # type: ignore[no-any-return]
            text, start, end, self, fault.constraint, self._bounds.of(fault.constraint)
        )

    def _write(self, fields: tuple[int, int, int]) -> str:
        broken = self._bounds.broken(fields)
        if broken is not None:
            raise self._write_refusal.bound(
                date_text(*fields), self, broken, self._bounds.of(broken)
            )
        return date_text(*fields)

    def _key(self) -> tuple[object, ...]:
        return (*self._bounds.values, self._read_refusal, self._write_refusal)

    def _given(self) -> dict[str, Any]:
        return self._bounds.given() | self._refusals()


def _clock_fields(
    hour: object,
    minute: object,
    second: object,
    nanosecond: object,
    offset_minutes: object,
    unknown_offset: object,
) -> tuple[int, int, int, int, int, bool]:
    """The parts of a time to write, which make a time: as ``OffsetTime`` judges them."""
    return check_clock(hour, minute, second, nanosecond, offset_minutes, unknown_offset)


def _time_key(time: OffsetTime) -> int:
    return utc_time_of_day(
        time.hour, time.minute, time.second, time.nanosecond, time.offset_minutes
    )


def _date_time_key(value: OffsetDateTime) -> int:
    return value.epoch_nanoseconds()


class _Offset(_Format):
    """What a time's format and a date-time's share: the fraction, the bounds, the reading of Z."""

    __slots__ = ()

    _bounds: Bounds
    _digits: int
    _z_reading: ZReading

    def _judged(self, nanosecond: int, key: int) -> Constraint | None:
        if nanosecond % STEPS[self._digits] != 0:
            return "FRACTION_DIGITS"
        return self._bounds.broken(key)

    def _refused(self, text: str | Octets, start: int, end: int, fault: Any) -> Exception:
        refusal = self._read_refusal
        if isinstance(fault, SyntaxFault):
            return refusal.syntax(text, start, end, self, fault.reason, fault.at)  # type: ignore[no-any-return]
        if isinstance(fault, LimitFault):
            return refusal.limit(text, start, end, self, fault.limit, fault.bound, fault.at)  # type: ignore[no-any-return]
        if fault.constraint == "FRACTION_DIGITS":
            return refusal.fraction_digits(text, start, end, self, self._digits)  # type: ignore[no-any-return]
        return refusal.bound(  # type: ignore[no-any-return]
            text, start, end, self, fault.constraint, self._bounds.of(fault.constraint)
        )

    def _write_refused(self, text: str, broken: Constraint) -> Exception:
        if broken == "FRACTION_DIGITS":
            return self._write_refusal.fraction_digits(text, self, self._digits)  # type: ignore[no-any-return]
        return self._write_refusal.bound(text, self, broken, self._bounds.of(broken))  # type: ignore[no-any-return]

    def _write_str(self, text: str) -> str:
        check_str(text)
        size = str.__len__(text)
        found = self._scan(text, 0, size)
        if isinstance(found, SyntaxFault):
            raise self._write_refusal.syntax(text, self, found.reason, found.at)
        if isinstance(found, LimitFault):
            raise self._write_refusal.limit(text, self, found.limit, found.bound, found.at)
        if isinstance(found, BoundFault):
            raise self._write_refused(text, found.constraint)
        return cut(text, 0, size)

    def _offset_given(self) -> dict[str, Any]:
        given = self._bounds.given()
        if self._digits != 9:
            given["fraction_digits"] = self._digits
        if self._z_reading != "rfc9557":
            given["z_reading"] = self._z_reading
        return given | self._refusals()

    def _key(self) -> tuple[object, ...]:
        return (
            *self._bounds.values,
            self._digits,
            self._z_reading,
            self._read_refusal,
            self._write_refusal,
        )


_OFFSET_READS = ("syntax", "bound", "fraction_digits", "limit")


@final
class TimeFormat(_Offset):
    """
    Reads a time of day with its offset, RFC 3339 section 5.6's ``full-time``, and writes it, under
    one set of options: ``HH:MM:SS``, a fraction of one to nine digits where a ``.`` follows, and
    ``Z``, ``z`` or ``+HH:MM`` or ``-HH:MM``, the offset to ``23:59``. Second 60 is refused, as a
    leap second, and ten fraction digits or more as a limit. It is immutable, holds nothing of a
    read, and may be shared between threads as freely as the refusals it is made with.

    A read takes a ``str`` or octets, and ``pos`` and ``endpos``, as ``DateFormat``'s do. A bound
    is an ``OffsetTime``, judged by the order of ``compare_times``, the time of day at UTC, so that
    a time level with the bound is at it. ``fraction_digits`` admits a fraction that is a whole
    number of 10^-n seconds, n from 0 to 9; 9, which admits every fraction, is held as unset.

    ``z_reading`` says how ``Z`` is read and written: ``"rfc9557"``, the default, reads ``Z``, ``z``
    and ``-00:00`` as the unknown offset and ``+00:00`` as a known 0, and writes the unknown offset
    ``Z``; ``"rfc3339"`` reads ``Z``, ``z`` and ``+00:00`` as a known 0 and ``-00:00`` as the
    unknown offset, and writes a known 0 ``Z``. It is no constraint: it refuses no text, and no
    bound's answer moves. A value does not keep it, so a text read and written by one format gives
    back what it said.

    Args:
        min: The first time admitted, an ``OffsetTime``, or None.
        exclusive_min: The time that the times admitted come after, or None.
        max: The last time admitted, or None.
        exclusive_max: The time that the times admitted come before, or None.
        fraction_digits: The most digits of a fraction that is not zero past them, or None.
        z_reading: ``"rfc9557"``, the default, or ``"rfc3339"``.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if a bound is no ``OffsetTime``, ``fraction_digits`` no ``int``, ``z_reading``
            no ``str``, or a refusal lacks a method it must have.
        ValueError: if the bounds admit nothing as ``DateFormat``'s do, ``fraction_digits`` is
            outside 0 to 9, or ``z_reading`` is neither name.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``TimeFormat`` raises in place of a value for a text it refuses, as a
        ``DateFormat``'s is: handed the text as given, the range, the format, then why.
        """

        def syntax(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "TimeFormat",
            reason: DateTimeReason,
            index: int,
            /,
        ) -> Exception:
            """The exception for a range that is no time."""
            ...

        def bound(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "TimeFormat",
            constraint: Constraint,
            bound: OffsetTime,
            /,
        ) -> Exception:
            """The exception for a time that a bound refuses, and the bound."""
            ...

        def fraction_digits(
            self, text: str | Octets, pos: int, endpos: int, fmt: "TimeFormat", bound: int, /
        ) -> Exception:
            """The exception for a fraction of more digits than ``bound``, the format's
            ``fraction_digits``: the constraint ``'FRACTION_DIGITS'``."""
            ...

        def limit(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "TimeFormat",
            limit: Limit,
            bound: int,
            index: int,
            /,
        ) -> Exception:
            """The exception for a time past a limit that no option moves: a fraction of more
            than nine digits, at the tenth."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``TimeFormat`` raises in place of a text it refuses, as a
        ``DateFormat``'s is. ``syntax`` and ``limit`` are reached by ``write_str`` alone. No part
        of a time lacks a text, so it has no ``unwritable``.
        """

        def syntax(
            self, text: str, fmt: "TimeFormat", reason: DateTimeReason, index: int, /
        ) -> Exception:
            """The exception for a text to write as given that the format's read refuses."""
            ...

        def bound(
            self, text: str, fmt: "TimeFormat", constraint: Constraint, bound: OffsetTime, /
        ) -> Exception:
            """The exception for a time, or a text, that a bound refuses."""
            ...

        def fraction_digits(self, text: str, fmt: "TimeFormat", bound: int, /) -> Exception:
            """The exception for a time, or a text, of more fraction digits than ``bound``."""
            ...

        def limit(
            self, text: str, fmt: "TimeFormat", limit: Limit, bound: int, index: int, /
        ) -> Exception:
            """The exception for a text to write as given past a limit."""
            ...

    STANDARD: ClassVar["TimeFormat"]
    """The format of no option: RFC 3339's form, ``Z`` read as RFC 9557 reads it."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read: a ``DateTimeSyntaxError``, a ``DateTimeConstraintError``
    or a ``DateTimeLimitError``, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write, holding nothing of the value."""

    __slots__ = ("_bounds", "_digits", "_read_refusal", "_write_refusal", "_z_reading")

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        min: OffsetTime | None = None,
        exclusive_min: OffsetTime | None = None,
        max: OffsetTime | None = None,
        exclusive_max: OffsetTime | None = None,
        fraction_digits: int | None = None,
        z_reading: ZReading = "rfc9557",
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        bounds = Bounds(OffsetTime, _time_key, (min, exclusive_min, max, exclusive_max))
        most = digits(fraction_digits)
        reading = z_reading_of(z_reading)
        read, write = _refusals(
            TimeFormat,
            read_refusal,
            write_refusal,
            _OFFSET_READS,
            ("syntax", "bound", "fraction_digits", "limit"),
        )
        _set(
            self,
            _bounds=bounds,
            _digits=most,
            _z_reading=reading,
            _read_refusal=read,
            _write_refusal=write,
        )

    @property
    def min(self) -> OffsetTime | None:
        """The first time admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> OffsetTime | None:
        """The time that the times admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> OffsetTime | None:
        """The last time admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> OffsetTime | None:
        """The time that the times admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    @property
    def fraction_digits(self) -> int:
        """The most digits of a fraction that the format admits: 9 where none was set."""
        return self._digits

    @property
    def z_reading(self) -> ZReading:
        """How the format reads and writes ``Z``: ``"rfc9557"``, the default, or ``"rfc3339"``."""
        return self._z_reading

    # The reads.

    def read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> OffsetTime:
        """
        The time that the text, or the range of it, is, its offset as written.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``DateTimeSyntaxError``, a ``DateTimeConstraintError`` or a
                ``DateTimeLimitError``.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        return OffsetTime._of(*self._read(text, pos, endpos))

    def try_read(
        self, text: str | Octets, /, pos: int = 0, endpos: int = _END
    ) -> OffsetTime | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        found = self._try(text, pos, endpos)
        return None if found is None else OffsetTime._of(*found)

    def read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str:
        """The text, or the range of it, as it was given, judged as ``read`` judges
        it, a plain ``str``."""
        return self._read_str(text, pos, endpos)

    def try_read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        return self._try_read_str(text, pos, endpos)

    def read_value(
        self,
        text: str | Octets,
        value: Callable[[int, int, int, int, int, bool], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T:
        """
        What ``value`` makes of the time's fields, handed by position: ``hour``, ``minute``,
        ``second``, ``nanosecond``, ``offset_minutes`` as written and ``unknown_offset``, by the
        format's reading of ``Z``. It is called once, after the whole text is judged.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if ``value`` answers None, the text is neither a ``str`` nor octets, or an
                index is no ``int``.
        """
        answer = value(*self._read(text, pos, endpos))
        made(answer)
        return answer

    def try_read_value(
        self,
        text: str | Octets,
        value: Callable[[int, int, int, int, int, bool], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        found = self._try(text, pos, endpos)
        if found is None:
            return None
        answer = value(*found)
        made(answer)
        return answer

    def is_valid(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether a read of the text, or the range of it, would answer, and not refuse it."""
        return not _is_fault(self._judge(text, pos, endpos)[0])

    # The writes.

    def write(self, time: OffsetTime, /) -> str:
        """
        The text of the time under the format's reading of ``Z``, a fraction in the fewest digits,
        which a read of this format reads back to an equal time.

        Raises:
            Exception: what the format's ``write_refusal`` answers, by default a
                ``DateTimeConstraintError``, where ``fraction_digits`` or a bound refuses it.
            TypeError: if ``time`` is no ``OffsetTime``.
        """
        if type(time) is not OffsetTime:
            raise TypeError(f"the time must be an OffsetTime, not {type(time).__name__}")
        return self._write(time._key())

    def is_writable(self, time: OffsetTime, /) -> bool:
        """Whether ``write`` writes the time, and does not refuse it."""
        if type(time) is not OffsetTime:
            raise TypeError(f"the time must be an OffsetTime, not {type(time).__name__}")
        return self._fields_broken(time._key()) is None

    def write_value(
        self,
        hour: int,
        minute: int,
        second: int,
        nanosecond: int,
        offset_minutes: int,
        unknown_offset: bool,
        /,
    ) -> str:
        """
        The text of a time's fields, as ``read_value`` hands them.

        Raises:
            Exception: what the format's ``write_refusal`` answers, as ``write``'s.
            TypeError: if a field is no ``int``, or ``unknown_offset`` no ``bool``.
            ValueError: if the fields make no time, as ``OffsetTime`` refuses them.
        """
        fields = _clock_fields(hour, minute, second, nanosecond, offset_minutes, unknown_offset)
        return self._write(fields)

    def is_writable_value(
        self,
        hour: int,
        minute: int,
        second: int,
        nanosecond: int,
        offset_minutes: int,
        unknown_offset: bool,
        /,
    ) -> bool:
        """Whether ``write_value`` writes the fields: false where it would raise a
        ``ValueError`` of its own. A wrong type raises."""
        fields = clock_fields(hour, minute, second, nanosecond, offset_minutes, unknown_offset)
        return clock_fault(fields) is None and self._fields_broken(fields) is None

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse
                the text.
            TypeError: if the text is no ``str``.
        """
        return self._write_str(text)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of a ``str``."""
        check_str(text)
        return self.is_valid(text)

    # What the reads and the writes share.

    def _scan(self, text: Text, start: int, end: int) -> Any:
        found = scan_time(text, start, end, self._z_reading == "rfc9557")
        if isinstance(found, SyntaxFault | LimitFault):
            return found
        broken = self._fields_broken(found)
        return found if broken is None else BoundFault(broken)

    def _fields_broken(self, fields: tuple[int, int, int, int, int, bool]) -> Constraint | None:
        hour, minute, second, nanosecond, offset, _ = fields
        return self._judged(nanosecond, utc_time_of_day(hour, minute, second, nanosecond, offset))

    def _write(self, fields: tuple[int, int, int, int, int, bool]) -> str:
        broken = self._fields_broken(fields)
        text = time_text(*fields, self._z_reading)
        if broken is not None:
            raise self._write_refused(text, broken)
        return text

    def _given(self) -> dict[str, Any]:
        return self._offset_given()


def _date_time_fields(
    year: object,
    month: object,
    day: object,
    hour: object,
    minute: object,
    second: object,
    nanosecond: object,
    offset_minutes: object,
    unknown_offset: object,
) -> tuple[int, int, int, int, int, int, int, int, bool]:
    """The parts of a date-time to write, which make one but perhaps for its year."""
    date = _date_fields(year, month, day)
    clock = _clock_fields(hour, minute, second, nanosecond, offset_minutes, unknown_offset)
    return (*date, *clock)


@final
class DateTimeFormat(_Offset):
    """
    Reads a date-time, RFC 3339 section 5.6's ``date-time``, a date, ``T`` or ``t``, and a time
    with its offset, and writes it with ``T`` and ``Z`` in upper case, under one set of options, as
    ``DateFormat`` and ``TimeFormat`` read and write their parts. A bound is an
    ``OffsetDateTime``, judged by the instant, the order of ``compare_date_times``.
    ``fraction_digits`` and ``z_reading`` are a ``TimeFormat``'s.

    Args:
        min: The first date-time admitted, an ``OffsetDateTime``, or None.
        exclusive_min: The date-time that those admitted come after, or None.
        max: The last date-time admitted, or None.
        exclusive_max: The date-time that those admitted come before, or None.
        fraction_digits: The most digits of a fraction that is not zero past them, or None.
        z_reading: ``"rfc9557"``, the default, or ``"rfc3339"``.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if a bound is no ``OffsetDateTime``, or an option or a refusal is as
            ``TimeFormat`` refuses it.
        ValueError: as ``TimeFormat`` refuses its options.
    """

    class ReadRefusal(Protocol):
        """What a read of a ``DateTimeFormat`` raises, as a ``TimeFormat``'s is."""

        def syntax(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "DateTimeFormat",
            reason: DateTimeReason,
            index: int,
            /,
        ) -> Exception:
            """The exception for a range that is no date-time."""
            ...

        def bound(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "DateTimeFormat",
            constraint: Constraint,
            bound: OffsetDateTime,
            /,
        ) -> Exception:
            """The exception for a date-time that a bound refuses, and the bound."""
            ...

        def fraction_digits(
            self, text: str | Octets, pos: int, endpos: int, fmt: "DateTimeFormat", bound: int, /
        ) -> Exception:
            """The exception for a fraction of more digits than ``bound``."""
            ...

        def limit(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "DateTimeFormat",
            limit: Limit,
            bound: int,
            index: int,
            /,
        ) -> Exception:
            """The exception for a date-time past a limit that no option moves."""
            ...

    class WriteRefusal(Protocol):
        """What a write of a ``DateTimeFormat`` raises, as a ``TimeFormat``'s is, and
        ``unwritable`` for parts whose year the form cannot write."""

        def syntax(
            self, text: str, fmt: "DateTimeFormat", reason: DateTimeReason, index: int, /
        ) -> Exception:
            """The exception for a text to write as given that the format's read refuses."""
            ...

        def bound(
            self,
            text: str,
            fmt: "DateTimeFormat",
            constraint: Constraint,
            bound: OffsetDateTime,
            /,
        ) -> Exception:
            """The exception for a date-time, or a text, that a bound refuses."""
            ...

        def fraction_digits(self, text: str, fmt: "DateTimeFormat", bound: int, /) -> Exception:
            """The exception for a date-time, or a text, of more fraction digits than
            ``bound``."""
            ...

        def limit(
            self, text: str, fmt: "DateTimeFormat", limit: Limit, bound: int, index: int, /
        ) -> Exception:
            """The exception for a text to write as given past a limit."""
            ...

        def unwritable(self, fmt: "DateTimeFormat", reason: DateTimeTextReason, /) -> Exception:
            """The exception for parts that the form has no text for: ``'YEAR'``, a year
            outside 0000 to 9999."""
            ...

    STANDARD: ClassVar["DateTimeFormat"]
    """The format of no option: RFC 3339's form, ``Z`` read as RFC 9557 reads it."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write, holding nothing of the value."""

    __slots__ = ("_bounds", "_digits", "_read_refusal", "_write_refusal", "_z_reading")

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        min: OffsetDateTime | None = None,
        exclusive_min: OffsetDateTime | None = None,
        max: OffsetDateTime | None = None,
        exclusive_max: OffsetDateTime | None = None,
        fraction_digits: int | None = None,
        z_reading: ZReading = "rfc9557",
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        bounds = Bounds(OffsetDateTime, _date_time_key, (min, exclusive_min, max, exclusive_max))
        most = digits(fraction_digits)
        reading = z_reading_of(z_reading)
        read, write = _refusals(
            DateTimeFormat,
            read_refusal,
            write_refusal,
            _OFFSET_READS,
            ("syntax", "bound", "fraction_digits", "limit", "unwritable"),
        )
        _set(
            self,
            _bounds=bounds,
            _digits=most,
            _z_reading=reading,
            _read_refusal=read,
            _write_refusal=write,
        )

    @property
    def min(self) -> OffsetDateTime | None:
        """The first date-time admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> OffsetDateTime | None:
        """The date-time that those admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> OffsetDateTime | None:
        """The last date-time admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> OffsetDateTime | None:
        """The date-time that those admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    @property
    def fraction_digits(self) -> int:
        """The most digits of a fraction that the format admits: 9 where none was set."""
        return self._digits

    @property
    def z_reading(self) -> ZReading:
        """How the format reads and writes ``Z``: ``"rfc9557"``, the default, or ``"rfc3339"``."""
        return self._z_reading

    # The reads.

    def read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> OffsetDateTime:
        """
        The date-time that the text, or the range of it, is, its offset as written.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``DateTimeSyntaxError``, a ``DateTimeConstraintError`` or a
                ``DateTimeLimitError``.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        return OffsetDateTime._of(*self._read(text, pos, endpos))

    def try_read(
        self, text: str | Octets, /, pos: int = 0, endpos: int = _END
    ) -> OffsetDateTime | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        found = self._try(text, pos, endpos)
        return None if found is None else OffsetDateTime._of(*found)

    def read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str:
        """The text, or the range of it, as it was given, judged as ``read``
        judges it, a plain ``str``."""
        return self._read_str(text, pos, endpos)

    def try_read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        return self._try_read_str(text, pos, endpos)

    def read_value(
        self,
        text: str | Octets,
        value: Callable[[int, int, int, int, int, int, int, int, bool], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T:
        """
        What ``value`` makes of the date-time's fields, handed by position: ``year``, ``month``,
        ``day``, then a ``TimeFormat``'s six. It is called once, after the whole text is judged.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if ``value`` answers None, the text is neither a ``str`` nor octets, or an
                index is no ``int``.
        """
        answer = value(*self._read(text, pos, endpos))
        made(answer)
        return answer

    def try_read_value(
        self,
        text: str | Octets,
        value: Callable[[int, int, int, int, int, int, int, int, bool], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        found = self._try(text, pos, endpos)
        if found is None:
            return None
        answer = value(*found)
        made(answer)
        return answer

    def is_valid(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether a read of the text, or the range of it, would answer, and not refuse it."""
        return not _is_fault(self._judge(text, pos, endpos)[0])

    # The writes.

    def write(self, date_time: OffsetDateTime, /) -> str:
        """
        The text of the date-time under the format's reading of ``Z``, which a read of this format
        reads back to an equal date-time.

        Raises:
            Exception: what the format's ``write_refusal`` answers, by default a
                ``DateTimeConstraintError``, where ``fraction_digits`` or a bound refuses it.
            TypeError: if ``date_time`` is no ``OffsetDateTime``.
        """
        if type(date_time) is not OffsetDateTime:
            raise TypeError(
                f"the date-time must be an OffsetDateTime, not {type(date_time).__name__}"
            )
        return self._write(date_time._key())

    def is_writable(self, date_time: OffsetDateTime, /) -> bool:
        """Whether ``write`` writes the date-time, and does not refuse it."""
        if type(date_time) is not OffsetDateTime:
            raise TypeError(
                f"the date-time must be an OffsetDateTime, not {type(date_time).__name__}"
            )
        return self._fields_broken(date_time._key()) is None

    def write_value(
        self,
        year: int,
        month: int,
        day: int,
        hour: int,
        minute: int,
        second: int,
        nanosecond: int,
        offset_minutes: int,
        unknown_offset: bool,
        /,
    ) -> str:
        """
        The text of a date-time's fields, as ``read_value`` hands them.

        Raises:
            Exception: what the format's ``write_refusal`` answers: its ``unwritable``, by default
                a ``DateTimeTextError`` of ``'YEAR'``, where the year is outside 0000 to 9999;
                then as ``write``'s.
            TypeError: if a field is no ``int``, or ``unknown_offset`` no ``bool``.
            ValueError: if the fields make no date-time but for its year.
        """
        fields = _date_time_fields(
            year, month, day, hour, minute, second, nanosecond, offset_minutes, unknown_offset
        )
        if not _within_years(fields[0]):
            raise self._write_refusal.unwritable(self, "YEAR")
        return self._write(fields)

    def is_writable_value(
        self,
        year: int,
        month: int,
        day: int,
        hour: int,
        minute: int,
        second: int,
        nanosecond: int,
        offset_minutes: int,
        unknown_offset: bool,
        /,
    ) -> bool:
        """Whether ``write_value`` writes the fields: false where it would raise a
        ``ValueError`` of its own. A wrong type raises."""
        date = date_fields(year, month, day)
        clock = clock_fields(hour, minute, second, nanosecond, offset_minutes, unknown_offset)
        if calendar_fault(date) is not None or clock_fault(clock) is not None:
            return False
        return _within_years(date[0]) and self._fields_broken((*date, *clock)) is None

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse
                the text.
            TypeError: if the text is no ``str``.
        """
        return self._write_str(text)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of a ``str``."""
        check_str(text)
        return self.is_valid(text)

    # What the reads and the writes share.

    def _scan(self, text: Text, start: int, end: int) -> Any:
        found = scan_date_time(text, start, end, self._z_reading == "rfc9557")
        if isinstance(found, SyntaxFault | LimitFault):
            return found
        broken = self._fields_broken(found)
        return found if broken is None else BoundFault(broken)

    def _fields_broken(
        self, fields: tuple[int, int, int, int, int, int, int, int, bool]
    ) -> Constraint | None:
        return self._judged(fields[6], epoch_nanoseconds(*fields[:8]))

    def _write(self, fields: tuple[int, int, int, int, int, int, int, int, bool]) -> str:
        broken = self._fields_broken(fields)
        text = date_time_text(*fields, self._z_reading)
        if broken is not None:
            raise self._write_refused(text, broken)
        return text

    def _given(self) -> dict[str, Any]:
        return self._offset_given()


class _Span(_Format):
    """What a duration's format and a period's share: the lengths, the bounds and the step."""

    __slots__ = ()

    _bounds: Bounds
    _least: int
    _most: int
    _multiple: int | None

    def _length(self, text: Text, start: int, end: int) -> LengthFault | None:
        if is_shorter_than_code_points(text, self._least, start, end):
            return LengthFault("MIN_LENGTH", self._least)
        if is_longer_than_code_points(text, self._most, start, end):
            return LengthFault("MAX_LENGTH", self._most)
        return None

    def _count_broken(self, count: int) -> Constraint | None:
        """The option the count breaks, ``fraction_digits`` first where it has one."""
        broken = self._bounds.broken(count)
        if broken is not None:
            return broken
        if self._multiple is not None and count % self._multiple != 0:
            return "MULTIPLE_OF"
        return None

    def _figure(self, constraint: Constraint) -> int:
        return self._least if constraint == "MIN_LENGTH" else self._most

    def _bound_of(self, constraint: Constraint) -> Any:
        raise NotImplementedError

    def _refused(self, text: str | Octets, start: int, end: int, fault: Any) -> Exception:
        refusal = self._read_refusal
        if isinstance(fault, SyntaxFault):
            return refusal.syntax(text, start, end, self, fault.reason, fault.at)  # type: ignore[no-any-return]
        if isinstance(fault, LimitFault):
            return refusal.limit(text, start, end, self, fault.limit, fault.bound, fault.at)  # type: ignore[no-any-return]
        if isinstance(fault, LengthFault):
            count = _code_points(text, start, end)
            return refusal.length(text, start, end, self, fault.constraint, count, fault.bound)  # type: ignore[no-any-return]
        if fault.constraint == "FRACTION_DIGITS":
            return refusal.fraction_digits(text, start, end, self, self._fraction_digits())  # type: ignore[no-any-return]
        return refusal.bound(  # type: ignore[no-any-return]
            text, start, end, self, fault.constraint, self._bound_of(fault.constraint)
        )

    def _fraction_digits(self) -> int:
        raise NotImplementedError

    def _write_refused(self, text: str, broken: Constraint) -> Exception:
        if broken == "FRACTION_DIGITS":
            return self._write_refusal.fraction_digits(text, self, self._fraction_digits())  # type: ignore[no-any-return]
        return self._write_refusal.bound(text, self, broken, self._bound_of(broken))  # type: ignore[no-any-return]

    def _write_text(self, text: str, broken: Constraint | None) -> str:
        """The text of a count within the form, held to the lengths, then to the options."""
        size = str.__len__(text)
        if size < self._least:
            raise self._write_refusal.length(self, "MIN_LENGTH", size, self._least)
        if size > self._most:
            raise self._write_refusal.length(self, "MAX_LENGTH", size, self._most)
        if broken is not None:
            raise self._write_refused(text, broken)
        return text

    def _writable_text(self, text: str, broken: Constraint | None) -> bool:
        return self._least <= str.__len__(text) <= self._most and broken is None

    def _write_str(self, text: str) -> str:
        check_str(text)
        size = str.__len__(text)
        found = self._scan(text, 0, size)
        if isinstance(found, SyntaxFault):
            raise self._write_refusal.syntax(text, self, found.reason, found.at)
        if isinstance(found, LimitFault):
            raise self._write_refusal.limit(text, self, found.limit, found.bound, found.at)
        if isinstance(found, LengthFault):
            count = _code_points(text, 0, size)
            raise self._write_refusal.length(self, found.constraint, count, found.bound)
        if isinstance(found, BoundFault):
            raise self._write_refused(text, found.constraint)
        return cut(text, 0, size)

    def _span_given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._most != _DEFAULT_MAX_LENGTH:
            given["max_length"] = self._most
        if self._least != 0:
            given["min_length"] = self._least
        return given | self._bounds.given()


_SPAN_READS = ("syntax", "length", "bound", "limit")
_SPAN_WRITES = ("syntax", "length", "bound", "limit", "unwritable")


@final
class DurationFormat(_Span):
    """
    Reads a duration, XML Schema 1.1 Part 2 section 3.4.27's ``dayTimeDuration`` with RFC 3339
    Appendix A's ``dur-week``, and writes it, under one set of options: an optional ``-``, ``P``,
    then a week alone, or a day and a time part, or a time part alone, ``T`` and hours, minutes and
    seconds in that order, the seconds alone with a fraction of one to nine digits. A component may
    be left out whatever follows it (``PT1H1S``), the week stands alone, and ``P1DT`` is refused.
    Letters are upper case. A magnitude past 2^63 - 1 nanoseconds is refused as a limit. It is
    immutable, holds nothing of a read, and may be shared between threads as freely as the
    refusals it is made with.

    ``max_length`` and ``min_length`` count the code points of the text, of octets each maximal
    subpart of a sequence that is no UTF-8 one, and are judged before any character is read: a text
    of a length they refuse is refused whatever else is wrong with it. ``max_length`` is 64 where
    it is not set, and 512 is the most it can be; ``min_length`` is 0. A bound is a ``Duration``.
    ``multiple_of`` admits a magnitude that is a whole multiple of it, which is above 0; one
    nanosecond, which admits every value, is held as unset. ``fraction_digits`` is a
    ``TimeFormat``'s.

    A write answers the text in hours, minutes and seconds, hours carrying every day and week and
    ``PT0S`` for zero, and is held to the lengths as a read is: ``P1D`` read under a ``max_length``
    of 3 is written ``PT24H``, which that format refuses.

    Args:
        max_length: The most code points, or None.
        min_length: The fewest, or None.
        min: The first duration admitted, or None.
        exclusive_min: The duration that those admitted come after, or None.
        max: The last duration admitted, or None.
        exclusive_max: The duration that those admitted come before, or None.
        fraction_digits: The most digits of a fraction that is not zero past them, or None.
        multiple_of: The step, or None.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if an option is of a wrong type, a ``bool`` for a number among them, or a
            refusal lacks a method it must have.
        ValueError: where ``min_length`` is below 0, ``max_length`` is 0, below 0 or above 512,
            ``min_length`` is above the ``max_length``, set or by default, the bounds admit
            nothing as ``DateFormat``'s do, ``multiple_of`` is not above 0 or ``fraction_digits``
            is outside 0 to 9.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``DurationFormat`` raises in place of a value for a text it refuses, as a
        ``DateFormat``'s is, and ``length`` for a text of a length the format refuses, handed the
        constraint, the text's code points, counted only then, and the bound in force.
        """

        def syntax(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "DurationFormat",
            reason: SpanReason,
            index: int,
            /,
        ) -> Exception:
            """The exception for a range that is no duration."""
            ...

        def length(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "DurationFormat",
            constraint: Constraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The exception for a range of a length the format refuses, judged first."""
            ...

        def bound(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "DurationFormat",
            constraint: Constraint,
            bound: Duration,
            /,
        ) -> Exception:
            """The exception for a duration that a bound or the step refuses, and it."""
            ...

        def fraction_digits(
            self, text: str | Octets, pos: int, endpos: int, fmt: "DurationFormat", bound: int, /
        ) -> Exception:
            """The exception for a fraction of more digits than ``bound``."""
            ...

        def limit(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "DurationFormat",
            limit: Limit,
            bound: int,
            index: int,
            /,
        ) -> Exception:
            """The exception for a duration past a limit that no option moves: a fraction of more
            than nine digits, or a magnitude past 2^63 - 1 nanoseconds."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``DurationFormat`` raises in place of a text it refuses, as a
        ``DateFormat``'s is. ``length`` is handed no text: the constraint, the code points the
        text would be of, and the bound. ``unwritable``, of ``write_int`` and ``write_value``, is
        handed nothing of the count.
        """

        def syntax(
            self, text: str, fmt: "DurationFormat", reason: SpanReason, index: int, /
        ) -> Exception:
            """The exception for a text to write as given that the format's read refuses."""
            ...

        def length(
            self, fmt: "DurationFormat", constraint: Constraint, count: int, bound: int, /
        ) -> Exception:
            """The exception for a write whose text is of a length the format refuses."""
            ...

        def bound(
            self, text: str, fmt: "DurationFormat", constraint: Constraint, bound: Duration, /
        ) -> Exception:
            """The exception for a duration, or a text, that a bound or the step refuses."""
            ...

        def fraction_digits(self, text: str, fmt: "DurationFormat", bound: int, /) -> Exception:
            """The exception for a duration, or a text, of more fraction digits than ``bound``."""
            ...

        def limit(
            self, text: str, fmt: "DurationFormat", limit: Limit, bound: int, index: int, /
        ) -> Exception:
            """The exception for a text to write as given past a limit."""
            ...

        def unwritable(self, fmt: "DurationFormat", reason: SpanTextReason, /) -> Exception:
            """The exception for a count the library has no text for: ``'MAGNITUDE'``."""
            ...

    STANDARD: ClassVar["DurationFormat"]
    """The format of no option: 64 code points at most, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read: a ``SpanSyntaxError``, a ``SpanConstraintError`` or a
    ``SpanLimitError``, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write: those of a read, and a ``SpanTextError``, holding
    nothing of the value."""

    __slots__ = (
        "_bounds",
        "_digits",
        "_least",
        "_most",
        "_multiple",
        "_read_refusal",
        "_step",
        "_write_refusal",
    )

    _digits: int
    _step: Duration | None

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        max_length: int | None = None,
        min_length: int | None = None,
        min: Duration | None = None,
        exclusive_min: Duration | None = None,
        max: Duration | None = None,
        exclusive_max: Duration | None = None,
        fraction_digits: int | None = None,
        multiple_of: Duration | None = None,
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        least, most = lengths(min_length, max_length)
        bounds = Bounds(Duration, _nanoseconds_of, (min, exclusive_min, max, exclusive_max))
        if multiple_of is not None:
            if type(multiple_of) is not Duration:
                raise TypeError(f"multiple_of must be a Duration, not {type(multiple_of).__name__}")
            if multiple_of.nanoseconds <= 0:
                raise ValueError("multiple_of is not above 0")
        most_digits = digits(fraction_digits)
        read, write = _refusals(
            DurationFormat,
            read_refusal,
            write_refusal,
            (*_SPAN_READS, "fraction_digits"),
            (*_SPAN_WRITES, "fraction_digits"),
        )
        # A step of one nanosecond admits every value, as no step does: it is held as none.
        step = None if multiple_of is None or multiple_of.nanoseconds == 1 else multiple_of
        _set(
            self,
            _least=least,
            _most=most,
            _bounds=bounds,
            _digits=most_digits,
            _step=step,
            _multiple=None if step is None else step.nanoseconds,
            _read_refusal=read,
            _write_refusal=write,
        )

    @property
    def max_length(self) -> int:
        """The most code points that the format admits: 64 where none was set."""
        return self._most

    @property
    def min_length(self) -> int:
        """The fewest code points that the format admits: 0 where none was set."""
        return self._least

    @property
    def min(self) -> Duration | None:
        """The first duration admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> Duration | None:
        """The duration that those admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> Duration | None:
        """The last duration admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> Duration | None:
        """The duration that those admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    @property
    def fraction_digits(self) -> int:
        """The most digits of a fraction that the format admits: 9 where none was set."""
        return self._digits

    @property
    def multiple_of(self) -> Duration | None:
        """The step that a magnitude is a whole multiple of, or None."""
        return self._step

    # The reads.

    def read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> Duration:
        """
        The duration that the text, or the range of it, is.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``SpanSyntaxError``, a ``SpanConstraintError`` or a ``SpanLimitError``.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        return Duration._of(self._read(text, pos, endpos))

    def try_read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> Duration | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        found = self._try(text, pos, endpos)
        return None if found is None else Duration._of(found)

    def read_int(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> int:
        """
        The duration's signed count of nanoseconds, as ``read`` reads it.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        nanoseconds: int = self._read(text, pos, endpos)
        return nanoseconds

    def try_read_int(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> int | None:
        """As ``read_int``, with None in place of a refusal. A wrong type raises."""
        nanoseconds: int | None = self._try(text, pos, endpos)
        return nanoseconds

    def read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str:
        """The text, or the range of it, as it was given, judged as ``read`` judges it,
        a plain ``str``."""
        return self._read_str(text, pos, endpos)

    def try_read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        return self._try_read_str(text, pos, endpos)

    def read_value(
        self, text: str | Octets, value: Callable[[int], T], /, pos: int = 0, endpos: int = _END
    ) -> T:
        """
        What ``value`` makes of the duration's one field, ``nanoseconds``, the signed count. It is
        called once, after the whole text is judged.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if ``value`` answers None, the text is neither a ``str`` nor octets, or an
                index is no ``int``.
        """
        answer = value(self._read(text, pos, endpos))
        made(answer)
        return answer

    def try_read_value(
        self, text: str | Octets, value: Callable[[int], T], /, pos: int = 0, endpos: int = _END
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        found = self._try(text, pos, endpos)
        if found is None:
            return None
        answer = value(found)
        made(answer)
        return answer

    def is_valid(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether a read of the text, or the range of it, would answer, and not refuse it."""
        return not _is_fault(self._judge(text, pos, endpos)[0])

    # The writes.

    def write(self, duration: Duration, /) -> str:
        """
        The text of the duration, which a read of this format reads back to an equal duration.

        Raises:
            Exception: what the format's ``write_refusal`` answers, by default a
                ``SpanConstraintError``, where the lengths or the options refuse it.
            TypeError: if ``duration`` is no ``Duration``.
        """
        if type(duration) is not Duration:
            raise TypeError(f"the duration must be a Duration, not {type(duration).__name__}")
        return self.write_int(duration.nanoseconds)

    def is_writable(self, duration: Duration, /) -> bool:
        """Whether ``write`` writes the duration, and does not refuse it."""
        if type(duration) is not Duration:
            raise TypeError(f"the duration must be a Duration, not {type(duration).__name__}")
        return self.is_writable_int(duration.nanoseconds)

    def write_int(self, nanoseconds: int, /) -> str:
        """
        The text of the duration of the signed count of nanoseconds, as ``write`` writes
        a duration, which ``read_int`` reads back to the same count.

        Raises:
            Exception: what the format's ``write_refusal`` answers: its ``unwritable``, by default
                a ``SpanTextError`` of ``'MAGNITUDE'``, where the count is past 2^63 - 1 either side
                of zero; then as ``write``'s.
            TypeError: if the count is no ``int``, which a ``bool`` is not.
        """
        count = field("nanoseconds", nanoseconds)
        if abs(count) > MAX_NANOSECONDS:
            raise self._write_refusal.unwritable(self, "MAGNITUDE")
        return self._write_text(duration_text(count), self._broken(count))

    def is_writable_int(self, nanoseconds: int, /) -> bool:
        """Whether ``write_int`` writes the count. A wrong type raises."""
        count = field("nanoseconds", nanoseconds)
        if abs(count) > MAX_NANOSECONDS:
            return False
        return self._writable_text(duration_text(count), self._broken(count))

    def write_value(self, nanoseconds: int, /) -> str:
        """The text of the field ``read_value`` hands, as ``write_int`` writes it."""
        return self.write_int(nanoseconds)

    def is_writable_value(self, nanoseconds: int, /) -> bool:
        """Whether ``write_value`` writes the field. A wrong type raises."""
        return self.is_writable_int(nanoseconds)

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse
                the text: its ``length`` is handed the count of the text's code points and no
                text.
            TypeError: if the text is no ``str``.
        """
        return self._write_str(text)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of a ``str``."""
        check_str(text)
        return self.is_valid(text)

    # What the reads and the writes share.

    def _scan(self, text: Text, start: int, end: int) -> Any:
        fault = self._length(text, start, end)
        if fault is not None:
            return fault
        found = scan_duration(text, start, end)
        if isinstance(found, SyntaxFault | LimitFault):
            return found
        broken = self._broken(found)
        return found if broken is None else BoundFault(broken)

    def _broken(self, nanoseconds: int) -> Constraint | None:
        if nanoseconds % STEPS[self._digits] != 0:
            return "FRACTION_DIGITS"
        return self._count_broken(nanoseconds)

    def _fraction_digits(self) -> int:
        return self._digits

    def _bound_of(self, constraint: Constraint) -> Any:
        return self._step if constraint == "MULTIPLE_OF" else self._bounds.of(constraint)

    def _key(self) -> tuple[object, ...]:
        return (
            self._least,
            self._most,
            *self._bounds.values,
            self._digits,
            self._step,
            self._read_refusal,
            self._write_refusal,
        )

    def _given(self) -> dict[str, Any]:
        given = self._span_given()
        if self._digits != 9:
            given["fraction_digits"] = self._digits
        if self._step is not None:
            given["multiple_of"] = self._step
        return given | self._refusals()


def _nanoseconds_of(duration: Duration) -> int:
    return duration.nanoseconds


def _months_of(period: Period) -> int:
    return period.months


@final
class PeriodFormat(_Span):
    """
    Reads a period, XML Schema 1.1 Part 2 section 3.4.26's ``yearMonthDuration``, and writes it,
    under one set of options: an optional ``-``, ``P``, then years and months, or years or months
    alone, letters in upper case. Months past 32 bits are refused as a limit. The lengths, the
    bounds and the step are a ``DurationFormat``'s, of a ``Period``; one month is held as no step.
    A write answers years and months, years carrying every twelve months, and ``P0M`` for zero.

    Args:
        max_length: The most code points, or None.
        min_length: The fewest, or None.
        min: The first period admitted, or None.
        exclusive_min: The period that those admitted come after, or None.
        max: The last period admitted, or None.
        exclusive_max: The period that those admitted come before, or None.
        multiple_of: The step, or None.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: as ``DurationFormat`` refuses its options, of a ``Period``.
        ValueError: as ``DurationFormat`` refuses its options.
    """

    class ReadRefusal(Protocol):
        """What a read of a ``PeriodFormat`` raises, as a ``DurationFormat``'s is."""

        def syntax(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "PeriodFormat",
            reason: SpanReason,
            index: int,
            /,
        ) -> Exception:
            """The exception for a range that is no period."""
            ...

        def length(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "PeriodFormat",
            constraint: Constraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The exception for a range of a length the format refuses, judged first."""
            ...

        def bound(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "PeriodFormat",
            constraint: Constraint,
            bound: Period,
            /,
        ) -> Exception:
            """The exception for a period that a bound or the step refuses, and it."""
            ...

        def limit(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "PeriodFormat",
            limit: Limit,
            bound: int,
            index: int,
            /,
        ) -> Exception:
            """The exception for a period past 32 bits of months, a limit no option moves."""
            ...

    class WriteRefusal(Protocol):
        """What a write of a ``PeriodFormat`` raises, as a ``DurationFormat``'s is."""

        def syntax(
            self, text: str, fmt: "PeriodFormat", reason: SpanReason, index: int, /
        ) -> Exception:
            """The exception for a text to write as given that the format's read refuses."""
            ...

        def length(
            self, fmt: "PeriodFormat", constraint: Constraint, count: int, bound: int, /
        ) -> Exception:
            """The exception for a write whose text is of a length the format refuses."""
            ...

        def bound(
            self, text: str, fmt: "PeriodFormat", constraint: Constraint, bound: Period, /
        ) -> Exception:
            """The exception for a period, or a text, that a bound or the step refuses."""
            ...

        def limit(
            self, text: str, fmt: "PeriodFormat", limit: Limit, bound: int, index: int, /
        ) -> Exception:
            """The exception for a text to write as given past a limit."""
            ...

        def unwritable(self, fmt: "PeriodFormat", reason: SpanTextReason, /) -> Exception:
            """The exception for a count the library has no text for: ``'MONTHS_RANGE'``."""
            ...

    STANDARD: ClassVar["PeriodFormat"]
    """The format of no option: 64 code points at most, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write, holding nothing of the value."""

    __slots__ = (
        "_bounds",
        "_least",
        "_most",
        "_multiple",
        "_read_refusal",
        "_step",
        "_write_refusal",
    )

    _step: Period | None

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        max_length: int | None = None,
        min_length: int | None = None,
        min: Period | None = None,
        exclusive_min: Period | None = None,
        max: Period | None = None,
        exclusive_max: Period | None = None,
        multiple_of: Period | None = None,
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        least, most = lengths(min_length, max_length)
        bounds = Bounds(Period, _months_of, (min, exclusive_min, max, exclusive_max))
        if multiple_of is not None:
            if type(multiple_of) is not Period:
                raise TypeError(f"multiple_of must be a Period, not {type(multiple_of).__name__}")
            if multiple_of.months <= 0:
                raise ValueError("multiple_of is not above 0")
        read, write = _refusals(
            PeriodFormat, read_refusal, write_refusal, _SPAN_READS, _SPAN_WRITES
        )
        # A step of one month admits every value, as no step does: it is held as none.
        step = None if multiple_of is None or multiple_of.months == 1 else multiple_of
        _set(
            self,
            _least=least,
            _most=most,
            _bounds=bounds,
            _step=step,
            _multiple=None if step is None else step.months,
            _read_refusal=read,
            _write_refusal=write,
        )

    @property
    def max_length(self) -> int:
        """The most code points that the format admits: 64 where none was set."""
        return self._most

    @property
    def min_length(self) -> int:
        """The fewest code points that the format admits: 0 where none was set."""
        return self._least

    @property
    def min(self) -> Period | None:
        """The first period admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> Period | None:
        """The period that those admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> Period | None:
        """The last period admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> Period | None:
        """The period that those admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    @property
    def multiple_of(self) -> Period | None:
        """The step that a magnitude is a whole multiple of, or None."""
        return self._step

    # The reads.

    def read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> Period:
        """
        The period that the text, or the range of it, is.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``SpanSyntaxError``, a ``SpanConstraintError`` or a ``SpanLimitError``.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        return Period._of(self._read(text, pos, endpos))

    def try_read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> Period | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        found = self._try(text, pos, endpos)
        return None if found is None else Period._of(found)

    def read_int(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> int:
        """
        The period's signed count of months, as ``read`` reads it.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        months: int = self._read(text, pos, endpos)
        return months

    def try_read_int(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> int | None:
        """As ``read_int``, with None in place of a refusal. A wrong type raises."""
        months: int | None = self._try(text, pos, endpos)
        return months

    def read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str:
        """The text, or the range of it, as it was given, judged as ``read`` judges it, a
        plain ``str``."""
        return self._read_str(text, pos, endpos)

    def try_read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        return self._try_read_str(text, pos, endpos)

    def read_value(
        self, text: str | Octets, value: Callable[[int], T], /, pos: int = 0, endpos: int = _END
    ) -> T:
        """
        What ``value`` makes of the period's one field, ``months``, the signed count. It is called
        once, after the whole text is judged.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if ``value`` answers None, the text is neither a ``str`` nor octets, or an
                index is no ``int``.
        """
        answer = value(self._read(text, pos, endpos))
        made(answer)
        return answer

    def try_read_value(
        self, text: str | Octets, value: Callable[[int], T], /, pos: int = 0, endpos: int = _END
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        found = self._try(text, pos, endpos)
        if found is None:
            return None
        answer = value(found)
        made(answer)
        return answer

    def is_valid(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether a read of the text, or the range of it, would answer, and not refuse it."""
        return not _is_fault(self._judge(text, pos, endpos)[0])

    # The writes.

    def write(self, period: Period, /) -> str:
        """
        The text of the period, which a read of this format reads back to an equal period.

        Raises:
            Exception: what the format's ``write_refusal`` answers, by default a
                ``SpanConstraintError``, where the lengths or the options refuse it.
            TypeError: if ``period`` is no ``Period``.
        """
        if type(period) is not Period:
            raise TypeError(f"the period must be a Period, not {type(period).__name__}")
        return self.write_int(period.months)

    def is_writable(self, period: Period, /) -> bool:
        """Whether ``write`` writes the period, and does not refuse it."""
        if type(period) is not Period:
            raise TypeError(f"the period must be a Period, not {type(period).__name__}")
        return self.is_writable_int(period.months)

    def write_int(self, months: int, /) -> str:
        """
        The text of the period of the signed count of months, which ``read_int`` reads back to the
        same count.

        Raises:
            Exception: what the format's ``write_refusal`` answers: its ``unwritable``, by default
                a ``SpanTextError`` of ``'MONTHS_RANGE'``, where the count is outside 32 bits;
                then as ``write``'s.
            TypeError: if the count is no ``int``, which a ``bool`` is not.
        """
        count = field("months", months)
        if not MIN_MONTHS <= count <= MAX_MONTHS:
            raise self._write_refusal.unwritable(self, "MONTHS_RANGE")
        return self._write_text(period_text(count), self._count_broken(count))

    def is_writable_int(self, months: int, /) -> bool:
        """Whether ``write_int`` writes the count. A wrong type raises."""
        count = field("months", months)
        if not MIN_MONTHS <= count <= MAX_MONTHS:
            return False
        return self._writable_text(period_text(count), self._count_broken(count))

    def write_value(self, months: int, /) -> str:
        """The text of the field ``read_value`` hands, as ``write_int`` writes it."""
        return self.write_int(months)

    def is_writable_value(self, months: int, /) -> bool:
        """Whether ``write_value`` writes the field. A wrong type raises."""
        return self.is_writable_int(months)

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse
                the text.
            TypeError: if the text is no ``str``.
        """
        return self._write_str(text)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of a ``str``."""
        check_str(text)
        return self.is_valid(text)

    # What the reads and the writes share.

    def _scan(self, text: Text, start: int, end: int) -> Any:
        fault = self._length(text, start, end)
        if fault is not None:
            return fault
        found = scan_period(text, start, end)
        if isinstance(found, SyntaxFault | LimitFault):
            return found
        broken = self._count_broken(found)
        return found if broken is None else BoundFault(broken)

    def _bound_of(self, constraint: Constraint) -> Any:
        return self._step if constraint == "MULTIPLE_OF" else self._bounds.of(constraint)

    def _key(self) -> tuple[object, ...]:
        return (
            self._least,
            self._most,
            *self._bounds.values,
            self._step,
            self._read_refusal,
            self._write_refusal,
        )

    def _given(self) -> dict[str, Any]:
        given = self._span_given()
        if self._step is not None:
            given["multiple_of"] = self._step
        return given | self._refusals()


# A count of seconds: the bounds it is held to where none of a side is set, the years 0000 to 9999
# of the other formats, and the widest a bound may be, RFC 9651's fifteen digits of an Integer.
_LEAST_SECONDS = -62_167_219_200
_GREATEST_SECONDS = 253_402_300_799
_WIDEST_SECONDS = 999_999_999_999_999
_EPOCH_READS = ("syntax", "max_digits", "length", "bound")
_EPOCH_WRITES = ("syntax", "max_digits", "length", "bound", "unwritable")
# Below this a count's text is made by ``str``, which the host's limit of 640 digits admits.
_SHORT = 10**600


def _count_length(count: int) -> int:
    """The code points of the text of ``count``, its sign among them, of an ``int`` of any size."""
    magnitude = -count if count < 0 else count
    sign = 1 if count < 0 else 0
    if magnitude < _SHORT:
        return sign + len(int.__repr__(magnitude))
    digits = magnitude.bit_length() * 30103 // 100000
    power = 10**digits
    while power > magnitude:
        digits -= 1
        power //= 10
    while power * 10 <= magnitude:
        digits += 1
        power *= 10
    return sign + digits + 1


def _epoch_bound(name: str, given: object) -> int | None:
    bound = whole(name, given)
    if bound is not None and not -_WIDEST_SECONDS <= bound <= _WIDEST_SECONDS:
        raise ValueError(
            f"{name} is past {_WIDEST_SECONDS} seconds from the epoch, the widest a bound may be"
        )
    return bound


@final
class EpochSecondsFormat(_Format):
    """
    Reads a count of seconds from the epoch, 1970-01-01T00:00:00Z, leap seconds not counted, as
    POSIX counts them, and writes it, under one set of options. The form is ``["-"] 1*DIGIT``: an
    optional ``-``, then ASCII digits, with no leading zero but ``0`` itself unless
    ``allow_leading_zeros``, and no ``+``, fraction, exponent or space. ``-0`` is 0. The one reason
    a text is refused for is ``'DIGIT'``, at the first character where a digit belongs and is not,
    at the character after a leading ``0`` that more follow, or at the first digit past
    ``max_digits``. RFC 9651's Date after its ``@`` is read by ``allow_leading_zeros=True``,
    ``max_digits=15`` and the widest bounds.

    A read judges the length of the text first, in code points, then its form, then the count
    against the bounds: the years 0000 to 9999, -62167219200 to 253402300799, on a side where no
    bound is set, and a bound that is set may reach 999999999999999 either side. It is immutable,
    holds nothing of a read, and may be shared between threads as freely as the refusals it is made
    with. Two formats are equal where their options, as they hold, and their refusals are.

    A read takes a ``str`` or octets, and ``pos`` and ``endpos``, as ``DateFormat``'s does. A write
    answers ``-`` before a negative count and its digits with no leading zero, which a read of this
    format reads back to the same count, and refuses where that read would refuse it. A write of an
    ``EpochInstant`` with a fraction of a second, which no count spells, is refused through the
    write refusal's ``unwritable``. ``write_str`` answers a text as it is given, where ``read_str``
    reads it, its zeros among it.

    Args:
        allow_leading_zeros: Whether a count may be led by zeros, ``007`` being 7 and ``-00`` 0.
            False where it is not given: the form's reading.
        max_length: The most code points, 64 where it is None, and 1 to 512.
        min_length: The fewest, 0 where it is None.
        max_digits: The most digits a count's text may hold, its leading zeros among them and its
            sign not, 1 to 512, or None for no bound but the length's. A figure above
            ``max_length`` is one no text reaches.
        min: The least count admitted, an ``int``, or None.
        exclusive_min: The count that those admitted are more than, or None.
        max: The greatest count admitted, or None.
        exclusive_max: The count that those admitted are less than, or None.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if ``allow_leading_zeros`` is no ``bool``, a figure or a bound no ``int``, which
            a ``bool`` is not, or a refusal lacks a method it must have.
        ValueError: if the lengths are refused as a ``DurationFormat``'s are, ``max_digits`` is
            outside 1 to 512, a bound is past 999999999999999 either side, ``min`` and
            ``exclusive_min`` are both set or ``max`` and ``exclusive_max``, or the lower bound, set
            or by default, is after the upper, set or by default, or at it where either is
            exclusive.
    """

    class ReadRefusal(Protocol):
        """
        What a read of an ``EpochSecondsFormat`` raises in place of a count it refuses. Each method
        is handed, by position, the very text the read was given, the range read, the format, and
        why, and answers the exception to raise. It is called only where a read refuses.
        """

        def syntax(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "EpochSecondsFormat",
            reason: DateTimeReason,
            index: int,
            /,
        ) -> Exception:
            """The exception for a range that is no count: ``'DIGIT'`` at ``index``."""
            ...

        def max_digits(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "EpochSecondsFormat",
            bound: int,
            index: int,
            /,
        ) -> Exception:
            """The exception for a count of more digits than ``bound``, the format's
            ``max_digits``, at the first digit past it: by default ``'DIGIT'`` there."""
            ...

        def length(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "EpochSecondsFormat",
            constraint: Constraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The exception for a range of ``count`` code points, outside the format's lengths:
            ``'MIN_LENGTH'`` or ``'MAX_LENGTH'``, and the length it was held to. Judged first."""
            ...

        def bound(
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "EpochSecondsFormat",
            constraint: Constraint,
            bound: int,
            /,
        ) -> Exception:
            """The exception for a count that a bound refuses, and the bound in force, of the
            years 0000 or 9999 where none of its side is set."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of an ``EpochSecondsFormat`` raises in place of a value it refuses. A method
        is handed text and never the value: the caller's own text to ``write_str``, or the text a
        write of a count would answer. ``length`` and ``unwritable`` are handed no text.
        """

        def syntax(
            self, text: str, fmt: "EpochSecondsFormat", reason: DateTimeReason, index: int, /
        ) -> Exception:
            """The exception for a text to write as given that the format's read refuses."""
            ...

        def max_digits(
            self, text: str, fmt: "EpochSecondsFormat", bound: int, index: int, /
        ) -> Exception:
            """The exception for a text of more digits than ``bound``, at the first past it."""
            ...

        def length(
            self, fmt: "EpochSecondsFormat", constraint: Constraint, count: int, bound: int, /
        ) -> Exception:
            """The exception for a write whose text is of a length the format refuses."""
            ...

        def bound(
            self, text: str, fmt: "EpochSecondsFormat", constraint: Constraint, bound: int, /
        ) -> Exception:
            """The exception for a count, or a text, that a bound refuses."""
            ...

        def unwritable(self, fmt: "EpochSecondsFormat", reason: DateTimeTextReason, /) -> Exception:
            """The exception for an instant no count spells: ``'FRACTION'``, a fraction of a
            second. It is handed nothing of the instant."""
            ...

    STANDARD: ClassVar["EpochSecondsFormat"]
    """The format of no option: the years 0000 to 9999, 64 code points at most, no leading zero."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write, holding nothing of the value."""

    __slots__ = (
        "_digits",
        "_greatest",
        "_leading_zeros",
        "_least",
        "_longest",
        "_lower",
        "_read_refusal",
        "_shortest",
        "_upper",
        "_write_refusal",
    )

    _leading_zeros: bool
    _shortest: int
    _longest: int
    _digits: int | None
    _least: int
    _greatest: int
    _lower: Constraint
    _upper: Constraint

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        allow_leading_zeros: bool = False,
        max_length: int | None = None,
        min_length: int | None = None,
        max_digits: int | None = None,
        min: int | None = None,
        exclusive_min: int | None = None,
        max: int | None = None,
        exclusive_max: int | None = None,
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        if type(allow_leading_zeros) is not bool:
            raise TypeError(
                f"allow_leading_zeros must be a bool, not {type(allow_leading_zeros).__name__}"
            )
        shortest, longest = lengths(min_length, max_length)
        most = whole("max_digits", max_digits)
        if most is not None and not 1 <= most <= UPPER_BOUND:
            raise ValueError(f"max_digits is not 1 to {UPPER_BOUND}")
        low = _epoch_bound("min", min)
        low_exclusive = _epoch_bound("exclusive_min", exclusive_min)
        high = _epoch_bound("max", max)
        high_exclusive = _epoch_bound("exclusive_max", exclusive_max)
        if low is not None and low_exclusive is not None:
            raise ValueError("min and exclusive_min are both set")
        if high is not None and high_exclusive is not None:
            raise ValueError("max and exclusive_max are both set")
        # A side where no bound is set holds the years 0000 to 9999, and is held to the other side
        # as a bound that is set is.
        lower = low_exclusive if low_exclusive is not None else low
        lower = _LEAST_SECONDS if lower is None else lower
        upper = high_exclusive if high_exclusive is not None else high
        upper = _GREATEST_SECONDS if upper is None else upper
        if lower > upper:
            raise ValueError("the lower bound, set or by default, is after the upper")
        if lower == upper and (low_exclusive is not None or high_exclusive is not None):
            raise ValueError("the lower bound is at the upper, and one of them is exclusive")
        read, write = _refusals(
            EpochSecondsFormat, read_refusal, write_refusal, _EPOCH_READS, _EPOCH_WRITES
        )
        _set(
            self,
            _leading_zeros=allow_leading_zeros,
            _shortest=shortest,
            _longest=longest,
            _digits=most,
            _least=lower + 1 if low_exclusive is not None else lower,
            _greatest=upper - 1 if high_exclusive is not None else upper,
            _lower="EXCLUSIVE_MIN" if low_exclusive is not None else "MIN",
            _upper="EXCLUSIVE_MAX" if high_exclusive is not None else "MAX",
            _read_refusal=read,
            _write_refusal=write,
        )

    @property
    def allow_leading_zeros(self) -> bool:
        """Whether a count may be led by zeros: False where it was not set."""
        return self._leading_zeros

    @property
    def max_length(self) -> int:
        """The most code points that the format admits: 64 where none was set."""
        return self._longest

    @property
    def min_length(self) -> int:
        """The fewest code points that the format admits: 0 where none was set."""
        return self._shortest

    @property
    def max_digits(self) -> int | None:
        """The most digits a count's text may hold, or None where it is unset."""
        return self._digits

    @property
    def min(self) -> int | None:
        """The least count admitted, in force: the one set, or -62167219200, the first second of
        the year 0000, where no lower bound is set; None where ``exclusive_min`` is set."""
        return self._least if self._lower == "MIN" else None

    @property
    def exclusive_min(self) -> int | None:
        """The count that those admitted are more than, or None."""
        return self._least - 1 if self._lower == "EXCLUSIVE_MIN" else None

    @property
    def max(self) -> int | None:
        """The greatest count admitted, in force: the one set, or 253402300799, the last second
        of the year 9999, where no upper bound is set; None where ``exclusive_max`` is set."""
        return self._greatest if self._upper == "MAX" else None

    @property
    def exclusive_max(self) -> int | None:
        """The count that those admitted are less than, or None."""
        return self._greatest + 1 if self._upper == "EXCLUSIVE_MAX" else None

    # The reads.

    def read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> int:
        """
        The count of seconds that the text, or the range of it, is.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``DateTimeSyntaxError`` of ``'DIGIT'`` or a ``DateTimeConstraintError``.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        seconds: int = self._read(text, pos, endpos)
        return seconds

    def try_read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> int | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        seconds: int | None = self._try(text, pos, endpos)
        return seconds

    def read_epoch_instant(
        self, text: str | Octets, /, pos: int = 0, endpos: int = _END
    ) -> EpochInstant:
        """
        The instant of the count, as ``read`` reads it, which holds no fraction of a second.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        return EpochInstant._of(self._read(text, pos, endpos) * _NANOSECONDS)

    def try_read_epoch_instant(
        self, text: str | Octets, /, pos: int = 0, endpos: int = _END
    ) -> EpochInstant | None:
        """As ``read_epoch_instant``, with None in place of a refusal. A wrong type raises."""
        found = self._try(text, pos, endpos)
        return None if found is None else EpochInstant._of(found * _NANOSECONDS)

    def read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str:
        """The text, or the range of it, as it was given, its leading zeros among it, judged as
        ``read`` judges it, a plain ``str``."""
        return self._read_str(text, pos, endpos)

    def try_read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        return self._try_read_str(text, pos, endpos)

    def read_value(
        self, text: str | Octets, value: Callable[[int], T], /, pos: int = 0, endpos: int = _END
    ) -> T:
        """
        What ``value`` makes of the count's one field, ``seconds``. It is called once, after the
        whole text is judged.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if ``value`` answers None, the text is neither a ``str`` nor octets, or an
                index is no ``int``.
        """
        answer = value(self._read(text, pos, endpos))
        made(answer)
        return answer

    def try_read_value(
        self, text: str | Octets, value: Callable[[int], T], /, pos: int = 0, endpos: int = _END
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        found = self._try(text, pos, endpos)
        if found is None:
            return None
        answer = value(found)
        made(answer)
        return answer

    def is_valid(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether a read of the text, or the range of it, would answer, and not refuse it."""
        return not _is_fault(self._judge(text, pos, endpos)[0])

    # The writes.

    def write(self, seconds: int, /) -> str:
        """
        The text of the count, which ``read`` reads back to the same count.

        Raises:
            Exception: what the format's ``write_refusal`` answers, by default a
                ``DateTimeConstraintError`` where the text's length or a bound refuses it, or a
                ``DateTimeSyntaxError`` of ``'DIGIT'`` where it has more digits than
                ``max_digits``.
            TypeError: if the count is no ``int``, which a ``bool`` is not.
        """
        return self._write_count(field("seconds", seconds))

    def is_writable(self, seconds: int, /) -> bool:
        """Whether ``write`` writes the count. A wrong type raises."""
        return self._writable_count(field("seconds", seconds))

    def write_epoch_instant(self, instant: EpochInstant, /) -> str:
        """
        The text of the instant's count, which ``read_epoch_instant`` reads back to an equal
        instant.

        Raises:
            Exception: what the format's ``write_refusal`` answers: its ``unwritable``, by default
                a ``DateTimeTextError`` of ``'FRACTION'``, where the instant holds a fraction of a
                second; then as ``write``'s.
            TypeError: if ``instant`` is no ``EpochInstant``.
        """
        if type(instant) is not EpochInstant:
            raise TypeError(f"the instant must be an EpochInstant, not {type(instant).__name__}")
        if instant.nanosecond != 0:
            raise self._write_refusal.unwritable(self, "FRACTION")
        return self._write_count(instant.epoch_seconds)

    def is_writable_epoch_instant(self, instant: EpochInstant, /) -> bool:
        """Whether ``write_epoch_instant`` writes the instant. A wrong type raises."""
        if type(instant) is not EpochInstant:
            raise TypeError(f"the instant must be an EpochInstant, not {type(instant).__name__}")
        return instant.nanosecond == 0 and self._writable_count(instant.epoch_seconds)

    def write_value(self, seconds: int, /) -> str:
        """The text of the field ``read_value`` hands, as ``write`` writes it."""
        return self.write(seconds)

    def is_writable_value(self, seconds: int, /) -> bool:
        """Whether ``write_value`` writes the field. A wrong type raises."""
        return self.is_writable(seconds)

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse
                the text.
            TypeError: if the text is no ``str``.
        """
        check_str(text)
        size = str.__len__(text)
        found = self._scan(text, 0, size)
        refusal = self._write_refusal
        if isinstance(found, SyntaxFault):
            raise refusal.syntax(text, self, found.reason, found.at)
        if isinstance(found, DigitsFault):
            raise refusal.max_digits(text, self, self._digits, found.at)
        if isinstance(found, LengthFault):
            count = _code_points(text, 0, size)
            raise refusal.length(self, found.constraint, count, found.bound)
        if isinstance(found, BoundFault):
            raise refusal.bound(text, self, found.constraint, self._bound_of(found.constraint))
        return cut(text, 0, size)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of a ``str``."""
        check_str(text)
        return self.is_valid(text)

    # What the reads and the writes share.

    def _broken(self, seconds: int) -> Constraint | None:
        if seconds < self._least:
            return self._lower
        if seconds > self._greatest:
            return self._upper
        return None

    def _bound_of(self, constraint: Constraint) -> int:
        if constraint == "MIN":
            return self._least
        if constraint == "EXCLUSIVE_MIN":
            return self._least - 1
        if constraint == "MAX":
            return self._greatest
        return self._greatest + 1

    def _scan(self, text: Text, start: int, end: int) -> Any:
        if is_shorter_than_code_points(text, self._shortest, start, end):
            return LengthFault("MIN_LENGTH", self._shortest)
        if is_longer_than_code_points(text, self._longest, start, end):
            return LengthFault("MAX_LENGTH", self._longest)
        found = scan_epoch_seconds(text, start, end, self._leading_zeros, self._digits)
        if isinstance(found, SyntaxFault | DigitsFault):
            return found
        broken = self._broken(found)
        return found if broken is None else BoundFault(broken)

    def _refused(self, text: str | Octets, start: int, end: int, fault: Any) -> Exception:
        refusal = self._read_refusal
        if isinstance(fault, SyntaxFault):
            return refusal.syntax(text, start, end, self, fault.reason, fault.at)  # type: ignore[no-any-return]
        if isinstance(fault, DigitsFault):
            return refusal.max_digits(text, start, end, self, self._digits, fault.at)  # type: ignore[no-any-return]
        if isinstance(fault, LengthFault):
            count = _code_points(text, start, end)
            return refusal.length(text, start, end, self, fault.constraint, count, fault.bound)  # type: ignore[no-any-return]
        return refusal.bound(  # type: ignore[no-any-return]
            text, start, end, self, fault.constraint, self._bound_of(fault.constraint)
        )

    def _length_broken(self, count: int) -> tuple[Constraint, int, int] | None:
        size = _count_length(count)
        if size < self._shortest:
            return "MIN_LENGTH", size, self._shortest
        if size > self._longest:
            return "MAX_LENGTH", size, self._longest
        return None

    def _past_digits(self, count: int) -> int | None:
        """Where the first digit past ``max_digits`` of the count's text is, or None."""
        sign = 1 if count < 0 else 0
        if self._digits is not None and _count_length(count) - sign > self._digits:
            return sign + self._digits
        return None

    def _write_count(self, count: int) -> str:
        """The text of a count, held to the lengths, then to ``max_digits``, then the bounds."""
        broken = self._length_broken(count)
        if broken is not None:
            raise self._write_refusal.length(self, *broken)
        # Within 512 code points, which the host makes a text of.
        text = int.__repr__(count)
        past = self._past_digits(count)
        if past is not None:
            raise self._write_refusal.max_digits(text, self, self._digits, past)
        bound = self._broken(count)
        if bound is not None:
            raise self._write_refusal.bound(text, self, bound, self._bound_of(bound))
        return text

    def _writable_count(self, count: int) -> bool:
        return (
            self._length_broken(count) is None
            and self._past_digits(count) is None
            and self._broken(count) is None
        )

    def _key(self) -> tuple[object, ...]:
        return (
            self._leading_zeros,
            self._shortest,
            self._longest,
            self._digits,
            self._least,
            self._greatest,
            self._lower,
            self._upper,
            self._read_refusal,
            self._write_refusal,
        )

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._leading_zeros:
            given["allow_leading_zeros"] = True
        if self._longest != _DEFAULT_MAX_LENGTH:
            given["max_length"] = self._longest
        if self._shortest != 0:
            given["min_length"] = self._shortest
        if self._digits is not None:
            given["max_digits"] = self._digits
        if self._lower == "EXCLUSIVE_MIN":
            given["exclusive_min"] = self._least - 1
        elif self._least != _LEAST_SECONDS:
            given["min"] = self._least
        if self._upper == "EXCLUSIVE_MAX":
            given["exclusive_max"] = self._greatest + 1
        elif self._greatest != _GREATEST_SECONDS:
            given["max"] = self._greatest
        return given | self._refusals()


# The library's refusals. Each ignores what it is handed, and makes an error that holds nothing of
# the input: plain ints and the library's own names. The methods are named and called as the
# protocols name them, the last of what is handed being why.


class _Library:
    """A refusal of the library's, shown and pickled by the name it is reached by."""

    __slots__ = ("_name",)

    _name: str

    def __init__(self, name: str) -> None:
        object.__setattr__(self, "_name", name)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a library refusal does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a library refusal does not change")

    def __repr__(self) -> str:
        return self._name

    def __reduce__(self) -> tuple[Any, ...]:
        kind, attribute = self._name.split(".")
        return getattr, (_FORMATS[kind], attribute)


def _date_time_syntax(self: _Library, *handed: Any) -> Exception:
    return syntax(handed[-2], handed[-1])


def _span_syntax(self: _Library, *handed: Any) -> Exception:
    return span_syntax(handed[-2], handed[-1])


def _date_time_bound(self: _Library, *handed: Any) -> Exception:
    return date_time_constraint(handed[-2])


def _span_bound(self: _Library, *handed: Any) -> Exception:
    return span_constraint(handed[-2])


def _span_length(self: _Library, *handed: Any) -> Exception:
    return span_constraint(handed[-3], handed[-1], handed[-2])


def _date_time_fraction(self: _Library, *handed: Any) -> Exception:
    return date_time_constraint("FRACTION_DIGITS", handed[-1])


def _span_fraction(self: _Library, *handed: Any) -> Exception:
    return span_constraint("FRACTION_DIGITS", handed[-1])


def _date_time_limit(self: _Library, *handed: Any) -> Exception:
    return date_time_limit(handed[-1])


def _span_limit(self: _Library, *handed: Any) -> Exception:
    return span_limit(handed[-3], handed[-2], handed[-1])


def _date_time_unwritable(self: _Library, fmt: Any, reason: DateTimeTextReason, /) -> Exception:
    return date_time_unwritable(reason)


def _span_unwritable(self: _Library, fmt: Any, reason: SpanTextReason, /) -> Exception:
    return span_unwritable(reason)


def _epoch_syntax(self: _Library, *handed: Any) -> Exception:
    return epoch_syntax(handed[-1])


def _epoch_digits(self: _Library, *handed: Any) -> Exception:
    return epoch_digits(handed[-1])


def _epoch_length(self: _Library, *handed: Any) -> Exception:
    return date_time_constraint(handed[-3], handed[-1], handed[-2])


def _epoch_bound_refusal(self: _Library, *handed: Any) -> Exception:
    return date_time_constraint(handed[-2], handed[-1])


_FORMATS: dict[str, type] = {
    "DateFormat": DateFormat,
    "TimeFormat": TimeFormat,
    "DateTimeFormat": DateTimeFormat,
    "DurationFormat": DurationFormat,
    "PeriodFormat": PeriodFormat,
    "EpochSecondsFormat": EpochSecondsFormat,
}
_DATE_TIME = {
    "syntax": _date_time_syntax,
    "bound": _date_time_bound,
    "fraction_digits": _date_time_fraction,
    "limit": _date_time_limit,
    "unwritable": _date_time_unwritable,
}
_SPAN = {
    "syntax": _span_syntax,
    "length": _span_length,
    "bound": _span_bound,
    "fraction_digits": _span_fraction,
    "limit": _span_limit,
    "unwritable": _span_unwritable,
}
_EPOCH = {
    "syntax": _epoch_syntax,
    "max_digits": _epoch_digits,
    "length": _epoch_length,
    "bound": _epoch_bound_refusal,
    "unwritable": _date_time_unwritable,
}
_LIBRARY: dict[type, tuple[Any, Any]] = {}
for _name, _kind in _FORMATS.items():
    _methods = (
        _SPAN
        if _kind in (DurationFormat, PeriodFormat)
        else _EPOCH
        if _kind is EpochSecondsFormat
        else _DATE_TIME
    )
    _made = []
    for _side, _protocol in (("READ", _kind.ReadRefusal), ("WRITE", _kind.WriteRefusal)):  # type: ignore[attr-defined]
        # A class of its own for each, which has the methods its protocol names and no other.
        _wanted = [name for name in vars(_protocol) if name in _methods]
        _class = type(
            f"_{_name}{_side.title()}Refusal",
            (_Library,),
            {
                "__slots__": (),
                "__doc__": (
                    f"The library's refusal of a {_side.lower()} of a {_name}: an error of its"
                    " own that holds nothing of what it is handed."
                ),
                **{name: _methods[name] for name in _wanted},
            },
        )
        _made.append(_class(f"{_name}.DEFAULT_{_side}_REFUSAL"))
    _LIBRARY[_kind] = (_made[0], _made[1])
    _kind.DEFAULT_READ_REFUSAL = _made[0]  # type: ignore[attr-defined]
    _kind.DEFAULT_WRITE_REFUSAL = _made[1]  # type: ignore[attr-defined]
    _kind.STANDARD = _kind()  # type: ignore[attr-defined]
del _name, _kind, _methods, _made, _side, _protocol, _wanted, _class
