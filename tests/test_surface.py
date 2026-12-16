"""The public surface: the names, the members and their signatures, hints, and docstrings."""

import inspect
import pathlib
from typing import Any, Self, get_args, get_type_hints

import pytest

import ltr8
import ltr8.datetime as library
from ltr8.datetime import (
    Date,
    DateParser,
    DateTimeConstraintError,
    DateTimeSyntaxError,
    Duration,
    DurationParser,
    OffsetDateTime,
    OffsetDateTimeParser,
    OffsetTime,
    OffsetTimeParser,
    Period,
    PeriodParser,
    SpanConstraintError,
    SpanSyntaxError,
)

NAMES = [
    "Constraint",
    "Date",
    "DateParser",
    "DateTimeConstraintError",
    "DateTimeLimitError",
    "DateTimeParserError",
    "DateTimeReason",
    "DateTimeSyntaxError",
    "Duration",
    "DurationParser",
    "Limit",
    "OffsetDateTime",
    "OffsetDateTimeParser",
    "OffsetTime",
    "OffsetTimeParser",
    "Period",
    "PeriodParser",
    "SpanConstraintError",
    "SpanLimitError",
    "SpanParserError",
    "SpanReason",
    "SpanSyntaxError",
    "ZReading",
    "ZeroOffset",
    "compare_date_times",
    "compare_times",
]
ALIASES = {"Constraint", "DateTimeReason", "Limit", "SpanReason", "ZReading", "ZeroOffset"}
READS = ("parse", "try_parse", "is_valid")
MEMBERS: dict[type, list[str]] = {
    Date: [*READS, "from_date", "to_date", "year", "month", "day"],
    OffsetTime: [
        *READS,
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
        *READS,
        "from_datetime",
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
    Duration: [*READS, "from_timedelta", "to_timedelta", "nanoseconds"],
    Period: [*READS, "months"],
    DateParser: [*READS, "violation", "min", "exclusive_min", "max", "exclusive_max"],
    OffsetTimeParser: [
        *READS,
        "violation",
        "min",
        "exclusive_min",
        "max",
        "exclusive_max",
        "fraction_digits",
        "z_reading",
    ],
    OffsetDateTimeParser: [
        *READS,
        "violation",
        "min",
        "exclusive_min",
        "max",
        "exclusive_max",
        "fraction_digits",
        "z_reading",
    ],
    DurationParser: [
        *READS,
        "violation",
        "min_length",
        "max_length",
        "min",
        "exclusive_min",
        "max",
        "exclusive_max",
        "fraction_digits",
        "multiple_of",
    ],
    PeriodParser: [
        *READS,
        "violation",
        "min_length",
        "max_length",
        "min",
        "exclusive_min",
        "max",
        "exclusive_max",
        "multiple_of",
    ],
}

PARSERS: list[Any] = list(MEMBERS)[5:]


def _public(cls: type) -> list[str]:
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


@pytest.mark.parametrize("cls", MEMBERS, ids=lambda c: c.__name__)
def test_publishes_these_members(cls: type) -> None:
    assert _public(cls) == sorted(MEMBERS[cls])
    for member in MEMBERS[cls]:
        assert inspect.getdoc(getattr(cls, member)), member
    assert inspect.getdoc(cls)


def test_the_reads_take_the_text_by_place_and_the_range_by_either() -> None:
    for cls in (Date, OffsetTime, OffsetDateTime, Duration, Period):
        for name in READS:
            signature = inspect.signature(getattr(cls, name))
            assert list(signature.parameters) == ["text", "pos", "endpos"], (cls, name)
            assert signature.parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
            assert signature.parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
            assert signature.parameters["pos"].default == 0
    for cls in PARSERS:
        for name in READS:
            assert list(inspect.signature(getattr(cls, name)).parameters) == [
                "self",
                "text",
                "pos",
                "endpos",
            ]
        assert list(inspect.signature(cls.violation).parameters) == ["self", "value"]


def test_the_parsers_take_their_options_by_keyword_alone() -> None:
    for cls in PARSERS:
        parameters = inspect.signature(cls).parameters
        assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in parameters.values()), cls
        # Each option is unset where it is None, but the reading of Z, which holds RFC 9557's.
        assert all(
            p.default == ("rfc9557" if name == "z_reading" else None)
            for name, p in parameters.items()
        ), cls
    assert list(inspect.signature(DurationParser).parameters) == [
        "max_length",
        "min_length",
        "min",
        "exclusive_min",
        "max",
        "exclusive_max",
        "fraction_digits",
        "multiple_of",
    ]
    assert list(inspect.signature(PeriodParser).parameters) == [
        "max_length",
        "min_length",
        "min",
        "exclusive_min",
        "max",
        "exclusive_max",
        "multiple_of",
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
    for limit_error in (library.DateTimeLimitError, library.SpanLimitError):
        assert get_type_hints(limit_error)["limit"] == library.Limit
        assert get_type_hints(limit_error)["bound"] is int
        assert get_type_hints(limit_error)["index"] is int
    assert get_type_hints(Date.parse)["return"] is Self
    assert get_type_hints(Duration.try_parse)["return"] == Self | None
    assert get_type_hints(DurationParser.violation)["return"] == library.Constraint | None
    assert get_type_hints(DurationParser.__init__)["max_length"] == int | None
    assert get_type_hints(Date.to_date)["return"].__name__ == "date"
    assert get_type_hints(OffsetDateTime.epoch_nanoseconds)["return"] is int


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
    for cls in (Date, OffsetTime, OffsetDateTime, Duration, Period):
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
        "_parsers.py",
        "_scan.py",
        "_values.py",
        "py.typed",
    ]
