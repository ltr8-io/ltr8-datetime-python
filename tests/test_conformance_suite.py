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
    "choice-writing.json": 50,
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
    "epoch-seconds-writing.json": 63,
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
    "writing-options.json": 83,
}
TOTAL = 6_932
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {
    "octets": 511,
    "lone_surrogates": 27,
    "YEAR": 11,
    "MAGNITUDE": 5,
    "MONTHS_RANGE": 3,
    "FRACTION": 17,
    "write_options": 117,
    "write_reasons": 114,
    "count": 178,
    "epoch_seconds": 1_481,
    "max_digits": 368,
}
# The port lacks none. A format reads octets as it reads a ``str``. Its values refuse in their
# making a year outside 0000 to 9999, a duration past 2^63 - 1 nanoseconds and a period past 32 bits
# of months, and a format's ``write_value`` and ``write_int`` take such fields and refuse them,
# which asks ``YEAR``, ``MAGNITUDE`` and ``MONTHS_RANGE``; an ``EpochInstant`` holds a fraction of
# a second, which its write refuses, ``FRACTION``. A ``str`` holds a lone surrogate. A write takes
# every option of its format, its refusal names a reason or a constraint as data, and a refusal for
# a length holds its count: the port lacks no capability of an answer either.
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
    "epoch-seconds": 1_481,
    "date": 885,
    "time": 1_562,
    "date-time": 1_297,
    "duration": 1_089,
    "period": 618,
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
VALUES_WRITTEN = 198
# The cases of a value that a write refuses: 19 of a year, a duration and a period that no text
# holds, 17 of an instant with a fraction of a second, 4 past ``max_digits``, and 74 for an option.
VALUES_REFUSED = 114
# The cases whose text is read and whose ``written`` breaks a length, by the hub's README, The
# length of a text: a write of the value read is refused for the length.
SPELT_OUT_OF_BOUNDS = 14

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


# The README's The writer's reasons, and The writer's options.
WRITER_REASONS = {
    "date": frozenset({"YEAR"}),
    "date-time": frozenset({"YEAR"}),
    "duration": frozenset({"MAGNITUDE"}),
    "period": frozenset({"MONTHS_RANGE"}),
    "epoch-seconds": frozenset({"FRACTION"}),
}
WRITER_OPTIONS = {"time": frozenset({"z_reading"}), "date-time": frozenset({"z_reading"})}


def _described(
    kind: str,
    shape: Shape,
    options: Mapping[str, Shape],
    reasons: Mapping[str, bool],
    defaults: set[str],
) -> Format:
    return Format(
        shape,
        options,
        reasons,
        frozenset(options),
        frozenset(defaults),
        reads=True,
        writes=True,
        writer_reasons=WRITER_REASONS.get(kind, frozenset()),
        writer_options=WRITER_OPTIONS.get(kind, frozenset()),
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
        {"DIGIT": True},
        frozenset(_EPOCH_OPTIONS),
        frozenset({"min", "max", "max_length"}),
        reads=True,
        writes=True,
        writer_reasons=WRITER_REASONS["epoch-seconds"],
    ),
    "date": _described("date", _fields(**_DATE), _BOUNDS_OF, _DATE_TIME_REASONS, set()),
    "time": _described(
        "time", _fields(**_CLOCK), _BOUNDS_OF | _FRACTION | _Z_READING, _DATE_TIME_REASONS, set()
    ),
    "date-time": _described(
        "date-time",
        _fields(**_DATE, **_CLOCK),
        _BOUNDS_OF | _FRACTION | _Z_READING,
        _DATE_TIME_REASONS,
        set(),
    ),
    "duration": _described(
        "duration",
        _fields(nanoseconds=_count),
        _BOUNDS_OF | _LENGTHS_OF | _FRACTION | _STEP,
        _SPAN_REASONS | {"MAGNITUDE": True},
        {"max_length"},
    ),
    "period": _described(
        "period",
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


@dataclass
class Tally:
    """
    What the judgement of one case compared, kept by ``compare`` alone, which makes each
    comparison: each check of each entry point, and how many counts of a length it held to the
    case's. ``judge`` holds the case to it, so that a comparison left out is a failure and not a
    pass.
    """

    case: str
    entries: set[str] = field(default_factory=set)
    counts: int = 0


_TALLIES: list[Tally] = []


def compare(check: str, entry: str, answer: object, wanted: object) -> list[str]:
    """
    The one comparison of an answer with the case's: the failure, or none. A length expected holds
    its count and its bound, and one with no bound is a fault of the runner, raised.
    """
    tally = _TALLIES[-1] if _TALLIES else Tally("")
    tally.entries.add(f"{check}: {entry}")
    if check in ("written", "value"):
        WRITTEN[tally.case] += 1
    if isinstance(wanted, tuple) and wanted[:1] == ("broken",) and wanted[1] in _LENGTHS:
        if len(wanted) != 4 or type(wanted[2]) is not int or type(wanted[3]) is not int:
            raise AssertionError(f"fault of the runner: a length expected as {wanted}")
        tally.counts += 1
    if answer == wanted:
        return []
    return [f"{check}: {entry}: {answer}, and not {wanted}"]


def checked(write: str) -> str:
    """The name of the check of a write: ``is_writable`` of ``write``, and so of each."""
    return write.replace("write", "is_writable", 1)


def judge(case: Case) -> list[str]:
    """
    What the library answers that the case does not state, a line for each entry point; and a line
    for each comparison the case asks that was not made: an entry point not asked, or a count that
    the case states and no answer was held to.
    """
    tally = Tally(case.id)
    _TALLIES.append(tally)
    try:
        failures = _judge(case)
    finally:
        _TALLIES.pop()
    if failures:
        return failures
    # A judgement that found nothing wrong is held to what it compared: one that left out an entry
    # point, or a count the case states, would pass a case it did not ask.
    missing = sorted(required(case) - tally.entries)
    failures += [f"asked: {entry} was not asked" for entry in missing]
    if isinstance(case.outcome, Broken) and case.outcome.count is not None and not tally.counts:
        failures.append("count: the case states a count, and no answer was held to it")
    return failures


def _judge(case: Case) -> list[str]:
    if isinstance(case.outcome, NoFormat):
        try:
            format_of(case)
        except ValueError:
            return compare("options", "the format", "refused", "refused")
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"options: the options raise {error!r}, and not a ValueError"]
        return compare("options", "the format", "made", "refused")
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


