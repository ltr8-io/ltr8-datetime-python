"""The public surface: the names, the members and their signatures, hints, and docstrings."""

import copy
import inspect
import pathlib
import pickle
from typing import Any, get_args, get_type_hints

import pytest

import ltr8
import ltr8.datetime as library
from ltr8.datetime import (
    Date,
    DateFormat,
    DateTimeConstraintError,
    DateTimeFormat,
    DateTimeSyntaxError,
    Duration,
    DurationFormat,
    EpochInstant,
    EpochSecondsFormat,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodFormat,
    SpanConstraintError,
    SpanSyntaxError,
    TimeFormat,
)
from tests.formats import NAMED

NAMES = [
    "Constraint",
    "Date",
    "DateFormat",
    "DateTimeConstraintError",
    "DateTimeFormat",
    "DateTimeLimitError",
    "DateTimeParserError",
    "DateTimeReason",
    "DateTimeSyntaxError",
    "DateTimeTextError",
    "DateTimeTextReason",
    "Duration",
    "DurationFormat",
    "EpochInstant",
    "EpochSecondsFormat",
    "Limit",
    "Octets",
    "OffsetDateTime",
    "OffsetTime",
    "Period",
    "PeriodFormat",
    "SpanConstraintError",
    "SpanLimitError",
    "SpanParserError",
    "SpanReason",
    "SpanSyntaxError",
    "SpanTextError",
    "SpanTextReason",
    "TimeFormat",
    "ZReading",
    "ZeroOffset",
    "compare_date_times",
    "compare_times",
]
ALIASES = {
    "Constraint",
    "DateTimeReason",
    "DateTimeTextReason",
    "Limit",
    "Octets",
    "SpanReason",
    "SpanTextReason",
    "ZReading",
    "ZeroOffset",
}
VALUE_MEMBERS: dict[type, list[str]] = {
    Date: ["from_date", "to_date", "year", "month", "day"],
    OffsetTime: [
        "from_time",
        "to_time",
        "text",
        "hour",
        "minute",
        "second",
        "nanosecond",
        "offset_minutes",
        "unknown_offset",
    ],
    OffsetDateTime: [
        "from_datetime",
        "from_epoch_seconds",
        "to_datetime",
        "text",
        "epoch_nanoseconds",
        "year",
        "month",
        "day",
        "hour",
        "minute",
        "second",
        "nanosecond",
        "offset_minutes",
        "unknown_offset",
    ],
    Duration: ["from_timedelta", "to_timedelta", "nanoseconds"],
    Period: ["months"],
    EpochInstant: ["from_datetime", "to_datetime", "nanoseconds", "epoch_seconds", "nanosecond"],
}
CONSTANTS = ["STANDARD", "DEFAULT_READ_REFUSAL", "DEFAULT_WRITE_REFUSAL", "ReadRefusal"]
BOUND_NAMES = ["min", "exclusive_min", "max", "exclusive_max"]
TEXT_READS = ["read_str", "try_read_str", "is_valid"]
VALUE_READS = ["read_value", "try_read_value"]
TEXT_WRITES = ["write_value", "is_writable_value", "write_str", "is_writable_str"]


def _of(suffix: str) -> list[str]:
    """The read, the quiet read, the write and its check of a value: bare, or of the suffix."""
    return [f"read{suffix}", f"try_read{suffix}", f"write{suffix}", f"is_writable{suffix}"]


def _members(options: list[str], *values: str) -> list[str]:
    named = [member for value in values for member in _of(value)]
    every = [*CONSTANTS, "WriteRefusal", *options, *TEXT_READS, *VALUE_READS, *TEXT_WRITES]
    return [*every, *named]


