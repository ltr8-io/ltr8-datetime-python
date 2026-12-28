"""The options of a format: what makes none, what makes two formats one, and what each admits."""

import copy
import enum
import pickle
from typing import Any

import pytest

from ltr8.datetime import (
    Date,
    DateFormat,
    DateTimeConstraintError,
    DateTimeFormat,
    Duration,
    DurationFormat,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodFormat,
    SpanConstraintError,
    TimeFormat,
)
from tests.formats import read_of, try_read_of, violation

D = Date(2026, 6, 15)
T = OffsetTime(12, 0, 0, offset_minutes=0)
S = OffsetDateTime(2026, 6, 15, 12, 0, 0, offset_minutes=0)
H = Duration(3600 * 10**9)
Y = Period(12)
BOUNDED = [
    (DateFormat, D, Date(2026, 1, 1), Date(2026, 12, 31)),
    (
        TimeFormat,
        T,
        OffsetTime(6, 0, 0, offset_minutes=0),
        OffsetTime(18, 0, 0, offset_minutes=0),
    ),
    (
        DateTimeFormat,
        S,
        OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0),
        OffsetDateTime(2026, 12, 31, 0, 0, 0, offset_minutes=0),
    ),
    (DurationFormat, H, Duration(1), Duration(10**13)),
    (PeriodFormat, Y, Period(1), Period(100)),
]
IDS = [c[0].__name__ for c in BOUNDED]


@pytest.mark.parametrize(("kind", "value", "low", "high"), BOUNDED, ids=IDS)
def test_the_bounds_admit_what_they_name(kind: Any, value: Any, low: Any, high: Any) -> None:
    assert violation(kind(min=value), value) is None
    assert violation(kind(min=high), value) == "MIN"
    assert violation(kind(exclusive_min=value), value) == "EXCLUSIVE_MIN"
    assert violation(kind(exclusive_min=low), value) is None
    assert violation(kind(max=value), value) is None
    assert violation(kind(max=low), value) == "MAX"
    assert violation(kind(exclusive_max=value), value) == "EXCLUSIVE_MAX"
    assert violation(kind(exclusive_max=high), value) is None
    assert violation(kind(min=value, max=value), value) is None
    assert violation(kind(min=low, max=high), value) is None


@pytest.mark.parametrize(("kind", "value", "low", "high"), BOUNDED, ids=IDS)
def test_options_that_make_no_format(kind: Any, value: Any, low: Any, high: Any) -> None:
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
            kind(**options)
    # At the same value, both inclusive, there is one value that is admitted.
    assert kind(min=value, max=value).min == value
    for bad in (1, "2026-01-01", object(), 1.5, True):
        for name in ("min", "exclusive_min", "max", "exclusive_max"):
            with pytest.raises(TypeError):
                kind(**{name: bad})
    with pytest.raises(TypeError):
        kind(unknown=1)
    with pytest.raises(TypeError):
        kind(value)


def test_a_bound_of_another_value_is_refused() -> None:
    with pytest.raises(TypeError):
        DateFormat(min=S)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        DurationFormat(max=Y)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        PeriodFormat(min=H)  # type: ignore[arg-type]


def test_a_time_bound_is_the_time_of_day_at_utc_and_a_date_time_bound_is_the_instant() -> None:
    late = OffsetTime(23, 30, 0, offset_minutes=-60)  # 00:30 UTC
    assert violation(TimeFormat(min=OffsetTime(0, 0, 0, offset_minutes=0)), late) is None
    assert violation(TimeFormat(max=OffsetTime(0, 29, 59, offset_minutes=0)), late) == "MAX"
    assert violation(TimeFormat(min=T), OffsetTime(12, 59, 59, offset_minutes=60)) == "MIN"
    assert violation(TimeFormat(min=T), OffsetTime(13, 0, 0, offset_minutes=60)) is None
    one = OffsetDateTime(2026, 1, 1, 1, 0, 0, offset_minutes=60)
    assert (
        violation(DateTimeFormat(min=S.__class__(2026, 1, 1, 0, 0, 0, offset_minutes=0)), one)
        is None
    )
    assert (
        violation(
            DateTimeFormat(exclusive_min=OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0)), one
        )
        == "EXCLUSIVE_MIN"
    )
    # The unknown offset is the offset 0 for the order.
    unknown = OffsetTime(12, 0, 0, offset_minutes=0, unknown_offset=True)
    assert violation(TimeFormat(min=T, max=T), unknown) is None


