"""A part of a larger text, read by ``pos`` and ``endpos`` as ``re`` takes them."""

import sys
from typing import Any

import pytest

from ltr8.datetime import (
    Date,
    DateParser,
    DateTimeSyntaxError,
    Duration,
    DurationParser,
    OffsetDateTime,
    OffsetDateTimeParser,
    OffsetTime,
    OffsetTimeParser,
    Period,
    PeriodParser,
    SpanSyntaxError,
)
from tests import LONE

# A read of each kind, the text it reads and the value it answers.
READS: list[tuple[Any, str, Any]] = [
    (Date.parse, "2026-01-31", Date(2026, 1, 31)),
    (DateParser().parse, "2026-01-31", Date(2026, 1, 31)),
    (
        OffsetTime.parse,
        "23:59:59.5Z",
        OffsetTime(23, 59, 59, 500_000_000, offset_minutes=0, unknown_offset=True),
    ),
    (
        OffsetTimeParser(z_reading="rfc3339").parse,
        "23:59:59.5Z",
        OffsetTime(23, 59, 59, 500_000_000, offset_minutes=0),
    ),
    (OffsetTimeParser().parse, "01:02:03+01:30", OffsetTime(1, 2, 3, offset_minutes=90)),
    (
        OffsetDateTime.parse,
        "2026-01-31T01:02:03Z",
        OffsetDateTime(2026, 1, 31, 1, 2, 3, offset_minutes=0, unknown_offset=True),
    ),
    (
        OffsetDateTimeParser(z_reading="rfc3339").parse,
        "2026-01-31T01:02:03Z",
        OffsetDateTime(2026, 1, 31, 1, 2, 3, offset_minutes=0),
    ),
    (
        OffsetDateTimeParser().parse,
        "2026-01-31t01:02:03-00:00",
        OffsetDateTime(2026, 1, 31, 1, 2, 3, offset_minutes=0, unknown_offset=True),
    ),
    (Duration.parse, "-P1DT2H3M4.5S", Duration(-(86_400 + 7_200 + 180 + 4) * 10**9 - 500_000_000)),
    (DurationParser(max_length=512).parse, "P3W", Duration(1_814_400 * 10**9)),
    (Period.parse, "-P1Y2M", Period(-14)),
    (PeriodParser(max_length=512).parse, "P0M", Period(0)),
]
IDS = [str(i) for i in range(len(READS))]


def _answer(read: Any, text: str, pos: int, endpos: int) -> Any:
    """The value that is read, or the reason and the index of the refusal."""
    try:
        return read(text, pos, endpos)
    except (DateTimeSyntaxError, SpanSyntaxError) as error:
        return (error.reason, error.index)


@pytest.mark.parametrize(("read", "part", "value"), READS, ids=IDS)
def test_what_stands_around_a_part_changes_no_answer(read: Any, part: str, value: Any) -> None:
    for before, after in (
        ("", ""),
        ("\U000000e9", LONE),
        ('"*/;', ';"'),
        ("\U0001f600" * 3, "0"),
        ("P", "P"),
        ("-", "Z"),
        ("2026-01-01T", ".5"),
    ):
        larger = before + part + after
        start = len(before)
        assert read(larger, start, start + len(part)) == value
        # The keywords are as ``re`` names them.
        assert read(larger, pos=start, endpos=start + len(part)) == value


@pytest.mark.parametrize(("read", "part", "value"), READS, ids=IDS)
def test_an_index_counts_from_the_start_of_the_text_in_code_points(
    read: Any, part: str, value: Any
) -> None:
    prefix = "\U0001f600\U000000e9"
    larger = prefix + part + "\U0001f600"
    # Each text that is a part cut short is refused as it is alone, with 2 added to the index.
    for cut in (part[:n] for n in range(len(part))):
        alone = _answer(read, cut, 0, len(cut))
        inside = _answer(read, larger, 2, 2 + len(cut))
        assert inside == (alone if not isinstance(alone, tuple) else (alone[0], alone[1] + 2))
    assert read(larger, 2, 2 + len(part)) == value


