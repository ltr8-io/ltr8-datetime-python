"""What a refusal holds: its reason and index, a message of numbers alone, and no text."""

import contextlib
import copy
import gc
import pickle
import sys
import traceback
from collections.abc import Callable
from typing import Any, get_args

import pytest

import ltr8.datetime as library
from ltr8.datetime import (
    Date,
    DateFormat,
    DateTimeConstraintError,
    DateTimeFormat,
    DateTimeLimitError,
    DateTimeParserError,
    DateTimeSyntaxError,
    Duration,
    DurationFormat,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodFormat,
    SpanConstraintError,
    SpanLimitError,
    SpanParserError,
    SpanSyntaxError,
    TimeFormat,
)
from tests.formats import read_of

SECRET = "SECRETx"


def _duration(text: str, pos: int = 0) -> Duration:
    value: Duration = read_of(DurationFormat(max_length=512), text, pos)
    return value


# A reader of each family, a text that holds the secret where it can, the reason and the index, and
# the message. A text that has no room for the secret is shorter, and the message still holds none.
DATE_TIME: dict[str, tuple[Callable[[str], Any], str, int, str]] = {
    "DIGIT": (
        DateFormat.STANDARD.read,
        "2026-0x-01",
        6,
        "the character at index 6 is not a digit, and the form has one there",
    ),
    "SEPARATOR": (
        DateFormat.STANDARD.read,
        "2026-01x01",
        7,
        "the character at index 7 is not the separator that the form has there",
    ),
    "OFFSET": (
        TimeFormat.STANDARD.read,
        "01:02:03x",
        8,
        "the character at index 8 is neither '.', 'Z', 'z', '+' nor '-'",
    ),
    "END": (
        DateFormat.STANDARD.read,
        "2026-01-",
        8,
        "the text ends at index 8, and the form goes on",
    ),
    "TRAILING": (
        DateFormat.STANDARD.read,
        "2026-01-011",
        10,
        "the character at index 10 follows the end of the form",
    ),
    "MONTH": (
        DateFormat.STANDARD.read,
        "2026-13-01",
        5,
        "the month at index 5 is not 01 to 12",
    ),
    "DAY": (
        DateFormat.STANDARD.read,
        "2026-02-30",
        8,
        "the day at index 8 is not 01 to the length of the month",
    ),
    "HOUR": (
        TimeFormat.STANDARD.read,
        "24:00:00Z",
        0,
        "the hour at index 0 is past 23",
    ),
    "MINUTE": (
        TimeFormat.STANDARD.read,
        "00:60:00Z",
        3,
        "the minute at index 3 is past 59",
    ),
    "SECOND": (
        TimeFormat.STANDARD.read,
        "00:00:61Z",
        6,
        "the second at index 6 is past 60",
    ),
    "LEAP_SECOND": (
        DateTimeFormat.STANDARD.read,
        "2026-12-31T23:59:60Z",
        17,
        "the second at index 17 is 60, a leap second, which the library refuses",
    ),
    "OFFSET_HOUR": (
        TimeFormat.STANDARD.read,
        "00:00:00+24:00",
        9,
        "the offset hour at index 9 is past 23",
    ),
    "OFFSET_MINUTE": (
        TimeFormat.STANDARD.read,
        "00:00:00+00:60",
        12,
        "the offset minute at index 12 is past 59",
    ),
}
SPAN: dict[str, tuple[Callable[[str], Any], str, int, str]] = {
    "DIGIT": (
        _duration,
        "PT1.S",
        4,
        "the character at index 4 is not a digit, and the form has one there",
    ),
    "DESIGNATOR": (
        _duration,
        "P1.D",
        2,
        "the character at index 2 is neither the P nor a designator that the form has",
    ),
    "COMPONENT": (
        _duration,
        "P1Y1Y",
        2,
        "the designator at index 2 is of a component that the format does not hold",
    ),
    "ORDER": (
        _duration,
        "PT1M1H",
        5,
        "the designator at index 5 is out of order or repeated",
    ),
    "END": (_duration, "P1DT", 4, "the text ends at index 4, and the form goes on"),
    "TRAILING": (
        _duration,
        "PT1S1H",
        4,
        "the character at index 4 follows the end of the form",
    ),
    "EMPTY": (_duration, "P", 1, "the text ends at index 1, and holds no component"),
}
# A read of each limit, a text, the limit's figure, the index and the message.
LIMITS: dict[tuple[str, str], tuple[Callable[[str], Any], str, int, int, str]] = {
    ("DT", "FRACTION_LENGTH"): (
        TimeFormat.STANDARD.read,
        "01:02:03.0123456789Z",
        9,
        18,
        "the fraction has ten digits or more, and the tenth is at index 18",
    ),
    ("SP", "FRACTION_LENGTH"): (
        _duration,
        "PT0.0123456789S",
        9,
        13,
        "the fraction has ten digits or more, and the tenth is at index 13",
    ),
    ("SP", "MAGNITUDE"): (
        _duration,
        "PT9223372036854775808S",
        2**63 - 1,
        2,
        "the component that begins at index 2 takes the duration past 2^63 - 1 nanoseconds",
    ),
    ("SP", "MONTHS_RANGE"): (
        PeriodFormat.STANDARD.read,
        "P2147483648M",
        2**31 - 1,
        1,
        "the component that begins at index 1 takes the period past 32 bits of months",
    ),
    ("SP", "MONTHS_RANGE-"): (
        PeriodFormat.STANDARD.read,
        "-P2147483649M",
        -(2**31),
        2,
        "the component that begins at index 2 takes the period past 32 bits of months",
    ),
}
ALL_SYNTAX_AND_CONSTRAINT: tuple[type, ...] = (
    DateTimeSyntaxError,
    SpanSyntaxError,
    DateTimeConstraintError,
    SpanConstraintError,
)
LIMIT_IDS = [f"{family}-{limit}" for family, limit in LIMITS]
ALL = {**{("DT", k): v for k, v in DATE_TIME.items()}, **{("SP", k): v for k, v in SPAN.items()}}
IDS = [f"{family}-{reason}" for family, reason in ALL]


