"""The length limit of a duration and a period, in octets of UTF-8, and that it is judged first."""

import itertools
import sys
from collections.abc import Callable
from typing import Any

import pytest

from ltr8.datetime import (
    Duration,
    DurationParser,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodParser,
    SpanConstraintError,
    SpanSyntaxError,
)
from ltr8.datetime._length import is_longer_than, is_shorter_than

FORMATS: list[tuple[str, Callable[..., Any], Any, str]] = [
    ("duration", Duration.parse, DurationParser, "PT{}S"),
    ("period", Period.parse, PeriodParser, "P{}M"),
]


def _of_length(shape: str, length: int) -> str:
    """A text of ``length`` characters that is read: the digits are zeros."""
    return shape.format("0" * (length - len(shape) + 2))


@pytest.mark.parametrize(("name", "parse", "parser", "shape"), FORMATS, ids=[f[0] for f in FORMATS])
def test_the_default_maximum_is_64_and_the_upper_bound_is_512(
    name: str, parse: Any, parser: Any, shape: str
) -> None:
    assert parse(_of_length(shape, 64)) == parse("P0M" if name == "period" else "PT0S")
    with pytest.raises(SpanConstraintError, match=r"max_length 64$") as raised:
        parse(_of_length(shape, 65))
    assert raised.value.constraint == "MAX_LENGTH"
    assert parser().max_length == 64
    assert parser(max_length=512).parse(_of_length(shape, 512)) is not None
    with pytest.raises(SpanConstraintError, match=r"max_length 512$"):
        parser(max_length=512).parse(_of_length(shape, 513))
    for refused in (513, 1_000_000, 2**64):
        with pytest.raises(ValueError, match="max_length"):
            parser(max_length=refused)
    for refused in (0, -1):
        with pytest.raises(ValueError, match="max_length"):
            parser(max_length=refused)
    assert parser(max_length=1).max_length == 1


@pytest.mark.parametrize(("name", "parse", "parser", "shape"), FORMATS, ids=[f[0] for f in FORMATS])
def test_the_length_is_in_octets_of_utf_8_and_is_judged_before_anything_is_read(
    name: str, parse: Any, parser: Any, shape: str
) -> None:
    for character, octets in (("\U000000e9", 2), ("\U000020ac", 3), ("\U0001f600", 4)):
        count = 64 // octets
        text = character * count
        # Of 64 octets or fewer, the first fault is the form's.
        with pytest.raises(SpanSyntaxError):
            parse(text)
        # Of more, the length is, whatever the form is.
        with pytest.raises(SpanConstraintError, match="more octets"):
            parse(character * (count + 1))
    lone = "\ud800"
    with pytest.raises(SpanSyntaxError):
        parse(lone)
    with pytest.raises(SpanConstraintError, match="more octets"):
        parse(lone * 22)
    with pytest.raises(SpanSyntaxError):
        parse(lone * 21)


@pytest.mark.parametrize(("name", "parse", "parser", "shape"), FORMATS, ids=[f[0] for f in FORMATS])
def test_the_minimum_is_judged_with_the_maximum_and_before_the_form(
    name: str, parse: Any, parser: Any, shape: str
) -> None:
    with pytest.raises(SpanConstraintError, match="fewer octets") as raised:
        parser(min_length=10).parse("x")
    assert raised.value.constraint == "MIN_LENGTH"
    assert parser(min_length=3).parse(shape.format("0")) is not None
    assert parser(min_length=len(shape.format("0")) + 1).is_valid(shape.format("0")) is False
    assert parser(min_length=0).min_length == 0
    assert parser(min_length=64).max_length == 64
    for refused in (-1, 65):
        with pytest.raises(ValueError, match="min_length"):
            parser(min_length=refused)
    with pytest.raises(ValueError, match="min_length"):
        parser(min_length=10, max_length=9)
    assert parser(min_length=9, max_length=9).max_length == 9
    assert parser(min_length=300, max_length=512).min_length == 300


@pytest.mark.parametrize(("name", "parse", "parser", "shape"), FORMATS, ids=[f[0] for f in FORMATS])
def test_the_length_of_a_range_is_the_ranges_own_and_nothing_is_cut_from_a_large_text(
    name: str, parse: Any, parser: Any, shape: str
) -> None:
    inner = shape.format("1")
    big = "\U0001f600" * 1000 + inner + "\U0001f600" * 1000
    assert parse(big, 1000, 1000 + len(inner)) is not None
    # The range of 65 characters is over the limit, and one of 64 is not, in the same text.
    long = "x" + _of_length(shape, 65) + "x"
    with pytest.raises(SpanConstraintError, match=r"max_length 64$"):
        parse(long, 1, 66)
    assert parse("x" + _of_length(shape, 64) + "x", 1, 65) is not None
    # A range of a very large text is never made a copy of: the cost does not follow the text.
    huge = "x" * 10**7 + inner
    assert parse(huge, 10**7) is not None
    with pytest.raises(SpanConstraintError, match="more octets"):
        parse(huge, 0, 10**7)
    with pytest.raises(SpanConstraintError, match="more octets"):
        parse(huge)


def test_a_time_or_date_time_has_no_limit_of_length_but_its_fraction_is_refused_by_length() -> None:
    long = "00:00:00." + "1" * 10_000 + "Z"
    with pytest.raises(Exception, match="ten digits") as raised:
        OffsetTime.parse(long)
    assert raised.value.index == 18  # type: ignore[attr-defined]
    assert OffsetDateTime.try_parse("2026-01-01T" + long) is None


def test_a_limit_of_digits_for_an_int_does_not_reach_a_read() -> None:
    before = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)
    try:
        text = "PT" + "0" * 500 + "1S"
        assert DurationParser(max_length=512).parse(text) == Duration(10**9)
        assert PeriodParser(max_length=512).parse("P" + "0" * 500 + "1M") == Period(1)
    finally:
        sys.set_int_max_str_digits(before)


def test_the_counting_functions_agree_with_the_encoding_over_every_short_text() -> None:
    widths = ("a", "\u00e9", "\u20ac", "\U0001f600", "\ud800")
    for length in range(6):
        for chars in itertools.product(widths, repeat=length):
            text = "".join(chars)
            octets = len(text.encode("utf-8", "surrogatepass"))
            for limit in range(26):
                assert is_longer_than(text, 0, len(text), limit) is (octets > limit), (text, limit)
                assert is_shorter_than(text, 0, len(text), limit) is (octets < limit), (text, limit)
    # A part of a larger text is counted by its own length.
    text = "\U0001f600" * 3 + "ab" + "\U0001f600" * 3
    assert is_longer_than(text, 3, 5, 1)
    assert not is_longer_than(text, 3, 5, 2)
    assert is_shorter_than(text, 3, 5, 3)
    assert not is_shorter_than(text, 3, 5, 2)


def test_a_limit_that_is_odd_is_held_to_the_octet() -> None:
    four = "\U0001f600" * 16
    for parser in (DurationParser, PeriodParser):
        with pytest.raises(SpanConstraintError, match="more octets"):
            parser(max_length=63).parse(four)
        with pytest.raises(SpanSyntaxError):
            parser(max_length=64).parse(four)
        with pytest.raises(SpanConstraintError, match="fewer octets"):
            parser(min_length=65, max_length=100).parse(four)
        with pytest.raises(SpanSyntaxError):
            parser(min_length=64).parse(four)
