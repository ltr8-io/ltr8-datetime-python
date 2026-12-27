"""
The project's conformance suite, the hub's ``conformance/cases/`` at the commit ``SUITE_PIN`` names,
which ``scripts/fetch-suite.sh`` brings into ``.suite/``.

``run_suite`` asks every case of a suite of the library and reports what it asked and what failed.
The test of the real suite and the tests that plant a wrong answer both go through it. A suite that
is not fetched, or is of another commit, fails. ``LTR8_HUB_DATETIME`` names a checkout of the hub to
read in place of ``.suite/``, so that a change of the suite is tried before the pin moves, and a
copy with wrong answers planted in it is shown to fail.
"""

import ast
import os
import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any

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
    OffsetTime,
    Period,
    PeriodFormat,
    SpanConstraintError,
    SpanLimitError,
    SpanSyntaxError,
    SpanTextError,
    TimeFormat,
)
from tests import LONE
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Family,
    Format,
    NoFormat,
    Refused,
    Shape,
    Written,
    read_suite,
)

ROOT = Path(__file__).resolve().parent.parent

# The cases of each file at the commit pinned, from the hub's table of the families, so that a
# moved pin shows what it brings.
FAMILIES = {
    "choice-duration-forms.json": 16,
    "choice-fraction-length.json": 22,
    "choice-leap-second.json": 11,
    "choice-length-limit.json": 200,
    "choice-span-range.json": 29,
    "choice-writing.json": 46,
    "choice-z-reading.json": 812,
    "date-fields.json": 428,
    "date-grammar.json": 122,
    "date-time-grammar.json": 192,
    "duration-grammar.json": 375,
    "duration-values.json": 43,
    "epoch-seconds-digits.json": 360,
    "epoch-seconds-grammar.json": 394,
    "epoch-seconds-leading-zeros.json": 75,
    "epoch-seconds-length.json": 92,
    "epoch-seconds-options.json": 357,
    "epoch-seconds-range.json": 127,
    "epoch-seconds-writing.json": 33,
    "first-fault.json": 35,
    "fractions.json": 108,
    "host-patterns.json": 322,
    "host-values.json": 328,
    "module-tables.json": 98,
    "octets.json": 457,
    "offsets.json": 72,
    "options.json": 513,
    "period-grammar.json": 158,
    "period-values.json": 22,
    "rfc-examples.json": 9,
    "sampled.json": 399,
    "time-fields.json": 99,
    "time-grammar.json": 461,
}
TOTAL = 6_815
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {
    "octets": 511,
    "lone_surrogates": 27,
    "YEAR": 8,
    "MAGNITUDE": 4,
    "MONTHS_RANGE": 2,
    "FRACTION": 15,
    "epoch_seconds": 1_451,
    "max_digits": 360,
}
# The port lacks none. A format reads octets as it reads a ``str``. Its values refuse in their
# making a year outside 0000 to 9999, a duration past 2^63 - 1 nanoseconds and a period past 32 bits
# of months, and a format's ``write_value`` and ``write_int`` take such fields and refuse them,
# which asks ``YEAR``, ``MAGNITUDE`` and ``MONTHS_RANGE``. A ``str`` holds a lone surrogate.
DECLARED: frozenset[str] = frozenset()
SKIPPED: dict[str, int] = {}
# The cases that state an option below 0, which an unsigned integer could not hold. This port holds
# them, and refuses each.
BELOW_ZERO = {
    "choice-length-limit.duration.refused.1",
    "choice-length-limit.duration.refused.2",
    "choice-length-limit.period.refused.1",
    "choice-length-limit.period.refused.2",
    "options.time.124",
    "options.date-time.77",
    "options.duration.147",
    "epoch-seconds-length.refused.1",
    "epoch-seconds-length.refused.2",
    "epoch-seconds-digits.refused.2",
}
FORMATS_OF_THE_SUITE = {
    "epoch-seconds": 1_451,
    "date": 872,
    "time": 1_549,
    "date-time": 1_283,
    "duration": 1_061,
    "period": 599,
}
# The cases that read a text to a value and write it, by format, and the cases that write a value.
ACCEPTED = {
    "epoch-seconds": 423,
    "date": 310,
    "time": 471,
    "date-time": 438,
    "duration": 229,
    "period": 117,
}
VALUES_WRITTEN = 166
# The cases of fields that no text holds, which a write of them refuses: 14 of a year, a duration
# and a period, and 15 of an instant with a fraction of a second.
VALUES_REFUSED = 29

# What the hub's README says of the formats.

_LARGEST = 2**53 - 1
_DATE_TIME_REASONS = {
    "DIGIT": True,
    "SEPARATOR": True,
    "OFFSET": True,
    "END": True,
    "TRAILING": True,
    "FRACTION_LENGTH": True,
    "MONTH": True,
    "DAY": True,
    "HOUR": True,
    "MINUTE": True,
    "SECOND": True,
    "LEAP_SECOND": True,
    "OFFSET_HOUR": True,
    "OFFSET_MINUTE": True,
    # The writer's: a value has no position.
    "YEAR": False,
}
_SPAN_REASONS = {
    "DIGIT": True,
    "DESIGNATOR": True,
    "COMPONENT": True,
    "ORDER": True,
    "END": True,
    "TRAILING": True,
    "EMPTY": True,
    "FRACTION_LENGTH": True,
    "MAGNITUDE": True,
    "MONTHS_RANGE": True,
}
BOUNDS = ("min", "exclusive_min", "max", "exclusive_max")
VALUE_OPTIONS = (*BOUNDS, "fraction_digits", "multiple_of")


def _is_int(value: Any) -> bool:
    return type(value) is int and abs(value) <= _LARGEST


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and not any(0xD800 <= ord(c) < 0xE000 for c in value)


def _fields(**kinds: Callable[[Any], bool]) -> Shape:
    def shape(value: Any) -> bool:
        return (
            isinstance(value, dict)
            and value.keys() == kinds.keys()
            and all(kind(value[name]) for name, kind in kinds.items())
        )

    return shape


def _bool(value: Any) -> bool:
    return type(value) is bool


def _count(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"-?(0|[1-9][0-9]*)", value) is not None


_DATE = {"year": _is_int, "month": _is_int, "day": _is_int}
_CLOCK = {
    "hour": _is_int,
    "minute": _is_int,
    "second": _is_int,
    "nanosecond": _is_int,
    "offset_minutes": _is_int,
    "unknown_offset": _bool,
}
_BOUNDS_OF: dict[str, Shape] = dict.fromkeys(BOUNDS, _is_text)
_LENGTHS_OF: dict[str, Shape] = {"min_length": _is_int, "max_length": _is_int}
_FRACTION: dict[str, Shape] = {"fraction_digits": _is_int}
_Z_READING: dict[str, Shape] = {"z_reading": lambda value: value in ("rfc9557", "rfc3339")}
_STEP: dict[str, Shape] = {"multiple_of": _is_text}


def _described(
    shape: Shape, options: Mapping[str, Shape], reasons: Mapping[str, bool], defaults: set[str]
) -> Format:
    return Format(
        shape, options, reasons, frozenset(options), frozenset(defaults), reads=True, writes=True
    )


def _epoch_value(value: Any) -> bool:
    """A count read, with its text and at times its date-time, or an instant to write."""
    if not isinstance(value, dict):
        return False
    if value.keys() == {"seconds", "nanosecond"}:
        return _is_int(value["seconds"]) and _is_int(value["nanosecond"])
    return (
        value.keys() in ({"seconds", "text"}, {"seconds", "text", "date_time"})
        and _is_int(value["seconds"])
        and _count(value["text"])
        and _is_text(value.get("date_time", ""))
    )


_EPOCH_OPTIONS: dict[str, Shape] = (
    dict.fromkeys(BOUNDS, lambda value: type(value) is int)
    | _LENGTHS_OF
    | {"allow_leading_zeros": _bool, "max_digits": _is_int}
)