_OFFSET = [*BOUND_NAMES, "fraction_digits", "z_reading"]
_LENGTHS = ["max_length", "min_length"]
FORMAT_MEMBERS: dict[type, list[str]] = {
    DateFormat: _members(BOUND_NAMES, ""),
    TimeFormat: _members(_OFFSET, ""),
    DateTimeFormat: _members(_OFFSET, ""),
    DurationFormat: _members(
        [*_LENGTHS, *BOUND_NAMES, "fraction_digits", "multiple_of"], "", "_int"
    ),
    PeriodFormat: _members([*_LENGTHS, *BOUND_NAMES, "multiple_of"], "", "_int"),
    # A count of seconds is its own type, read by the bare ``read``; the instant is read by name.
    EpochSecondsFormat: _members(
        ["allow_leading_zeros", *_LENGTHS, "max_digits", *BOUND_NAMES], "", "_epoch_instant"
    ),
}
# What each refusal of each format answers, by the name of its method.
READ_REFUSALS: dict[type, list[str]] = {
    DateFormat: ["bound", "syntax"],
    TimeFormat: ["bound", "fraction_digits", "limit", "syntax"],
    DateTimeFormat: ["bound", "fraction_digits", "limit", "syntax"],
    DurationFormat: ["bound", "fraction_digits", "length", "limit", "syntax"],
    PeriodFormat: ["bound", "length", "limit", "syntax"],
    EpochSecondsFormat: ["bound", "length", "max_digits", "syntax"],
}
WRITE_REFUSALS: dict[type, list[str]] = {
    DateFormat: ["bound", "syntax", "unwritable"],
    TimeFormat: ["bound", "fraction_digits", "limit", "syntax"],
    DateTimeFormat: ["bound", "fraction_digits", "limit", "syntax", "unwritable"],
    DurationFormat: ["bound", "fraction_digits", "length", "limit", "syntax", "unwritable"],
    PeriodFormat: ["bound", "length", "limit", "syntax", "unwritable"],
    EpochSecondsFormat: ["bound", "length", "max_digits", "syntax", "unwritable"],
}
FORMATS: list[Any] = list(FORMAT_MEMBERS)


def _public(cls: Any) -> list[str]:
    return sorted(name for name in vars(cls) if not name.startswith("_"))


def test_publishes_these_names() -> None:
    assert sorted(library.__all__) == NAMES
    for name in NAMES:
        assert hasattr(library, name)
    public = sorted(
        name for name in vars(library) if not name.startswith("_") and name not in NAMES
    )
    # The submodules that the package imports are attributes of it, and the rest are no name.
    assert all(inspect.ismodule(getattr(library, name)) for name in public), public


@pytest.mark.parametrize("cls", VALUE_MEMBERS, ids=lambda c: c.__name__)
def test_a_value_publishes_these_members(cls: type) -> None:
    assert _public(cls) == sorted(VALUE_MEMBERS[cls])
    for member in VALUE_MEMBERS[cls]:
        assert inspect.getdoc(getattr(cls, member)), member
    assert inspect.getdoc(cls)


@pytest.mark.parametrize("cls", FORMATS, ids=lambda c: c.__name__)
def test_a_format_publishes_these_members(cls: Any) -> None:
    assert _public(cls) == sorted(FORMAT_MEMBERS[cls])
    # What it has of the classes it is made from is private, and none of it public.
    public = sorted(name for name in dir(cls) if not name.startswith("_"))
    assert public == sorted(FORMAT_MEMBERS[cls])
    for member in FORMAT_MEMBERS[cls]:
        assert inspect.getdoc(getattr(cls, member)), member
    assert inspect.getdoc(cls)
    assert _public(cls.ReadRefusal) == READ_REFUSALS[cls]
    assert _public(cls.WriteRefusal) == WRITE_REFUSALS[cls]
    for protocol in (cls.ReadRefusal, cls.WriteRefusal):
        assert inspect.getdoc(protocol)
        for member in _public(protocol):
            assert inspect.getdoc(getattr(protocol, member)), member
    assert _public(type(cls.DEFAULT_READ_REFUSAL)) == READ_REFUSALS[cls]
    assert _public(type(cls.DEFAULT_WRITE_REFUSAL)) == WRITE_REFUSALS[cls]
    assert repr(cls.DEFAULT_READ_REFUSAL) == f"{cls.__name__}.DEFAULT_READ_REFUSAL"
    assert repr(cls.DEFAULT_WRITE_REFUSAL) == f"{cls.__name__}.DEFAULT_WRITE_REFUSAL"
    assert type(cls.STANDARD) is cls
    assert cls() == cls.STANDARD