def _made(case: Case) -> list[str]:
    """The formats a case is asked of: of no option, and one made with none, or of its options."""
    return ["format"] if case.options else ["STANDARD", "format"]


def _formats_of(case: Case) -> list[tuple[str, Any]]:
    return [
        (name, _FORMATS[case.format].STANDARD if name == "STANDARD" else format_of(case))
        for name in _made(case)
    ]


def required(case: Case) -> set[str]:
    """
    The comparisons the case asks, by check and entry point: what ``judge`` must have compared. It
    is stated from the case and the library's names alone, apart from the judgement, so that a
    judgement that asks less, or a helper of it that answers nothing, fails the case.
    """
    kind = case.format
    if isinstance(case.outcome, NoFormat):
        return {"options: the format"}
    made = ["format"] if case.options else ["STANDARD", "format"]
    if case.value is not None:
        # A value is written by every write whose type holds it: a count with a fraction as an
        # instant alone, and fields refused for a writer's reason as fields alone.
        if kind == _EPOCH:
            fraction = case.value.get("nanosecond", 0) != 0
            writes = ["write_epoch_instant"] if fraction else ["write_epoch_instant", "write"]
            writes += [] if fraction else ["write_value"]
        else:
            held = not (
                isinstance(case.outcome, Refused)
                and case.outcome.reason in WRITER_REASONS.get(kind, ())
            )
            writes = (["write"] if held else []) + ["write_value"]
            writes += ["write_int"] if kind in _SPANS else []
        return {
            entry
            for name in made
            for write in writes
            for entry in (f"value: {name}.{write}", f"check: {name}.{checked(write)}")
        }
    reads = [_NAMED[kind], "read_value", "read_str"]
    reads += ["read"] if kind == _EPOCH else ["read_int"] if kind in _SPANS else []
    entries = set()
    for name in (f"{each}.{read}" for each in made for read in reads):
        entries |= {
            f"read: {name}",
            f"range: {name} in a larger text",
            f"try: {name}, the read that answers None",
            f"valid: is_valid of {name}",
        }
        if case.text is not None and not _holds_a_lone_surrogate(case.text):
            entries.add(f"read: {name} of the UTF-8")
    if isinstance(case.outcome, Accepted):
        writes = [_named(kind, "write"), "write_value"]
        writes += ["write"] if kind == _EPOCH else ["write_int"] if kind in _SPANS else []
        for name in (f"{each}.{write}" for each in made for write in writes):
            entries |= {f"written: {name}", f"check: {name.replace('.write', '.is_writable', 1)}"}
        entries |= {"violation: the write of the value read"}
        if case.text is not None:
            entries.add("written: write_str")
    elif case.text is not None:
        entries.add("read: write_str of the text")
    if isinstance(case.outcome, Broken) and case.outcome.constraint in VALUE_OPTIONS:
        entries.add("violation: the write of the value read")
    return entries


def _judge_text(case: Case, text: Text) -> list[str]:
    """Every read of the text, whole, in a larger one, quiet, the check, and of its UTF-8."""
    failures: list[str] = []
    wanted = _expected(case, 0)
    for name, read, attempt, valid in _reads(case):
        answer = _answer(case.format, read, text, 0, len(text))
        failures += compare("read", name, answer, wanted)
        larger: Text
        before, after = _AROUND_A_COUNT if case.format == _EPOCH else (_BEFORE, _AFTER)
        if isinstance(text, str):
            larger, start = before + text + after, len(before)
        elif case.format == _EPOCH:
            larger, start = before.encode() + text + after.encode(), len(before.encode())
        else:
            larger, start = _BEFORE_OCTETS + text + _AFTER_OCTETS, len(_BEFORE_OCTETS)
        answer = _answer(case.format, read, larger, start, start + len(text))
        failures += compare("range", f"{name} in a larger text", answer, _expected(case, start))
        tried = _answer(case.format, attempt, text, 0, len(text), raising=False)
        quiet = wanted if wanted[0] == "read" else ("read", None)
        failures += compare("try", f"{name}, the read that answers None", tried, quiet)
        failures += compare(
            "valid", f"is_valid of {name}", valid(text, 0, len(text)), wanted[0] == "read"
        )
        if isinstance(text, bytearray):
            # No read keeps a view of the octets, refused or not, so that they can be resized.
            text.append(0)
            del text[-1]
        if isinstance(text, str) and not _holds_a_lone_surrogate(text):
            # The text's UTF-8 is read as the text is, an index counting its octets.
            octets = text.encode()
            answer = _answer(case.format, read, bytearray(octets), 0, len(octets))
            failures += compare("read", f"{name} of the UTF-8", answer, _in_octets(wanted, text))
    if isinstance(text, str) and not isinstance(case.outcome, Accepted):
        # A text the read refuses is refused by the write of it as given, for the same reason.
        given = _answer(case.format, format_of(case).write_str, text)
        failures += compare("read", "write_str of the text", given, wanted)
    return failures