def _refusal(read: Callable[[str], Any], text: str) -> Any:
    try:
        read(text)
    except (
        DateTimeSyntaxError,
        SpanSyntaxError,
        DateTimeLimitError,
        SpanLimitError,
    ) as error:
        return error
    raise AssertionError(f"{text!r} was read")


def test_every_reason_has_a_sample() -> None:
    assert list(DATE_TIME) == list(get_args(library.DateTimeReason))
    assert list(SPAN) == list(get_args(library.SpanReason))
    assert len(DATE_TIME) == 13
    assert len(SPAN) == 7
    assert "FRACTION_LENGTH" not in get_args(library.DateTimeReason)
    assert not {"FRACTION_LENGTH", "MAGNITUDE", "MONTHS_RANGE"} & set(get_args(library.SpanReason))
    assert get_args(library.Limit) == ("FRACTION_LENGTH", "MAGNITUDE", "MONTHS_RANGE")


@pytest.mark.parametrize("key", LIMITS, ids=LIMIT_IDS)
def test_a_limit_is_its_own_kind_with_its_figure_and_its_index(key: tuple[str, str]) -> None:
    read, text, bound, index, message = LIMITS[key]
    name = key[1].rstrip("-")
    error = _refusal(read, text)
    kind = DateTimeLimitError if key[0] == "DT" else SpanLimitError
    base = DateTimeParserError if key[0] == "DT" else SpanParserError
    assert type(error) is kind
    assert isinstance(error, base)
    assert not isinstance(error, ALL_SYNTAX_AND_CONSTRAINT)
    assert (error.limit, error.bound, error.index) == (name, bound, index)
    assert type(error.bound) is int
    assert str(error) == message
    assert error.args == (message, name, bound, index)
    assert vars(error) == {"limit": name, "bound": bound, "index": index}
    assert error.__context__ is None
    assert error.__cause__ is None
    holder = text[:2] + SECRET + text[2:]
    for place in (str(error), repr(error), "".join(traceback.format_exception_only(error))):
        assert SECRET not in place
    assert SECRET not in str(_refusal(read, holder))
    # A range that starts past 0, with characters beyond ASCII before it, moves the index alone.
    with pytest.raises(kind) as raised:
        read("\U0001f600\U000000e9" + text, 2)  # type: ignore[call-arg]
    assert (raised.value.limit, raised.value.bound, raised.value.index) == (name, bound, index + 2)
    for other in (
        *(pickle.loads(pickle.dumps(error, protocol)) for protocol in range(5)),
        copy.copy(error),
        copy.deepcopy(error),
    ):
        assert type(other) is kind
        assert (other.limit, other.bound, other.index, other.args) == (
            error.limit,
            error.bound,
            error.index,
            error.args,
        )


