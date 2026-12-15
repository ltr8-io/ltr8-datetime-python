"""The options of a parser: what makes none, what makes two parsers one, and what each admits."""

import copy
import enum
import pickle
from typing import Any

import pytest

from ltr8.datetime import (
    Date,
    DateParser,
    DateTimeConstraintError,
    Duration,
    DurationParser,
    OffsetDateTime,
    OffsetDateTimeParser,
    OffsetTime,
    OffsetTimeParser,
    Period,
    PeriodParser,
    SpanConstraintError,
)

D = Date(2026, 6, 15)
T = OffsetTime(12, 0, 0, offset_minutes=0)
S = OffsetDateTime(2026, 6, 15, 12, 0, 0, offset_minutes=0)
H = Duration(3600 * 10**9)
Y = Period(12)
BOUNDED = [
    (DateParser, D, Date(2026, 1, 1), Date(2026, 12, 31)),
    (
        OffsetTimeParser,
        T,
        OffsetTime(6, 0, 0, offset_minutes=0),
        OffsetTime(18, 0, 0, offset_minutes=0),
    ),
    (
        OffsetDateTimeParser,
        S,
        OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0),
        OffsetDateTime(2026, 12, 31, 0, 0, 0, offset_minutes=0),
    ),
    (DurationParser, H, Duration(1), Duration(10**13)),
    (PeriodParser, Y, Period(1), Period(100)),
]
IDS = [c[0].__name__ for c in BOUNDED]


@pytest.mark.parametrize(("parser", "value", "low", "high"), BOUNDED, ids=IDS)
def test_the_bounds_admit_what_they_name(parser: Any, value: Any, low: Any, high: Any) -> None:
    assert parser(min=value).violation(value) is None
    assert parser(min=high).violation(value) == "MIN"
    assert parser(exclusive_min=value).violation(value) == "EXCLUSIVE_MIN"
    assert parser(exclusive_min=low).violation(value) is None
    assert parser(max=value).violation(value) is None
    assert parser(max=low).violation(value) == "MAX"
    assert parser(exclusive_max=value).violation(value) == "EXCLUSIVE_MAX"
    assert parser(exclusive_max=high).violation(value) is None
    assert parser(min=value, max=value).violation(value) is None
    assert parser(min=low, max=high).violation(value) is None


@pytest.mark.parametrize(("parser", "value", "low", "high"), BOUNDED, ids=IDS)
def test_options_that_make_no_parser(parser: Any, value: Any, low: Any, high: Any) -> None:
    for options in (
        {"min": low, "exclusive_min": low},
        {"max": high, "exclusive_max": high},
        {"min": high, "max": low},
        {"min": high, "exclusive_max": low},
        {"exclusive_min": high, "max": low},
        {"exclusive_min": high, "exclusive_max": low},
        {"min": value, "exclusive_max": value},
        {"exclusive_min": value, "max": value},
        {"exclusive_min": value, "exclusive_max": value},
    ):
        with pytest.raises(ValueError):  # noqa: PT011 -- each says which
            parser(**options)
    # At the same value, both inclusive, there is one value that is admitted.
    assert parser(min=value, max=value).min == value
    for bad in (1, "2026-01-01", object(), 1.5, True):
        for name in ("min", "exclusive_min", "max", "exclusive_max"):
            with pytest.raises(TypeError):
                parser(**{name: bad})
    with pytest.raises(TypeError):
        parser(unknown=1)
    with pytest.raises(TypeError):
        parser(value)


def test_a_bound_of_another_value_is_refused() -> None:
    with pytest.raises(TypeError):
        DateParser(min=S)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        DurationParser(max=Y)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        PeriodParser(min=H)  # type: ignore[arg-type]


def test_a_time_bound_is_the_time_of_day_at_utc_and_a_date_time_bound_is_the_instant() -> None:
    late = OffsetTime(23, 30, 0, offset_minutes=-60)  # 00:30 UTC
    assert OffsetTimeParser(min=OffsetTime(0, 0, 0, offset_minutes=0)).violation(late) is None
    assert OffsetTimeParser(max=OffsetTime(0, 29, 59, offset_minutes=0)).violation(late) == "MAX"
    assert OffsetTimeParser(min=T).violation(OffsetTime(12, 59, 59, offset_minutes=60)) == "MIN"
    assert OffsetTimeParser(min=T).violation(OffsetTime(13, 0, 0, offset_minutes=60)) is None
    one = OffsetDateTime(2026, 1, 1, 1, 0, 0, offset_minutes=60)
    assert (
        OffsetDateTimeParser(min=S.__class__(2026, 1, 1, 0, 0, 0, offset_minutes=0)).violation(one)
        is None
    )
    assert (
        OffsetDateTimeParser(
            exclusive_min=OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0)
        ).violation(one)
        == "EXCLUSIVE_MIN"
    )
    # The unknown offset is the offset 0 for the order.
    unknown = OffsetTime(12, 0, 0, offset_minutes=0, unknown_offset=True)
    assert OffsetTimeParser(min=T, max=T).violation(unknown) is None