FORMATS = {
    "epoch-seconds": Format(
        _epoch_value,
        _EPOCH_OPTIONS,
        {"DIGIT": True, "FRACTION": False},
        frozenset(_EPOCH_OPTIONS),
        frozenset({"min", "max", "max_length"}),
        reads=True,
        writes=True,
    ),
    "date": _described(_fields(**_DATE), _BOUNDS_OF, _DATE_TIME_REASONS, set()),
    "time": _described(
        _fields(**_CLOCK), _BOUNDS_OF | _FRACTION | _Z_READING, _DATE_TIME_REASONS, set()
    ),
    "date-time": _described(
        _fields(**_DATE, **_CLOCK),
        _BOUNDS_OF | _FRACTION | _Z_READING,
        _DATE_TIME_REASONS,
        set(),
    ),
    "duration": _described(
        _fields(nanoseconds=_count),
        _BOUNDS_OF | _LENGTHS_OF | _FRACTION | _STEP,
        _SPAN_REASONS | {"MAGNITUDE": True},
        {"max_length"},
    ),
    "period": _described(
        _fields(months=_is_int),
        _BOUNDS_OF | _LENGTHS_OF | _STEP,
        _SPAN_REASONS,
        {"max_length"},
    ),
}

# What the library answers, as the suite states it.

Read = Callable[..., Any]
Text = str | bytes | bytearray
_VALUES: dict[str, Any] = {
    "epoch-seconds": EpochInstant,
    "date": Date,
    "time": OffsetTime,
    "date-time": OffsetDateTime,
    "duration": Duration,
    "period": Period,
}
_FORMATS: dict[str, Any] = {
    "epoch-seconds": EpochSecondsFormat,
    "date": DateFormat,
    "time": TimeFormat,
    "date-time": DateTimeFormat,
    "duration": DurationFormat,
    "period": PeriodFormat,
}
# The read and the write of each format to the library's value: the bare read and write of the
# format's own type, and of a count of seconds, whose own type is the count, the instant's by name.
_NAMED = {
    "epoch-seconds": "read_epoch_instant",
    "date": "read",
    "time": "read",
    "date-time": "read",
    "duration": "read",
    "period": "read",
}


def _named(kind: str, verb: str) -> str:
    """The name of the read, write or check of the library's value of a format, by its verb."""
    return _NAMED[kind].replace("read", verb, 1)


# The read and the write of a count: a span's ``read_int``, and a count of seconds' own ``read``.
def _counted(kind: str, verb: str) -> str:
    return verb if kind == "epoch-seconds" else f"{verb}_int"


# The fields that ``read_value`` hands and ``write_value`` takes, in the hub's order.
FIELDS = {
    "epoch-seconds": ("seconds",),
    "date": ("year", "month", "day"),
    "time": ("hour", "minute", "second", "nanosecond", "offset_minutes", "unknown_offset"),
    "date-time": (
        "year",
        "month",
        "day",
        "hour",
        "minute",
        "second",
        "nanosecond",
        "offset_minutes",
        "unknown_offset",
    ),
    "duration": ("nanoseconds",),
    "period": ("months",),
}
_SPANS = ("duration", "period")
# The formats of a count, read and written as an ``int`` too, and held to a length.
_COUNTED = (*_SPANS, "epoch-seconds")
_EPOCH = "epoch-seconds"
_WIDEST = 999_999_999_999_999
# The writer of every count a bound may be, of any length: the text a case states of a count is
# what it writes. A format writes only what its own read reads, which a case's options may refuse.
_EPOCH_WRITER = EpochSecondsFormat(min=-_WIDEST, max=_WIDEST, max_length=512)
_NANOSECONDS = 10**9


def _bound(fmt: str, text: str) -> Any:
    """A bound as the library takes it: the value that the text is, read with no option."""
    if fmt in _SPANS:
        return _read_of(_FORMATS[fmt](max_length=512), fmt)(text)
    return _read_of(_FORMATS[fmt].STANDARD, fmt)(text)


def options_of(case: Case, *, without: tuple[str, ...] = ()) -> dict[str, Any]:
    """The options of the case as the library takes them: a bound is a value, and not its text."""
    made: dict[str, Any] = {}
    for name, option in case.options.items():
        if name in without:
            continue
        # A count's bound is an integer, as the library takes it.
        converted = case.format != _EPOCH and name in (*BOUNDS, "multiple_of")
        made[name] = _bound(case.format, option) if converted else option
    return made


def format_of(case: Case, **changes: Any) -> Any:
    """The format of the case's options, with ``changes`` in place of some."""
    return _FORMATS[case.format](**(options_of(case) | changes))


def z_reading_of(case: Case) -> str:
    """The reading of ``Z`` that the case is read and written under: the default where unset."""
    return str(case.options.get("z_reading", "rfc9557"))


def _read_of(fmt: Any, kind: str, prefix: str = "") -> Read:
    return getattr(fmt, prefix + _NAMED[kind])  # type: ignore[no-any-return]


def _reads(case: Case) -> Iterator[tuple[str, Read, Read, Read]]:
    """
    Each read the library has for the case's format, made with its options: its name, the read that
    raises, the one that answers None, and the one that answers whether. A case that sets no option
    is asked of the format of no option and of one made with none. Each format is asked through
    every read it has: to the library's value, through a function of the fields, to a count where it
    has one, and of the text as given, each made to answer the library's value so that one
    judgement holds them all.
    """
    made = [format_of(case)]
    if not case.options:
        made.insert(0, _FORMATS[case.format].STANDARD)
    kind = case.format
    for number, fmt in enumerate(made):
        name = "format" if number == len(made) - 1 else "STANDARD"
        named = _NAMED[kind]
        yield f"{name}.{named}", _read_of(fmt, kind), _read_of(fmt, kind, "try_"), fmt.is_valid
        yield f"{name}.read_value", *_through_fields(fmt, kind)
        if kind in _COUNTED:
            yield f"{name}.{_counted(kind, 'read')}", *_through_count(fmt, kind)
        yield f"{name}.read_str", *_through_str(fmt, kind)


def _through_fields(fmt: Any, kind: str) -> tuple[Read, Read, Read]:
    """The read through a function of the caller's, handed the fields by position, once."""

    def made(calls: list[tuple[Any, ...]]) -> Callable[..., tuple[Any, ...]]:
        def value(*fields: Any) -> tuple[Any, ...]:
            calls.append(fields)
            return fields

        return value

    def of(calls: list[tuple[Any, ...]], fields: tuple[Any, ...] | None) -> Any:
        if fields is None:
            if calls:
                raise AssertionError("the value function was called for a text refused")
            return None
        if calls != [fields]:
            raise AssertionError(f"the value function was called {len(calls)} times")
        return made_of(kind, fields)

    def read(text: Text, pos: int, endpos: int) -> Any:
        calls: list[tuple[Any, ...]] = []
        try:
            fields = fmt.read_value(text, made(calls), pos, endpos)
        except Exception:
            if calls:
                raise AssertionError("the value function was called for a text refused") from None
            raise
        return of(calls, fields)

    def attempt(text: Text, pos: int, endpos: int) -> Any:
        calls: list[tuple[Any, ...]] = []
        return of(calls, fmt.try_read_value(text, made(calls), pos, endpos))

    return read, attempt, fmt.is_valid


def _through_count(fmt: Any, kind: str) -> tuple[Read, Read, Read]:
    """The read to the signed count, nanoseconds or months, made the library's value."""

    def read(text: Text, pos: int, endpos: int) -> Any:
        count = getattr(fmt, _counted(kind, "read"))(text, pos, endpos)
        if type(count) is not int:
            raise AssertionError(f"the count's read answered a {type(count).__name__}")
        return made_of(kind, (count,))

    def attempt(text: Text, pos: int, endpos: int) -> Any:
        count = getattr(fmt, _counted(kind, "try_read"))(text, pos, endpos)
        return None if count is None else made_of(kind, (count,))

    return read, attempt, fmt.is_valid


def _through_str(fmt: Any, kind: str) -> tuple[Read, Read, Read]:
    """The read of the text as given, which answers the range read, as a ``str``."""

    def given(text: Text, pos: int, endpos: int, read: str | None) -> Any:
        if read is None:
            return None
        part = text[max(pos, 0) : endpos]
        expected = part if isinstance(part, str) else part.decode("ascii")
        if read != expected or type(read) is not str:
            raise AssertionError(f"read_str answered {read!a}, and not the text as given")
        return _read_of(fmt, kind)(text, pos, endpos)

    def read(text: Text, pos: int, endpos: int) -> Any:
        return given(text, pos, endpos, fmt.read_str(text, pos, endpos))

    def attempt(text: Text, pos: int, endpos: int) -> Any:
        return given(text, pos, endpos, fmt.try_read_str(text, pos, endpos))

    return read, attempt, fmt.is_valid