@pytest.mark.parametrize("key", ALL, ids=IDS)
def test_the_reason_the_index_and_the_message_are_these(key: tuple[str, str]) -> None:
    read, text, index, message = ALL[key]
    error = _refusal(read, text)
    assert (error.reason, error.index) == (key[1], index)
    assert type(error.index) is int
    assert str(error) == message
    assert type(error) is (DateTimeSyntaxError if key[0] == "DT" else SpanSyntaxError)
    # A range that starts past 0, with a character beyond ASCII before it, moves the index alone.
    shifted = "\U0001f600\U000000e9" + text
    with pytest.raises((DateTimeSyntaxError, SpanSyntaxError)) as raised:
        read(shifted, 2)  # type: ignore[call-arg]
    moved: Any = raised.value
    assert (moved.reason, moved.index) == (key[1], index + 2)
    assert str(moved) == message.replace(f"index {index}", f"index {index + 2}")


@pytest.mark.parametrize("key", ALL, ids=IDS)
def test_no_attribute_holds_the_text_and_the_context_and_cause_are_empty(
    key: tuple[str, str],
) -> None:
    read, text, index, message = ALL[key]
    holder = text[:2] + SECRET + text[2:]
    error = _refusal(read, text)
    assert error.__context__ is None
    assert error.__cause__ is None
    assert error.args == (message, key[1], index)
    assert vars(error) == {"reason": key[1], "index": index}
    for place in (str(error), repr(error), "".join(traceback.format_exception_only(error))):
        assert SECRET not in place
        assert text not in place or len(text) < 4
    # A text that holds the secret, refused at the same place, keeps it from the message.
    other = _refusal(read, holder)
    assert SECRET not in str(other) + repr(other)
    assert other.__context__ is None


def test_a_refusal_holds_nothing_whichever_way_the_text_is_given() -> None:
    class Loud(str):
        __slots__ = ()

        def __repr__(self) -> str:
            return "LOUD"

        def __str__(self) -> str:
            return "LOUD"

    for read, text, _, message in ALL.values():
        error = _refusal(read, Loud(text))
        assert str(error) == message
        assert "LOUD" not in repr(error.args)


def test_a_refusal_for_length_or_for_a_character_beyond_ascii_holds_no_character_of_the_text() -> (
    None
):
    # Each path that refuses, over a text of characters of every width and a lone surrogate: the
    # message, the arguments, every attribute and the repr hold the numbers and names, no character.
    wide = "\u00e9\u20ac\U0001f600\ud800" * 20
    reads: list[Callable[[], Any]] = [
        lambda: DurationFormat.STANDARD.read(wide),
        lambda: PeriodFormat.STANDARD.read(wide),
        lambda: DurationFormat.STANDARD.read("PT" + wide[:3]),
        lambda: PeriodFormat.STANDARD.read("P1" + wide[:2]),
        lambda: read_of(DurationFormat(max_length=3), "PT" + wide),
        lambda: read_of(PeriodFormat(min_length=500), "P1M" + wide[:4]),
        lambda: read_of(DurationFormat(max_length=512), wide * 8),
        lambda: DateFormat.STANDARD.read("2026-01-0" + wide[:3]),
        lambda: TimeFormat.STANDARD.read(wide),
        lambda: DateTimeFormat.STANDARD.read("2026-01-01T" + wide[:6]),
        lambda: read_of(DateFormat(), "\U0001f600"),
    ]
    for read in reads:
        with pytest.raises(ValueError) as raised:  # noqa: PT011
            read()
        error = raised.value
        assert error.__context__ is None
        assert error.__cause__ is None
        held = [str(error), repr(error), repr(error.args), repr(vars(error))]
        held += ["".join(traceback.format_exception_only(error))]
        for place in held:
            assert place.isascii(), place
            assert all(character not in place for character in "\u00e9\u20ac\U0001f600\ud800")
        for value in vars(error).values():
            assert isinstance(value, str | int)
            assert str(value).isascii()