def test_a_bound_is_judged_after_the_text_is_read_and_a_text_is_read_before_it_is_judged() -> None:
    parser = DateParser(min=Date(2026, 1, 1))
    assert parser.parse("2026-01-01") == Date(2026, 1, 1)
    with pytest.raises(DateTimeConstraintError, match="before min") as raised:
        parser.parse("2025-12-31")
    assert raised.value.constraint == "MIN"
    assert parser.try_parse("2025-12-31") is None
    assert parser.is_valid("2025-12-31") is False
    assert parser.try_parse("2026-02-30") is None
    assert parser.is_valid("2026-01-01") is True


def test_fraction_digits_is_a_whole_number_of_places_of_a_second() -> None:
    for parser, text, tail in (
        (OffsetTimeParser, "01:02:03", "Z"),
        (OffsetDateTimeParser, "2026-01-01T01:02:03", "Z"),
        (DurationParser, "PT3", "S"),
    ):
        for digits in range(10):
            narrow = parser(fraction_digits=digits)
            assert narrow.fraction_digits == digits
            assert narrow.parse(f"{text}{tail}") is not None
            assert narrow.parse(f"{text}.{'0' * 9}{tail}") is not None
            if digits < 9:
                with pytest.raises((DateTimeConstraintError, SpanConstraintError)) as raised:
                    narrow.parse(f"{text}.{'0' * digits}1{tail}")
                assert getattr(raised.value, "constraint") == "FRACTION_DIGITS"  # noqa: B009
            assert narrow.parse(
                f"{text}.{'0' * (digits - 1)}1{tail}" if digits else f"{text}{tail}"
            )
            # Nine digits with zeros past the places is read, since the value has none there.
            assert narrow.parse(f"{text}.{'1' * digits}{'0' * (9 - digits)}{tail}") is not None
        for refused in (-1, 10, 100):
            with pytest.raises(ValueError, match="fraction_digits"):
                parser(fraction_digits=refused)
        with pytest.raises(TypeError):
            parser(fraction_digits=1.0)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            parser(fraction_digits=True)


def test_multiple_of_is_a_whole_multiple_of_a_value_above_zero() -> None:
    step = DurationParser(multiple_of=Duration(5 * 60 * 10**9))
    assert step.violation(Duration(0)) is None
    assert step.violation(Duration(-10 * 60 * 10**9)) is None
    assert step.violation(Duration(60 * 10**9)) == "MULTIPLE_OF"
    assert step.is_valid("PT15M") is True
    assert step.is_valid("PT16M") is False
    months = PeriodParser(multiple_of=Period(3))
    assert months.violation(Period(-9)) is None
    assert months.violation(Period(4)) == "MULTIPLE_OF"
    for bad in (Duration(0), Duration(-1)):
        with pytest.raises(ValueError, match="multiple_of"):
            DurationParser(multiple_of=bad)
    for bad_period in (Period(0), Period(-1)):
        with pytest.raises(ValueError, match="multiple_of"):
            PeriodParser(multiple_of=bad_period)


def test_the_judgement_names_the_first_option_broken_in_the_order_of_the_contract() -> None:
    parser = DurationParser(
        fraction_digits=0,
        min=Duration(10**10),
        multiple_of=Duration(10**10),
    )
    assert parser.violation(Duration(1)) == "FRACTION_DIGITS"
    assert parser.violation(Duration(10**9)) == "MIN"
    assert parser.violation(Duration(10**10 + 10**9)) == "MULTIPLE_OF"
    both = DurationParser(max=Duration(5), multiple_of=Duration(3))
    assert both.violation(Duration(7)) == "MAX"
    assert both.violation(Duration(4)) == "MULTIPLE_OF"


def test_a_value_of_another_kind_is_not_judged() -> None:
    for parser, bad in (
        (DateParser(), S),
        (OffsetTimeParser(), D),
        (OffsetDateTimeParser(), T),
        (DurationParser(), Y),
        (PeriodParser(), H),
    ):
        with pytest.raises(TypeError):
            parser.violation(bad)  # type: ignore[arg-type]


# Parsers made of the same options, once resolved, are equal, and equal parsers answer alike.


