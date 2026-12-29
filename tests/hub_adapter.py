"""
ltr8-datetime's adapter to the reader of its hub's suite (``tests/hub/``): the one place the
library's names meet the suite's. ``tests/test_hub_suite.py`` runs the shared tests through it.
"""

import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import ltr8.datetime as package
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
from tests.hub.suite import (
    Adapter,
    Calls,
    Case,
    Counts,
    FormatAdapter,
    Handed,
    Json,
    Listing,
    Options,
    PortRefusal,
    Read,
    RefusalKind,
    Shape,
    Write,
    WriteText,
    recorded,
)

ROOT = Path(__file__).resolve().parent.parent
PIN = (ROOT / "SUITE_PIN").read_text(encoding="ascii").strip()
_LARGEST = 2**53 - 1
_NANOSECONDS = 10**9
# RFC 9651's range, the widest bounds of a count (The value judged).
_WIDEST = 999_999_999_999_999
_BOUNDS = ("min", "exclusive_min", "max", "exclusive_max")


# ── the shapes of the README ─────────────────────────────────────────────────────────────────


def _int(value: Any) -> bool:
    return type(value) is int and abs(value) <= _LARGEST


def _bool(value: Any) -> bool:
    return type(value) is bool


def _text(value: Any) -> bool:
    return isinstance(value, str)


def _count(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"-?(0|[1-9][0-9]*)", value) is not None


def _fields(**kinds: Shape) -> Shape:
    def shape(value: Any) -> bool:
        return (
            isinstance(value, dict)
            and value.keys() == kinds.keys()
            and all(kind(value[name]) for name, kind in kinds.items())
        )

    return shape


_DATE: dict[str, Shape] = {"year": _int, "month": _int, "day": _int}
_CLOCK: dict[str, Shape] = {
    "hour": _int,
    "minute": _int,
    "second": _int,
    "nanosecond": _int,
    "offset_minutes": _int,
    "unknown_offset": _bool,
}


def _epoch_value(value: Any) -> bool:
    """A count read, its text and at times its date-time; or an instant to write."""
    if not isinstance(value, dict):
        return False
    if value.keys() == {"seconds", "nanosecond"}:
        return _int(value["seconds"]) and _int(value["nanosecond"])
    return (
        value.keys() in ({"seconds", "text"}, {"seconds", "text", "date_time"})
        and _int(value["seconds"])
        and _count(value["text"])
        and _text(value.get("date_time", ""))
    )


_DATE_REASONS = dict.fromkeys(("DIGIT", "SEPARATOR", "END", "TRAILING", "MONTH", "DAY"), True)
_TIME_REASONS = dict.fromkeys(
    (
        "DIGIT",
        "SEPARATOR",
        "OFFSET",
        "END",
        "TRAILING",
        "FRACTION_LENGTH",
        "HOUR",
        "MINUTE",
        "SECOND",
        "LEAP_SECOND",
        "OFFSET_HOUR",
        "OFFSET_MINUTE",
    ),
    True,
)
_SPAN_REASONS = dict.fromkeys(
    ("DIGIT", "DESIGNATOR", "COMPONENT", "ORDER", "END", "TRAILING", "EMPTY"), True
)
_BOUNDS_OF: dict[str, Shape] = dict.fromkeys(_BOUNDS, _text)
_LENGTHS_OF: dict[str, Shape] = {"min_length": _int, "max_length": _int}
_Z: dict[str, Shape] = {"z_reading": lambda value: value in ("rfc9557", "rfc3339")}
_LENGTHS = frozenset({"min_length", "max_length"})


def _listing(
    value: Shape, options: Mapping[str, Shape], reasons: Mapping[str, bool], **more: Any
) -> Listing:
    return Listing(
        options=options,
        reasons=reasons,
        constraints=frozenset(options) - {"z_reading", "allow_leading_zeros", "max_digits"},
        value=value,
        writes=True,
        writes_value=True,
        **more,
    )


_Z_WRITTEN = frozenset({"z_reading"})
_FRACTION = frozenset({"FRACTION_LENGTH"})