# A case is asked of its text alone, and of its text in a larger one whose characters on either side
# would change the answer if they were read, and whose length in UTF-8 is not its length. Octets
# stand among octets of the same, and one that is no UTF-8 in place of the lone surrogate.
_BEFORE = '\U000000e9/*;a="'
_AFTER = f'";b=\U0001f600{LONE}/'
_BEFORE_OCTETS = _BEFORE.encode()
_AFTER_OCTETS = '";b=\U0001f600'.encode() + b"\xff/"
# A count stands where the hub's README puts it: a digit and a character beyond U+FFFF before, and
# digits after, which a read past the range would take.
_AROUND_A_COUNT = ("5\U0001f600", "00")

# How many cases were asked the writer, for the test that counts them.
WRITTEN: Counter[str] = Counter()


def value_of(fmt: str, value: Any) -> dict[str, Any]:
    """The fields of a value that a read answered, as the suite states a value."""
    if isinstance(value, EpochInstant):
        if value.nanosecond != 0:
            raise AssertionError("a count read holds a fraction of a second")
        return {
            "seconds": value.epoch_seconds,
            "text": _EPOCH_WRITER.write(value.epoch_seconds),
        }
    if isinstance(value, Duration):
        return {"nanoseconds": str(value.nanoseconds)}
    if isinstance(value, Period):
        return {"months": value.months}
    return {name: getattr(value, name) for name in FIELDS[fmt]}


def parts_of(fmt: str, fields: Mapping[str, Any]) -> tuple[Any, ...]:
    """The fields the suite states, by position, as ``write_value`` takes them."""
    if fmt == "duration":
        return (int(fields["nanoseconds"]),)
    if fmt == _EPOCH:
        return (fields["seconds"],)
    return tuple(fields[name] for name in FIELDS[fmt])


def made_from(fmt: str, fields: Mapping[str, Any]) -> Any:
    """The library's value made of the fields that the suite states."""
    if fmt == _EPOCH:
        return EpochInstant(fields["seconds"] * _NANOSECONDS + fields.get("nanosecond", 0))
    return made_of(fmt, parts_of(fmt, fields))


def made_of(fmt: str, parts: tuple[Any, ...]) -> Any:
    """The library's value made of the fields by position, as ``read_value`` hands them."""
    if fmt in ("time", "date-time"):
        *clock, offset, unknown = parts
        return _VALUES[fmt](*clock, offset_minutes=offset, unknown_offset=unknown)
    if fmt == _EPOCH:
        return EpochInstant(parts[0] * _NANOSECONDS)
    return _VALUES[fmt](*parts)


def marks_of(case: Case) -> frozenset[str]:
    """
    The capabilities a case marks: the reader's, and the hub's own, ``epoch_seconds`` of a case of
    a count and ``max_digits`` of one whose options hold it.
    """
    marks = set(case.capabilities)
    if case.format == _EPOCH:
        marks.add("epoch_seconds")
        if "max_digits" in case.options:
            marks.add("max_digits")
    return frozenset(marks)


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    if isinstance(case.outcome, NoFormat):
        try:
            format_of(case)
        except ValueError:
            return []
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"options: the options raise {error!r}, and not a ValueError"]
        return ["options: the options make a format"]
    if case.value is not None:
        return _judge_written_value(case)
    text: Text
    if case.text is not None:
        text = case.text
    elif case.octets is not None:
        # A ``bytearray``, which a read that kept a view of it would leave unable to resize.
        text = bytearray(case.octets)
    else:
        raise AssertionError(f"{case.id} has no text")
    failures = _judge_text(case, text)
    failures += _judge_violation(case)
    if isinstance(case.outcome, Accepted):
        failures += _judge_accepted(case, case.outcome)
    return failures


def _judge_text(case: Case, text: Text) -> list[str]:
    """Every read of the text, whole, in a larger one, quiet, the check, and of its UTF-8."""
    failures: list[str] = []
    wanted = _expected(case, 0)
    for name, read, attempt, valid in _reads(case):
        answer = _answer(case.format, read, text, 0, len(text))
        if answer != wanted:
            failures.append(f"read: {name}: {answer}, and not {wanted}")
        larger: Text
        before, after = _AROUND_A_COUNT if case.format == _EPOCH else (_BEFORE, _AFTER)
        if isinstance(text, str):
            larger, start = before + text + after, len(before)
        elif case.format == _EPOCH:
            larger, start = before.encode() + text + after.encode(), len(before.encode())
        else:
            larger, start = _BEFORE_OCTETS + text + _AFTER_OCTETS, len(_BEFORE_OCTETS)
        expected = _expected(case, start)
        answer = _answer(case.format, read, larger, start, start + len(text))
        if answer != expected:
            failures.append(f"range: {name} in a larger text: {answer}, and not {expected}")
        tried = _answer(case.format, attempt, text, 0, len(text), raising=False)
        if tried != (wanted if wanted[0] == "read" else ("read", None)):
            failures.append(f"try: {name}, the read that answers None: {tried}")
        if valid(text, 0, len(text)) is not (wanted[0] == "read"):
            failures.append(f"valid: is_valid of {name}: {wanted[0] != 'read'}")
        if isinstance(text, bytearray):
            # No read keeps a view of the octets, refused or not, so that they can be resized.
            text.append(0)
            del text[-1]
        if isinstance(text, str) and not _holds_a_lone_surrogate(text):
            # The text's UTF-8 is read as the text is, an index counting its octets.
            octets = text.encode()
            answer = _answer(case.format, read, bytearray(octets), 0, len(octets))
            converted = _in_octets(wanted, text)
            if answer != converted:
                failures.append(f"read: {name} of the UTF-8: {answer}, and not {converted}")
    if isinstance(text, str) and not isinstance(case.outcome, Accepted):
        # A text the read refuses is refused by the write of it as given, for the same reason.
        given = _answer(case.format, format_of(case).write_str, text)
        if given != wanted:
            failures.append(f"read: write_str of the text: {given}, and not {wanted}")
    return failures


def _holds_a_lone_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(c) < 0xE000 for c in text)


def _in_octets(answer: tuple[object, ...], text: str) -> tuple[object, ...]:
    """An answer whose index counts code points, with that index counting the text's octets."""
    if answer[0] in ("refused", "limit") and isinstance(answer[2], int):
        return (*answer[:2], len(text[: answer[2]].encode()))
    return answer


def _written(value: Any, case: Case) -> str:
    """The text of a value as the value writes it: under the reading of ``Z`` of the case."""
    if case.format in ("time", "date-time"):
        written = value.text(z_reading_of(case))
        # The plain writer is the default's.
        assert str(value) == value.text("rfc9557")
        return str(written)
    if case.format == _EPOCH:
        # A count's text is the host's text of the integer.
        return str(value.epoch_seconds)
    return str(value)


def _writer(case: Case) -> Any:
    """The format that writes a value of the case: its reading of ``Z``, and no other option."""
    if case.format in ("time", "date-time"):
        return _FORMATS[case.format](z_reading=z_reading_of(case))
    return _FORMATS[case.format].STANDARD


def _writes(case: Case, writer: Any, value: Any) -> list[tuple[str, Callable[[], Any]]]:
    """Each write of the format: of the library's value, of its fields, and of a count."""
    if case.format == _EPOCH:
        # The count of a value to write may be past every bound, which no read answers.
        parts: tuple[Any, ...] = (value.epoch_seconds,)
    else:
        parts = parts_of(case.format, value_of(case.format, value))
    writes: list[tuple[str, Callable[[], Any]]] = [
        (
            _named(case.format, "write"),
            lambda: getattr(writer, _named(case.format, "write"))(value),
        ),
        ("write_value", lambda: writer.write_value(*parts)),
    ]
    if case.format in _COUNTED:
        counted = _counted(case.format, "write")
        writes.append((counted, lambda: getattr(writer, counted)(*parts)))
    return writes


