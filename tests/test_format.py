"""
The formats as a caller meets them: a refusal of the caller's own and what it is handed, the quiet
reads that make no exception, the write rule, the fields handed to a value function and taken by
``write_value``, the reads of octets, and a binding made by shape alone.
"""

import inspect
import random
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from types import FrameType
from typing import Any, get_type_hints

import pytest

from ltr8.datetime import (
    Date,
    DateFormat,
    DateTimeConstraintError,
    DateTimeFormat,
    DateTimeLimitError,
    DateTimeSyntaxError,
    DateTimeTextError,
    Duration,
    DurationFormat,
    EpochInstant,
    EpochSecondsFormat,
    OffsetDateTime,
    Period,
    PeriodFormat,
    SpanConstraintError,
    SpanLimitError,
    SpanSyntaxError,
    SpanTextError,
    TimeFormat,
)
from tests import LONE
from tests.formats import FORMATS, NAMED, read_of, try_read_of, write_of

_LIBRARY = str(Path(DateFormat.__init__.__code__.co_filename).parent)
_ERRORS = (
    DateTimeSyntaxError,
    DateTimeConstraintError,
    DateTimeLimitError,
    DateTimeTextError,
    SpanSyntaxError,
    SpanConstraintError,
    SpanLimitError,
    SpanTextError,
)


class Caught(Exception):
    """A caller's own refusal, which holds what it was handed."""

    def __init__(self, *handed: object) -> None:
        super().__init__(*handed)
        self.handed = handed


class Refusal:
    """A refusal of the caller's, read or write, which answers its own exception with all it is
    handed, for every method a protocol names."""

    def __init__(self) -> None:
        self.calls = 0

    def _caught(self, name: str, handed: tuple[object, ...]) -> Exception:
        self.calls += 1
        return Caught(name, *handed)

    def syntax(self, *handed: object) -> Exception:
        return self._caught("syntax", handed)

    def length(self, *handed: object) -> Exception:
        return self._caught("length", handed)

    def bound(self, *handed: object) -> Exception:
        return self._caught("bound", handed)

    def fraction_digits(self, *handed: object) -> Exception:
        return self._caught("fraction_digits", handed)

    def limit(self, *handed: object) -> Exception:
        return self._caught("limit", handed)

    def unwritable(self, *handed: object) -> Exception:
        return self._caught("unwritable", handed)

    def max_digits(self, *handed: object) -> Exception:
        return self._caught("max_digits", handed)


def _caught(call: Callable[[], object]) -> tuple[object, ...]:
    with pytest.raises(Caught) as caught:
        call()
    # Raised where it is made, outside any handler, so that it carries no other exception.
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    return caught.value.handed


def _fields(*fields: Any) -> tuple[Any, ...]:
    return fields


def _reads(fmt: Any) -> list[Callable[..., object]]:
    """Every read of the format that raises, each taking the text and the range."""
    name = NAMED[type(fmt)][1]
    reads: list[Callable[..., object]] = [
        getattr(fmt, f"read{name}"),
        fmt.read_str,
        lambda text, *rest: fmt.read_value(text, _fields, *rest),
    ]
    if hasattr(fmt, "read_int"):
        reads.append(fmt.read_int)
    if name:
        # A count of seconds: its own type, the count, is the bare read.
        reads.append(fmt.read)
    return reads


# Each format with a refusal of the caller's, a text in a larger one and where its fault is.
_SYNTAX = [
    (DateFormat, "\U0001f600x2026-13-01", 2, "MONTH", 7),
    (TimeFormat, "\U0001f600x24:00:00Z", 2, "HOUR", 2),
    (DateTimeFormat, "\U0001f600x2026-01-01 00:00:00Z", 2, "SEPARATOR", 12),
    (DurationFormat, "\U0001f600xPT1X", 2, "DESIGNATOR", 5),
    (PeriodFormat, "\U0001f600xP1W", 2, "COMPONENT", 4),
]


@pytest.mark.parametrize(("kind", "text", "start", "reason", "index"), _SYNTAX)
def test_a_read_refusal_is_handed_the_very_text_the_range_the_format_and_why(
    kind: Any, text: str, start: int, reason: str, index: int
) -> None:
    refusal = Refusal()
    fmt = kind(read_refusal=refusal)
    octets = bytearray(text.encode())
    # The emoji is four octets and one code point: an index of octets is three past.
    for read in _reads(fmt):
        handed = _caught(lambda read=read: read(text, start))  # type: ignore[misc]
        assert handed[0] == "syntax"
        assert handed[1] is text
        assert handed[2:] == (start, len(text), fmt, reason, index)
        handed = _caught(lambda read=read: read(octets, start + 3, 99))  # type: ignore[misc]
        assert handed[1] is octets
        assert handed[2:] == (start + 3, len(octets), fmt, reason, index + 3)
        view = memoryview(bytes(octets))
        handed = _caught(lambda read=read, view=view: read(view, start + 3))  # type: ignore[misc]
        assert handed[1] is view
    assert refusal.calls == 3 * len(_reads(fmt))