@pytest.mark.parametrize("key", ALL, ids=IDS)
def test_pickles_and_copies_whole(key: tuple[str, str]) -> None:
    read, text, _, _ = ALL[key]
    error = _refusal(read, text)
    for other in (
        *(pickle.loads(pickle.dumps(error, protocol)) for protocol in range(5)),
        copy.copy(error),
        copy.deepcopy(error),
    ):
        assert type(other) is type(error)
        assert (other.reason, other.index, str(other), other.args) == (
            error.reason,
            error.index,
            str(error),
            error.args,
        )


CONSTRAINTS: dict[str, tuple[Any, Callable[[Any], Any], str, str]] = {
    "MIN_LENGTH": (
        DurationFormat(min_length=20),
        lambda p: read_of(p, "PT1S"),
        "SPAN",
        "the text is of fewer code points than min_length 20",
    ),
    "MAX_LENGTH": (
        DurationFormat(max_length=2),
        lambda p: read_of(p, "PT1S"),
        "SPAN",
        "the text is of more code points than max_length 2",
    ),
    "FRACTION_DIGITS": (
        DurationFormat(fraction_digits=1),
        lambda p: read_of(p, "PT0.01S"),
        "SPAN",
        "the value has a fraction of more digits than fraction_digits",
    ),
    "MIN": (
        DateFormat(min=Date(2026, 1, 1)),
        lambda p: read_of(p, "2025-12-31"),
        "DT",
        "the value is before min",
    ),
    "EXCLUSIVE_MIN": (
        DateFormat(exclusive_min=Date(2026, 1, 1)),
        lambda p: read_of(p, "2026-01-01"),
        "DT",
        "the value is not after exclusive_min",
    ),
    "MAX": (
        TimeFormat(max=OffsetTime(1, 0, 0, offset_minutes=0)),
        lambda p: read_of(p, "01:00:01Z"),
        "DT",
        "the value is after max",
    ),
    "EXCLUSIVE_MAX": (
        DateTimeFormat(exclusive_max=OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0)),
        lambda p: read_of(p, "2026-01-01T00:00:00Z"),
        "DT",
        "the value is not before exclusive_max",
    ),
    "MULTIPLE_OF": (
        PeriodFormat(multiple_of=Period(12)),
        lambda p: read_of(p, "P13M"),
        "SPAN",
        "the value is not a multiple of multiple_of",
    ),
}


def test_every_constraint_has_a_case() -> None:
    assert list(CONSTRAINTS) == list(get_args(library.Constraint))


@pytest.mark.parametrize("constraint", CONSTRAINTS)
def test_a_constraint_is_named_and_the_message_is_as_stated(constraint: str) -> None:
    fmt, read, family, message = CONSTRAINTS[constraint]
    kind = SpanConstraintError if family == "SPAN" else DateTimeConstraintError
    with pytest.raises(kind) as raised:
        read(fmt)
    error = raised.value
    assert type(error) is kind
    assert error.constraint == constraint
    assert str(error) == message
    # The bound is the option's figure where it is a whole number, and None where it is a value.
    bound = {"MIN_LENGTH": 20, "MAX_LENGTH": 2, "FRACTION_DIGITS": 1}.get(constraint)
    # The count is of the text's code points, beside the bound, and of a length alone.
    count = 4 if constraint in ("MIN_LENGTH", "MAX_LENGTH") else None
    assert (error.bound, error.count) == (bound, count)
    assert error.args == (message, constraint, bound, count)
    assert vars(error) == {"constraint": constraint, "bound": bound, "count": count}
    assert error.__context__ is None
    assert error.__cause__ is None
    assert isinstance(error, SpanParserError if family == "SPAN" else DateTimeParserError)
    assert isinstance(error, ValueError)
    other = pickle.loads(pickle.dumps(error))
    assert (type(other), other.constraint, str(other)) == (kind, constraint, message)
    assert copy.deepcopy(error).args == error.args