def test_the_errors_hold_what_they_say_and_nothing_else() -> None:
    assert inspect.get_annotations(DateTimeSyntaxError) == {
        "reason": library.DateTimeReason,
        "index": int,
    }
    assert inspect.get_annotations(library.DateTimeTextError) == {
        "reason": library.DateTimeTextReason
    }
    assert inspect.get_annotations(library.SpanTextError) == {"reason": library.SpanTextReason}
    # A write of fields that no text holds reads no text, so its error is no refusal of one.
    assert library.DateTimeTextError.__mro__[1] is ValueError
    assert library.SpanTextError.__mro__[1] is ValueError
    errors: tuple[type, ...] = (
        DateTimeSyntaxError,
        DateTimeConstraintError,
        library.DateTimeLimitError,
    )
    for error in errors:
        assert error.__mro__[1] is library.DateTimeParserError
    for error in (SpanSyntaxError, SpanConstraintError, library.SpanLimitError):
        assert error.__mro__[1] is library.SpanParserError
    assert library.DateTimeParserError.__mro__[1] is ValueError
    assert library.SpanParserError.__mro__[1] is ValueError


def test_the_reads_take_the_text_by_place_and_the_range_by_either() -> None:
    for cls in FORMATS:
        for name in FORMAT_MEMBERS[cls]:
            member = getattr(cls.STANDARD, name)
            if not (name.startswith(("read_", "try_read_")) or name == "is_valid"):
                continue
            parameters = inspect.signature(member).parameters
            given = ["text", "value"] if name.endswith("read_value") else ["text"]
            assert list(parameters) == [*given, "pos", "endpos"], (cls, name)
            for each in given:
                assert parameters[each].kind is inspect.Parameter.POSITIONAL_ONLY
            assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
            assert parameters["endpos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
            assert parameters["pos"].default == 0
            assert parameters["endpos"].default == 2**63 - 1
        for name in FORMAT_MEMBERS[cls]:
            if not name.startswith(("write_", "is_writable_")):
                continue
            parameters = inspect.signature(getattr(cls.STANDARD, name)).parameters
            assert {p.kind for p in parameters.values()} == {inspect.Parameter.POSITIONAL_ONLY}
            if not name.endswith("_value"):
                assert len(parameters) == 1, name


def test_write_value_takes_the_fields_that_read_value_hands_in_their_order() -> None:
    fields: dict[Any, list[str]] = {
        DateFormat: ["year", "month", "day"],
        TimeFormat: [
            "hour",
            "minute",
            "second",
            "nanosecond",
            "offset_minutes",
            "unknown_offset",
        ],
        DateTimeFormat: [
            "year",
            "month",
            "day",
            "hour",
            "minute",
            "second",
            "nanosecond",
            "offset_minutes",
            "unknown_offset",
        ],
        DurationFormat: ["nanoseconds"],
        PeriodFormat: ["months"],
        EpochSecondsFormat: ["seconds"],
    }
    for cls, names in fields.items():
        for name in ("write_value", "is_writable_value"):
            assert list(inspect.signature(getattr(cls, name)).parameters) == ["self", *names]
        hinted = get_type_hints(cls.read_value)["value"]
        handed, _ = get_args(hinted)
        assert len(handed) == len(names)
        assert get_type_hints(cls.write_value)["return"] is str
        written = get_type_hints(cls.write_value)
        assert [written[name] for name in names] == handed


def test_the_formats_take_their_options_by_keyword_alone() -> None:
    for cls in FORMATS:
        parameters = inspect.signature(cls).parameters
        assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in parameters.values()), cls
        # Each option is unset where it is None, but the reading of Z, which holds RFC 9557's, and a
        # boolean, which is off.
        unset = {"z_reading": "rfc9557", "allow_leading_zeros": False}
        assert all(p.default is unset.get(name) for name, p in parameters.items()), cls
        assert list(parameters)[-2:] == ["read_refusal", "write_refusal"]
    assert list(inspect.signature(DurationFormat).parameters) == [
        "max_length",
        "min_length",
        "min",
        "exclusive_min",
        "max",
        "exclusive_max",
        "fraction_digits",
        "multiple_of",
        "read_refusal",
        "write_refusal",
    ]
    assert list(inspect.signature(PeriodFormat).parameters) == [
        "max_length",
        "min_length",
        "min",
        "exclusive_min",
        "max",
        "exclusive_max",
        "multiple_of",
        "read_refusal",
        "write_refusal",
    ]
    assert list(inspect.signature(TimeFormat).parameters) == [
        *BOUND_NAMES,
        "fraction_digits",
        "z_reading",
        "read_refusal",
        "write_refusal",
    ]
    assert list(inspect.signature(DateFormat).parameters) == [
        *BOUND_NAMES,
        "read_refusal",
        "write_refusal",
    ]
    assert list(inspect.signature(EpochSecondsFormat).parameters) == [
        "allow_leading_zeros",
        "max_length",
        "min_length",
        "max_digits",
        *BOUND_NAMES,
        "read_refusal",
        "write_refusal",
    ]