def test_a_bound_is_judged_after_the_text_is_read_and_a_text_is_read_before_it_is_judged() -> None:
    kind = DateFormat(min=Date(2026, 1, 1))
    assert read_of(kind, "2026-01-01") == Date(2026, 1, 1)
    with pytest.raises(DateTimeConstraintError, match="before min") as raised:
        read_of(kind, "2025-12-31")
    assert raised.value.constraint == "MIN"
    assert try_read_of(kind, "2025-12-31") is None
    assert kind.is_valid("2025-12-31") is False
    assert try_read_of(kind, "2026-02-30") is None
    assert kind.is_valid("2026-01-01") is True


def test_fraction_digits_is_a_whole_number_of_places_of_a_second() -> None:
    for kind, text, tail in (
        (TimeFormat, "01:02:03", "Z"),
        (DateTimeFormat, "2026-01-01T01:02:03", "Z"),
        (DurationFormat, "PT3", "S"),
    ):
        for digits in range(10):
            narrow = kind(fraction_digits=digits)
            assert narrow.fraction_digits == digits
            assert read_of(narrow, f"{text}{tail}") is not None
            assert read_of(narrow, f"{text}.{'0' * 9}{tail}") is not None
            if digits < 9:
                with pytest.raises((DateTimeConstraintError, SpanConstraintError)) as raised:
                    read_of(narrow, f"{text}.{'0' * digits}1{tail}")
                assert getattr(raised.value, "constraint") == "FRACTION_DIGITS"  # noqa: B009
            assert read_of(
                narrow, f"{text}.{'0' * (digits - 1)}1{tail}" if digits else f"{text}{tail}"
            )
            # Nine digits with zeros past the places is read, since the value has none there.
            assert read_of(narrow, f"{text}.{'1' * digits}{'0' * (9 - digits)}{tail}") is not None
        for refused in (-1, 10, 100):
            with pytest.raises(ValueError, match="fraction_digits"):
                kind(fraction_digits=refused)
        with pytest.raises(TypeError):
            kind(fraction_digits=1.0)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            kind(fraction_digits=True)


def test_multiple_of_is_a_whole_multiple_of_a_value_above_zero() -> None:
    step = DurationFormat(multiple_of=Duration(5 * 60 * 10**9))
    assert violation(step, Duration(0)) is None
    assert violation(step, Duration(-10 * 60 * 10**9)) is None
    assert violation(step, Duration(60 * 10**9)) == "MULTIPLE_OF"
    assert step.is_valid("PT15M") is True
    assert step.is_valid("PT16M") is False
    months = PeriodFormat(multiple_of=Period(3))
    assert violation(months, Period(-9)) is None
    assert violation(months, Period(4)) == "MULTIPLE_OF"
    for bad in (Duration(0), Duration(-1)):
        with pytest.raises(ValueError, match="multiple_of"):
            DurationFormat(multiple_of=bad)
    for bad_period in (Period(0), Period(-1)):
        with pytest.raises(ValueError, match="multiple_of"):
            PeriodFormat(multiple_of=bad_period)


def test_the_judgement_names_the_first_option_broken_in_the_order_of_the_contract() -> None:
    kind = DurationFormat(
        fraction_digits=0,
        min=Duration(10**10),
        multiple_of=Duration(10**10),
    )
    assert violation(kind, Duration(1)) == "FRACTION_DIGITS"
    assert violation(kind, Duration(10**9)) == "MIN"
    assert violation(kind, Duration(10**10 + 10**9)) == "MULTIPLE_OF"
    both = DurationFormat(max=Duration(5), multiple_of=Duration(3))
    assert violation(both, Duration(7)) == "MAX"
    assert violation(both, Duration(4)) == "MULTIPLE_OF"


def test_a_value_of_another_kind_is_not_judged() -> None:
    for kind, bad in (
        (DateFormat(), S),
        (TimeFormat(), D),
        (DateTimeFormat(), T),
        (DurationFormat(), Y),
        (PeriodFormat(), H),
    ):
        with pytest.raises(TypeError):
            violation(kind, bad)


# Formats made of the same options, once resolved, are equal, and equal formats answer alike.