def test_the_default_maximum_is_the_one_a_text_is_held_to_where_none_is_set() -> None:
    with pytest.raises(SpanConstraintError, match=r"^the text is of more code points than max"):
        DurationFormat.STANDARD.read("PT" + "1" * 63 + "S")
    assert str(DurationFormat.STANDARD.read("PT" + "0" * 61 + "S")) == "PT0S"
    with pytest.raises(SpanConstraintError, match=r"max_length 64$"):
        PeriodFormat.STANDARD.read("P" + "0" * 64 + "M")


def test_the_error_types() -> None:
    assert DateTimeSyntaxError.__mro__[1:3] == (DateTimeParserError, ValueError)
    assert DateTimeConstraintError.__mro__[1:3] == (DateTimeParserError, ValueError)
    assert DateTimeLimitError.__mro__[1:3] == (DateTimeParserError, ValueError)
    assert SpanLimitError.__mro__[1:3] == (SpanParserError, ValueError)
    assert SpanSyntaxError.__mro__[1:3] == (SpanParserError, ValueError)
    assert SpanConstraintError.__mro__[1:3] == (SpanParserError, ValueError)
    assert DateTimeParserError.__mro__[1] is ValueError
    assert SpanParserError.__mro__[1] is ValueError
    assert not issubclass(SpanParserError, DateTimeParserError)


def test_says_the_same_where_the_digits_of_an_int_are_limited() -> None:
    before = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)
    try:
        for read, text, _, message in ALL.values():
            assert str(_refusal(read, text)) == message
        assert DurationFormat.STANDARD.read("PT" + "0" * 50 + "S") == Duration(0)
        assert read_of(DurationFormat(max_length=512), "PT0." + "0" * 8 + "1S").nanoseconds == 1
        with pytest.raises(SpanConstraintError, match=r"max_length 2$"):
            read_of(DurationFormat(max_length=2), "PT1S")
        assert (
            DateTimeFormat.STANDARD.try_read("2026-01-01T00:00:00." + "1" * 100_000 + "Z") is None
        )
    finally:
        sys.set_int_max_str_digits(before)


def test_a_refusal_leaves_no_cycle_for_the_collector() -> None:
    gc.collect()
    gc.disable()
    try:
        for _ in range(100):
            reads: list[tuple[Callable[[str], Any], str]] = [
                *((read, text) for read, text, _, _ in ALL.values()),
                *((read, text) for read, text, _, _, _ in LIMITS.values()),
            ]
            for read, text in reads:
                try:
                    read(text)
                except (
                    DateTimeSyntaxError,
                    SpanSyntaxError,
                    DateTimeLimitError,
                    SpanLimitError,
                ) as error:
                    del error
            with contextlib.suppress(SpanConstraintError):
                read_of(DurationFormat(max_length=1), "PT1S")
        assert gc.collect() == 0
    finally:
        gc.enable()


def test_a_date_time_is_refused_for_its_form_before_its_fraction_before_its_fields() -> None:
    def _reason(text: str) -> tuple[str, int]:
        with pytest.raises((DateTimeSyntaxError, DateTimeLimitError)) as raised:
            DateTimeFormat.STANDARD.read(text)
        error: Any = raised.value
        return (error.limit if isinstance(error, DateTimeLimitError) else error.reason), error.index

    # The month is wrong, and the form is wrong after it: the form first.
    assert _reason("2026-13-01x") == ("SEPARATOR", 10)
    assert _reason("2026-13-01T00:00:00") == ("END", 19)
    # The fraction is too long, and the hour is wrong: the fraction first.
    assert _reason("2026-01-01T25:00:00.0123456789Z") == ("FRACTION_LENGTH", 29)
    # Each field from the left.
    assert _reason("2026-13-32T25:61:61+24:60") == ("MONTH", 5)
    assert _reason("2026-12-32T25:61:61+24:60") == ("DAY", 8)
    assert _reason("2026-12-31T25:61:61+24:60") == ("HOUR", 11)
    assert _reason("2026-12-31T23:61:61+24:60") == ("MINUTE", 14)
    assert _reason("2026-12-31T23:59:61+24:60") == ("SECOND", 17)
    assert _reason("2026-12-31T23:59:60+24:60") == ("LEAP_SECOND", 17)
    assert _reason("2026-12-31T23:59:59+24:60") == ("OFFSET_HOUR", 20)
    assert _reason("2026-12-31T23:59:59+23:60") == ("OFFSET_MINUTE", 23)