def test_a_read_refusal_of_each_kind_is_handed_what_the_protocol_names() -> None:
    refusal = Refusal()
    low = Date(2026, 1, 1)
    date = DateFormat(min=low, read_refusal=refusal)
    assert _caught(lambda: date.read("2025-12-31")) == (
        "bound",
        "2025-12-31",
        0,
        10,
        date,
        "MIN",
        low,
    )
    time = TimeFormat(fraction_digits=2, read_refusal=refusal)
    assert _caught(lambda: time.read("00:00:00.123Z")) == (
        "fraction_digits",
        "00:00:00.123Z",
        0,
        13,
        time,
        2,
    )
    text = "00:00:00." + "1" * 10 + "Z"
    assert _caught(lambda: time.read(text)) == (
        "limit",
        text,
        0,
        len(text),
        time,
        "FRACTION_LENGTH",
        9,
        18,
    )
    step = Duration(10**9)
    duration = DurationFormat(multiple_of=step, max_length=6, read_refusal=refusal)
    assert _caught(lambda: duration.read("PT0.5S")) == (
        "bound",
        "PT0.5S",
        0,
        6,
        duration,
        "MULTIPLE_OF",
        step,
    )
    # A length is counted in code points of the octets, only where it is refused.
    wide = "P\U0001f600\U0001f600\U0001f600\U0001f600\U0001f600\U0001f600".encode()
    assert _caught(lambda: duration.read(wide)) == (
        "length",
        wide,
        0,
        len(wide),
        duration,
        "MAX_LENGTH",
        7,
        6,
    )
    period = PeriodFormat(min_length=4, read_refusal=refusal)
    assert _caught(lambda: period.read("P1M")) == (
        "length",
        "P1M",
        0,
        3,
        period,
        "MIN_LENGTH",
        3,
        4,
    )
    huge = "P" + "9" * 20 + "M"
    assert _caught(lambda: PeriodFormat(read_refusal=refusal).read(huge))[5:] == (
        "MONTHS_RANGE",
        2**31 - 1,
        1,
    )


def test_a_refusal_that_lacks_a_method_makes_no_format() -> None:
    class Partial:
        def syntax(self, *handed: object) -> Exception:
            return Caught(handed)

    for kind in FORMATS:
        with pytest.raises(TypeError, match="read_refusal has no method"):
            kind(read_refusal=Partial())
        with pytest.raises(TypeError, match="write_refusal has no method"):
            kind(write_refusal=Partial())
        # A method of each name it needs is enough, and others are let be.
        assert kind(read_refusal=Refusal(), write_refusal=Refusal()) != kind()
        refusal = Refusal()
        assert kind(read_refusal=refusal) == kind(read_refusal=refusal)
        assert kind(read_refusal=kind.DEFAULT_READ_REFUSAL) == kind()


def test_a_quiet_read_and_the_check_call_no_refusal_and_make_no_exception() -> None:
    refusal = Refusal()
    texts: list[str | bytes] = [
        "x",
        "",
        "2026-13-01",
        "24:00:00Z",
        "PT" + "1" * 100 + "S",
        "P" + "9" * 30 + "M",
        f"2026-01-01T00:00:00{LONE}",
        "00:00:00." + "1" * 20 + "Z",
        b"\xff\xfe",
        b"2026-01-01T00:00:00\xed\xa0\x80",
        b"PT" + "\U0001f600".encode() * 70,
    ]
    for kind in FORMATS:
        fmt = kind(read_refusal=refusal, write_refusal=refusal)
        name = NAMED[kind][1]
        for text in texts:
            with _no_exception_raised():
                assert getattr(fmt, f"try_read{name}")(text) is None
                assert fmt.try_read_str(text) is None
                assert fmt.try_read_value(text, _fields) is None
                assert fmt.is_valid(text) is False
                if hasattr(fmt, "try_read_int"):
                    assert fmt.try_read_int(text) is None
                if name:
                    assert fmt.try_read(text) is None
                if isinstance(text, str):
                    assert fmt.is_writable_str(text) is False
    with _no_exception_raised():
        bounded = DateFormat(max=Date(2000, 1, 1), read_refusal=refusal, write_refusal=refusal)
        assert bounded.is_writable(Date(2001, 1, 1)) is False
        assert bounded.is_writable_value(10_000, 1, 1) is False
        assert bounded.is_writable_value(2026, 2, 30) is False
        assert DurationFormat(max_length=3).is_writable_int(10**9) is False
        assert DurationFormat.STANDARD.is_writable_int(2**63) is False
        assert PeriodFormat.STANDARD.is_writable_int(2**31) is False
        assert TimeFormat(fraction_digits=0).is_writable_value(0, 0, 0, 1, 0, False) is False
    assert refusal.calls == 0