def _judge_written_value(case: Case) -> list[str]:
    """A case of a value: the library writes it, or refuses its fields for want of a text."""
    WRITTEN[case.id] += 1
    if case.format == _EPOCH:
        return _judge_written_instant(case)
    parts = parts_of(case.format, case.value)
    writer = _writer(case)
    if isinstance(case.outcome, Refused):
        # No value of the library holds the fields, so they are written as fields alone.
        wanted = ("unwritable", case.outcome.reason, case.outcome.index)
        failures = []
        answer = _answer(case.format, lambda: writer.write_value(*parts))
        if answer != wanted:
            failures.append(f"value: write_value: {answer}, and not {wanted}")
        if writer.is_writable_value(*parts):
            failures.append("value: is_writable_value is true of fields refused")
        if case.format in _SPANS:
            answer = _answer(case.format, lambda: writer.write_int(*parts))
            if answer != wanted:
                failures.append(f"value: write_int: {answer}, and not {wanted}")
        try:
            made_from(case.format, case.value)
        except ValueError:
            pass
        else:
            failures.append("value: the library's value holds fields that have no text")
        return failures
    assert isinstance(case.outcome, Written)
    try:
        value = made_from(case.format, case.value)
    except ValueError as error:
        return [f"value: the fields make no value: {error}"]
    failures = []
    written = _written(value, case)
    if written != case.outcome.text:
        failures.append(f"value: {written!a}, and not {case.outcome.text!a}")
    for name, write in _writes(case, writer, value):
        answer = _answer(case.format, write)
        if answer != ("written", case.outcome.text):
            failures.append(f"value: {name}: {answer}, and not {case.outcome.text!a}")
    return failures


def _judge_written_instant(case: Case) -> list[str]:
    """
    A case of an instant: the widest writer writes it, or refuses a fraction of a second; where it
    holds none, the count is written too. A count past the widest bounds is refused for them.
    """
    instant = made_from(case.format, case.value)
    failures = []
    if isinstance(case.outcome, Refused):
        wanted: tuple[object, ...] = ("unwritable", case.outcome.reason, case.outcome.index)
        answer = _answer(case.format, _EPOCH_WRITER.write_epoch_instant, instant)
        if answer != wanted:
            failures.append(f"value: write_epoch_instant: {answer}, and not {wanted}")
        if _EPOCH_WRITER.is_writable_epoch_instant(instant):
            failures.append("value: is_writable_epoch_instant is true of an instant refused")
        return failures
    assert isinstance(case.outcome, Written)
    seconds = case.value["seconds"]
    if str(seconds) != case.outcome.text:
        failures.append(f"value: the text of the count is {str(seconds)!a}")
    wanted = ("written", case.outcome.text)
    if seconds < -_WIDEST:
        wanted = ("broken", "MIN")
    elif seconds > _WIDEST:
        wanted = ("broken", "MAX")
    for name, write in _writes(case, _EPOCH_WRITER, instant):
        answer = _answer(case.format, write)
        if answer != wanted:
            failures.append(f"value: {name}: {answer}, and not {wanted}")
    if _EPOCH_WRITER.is_writable_epoch_instant(instant) is not (wanted[0] == "written"):
        failures.append("value: is_writable_epoch_instant is not what the write does")
    return failures


def _judge_violation(case: Case) -> list[str]:
    """
    The judgement of the value by the options, through the write: the value read with the options
    on the value left out is written under them all, but the lengths, which judge a text and not
    the one spelling a write chooses. It names what the case does, or nothing.
    """
    if isinstance(case.outcome, Broken) and case.outcome.constraint not in VALUE_OPTIONS:
        # A length is of a text, and no value is judged.
        return []
    if isinstance(case.outcome, Refused):
        return []
    lengths = ("min_length", "max_length")
    widest = {"max_length": 512} if case.format in _COUNTED else {}
    writer = _FORMATS[case.format](**options_of(case, without=lengths), **widest)
    # A count is read with the widest bounds in place of the case's, since the default range would
    # refuse it again.
    unbounded = {"min": -_WIDEST, "max": _WIDEST} if case.format == _EPOCH else {}
    reader = _FORMATS[case.format](**options_of(case, without=VALUE_OPTIONS), **unbounded)
    text = case.text if case.text is not None else case.octets
    value = _read_of(reader, case.format, "try_")(text)
    if value is None and case.format == _EPOCH:
        try:
            reader.read_epoch_instant(text)
        except DateTimeConstraintError as error:
            if error.constraint in ("MIN", "MAX"):
                # A count past the widest bounds has no value read, and no judgement is asked.
                return []
        except DateTimeSyntaxError:
            pass
    if value is None:
        return ["violation: the text is not read without the options on the value"]
    write = getattr(writer, _named(case.format, "write"))
    answer = _answer(case.format, lambda: write(value))
    writable = getattr(writer, _named(case.format, "is_writable"))(value)
    if isinstance(case.outcome, Broken):
        wanted: tuple[object, ...] = ("broken", case.outcome.constraint.upper())
    else:
        wanted = ("written", _written(value, case))
    failures = [] if answer == wanted else [f"violation: {answer}, and not {wanted}"]
    if writable is not (wanted[0] == "written"):
        failures.append(f"violation: is_writable is {writable}")
    return failures


def _judge_accepted(case: Case, accepted: Accepted) -> list[str]:
    WRITTEN[case.id] += 1
    text = case.text if case.text is not None else case.octets
    fmt = format_of(case)
    value = _read_of(fmt, case.format, "try_")(text)
    if value is None:
        return ["written: the text is not read"]
    failures = []
    written = _written(value, case)
    if written != accepted.written:
        failures.append(f"written: {written!a}, and not {accepted.written!a}")
    # The format writes the value under the case's options. A write is held to the lengths, which
    # judge the text it writes: one that they refuse is refused for its length, the code points of
    # that text its count, and the case's figure, or the default, its bound.
    wanted: tuple[object, ...] = ("written", accepted.written)
    if case.format in _COUNTED and accepted.written is not None:
        size = len(accepted.written)
        if size > length_bound(case, "MAX_LENGTH"):
            wanted = length_refused(case, "MAX_LENGTH", size)
        elif size < length_bound(case, "MIN_LENGTH"):
            wanted = length_refused(case, "MIN_LENGTH", size)
    for name, write in _writes(case, fmt, value):
        answer = _answer(case.format, write)
        if answer != wanted:
            failures.append(f"written: {name}: {answer}, and not {wanted}")
    # The value is made again of its fields, and is the one read, with one hash.
    again = made_from(case.format, value_of(case.format, value))
    if again != value or hash(again) != hash(value):
        failures.append("again: the fields make another value, or another hash")
    # The text written is read again, with no option, and is the same.
    # It is read under the reading it was written under, which gives back the meaning of the text.
    try:
        if case.format in ("time", "date-time"):
            reread = _read_of(_writer(case), case.format)(accepted.written or "")
        elif case.format == _EPOCH:
            reread = _EPOCH_WRITER.read_epoch_instant(accepted.written or "")
        else:
            reread = _bound(case.format, accepted.written or "")
    except ValueError:
        return [*failures, "again: the written text is not read"]
    if reread != value:
        failures.append(f"again: the written text is read as {reread!r}")
    elif hash(reread) != hash(value):
        failures.append("again: the written text is read to a value of another hash")
    # A count in the years 0000 to 9999 converts to a date-time of the unknown offset, which the
    # date-time format of no option writes as the case states.
    if case.format == _EPOCH and "date_time" in accepted.value:
        try:
            stamp = OffsetDateTime.from_epoch_seconds(accepted.value["seconds"])
        except ValueError:
            return [*failures, "date_time: the count has no date-time"]
        stamped = DateTimeFormat.STANDARD.write(stamp)
        if stamped != accepted.value["date_time"]:
            failures.append(f"date_time: {stamped!a}, and not {accepted.value['date_time']!a}")
    # The text as read is written as it is given, under the case's options.
    if case.text is not None:
        given = _answer(case.format, lambda: fmt.write_str(case.text))
        if given != ("written", case.text):
            failures.append(f"written: write_str: {given}, and not the text")
    return failures


@cache
def _limits() -> frozenset[str]:
    """
    The refusals that the hub's README lists under ``## The limits``: the first cell of each row of
    its table, between backquotes. A case refused for one passes only if the refusal is a limit
    error of that limit, with the case's index; any other, if it is a syntax error.
    """
    other = os.environ.get("LTR8_HUB_DATETIME")
    cases = (
        Path(other) / "conformance" / "cases" if other is not None else ROOT / ".suite" / "cases"
    )
    lines = (cases / "README.md").read_text(encoding="utf-8").splitlines()
    start = lines.index("## The limits")
    names: set[str] = set()
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        found = re.match(r"\| `([A-Z_]+)` \| ", line)
        if found:
            names.add(found.group(1))
    assert names, "the README lists no limit"
    return frozenset(names)