@pytest.mark.parametrize(("read", "part", "value"), READS, ids=IDS)
def test_pos_and_endpos_are_held_to_the_text_as_re_holds_them(
    read: Any, part: str, value: Any
) -> None:
    assert read(part, -5) == value
    assert read(part, 0, 1000) == value
    assert read(part, -5, len(part)) == value
    assert read(part, 0, sys.maxsize) == value
    assert read(part, 0, 2**100) == value
    assert read("x" + part, 1, 2**100) == value
    for arguments in ((len(part), 100), (100,), (2, 1), (-1, -1), (2**100,)):
        with pytest.raises((DateTimeSyntaxError, SpanSyntaxError)) as raised:
            read(part, *arguments)
        assert raised.value.args[1] == "END"
    # Past the end is an empty range, at the end of the text.
    with pytest.raises((DateTimeSyntaxError, SpanSyntaxError)) as raised:
        read(part, 2**100)
    assert raised.value.args[1:] == ("END", len(part))


@pytest.mark.parametrize(("read", "part", "value"), READS, ids=IDS)
def test_a_position_that_is_no_int_is_a_type_error(read: Any, part: str, value: Any) -> None:
    for position in (1.0, "1", None, b"1", [1]):
        with pytest.raises(TypeError):
            read(part, position)
        with pytest.raises(TypeError):
            read(part, 0, position)

    # An object with ``__index__`` is a position, and a bool is an int.
    class Indexed:
        def __index__(self) -> int:
            return 1

    assert read("x" + part, Indexed()) == value
    assert read("x" + part, True) == value


@pytest.mark.parametrize(("read", "part", "value"), READS, ids=IDS)
def test_a_text_that_is_no_str_is_a_type_error(read: Any, part: str, value: Any) -> None:
    for text in (part.encode(), bytearray(part.encode()), memoryview(part.encode()), None, 1):
        with pytest.raises(TypeError, match="must be a str"):
            read(text)


def test_a_str_subclass_is_read_as_the_str_it_holds_and_none_of_its_methods_run() -> None:
    class Loud(str):
        __slots__ = ()

        def __getitem__(self, key: Any) -> str:
            raise AssertionError("__getitem__")

        def __len__(self) -> int:
            raise AssertionError("__len__")

        def __iter__(self) -> Any:
            raise AssertionError("__iter__")

        def __contains__(self, key: Any) -> bool:
            raise AssertionError("__contains__")

        def encode(self, *args: Any, **kwargs: Any) -> bytes:
            raise AssertionError("encode")

        def __eq__(self, other: object) -> bool:
            raise AssertionError("__eq__")

        __hash__ = str.__hash__

    for read, part, value in READS:
        assert read(Loud(part)) == value
        assert read(Loud("xx" + part + "xx"), 2, 2 + len(part)) == value
        with pytest.raises((DateTimeSyntaxError, SpanSyntaxError)):
            read(Loud(part[:-1]))


def test_a_wrong_type_raises_from_every_read_including_the_ones_that_answer_none_or_whether() -> (
    None
):
    owners: list[Any] = [
        Date,
        OffsetTime,
        OffsetDateTime,
        Duration,
        Period,
        DateParser(),
        OffsetTimeParser(),
        OffsetDateTimeParser(),
        DurationParser(),
        PeriodParser(),
    ]
    for owner in owners:
        for bad in (b"2026-01-31", 1, None):
            with pytest.raises(TypeError):
                owner.try_parse(bad)
            with pytest.raises(TypeError):
                owner.is_valid(bad)
            with pytest.raises(TypeError):
                owner.parse(bad)
        with pytest.raises(TypeError):
            owner.try_parse("x", "0")
        with pytest.raises(TypeError):
            owner.is_valid("x", 0, 1.5)