# Fields of a date that no calendar holds, within every bound of a format of no option, and those
# about them that it holds: year 0000 is a leap year, and so is 2000, and 1900 is not.
_NO_DATE: list[tuple[Any, ...]] = [
    (2023, 2, 29),
    (2023, 2, 30),
    (2024, 2, 30),
    (1900, 2, 29),
    (2023, 4, 31),
    (2023, 6, 31),
    (2023, 9, 31),
    (2023, 11, 31),
    (2023, 1, 32),
    (2023, 12, 32),
    (2023, 1, 0),
    (2023, 0, 1),
    (2023, 13, 1),
    (2023, -1, 1),
    (2023, 1, -1),
]
_DATES: list[tuple[Any, ...]] = [
    (2024, 2, 29),
    (2000, 2, 29),
    (0, 2, 29),
    (2023, 4, 30),
    (2023, 1, 31),
    (2023, 12, 31),
]
# Fields of a clock that make no time, and the edges of each that make one.
_NO_CLOCK: list[tuple[Any, ...]] = [
    (24, 0, 0, 0, 0, False),
    (-1, 0, 0, 0, 0, False),
    (0, 60, 0, 0, 0, False),
    (0, 0, 60, 0, 0, False),
    (0, 0, -1, 0, 0, False),
    (0, 0, 0, 10**9, 0, False),
    (0, 0, 0, -1, 0, False),
    (0, 0, 0, 0, 1440, False),
    (0, 0, 0, 0, -1440, False),
    (0, 0, 0, 0, 60, True),
]
_CLOCKS: list[tuple[Any, ...]] = [
    (23, 59, 59, 999_999_999, 1439, False),
    (0, 0, 0, 0, -1439, False),
    (0, 0, 0, 0, 0, True),
]


def test_a_check_of_fields_is_false_of_fields_the_calendar_or_the_clock_holds_no_value_of() -> None:
    # Each format of no option holds every date of the years 0000 to 9999 and every time, so a
    # check that is false of these is false by the calendar or the clock alone, and the write raises
    # the ``ValueError`` of its own that the check stands for.
    for fields in _NO_DATE:
        assert DateFormat.STANDARD.is_writable_value(*fields) is False, fields
        with pytest.raises(ValueError, match="month"):
            DateFormat.STANDARD.write_value(*fields)
        for clock in _CLOCKS[:1]:
            assert DateTimeFormat.STANDARD.is_writable_value(*fields, *clock) is False, fields
            with pytest.raises(ValueError, match="month"):
                DateTimeFormat.STANDARD.write_value(*fields, *clock)
    for clock in _NO_CLOCK:
        assert TimeFormat.STANDARD.is_writable_value(*clock) is False, clock
        with pytest.raises(ValueError, match=" is "):
            TimeFormat.STANDARD.write_value(*clock)
        assert DateTimeFormat.STANDARD.is_writable_value(2024, 2, 29, *clock) is False, clock
        with pytest.raises(ValueError, match=" is "):
            DateTimeFormat.STANDARD.write_value(2024, 2, 29, *clock)
    # And true of the fields about them, which each write writes.
    for fields in _DATES:
        assert DateFormat.STANDARD.is_writable_value(*fields) is True, fields
        year, month, day = fields
        written = f"{year:04d}-{month:02d}-{day:02d}"
        assert DateFormat.STANDARD.write_value(*fields) == written
        for clock in _CLOCKS:
            assert DateTimeFormat.STANDARD.is_writable_value(*fields, *clock) is True
            assert DateTimeFormat.STANDARD.write_value(*fields, *clock).startswith(f"{written}T")
    for clock in _CLOCKS:
        assert TimeFormat.STANDARD.is_writable_value(*clock) is True, clock
        TimeFormat.STANDARD.write_value(*clock)


@contextmanager
def _no_exception_raised() -> Iterator[None]:
    # Every exception raised in a frame of Python is an event of the tracer, caught or not. The
    # frames held are this library's. Those of ltr8-unicode-units, which counts octets as UTF-8,
    # are not: it finds the first fault of ill-formed UTF-8 by an error of the host it catches.
    raised: list[str] = []

    def trace(frame: FrameType, event: str, argument: Any) -> Any:
        if event == "exception" and _LIBRARY in frame.f_code.co_filename:
            raised.append(f"{argument[0].__name__} in {frame.f_code.co_name}")
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        yield
    finally:
        sys.settrace(before)
    assert raised == []