def _expected(case: Case, start: int) -> tuple[object, ...]:
    match case.outcome:
        case Refused(reason, index):
            kind = "limit" if reason in _limits() else "refused"
            return (kind, reason, None if index is None else index + start)
        case Broken(constraint):
            # The suite names the option as the port takes it, and the port names it as a reason is.
            # A length's count is the text's code points, and its bound the case's or the default.
            if constraint.upper() in _LENGTHS:
                return length_refused(case, constraint.upper(), code_points_of(case))
            return ("broken", constraint.upper())
        case Accepted(value):
            # The conversion of a count to a date-time is asked of the writer's judgement alone.
            return ("read", _frozen({k: v for k, v in value.items() if k != "date_time"}))
    raise AssertionError(f"{case.id} states no answer to a read")


def _frozen(value: Mapping[str, Any]) -> tuple[object, ...]:
    return tuple(sorted(value.items()))


_LENGTHS = ("MIN_LENGTH", "MAX_LENGTH")
# The bound of a length where a case sets none: the contract's default of each.
_LENGTH_DEFAULTS = {"min_length": 0, "max_length": 64}


def code_points_of(case: Case) -> int:
    """
    The code points of the case's text, which a read's refusal for a length counts: those of the
    ``str``, or of what the octets decode to, each maximal subpart of an ill-formed sequence one, as
    the decoder's U+FFFD stands for it. A range of a larger text counts the range alone, which is
    the case's text, so the count is the same however the text is asked.
    """
    if case.text is not None:
        return len(case.text)
    if case.octets is None:
        raise AssertionError(f"{case.id} has no text to count")
    return len(case.octets.decode("utf-8", "replace"))


def length_bound(case: Case, constraint: str) -> int:
    """The figure a length refusal is held to: the case's option, or the contract's default."""
    name = constraint.lower()
    figure = case.options.get(name, _LENGTH_DEFAULTS[name])
    if type(figure) is not int:
        raise AssertionError(f"{case.id}: {name} is no integer")
    return figure


def length_refused(case: Case, constraint: str, count: int) -> tuple[object, ...]:
    """The answer of a refusal for a length: the constraint, the count, and the bound in force."""
    if constraint not in _LENGTHS:
        raise AssertionError(f"{constraint} is no length")
    return ("broken", constraint, count, length_bound(case, constraint))


def _broken(error: DateTimeConstraintError | SpanConstraintError) -> tuple[object, ...]:
    """
    A constraint as the runner compares it: a length's with its count and its bound, each compared
    exactly with the case's, and any other with neither, whose count and bound are None.
    """
    count, bound = error.count, error.bound
    if error.constraint not in _LENGTHS:
        if (count, bound) != (None, None):
            return ("raised", f"a count of {count!r} and a bound of {bound!r} on no length")
        return ("broken", error.constraint)
    if type(count) is not int or type(bound) is not int:
        return ("raised", f"a length refusal of count {count!r} and bound {bound!r}")
    return ("broken", error.constraint, count, bound)


def _answer(fmt: str, call: Read, *given: Any, raising: bool = True) -> tuple[object, ...]:
    """What a read or a write answers, as a case states it."""
    try:
        answer = call(*given)
    except (DateTimeSyntaxError, SpanSyntaxError) as error:
        return ("refused", error.reason, error.index)
    except (DateTimeLimitError, SpanLimitError) as error:
        return ("limit", error.limit, error.index)
    except (DateTimeConstraintError, SpanConstraintError) as error:
        return _broken(error)
    except (DateTimeTextError, SpanTextError) as error:
        # Fields have no position.
        return ("unwritable", error.reason, None)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    if answer is None and not raising:
        return ("read", None)
    if isinstance(answer, bool):
        return ("read", None) if not answer else ("valid",)
    if isinstance(answer, str):
        return ("written", answer) if type(answer) is str else ("raised", "a subclass of str")
    if type(answer) is not _VALUES[fmt]:
        return ("raised", f"{type(answer).__name__} is not a {_VALUES[fmt].__name__}")
    return ("read", _frozen(value_of(fmt, answer)))


# The suite, run once.


@dataclass
class Report:
    """What ``run_suite`` asked of a suite, and what it found."""

    files: int = 0
    cases: int = 0
    run: int = 0
    skipped: Counter[str] = field(default_factory=Counter)
    # The failures of each case that failed, by its id, and the faults of the suite.
    failed: dict[str, list[str]] = field(default_factory=dict)
    faults: list[str] = field(default_factory=list)
    by_file: dict[str, int] = field(default_factory=dict)

    @property
    def passed(self) -> int:
        return self.run - len(self.failed)


def run_suite(suite: Mapping[str, Family], declared: frozenset[str] = DECLARED) -> Report:
    """Asks every case of the suite that is not skipped, and reports. It raises nothing."""
    report = Report()
    for name, family in suite.items():
        report.faults += [f"{name or 'suite'}: {fault}" for fault in family.faults]
        if name:
            report.files += 1
            report.by_file[name] = len(family.cases)
        for case in family.cases:
            report.cases += 1
            marks = marks_of(case) & declared
            if marks:
                report.skipped.update(marks)
                continue
            report.run += 1
            failures = _judge_case(case)
            if failures:
                report.failed[case.id] = failures
    return report


def _judge_case(case: Case) -> list[str]:
    try:
        return judge(case)
    except Exception as error:  # a case that raises fails, and the others are asked
        return [f"raised {error!r}"]


def load_suite(root: Path) -> dict[str, Family]:
    """The suite of the checkout at ``root``: fetched, and fetched at the commit it pins."""
    other = os.environ.get("LTR8_HUB_DATETIME")
    if other is not None:
        return read_suite(Path(other) / "conformance" / "cases", FORMATS)
    fetched = root / ".suite" / "PIN"
    pin = (root / "SUITE_PIN").read_text(encoding="ascii")
    if not fetched.is_file() or fetched.read_text(encoding="ascii") != pin:
        missing = "the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
        return {"": Family(faults=[missing])}
    return read_suite(root / ".suite" / "cases", FORMATS)


@cache
def _suite() -> dict[str, Family]:
    return load_suite(ROOT)


def _cases() -> list[Case]:
    return [case for family in _suite().values() for case in family.cases]


@cache
def _report() -> Report:
    return run_suite(_suite())


@pytest.mark.parametrize("file", [*FAMILIES, ""], ids=lambda file: file or "suite")
def test_answers_every_case(file: str) -> None:
    family = _suite().get(file)
    assert family is not None, f"{file} is not in the suite"
    prefix = f"{file or 'suite'}: "
    failures = [fault for fault in _report().faults if fault.startswith(prefix)]
    for case in family.cases:
        if case.id in _report().failed:
            failures += [f"{case.id}: {failure}" for failure in _report().failed[case.id]]
    if failures:
        pytest.fail(f"{file}\n" + "\n".join(failures[:50]), pytrace=False)


def test_asks_every_case_there_is() -> None:
    report = _report()
    assert report.faults == []
    assert report.failed == {}
    assert report.by_file == FAMILIES
    assert report.files == len(FAMILIES) == 33
    assert report.cases == TOTAL == sum(FAMILIES.values())
    cases = _cases()
    assert Counter(case.format for case in cases) == FORMATS_OF_THE_SUITE
    marked = Counter(mark for case in cases for mark in marks_of(case))
    assert marked == CAPABILITIES
    # The port lacks no capability, and every case is run.
    assert report.skipped == Counter(SKIPPED) == Counter()
    assert report.run == TOTAL
    assert report.passed == report.run
    # The ten cases of a length, fraction_digits or max_digits below 0 are run, and each is
    # refused, as cases and not skips. A count's bound below 0 is a count, as any other.
    below = [
        case
        for case in cases
        if any(
            type(number) is int and number < 0 and name not in BOUNDS
            for name, number in case.options.items()
        )
    ]
    assert {case.id for case in below} == BELOW_ZERO
    assert all(isinstance(case.outcome, NoFormat) for case in below)
    assert all(not marks_of(case) & DECLARED for case in below)
    # The 27 cases of a lone surrogate are run, and the 511 of octets.
    run = [case for case in cases if not marks_of(case) & DECLARED]
    assert sum("lone_surrogates" in case.capabilities for case in run) == 27
    assert sum(case.octets is not None for case in run) == 511