def _holds_a_lone_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(c) < 0xE000 for c in text)


def _in_octets(answer: tuple[object, ...], text: str) -> tuple[object, ...]:
    """An answer whose index counts code points, with that index counting the text's octets."""
    if answer[0] in ("refused", "limit") and isinstance(answer[2], int):
        return (*answer[:2], len(text[: answer[2]].encode()))
    return answer


def _in_a_write(answer: tuple[object, ...]) -> tuple[object, ...]:
    """A write's answer as a case states it: a refusal of a value names no index, and none is
    compared."""
    if answer[0] in ("refused", "limit", "unwritable"):
        return answer[:2]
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
    """The format that reads again a text written: its reading of ``Z``, and no other option."""
    if case.format in ("time", "date-time"):
        return _FORMATS[case.format](z_reading=z_reading_of(case))
    return _FORMATS[case.format].STANDARD


Write = tuple[str, Callable[[], Any], Callable[[], Any]]


def _writes(case: Case, writer: Any, value: Any) -> list[Write]:
    """
    Each write of the format, and its check: of the library's value, of its fields, and of a
    count. A count's instant is written by its own name, and its count by ``write``.
    """
    kind = case.format
    if kind == _EPOCH:
        parts: tuple[Any, ...] = (value.epoch_seconds,)
    else:
        parts = parts_of(kind, value_of(kind, value))
    own = _named(kind, "write")
    writes: list[Write] = [
        (
            own,
            lambda: getattr(writer, own)(value),
            lambda: getattr(writer, checked(own))(value),
        ),
        (
            "write_value",
            lambda: writer.write_value(*parts),
            lambda: writer.is_writable_value(*parts),
        ),
    ]
    if kind in _COUNTED:
        counted = _counted(kind, "write")
        writes.append(
            (
                counted,
                lambda: getattr(writer, counted)(*parts),
                lambda: getattr(writer, checked(counted))(*parts),
            )
        )
    return writes


def _value_writes_of(case: Case) -> list[str]:
    """
    The writes a value case is asked of: each write whose type holds the value exactly. A field
    that the library's value cannot hold, a year past 9999, is written as fields alone, and a count
    with a fraction of a second as an instant alone.
    """
    kind = case.format
    if kind == _EPOCH:
        if case.value.get("nanosecond", 0):
            return ["write_epoch_instant"]
        return ["write_epoch_instant", "write", "write_value"]
    names = ["write_value"]
    if kind in _COUNTED:
        names.append(_counted(kind, "write"))
    try:
        made_from(kind, case.value)
    except ValueError:
        return names
    return [_named(kind, "write"), *names]


def _value_wanted(case: Case) -> tuple[object, ...]:
    """What every write of a value case answers: its text, or its refusal, of no index."""
    match case.outcome:
        case Written(text):
            return ("written", text)
        case Refused(reason, None):
            if reason in WRITER_REASONS.get(case.format, ()):
                return ("unwritable", reason)
            return ("limit" if reason in _limits() else "refused", reason)
        case Broken(constraint, count):
            if constraint.upper() in _LENGTHS:
                if count is None:
                    raise AssertionError(f"{case.id}: a length refused of a value with no count")
                return length_refused(case, constraint.upper(), count)
            return ("broken", constraint.upper())
    raise AssertionError(f"{case.id} states no answer to a write")


def _judge_written_value(case: Case) -> list[str]:
    """
    A case of a value: every write of the format of the case's options, and of no option where it
    sets none, writes it as the case states, or refuses it so, and its check answers which.
    """
    kind = case.format
    wanted = _value_wanted(case)
    failures = []
    if isinstance(case.outcome, Written):
        try:
            value = made_from(kind, case.value)
        except ValueError as error:
            return [f"value: the fields make no value: {error}"]
        # The value's own text, held to no option, is the one spelling.
        written = _written(value, case)
        if written != case.outcome.text:
            failures.append(f"value: {written!a}, and not {case.outcome.text!a}")
    instant = made_from(kind, case.value) if kind == _EPOCH else None
    for made, writer in _formats_of(case):
        for name in _value_writes_of(case):
            write, check = _value_write(case, writer, name, instant)
            answer = _in_a_write(_answer(kind, write))
            failures += compare("value", f"{made}.{name}", answer, wanted)
            writes_it = wanted[0] == "written"
            failures += compare("check", f"{made}.{checked(name)}", check(), writes_it)
    return failures


