"""The five values: how each is made, what equal and ordered mean, and that none is changed."""

import copy
import datetime as host
import enum
import pickle
from typing import Any

import pytest

from ltr8.datetime import (
    Date,
    DateTimeFormat,
    Duration,
    DurationFormat,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodFormat,
    compare_date_times,
    compare_times,
)
from tests.formats import FORMAT_OF, read_of

VALUES: list[Any] = [
    Date(2026, 1, 31),
    OffsetTime(23, 59, 59, 5, offset_minutes=-90),
    OffsetTime(0, 0, 0, offset_minutes=0, unknown_offset=True),
    OffsetDateTime(2026, 1, 31, 23, 59, 59, 999_999_999, offset_minutes=330),
    OffsetDateTime(0, 1, 1, 0, 0, 0, offset_minutes=0, unknown_offset=True),
    Duration(-1),
    Period(-(2**31)),
]


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_a_value_is_equal_to_its_copy_pickle_and_text(value: Any) -> None:
    for other in (copy.copy(value), copy.deepcopy(value), pickle.loads(pickle.dumps(value))):
        assert other == value
        assert hash(other) == hash(value)
        assert type(other) is type(value)
    assert read_of(FORMAT_OF[type(value)].STANDARD, str(value)) == value
    assert eval(repr(value), {**globals()}) == value


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_a_value_is_immutable_and_has_no_dict(value: Any) -> None:
    for name in dir(value):
        if not name.startswith("_"):
            with pytest.raises(AttributeError):
                setattr(value, name, 1)
    with pytest.raises(AttributeError):
        value.extra = 1
    first = next(name for name in dir(value) if not name.startswith("_"))
    with pytest.raises(AttributeError):
        delattr(value, first)
    assert not hasattr(value, "__dict__")


@pytest.mark.parametrize(
    "cls",
    [Date, OffsetTime, OffsetDateTime, Duration, Period],
    ids=lambda c: c.__name__,
)
def test_a_value_class_cannot_be_subclassed(cls: type) -> None:
    with pytest.raises(TypeError):
        type("Sub", (cls,), {})


def test_a_value_is_made_of_ints_alone() -> None:
    for bad in (True, 1.0, "1", None):
        with pytest.raises(TypeError):
            Date(bad, 1, 1)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            Date(2026, bad, 1)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            Duration(bad)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            Period(bad)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            OffsetTime(1, 1, 1, offset_minutes=bad)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        OffsetTime(1, 1, 1, offset_minutes=0, unknown_offset=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        OffsetTime(1, 1, 1)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "make",
    [
        lambda: Date(-1, 1, 1),
        lambda: Date(10_000, 1, 1),
        lambda: Date(2026, 0, 1),
        lambda: Date(2026, 13, 1),
        lambda: Date(2026, 2, 29),
        lambda: Date(2026, 1, 0),
        lambda: OffsetTime(24, 0, 0, offset_minutes=0),
        lambda: OffsetTime(0, 60, 0, offset_minutes=0),
        lambda: OffsetTime(0, 0, 60, offset_minutes=0),
        lambda: OffsetTime(0, 0, 0, 10**9, offset_minutes=0),
        lambda: OffsetTime(0, 0, 0, -1, offset_minutes=0),
        lambda: OffsetTime(0, 0, 0, offset_minutes=1440),
        lambda: OffsetTime(0, 0, 0, offset_minutes=-1440),
        lambda: OffsetTime(0, 0, 0, offset_minutes=5, unknown_offset=True),
        lambda: OffsetDateTime(2026, 2, 30, 0, 0, 0, offset_minutes=0),
        lambda: Duration(2**63),
        lambda: Duration(-(2**63)),
        lambda: Period(2**31),
        lambda: Period(-(2**31) - 1),
    ],
)
def test_a_value_out_of_range_is_not_made(make: Any) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 -- the making names its fault in its message
        make()