def test_a_duration_is_judged_for_its_form_then_its_fraction_then_its_magnitude() -> None:
    def _reason(text: str) -> tuple[str, int]:
        with pytest.raises((SpanSyntaxError, SpanLimitError)) as raised:
            read_of(DurationFormat(max_length=512), text)
        error: Any = raised.value
        return (error.limit if isinstance(error, SpanLimitError) else error.reason), error.index

    big = "9" * 30
    assert _reason(f"PT{big}S1") == ("TRAILING", 33)
    assert _reason(f"PT{big}.0123456789S") == ("FRACTION_LENGTH", 42)
    assert _reason(f"PT{big}S") == ("MAGNITUDE", 2)
    assert _reason(f"P{big}DT{big}S") == ("MAGNITUDE", 1)
    assert _reason("PT9223372036854775807S") == ("MAGNITUDE", 2)
    assert _reason("PT2562047H47M16.854775808S")[0] == "MAGNITUDE"
    assert read_of(DurationFormat(), "PT9223372036.854775807S").nanoseconds == 2**63 - 1


def test_a_length_refusal_counts_code_points_of_a_read_and_of_a_write() -> None:
    astral = "\U0001f600"
    short = DurationFormat(max_length=3)
    least = PeriodFormat(min_length=6)
    cases: list[tuple[Callable[[], object], str, int, int]] = [
        # A read of a str, of its octets, and of a range: an astral character is one code point.
        (lambda: short.read("P" + astral * 2 + "T"), "MAX_LENGTH", 3, 4),
        (lambda: short.read(("P" + astral * 3).encode()), "MAX_LENGTH", 3, 4),
        (lambda: least.read("x" + astral + "P1Dy", 1, 5), "MIN_LENGTH", 6, 4),
        # A write: of the text as given, and of a value, the code points it would have written.
        (lambda: short.write_str(("P" + astral) * 3), "MAX_LENGTH", 3, 6),
        (lambda: short.write(Duration(1_000_000_000)), "MAX_LENGTH", 3, 4),
        (lambda: least.write(Period(1)), "MIN_LENGTH", 6, 3),
    ]
    for call, constraint, bound, count in cases:
        with pytest.raises(SpanConstraintError) as caught:
            call()
        error = caught.value
        assert (error.constraint, error.bound, error.count) == (constraint, bound, count)
        assert error.args[1:] == (constraint, bound, count)


class _Handed(Exception):
    """A caller's refusal's exception, which holds what its method was handed."""

    def __init__(self, *handed: object) -> None:
        super().__init__(*handed)
        self.handed = handed


class _Handing:
    """A refusal of the caller's, read or write, that answers all it is handed."""

    def syntax(self, *handed: object) -> Exception:
        return _Handed(*handed)

    length = bound = fraction_digits = limit = unwritable = max_digits = syntax


def _bounds_of(call: Callable[[Any], object], fmt: Any, refusal: str) -> tuple[Any, ...]:
    """The constraint and the bound of the library's error, then the last that the caller's
    refusal of the same format is handed: the bound."""
    with pytest.raises((DateTimeConstraintError, SpanConstraintError)) as raised:
        call(fmt)
    error: Any = raised.value
    assert error.count is None
    assert error.args[1:] == (error.constraint, error.bound, None)
    caller = type(fmt)(**({**fmt._given(), refusal: _Handing()}))
    with pytest.raises(_Handed) as handed:
        call(caller)
    return error.constraint, error.bound, handed.value.handed[-1]