LISTINGS = {
    "date": _listing(
        _fields(**_DATE), _BOUNDS_OF, _DATE_REASONS, writer_reasons=frozenset({"YEAR"})
    ),
    "time": _listing(
        _fields(**_CLOCK),
        _BOUNDS_OF | {"fraction_digits": _int} | _Z,
        _TIME_REASONS,
        defaults=frozenset({"z_reading"}),
        writer_options=_Z_WRITTEN,
        limits=_FRACTION,
    ),
    "date-time": _listing(
        _fields(**_DATE, **_CLOCK),
        _BOUNDS_OF | {"fraction_digits": _int} | _Z,
        _DATE_REASONS | _TIME_REASONS,
        defaults=frozenset({"z_reading"}),
        writer_reasons=frozenset({"YEAR"}),
        writer_options=_Z_WRITTEN,
        limits=_FRACTION,
    ),
    "duration": _listing(
        _fields(nanoseconds=_count),
        _BOUNDS_OF | _LENGTHS_OF | {"fraction_digits": _int, "multiple_of": _text},
        _SPAN_REASONS | {"FRACTION_LENGTH": True, "MAGNITUDE": True},
        defaults=frozenset({"max_length"}),
        text_constraints=_LENGTHS,
        writer_reasons=frozenset({"MAGNITUDE"}),
        limits=_FRACTION | {"MAGNITUDE"},
    ),
    "period": _listing(
        _fields(months=_int),
        _BOUNDS_OF | _LENGTHS_OF | {"multiple_of": _text},
        _SPAN_REASONS | {"MONTHS_RANGE": True},
        defaults=frozenset({"max_length"}),
        text_constraints=_LENGTHS,
        writer_reasons=frozenset({"MONTHS_RANGE"}),
        limits=frozenset({"MONTHS_RANGE"}),
    ),
    "epoch-seconds": _listing(
        _epoch_value,
        dict.fromkeys(_BOUNDS, _int)
        | _LENGTHS_OF
        | {"allow_leading_zeros": _bool, "max_digits": _int},
        {"DIGIT": True},
        defaults=frozenset({"min", "max", "max_length"}),
        text_constraints=_LENGTHS,
        writer_reasons=frozenset({"FRACTION"}),
        digit_bounds={"max_digits": "DIGIT"},
    ),
}


# ── the values ───────────────────────────────────────────────────────────────────────────────

_FIELDS = {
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
}
_TYPES: dict[str, Any] = {
    "date": Date,
    "time": OffsetTime,
    "date-time": OffsetDateTime,
    "duration": Duration,
    "period": Period,
    "epoch-seconds": EpochInstant,
}
# The writer of every count's canonical text: the text a case states is what it writes.
_COUNT_WRITER = EpochSecondsFormat(min=-_WIDEST, max=_WIDEST, max_length=512)


def fields_of(kind: str) -> Callable[[Any], Json]:
    """The fields of the library's value as a case states them; an ``AssertionError`` of what is
    no value of the format."""

    def fields(value: Any) -> Json:
        if type(value) is not _TYPES[kind]:
            raise AssertionError(f"a {type(value).__name__}, and not a {_TYPES[kind].__name__}")
        if kind == "duration":
            return {"nanoseconds": str(value.nanoseconds)}
        if kind == "period":
            return {"months": value.months}
        if kind == "epoch-seconds":
            if value.nanosecond != 0:
                raise AssertionError("a count read holds a fraction of a second")
            return {
                "seconds": value.epoch_seconds,
                "text": _COUNT_WRITER.write(value.epoch_seconds),
            }
        return {name: getattr(value, name) for name in _FIELDS[kind]}

    return fields


def parts_of(kind: str, fields: Mapping[str, Any]) -> tuple[Any, ...]:
    """The fields by position, as ``write_value`` takes them and ``read_value`` hands them."""
    if kind == "duration":
        return (int(fields["nanoseconds"]),)
    if kind == "period":
        return (fields["months"],)
    if kind == "epoch-seconds":
        return (fields["seconds"],)
    return tuple(fields[name] for name in _FIELDS[kind])


def made_of(kind: str, parts: tuple[Any, ...]) -> Any:
    """The library's value of the fields by position."""
    if kind in ("time", "date-time"):
        *clock, offset, unknown = parts
        return _TYPES[kind](*clock, offset_minutes=offset, unknown_offset=unknown)
    if kind == "epoch-seconds":
        return EpochInstant(parts[0] * _NANOSECONDS)
    return _TYPES[kind](*parts)


def value_of(kind: str) -> Callable[[Json], Any]:
    """The library's value of a case's ``value``: None where its type cannot hold it, a year past
    9999 or a span past its range, which is then written by the writes of fields alone."""

    def value(fields: Json) -> Any:
        try:
            if kind == "epoch-seconds":
                return EpochInstant(fields["seconds"] * _NANOSECONDS + fields["nanosecond"])
            return made_of(kind, parts_of(kind, fields))
        except ValueError:
            return None

    return value