def test_a_wrong_type_still_raises_from_a_quiet_read() -> None:
    for kind in FORMATS:
        fmt = kind.STANDARD
        name = NAMED[kind][1]
        for read in (getattr(fmt, f"try_read{name}"), fmt.try_read_str, fmt.is_valid):
            with pytest.raises(TypeError):
                read(["2026-01-01"])
            with pytest.raises(TypeError):
                read("2026-01-01", 1.5)
        with pytest.raises(TypeError):
            fmt.is_writable_str(b"x")
        with pytest.raises(TypeError):
            getattr(fmt, f"is_writable{name}")("x")


def test_a_write_refusal_is_handed_text_and_never_the_value() -> None:
    refusal = Refusal()
    high = Date(2000, 1, 1)
    date = DateFormat(max=high, write_refusal=refusal)
    assert _caught(lambda: date.write(Date(2026, 1, 1))) == (
        "bound",
        "2026-01-01",
        date,
        "MAX",
        high,
    )
    assert _caught(lambda: date.write_value(10_000, 1, 1)) == ("unwritable", date, "YEAR")
    assert _caught(lambda: date.write_value(-1, 12, 31)) == ("unwritable", date, "YEAR")
    assert _caught(lambda: date.write_str("2026-13-01")) == (
        "syntax",
        "2026-13-01",
        date,
        "MONTH",
        5,
    )
    time = TimeFormat(fraction_digits=3, z_reading="rfc3339", write_refusal=refusal)
    assert _caught(lambda: time.write_value(1, 2, 3, 4, 0, False)) == (
        "fraction_digits",
        "01:02:03.000000004Z",
        time,
        3,
    )
    text = "00:00:00." + "0" * 10 + "Z"
    assert _caught(lambda: time.write_str(text)) == (
        "limit",
        text,
        time,
        "FRACTION_LENGTH",
        9,
        18,
    )
    stamp = DateTimeFormat(write_refusal=refusal)
    assert _caught(lambda: stamp.write_value(10_000, 1, 1, 0, 0, 0, 0, 0, False)) == (
        "unwritable",
        stamp,
        "YEAR",
    )
    duration = DurationFormat(max_length=4, write_refusal=refusal)
    # A length is handed the count of the text the write would make, and no text.
    assert _caught(lambda: duration.write(Duration(86_400 * 10**9))) == (
        "length",
        duration,
        "MAX_LENGTH",
        5,
        4,
    )
    assert _caught(lambda: duration.write_int(-(2**63))) == ("unwritable", duration, "MAGNITUDE")
    assert _caught(lambda: duration.write_str("PT1.5S")) == (
        "length",
        duration,
        "MAX_LENGTH",
        6,
        4,
    )
    step = Period(12)
    period = PeriodFormat(multiple_of=step, write_refusal=refusal)
    assert _caught(lambda: period.write(Period(13))) == (
        "bound",
        "P1Y1M",
        period,
        "MULTIPLE_OF",
        step,
    )
    assert _caught(lambda: period.write_value(2**31)) == ("unwritable", period, "MONTHS_RANGE")


def test_a_write_judges_the_fields_and_the_text_before_the_options() -> None:
    refusal = Refusal()
    # Fields that make no value at all are the caller's error, raised before any refusal.
    date = DateFormat(min=Date(2026, 1, 1), write_refusal=refusal)
    for fields in ((2026, 13, 1), (2026, 2, 29), (10_000, 2, 30)):
        with pytest.raises(ValueError, match=r"month|day"):
            date.write_value(*fields)
    for wrong in (("2026", 1, 1), (2026.0, 1, 1), (True, 1, 1)):
        with pytest.raises(TypeError):
            date.write_value(*wrong)
    with pytest.raises(TypeError):
        TimeFormat.STANDARD.write_value(0, 0, 0, 0, 0, 0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="second"):
        TimeFormat.STANDARD.write_value(0, 0, 60, 0, 0, False)
    # A year past the form's four digits is unwritable, and judged before a bound.
    assert _caught(lambda: date.write_value(10_000, 1, 1))[0] == "unwritable"
    # The length of the text, before the options on the value.
    duration = DurationFormat(max_length=4, min=Duration(10**12), write_refusal=refusal)
    assert _caught(lambda: duration.write_int(10**9 * 3600 * 100))[0] == "length"
    assert _caught(lambda: duration.write_int(10**9))[0] == "bound"
    with pytest.raises(TypeError):
        duration.write_int(True)
    with pytest.raises(TypeError):
        duration.write(Period(1))  # type: ignore[arg-type]