def test_an_option_at_its_default_is_the_same_as_unset() -> None:
    assert DurationParser() == DurationParser(max_length=64)
    assert DurationParser() == DurationParser(min_length=0)
    assert DurationParser() == DurationParser(fraction_digits=9)
    assert DurationParser() == DurationParser(min=None, max=None, multiple_of=None)
    assert PeriodParser() == PeriodParser(max_length=64, min_length=0)
    assert OffsetTimeParser() == OffsetTimeParser(fraction_digits=9)
    assert OffsetDateTimeParser() == OffsetDateTimeParser(fraction_digits=9)
    assert DateParser() == DateParser(min=None, exclusive_max=None)
    for parser in (
        DurationParser,
        PeriodParser,
        OffsetTimeParser,
        OffsetDateTimeParser,
        DateParser,
    ):
        assert hash(parser()) == hash(parser(**_defaults(parser)))
        assert repr(parser(**_defaults(parser))) == f"{parser.__name__}()"


def _defaults(parser: type) -> dict[str, Any]:
    if parser in (DurationParser, PeriodParser):
        return {"max_length": 64, "min_length": 0} | (
            {"fraction_digits": 9} if parser is DurationParser else {}
        )
    if parser is DateParser:
        return {}
    return {"fraction_digits": 9}


def test_parsers_of_different_options_are_different_and_no_other_type_is_equal() -> None:
    assert DurationParser(max_length=65) != DurationParser()
    assert DurationParser(min_length=1) != DurationParser()
    assert DurationParser(fraction_digits=8) != DurationParser()
    assert DurationParser(min=Duration(1)) != DurationParser(exclusive_min=Duration(1))
    assert DurationParser(min=Duration(1)) == DurationParser(min=Duration(1))
    assert hash(DurationParser(min=Duration(1))) == hash(DurationParser(min=Duration(1)))
    assert DurationParser(multiple_of=Duration(2)) != DurationParser()
    assert PeriodParser() != DurationParser()
    assert OffsetTimeParser() != OffsetDateTimeParser()
    assert DateParser() != 1
    assert DateParser() != None  # noqa: E711
    assert len({DateParser(), DateParser(), DateParser(min=D)}) == 2


def test_equal_parsers_answer_alike() -> None:
    one, other = DurationParser(max_length=64, fraction_digits=9), DurationParser()
    assert one == other
    for text in ("PT1S", "PT" + "0" * 70 + "S", "x", "", "PT1.5S", "P1Y"):
        assert one.try_parse(text) == other.try_parse(text)


def test_the_properties_answer_the_options_as_resolved() -> None:
    parser = DurationParser(min_length=3, max_length=100, fraction_digits=2, min=Duration(1))
    assert (parser.min_length, parser.max_length, parser.fraction_digits) == (3, 100, 2)
    assert parser.min == Duration(1)
    assert parser.max is parser.exclusive_min is parser.exclusive_max is parser.multiple_of is None
    assert DurationParser().max_length == 64
    assert DurationParser().min_length == 0
    assert DurationParser().fraction_digits == 9
    assert OffsetTimeParser().fraction_digits == 9
    assert PeriodParser(max_length=12).max_length == 12


def test_a_repr_shows_only_what_was_given_beyond_the_defaults() -> None:
    assert repr(DurationParser()) == "DurationParser()"
    assert repr(DurationParser(max_length=100, min=Duration(1))) == (
        "DurationParser(max_length=100, min=Duration(1))"
    )
    assert repr(OffsetTimeParser(fraction_digits=3)) == "OffsetTimeParser(fraction_digits=3)"
    assert repr(PeriodParser(multiple_of=Period(3))) == "PeriodParser(multiple_of=Period(3))"


@pytest.mark.parametrize(("parser", "value", "low", "high"), BOUNDED, ids=IDS)
def test_a_parser_is_immutable_final_and_pickles_whole(
    parser: Any, value: Any, low: Any, high: Any
) -> None:
    made = parser(min=low, max=high)
    for other in (copy.copy(made), copy.deepcopy(made), pickle.loads(pickle.dumps(made))):
        assert other == made
        assert hash(other) == hash(made)
        assert type(other) is parser
    with pytest.raises(AttributeError):
        made.min = value
    with pytest.raises(AttributeError):
        made.extra = 1
    with pytest.raises(AttributeError):
        del made.min
    assert not hasattr(made, "__dict__")
    with pytest.raises(TypeError):
        type("Sub", (parser,), {})


