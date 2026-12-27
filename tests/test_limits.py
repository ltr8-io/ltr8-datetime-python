"""The length limit of a duration and a period, in code points, and that it is judged first."""

import sys
from collections.abc import Callable
from typing import Any

import pytest

from ltr8.datetime import (
    DateTimeFormat,
    Duration,
    DurationFormat,
    Period,
    PeriodFormat,
    SpanConstraintError,
    SpanSyntaxError,
    TimeFormat,
)
from tests.formats import read_of

FORMATS: list[tuple[str, Callable[..., Any], Any, str]] = [
    ("duration", DurationFormat.STANDARD.read_duration, DurationFormat, "PT{}S"),
    ("period", PeriodFormat.STANDARD.read_period, PeriodFormat, "P{}M"),
]


def _of_length(shape: str, length: int) -> str:
    """A text of ``length`` characters that is read: the digits are zeros."""
    return shape.format("0" * (length - len(shape) + 2))


@pytest.mark.parametrize(("name", "read", "kind", "shape"), FORMATS, ids=[f[0] for f in FORMATS])
def test_the_default_maximum_is_64_and_the_upper_bound_is_512(
    name: str, read: Any, kind: Any, shape: str
) -> None:
    assert read(_of_length(shape, 64)) == read("P0M" if name == "period" else "PT0S")
    with pytest.raises(SpanConstraintError, match=r"max_length 64$") as raised:
        read(_of_length(shape, 65))
    assert raised.value.constraint == "MAX_LENGTH"
    assert kind().max_length == 64
    assert read_of(kind(max_length=512), _of_length(shape, 512)) is not None
    with pytest.raises(SpanConstraintError, match=r"max_length 512$"):
        read_of(kind(max_length=512), _of_length(shape, 513))
    for refused in (513, 1_000_000, 2**64):
        with pytest.raises(ValueError, match="max_length"):
            kind(max_length=refused)
    for refused in (0, -1):
        with pytest.raises(ValueError, match="max_length"):
            kind(max_length=refused)
    assert kind(max_length=1).max_length == 1


@pytest.mark.parametrize(("name", "read", "kind", "shape"), FORMATS, ids=[f[0] for f in FORMATS])
def test_the_length_is_in_code_points_and_is_judged_before_anything_is_read(
    name: str, read: Any, kind: Any, shape: str
) -> None:
    # A character of one octet to four, and a lone surrogate, count one each: 64 are admitted to
    # the form's judgement, and 65 are refused for their length whatever they are.
    for character in ("x", "\U000000e9", "\U000020ac", "\U0001f600", "\ud800"):
        under, at, over = character * 63, character * 64, character * 65
        with pytest.raises(SpanSyntaxError):
            read(under)
        with pytest.raises(SpanSyntaxError):
            read(at)
        with pytest.raises(SpanConstraintError, match="more code points") as raised:
            read(over)
        assert raised.value.constraint == "MAX_LENGTH"
    # A raised maximum is held to code points too.
    wide = "\U0001f600" * 512
    with pytest.raises(SpanSyntaxError):
        read_of(kind(max_length=512), wide)
    with pytest.raises(SpanConstraintError, match=r"max_length 512$"):
        read_of(kind(max_length=512), wide + "\U0001f600")
    with pytest.raises(SpanConstraintError, match=r"max_length 3$"):
        read_of(kind(max_length=3), "\U00000041" * 4)
    with pytest.raises(SpanSyntaxError):
        read_of(kind(max_length=3), "\U0001f600" * 3)


@pytest.mark.parametrize(("name", "read", "kind", "shape"), FORMATS, ids=[f[0] for f in FORMATS])
def test_the_minimum_is_judged_with_the_maximum_and_before_the_form(
    name: str, read: Any, kind: Any, shape: str
) -> None:
    with pytest.raises(SpanConstraintError, match="fewer code points") as raised:
        read_of(kind(min_length=10), "x")
    assert raised.value.constraint == "MIN_LENGTH"
    assert read_of(kind(min_length=3), shape.format("0")) is not None
    assert kind(min_length=len(shape.format("0")) + 1).is_valid(shape.format("0")) is False
    assert kind(min_length=0).min_length == 0
    assert kind(min_length=64).max_length == 64
    for refused in (-1, 65):
        with pytest.raises(ValueError, match="min_length"):
            kind(min_length=refused)
    with pytest.raises(ValueError, match="min_length"):
        kind(min_length=10, max_length=9)
    assert kind(min_length=9, max_length=9).max_length == 9
    assert kind(min_length=300, max_length=512).min_length == 300
    # A character of four octets is one code point: three are fewer than four, and four are not.
    wide = "\U0001f600"
    with pytest.raises(SpanConstraintError, match="fewer code points"):
        read_of(kind(min_length=4), wide * 3)
    with pytest.raises(SpanSyntaxError):
        read_of(kind(min_length=3), wide * 3)
    with pytest.raises(SpanSyntaxError):
        read_of(kind(min_length=3), "\ud800" * 3)


@pytest.mark.parametrize(("name", "read", "kind", "shape"), FORMATS, ids=[f[0] for f in FORMATS])
def test_the_length_of_a_range_is_the_ranges_own_and_nothing_is_cut_from_a_large_text(
    name: str, read: Any, kind: Any, shape: str
) -> None:
    inner = shape.format("1")
    big = "\U0001f600" * 1000 + inner + "\U0001f600" * 1000
    assert read(big, 1000, 1000 + len(inner)) is not None
    # The range of 65 characters is over the limit, and one of 64 is not, in the same text.
    long = "x" + _of_length(shape, 65) + "x"
    with pytest.raises(SpanConstraintError, match=r"max_length 64$"):
        read(long, 1, 66)
    assert read("x" + _of_length(shape, 64) + "x", 1, 65) is not None
    # A range of a very large text is never made a copy of: the cost does not follow the text.
    huge = "x" * 10**7 + inner
    assert read(huge, 10**7) is not None
    with pytest.raises(SpanConstraintError, match="more code points"):
        read(huge, 0, 10**7)
    with pytest.raises(SpanConstraintError, match="more code points"):
        read(huge)


def test_a_time_or_date_time_has_no_limit_of_length_but_its_fraction_is_refused_by_length() -> None:
    long = "00:00:00." + "1" * 10_000 + "Z"
    with pytest.raises(Exception, match="ten digits") as raised:
        TimeFormat.STANDARD.read_offset_time(long)
    assert raised.value.index == 18  # type: ignore[attr-defined]
    assert DateTimeFormat.STANDARD.try_read_offset_date_time("2026-01-01T" + long) is None


def test_a_limit_of_digits_for_an_int_does_not_reach_a_read() -> None:
    before = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)
    try:
        text = "PT" + "0" * 500 + "1S"
        assert read_of(DurationFormat(max_length=512), text) == Duration(10**9)
        assert read_of(PeriodFormat(max_length=512), "P" + "0" * 500 + "1M") == Period(1)
    finally:
        sys.set_int_max_str_digits(before)