def test_the_edges_of_each_range_are_made() -> None:
    assert Date(0, 1, 1).year == 0
    assert Date(9999, 12, 31).day == 31
    assert Date(2024, 2, 29).day == 29
    assert OffsetTime(23, 59, 59, 999_999_999, offset_minutes=1439).offset_minutes == 1439
    assert OffsetTime(0, 0, 0, offset_minutes=-1439).offset_minutes == -1439
    assert Duration(2**63 - 1).nanoseconds == 2**63 - 1
    assert Duration(-(2**63 - 1)).nanoseconds == -(2**63 - 1)
    assert Period(2**31 - 1).months == 2**31 - 1
    assert Period(-(2**31)).months == -(2**31)


def test_equal_means_written_alike_and_not_the_same_instant() -> None:
    a = OffsetTime(1, 0, 0, offset_minutes=60)
    b = OffsetTime(0, 0, 0, offset_minutes=0)
    assert a != b
    assert compare_times(a, b) == 0
    assert OffsetTime(0, 0, 0, offset_minutes=0) != OffsetTime(
        0, 0, 0, offset_minutes=0, unknown_offset=True
    )
    c = OffsetDateTime(2026, 1, 1, 1, 0, 0, offset_minutes=60)
    d = OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0)
    assert c != d
    assert hash(c) != hash(d) or c != d
    assert compare_date_times(c, d) == 0
    assert (
        Duration(3600 * 10**9)
        == DurationFormat.STANDARD.read_duration("PT1H")
        == DurationFormat.STANDARD.read_duration("PT60M")
    )
    assert (
        Period(12)
        == PeriodFormat.STANDARD.read_period("P1Y")
        == PeriodFormat.STANDARD.read_period("P12M")
    )
    assert Date(2026, 1, 1) != OffsetTime(0, 0, 0, offset_minutes=0)
    assert Duration(1) != Period(1)
    assert Duration(1) != 1


def test_only_date_duration_and_period_have_an_order_and_the_others_have_functions() -> None:
    assert Date(2026, 1, 1) < Date(2026, 1, 2) <= Date(2026, 1, 2) < Date(2027, 1, 1)
    assert Date(2026, 1, 2) > Date(2026, 1, 1) >= Date(2026, 1, 1)
    assert Duration(-1) < Duration(0) < Duration(1)
    assert Period(-1) < Period(0) <= Period(0) < Period(1)
    assert Period(1) > Period(0) >= Period(0)
    assert Duration(1) > Duration(0) >= Duration(0)
    assert Duration(0) <= Duration(0) <= Duration(1)
    assert not Duration(1) <= Duration(0)
    time = OffsetTime(0, 0, 0, offset_minutes=0)
    stamp = OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0)
    for left, right in ((time, time), (stamp, stamp)):
        with pytest.raises(TypeError):
            left < right  # type: ignore[operator]  # noqa: B015
    with pytest.raises(TypeError):
        Date(2026, 1, 1) < Duration(1)  # noqa: B015
    with pytest.raises(TypeError):
        Duration(1) < Period(1)  # noqa: B015
    with pytest.raises(TypeError):
        Period(1) < 1  # noqa: B015


def test_compare_times_is_the_time_of_day_at_utc_and_wraps_the_day() -> None:
    late = OffsetTime(23, 0, 0, offset_minutes=-120)  # 01:00 UTC the next day
    early = OffsetTime(2, 0, 0, offset_minutes=0)
    assert compare_times(late, early) == -1
    assert compare_times(early, late) == 1
    assert compare_times(early, early) == 0
    assert (
        compare_times(
            OffsetTime(0, 0, 0, 1, offset_minutes=0), OffsetTime(0, 0, 0, offset_minutes=0)
        )
        == 1
    )
    with pytest.raises(TypeError):
        compare_times(early, 1)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        compare_date_times(1, early)  # type: ignore[arg-type]