def test_options_that_make_no_parser_of_a_length() -> None:
    for parser in (DurationParser, PeriodParser):
        for options in (
            {"min_length": -1},
            {"max_length": 0},
            {"max_length": -1},
            {"max_length": 513},
            {"min_length": 65},
            {"min_length": 5, "max_length": 4},
        ):
            with pytest.raises(ValueError, match="length"):
                parser(**options)  # type: ignore[arg-type]
        for bad in (1.0, "1", True):
            with pytest.raises(TypeError):
                parser(max_length=bad)  # type: ignore[arg-type]
            with pytest.raises(TypeError):
                parser(min_length=bad)  # type: ignore[arg-type]
        assert parser(min_length=64).min_length == 64
        assert parser(max_length=512, min_length=512).min_length == 512


@pytest.mark.parametrize("parser", [DurationParser, PeriodParser])
def test_each_option_is_kept_by_the_repr_and_the_pickle(parser: Any) -> None:
    for options in (
        {"min_length": 3},
        {"max_length": 70},
        {"min_length": 3, "max_length": 70},
        {"multiple_of": (parser is DurationParser and Duration(5)) or Period(5)},
        {"min": Duration(1) if parser is DurationParser else Period(1)},
    ):
        made = parser(**options)
        assert pickle.loads(pickle.dumps(made)) == made
        assert repr(made).startswith(parser.__name__ + "(")
        for name in options:
            assert f"{name}=" in repr(made)
        assert (
            eval(repr(made), {parser.__name__: parser, "Duration": Duration, "Period": Period})
            == made
        )
    assert pickle.loads(pickle.dumps(DurationParser(fraction_digits=2))).fraction_digits == 2
    assert repr(DurationParser(fraction_digits=2)) == "DurationParser(fraction_digits=2)"
    assert pickle.loads(pickle.dumps(OffsetTimeParser(fraction_digits=0))).fraction_digits == 0
    assert pickle.loads(pickle.dumps(OffsetDateTimeParser(fraction_digits=0))).fraction_digits == 0


class _Count(enum.IntEnum):
    ZERO = 0
    THREE = 3
    HUNDRED = 100


class _Loud(int):
    __slots__ = ()

    def __repr__(self) -> str:
        return "LOUD"

    __str__ = __repr__

    def __eq__(self, other: object) -> bool:
        raise AssertionError("__eq__")

    __hash__ = int.__hash__

    def __lt__(self, other: object) -> bool:
        raise AssertionError("__lt__")

    def __gt__(self, other: object) -> bool:
        raise AssertionError("__gt__")


def test_an_option_that_is_an_int_subclass_is_held_as_the_plain_int() -> None:
    for three, hundred, zero in (
        (_Count.THREE, _Count.HUNDRED, _Count.ZERO),
        (_Loud(3), _Loud(100), _Loud(0)),
    ):
        for parser in (DurationParser, PeriodParser):
            made = parser(min_length=three, max_length=hundred)
            plain = parser(min_length=3, max_length=100)
            assert made == plain
            assert hash(made) == hash(plain)
            assert repr(made) == repr(plain) == f"{parser.__name__}(max_length=100, min_length=3)"
            assert type(made.min_length) is int
            assert type(made.max_length) is int
            data = pickle.dumps(made)
            assert data == pickle.dumps(plain)
            assert b"LOUD" not in data
            assert b"_Count" not in data
            assert pickle.loads(data) == plain
            assert parser(min_length=zero) == parser()
        for fraction in (DurationParser, OffsetTimeParser, OffsetDateTimeParser):
            made_fraction = fraction(fraction_digits=three)
            assert type(made_fraction.fraction_digits) is int
            assert repr(made_fraction) == f"{fraction.__name__}(fraction_digits=3)"
            assert pickle.dumps(made_fraction) == pickle.dumps(fraction(fraction_digits=3))


def test_a_step_of_one_unit_admits_every_value_and_is_no_step() -> None:
    assert DurationParser(multiple_of=Duration(1)) == DurationParser()
    assert hash(DurationParser(multiple_of=Duration(1))) == hash(DurationParser())
    assert DurationParser(multiple_of=Duration(2)) != DurationParser()
    assert PeriodParser(multiple_of=Period(1)) == PeriodParser()
    assert hash(PeriodParser(multiple_of=Period(1))) == hash(PeriodParser())
    for one, none in (
        (DurationParser(multiple_of=Duration(1)), DurationParser()),
        (PeriodParser(multiple_of=Period(1)), PeriodParser()),
    ):
        assert one.multiple_of is None
        assert repr(one) == repr(none)
        assert pickle.dumps(one) == pickle.dumps(none)
    assert PeriodParser(multiple_of=Period(2)) != PeriodParser()
    # A bound is held as written.
    assert DurationParser(min=Duration(5)) != DurationParser(exclusive_min=Duration(4))
    assert pickle.loads(pickle.dumps(PeriodParser(multiple_of=Period(1)))) == PeriodParser()