def test_no_test_skips_and_one_that_does_fails(pytester: pytest.Pytester) -> None:
    # A check that the suite was fetched, made a skip, would pass where the suite is not there. The
    # conftest of the tests turns a skip into a failure, and this is seen in a run of its own.
    pytester.makeconftest((Path(__file__).parent / "conftest.py").read_text(encoding="utf-8"))
    pytester.makepyfile(
        """
        import pytest

        def test_skips():
            pytest.skip("not fetched")

        @pytest.mark.skip
        def test_is_marked():
            pass

        def test_passes():
            pass
        """
    )
    result = pytester.runpytest_inprocess()
    result.assert_outcomes(passed=1, failed=1, errors=1)
    assert "no test of this library is" in result.stdout.str()
    # And nothing in these tests asks for a skip.
    for path in sorted(Path(__file__).parent.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        asked = {
            node.attr if isinstance(node, ast.Attribute) else node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Attribute | ast.Name)
        }
        assert not asked & {"skip", "skipif", "importorskip", "xfail"}, path.name


def test_asks_the_writer_of_every_accepted_case_and_every_value() -> None:
    cases = [case for case in _cases() if not marks_of(case) & DECLARED]
    WRITTEN.clear()
    accepted = [case for case in cases if isinstance(case.outcome, Accepted)]
    for case in accepted:
        assert isinstance(case.outcome, Accepted)
        assert _judge_accepted(case, case.outcome) == [], case.id
    assert Counter(case.format for case in accepted) == Counter(ACCEPTED)
    assert len(WRITTEN) == len(accepted) == sum(ACCEPTED.values())
    WRITTEN.clear()
    values = [case for case in cases if case.value is not None]
    for case in values:
        assert _judge_written_value(case) == [], case.id
    assert len(WRITTEN) == len(values) == VALUES_WRITTEN + VALUES_REFUSED
    written = [case for case in values if isinstance(case.outcome, Written)]
    assert len(written) == VALUES_WRITTEN


def test_the_pin_is_one_commit_and_the_suite_is_that_commit() -> None:
    pin = (ROOT / "SUITE_PIN").read_text(encoding="ascii")
    assert re.fullmatch("[0-9a-f]{40}\n", pin)
    if "LTR8_HUB_DATETIME" not in os.environ:
        assert (ROOT / ".suite" / "PIN").read_text(encoding="ascii") == pin


def test_a_suite_that_is_not_fetched_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LTR8_HUB_DATETIME", raising=False)
    pin = "0" * 40 + "\n"
    (tmp_path / "SUITE_PIN").write_text(pin, encoding="ascii")
    nothing = load_suite(tmp_path)
    report = run_suite(nothing)
    assert report.faults == [
        "suite: the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
    ]
    assert report.cases == 0
    # A suite of another commit is no better than none, though its files are there.
    (tmp_path / ".suite").mkdir()
    (tmp_path / ".suite" / "PIN").write_text("1" * 40 + "\n", encoding="ascii")
    assert load_suite(tmp_path).keys() == {""}
    # A suite of no file asks nothing and has no fault of its own: what refuses it is the counts of
    # the real suite, which ``test_asks_every_case_there_is`` holds.
    assert run_suite({}).faults == []
    assert run_suite({}).cases == 0


# Wrong answers planted in the cases that the real suite holds, and asked through ``run_suite``.


def _planted(case: Case) -> Report:
    """The case that is changed, run as the real suite is: by ``run_suite``, and alone."""
    return run_suite({"planted.json": Family(cases=[case])})


def _first_and_last(select: Callable[[Case], bool]) -> list[Case]:
    chosen = [case for case in _cases() if not marks_of(case) & DECLARED and select(case)]
    assert chosen, "no case is of the kind"
    return [chosen[0], chosen[-1]]


# The checks of ``judge`` that a wrong answer fails, by what the wrong case is. A planted case
# fails exactly the checks it should, and no more or fewer: one that is gone is seen at once.
READ = frozenset({"read", "range"})
FLIPPED = READ | {"try", "valid"}
Checks = frozenset[str] | tuple[frozenset[str], ...]


def _fails(case: Case, wrong: Case, checks: Checks) -> None:
    """The wrong case alone fails, in exactly the checks named, and the true one passes."""
    assert _report().failed.get(case.id) is None
    report = _planted(wrong)
    assert list(report.failed) == [case.id], (case.id, report.failed)
    failed = frozenset(line.split(":")[0] for line in report.failed[case.id])
    allowed = checks if isinstance(checks, tuple) else (checks,)
    assert failed in allowed, (case.id, sorted(failed), report.failed[case.id])


def _is(
    kind: type, fmt: str | None = None, *, options: bool | None = None, text: bool = True
) -> Callable[[Case], bool]:
    def select(case: Case) -> bool:
        return (
            isinstance(case.outcome, kind)
            and (fmt is None or case.format == fmt)
            and (options is None or bool(case.options) is options)
            and (not text or case.value is None)
        )

    return select


def _accepted(case: Case) -> dict[str, Any]:
    assert isinstance(case.outcome, Accepted)
    stated: dict[str, Any] = case.outcome.value
    return stated


def _with(case: Case, **changes: Any) -> Case:
    """The case with its accepted value changed, and its other members as they were."""
    assert isinstance(case.outcome, Accepted)
    return replace(case, outcome=Accepted(_accepted(case) | changes, case.outcome.written))


def _refused_for(reason: str) -> Callable[[Case], bool]:
    return lambda case: (
        isinstance(case.outcome, Refused) and case.outcome.reason == reason and case.value is None
    )


def _broken_for(constraint: str) -> Callable[[Case], bool]:
    return lambda case: isinstance(case.outcome, Broken) and case.outcome.constraint == constraint


def test_finds_a_wrong_reason_and_a_wrong_index_of_each_reason_of_each_kind() -> None:
    for reasons, formats in (
        (_DATE_TIME_REASONS, ("date", "time", "date-time")),
        (_SPAN_REASONS, ("duration", "period")),
    ):
        names = [reason for reason in reasons if reason != "YEAR"]
        for fmt in formats:
            for case in _first_and_last(_is(Refused, fmt)):
                assert isinstance(case.outcome, Refused)
                other = names[(names.index(case.outcome.reason) + 1) % len(names)]
                _fails(case, replace(case, outcome=Refused(other, case.outcome.index)), READ)
        for reason in names:
            for case in _first_and_last(_refused_for(reason)):
                assert isinstance(case.outcome, Refused)
                index = case.outcome.index
                assert index is not None
                _fails(case, replace(case, outcome=Refused(reason, index + 1)), READ)
                if index:
                    _fails(case, replace(case, outcome=Refused(reason, index - 1)), READ)
                other = names[(names.index(reason) + 1) % len(names)]
                _fails(case, replace(case, outcome=Refused(other, index)), READ)


def test_finds_a_refusal_that_is_a_read_and_a_read_that_is_a_refusal() -> None:
    for fmt in FORMATS_OF_THE_SUITE:
        for case in _first_and_last(_is(Refused, fmt, options=False)):
            wrong = replace(case, outcome=Accepted(_a_value(fmt), "x"))
            _fails(case, wrong, FLIPPED | {"violation", "written"})
        for case in _first_and_last(_is(Accepted, fmt)):
            _fails(case, replace(case, outcome=Refused("END", 0)), FLIPPED)


def _a_value(fmt: str) -> dict[str, Any]:
    values: dict[str, dict[str, Any]] = {
        "epoch-seconds": {"seconds": 1, "text": "1"},
        "date": {"year": 2026, "month": 1, "day": 1},
        "time": {"hour": 1, "minute": 1, "second": 1, "nanosecond": 0, "offset_minutes": 0}
        | {"unknown_offset": False},
        "date-time": {"year": 2026, "month": 1, "day": 1, "hour": 1, "minute": 1, "second": 1}
        | {"nanosecond": 0, "offset_minutes": 0, "unknown_offset": False},
        "duration": {"nanoseconds": "1"},
        "period": {"months": 1},
    }
    return values[fmt]