def _value_write(
    case: Case, writer: Any, name: str, instant: Any
) -> tuple[Callable[[], Any], Callable[[], Any]]:
    """The write of a value case's value by name, and its check."""
    if name == "write_epoch_instant":
        return (
            lambda: writer.write_epoch_instant(instant),
            lambda: writer.is_writable_epoch_instant(instant),
        )
    parts = parts_of(case.format, case.value)
    if name == _named(case.format, "write") and case.format != _EPOCH:
        value = made_from(case.format, case.value)
        return lambda: writer.write(value), lambda: writer.is_writable(value)
    return (
        lambda: getattr(writer, name)(*parts),
        lambda: getattr(writer, checked(name))(*parts),
    )


def _judges_the_value(case: Case) -> bool:
    """Whether the case asks the judgement of its value read: accepted, or refused on the value."""
    if isinstance(case.outcome, Accepted):
        return True
    return isinstance(case.outcome, Broken) and case.outcome.constraint in VALUE_OPTIONS


def _judge_violation(case: Case) -> list[str]:
    """
    The judgement of the value by the options, through the write. The text is read again with the
    options on the value left out. A value accepted is written under the options but the lengths,
    which judge a text and not the one spelling a write chooses, and names nothing. A value refused
    for an option on it is written under all the case's options, and is refused for that option,
    or for a length the case sets that its text breaks, whose count is compared with no case's.
    """
    if not _judges_the_value(case):
        return []
    lengths = ("min_length", "max_length")
    if isinstance(case.outcome, Broken):
        writer = format_of(case)
    else:
        widest = {"max_length": 512} if case.format in _COUNTED else {}
        writer = _FORMATS[case.format](**options_of(case, without=lengths), **widest)
    # A count is read with the widest bounds in place of the case's, since the default range would
    # refuse it again.
    unbounded = {"min": -_WIDEST, "max": _WIDEST} if case.format == _EPOCH else {}
    reader = _FORMATS[case.format](**options_of(case, without=VALUE_OPTIONS), **unbounded)
    text = case.text if case.text is not None else case.octets
    value = _read_of(reader, case.format, "try_")(text)
    entry = "the write of the value read"
    if value is None and case.format == _EPOCH:
        try:
            reader.read_epoch_instant(text)
        except DateTimeConstraintError as error:
            if error.constraint in ("MIN", "MAX"):
                # A count past the widest bounds has no value read, and no judgement is asked.
                return compare("violation", entry, "past the widest", "past the widest")
        except DateTimeSyntaxError:
            pass
    if value is None:
        return ["violation: the text is not read without the options on the value"]
    write = getattr(writer, _named(case.format, "write"))
    answer = _in_a_write(_answer(case.format, lambda: write(value)))
    writable = getattr(writer, _named(case.format, "is_writable"))(value)
    if isinstance(case.outcome, Broken):
        wanted: tuple[object, ...] = ("broken", case.outcome.constraint.upper())
        answer = wanted if _a_length_the_case_sets(case, answer) else answer
    else:
        wanted = ("written", _written(value, case))
    failures = compare("violation", entry, answer, wanted)
    if writable is not (wanted[0] == "written"):
        failures.append(f"violation: is_writable is {writable}")
    return failures


def _a_length_the_case_sets(case: Case, answer: tuple[object, ...]) -> bool:
    """A refusal for a length that the case sets, held to the case's figure, of any count."""
    if answer[:1] != ("broken",) or answer[1] not in _LENGTHS or len(answer) != 4:
        return False
    name = str(answer[1]).lower()
    return name in case.options and type(answer[2]) is int and answer[3] == case.options[name]


def _judge_accepted(case: Case, accepted: Accepted) -> list[str]:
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
    # that text its count, and the case's figure, or the default, its bound. The format made of the
    # case's options but that length then writes it, where the case sets the length.
    wanted: tuple[object, ...] = ("written", accepted.written)
    broken = spelt_out_of_bounds(case)
    if broken is not None:
        wanted = length_refused(case, broken, len(accepted.written or ""))
    for made, writer in _formats_of(case):
        for name, write, check in _writes(case, writer, value):
            failures += compare("written", f"{made}.{name}", _answer(case.format, write), wanted)
            writes_it = wanted[0] == "written"
            failures += compare("check", f"{made}.{checked(name)}", check(), writes_it)
    if broken is not None and broken.lower() in case.options:
        lifted = _FORMATS[case.format](**options_of(case, without=(broken.lower(),)))
        for name, write, _ in _writes(case, lifted, value):
            answer = _answer(case.format, write)
            failures += compare("written", f"lifted.{name}", answer, ("written", accepted.written))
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
        failures += compare("written", "write_str", given, ("written", case.text))
    return failures