def _accepted_instant(accepted: Json) -> Any:
    """The instant a count read must give, of its ``accepted`` count of whole seconds."""
    return EpochInstant(accepted["seconds"] * _NANOSECONDS)


def _fields_from(kind: str, parts: tuple[Any, ...]) -> Json:
    if kind == "duration":
        return {"nanoseconds": str(parts[0])}
    if kind == "period":
        return {"months": parts[0]}
    if kind == "epoch-seconds":
        return {"seconds": parts[0], "text": _COUNT_WRITER.write(parts[0])}
    return dict(zip(_FIELDS[kind], parts, strict=True))


# ── the reads ────────────────────────────────────────────────────────────────────────────────

_ANSWERED = object()


def _value_function(calls: Calls) -> tuple[Any, ...]:
    def value(*parts: Any) -> object:
        calls.append(parts)
        return _ANSWERED

    return (value,)


def _through_fields(kind: str) -> Callable[[Any, Calls], Json]:
    def answer(result: Any, calls: Calls) -> Json:
        if result is not _ANSWERED or len(calls) != 1:
            raise AssertionError(f"the value function was called {len(calls)} times")
        return _fields_from(kind, calls[0])

    return answer


def _through_str(result: Any, calls: Calls) -> Json:
    if type(result) is not str:
        raise AssertionError(f"read_str answered a {type(result).__name__}")
    return result


def _as_given(accepted: Json, text: str) -> Json:
    return text


def _through_count(kind: str) -> Callable[[Any, Calls], Json]:
    def answer(result: Any, calls: Calls) -> Json:
        if type(result) is not int:
            raise AssertionError(f"the count's read answered a {type(result).__name__}")
        return _fields_from(kind, (result,))

    return answer


def _no_date_time(accepted: Json, text: str) -> Json:
    """A count's answer but its date-time, which ``more`` asks of the conversion alone."""
    return {k: v for k, v in accepted.items() if k != "date_time"}


def _reads(kind: str) -> tuple[Read, ...]:
    own = "read_epoch_instant" if kind == "epoch-seconds" else "read"
    of_own = fields_of(kind)
    expected = _no_date_time if kind == "epoch-seconds" else None
    # The value function is handed the value alone: its fields, or one count.
    handed = Handed(len(_FIELDS.get(kind, ("count",))))
    reads = [
        Read(own, "raising", answer=lambda v, c: of_own(v), expected=expected),
        Read(f"try_{own}", "quiet", answer=lambda v, c: of_own(v), expected=expected),
        Read("is_valid", "whether"),
        Read(
            "read_value",
            "raising",
            _value_function,
            answer=_through_fields(kind),
            expected=expected,
            handed=handed,
        ),
        Read(
            "try_read_value",
            "quiet",
            _value_function,
            answer=_through_fields(kind),
            expected=expected,
            handed=handed,
        ),
        Read("read_str", "raising", answer=_through_str, expected=_as_given),
        Read("try_read_str", "quiet", answer=_through_str, expected=_as_given),
    ]
    if kind == "epoch-seconds":
        reads += [
            Read("read", "raising", answer=_through_count(kind), expected=expected),
            Read("try_read", "quiet", answer=_through_count(kind), expected=expected),
        ]
    if kind in ("duration", "period"):
        reads += [
            Read("read_int", "raising", answer=_through_count(kind)),
            Read("try_read_int", "quiet", answer=_through_count(kind)),
        ]
    return tuple(reads)


# ── the writes ───────────────────────────────────────────────────────────────────────────────


def _writes(kind: str) -> tuple[Write, ...]:
    def held(fields: Json, value: Any) -> tuple[Any, ...] | None:
        return None if value is None else (value,)

    def parts(fields: Json, value: Any) -> tuple[Any, ...] | None:
        if kind == "epoch-seconds":
            return None if value is None or value.nanosecond else (value.epoch_seconds,)
        return parts_of(kind, fields)

    if kind == "epoch-seconds":
        return (
            Write("write_epoch_instant", held, "is_writable_epoch_instant"),
            Write("write", parts, "is_writable"),
            Write("write_value", parts, "is_writable_value"),
        )
    writes = [Write("write", held, "is_writable"), Write("write_value", parts, "is_writable_value")]
    if kind in ("duration", "period"):
        writes.append(Write("write_int", parts, "is_writable_int"))
    return tuple(writes)