def test_a_writers_reason_is_judged_before_the_lengths_and_every_option() -> None:
    refusal = Refusal()
    # Each text, were one written, would break the option beside it: 2^63 nanoseconds are
    # PT2562047H47M16.854775808S, of 26 code points, and 2^31 months P178956970Y8M, of 13.
    shorter = DurationFormat(max_length=5, write_refusal=refusal)
    longer = DurationFormat(min_length=30, write_refusal=refusal)
    durations: list[tuple[DurationFormat, int]] = [
        (shorter, 2**63),
        (shorter, -(2**63)),
        (longer, 2**63),
    ]
    for duration, nanoseconds in durations:
        assert _caught(partial(duration.write_int, nanoseconds)) == (
            "unwritable",
            duration,
            "MAGNITUDE",
        )
        assert not duration.is_writable_int(nanoseconds)
    period = PeriodFormat(max_length=12, write_refusal=refusal)
    for months in (2**31, -(2**31) - 1):
        assert _caught(partial(period.write_int, months)) == ("unwritable", period, "MONTHS_RANGE")
        assert not period.is_writable_int(months)
    date = DateFormat(max=Date(2026, 12, 31), write_refusal=refusal)
    assert _caught(lambda: date.write_value(10_000, 1, 1)) == ("unwritable", date, "YEAR")
    late = DateTimeFormat(
        max=OffsetDateTime(2026, 12, 31, 23, 59, 59, offset_minutes=0), write_refusal=refusal
    )
    early = DateTimeFormat(
        min=OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0), write_refusal=refusal
    )
    date_times: list[tuple[DateTimeFormat, tuple[int, int, int, int, int, int, int, int, bool]]] = [
        (late, (10_000, 1, 1, 0, 0, 0, 0, 0, False)),
        (early, (-1, 12, 31, 23, 59, 59, 0, 0, False)),
    ]
    for date_time, fields in date_times:
        assert _caught(partial(date_time.write_value, *fields)) == ("unwritable", date_time, "YEAR")
        assert not date_time.is_writable_value(*fields)
    # A fraction of a second, before a length, max_digits and the default range, which ends at
    # 253402300799.
    counts = [
        EpochSecondsFormat(min_length=30, write_refusal=refusal),
        EpochSecondsFormat(max_digits=1, write_refusal=refusal),
        EpochSecondsFormat(write_refusal=refusal),
    ]
    for count in counts:
        for nanoseconds in (1_700_000_000 * 10**9 + 1, 253_402_300_800 * 10**9 + 500_000_000):
            instant = EpochInstant(nanoseconds)
            assert _caught(partial(count.write_epoch_instant, instant)) == (
                "unwritable",
                count,
                "FRACTION",
            )
            assert not count.is_writable_epoch_instant(instant)
    assert refusal.calls == 14


def test_the_librarys_refusals_hold_nothing_of_what_they_are_handed() -> None:
    secret = "2026-13-01\U0001f600SECRET"
    for call in (
        lambda: DateFormat.STANDARD.read(secret),
        lambda: DateFormat.STANDARD.read(secret.encode()),
        lambda: DateFormat.STANDARD.write_str(secret),
        lambda: DurationFormat(max_length=3).read("PTSECRET"),
        lambda: DurationFormat(max_length=3).write(Duration(10**15)),
        lambda: DateTimeFormat.STANDARD.write_value(12_345, 1, 1, 0, 0, 0, 0, 0, False),
        lambda: PeriodFormat.STANDARD.write_int(2**40),
        lambda: TimeFormat.STANDARD.read("00:00:00." + "7" * 12 + "Z"),
    ):
        with pytest.raises(_ERRORS) as caught:
            call()
        error = caught.value
        assert type(error) in _ERRORS
        for kept in ("SECRET", "12345", "1099511627776", "777"):
            assert kept not in str(error)
            assert kept not in repr(error.args)
        assert all(type(arg) in {str, int, type(None)} for arg in error.args)
        assert error.__context__ is None
        assert error.__cause__ is None
    # The library's refusal ignores what it is handed: the same error for any text.
    read = DateFormat.DEFAULT_READ_REFUSAL
    one = read.syntax("2026-13-01", 0, 10, DateFormat.STANDARD, "MONTH", 5)
    two = read.syntax(b"other", 1, 3, DateFormat(min=Date(1, 1, 1)), "MONTH", 5)
    assert one.args == two.args == ("the month at index 5 is not 01 to 12", "MONTH", 5)
    write = DurationFormat.DEFAULT_WRITE_REFUSAL
    assert write.unwritable(DurationFormat.STANDARD, "MAGNITUDE").args == (
        "the value has no text of the form: its magnitude is past 2^63 - 1 nanoseconds",
        "MAGNITUDE",
    )
    assert write.length(DurationFormat.STANDARD, "MAX_LENGTH", 9, 4).args == (
        "the text is of more code points than max_length 4",
        "MAX_LENGTH",
        4,
        9,
    )


# Random values and fields, each written by a format of random options, and read back.