def _changed(value: Any) -> Any:
    """Another value of the same kind of field."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    return value + "0" if value != "0" else "1"


def test_finds_each_member_of_a_value_wrong() -> None:
    for fmt in FORMATS_OF_THE_SUITE:
        for case in _first_and_last(_is(Accepted, fmt)):
            for name, stated in _accepted(case).items():
                # A duration's count is a string of digits, of which "+ 1" is another count, and so
                # is a count of seconds' text.
                counted = name in ("nanoseconds", "text")
                other = str(int(stated) + 1) if counted else _changed(stated)
                # A count's date-time is asked of the conversion alone.
                checks: Checks = frozenset({"date_time"}) if name == "date_time" else READ | {"try"}
                if name == "seconds" and "date_time" in _accepted(case):
                    # Another count is another date-time, or none past the year 9999.
                    checks = READ | {"try", "date_time"}
                _fails(case, _with(case, **{name: other}), checks)
    # A count's date-time, in the cases that state one.
    stamped = [c for c in _cases() if _is(Accepted, _EPOCH)(c) and "date_time" in _accepted(c)]
    assert len(stamped) == 31
    for case in stamped[:1] + stamped[-1:]:
        wrong = _with(case, date_time=_accepted(case)["date_time"].replace("Z", "+00:00"))
        _fails(case, wrong, frozenset({"date_time"}))
    # An unknown offset is a member of its own, in a case where it is true.
    for fmt in ("time", "date-time"):
        unknown = [c for c in _cases() if _is(Accepted, fmt)(c) and _accepted(c)["unknown_offset"]]
        assert unknown
        for case in unknown[:1] + unknown[-1:]:
            _fails(case, _with(case, unknown_offset=False), READ | {"try"})


def test_finds_a_wrong_written_text() -> None:
    for fmt in FORMATS_OF_THE_SUITE:
        for case in _first_and_last(_is(Accepted, fmt)):
            assert isinstance(case.outcome, Accepted)
            for written in ((case.outcome.written or "") + "0", "", "P", "x"):
                if written == case.outcome.written:
                    continue
                wrong = replace(case, outcome=Accepted(case.outcome.value, written))
                _fails(case, wrong, frozenset({"again", "written"}))
    # A spelling that the library reads as the same value is another text, and is found by it alone.
    for case in _first_and_last(_is(Accepted, "time", options=False)):
        assert isinstance(case.outcome, Accepted)
        written = (case.outcome.written or "").lower()
        if written != case.outcome.written:
            wrong = replace(case, outcome=Accepted(case.outcome.value, written))
            _fails(case, wrong, (frozenset({"written"}), frozenset({"again", "written"})))


def test_finds_a_wrong_text_written_of_a_value() -> None:
    for fmt in FORMATS_OF_THE_SUITE:
        selected = [c for c in _cases() if c.value is not None and isinstance(c.outcome, Written)]
        chosen = [c for c in selected if c.format == fmt and not marks_of(c) & DECLARED]
        assert chosen, fmt
        for case in (chosen[0], chosen[-1]):
            assert isinstance(case.outcome, Written)
            wrong = replace(case, outcome=Written(case.outcome.text + "0"))
            _fails(case, wrong, frozenset({"value"}))
    # A value changed to another that exists is written as another text.
    for fmt in FORMATS_OF_THE_SUITE:
        chosen = [
            c
            for c in _cases()
            if c.format == fmt and c.value is not None and isinstance(c.outcome, Written)
        ]
        for case in (chosen[0], chosen[-1]):
            assert isinstance(case.outcome, Written)
            for name, stated in case.value.items():
                if isinstance(stated, bool):
                    continue
                other = _another_value(case.format, case.value, name)
                if other is not None:
                    _fails(case, replace(case, value=other), frozenset({"value"}))


def _another_value(fmt: str, value: dict[str, Any], name: str) -> dict[str, Any] | None:
    """The value with one field changed to a value that exists, or None where none is found."""
    for step in (1, -1):
        moved = dict(value)
        moved[name] = str(int(value[name]) + step) if name == "nanoseconds" else value[name] + step
        try:
            if str(made_from(fmt, moved)) != str(made_from(fmt, value)):
                return moved
        except ValueError:
            continue
    return None


def test_finds_a_wrong_constraint() -> None:
    names = [name.upper() for name in (*VALUE_OPTIONS, "min_length", "max_length")]
    for fmt in FORMATS_OF_THE_SUITE:
        for case in _first_and_last(_is(Broken, fmt)):
            assert isinstance(case.outcome, Broken)
            other = names[(names.index(case.outcome.constraint.upper()) + 1) % len(names)]
            wrong = replace(case, outcome=Broken(other.lower()))
            _fails(case, wrong, (READ, READ | {"violation"}))
            wrong = replace(case, outcome=Accepted(_a_value(fmt), "x"))
            # A count past the widest bounds has no value to judge, and no judgement fails.
            _fails(case, wrong, (FLIPPED | {"violation", "written"}, FLIPPED | {"written"}))
    for constraint in names:
        for case in _first_and_last(_broken_for(constraint.lower())):
            other = names[(names.index(constraint) + 1) % len(names)]
            wrong = replace(case, outcome=Broken(other.lower()))
            _fails(case, wrong, (READ, READ | {"violation"}))
    # A read that is a refusal of the options, in place of one that is read.
    for case in _first_and_last(_is(Accepted, options=True)):
        _fails(case, replace(case, outcome=Broken("max_length")), FLIPPED)


def _plant_length(
    monkeypatch: pytest.MonkeyPatch, side: str, change: Callable[[int, int], tuple[int, int]]
) -> None:
    """
    The library's own refusal of a length, of a read or of a write of each format that has one,
    handed the count and the bound that ``change`` makes of the right ones: a wrong answer planted
    in the library, which the runner must see.
    """
    for kind in (DurationFormat, PeriodFormat, EpochSecondsFormat):
        refusal = type(getattr(kind, f"DEFAULT_{side}_REFUSAL"))
        right = refusal.length

        def length(self: Any, *handed: Any, right: Any = right) -> Exception:
            *before, count, bound = handed
            return right(self, *before, *change(count, bound))  # type: ignore[no-any-return]

        monkeypatch.setattr(refusal, "length", length)


_WRONG_FIGURES: dict[str, Callable[[int, int], tuple[int, int]]] = {
    "a count one more": lambda count, bound: (count + 1, bound),
    "a count one less": lambda count, bound: (count - 1, bound),
    "a bound one more": lambda count, bound: (count, bound + 1),
    "a bound one less": lambda count, bound: (count, bound - 1),
}


def _length_of(case: Case) -> str | None:
    """The length a case's text is refused for, or None."""
    if isinstance(case.outcome, Broken) and case.outcome.constraint in _LENGTH_DEFAULTS:
        return case.outcome.constraint
    return None


def _spelt_out_of_bounds(case: Case) -> bool:
    """A case whose text is read and whose ``written`` breaks a length, so its write is refused."""
    if not isinstance(case.outcome, Accepted) or case.format not in _COUNTED:
        return False
    size = len(case.outcome.written or "")
    return not length_bound(case, "MIN_LENGTH") <= size <= length_bound(case, "MAX_LENGTH")