def spelt_out_of_bounds(case: Case) -> str | None:
    """
    The length that a case's ``written`` breaks, where its text is read: the case is a spelling out
    of bounds, and a write of the value read is refused for it. None of any other case.
    """
    if not isinstance(case.outcome, Accepted) or case.format not in _COUNTED:
        return None
    size = len(case.outcome.written or "")
    if size > length_bound(case, "MAX_LENGTH"):
        return "MAX_LENGTH"
    if size < length_bound(case, "MIN_LENGTH"):
        return "MIN_LENGTH"
    return None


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
        case Broken(constraint, count):
            # The suite names the option as the port takes it, and the port names it as a reason is.
            # A length's count is the case's, and its bound the case's option or the default.
            if constraint.upper() in _LENGTHS:
                if count is None:
                    raise AssertionError(f"{case.id}: a length refused with no count")
                return length_refused(case, constraint.upper(), count)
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
    assert report.files == len(FAMILIES) == 34
    assert report.cases == TOTAL == sum(FAMILIES.values())
    cases = _cases()
    assert Counter(case.format for case in cases) == FORMATS_OF_THE_SUITE
    marked = Counter(mark for case in cases for mark in marks_of(case))
    assert marked == CAPABILITIES == readme_table("## The capabilities")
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
    # The tally is fed by the comparison of a write alone, and not by the judgement's start: a case
    # is counted where a write of it was compared with the case's answer.
    cases = [case for case in _cases() if not marks_of(case) & DECLARED]
    WRITTEN.clear()
    accepted = [case for case in cases if isinstance(case.outcome, Accepted)]
    for case in accepted:
        assert judge(case) == [], case.id
    assert Counter(case.format for case in accepted) == Counter(ACCEPTED)
    assert set(WRITTEN) == {case.id for case in accepted}
    assert len(WRITTEN) == sum(ACCEPTED.values())
    WRITTEN.clear()
    values = [case for case in cases if case.value is not None]
    for case in values:
        assert judge(case) == [], case.id
    assert set(WRITTEN) == {case.id for case in values}
    assert len(WRITTEN) == VALUES_WRITTEN + VALUES_REFUSED
    written = [case for case in values if isinstance(case.outcome, Written)]
    assert len(written) == VALUES_WRITTEN
    # Each case of a text read and of a value is asked every write its entry points require, and
    # the fourteen spellings out of bounds are refused for their length.
    spelt = [case for case in accepted if spelt_out_of_bounds(case) is not None]
    assert sorted(case.id for case in spelt) == sorted(readme_spelt_out_of_bounds())
    assert len(spelt) == SPELT_OUT_OF_BOUNDS


def test_every_count_a_case_states_is_compared_and_is_the_text_s() -> None:
    # A count is held by key, and each read and write of a case that states one is held to it.
    stated = [c for c in _cases() if isinstance(c.outcome, Broken) and c.outcome.count is not None]
    assert len(stated) == CAPABILITIES["count"]
    for case in stated:
        tally = Tally(case.id)
        _TALLIES.append(tally)
        try:
            assert _judge(case) == [], case.id
        finally:
            _TALLIES.pop()
        assert tally.counts, case.id
        # The count of a text read is its code points, each ill-formed subpart of octets one.
        if case.value is None:
            assert isinstance(case.outcome, Broken)
            assert case.outcome.count == code_points_of(case), case.id


def readme_table(heading: str) -> dict[str, int]:
    """The rows of a table of the suite's README under ``heading``: a name and a number."""
    lines = _readme().splitlines()
    start = lines.index(heading)
    rows: dict[str, int] = {}
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        found = re.match(r"\| `([A-Za-z_]+)` \| ([0-9,]+) \|", line)
        if found:
            rows[found[1]] = int(found[2].replace(",", ""))
    return rows


def readme_spelt_out_of_bounds() -> list[str]:
    """
    The ids the README lists as spellings out of bounds, under The length of a text. An id that
    begins with a dot is the one before it with its last two names in place of the last two.
    """
    text = _readme()
    start = text.index("\n## The length of a text\n")
    section = text[start : text.index("\n## ", start + 1)]
    listed = section.split("spelling out of bounds:", 1)[1].split("A reader expects", 1)[0]
    ids: list[str] = []
    for name in re.findall(r"`([a-z0-9.-]+)`", listed):
        ids.append(ids[-1].rsplit(".", 2)[0] + name if name.startswith(".") else name)
    return ids


def _readme() -> str:
    other = os.environ.get("LTR8_HUB_DATETIME")
    cases = (
        Path(other) / "conformance" / "cases" if other is not None else ROOT / ".suite" / "cases"
    )
    return (cases / "README.md").read_text(encoding="utf-8")


def test_the_writer_s_reasons_and_options_are_the_readme_s() -> None:
    text = _readme()
    for heading, table in (
        ("## The writer's reasons", WRITER_REASONS),
        ("## The writer's options", WRITER_OPTIONS),
    ):
        start = text.index(f"\n{heading}\n")
        section = text[start : text.index("\n## ", start + 1)]
        rows = re.findall(r"^\| `([A-Za-z_]+)` \| ((?:`[a-z-]+`(?:, )?)+) \|", section, re.M)
        assert rows, heading
        stated: dict[str, set[str]] = {}
        for name, formats in rows:
            for fmt in re.findall(r"`([a-z-]+)`", formats):
                stated.setdefault(fmt, set()).add(name)
        assert stated == {fmt: set(names) for fmt, names in table.items()}, heading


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
            # And refused, so that each write and each check of it fails.
            wrong = replace(case, outcome=Refused("DIGIT", None))
            _fails(case, wrong, frozenset({"value", "check"}))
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
                    # A fraction of a second is no count's, and its write and check refuse it.
                    checks = (frozenset({"value"}), frozenset({"value", "check"}))
                    _fails(case, replace(case, value=other), checks)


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