def _random_options(kind: Any, chance: random.Random) -> dict[str, Any]:
    options: dict[str, Any] = {}
    if kind is EpochSecondsFormat:
        options["allow_leading_zeros"] = chance.random() < 0.5
        options["max_length"] = chance.choice([None, 1, 3, 12, 20, 64, 512])
        options["min_length"] = chance.choice([None, 0, 2, 4])
        if (options["min_length"] or 0) > (options["max_length"] or 64):
            options["min_length"] = None
        options["max_digits"] = chance.choice([None, 1, 3, 10, 12, 15, 512])
        if chance.random() < 0.5:
            options["min"] = chance.choice([-(10**15) + 1, -(10**12), -1, 0, 5])
    if kind in (DurationFormat, PeriodFormat):
        options["max_length"] = chance.choice([None, 3, 5, 8, 20, 64, 512])
        options["min_length"] = chance.choice([None, 0, 2, 4, 6])
        if (options["min_length"] or 0) > (options["max_length"] or 64):
            options["min_length"] = None
        step = chance.choice([None, 1, 2, 3, 12, 10**9])
        if step is not None:
            options["multiple_of"] = Duration(step) if kind is DurationFormat else Period(step)
    if kind in (TimeFormat, DateTimeFormat, DurationFormat):
        options["fraction_digits"] = chance.choice([None, 0, 3, 6, 9])
    if kind in (TimeFormat, DateTimeFormat):
        options["z_reading"] = chance.choice(["rfc9557", "rfc3339"])
    if chance.random() < 0.5:
        options["max" if chance.random() < 0.5 else "exclusive_max"] = _value(kind, chance)
    return options


def _fields_of(kind: Any, chance: random.Random) -> tuple[Any, ...]:
    """Fields of a value of the format's, some past what the form can write."""
    if kind is EpochSecondsFormat:
        bounds = [0, 1, -1, 7, 1659578233, -62167219200, 253402300799, 10**15 - 1, -(10**15)]
        return (chance.choice([*bounds, chance.randint(-(10**16), 10**16)]),)
    if kind is DurationFormat:
        return (chance.choice([0, 1, -1, 10**9, 2**63 - 1, -(2**63) + 1, 2**63, 1234567891]),)
    if kind is PeriodFormat:
        return (chance.choice([0, 1, -1, 12, 13, 2**31 - 1, -(2**31), 2**31, -(2**31) - 1]),)
    date = (chance.choice([0, 1, 1970, 2026, 9999, -1, 10_000]), chance.randint(1, 12), 1)
    offset = chance.choice([0, 0, 90, -330, 1439, -1439])
    unknown = offset == 0 and chance.random() < 0.5
    clock = (
        chance.randint(0, 23),
        chance.randint(0, 59),
        chance.randint(0, 59),
        chance.choice([0, 5, 500_000_000, 999_999_999, 120_000]),
        offset,
        unknown,
    )
    if kind is DateFormat:
        return date
    if kind is TimeFormat:
        return clock
    return (*date, *clock)


def _value(kind: Any, chance: random.Random) -> Any:
    if kind is EpochSecondsFormat:
        # A count's bound is an integer, as the library takes it.
        return chance.choice([0, 1, 1659578233, 253402300799, 10**14])
    while True:
        fields = _fields_of(kind, chance)
        try:
            return _made(kind, fields)
        except ValueError:
            continue


def _made(kind: Any, fields: tuple[Any, ...]) -> Any:
    value = NAMED[kind][0]
    if kind is EpochSecondsFormat:
        return EpochInstant(fields[0] * 10**9)
    if kind in (TimeFormat, DateTimeFormat):
        *clock, offset, unknown = fields
        return value(*clock, offset_minutes=offset, unknown_offset=unknown)
    return value(*fields)


@pytest.mark.parametrize("kind", FORMATS, ids=lambda k: k.__name__)
def test_a_refused_write_answers_nothing_and_a_written_text_reads_back(kind: Any) -> None:
    chance = random.Random(f"write {kind.__name__}")
    checked = 0
    for _ in range(6_000):
        try:
            fmt = kind(**_random_options(kind, chance))
        except ValueError:
            continue
        fields = _fields_of(kind, chance)
        writable = fmt.is_writable_value(*fields)
        try:
            written = fmt.write_value(*fields)
        except _ERRORS:
            assert not writable
            continue
        assert writable
        checked += 1
        # What a format writes, it reads back to the same fields, through every read.
        assert fmt.read_value(written, _fields) == fields
        value = read_of(fmt, written)
        assert value == _made(kind, fields)
        assert write_of(fmt, value) == written
        assert fmt.read_str(written) == fmt.write_str(written) == written
        assert read_of(fmt, written.encode()) == value
        if kind in (DurationFormat, PeriodFormat):
            assert fmt.read_int(written) == fields[0]
            assert fmt.write_int(fields[0]) == written
        if kind is EpochSecondsFormat:
            assert fmt.read(written) == fields[0]
            assert fmt.write(fields[0]) == written
    assert checked > 500