def test_compare_date_times_is_the_instant() -> None:
    low = OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=60)
    high = OffsetDateTime(2026, 1, 1, 0, 0, 0, offset_minutes=0)
    assert compare_date_times(low, high) == -1
    assert compare_date_times(high, low) == 1
    first = OffsetDateTime(0, 1, 1, 0, 0, 0, offset_minutes=0)
    last = OffsetDateTime(9999, 12, 31, 23, 59, 59, 999_999_999, offset_minutes=0)
    assert compare_date_times(first, last) == -1


def test_epoch_nanoseconds_is_the_instant_since_the_epoch() -> None:
    epoch = OffsetDateTime(1970, 1, 1, 0, 0, 0, offset_minutes=0)
    assert epoch.epoch_nanoseconds() == 0
    assert OffsetDateTime(1970, 1, 1, 1, 0, 0, 1, offset_minutes=60).epoch_nanoseconds() == 1
    assert OffsetDateTime(2000, 3, 1, 0, 0, 0, offset_minutes=0).epoch_nanoseconds() == (
        951_868_800 * 10**9
    )
    assert OffsetDateTime(1969, 12, 31, 23, 59, 59, offset_minutes=0).epoch_nanoseconds() == -(
        10**9
    )


def test_a_value_reads_its_members() -> None:
    stamp = OffsetDateTime(2026, 2, 3, 4, 5, 6, 7, offset_minutes=-8, unknown_offset=False)
    assert (stamp.year, stamp.month, stamp.day) == (2026, 2, 3)
    assert (stamp.hour, stamp.minute, stamp.second, stamp.nanosecond) == (4, 5, 6, 7)
    assert (stamp.offset_minutes, stamp.unknown_offset) == (-8, False)
    assert str(stamp) == "2026-02-03T04:05:06.000000007-00:08"


@pytest.mark.parametrize(
    ("text", "written"),
    [
        ("2026-01-31T23:59:59z", "2026-01-31T23:59:59Z"),
        ("2026-01-31t23:59:59+00:00", "2026-01-31T23:59:59+00:00"),
        ("2026-01-31T23:59:59.500-00:00", "2026-01-31T23:59:59.5Z"),
        ("2026-01-31T23:59:59.000Z", "2026-01-31T23:59:59Z"),
    ],
)
def test_a_date_time_is_written_by_the_one_form(text: str, written: str) -> None:
    assert str(DateTimeFormat.STANDARD.read_offset_date_time(text)) == written


@pytest.mark.parametrize(
    ("text", "written"),
    [
        ("P3W", "PT504H"),
        ("-P1DT1.50S", "-PT24H1.5S"),
        ("PT0S", "PT0S"),
        ("P0D", "PT0S"),
        ("-PT0S", "PT0S"),
        ("PT0.000000001S", "PT0.000000001S"),
    ],
)
def test_a_duration_is_written_in_hours(text: str, written: str) -> None:
    assert str(DurationFormat.STANDARD.read_duration(text)) == written


@pytest.mark.parametrize(
    ("text", "written"),
    [("P12M", "P1Y"), ("P0Y", "P0M"), ("-P13M", "-P1Y1M"), ("P0M", "P0M"), ("-P0M", "P0M")],
)
def test_a_period_is_written_in_years_and_months(text: str, written: str) -> None:
    assert str(PeriodFormat.STANDARD.read_period(text)) == written


def test_epoch_nanoseconds_agrees_with_the_hosts_calendar_over_every_day_of_sampled_years() -> None:
    day = 86_400 * 10**9
    epoch = host.date(1970, 1, 1)
    for year in (1, 2, 4, 100, 400, 1600, 1900, 1969, 1970, 1971, 2000, 2024, 2100, 9999):
        current = host.date(year, 1, 1)
        while current.year == year:
            stamp = OffsetDateTime(
                current.year, current.month, current.day, 0, 0, 0, offset_minutes=0
            )
            assert stamp.epoch_nanoseconds() == (current - epoch).days * day, current
            current += host.timedelta(days=1)
            if current == host.date(year, 12, 31) and year == 9999:
                break
    # Year 0 is a leap year, and continues the calendar to 0001-01-01.
    first = OffsetDateTime(1, 1, 1, 0, 0, 0, offset_minutes=0).epoch_nanoseconds()
    leap = OffsetDateTime(0, 2, 29, 0, 0, 0, offset_minutes=0).epoch_nanoseconds()
    march = OffsetDateTime(0, 3, 1, 0, 0, 0, offset_minutes=0).epoch_nanoseconds()
    assert march - leap == day
    assert first - march == 306 * day
    assert first - OffsetDateTime(0, 1, 1, 0, 0, 0, offset_minutes=0).epoch_nanoseconds() == (
        366 * day
    )