# ── the formats ──────────────────────────────────────────────────────────────────────────────

_FORMATS: dict[str, Any] = {
    "date": DateFormat,
    "time": TimeFormat,
    "date-time": DateTimeFormat,
    "duration": DurationFormat,
    "period": PeriodFormat,
    "epoch-seconds": EpochSecondsFormat,
}


# The one class of each kind a format's own refusals are: a duration's and a period's are the
# spans', and every other format's the dates' and times'.
_DATE_TIME_CLASSES: dict[RefusalKind, type[BaseException]] = {
    "syntax": DateTimeSyntaxError,
    "constraint": DateTimeConstraintError,
    "limit": DateTimeLimitError,
    "unwritable": DateTimeTextError,
}
_SPAN_CLASSES: dict[RefusalKind, type[BaseException]] = {
    "syntax": SpanSyntaxError,
    "constraint": SpanConstraintError,
    "limit": SpanLimitError,
    "unwritable": SpanTextError,
}


def _bound(kind: str, text: str) -> Any:
    """A bound as the library takes it: the value the text is, read with no option."""
    if kind in ("duration", "period"):
        return _FORMATS[kind](max_length=512).read(text)
    return _FORMATS[kind].STANDARD.read(text)


def _maker(kind: str) -> Callable[[Options | None, Any], Any]:
    def make(options: Options | None, callers: Any) -> Any:
        given: dict[str, Any] = {}
        for name, setting in (options or {}).items():
            bound = kind != "epoch-seconds" and name in (*_BOUNDS, "multiple_of")
            given[name] = _bound(kind, setting) if bound else setting
        if callers is not None:
            given |= {"read_refusal": callers.read, "write_refusal": callers.write}
        return _FORMATS[kind](**given)

    return make


def _handed(side: str, method: str, handed: Mapping[str, Any]) -> PortRefusal:
    """What the library handed the reader's caller refusal, as the reader holds a refusal."""
    if method == "syntax":
        return PortRefusal("syntax", handed["reason"], index=handed["index"])
    if method == "max_digits":
        return PortRefusal("syntax", "DIGIT", index=handed["index"], bound=handed["bound"])
    if method == "length":
        return PortRefusal(
            "constraint", handed["constraint"], count=handed["count"], bound=handed["bound"]
        )
    if method == "bound":
        return PortRefusal("constraint", handed["constraint"], bound=handed["bound"])
    if method == "fraction_digits":
        return PortRefusal("constraint", "FRACTION_DIGITS", bound=handed["bound"])
    if method == "limit":
        return PortRefusal("limit", handed["limit"], index=handed["index"], bound=handed["bound"])
    if method == "unwritable":
        return PortRefusal("unwritable", handed["reason"])
    raise AssertionError(f"no refusal of the library is handed to {method}")


def _read_again(options: Options) -> Options:
    """A count read again: its bounds left out and the widest put in (The value judged)."""
    return {
        **{k: v for k, v in options.items() if k not in _BOUNDS},
        "min": -_WIDEST,
        "max": _WIDEST,
    }


def _digit_run(option: str, text: str, options: Options | None) -> int | None:
    return len(text.removeprefix("-")) if option == "max_digits" else None


def _epoch_default(option: str) -> int | None:
    return {"min": -62167219200, "max": 253402300799}.get(option)


def _date_time_of(case: Case) -> list[str]:
    """The conversion of a count to a date-time of the unknown offset, where a case states it,
    written by the date-time writer of no option."""
    accepted = case.accepted
    if not isinstance(accepted, dict) or "date_time" not in accepted:
        return []
    try:
        stamp = recorded(OffsetDateTime.from_epoch_seconds, accepted["seconds"])
        written = recorded(DateTimeFormat.STANDARD.write, stamp)
    except ValueError as error:
        return [f"the count has no date-time: {type(error).__name__}"]
    if written != accepted["date_time"]:
        return [f"the count's date-time is {written!a}, and not {accepted['date_time']!a}"]
    return []


def _date_time_asked(case: Case) -> list[str]:
    accepted = case.accepted
    if isinstance(accepted, dict) and "date_time" in accepted:
        return ["OffsetDateTime.from_epoch_seconds", "DateTimeFormat.write"]
    return []