def test_an_option_at_its_default_is_the_same_as_unset() -> None:
    assert DurationFormat() == DurationFormat(max_length=64)
    assert DurationFormat() == DurationFormat(min_length=0)
    assert DurationFormat() == DurationFormat(fraction_digits=9)
    assert DurationFormat() == DurationFormat(min=None, max=None, multiple_of=None)
    assert PeriodFormat() == PeriodFormat(max_length=64, min_length=0)
    assert TimeFormat() == TimeFormat(fraction_digits=9)
    assert DateTimeFormat() == DateTimeFormat(fraction_digits=9)
    assert DateFormat() == DateFormat(min=None, exclusive_max=None)
    for kind in (
        DurationFormat,
        PeriodFormat,
        TimeFormat,
        DateTimeFormat,
        DateFormat,
    ):
        assert hash(kind()) == hash(kind(**_defaults(kind)))
        assert repr(kind(**_defaults(kind))) == f"{kind.__name__}()"


def _defaults(kind: type) -> dict[str, Any]:
    if kind in (DurationFormat, PeriodFormat):
        return {"max_length": 64, "min_length": 0} | (
            {"fraction_digits": 9} if kind is DurationFormat else {}
        )
    if kind is DateFormat:
        return {}
    return {"fraction_digits": 9}


def test_formats_of_different_options_are_different_and_no_other_type_is_equal() -> None:
    assert DurationFormat(max_length=65) != DurationFormat()
    assert DurationFormat(min_length=1) != DurationFormat()
    assert DurationFormat(fraction_digits=8) != DurationFormat()
    assert DurationFormat(min=Duration(1)) != DurationFormat(exclusive_min=Duration(1))
    assert DurationFormat(min=Duration(1)) == DurationFormat(min=Duration(1))
    assert hash(DurationFormat(min=Duration(1))) == hash(DurationFormat(min=Duration(1)))
    assert DurationFormat(multiple_of=Duration(2)) != DurationFormat()
    assert PeriodFormat() != DurationFormat()
    assert TimeFormat() != DateTimeFormat()
    assert DateFormat() != 1
    assert DateFormat() != None  # noqa: E711
    assert len({DateFormat(), DateFormat(), DateFormat(min=D)}) == 2


def test_equal_formats_answer_alike() -> None:
    one, other = DurationFormat(max_length=64, fraction_digits=9), DurationFormat()
    assert one == other
    for text in ("PT1S", "PT" + "0" * 70 + "S", "x", "", "PT1.5S", "P1Y"):
        assert try_read_of(one, text) == try_read_of(other, text)


def test_the_properties_answer_the_options_as_resolved() -> None:
    kind = DurationFormat(min_length=3, max_length=100, fraction_digits=2, min=Duration(1))
    assert (kind.min_length, kind.max_length, kind.fraction_digits) == (3, 100, 2)
    assert kind.min == Duration(1)
    assert kind.max is kind.exclusive_min is kind.exclusive_max is kind.multiple_of is None
    assert DurationFormat().max_length == 64
    assert DurationFormat().min_length == 0
    assert DurationFormat().fraction_digits == 9
    assert TimeFormat().fraction_digits == 9
    assert PeriodFormat(max_length=12).max_length == 12


def test_a_repr_shows_only_what_was_given_beyond_the_defaults() -> None:
    assert repr(DurationFormat()) == "DurationFormat()"
    assert repr(DurationFormat(max_length=100, min=Duration(1))) == (
        "DurationFormat(max_length=100, min=Duration(1))"
    )
    assert repr(TimeFormat(fraction_digits=3)) == "TimeFormat(fraction_digits=3)"
    assert repr(PeriodFormat(multiple_of=Period(3))) == "PeriodFormat(multiple_of=Period(3))"


@pytest.mark.parametrize(("kind", "value", "low", "high"), BOUNDED, ids=IDS)
def test_a_format_is_immutable_final_and_pickles_whole(
    kind: Any, value: Any, low: Any, high: Any
) -> None:
    made = kind(min=low, max=high)
    for other in (copy.copy(made), copy.deepcopy(made), pickle.loads(pickle.dumps(made))):
        assert other == made
        assert hash(other) == hash(made)
        assert type(other) is kind
    with pytest.raises(AttributeError):
        made.min = value
    with pytest.raises(AttributeError):
        made.extra = 1
    with pytest.raises(AttributeError):
        del made.min
    assert not hasattr(made, "__dict__")
    with pytest.raises(TypeError):
        type("Sub", (kind,), {})


