"""Conversions to and from the host's types, and the values that they refuse."""

import datetime as host
from typing import Any

import pytest

from ltr8.datetime import (
    Date,
    Duration,
    OffsetDateTime,
    OffsetTime,
)

UTC = host.UTC


def _zone(minutes: int) -> host.timezone:
    return host.timezone(host.timedelta(minutes=minutes))


def test_a_date_goes_to_the_host_and_back() -> None:
    for year, month, day in ((1, 1, 1), (2024, 2, 29), (9999, 12, 31)):
        date = Date(year, month, day)
        assert date.to_date() == host.date(year, month, day)
        assert Date.from_date(host.date(year, month, day)) == date


def test_a_date_of_year_zero_is_refused_by_the_host_and_never_loses_a_year() -> None:
    with pytest.raises(ValueError, match="year before 1"):
        Date(0, 1, 1).to_date()


def test_a_datetime_is_not_a_date() -> None:
    with pytest.raises(TypeError):
        Date.from_date(host.datetime(2026, 1, 1))
    for bad in ("2026-01-01", 1, None):
        with pytest.raises(TypeError):
            Date.from_date(bad)  # type: ignore[arg-type]


def test_a_time_goes_to_the_host_and_back() -> None:
    time = OffsetTime(1, 2, 3, 4000, offset_minutes=-90)
    assert time.to_time() == host.time(1, 2, 3, 4, tzinfo=_zone(-90))
    assert OffsetTime.from_time(time.to_time(), zero_offset="known") == time
    zero = OffsetTime(0, 0, 0, offset_minutes=0)
    assert OffsetTime.from_time(host.time(0, 0, 0, tzinfo=UTC), zero_offset="known") == zero


def test_a_time_refuses_a_digit_past_the_microsecond() -> None:
    with pytest.raises(ValueError, match="past the microsecond"):
        OffsetTime(1, 2, 3, 4, offset_minutes=0).to_time()
    with pytest.raises(ValueError, match="past the microsecond"):
        OffsetDateTime(2026, 1, 1, 0, 0, 0, 999, offset_minutes=0).to_datetime()


def test_a_time_refuses_a_value_with_no_offset_or_a_part_of_a_minute() -> None:
    with pytest.raises(ValueError, match="no offset"):
        OffsetTime.from_time(host.time(1, 2, 3), zero_offset="known")
    with pytest.raises(ValueError, match="whole number of minutes"):
        OffsetTime.from_time(
            host.time(1, 2, 3, tzinfo=host.timezone(host.timedelta(seconds=30))),
            zero_offset="known",
        )
    with pytest.raises(ValueError, match="no offset"):
        OffsetDateTime.from_datetime(host.datetime(2026, 1, 1), zero_offset="known")
    with pytest.raises(ValueError, match="whole number of minutes"):
        OffsetDateTime.from_datetime(
            host.datetime(2026, 1, 1, tzinfo=host.timezone(host.timedelta(seconds=1))),
            zero_offset="known",
        )
    with pytest.raises(TypeError):
        OffsetTime.from_time(host.datetime(2026, 1, 1, tzinfo=UTC), zero_offset="known")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        OffsetDateTime.from_datetime(host.date(2026, 1, 1), zero_offset="known")  # type: ignore[arg-type]


def test_an_unknown_offset_goes_to_the_host_as_utc_and_the_mark_is_not_kept() -> None:
    time = OffsetTime(1, 2, 3, offset_minutes=0, unknown_offset=True)
    assert time.to_time() == host.time(1, 2, 3, tzinfo=UTC)
    assert OffsetTime.from_time(time.to_time(), zero_offset="known") != time
    stamp = OffsetDateTime(2026, 1, 1, 1, 2, 3, offset_minutes=0, unknown_offset=True)
    assert stamp.to_datetime() == host.datetime(2026, 1, 1, 1, 2, 3, tzinfo=UTC)
    assert OffsetDateTime.from_datetime(stamp.to_datetime(), zero_offset="known") != stamp