def _spelling(kind: str) -> Callable[[Case, Json], str | None]:
    """The text a write would write, as the library spells it with no option on the value."""

    def spell(case: Case, fields: Json) -> str | None:
        value = (
            value_of(kind)(fields) if "seconds" not in fields or "nanosecond" in fields else None
        )
        if value is None and kind == "epoch-seconds" and "text" in fields:
            return str(fields["text"])
        if value is None or (kind == "epoch-seconds" and value.nanosecond):
            return None
        if kind in ("time", "date-time"):
            return str(value.text((case.options or {}).get("z_reading", "rfc9557")))
        if kind == "epoch-seconds":
            return str(value.epoch_seconds)
        return str(value)

    return spell


def _format(kind: str) -> FormatAdapter:
    factory = _FORMATS[kind]
    epoch = kind == "epoch-seconds"
    unasked = {
        "min": "an option, held through the format the case's options make",
        "exclusive_min": "an option, as min",
        "max": "an option, as min",
        "exclusive_max": "an option, as min",
    }
    for name in ("fraction_digits", "z_reading", "max_length", "min_length", "multiple_of"):
        if hasattr(factory, name):
            unasked[name] = "an option, as min"
    if epoch:
        unasked |= {"allow_leading_zeros": "an option, as min", "max_digits": "an option, as min"}
    unasked |= {
        "STANDARD": "asked as the format of no option, beside the one made of none",
        "DEFAULT_READ_REFUSAL": "the refusal a format made of no refusal raises, which is asked",
        "DEFAULT_WRITE_REFUSAL": "the same, of a write",
        "ReadRefusal": "the protocol of the reader's caller refusal of a read",
        "WriteRefusal": "the protocol of the reader's caller refusal of a write",
    }
    return FormatAdapter(
        listing=LISTINGS[kind],
        factory=factory.__name__,
        make=_maker(kind),
        refusal_class=_SPAN_CLASSES if kind in ("duration", "period") else _DATE_TIME_CLASSES,
        reads=_reads(kind),
        writes=_writes(kind),
        write_text=WriteText("write_str", "is_writable_str"),
        standard=("STANDARD", factory.STANDARD),
        protocols=(factory.ReadRefusal, factory.WriteRefusal),
        handed=_handed,
        options_refusal=(ValueError, TypeError),
        value=value_of(kind),
        fields=fields_of(kind),
        accepted_value=_accepted_instant if epoch else None,
        value_read="read_epoch_instant" if epoch else "read",
        read_again=_read_again if epoch else None,
        digit_run=_digit_run if epoch else None,
        option_default=_epoch_default if epoch else None,
        more=_date_time_of if epoch else None,
        more_required=_date_time_asked if epoch else None,
        spelling=_spelling(kind),
        unasked=unasked,
    )


def _refusal(thrown: BaseException) -> PortRefusal | None:
    """The library's refusal as the reader holds it."""
    if isinstance(thrown, (DateTimeSyntaxError, SpanSyntaxError)):
        return PortRefusal("syntax", thrown.reason, index=thrown.index)
    if isinstance(thrown, (DateTimeConstraintError, SpanConstraintError)):
        return PortRefusal("constraint", thrown.constraint, count=thrown.count, bound=thrown.bound)
    if isinstance(thrown, (DateTimeLimitError, SpanLimitError)):
        return PortRefusal("limit", thrown.limit, index=thrown.index, bound=thrown.bound)
    if isinstance(thrown, (DateTimeTextError, SpanTextError)):
        return PortRefusal("unwritable", thrown.reason)
    return None


def _limit_bounds(kind: str, limit: str, case: Case) -> tuple[int, ...]:
    """A period's range has two ends, and a negative period's refusal holds the lower."""
    text = case.input if case.input is not None else ""
    if limit == "MONTHS_RANGE" and text.startswith("-"):
        return (-(2**31),)
    return ()


def _epoch(case: Case) -> bool:
    return case.format == "epoch-seconds"


def _max_digits(case: Case) -> bool:
    return _epoch(case) and "max_digits" in (case.options or {})