def _broken_as(case: Case, name: str) -> Broken:
    """
    A refusal of the case for the constraint named: of a length, with the case's own count, the
    code points of its text, or 0 of a value whose text the case does not state.
    """
    if name.lower() not in _LENGTH_DEFAULTS:
        return Broken(name.lower())
    count = case.outcome.count if isinstance(case.outcome, Broken) else None
    if count is None:
        count = 0 if case.value is not None else code_points_of(case)
    return Broken(name.lower(), count)


def test_finds_a_wrong_constraint() -> None:
    names = [name.upper() for name in (*VALUE_OPTIONS, "min_length", "max_length")]
    for fmt in FORMATS_OF_THE_SUITE:
        for case in _first_and_last(_is(Broken, fmt)):
            assert isinstance(case.outcome, Broken)
            other = names[(names.index(case.outcome.constraint.upper()) + 1) % len(names)]
            wrong = replace(case, outcome=_broken_as(case, other))
            _fails(case, wrong, (READ, READ | {"violation"}))
            wrong = replace(case, outcome=Accepted(_a_value(fmt), "x"))
            # A count past the widest bounds has no value to judge, and no judgement fails.
            _fails(case, wrong, (FLIPPED | {"violation", "written"}, FLIPPED | {"written"}))
    for constraint in names:
        for case in _first_and_last(_broken_for(constraint.lower())):
            other = names[(names.index(constraint) + 1) % len(names)]
            wrong = replace(case, outcome=_broken_as(case, other))
            # A value's write is no read: each of its writes fails, and its checks hold.
            _fails(case, wrong, (READ, READ | {"violation"}, frozenset({"value"})))
    # A read that is a refusal of the options, in place of one that is read.
    for case in _first_and_last(_is(Accepted, options=True)):
        _fails(case, replace(case, outcome=_broken_as(case, "max_length")), FLIPPED)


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