@pytest.mark.parametrize(
    ("value", "tampered"),
    [
        (Date(2026, 1, 31), (b"I2026\n", b"I20000\n")),
        (Date(2026, 1, 31), (b"I31\n", b"I32\n")),
        (OffsetTime(7, 8, 9, 10, offset_minutes=11), (b"I7\n", b"I77\n")),
        (OffsetTime(7, 8, 9, 10, offset_minutes=11), (b"I10\n", b"I10000000000\n")),
        (OffsetTime(7, 8, 9, 10, offset_minutes=11), (b"I11\n", b"I1440\n")),
        (OffsetTime(7, 8, 9, 10, offset_minutes=11), (b"I00\n", b"I01\n")),
        (OffsetDateTime(2026, 2, 3, 7, 8, 9, 10, offset_minutes=11), (b"I2026\n", b"I20000\n")),
        (OffsetDateTime(2026, 2, 3, 7, 8, 9, 10, offset_minutes=11), (b"I2\nI3\n", b"I2\nI33\n")),
        (OffsetDateTime(2026, 2, 3, 7, 8, 9, 10, offset_minutes=11), (b"I7\n", b"I77\n")),
        (OffsetDateTime(2026, 2, 3, 7, 8, 9, 10, offset_minutes=11), (b"I00\n", b"I01\n")),
        (Duration(12345), (b"I12345\n", b"I9223372036854775808\n")),
        (Period(777), (b"I777\n", b"I2147483648\n")),
    ],
    ids=repr,
)
def test_a_tampered_pickle_is_refused_and_makes_no_value_out_of_range(
    value: Any, tampered: tuple[bytes, bytes]
) -> None:
    data = pickle.dumps(value, protocol=0)
    assert tampered[0] in data
    assert pickle.loads(data) == value
    with pytest.raises(ValueError):  # noqa: PT011 -- the constructor says which field
        pickle.loads(data.replace(*tampered, 1))


class Count(enum.IntEnum):
    SEVEN = 7


class LoudInt(int):
    __slots__ = ()

    def __repr__(self) -> str:
        return "LOUD"

    __str__ = __repr__

    def __eq__(self, other: object) -> bool:
        raise AssertionError("__eq__")

    __hash__ = int.__hash__

    def __lt__(self, other: object) -> bool:
        raise AssertionError("__lt__")


def test_a_field_that_is_an_int_subclass_is_held_as_the_plain_int() -> None:
    for number in (Count.SEVEN, LoudInt(7)):
        made: list[Any] = [
            Date(2026, 1, number),
            OffsetTime(number, 0, 0, offset_minutes=number),
            OffsetDateTime(2026, 1, number, 0, 0, 0, offset_minutes=number),
            Duration(number),
            Period(number),
        ]
        for value in made:
            assert "LOUD" not in repr(value)
            assert "Count" not in repr(value)
            assert "LOUD" not in str(value)
            assert b"LOUD" not in pickle.dumps(value)
            assert b"Count" not in pickle.dumps(value)
            assert pickle.loads(pickle.dumps(value)) == value
        assert type(made[0].day) is int
        assert type(made[1].hour) is int
        assert type(made[1].offset_minutes) is int
        assert type(made[3].nanoseconds) is int
        assert type(made[4].months) is int
        assert repr(made[0]) == "Date(2026, 1, 7)"