@pytest.mark.parametrize("wrong", _WRONG_FIGURES)
def test_finds_a_wrong_count_and_a_wrong_bound_of_a_length_read_and_written(
    wrong: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Each true case passes before the plant, and the report is made before it.
    report = _report()
    refused = [c for c in _cases() if _length_of(c) is not None]
    reads: list[Case] = []
    for fmt in _COUNTED:
        for name in _LENGTH_DEFAULTS:
            of = [c for c in refused if c.format == fmt and _length_of(c) == name]
            assert of, (fmt, name)
            reads += [of[0], of[-1]]
    octets = [c for c in refused if c.octets is not None]
    assert octets
    reads += [octets[0], octets[-1]]
    writes = [c for c in _cases() if _spelt_out_of_bounds(c)]
    assert {c.format for c in writes} == set(_COUNTED)
    assert all(report.failed.get(c.id) is None for c in reads + writes)

    with monkeypatch.context() as planted:
        _plant_length(planted, "READ", _WRONG_FIGURES[wrong])
        for case in reads:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            assert _prefixes(failed.get(case.id, [])) == READ, (wrong, case.id, failed)
    with monkeypatch.context() as planted:
        _plant_length(planted, "WRITE", _WRONG_FIGURES[wrong])
        for case in writes:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            assert _prefixes(failed.get(case.id, [])) == {"written"}, (wrong, case.id, failed)
        # A text refused for its length is refused so by its write as given, with the same figures.
        for case in reads:
            if case.text is None:
                continue
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            lines = failed.get(case.id, [])
            assert lines, (wrong, case.id)
            assert all("write_str" in line for line in lines), (wrong, case.id, failed)


def _makes_a_format(fmt: str, options: dict[str, Any]) -> bool:
    shaped = replace(_cases()[0], format=fmt, options=options)
    try:
        format_of(shaped)
    except ValueError:
        return False
    return True


def _other_options(name: str, options: dict[str, Any], fmt: str) -> list[dict[str, Any]]:
    """The options with one of them changed, removed or added, each a plant."""
    held = {k: v for k, v in options.items() if k != name}
    if name == "min_length":
        values: list[Any] = [0, 1, 5, 40, 64, 512]
    elif name == "max_length":
        values = [1, 2, 8, 20, 100, 512]
    elif name == "fraction_digits":
        values = [0, 1, 3, 6, 9]
    elif name == "allow_leading_zeros":
        values = [True, False]
    elif name == "max_digits":
        values = [1, 2, 3, 15, 64]
    elif fmt == _EPOCH:
        values = [-100, 0, 7, 1659578233, 253402300799]
    elif fmt == "date":
        values = ["0001-01-01", "2026-06-15", "9999-12-31"]
    elif fmt == "time":
        values = ["00:00:00Z", "12:00:00Z", "23:59:59Z"]
    elif fmt == "date-time":
        values = ["0001-01-01T00:00:00Z", "2026-06-15T12:00:00Z", "9999-12-31T23:59:59Z"]
    elif fmt == "duration":
        values = ["PT1S", "PT1H", "P1D", "PT0.5S"]
    else:
        values = ["P1M", "P1Y", "P5Y", "P12M"]
    return [held, *({**held, name: value} for value in values)]


def test_finds_a_wrong_option() -> None:
    # The options a case states are what the format is made of: others make another answer. A plant
    # is taken where the library, asked as the case asks, answers otherwise than the case.
    names = (*VALUE_OPTIONS, "min_length", "max_length", "allow_leading_zeros", "max_digits")
    for name in names:
        for kind in (Accepted, Broken, Refused, NoFormat):
            found = 0
            for case in _cases():
                if case.capabilities & DECLARED or not _is(kind, options=True)(case):
                    continue
                if name not in case.options:
                    continue
                if name in ("min_length", "max_length") and case.format in ("time", "date-time"):
                    continue
                planted = None
                for chosen in _other_options(name, dict(case.options), case.format):
                    if not chosen or chosen == case.options:
                        continue
                    if not isinstance(case.outcome, NoFormat) and not _makes_a_format(
                        case.format, chosen
                    ):
                        continue
                    wrong = replace(case, options=chosen)
                    if judge(wrong):
                        planted = wrong
                        break
                if planted is None:
                    continue
                found += 1
                failed = _prefixes(judge(planted))
                _fails(case, planted, failed)
                # Whatever it fails is the read, the options or the judgement, never the writer's.
                assert failed <= READ | {"try", "valid", "violation", "written", "again", "options"}
                if found == 2:
                    break
            if kind is Refused and name != "max_length":
                # A text refused for its syntax is refused whatever the options are, but a length.
                continue
            assert (
                found
                or (kind is NoFormat and name in ("min_length", "max_length"))
                or (kind is Accepted and name in ("min_length", "max_length", "multiple_of"))
                or kind is Refused
                or (name == "fraction_digits" and kind is NoFormat)
                # A boolean admits every figure of every other option.
                or (name == "allow_leading_zeros" and kind is NoFormat)
            ), (name, kind)


def _prefixes(failures: list[str]) -> frozenset[str]:
    return frozenset(line.split(":")[0] for line in failures)


def test_finds_options_that_admit_something_and_a_format_that_is_made_of_none() -> None:
    cases = [c for c in _cases() if isinstance(c.outcome, NoFormat) and not c.capabilities]
    # 62 of the five formats, and 36 of a count.
    assert len(cases) == 98
    for case in _first_and_last(_is(NoFormat)):
        _fails(
            case,
            replace(case, options={"min": "2026-01-01"} if case.format == "date" else {}),
            frozenset({"options"}),
        )
    # Each format, and each option that a case refuses, with options that admit something in its
    # place: the format is made, and the case fails.
    admit: dict[str, dict[str, Any]] = {
        "epoch-seconds": {"allow_leading_zeros": True},
        "date": {"min": "2026-01-01"},
        "time": {"fraction_digits": 3},
        "date-time": {"fraction_digits": 3},
        "duration": {"max_length": 100},
        "period": {"min_length": 0},
    }
    for fmt in FORMATS_OF_THE_SUITE:
        chosen = [c for c in cases if c.format == fmt]
        assert chosen, fmt
        for case in chosen[:1] + chosen[-1:]:
            _fails(case, replace(case, options=admit[fmt]), frozenset({"options"}))
    # Each option that a case names as the one refused.
    seen = {name for c in cases for name in c.options}
    assert seen == {*VALUE_OPTIONS, "min_length", "max_length", "allow_leading_zeros", "max_digits"}
    for name in seen:
        chosen = [c for c in cases if name in c.options]
        for case in chosen[:1] + chosen[-1:]:
            _fails(case, replace(case, options=admit[case.format]), frozenset({"options"}))
    # The ten below 0.
    below = [c for c in _cases() if c.id in BELOW_ZERO]
    assert len(below) == len(BELOW_ZERO)
    for case in below:
        _fails(case, replace(case, options=admit[case.format]), frozenset({"options"}))


def test_a_wrong_answer_in_a_copy_of_the_whole_suite_fails_each_file() -> None:
    suite = _suite()
    for name in FAMILIES:
        run = [c for c in suite[name].cases if not marks_of(c) & DECLARED]
        case = run[-1]
        wrong = _wrong(case)
        changed = {
            file: replace(family, cases=[wrong if c.id == case.id else c for c in family.cases])
            for file, family in suite.items()
        }
        assert list(run_suite(changed).failed) == [case.id], name


def _wrong(case: Case) -> Case:
    match case.outcome:
        case Refused(reason, index):
            return replace(case, outcome=Refused(reason, 0 if index is None else index + 1))
        case Broken(constraint):
            return replace(
                case, outcome=Broken("min_length" if constraint == "max_length" else "max_length")
            )
        case NoFormat():
            return replace(case, options={})
        case Accepted(value, written):
            name = next(iter(value))
            return replace(case, outcome=Accepted(value | {name: _changed(value[name])}, written))
        case Written(text):
            return replace(case, outcome=Written(text + "0"))
    raise AssertionError("an outcome")


def test_finds_a_wrong_refusal_of_fields_and_fields_written_that_are_refused() -> None:
    refused = [c for c in _cases() if c.value is not None and isinstance(c.outcome, Refused)]
    assert len(refused) == VALUES_REFUSED
    reasons = ["YEAR", "MAGNITUDE", "MONTHS_RANGE", "FRACTION"]
    for case in refused:
        assert isinstance(case.outcome, Refused)
        other = reasons[(reasons.index(case.outcome.reason) + 1) % len(reasons)]
        _fails(case, replace(case, outcome=Refused(other, None)), frozenset({"value"}))
        _fails(case, replace(case, outcome=Written("x")), frozenset({"value"}))
    # And fields that are written, said to be refused.
    for fmt in FORMATS_OF_THE_SUITE:
        chosen = [c for c in _cases() if c.format == fmt and isinstance(c.outcome, Written)]
        for case in (chosen[0], chosen[-1]):
            reason = {"duration": "MAGNITUDE", "period": "MONTHS_RANGE", _EPOCH: "FRACTION"}.get(
                fmt, "YEAR"
            )
            _fails(case, replace(case, outcome=Refused(reason, None)), frozenset({"value"}))


def test_finds_a_wrong_index_of_octets() -> None:
    octets = [c for c in _cases() if c.octets is not None and isinstance(c.outcome, Refused)]
    assert octets
    for case in (octets[0], octets[-1]):
        assert isinstance(case.outcome, Refused)
        index = case.outcome.index
        assert index is not None
        _fails(case, replace(case, outcome=Refused(case.outcome.reason, index + 1)), READ)
    # No text is refused past a character beyond ASCII, which no form holds, so the index of a
    # text's UTF-8 is the index of the text.