@pytest.mark.parametrize("wrong", _WRONG_FIGURES)
def test_finds_a_wrong_count_and_a_wrong_bound_of_a_length_read_and_written(
    wrong: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Each true case passes before the plant, and the report is made before it.
    report = _report()
    refused = [c for c in _cases() if _length_of(c) is not None and c.value is None]
    values = [c for c in _cases() if _length_of(c) is not None and c.value is not None]
    assert {c.format for c in values} == set(_COUNTED)
    reads: list[Case] = []
    for fmt in _COUNTED:
        for name in _LENGTH_DEFAULTS:
            of = [c for c in refused if c.format == fmt and _length_of(c) == name]
            assert of, (fmt, name)
            reads += [of[0], of[-1]]
    octets = [c for c in refused if c.octets is not None]
    assert octets
    reads += [octets[0], octets[-1]]
    writes = [c for c in _cases() if spelt_out_of_bounds(c) is not None]
    assert {c.format for c in writes} == set(_COUNTED)
    assert all(report.failed.get(c.id) is None for c in reads + writes + values)

    with monkeypatch.context() as planted:
        _plant_length(planted, "READ", _WRONG_FIGURES[wrong])
        for case in reads:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            assert _prefixes(failed.get(case.id, [])) == READ, (wrong, case.id, failed)
        # A value's write is no read, and a plant in the read's refusal changes none of it.
        for case in values:
            assert run_suite({"planted.json": Family(cases=[case])}).failed == {}, case.id
    with monkeypatch.context() as planted:
        _plant_length(planted, "WRITE", _WRONG_FIGURES[wrong])
        for case in writes:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            assert _prefixes(failed.get(case.id, [])) == {"written"}, (wrong, case.id, failed)
        for case in values:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            assert _prefixes(failed.get(case.id, [])) == {"value"}, (wrong, case.id, failed)
        # A text refused for its length is refused so by its write as given, with the same figures.
        for case in reads:
            if case.text is None:
                continue
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            lines = failed.get(case.id, [])
            assert lines, (wrong, case.id)
            assert all("write_str" in line for line in lines), (wrong, case.id, failed)


def _of_format(fmt: str, also: Callable[[Case], bool] = bool) -> Callable[[Case], bool]:
    return lambda case: case.format == fmt and also(case)


def _ran(case: Case) -> dict[str, list[str]]:
    return run_suite({"planted.json": Family(cases=[case])}).failed


def _counted_reads() -> list[Case]:
    """The first and last case of a text refused for each length of each format, and of octets."""
    refused = [c for c in _cases() if _length_of(c) is not None and c.value is None]
    chosen: list[Case] = []
    for fmt in _COUNTED:
        for name in _LENGTH_DEFAULTS:
            of = [c for c in refused if c.format == fmt and _length_of(c) == name]
            assert of, (fmt, name)
            chosen += [of[0], of[-1]]
    octets = [c for c in refused if c.octets is not None]
    return [*chosen, octets[0], octets[-1]]


def test_finds_a_wrong_count_that_a_case_states() -> None:
    # The count is the case's, compared exactly: one more or one less fails every read and the
    # write of the text as given, and a write of a value as well, which the test of a value holds.
    for case in _counted_reads():
        assert isinstance(case.outcome, Broken)
        count = case.outcome.count
        assert count is not None
        for wrong in (count + 1, count - 1):
            _fails(case, replace(case, outcome=Broken(case.outcome.constraint, wrong)), READ)


def _plant(monkeypatch: pytest.MonkeyPatch, kind: Any, side: str, method: str, made: Any) -> None:
    """The library's default refusal of a read or a write, whose ``method`` answers ``made``."""
    monkeypatch.setattr(type(getattr(kind, f"DEFAULT_{side}_REFUSAL")), method, made)


def test_finds_a_refusal_of_another_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    # A refusal of the right reason or constraint and of another kind fails: a syntax refusal made a
    # limit, a writer's reason made a syntax refusal, and a constraint made a limit.
    syntax = [c for c in _cases() if _refused_for("DIGIT")(c) and c.format == "duration"]
    fraction = [c for c in _cases() if _is(Refused, _EPOCH, text=False)(c) and c.value]
    bounded = [
        c for c in _cases() if c.value is not None and c.format == _EPOCH and _broken_for("max")(c)
    ]
    assert syntax
    assert fraction
    assert bounded
    with monkeypatch.context() as planted:
        _plant(
            planted,
            DurationFormat,
            "READ",
            "syntax",
            lambda self, text, pos, endpos, fmt, reason, index: SpanLimitError(
                "planted", reason, 0, index
            ),
        )
        for case in (syntax[0], syntax[-1]):
            failed = _ran(case)
            assert _prefixes(failed[case.id]) == READ, failed
            assert all("('limit', 'DIGIT'" in line for line in failed[case.id]), failed
    with monkeypatch.context() as planted:
        _plant(
            planted,
            EpochSecondsFormat,
            "WRITE",
            "unwritable",
            lambda self, fmt, reason: DateTimeSyntaxError("planted", reason, 0),
        )
        for case in (fraction[0], fraction[-1]):
            failed = _ran(case)
            assert _prefixes(failed[case.id]) == {"value"}, failed
            assert all("('refused', 'FRACTION')" in line for line in failed[case.id]), failed
    with monkeypatch.context() as planted:
        _plant(
            planted,
            EpochSecondsFormat,
            "WRITE",
            "bound",
            lambda self, *handed: DateTimeLimitError("planted", "MAGNITUDE", 0, 0),
        )
        for case in (bounded[0], bounded[-1]):
            assert _prefixes(_ran(case)[case.id]) == {"value"}


def test_finds_a_check_of_a_write_that_is_wrong(monkeypatch: pytest.MonkeyPatch) -> None:
    # The check of a write answers whether it writes: one that answers the other way fails, of a
    # value written, of a value refused, and of a value read and written again.
    written = [c for c in _cases() if c.format == "date" and isinstance(c.outcome, Written)]
    refused = [c for c in _cases() if c.format == "date" and _broken_for("max")(c) and c.value]
    accepted = [c for c in _cases() if _is(Accepted, "date")(c)]
    right = DateFormat.is_writable_value
    monkeypatch.setattr(DateFormat, "is_writable_value", lambda self, *f: not right(self, *f))
    for case in (written[0], written[-1], refused[0], refused[-1], accepted[0], accepted[-1]):
        failed = _ran(case)
        assert _prefixes(failed[case.id]) == {"check"}, failed
        assert all("is_writable_value" in line for line in failed[case.id]), failed


def test_finds_a_refused_write_that_still_answers_a_text(monkeypatch: pytest.MonkeyPatch) -> None:
    # A write answers its text or raises; one that answers a text where it refuses fails. A check
    # that still answers false is held to the write, which writes nothing where it refuses.
    refused = [c for c in _cases() if c.value is not None and c.format == "period"]
    refused = [c for c in refused if not isinstance(c.outcome, Written)]
    right = PeriodFormat.write_int

    def write_int(self: Any, *fields: Any) -> str:
        try:
            return right(self, *fields)
        except ValueError:
            return "P0M"

    monkeypatch.setattr(PeriodFormat, "write_int", write_int)
    for case in (refused[0], refused[-1]):
        failed = _ran(case)
        assert _prefixes(failed[case.id]) == {"value"}, failed
        assert all("('written', 'P0M')" in line for line in failed[case.id]), failed


def test_a_length_expected_with_no_bound_is_a_fault_of_the_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The bound of every length is compared: an expected length built with none fails the case as a
    # fault of the runner, and never passes it, of a read and of a write.
    values = [c for c in _cases() if _length_of(c) is not None and c.value is not None]
    spelt = [c for c in _cases() if spelt_out_of_bounds(c) is not None]
    monkeypatch.setattr(
        "tests.test_conformance_suite.length_refused", lambda case, name, count: ("broken", name)
    )
    for case in [*_counted_reads(), values[0], values[-1], spelt[0], spelt[-1]]:
        failed = _ran(case)
        assert failed, case.id
        assert any("fault of the runner: a length expected" in line for line in failed[case.id])


def test_a_judgement_that_compares_nothing_fails_every_case(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The tallies are fed by ``compare`` alone: a judgement whose comparisons answer nothing asks
    # no entry point and holds no count, and every case fails for it, of every kind.
    report = _report()
    monkeypatch.setattr("tests.test_conformance_suite.compare", lambda *given: [])
    chosen = [c for fmt in FORMATS_OF_THE_SUITE for c in _first_and_last(_of_format(fmt))]
    kinds = (Accepted, Broken, NoFormat, Refused, Written)
    chosen += [c for kind in kinds for c in _first_and_last(_is(kind, text=False))]
    chosen += _counted_reads()
    for case in chosen:
        assert report.failed.get(case.id) is None
        failed = _ran(case)[case.id]
        assert failed, case.id
        assert _prefixes(failed) <= {"asked", "count"}, (case.id, failed)
        stated = isinstance(case.outcome, Broken) and case.outcome.count is not None
        assert ("count" in _prefixes(failed)) is stated, (case.id, failed)


@pytest.mark.parametrize(
    "helper", ["_reads", "_writes", "_value_writes_of", "_formats_of", "_judges_the_value"]
)
def test_a_judgement_that_leaves_out_an_entry_point_fails(
    helper: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Each helper that gives the judgement its entry points, made to give none: the cases it serves
    # fail, for what was not asked, since ``required`` states the entry points apart from it.
    empty: dict[str, Any] = {
        "_reads": lambda case: iter(()),
        "_writes": lambda case, writer, value: [],
        "_value_writes_of": lambda case: [],
        "_formats_of": lambda case: [],
        "_judges_the_value": lambda case: False,
    }
    served: dict[str, Callable[[Case], bool]] = {
        "_reads": lambda c: c.value is None and not isinstance(c.outcome, NoFormat),
        "_writes": lambda c: isinstance(c.outcome, Accepted),
        "_value_writes_of": lambda c: c.value is not None,
        "_formats_of": lambda c: c.value is not None or isinstance(c.outcome, Accepted),
        "_judges_the_value": lambda c: c.value is None and _judges_the_value(c),
    }
    report = _report()
    chosen = [
        c for fmt in FORMATS_OF_THE_SUITE for c in _first_and_last(_of_format(fmt, served[helper]))
    ]
    monkeypatch.setattr(f"tests.test_conformance_suite.{helper}", empty[helper])
    for case in chosen:
        assert report.failed.get(case.id) is None
        failed = _ran(case)[case.id]
        assert "asked" in _prefixes(failed), (case.id, failed)


def test_finds_a_spelling_out_of_bounds_written_as_any_other(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The fourteen whose ``written`` breaks a length: a runner that expects their write to write
    # fails each, since the library refuses it, and the format without the length set writes it.
    spelt = [c for c in _cases() if spelt_out_of_bounds(c) is not None]
    assert len(spelt) == SPELT_OUT_OF_BOUNDS
    monkeypatch.setattr("tests.test_conformance_suite.spelt_out_of_bounds", lambda case: None)
    for case in spelt:
        failed = _ran(case)[case.id]
        assert _prefixes(failed) == {"written", "check"}, (case.id, failed)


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
            other = "min_length" if constraint == "max_length" else "max_length"
            return replace(case, outcome=_broken_as(case, other))
        case NoFormat():
            return replace(case, options={})
        case Accepted(value, written):
            name = next(iter(value))
            return replace(case, outcome=Accepted(value | {name: _changed(value[name])}, written))
        case Written(text):
            return replace(case, outcome=Written(text + "0"))
    raise AssertionError("an outcome")


def test_finds_a_wrong_refusal_of_a_value_and_a_value_written_that_is_refused() -> None:
    refused = [c for c in _cases() if c.value is not None and not isinstance(c.outcome, Written)]
    assert len(refused) == VALUES_REFUSED
    reasons = ["YEAR", "MAGNITUDE", "MONTHS_RANGE", "FRACTION", "DIGIT"]
    names = [name.upper() for name in (*VALUE_OPTIONS, "min_length", "max_length")]
    value = frozenset({"value"})
    for case in refused:
        match case.outcome:
            case Refused(reason, _):
                other = reasons[(reasons.index(reason) + 1) % len(reasons)]
                _fails(case, replace(case, outcome=Refused(other, None)), value)
                # A reason of a read where a writer's is given, or the other way: another kind.
                _fails(case, replace(case, outcome=_broken_as(case, "max")), value)
            case Broken(constraint, count):
                other = names[(names.index(constraint.upper()) + 1) % len(names)]
                _fails(case, replace(case, outcome=_broken_as(case, other)), value)
                _fails(case, replace(case, outcome=Refused("DIGIT", None)), value)
                if count is not None:
                    for wrong in (count + 1, count - 1):
                        _fails(case, replace(case, outcome=Broken(constraint, wrong)), value)
        # A refused write said to write: each write fails, and each check of it; fields that no
        # value of the library holds make none to write.
        checks = (frozenset({"value", "check"}), value)
        _fails(case, replace(case, outcome=Written("x")), checks)
    # And fields that are written, said to be refused.
    for fmt in FORMATS_OF_THE_SUITE:
        chosen = [c for c in _cases() if c.format == fmt and isinstance(c.outcome, Written)]
        for case in (chosen[0], chosen[-1]):
            reason = {"duration": "MAGNITUDE", "period": "MONTHS_RANGE", _EPOCH: "FRACTION"}.get(
                fmt, "YEAR"
            )
            _fails(
                case, replace(case, outcome=Refused(reason, None)), frozenset({"value", "check"})
            )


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