def test_a_constraint_s_bound_is_the_option_s_figure_or_none_where_it_is_a_value() -> None:
    epoch = library.EpochSecondsFormat
    noon = OffsetTime(12, 0, 0, offset_minutes=0)
    new_year = OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0)
    a_value = object()
    # Each: the format, the call, its side, the constraint, the library's bound, and what the
    # caller's refusal is handed as its last, ``a_value`` where that is a value of the library's.
    cases: list[tuple[Any, Callable[[Any], object], str, str, Any, Any]] = [
        # fraction_digits: the option's count, never the digits the text has.
        (
            TimeFormat(fraction_digits=1),
            lambda f: f.read("00:00:00.123Z"),
            "r",
            "FRACTION_DIGITS",
            1,
            1,
        ),
        (
            TimeFormat(fraction_digits=0),
            lambda f: f.write_str("00:00:00.5Z"),
            "w",
            "FRACTION_DIGITS",
            0,
            0,
        ),
        (
            DateTimeFormat(fraction_digits=2),
            lambda f: f.write(OffsetDateTime(2026, 1, 1, 0, 0, 0, 1, offset_minutes=0)),
            "w",
            "FRACTION_DIGITS",
            2,
            2,
        ),
        (
            DurationFormat(fraction_digits=3),
            lambda f: f.read("PT0.0001S"),
            "r",
            "FRACTION_DIGITS",
            3,
            3,
        ),
        (DurationFormat(fraction_digits=0), lambda f: f.write_int(1), "w", "FRACTION_DIGITS", 0, 0),
        # A count of seconds: None from the library; the caller's refusal is handed the option's
        # figure, the exclusive one itself, or the default's.
        (epoch(min=50), lambda f: f.read("7"), "r", "MIN", None, 50),
        (epoch(exclusive_min=50), lambda f: f.read("50"), "r", "EXCLUSIVE_MIN", None, 50),
        (epoch(max=50), lambda f: f.write(51), "w", "MAX", None, 50),
        (epoch(exclusive_max=50), lambda f: f.write_str("99"), "w", "EXCLUSIVE_MAX", None, 50),
        (epoch.STANDARD, lambda f: f.read("-62167219201"), "r", "MIN", None, -62167219200),
        (epoch.STANDARD, lambda f: f.write(253402300800), "w", "MAX", None, 253402300799),
        # A bound held in the value's own type: None from the library, the value to the caller's.
        (
            DateFormat(min=Date(2026, 1, 1)),
            lambda f: f.read("2025-12-31"),
            "r",
            "MIN",
            None,
            a_value,
        ),
        (TimeFormat(max=noon), lambda f: f.write_str("13:00:00Z"), "w", "MAX", None, a_value),
        (
            DateTimeFormat(exclusive_max=new_year),
            lambda f: f.write(new_year),
            "w",
            "EXCLUSIVE_MAX",
            None,
            a_value,
        ),
        (
            DurationFormat(multiple_of=Duration(2)),
            lambda f: f.read_int("PT0.000000001S"),
            "r",
            "MULTIPLE_OF",
            None,
            a_value,
        ),
        (
            PeriodFormat(exclusive_min=Period(0)),
            lambda f: f.write(Period(0)),
            "w",
            "EXCLUSIVE_MIN",
            None,
            a_value,
        ),
    ]
    for fmt, call, side, constraint, figure, given in cases:
        refusal = "read_refusal" if side == "r" else "write_refusal"
        name, bound, handed = _bounds_of(call, fmt, refusal)
        assert (name, bound) == (constraint, figure)
        assert type(bound) is (type(None) if figure is None else int)
        if given is a_value:
            assert isinstance(handed, (Date, OffsetTime, OffsetDateTime, Duration, Period))
        else:
            assert (type(handed), handed) == (int, given)


def _leaks(error: BaseException, secret: str) -> list[str]:
    """Each place of the error, and of every error chained to it, that holds the secret."""
    found = []
    seen: list[BaseException] = []
    chained: BaseException | None = error
    while chained is not None and all(chained is not other for other in seen):
        seen.append(chained)
        places = {
            "str": str(chained),
            "repr": repr(chained),
            "args": repr(chained.args),
            "attributes": repr(getattr(chained, "__dict__", {})),
            "notes": repr(getattr(chained, "__notes__", [])),
            "the traceback's text": "".join(traceback.format_exception_only(chained)),
            # Protocol 0 writes an int's digits and a str's characters as they are.
            "pickle": pickle.dumps(chained, protocol=0).decode("latin-1"),
        }
        found += [
            f"{place} of {type(chained).__name__}"
            for place, held in places.items()
            if secret in held
        ]
        chained = chained.__cause__ or chained.__context__
    return found