ADAPTER = Adapter(
    hub="ltr8-datetime",
    pin=PIN,
    root=ROOT,
    formats={kind: _format(kind) for kind in _FORMATS},
    # The figures at the pin: the cases judged, and each entry point's questions over them.
    counts=Counts(
        run=6932,
        skipped={},
        asked={
            "DateFormat": 6,
            "DateFormat with the reader's refusals": 6,
            "DateTimeFormat": 9,
            "DateTimeFormat with the reader's refusals": 9,
            "DateTimeFormat.write": 31,
            "DurationFormat": 20,
            "DurationFormat with the reader's refusals": 20,
            "EpochSecondsFormat": 36,
            "EpochSecondsFormat with the reader's refusals": 36,
            "OffsetDateTime.from_epoch_seconds": 31,
            "PeriodFormat": 17,
            "PeriodFormat with the reader's refusals": 17,
            "TimeFormat": 10,
            "TimeFormat with the reader's refusals": 10,
            "by DateFormat": 84_878,
            "by DateFormat with the reader's refusals": 84_878,
            "by DateTimeFormat": 118_024,
            "by DateTimeFormat with the reader's refusals": 118_024,
            "by DurationFormat": 126_248,
            "by DurationFormat with the reader's refusals": 126_248,
            "by EpochSecondsFormat": 178_822,
            "by EpochSecondsFormat with the reader's refusals": 178_822,
            "by PeriodFormat": 69_813,
            "by PeriodFormat with the reader's refusals": 69_813,
            "by STANDARD": 436_996,
            "by TimeFormat": 147_971,
            "by TimeFormat with the reader's refusals": 147_971,
            "is_valid(a bytes whose methods lie)": 17_043,
            "is_valid(a memoryview of a part)": 17_043,
            "is_valid(a range of a bytearray)": 17_043,
            "is_valid(a range of a memoryview)": 17_043,
            "is_valid(a range of a str in its own characters)": 15_535,
            "is_valid(a range of a str)": 15_611,
            "is_valid(a range of a str beside lone surrogates)": 15_611,
            "is_valid(a range of bytes in its own characters)": 16_967,
            "is_valid(a range of bytes)": 17_043,
            "is_valid(bytearray)": 17_043,
            "is_valid(bytes)": 17_043,
            "is_valid(memoryview)": 17_043,
            "is_valid(str)": 15_611,
            "is_valid(a str whose methods lie)": 15_611,
            "is_writable": 5_443,
            "is_writable again": 1_278,
            "is_writable_epoch_instant": 1_122,
            "is_writable_epoch_instant again": 314,
            "is_writable_int": 1_019,
            "is_writable_int again": 212,
            "is_writable_str": 15_611,
            "is_writable_value": 5_495,
            "is_writable_value again": 1_278,
            "read again": 772,
            "read again, nothing read": 136,
            "read back": 1_988,
            "read(a bytes whose methods lie)": 17_043,
            "read(a memoryview of a part)": 17_043,
            "read(a range of a bytearray)": 17_043,
            "read(a range of a memoryview)": 17_043,
            "read(a range of a str in its own characters)": 15_535,
            "read(a range of a str)": 15_611,
            "read(a range of a str beside lone surrogates)": 15_611,
            "read(a range of bytes in its own characters)": 16_967,
            "read(a range of bytes)": 17_043,
            "read(bytearray)": 17_043,
            "read(bytes)": 17_043,
            "read(memoryview)": 17_043,
            "read(str)": 15_611,
            "read(a str whose methods lie)": 15_611,
            "read_epoch_instant(a bytes whose methods lie)": 3_272,
            "read_epoch_instant(a memoryview of a part)": 3_272,
            "read_epoch_instant(a range of a bytearray)": 3_272,
            "read_epoch_instant(a range of a memoryview)": 3_272,
            "read_epoch_instant(a range of a str in its own characters)": 3_204,
            "read_epoch_instant(a range of a str)": 3_230,
            "read_epoch_instant(a range of a str beside lone surrogates)": 3_230,
            "read_epoch_instant(a range of bytes in its own characters)": 3_246,
            "read_epoch_instant(a range of bytes)": 3_272,
            "read_epoch_instant(bytearray)": 3_272,
            "read_epoch_instant(bytes)": 3_272,
            "read_epoch_instant(memoryview)": 3_272,
            "read_epoch_instant(str)": 3_230,
            "read_epoch_instant(a str whose methods lie)": 3_230,
            "read_int(a bytes whose methods lie)": 4_295,
            "read_int(a memoryview of a part)": 4_295,
            "read_int(a range of a bytearray)": 4_295,
            "read_int(a range of a memoryview)": 4_295,
            "read_int(a range of a str in its own characters)": 3_734,
            "read_int(a range of a str)": 3_766,
            "read_int(a range of a str beside lone surrogates)": 3_766,
            "read_int(a range of bytes in its own characters)": 4_263,
            "read_int(a range of bytes)": 4_295,
            "read_int(bytearray)": 4_295,
            "read_int(bytes)": 4_295,
            "read_int(memoryview)": 4_295,
            "read_int(str)": 3_766,
            "read_int(a str whose methods lie)": 3_766,
            "read_str(a bytes whose methods lie)": 17_043,
            "read_str(a memoryview of a part)": 17_043,
            "read_str(a range of a bytearray)": 17_043,
            "read_str(a range of a memoryview)": 17_043,
            "read_str(a range of a str in its own characters)": 15_535,
            "read_str(a range of a str)": 15_611,
            "read_str(a range of a str beside lone surrogates)": 15_611,
            "read_str(a range of bytes in its own characters)": 16_967,
            "read_str(a range of bytes)": 17_043,
            "read_str(bytearray)": 17_043,
            "read_str(bytes)": 17_043,
            "read_str(memoryview)": 17_043,
            "read_str(str)": 15_611,
            "read_str(a str whose methods lie)": 15_611,
            "read_value(a bytes whose methods lie)": 17_043,
            "read_value(a memoryview of a part)": 17_043,
            "read_value(a range of a bytearray)": 17_043,
            "read_value(a range of a memoryview)": 17_043,
            "read_value(a range of a str in its own characters)": 15_535,
            "read_value(a range of a str)": 15_611,
            "read_value(a range of a str beside lone surrogates)": 15_611,
            "read_value(a range of bytes in its own characters)": 16_967,
            "read_value(a range of bytes)": 17_043,
            "read_value(bytearray)": 17_043,
            "read_value(bytes)": 17_043,
            "read_value(memoryview)": 17_043,
            "read_value(str)": 15_611,
            "read_value(a str whose methods lie)": 15_611,
            "try_read(a bytes whose methods lie)": 17_043,
            "try_read(a memoryview of a part)": 17_043,
            "try_read(a range of a bytearray)": 17_043,
            "try_read(a range of a memoryview)": 17_043,
            "try_read(a range of a str in its own characters)": 15_535,
            "try_read(a range of a str)": 15_611,
            "try_read(a range of a str beside lone surrogates)": 15_611,
            "try_read(a range of bytes in its own characters)": 16_967,
            "try_read(a range of bytes)": 17_043,
            "try_read(bytearray)": 17_043,
            "try_read(bytes)": 17_043,
            "try_read(memoryview)": 17_043,
            "try_read(str)": 15_611,
            "try_read(a str whose methods lie)": 15_611,
            "try_read_epoch_instant(a bytes whose methods lie)": 3_272,
            "try_read_epoch_instant(a memoryview of a part)": 3_272,
            "try_read_epoch_instant(a range of a bytearray)": 3_272,
            "try_read_epoch_instant(a range of a memoryview)": 3_272,
            "try_read_epoch_instant(a range of a str in its own characters)": 3_204,
            "try_read_epoch_instant(a range of a str)": 3_230,
            "try_read_epoch_instant(a range of a str beside lone surrogates)": 3_230,
            "try_read_epoch_instant(a range of bytes in its own characters)": 3_246,
            "try_read_epoch_instant(a range of bytes)": 3_272,
            "try_read_epoch_instant(bytearray)": 3_272,
            "try_read_epoch_instant(bytes)": 3_272,
            "try_read_epoch_instant(memoryview)": 3_272,
            "try_read_epoch_instant(str)": 3_230,
            "try_read_epoch_instant(a str whose methods lie)": 3_230,
            "try_read_int(a bytes whose methods lie)": 4_295,
            "try_read_int(a memoryview of a part)": 4_295,
            "try_read_int(a range of a bytearray)": 4_295,
            "try_read_int(a range of a memoryview)": 4_295,
            "try_read_int(a range of a str in its own characters)": 3_734,
            "try_read_int(a range of a str)": 3_766,
            "try_read_int(a range of a str beside lone surrogates)": 3_766,
            "try_read_int(a range of bytes in its own characters)": 4_263,
            "try_read_int(a range of bytes)": 4_295,
            "try_read_int(bytearray)": 4_295,
            "try_read_int(bytes)": 4_295,
            "try_read_int(memoryview)": 4_295,
            "try_read_int(str)": 3_766,
            "try_read_int(a str whose methods lie)": 3_766,
            "try_read_str(a bytes whose methods lie)": 17_043,
            "try_read_str(a memoryview of a part)": 17_043,
            "try_read_str(a range of a bytearray)": 17_043,
            "try_read_str(a range of a memoryview)": 17_043,
            "try_read_str(a range of a str in its own characters)": 15_535,
            "try_read_str(a range of a str)": 15_611,
            "try_read_str(a range of a str beside lone surrogates)": 15_611,
            "try_read_str(a range of bytes in its own characters)": 16_967,
            "try_read_str(a range of bytes)": 17_043,
            "try_read_str(bytearray)": 17_043,
            "try_read_str(bytes)": 17_043,
            "try_read_str(memoryview)": 17_043,
            "try_read_str(str)": 15_611,
            "try_read_str(a str whose methods lie)": 15_611,
            "try_read_value(a bytes whose methods lie)": 17_043,
            "try_read_value(a memoryview of a part)": 17_043,
            "try_read_value(a range of a bytearray)": 17_043,
            "try_read_value(a range of a memoryview)": 17_043,
            "try_read_value(a range of a str in its own characters)": 15_535,
            "try_read_value(a range of a str)": 15_611,
            "try_read_value(a range of a str beside lone surrogates)": 15_611,
            "try_read_value(a range of bytes in its own characters)": 16_967,
            "try_read_value(a range of bytes)": 17_043,
            "try_read_value(bytearray)": 17_043,
            "try_read_value(bytes)": 17_043,
            "try_read_value(memoryview)": 17_043,
            "try_read_value(str)": 15_611,
            "try_read_value(a str whose methods lie)": 15_611,
            "write": 5_443,
            "write again": 1_278,
            "write_epoch_instant": 1_122,
            "write_epoch_instant again": 314,
            "write_int": 1_019,
            "write_int again": 212,
            "write_str": 15_611,
            "write_value": 5_495,
            "write_value again": 1_278,
        },
    ),
    package=package,
    set_aside={
        "Constraint": "a type of the names a constraint refusal holds",
        "DateTimeReason": "a type of the names a syntax refusal holds",
        "DateTimeTextReason": "a type of the names an unwritable refusal holds",
        "Limit": "a type of the names a limit refusal holds",
        "SpanReason": "a type of the names a syntax refusal holds",
        "SpanTextReason": "a type of the names an unwritable refusal holds",
        "ZReading": "a type of the names z_reading holds",
        "Octets": "a type of the octets a read takes, each of which the reader gives",
        "DateTimeParserError": "the base of a date's, a time's and a date-time's refusals",
        "SpanParserError": "the base of a duration's and a period's refusals",
        "Date": "a value the reader makes of a case's fields and holds a read to",
        "OffsetTime": "the same",
        "Duration": "the same",
        "Period": "the same",
        "EpochInstant": "the same",
        "ZeroOffset": "a type of a value's offset of zero, no answer of a case",
        "compare_date_times": "an order of values, which no case states",
        "compare_times": "the same",
    },
    refusal_classes={
        "syntax": (DateTimeSyntaxError, SpanSyntaxError),
        "constraint": (DateTimeConstraintError, SpanConstraintError),
        "limit": (DateTimeLimitError, SpanLimitError),
        "unwritable": (DateTimeTextError, SpanTextError),
    },
    refusal=_refusal,
    refusal_fields={
        "reason": "name",
        "constraint": "name",
        "limit": "name",
        "index": "figure",
        "count": "figure",
        "bound": "bound",
    },
    own={"epoch_seconds": _epoch, "max_digits": _max_digits},
    limit_bounds=_limit_bounds,
    # The README's sections the reader does not read by their headings: what each asks.
    sections={
        "The formats": "its table of the formats, read for their names and held to the listing",
        "A count of seconds": {
            "OffsetDateTime.from_epoch_seconds": 31,
            "DateTimeFormat.write": 31,
        },
        "The reading of `Z`": "the option z_reading, asked through each case that sets it",
        "The length of a text": "the options of a length, asked through each case that sets them",
        "The reasons a text is refused for": "the reasons, read and held to the listing",
        "The options": "its table of the options, read and held to the listing",
        "The library's choices": "the families of the choices, asked as any family",
        "The choices": "the choices within families, asked through their cases",
        "Disputed cases": "no case is disputed, and the reader reads none",
        "The tools": "the hub's tools, of which the shared tests run the plants",
    },
)