def test_a_value_is_made_of_its_fields_in_order() -> None:
    assert list(inspect.signature(Date).parameters) == ["year", "month", "day"]
    assert list(inspect.signature(OffsetTime).parameters) == [
        "hour",
        "minute",
        "second",
        "nanosecond",
        "offset_minutes",
        "unknown_offset",
    ]
    assert list(inspect.signature(OffsetDateTime).parameters) == [
        "year",
        "month",
        "day",
        "hour",
        "minute",
        "second",
        "nanosecond",
        "offset_minutes",
        "unknown_offset",
    ]
    assert list(inspect.signature(Duration).parameters) == ["nanoseconds"]
    assert list(inspect.signature(Period).parameters) == ["months"]
    assert list(inspect.signature(EpochInstant).parameters) == ["nanoseconds"]
    for cls in (OffsetTime, OffsetDateTime):
        parameters = inspect.signature(cls).parameters
        assert parameters["offset_minutes"].kind is inspect.Parameter.KEYWORD_ONLY
        assert parameters["offset_minutes"].default is inspect.Parameter.empty
        assert parameters["unknown_offset"].default is False
        assert parameters["nanosecond"].default == 0


def test_is_named_where_a_caller_imports_it() -> None:
    for name in NAMES:
        value: Any = getattr(library, name)
        if inspect.isclass(value) or inspect.isfunction(value):
            assert value.__module__ == "ltr8.datetime", name
            assert pickle.loads(pickle.dumps(value)) is value
    for cls in FORMATS:
        for constant in ("STANDARD", "DEFAULT_READ_REFUSAL", "DEFAULT_WRITE_REFUSAL"):
            value = getattr(cls, constant)
            assert pickle.loads(pickle.dumps(value)) == value
        assert pickle.loads(pickle.dumps(cls.DEFAULT_READ_REFUSAL)) is cls.DEFAULT_READ_REFUSAL


def _public_classes() -> list[type]:
    """Every class of ``__all__``, and every class nested in one as a public attribute."""
    found: list[type] = []
    waiting = [getattr(library, name) for name in sorted(library.__all__)]
    while waiting:
        member = waiting.pop()
        if not inspect.isclass(member) or member in found:
            continue
        found.append(member)
        waiting += [
            value
            for attribute, value in vars(member).items()
            if not attribute.startswith("_") and inspect.isclass(value)
        ]
    return found