@pytest.mark.parametrize("kind", FORMATS, ids=lambda k: k.__name__)
def test_what_a_format_reads_it_writes_but_where_a_length_judges_the_spelling(kind: Any) -> None:
    chance = random.Random(f"read {kind.__name__}")
    pieces = {
        DateFormat: ["2026-01-31", "0000-02-29", "9999-12-31", "2026-02-29"],
        TimeFormat: [
            "23:59:59Z",
            "00:00:00.5z",
            "12:00:00-00:00",
            "12:00:00+00:00",
            "01:02:03.10+05:30",
        ],
        DateTimeFormat: [
            "2026-01-31T23:59:59.000Z",
            "0000-01-01t00:00:00+23:59",
            "9999-12-31T23:59:59-23:59",
        ],
        DurationFormat: [
            "P1D",
            "PT24H",
            "P1W",
            "PT0.5S",
            "-P1DT1S",
            "PT0S",
            "PT1H1S",
            "P0D",
            "PT000001M",
        ],
        PeriodFormat: ["P1Y", "P12M", "-P0Y0M", "P1Y11M", "P0013M"],
        EpochSecondsFormat: ["0", "-0", "7", "007", "-0001", "1659578233", "-1", "00000000000001"],
    }[kind]
    exceptions = 0
    for _ in range(4_000):
        text = chance.choice(pieces)
        try:
            fmt = kind(**_random_options(kind, chance))
        except ValueError:
            continue
        value = try_read_of(fmt, text)
        if value is None:
            assert not fmt.is_writable_str(text)
            continue
        # The text as read is written as given, under every option.
        assert fmt.write_str(text) == text
        if fmt.is_writable_value(*fmt.read_value(text, _fields)):
            written = write_of(fmt, value)
            assert read_of(fmt, written) == value
            continue
        # The one exception: a span or a count written in its one spelling, of a length the format
        # refuses.
        exceptions += 1
        assert kind in (DurationFormat, PeriodFormat, EpochSecondsFormat)
        written = write_of(kind(max_length=512), value)
        assert not fmt.min_length <= len(written) <= fmt.max_length
    assert exceptions > 0 or kind not in (DurationFormat, PeriodFormat, EpochSecondsFormat)


def test_a_value_function_is_called_once_after_the_text_is_judged_and_never_answers_none() -> None:
    calls: list[tuple[Any, ...]] = []

    def made(*fields: Any) -> tuple[Any, ...]:
        calls.append(fields)
        return fields

    assert DateTimeFormat.STANDARD.read_value("2026-01-31T10:00:00.5-00:00", made) == (
        2026,
        1,
        31,
        10,
        0,
        0,
        500_000_000,
        0,
        True,
    )
    assert calls == [(2026, 1, 31, 10, 0, 0, 500_000_000, 0, True)]
    calls.clear()
    # A text refused, by its form or by an option on the value, calls nothing.
    with pytest.raises(DateTimeSyntaxError):
        DateFormat.STANDARD.read_value("2026-02-30", made)
    with pytest.raises(DateTimeConstraintError):
        DateFormat(min=Date(2027, 1, 1)).read_value("2026-02-28", made)
    assert DateFormat.STANDARD.try_read_value("2026-02-30", made) is None
    assert calls == []
    # The library's values are made by their fields, in the order they are handed.
    assert DateFormat.STANDARD.read_value("2026-01-31", Date) == Date(2026, 1, 31)
    assert DurationFormat.STANDARD.read_value("-PT1S", Duration) == Duration(-(10**9))
    assert PeriodFormat.STANDARD.read_value("P1Y1M", Period) == Period(13)
    assert EpochSecondsFormat.STANDARD.read_value("-0", made) == (0,)
    assert EpochSecondsFormat.STANDARD.read_value("-5", int) == -5
    assert TimeFormat(z_reading="rfc3339").read_value("10:00:00Z", made)[-2:] == (0, False)
    # A function that answers None breaks its type, and is held to it at run time.
    nothing: Any = lambda *fields: None  # noqa: E731
    for kind in FORMATS:
        text = {
            DateFormat: "2026-01-31",
            TimeFormat: "10:00:00Z",
            DateTimeFormat: "2026-01-31T10:00:00Z",
            DurationFormat: "PT1S",
            PeriodFormat: "P1M",
            EpochSecondsFormat: "1",
        }[kind]
        for read in (kind.STANDARD.read_value, kind.STANDARD.try_read_value):
            with pytest.raises(TypeError, match=r"^the value function answered None"):
                read(text, nothing)