class Planted(ValueError):
    """An error of the test's own, made to leak, which pickles as the library's do."""


def test_the_check_of_a_leak_finds_one_planted_in_each_place() -> None:
    secret = "SECRETx"
    in_message = Planted(f"the text {secret} is refused")
    in_args = Planted("refused", secret)
    in_attribute = Planted("refused")
    in_attribute.text = secret  # type: ignore[attr-defined]
    in_notes = Planted("refused")
    in_notes.add_note(secret)
    in_cause = Planted("refused")
    in_cause.__cause__ = UnicodeDecodeError("utf-8", secret.encode(), 0, 1, "invalid")
    in_context = Planted("refused")
    in_context.__context__ = KeyError(secret)
    digits = Planted("refused", 1_234_567_891)
    for planted in (in_message, in_args, in_attribute, in_notes, in_cause, in_context):
        assert _leaks(planted, secret), planted
    assert _leaks(digits, "1234567891")
    assert not _leaks(Planted("refused", "MONTH", 5), secret)


def test_no_refusal_holds_any_kind_of_text_a_caller_gives() -> None:
    class Loud(str):
        __slots__ = ()

    refused: list[tuple[Any, str]] = [
        (DateFormat.STANDARD, "2026-01-0SECRETx"),
        (TimeFormat.STANDARD, "12:00:0SECRETx"),
        (DateTimeFormat.STANDARD, "2026-01-01T12:00:0SECRETx"),
        (DurationFormat.STANDARD, "PTSECRETx"),
        (DurationFormat(max_length=3), "PT1SECRETx"),
        (PeriodFormat.STANDARD, "PSECRETx"),
        (PeriodFormat(min_length=50), "P1SECRETx"),
        (library.EpochSecondsFormat.STANDARD, "1SECRETx"),
        (library.EpochSecondsFormat(max_length=3), "SECRETx9"),
    ]
    checked = 0
    for fmt, text in refused:
        octets = text.encode()
        wider = f"{SECRET}{text}{SECRET}"
        holders: list[tuple[Any, ...]] = [
            (text,),
            (Loud(text),),
            (octets,),
            (bytearray(octets),),
            (memoryview(octets),),
            (wider, len(SECRET), len(SECRET) + len(text)),
            (wider.encode(), len(SECRET), len(SECRET) + len(text)),
        ]
        for given in holders:
            with pytest.raises(ValueError) as raised:  # noqa: PT011
                fmt.read(*given)
            assert _leaks(raised.value, SECRET) == [], (fmt, given)
            checked += 1
        with pytest.raises(ValueError) as raised:  # noqa: PT011
            fmt.write_str(text)
        assert _leaks(raised.value, SECRET) == [], (fmt, text)
        checked += 1
    # A value refused by a write, whose digits would be in the text it would have written.
    writes: list[tuple[Callable[[], object], str]] = [
        (lambda: DurationFormat(max_length=3).write(Duration(4_444_444_444_444)), "4444"),
        (lambda: PeriodFormat.STANDARD.write_int(2**40), "1099511627776"),
        (lambda: PeriodFormat(max=Period(5)).write(Period(987_654)), "987654"),
        (
            lambda: DateTimeFormat.STANDARD.write_value(12_345, 1, 1, 0, 0, 0, 0, 0, False),
            "12345",
        ),
        (
            lambda: TimeFormat(fraction_digits=0).write(
                OffsetTime(12, 0, 0, 777_777_777, offset_minutes=0)
            ),
            "777777777",
        ),
        (lambda: library.EpochSecondsFormat(max=5).write(1_234_567_891), "1234567891"),
        (lambda: library.EpochSecondsFormat(max_digits=3).write(1_234_567_891), "1234567891"),
        (
            lambda: library.EpochSecondsFormat.STANDARD.write_epoch_instant(
                library.EpochInstant(1_234_567_891 * 10**9 + 1)
            ),
            "1234567891",
        ),
    ]
    for write, secret in writes:
        with pytest.raises(ValueError) as raised:  # noqa: PT011
            write()
        assert _leaks(raised.value, secret) == [], secret
        checked += 1
    assert checked == 9 * 8 + 8