def test_every_public_class_names_the_package_and_is_found_by_its_name() -> None:
    classes = _public_classes()
    nested = {cls.__qualname__ for cls in classes if "." in cls.__qualname__}
    assert nested == {
        f"{cls.__name__}.{protocol}"
        for cls in FORMATS
        for protocol in ("ReadRefusal", "WriteRefusal")
    }
    for cls in classes:
        assert cls.__module__ == "ltr8.datetime", cls.__qualname__
        # The package and the name find the class, so that a pickle by reference and a copy give
        # it back.
        found: object = library
        for part in cls.__qualname__.split("."):
            found = getattr(found, part)
        assert found is cls, cls.__qualname__
        assert pickle.loads(pickle.dumps(cls)) is cls
        assert copy.copy(cls) is cls
        assert copy.deepcopy(cls) is cls
    for cls in FORMATS:
        signature = str(inspect.signature(cls))
        assert "ltr8.datetime._" not in signature, cls.__name__
        assert f"read_refusal: ltr8.datetime.{cls.__name__}.ReadRefusal | None" in signature
        assert f"write_refusal: ltr8.datetime.{cls.__name__}.WriteRefusal | None" in signature
        for protocol in (cls.ReadRefusal, cls.WriteRefusal):
            get_type_hints(protocol)
            for method in _public(protocol):
                assert "return" in get_type_hints(getattr(protocol, method)), method
        # The library's own refusals are of private classes, which no caller names.
        for default in (cls.DEFAULT_READ_REFUSAL, cls.DEFAULT_WRITE_REFUSAL):
            assert type(default) not in classes


def test_every_type_hint_resolves() -> None:
    for name in library.__all__:
        value: Any = getattr(library, name)
        if inspect.isclass(value):
            get_type_hints(value, include_extras=True)
            for member in vars(value).values():
                if isinstance(member, property):
                    assert member.fget is not None
                    get_type_hints(member.fget)
                elif isinstance(member, classmethod | staticmethod):
                    get_type_hints(member.__func__)
                elif inspect.isfunction(member):
                    get_type_hints(member)
        elif name not in ALIASES:
            get_type_hints(value)
    assert get_type_hints(DateTimeSyntaxError)["reason"] == library.DateTimeReason
    assert get_type_hints(DateTimeSyntaxError)["index"] is int
    assert get_type_hints(SpanSyntaxError)["reason"] == library.SpanReason
    assert get_type_hints(SpanSyntaxError)["index"] is int
    assert get_type_hints(DateTimeConstraintError)["constraint"] == library.Constraint
    assert get_type_hints(SpanConstraintError)["constraint"] == library.Constraint
    assert get_type_hints(DateTimeConstraintError)["bound"] == int | None
    assert get_type_hints(SpanConstraintError)["bound"] == int | None
    assert get_type_hints(DateTimeConstraintError)["count"] == int | None
    assert get_type_hints(SpanConstraintError)["count"] == int | None
    for limit_error in (library.DateTimeLimitError, library.SpanLimitError):
        assert get_type_hints(limit_error)["limit"] == library.Limit
        assert get_type_hints(limit_error)["bound"] is int
        assert get_type_hints(limit_error)["index"] is int
    for cls in FORMATS:
        value, name = NAMED[cls]
        assert get_type_hints(getattr(cls, f"read{name}"))["return"] is value
        assert get_type_hints(getattr(cls, f"read{name}"))["text"] == str | library.Octets
        assert get_type_hints(getattr(cls, f"try_read{name}"))["return"] == value | None
        assert get_type_hints(getattr(cls, f"write{name}"))[_written[cls]] is value
        assert get_type_hints(getattr(cls, f"write{name}"))["return"] is str
        assert get_type_hints(cls.read_str)["return"] is str
        assert get_type_hints(cls.try_read_str)["return"] == str | None
        assert get_type_hints(cls.write_str)["text"] is str
        assert get_type_hints(cls.is_valid)["return"] is bool
        # The tie between a protocol and the format: each method answers an exception, and is
        # handed the format that refused.
        for protocol in (cls.ReadRefusal, cls.WriteRefusal):
            for member in _public(protocol):
                hints = get_type_hints(getattr(protocol, member))
                assert hints["return"] is Exception, (cls, member)
                assert hints["fmt"] is cls, (cls, member)
        hints = get_type_hints(cls.__init__)
        assert hints["read_refusal"] == cls.ReadRefusal | None
        assert hints["write_refusal"] == cls.WriteRefusal | None
    spans: tuple[Any, ...] = (DurationFormat, PeriodFormat, EpochSecondsFormat)
    for span in spans:
        # A span's count is read by name, and a count of seconds, its own type, by the bare read.
        suffix = "" if span is EpochSecondsFormat else "_int"
        assert get_type_hints(getattr(span, f"read{suffix}"))["return"] is int
        assert get_type_hints(getattr(span, f"try_read{suffix}"))["return"] == int | None
        assert get_type_hints(getattr(span, f"write{suffix}"))["return"] is str
        assert get_type_hints(span.__init__)["max_length"] == int | None
        assert get_type_hints(span.max_length.fget)["return"] is int
    assert get_type_hints(Date.to_date)["return"].__name__ == "date"
    assert get_type_hints(OffsetDateTime.epoch_nanoseconds)["return"] is int