def test_octets_are_read_in_place_and_a_bytearray_is_let_go() -> None:
    buffer = bytearray(b"\xffx2026-01-31T00:00:00Zyy")
    assert DateTimeFormat.STANDARD.read(buffer, 2, 22) == OffsetDateTime(
        2026, 1, 31, 0, 0, 0, offset_minutes=0, unknown_offset=True
    )
    assert DateTimeFormat.STANDARD.read_str(memoryview(buffer), 2, 22) == "2026-01-31T00:00:00Z"
    assert type(DurationFormat.STANDARD.read_str(b"PT1S")) is str
    # No view of it is held after a read, a refused one among them.
    with pytest.raises(DateTimeSyntaxError):
        DateTimeFormat.STANDARD.read(buffer)
    buffer.extend(b"more")
    del buffer[:]
    # Nor after a read that raises from within, while its error and the error's frames are held.
    buffer.extend(b"PT1S")
    with pytest.raises(TypeError) as caught_type:
        DurationFormat.STANDARD.read(buffer, 1.5)  # type: ignore[arg-type]
    held = caught_type.value
    buffer.extend(b"more")
    del buffer[:]
    assert held.__traceback__ is not None
    # An octet beyond ASCII is no character of a form, refused where it stands, as one of UTF-8.
    for octets, reason, index in (
        (b"2026-01-3\xc3\xa9", "DIGIT", 9),
        (b"\xed\xa0\x80", "DIGIT", 0),
        (b"2026\xff", "SEPARATOR", 4),
    ):
        with pytest.raises(DateTimeSyntaxError) as caught:
            DateFormat.STANDARD.read(octets)
        assert (caught.value.reason, caught.value.index) == (reason, index)
    # A length counts the code points of the octets, a maximal ill-formed part as one.
    assert DurationFormat(max_length=4).is_valid(b"PT1S")
    with pytest.raises(SpanConstraintError) as length:
        DurationFormat(max_length=4).read(b"PT\xe2\x82\xff\xff")
    assert length.value.constraint == "MAX_LENGTH"
    with pytest.raises(SpanSyntaxError) as span:
        DurationFormat(max_length=5).read(b"PT\xe2\x82\xff\xff")
    assert (span.value.reason, span.value.index) == ("DIGIT", 2)


def test_a_format_is_shared_between_threads() -> None:
    fmt = DateTimeFormat(fraction_digits=3, z_reading="rfc3339")
    texts = [f"2026-01-{day:02d}T10:00:00.{day:03d}+05:30" for day in range(1, 29)]
    errors: list[BaseException] = []

    def work() -> None:
        try:
            for text in texts * 50:
                value = fmt.read(text)
                assert fmt.read(fmt.write(value)) == value
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []


# A caller that binds a field's type to one read and one write, by shape and with no table of
# names, as a serializer of a schema would.


def _bindings(fmt: Any) -> dict[str, tuple[Callable[..., Any], ...]]:
    """For each type a read answers, the one read of a text and the writes of that type."""
    reads: dict[Any, list[Callable[..., Any]]] = {}
    writes: dict[Any, list[Callable[..., Any]]] = {}
    for name, member in inspect.getmembers(fmt, inspect.ismethod):
        if name.startswith("_"):
            continue
        hints = get_type_hints(member)
        parameters = list(inspect.signature(member).parameters.values())
        answer = hints.get("return")
        # A quiet read answers a union with None, and the check a bool: neither is a read bound.
        shape = [p.name for p in parameters] == ["text", "pos", "endpos"]
        if shape and answer is not bool and not getattr(answer, "__args__", None):
            reads.setdefault(answer, []).append(member)
        if (
            len(parameters) == 1
            and answer is str
            and parameters[0].kind is parameters[0].POSITIONAL_ONLY
        ):
            written = hints[parameters[0].name]
            if inspect.isclass(written):
                writes.setdefault(written, []).append(member)
    assert all(len(found) == 1 for found in reads.values()), reads
    return {answer.__name__: (found[0], *writes[answer]) for answer, found in reads.items()}


def test_a_caller_binds_each_type_by_shape() -> None:
    texts: dict[Any, str] = {
        DateFormat: "2026-01-31",
        TimeFormat: "10:00:00+05:30",
        DateTimeFormat: "2026-01-31T10:00:00+05:30",
        DurationFormat: "PT1H",
        PeriodFormat: "P1Y",
    }
    for kind, text in texts.items():
        for fmt in (kind.STANDARD, kind()):
            bound = _bindings(fmt)
            value = NAMED[kind][0]
            spans = kind in (DurationFormat, PeriodFormat)
            assert sorted(bound) == sorted([value.__name__, "str", *(["int"] if spans else [])])
            for read, *written in bound.values():
                assert written
                # A span's count has two writes of one ``int``: ``write_int`` and ``write_value``,
                # which take the one count alike and answer alike.
                answers = {write(read(text)) for write in written}
                assert answers == {text}