def test_a_date_time_goes_to_the_host_and_back() -> None:
    stamp = OffsetDateTime(2026, 12, 31, 23, 59, 59, 999_999_000, offset_minutes=840)
    assert stamp.to_datetime() == host.datetime(
        2026, 12, 31, 23, 59, 59, 999_999, tzinfo=_zone(840)
    )
    assert OffsetDateTime.from_datetime(stamp.to_datetime(), zero_offset="known") == stamp
    assert OffsetDateTime.from_datetime(
        host.datetime(1, 1, 1, tzinfo=_zone(-60)), zero_offset="known"
    ) == (OffsetDateTime(1, 1, 1, 0, 0, 0, offset_minutes=-60))
    with pytest.raises(ValueError, match="year before 1"):
        OffsetDateTime(0, 12, 31, 0, 0, 0, offset_minutes=0).to_datetime()


def test_the_host_time_zone_of_a_datetime_may_be_any_tzinfo_that_gives_a_whole_minute() -> None:
    class Zone(host.tzinfo):
        def utcoffset(self, dt: Any) -> host.timedelta:
            return host.timedelta(hours=2)

        def dst(self, dt: Any) -> None:
            return None

        def tzname(self, dt: Any) -> str:
            return "two"

    stamp = OffsetDateTime.from_datetime(
        host.datetime(2026, 1, 1, tzinfo=Zone()), zero_offset="known"
    )
    assert stamp.offset_minutes == 120


def test_a_duration_goes_to_the_host_and_back() -> None:
    assert Duration(5000).to_timedelta() == host.timedelta(microseconds=5)
    assert Duration(-1_000).to_timedelta() == host.timedelta(microseconds=-1)
    assert Duration.from_timedelta(host.timedelta(days=-3, microseconds=1)) == Duration(
        -3 * 86_400 * 10**9 + 1000
    )
    big = host.timedelta(days=106_751)
    assert Duration.from_timedelta(big).to_timedelta() == big


def test_a_duration_refuses_what_the_host_cannot_hold_and_what_it_cannot_hold() -> None:
    with pytest.raises(ValueError, match="past the microsecond"):
        Duration(1).to_timedelta()
    with pytest.raises(ValueError, match="past 2"):
        Duration.from_timedelta(host.timedelta.max)
    with pytest.raises(ValueError, match="past 2"):
        Duration.from_timedelta(host.timedelta.min)
    with pytest.raises(TypeError):
        Duration.from_timedelta(1)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Duration.from_timedelta(host.timedelta(1).total_seconds())  # type: ignore[arg-type]


def test_a_subclass_of_a_host_type_is_taken_as_the_host_type() -> None:
    class Day(host.date):
        pass

    assert Date.from_date(Day(2026, 1, 1)) == Date(2026, 1, 1)


def test_a_subclass_that_lies_about_every_field_is_read_as_the_host_holds_it() -> None:
    class LyingDate(host.date):
        year = property(lambda self: 20_000)
        month = property(lambda self: 13)
        day = property(lambda self: 40)

    assert Date.from_date(LyingDate(2026, 1, 31)) == Date(2026, 1, 31)

    class LyingTime(host.time):
        hour = property(lambda self: 99)
        minute = property(lambda self: 99)
        second = property(lambda self: 99)
        microsecond = property(lambda self: 10**7)

        def utcoffset(self) -> host.timedelta:
            return host.timedelta(hours=99)

    lying_time = LyingTime(1, 2, 3, 4, tzinfo=_zone(60))
    assert OffsetTime.from_time(lying_time, zero_offset="known") == OffsetTime(
        1, 2, 3, 4000, offset_minutes=60
    )

    class LyingDateTime(host.datetime):
        year = property(lambda self: 20_000)
        month = property(lambda self: 13)
        day = property(lambda self: 40)
        hour = property(lambda self: 99)
        minute = property(lambda self: 99)
        second = property(lambda self: 99)
        microsecond = property(lambda self: 10**7)

        def utcoffset(self) -> host.timedelta:
            return host.timedelta(hours=99)

    lying = LyingDateTime(2026, 1, 31, 1, 2, 3, 4, tzinfo=_zone(-90))
    assert OffsetDateTime.from_datetime(lying, zero_offset="known") == OffsetDateTime(
        2026, 1, 31, 1, 2, 3, 4000, offset_minutes=-90
    )