def test_options_that_make_no_format_of_a_length() -> None:
    for kind in (DurationFormat, PeriodFormat):
        for options in (
            {"min_length": -1},
            {"max_length": 0},
            {"max_length": -1},
            {"max_length": 513},
            {"min_length": 65},
            {"min_length": 5, "max_length": 4},
        ):
            with pytest.raises(ValueError, match="length"):
                kind(**options)  # type: ignore[arg-type]
        for bad in (1.0, "1", True):
            with pytest.raises(TypeError):
                kind(max_length=bad)  # type: ignore[arg-type]
            with pytest.raises(TypeError):
                kind(min_length=bad)  # type: ignore[arg-type]
        assert kind(min_length=64).min_length == 64
        assert kind(max_length=512, min_length=512).min_length == 512


@pytest.mark.parametrize("kind", [DurationFormat, PeriodFormat])
def test_each_option_is_kept_by_the_repr_and_the_pickle(kind: Any) -> None:
    for options in (
        {"min_length": 3},
        {"max_length": 70},
        {"min_length": 3, "max_length": 70},
        {"multiple_of": (kind is DurationFormat and Duration(5)) or Period(5)},
        {"min": Duration(1) if kind is DurationFormat else Period(1)},
    ):
        made = kind(**options)
        assert pickle.loads(pickle.dumps(made)) == made
        assert repr(made).startswith(kind.__name__ + "(")
        for name in options:
            assert f"{name}=" in repr(made)
        assert (
            eval(repr(made), {kind.__name__: kind, "Duration": Duration, "Period": Period}) == made
        )
    assert pickle.loads(pickle.dumps(DurationFormat(fraction_digits=2))).fraction_digits == 2
    assert repr(DurationFormat(fraction_digits=2)) == "DurationFormat(fraction_digits=2)"
    assert pickle.loads(pickle.dumps(TimeFormat(fraction_digits=0))).fraction_digits == 0
    assert pickle.loads(pickle.dumps(DateTimeFormat(fraction_digits=0))).fraction_digits == 0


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
        for kind in (DurationFormat, PeriodFormat):
            made = kind(min_length=three, max_length=hundred)
            plain = kind(min_length=3, max_length=100)
            assert made == plain
            assert hash(made) == hash(plain)
            assert repr(made) == repr(plain) == f"{kind.__name__}(max_length=100, min_length=3)"
            assert type(made.min_length) is int
            assert type(made.max_length) is int
            data = pickle.dumps(made)
            assert data == pickle.dumps(plain)
            assert b"LOUD" not in data
            assert b"_Count" not in data
            assert pickle.loads(data) == plain
            assert kind(min_length=zero) == kind()
        for fraction in (DurationFormat, TimeFormat, DateTimeFormat):
            made_fraction = fraction(fraction_digits=three)
            assert type(made_fraction.fraction_digits) is int
            assert repr(made_fraction) == f"{fraction.__name__}(fraction_digits=3)"
            assert pickle.dumps(made_fraction) == pickle.dumps(fraction(fraction_digits=3))


def test_a_step_of_one_unit_admits_every_value_and_is_no_step() -> None:
    assert DurationFormat(multiple_of=Duration(1)) == DurationFormat()
    assert hash(DurationFormat(multiple_of=Duration(1))) == hash(DurationFormat())
    assert DurationFormat(multiple_of=Duration(2)) != DurationFormat()
    assert PeriodFormat(multiple_of=Period(1)) == PeriodFormat()
    assert hash(PeriodFormat(multiple_of=Period(1))) == hash(PeriodFormat())
    for one, none in (
        (DurationFormat(multiple_of=Duration(1)), DurationFormat()),
        (PeriodFormat(multiple_of=Period(1)), PeriodFormat()),
    ):
        assert one.multiple_of is None
        assert repr(one) == repr(none)
        assert pickle.dumps(one) == pickle.dumps(none)
    assert PeriodFormat(multiple_of=Period(2)) != PeriodFormat()
    # A bound is held as written.
    assert DurationFormat(min=Duration(5)) != DurationFormat(exclusive_min=Duration(4))
    assert pickle.loads(pickle.dumps(PeriodFormat(multiple_of=Period(1)))) == PeriodFormat()