_written: dict[type, str] = {
    DateFormat: "date",
    TimeFormat: "time",
    DateTimeFormat: "date_time",
    DurationFormat: "duration",
    PeriodFormat: "period",
    EpochSecondsFormat: "instant",
}


def test_names_the_values_a_caller_may_meet() -> None:
    assert get_args(library.DateTimeReason) == (
        "DIGIT",
        "SEPARATOR",
        "OFFSET",
        "END",
        "TRAILING",
        "MONTH",
        "DAY",
        "HOUR",
        "MINUTE",
        "SECOND",
        "LEAP_SECOND",
        "OFFSET_HOUR",
        "OFFSET_MINUTE",
    )
    assert get_args(library.SpanReason) == (
        "DIGIT",
        "DESIGNATOR",
        "COMPONENT",
        "ORDER",
        "END",
        "TRAILING",
        "EMPTY",
    )
    assert get_args(library.Limit) == ("FRACTION_LENGTH", "MAGNITUDE", "MONTHS_RANGE")
    assert get_args(library.DateTimeTextReason) == ("YEAR", "FRACTION")
    assert get_args(library.SpanTextReason) == ("MAGNITUDE", "MONTHS_RANGE")
    assert get_args(library.Constraint) == (
        "MIN_LENGTH",
        "MAX_LENGTH",
        "FRACTION_DIGITS",
        "MIN",
        "EXCLUSIVE_MIN",
        "MAX",
        "EXCLUSIVE_MAX",
        "MULTIPLE_OF",
    )


def test_the_values_are_the_librarys_own_and_hold_no_host_type() -> None:
    for cls in (Date, OffsetTime, OffsetDateTime, Duration, Period, EpochInstant):
        assert cls.__bases__ == (object,)
        assert cls.__slots__


def test_is_published_in_a_namespace_package() -> None:
    # Another distribution publishes its own module under ltr8, which a regular package would
    # shadow.
    assert getattr(ltr8, "__file__", None) is None
    assert ltr8.__spec__ is not None
    assert ltr8.__spec__.submodule_search_locations is not None


def test_no_module_postpones_its_annotations() -> None:
    # A hint that is a name is looked for in the package, which does not hold it.
    for path in pathlib.Path(library.__file__).parent.glob("*.py"):
        assert "from __future__ import annotations" not in path.read_text(encoding="utf-8"), path


def test_the_package_holds_these_private_modules_and_no_other() -> None:
    names = sorted(path.name for path in pathlib.Path(library.__file__).parent.iterdir())
    assert [name for name in names if name != "__pycache__"] == [
        "__init__.py",
        "_calendar.py",
        "_errors.py",
        "_formats.py",
        "_options.py",
        "_scan.py",
        "_values.py",
        "py.typed",
    ]
