"""
The reading of ``Z`` (ltr8-io/ltr8-datetime#24): what the suite states of a text and of a value
fields, and what it cannot state: the plain writer, a round trip under each reading, the option of
a kind, and the making of a value from a host's ``time`` or ``datetime``.
"""

import copy
import datetime as host
import inspect
import pickle
from typing import Any

import pytest

from ltr8.datetime import (
    DateTimeConstraintError,
    DateTimeFormat,
    DateTimeParserError,
    OffsetDateTime,
    OffsetTime,
    TimeFormat,
    ZeroOffset,
    ZReading,
    compare_date_times,
    compare_times,
)
from tests.formats import read_of, try_read_of, violation

UTC = host.UTC
CHOICES: tuple[ZeroOffset, ...] = ("known", "unknown")
READINGS: tuple[ZReading, ...] = ("rfc9557", "rfc3339")


class _ZeroZone(host.tzinfo):
    """A zone that is at offset 0 and is not ``timezone``, as a ``ZoneInfo`` of UTC is."""

    def utcoffset(self, dt: host.datetime | None) -> host.timedelta:
        return host.timedelta(0)

    def dst(self, dt: host.datetime | None) -> host.timedelta:
        return host.timedelta(0)

    def tzname(self, dt: host.datetime | None) -> str:
        return "zero"


# Each text of an offset of zero, the meaning each reading gives it, and how each writes it.
ZERO_TEXTS = [
    # text, unknown under rfc9557, unknown under rfc3339
    ("Z", True, False),
    ("z", True, False),
    ("+00:00", False, False),
    ("-00:00", True, True),
]


@pytest.mark.parametrize(("offset", "rfc9557", "rfc3339"), ZERO_TEXTS)
def test_a_text_of_offset_zero_is_read_as_each_reading_says(
    offset: str, rfc9557: bool, rfc3339: bool
) -> None:
    for read_time, read_date_time, expected in (
        (
            TimeFormat.STANDARD.read_offset_time,
            DateTimeFormat.STANDARD.read_offset_date_time,
            rfc9557,
        ),
        (TimeFormat().read_offset_time, DateTimeFormat().read_offset_date_time, rfc9557),
        (
            TimeFormat(z_reading="rfc9557").read_offset_time,
            DateTimeFormat(z_reading="rfc9557").read_offset_date_time,
            rfc9557,
        ),
        (
            TimeFormat(z_reading="rfc3339").read_offset_time,
            DateTimeFormat(z_reading="rfc3339").read_offset_date_time,
            rfc3339,
        ),
    ):
        time = read_time("10:20:30" + offset)
        stamp = read_date_time("2026-01-31T10:20:30" + offset)
        assert (time.offset_minutes, time.unknown_offset) == (0, expected)
        assert (stamp.offset_minutes, stamp.unknown_offset) == (0, expected)


def test_a_text_that_names_no_zero_offset_is_the_same_under_both_readings() -> None:
    for text in ("10:00:00+01:30", "10:00:00-05:00", "10:00:00+23:59"):
        values = [read_of(TimeFormat(z_reading=reading), text) for reading in READINGS]
        assert values[0] == values[1]
        assert not values[0].unknown_offset
        assert [value.text(reading) for value, reading in zip(values, READINGS, strict=True)] == [
            text,
            text,
        ]


def test_the_reading_refuses_nothing_and_moves_no_reason_index_or_order() -> None:
    texts = [
        "10:00:00",
        "10:00:00x",
        "10:00:60Z",
        "25:00:00Z",
        "10:00:00+24:00",
        "10:00:00.1234567890Z",
    ]
    for text in texts:
        answers = []
        for reading in READINGS:
            kind = TimeFormat(z_reading=reading)
            with pytest.raises(DateTimeParserError) as raised:
                read_of(kind, text)
            answers.append(raised.value.args)
        assert answers[0] == answers[1], text
    # The instant and the order are one under either reading.
    for text in ("2026-01-31T10:00:00Z", "2026-01-31T10:00:00-00:00", "2026-01-31T10:00:00+00:00"):
        a, b = (read_of(DateTimeFormat(z_reading=reading), text) for reading in READINGS)
        assert a.epoch_nanoseconds() == b.epoch_nanoseconds()
        assert compare_date_times(a, b) == 0
        assert (
            compare_times(
                OffsetTime(10, 0, 0, offset_minutes=0, unknown_offset=a.unknown_offset),
                OffsetTime(10, 0, 0, offset_minutes=0, unknown_offset=b.unknown_offset),
            )
            == 0
        )


def test_a_known_zero_and_the_unknown_offset_are_two_values_that_are_level() -> None:
    known = OffsetDateTime(2026, 1, 31, 10, 0, 0, offset_minutes=0)
    unknown = OffsetDateTime(2026, 1, 31, 10, 0, 0, offset_minutes=0, unknown_offset=True)
    assert known != unknown
    assert compare_date_times(known, unknown) == 0
    assert DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T10:00:00Z") == unknown
    assert DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T10:00:00-00:00") == unknown
    assert DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T10:00:00+00:00") == known
    assert DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T10:00:00Z") != known


# The plain writer.


@pytest.mark.parametrize(("offset", "rfc9557", "rfc3339"), ZERO_TEXTS)
def test_the_plain_writer_writes_under_rfc9557(offset: str, rfc9557: bool, rfc3339: bool) -> None:
    time = TimeFormat.STANDARD.read_offset_time("10:20:30.5" + offset)
    stamp = DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T10:20:30.5" + offset)
    written = "Z" if rfc9557 else "+00:00"
    assert str(time) == time.text() == time.text("rfc9557") == "10:20:30.5" + written
    assert str(stamp) == stamp.text() == stamp.text("rfc9557") == "2026-01-31T10:20:30.5" + written
    assert time.text(z_reading="rfc9557") == str(time)


def test_a_writer_that_takes_the_reading_writes_under_either() -> None:
    unknown = OffsetTime(1, 2, 3, offset_minutes=0, unknown_offset=True)
    known = OffsetTime(1, 2, 3, offset_minutes=0)
    assert [unknown.text(reading) for reading in READINGS] == ["01:02:03Z", "01:02:03-00:00"]
    assert [known.text(reading) for reading in READINGS] == ["01:02:03+00:00", "01:02:03Z"]
    unknown_stamp = OffsetDateTime(2026, 1, 2, 3, 4, 5, offset_minutes=0, unknown_offset=True)
    known_stamp = OffsetDateTime(2026, 1, 2, 3, 4, 5, offset_minutes=0)
    assert [unknown_stamp.text(reading) for reading in READINGS] == [
        "2026-01-02T03:04:05Z",
        "2026-01-02T03:04:05-00:00",
    ]
    assert [known_stamp.text(reading) for reading in READINGS] == [
        "2026-01-02T03:04:05+00:00",
        "2026-01-02T03:04:05Z",
    ]
    # Every other offset is written the same, and is known, under both.
    for offset, text in ((60, "+01:00"), (-90, "-01:30"), (1439, "+23:59"), (-1439, "-23:59")):
        other = OffsetTime(1, 2, 3, offset_minutes=offset)
        assert [other.text(reading) for reading in READINGS] == ["01:02:03" + text] * 2


def test_the_writer_refuses_a_reading_that_is_none() -> None:
    value = OffsetTime(1, 2, 3, offset_minutes=0)
    stamp = OffsetDateTime(2026, 1, 2, 3, 4, 5, offset_minutes=0)
    for bad in ("RFC9557", "rfc 9557", "", "rfc3339 "):
        with pytest.raises(ValueError, match="z_reading"):
            value.text(bad)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="z_reading"):
            stamp.text(bad)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="z_reading"):
            TimeFormat(z_reading=bad)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="z_reading"):
            DateTimeFormat(z_reading=bad)  # type: ignore[arg-type]
    for worse in (None, 1, b"rfc9557", True):
        with pytest.raises(TypeError, match="z_reading"):
            value.text(worse)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="z_reading"):
            stamp.text(worse)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="z_reading"):
            TimeFormat(z_reading=worse)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="z_reading"):
            DateTimeFormat(z_reading=worse)  # type: ignore[arg-type]


def test_a_str_subclass_names_a_reading_as_the_str_it_holds() -> None:
    class Lying(str):
        __slots__ = ()

        def __eq__(self, other: object) -> bool:
            return True

        def __hash__(self) -> int:
            return 0

    value = OffsetTime(1, 2, 3, offset_minutes=0, unknown_offset=True)
    assert value.text(Lying("rfc3339")) == "01:02:03-00:00"  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="z_reading"):
        value.text(Lying("other"))  # type: ignore[arg-type]
    assert TimeFormat(z_reading=Lying("rfc3339")).z_reading == "rfc3339"  # type: ignore[arg-type]


# A round trip under each reading.

TEXTS = [
    "Z",
    "z",
    "+00:00",
    "-00:00",
    "+01:00",
    "-23:59",
]


@pytest.mark.parametrize("reading", READINGS)
@pytest.mark.parametrize("offset", TEXTS)
def test_a_text_read_and_written_under_one_reading_gives_back_what_it_said(
    reading: Any, offset: str
) -> None:
    time_format = TimeFormat(z_reading=reading)
    stamp_format = DateTimeFormat(z_reading=reading)
    for kind, text in (
        (time_format, "23:59:59.25" + offset),
        (stamp_format, "2026-01-31T23:59:59.25" + offset),
    ):
        value = read_of(kind, text)
        written = value.text(reading)
        again = read_of(kind, written)
        assert again == value
        assert (again.offset_minutes, again.unknown_offset) == (
            value.offset_minutes,
            value.unknown_offset,
        )
        # The written text is the one form of it, and writing it again changes nothing.
        assert again.text(reading) == written


def test_a_text_read_under_one_reading_and_written_under_the_other_changes_what_it_says() -> None:
    # The text that each reading gives a meaning the other does not: ``+00:00`` is a known 0 under
    # rfc9557 and ``Z`` under rfc3339, and ``-00:00`` is the unknown offset, which rfc9557 writes
    # ``Z``, and rfc3339 reads as a known 0.
    for reading, other, spelling in (
        ("rfc9557", "rfc3339", "+00:00"),
        ("rfc3339", "rfc9557", "-00:00"),
    ):
        kind = DateTimeFormat(z_reading=reading)  # type: ignore[arg-type]
        value = read_of(kind, "2026-01-31T10:00:00" + spelling)
        assert read_of(kind, value.text(reading)) == value
        assert read_of(kind, value.text(other)) != value


def test_a_text_is_written_as_each_reading_writes_it_over_the_four_spellings() -> None:
    expected = {
        # the reading, the text, and the text written
        ("rfc9557", "Z"): "Z",
        ("rfc9557", "z"): "Z",
        ("rfc9557", "+00:00"): "+00:00",
        ("rfc9557", "-00:00"): "Z",
        ("rfc3339", "Z"): "Z",
        ("rfc3339", "z"): "Z",
        ("rfc3339", "+00:00"): "Z",
        ("rfc3339", "-00:00"): "-00:00",
    }
    for (reading, spelling), written in expected.items():
        kind = DateTimeFormat(z_reading=reading)  # type: ignore[arg-type]
        text = "2026-01-31T10:00:00" + spelling
        assert read_of(kind, text).text(reading) == "2026-01-31T10:00:00" + written


# The option of a format.


def test_a_format_holds_its_reading_and_defaults_to_rfc9557() -> None:
    for kind in (TimeFormat, DateTimeFormat):
        assert kind().z_reading == "rfc9557"
        assert kind(z_reading="rfc3339").z_reading == "rfc3339"
        assert kind() == kind(z_reading="rfc9557")
        assert hash(kind()) == hash(kind(z_reading="rfc9557"))
        assert kind() != kind(z_reading="rfc3339")
        assert hash(kind()) != hash(kind(z_reading="rfc3339"))
        assert repr(kind()) == f"{kind.__name__}()"
        assert repr(kind(z_reading="rfc3339")) == f"{kind.__name__}(z_reading='rfc3339')"
        assert repr(kind(z_reading="rfc3339", fraction_digits=3)) == (
            f"{kind.__name__}(fraction_digits=3, z_reading='rfc3339')"
        )
        made = kind(z_reading="rfc3339", fraction_digits=3)
        for other in (copy.copy(made), copy.deepcopy(made), pickle.loads(pickle.dumps(made))):
            assert other == made
            assert other.z_reading == "rfc3339"
        assert eval(repr(made), {kind.__name__: kind}) == made
        parameters = inspect.signature(kind).parameters
        assert parameters["z_reading"].kind is inspect.Parameter.KEYWORD_ONLY
        with pytest.raises(AttributeError):
            made.z_reading = "rfc9557"  # type: ignore[misc]


def test_the_reading_moves_no_bound_and_no_constraint() -> None:
    bound = DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T10:00:00Z")
    for reading in READINGS:
        kind = DateTimeFormat(z_reading=reading, min=bound, max=bound, fraction_digits=0)
        for text in (
            "2026-01-31T10:00:00Z",
            "2026-01-31T10:00:00+00:00",
            "2026-01-31T10:00:00-00:00",
        ):
            assert read_of(kind, text).epoch_nanoseconds() == bound.epoch_nanoseconds()
        assert try_read_of(kind, "2026-01-31T10:00:00.5Z") is None
        with pytest.raises(DateTimeConstraintError) as raised:
            read_of(kind, "2026-01-31T10:00:00.5Z")
        assert raised.value.constraint == "FRACTION_DIGITS"
        with pytest.raises(DateTimeConstraintError) as raised:
            read_of(kind, "2026-01-31T09:59:59Z")
        assert raised.value.constraint == "MIN"
        assert violation(kind, read_of(kind, "2026-01-31T10:00:00Z")) is None


def test_a_value_made_of_fields_has_a_known_zero_unless_it_says_otherwise() -> None:
    assert not OffsetTime(1, 2, 3, offset_minutes=0).unknown_offset
    assert not OffsetDateTime(2026, 1, 2, 3, 4, 5, offset_minutes=0).unknown_offset
    with pytest.raises(ValueError, match="unknown_offset"):
        OffsetTime(1, 2, 3, offset_minutes=60, unknown_offset=True)


# A value made from a host's value.


def test_a_value_that_names_an_offset_other_than_zero_is_known() -> None:
    for minutes in (60, -90, 1439, -1439, 1):
        zone = host.timezone(host.timedelta(minutes=minutes))
        for choice in CHOICES:
            time = OffsetTime.from_time(host.time(1, 2, 3, tzinfo=zone), zero_offset=choice)
            stamp = OffsetDateTime.from_datetime(
                host.datetime(2026, 1, 2, 3, 4, 5, tzinfo=zone),
                zero_offset=choice,
            )
            assert (time.offset_minutes, time.unknown_offset) == (minutes, False)
            assert (stamp.offset_minutes, stamp.unknown_offset) == (minutes, False)


@pytest.mark.parametrize("zone", [UTC, host.timezone(host.timedelta(0)), _ZeroZone()])
def test_the_caller_says_what_a_zero_offset_of_a_host_value_is(zone: host.tzinfo) -> None:
    clock = host.time(1, 2, 3, 4, tzinfo=zone)
    moment = host.datetime(2026, 1, 2, 3, 4, 5, 6, tzinfo=zone)
    known_time = OffsetTime.from_time(clock, zero_offset="known")
    unknown_time = OffsetTime.from_time(clock, zero_offset="unknown")
    known_stamp = OffsetDateTime.from_datetime(moment, zero_offset="known")
    unknown_stamp = OffsetDateTime.from_datetime(moment, zero_offset="unknown")
    assert (known_time.offset_minutes, known_time.unknown_offset) == (0, False)
    assert (unknown_time.offset_minutes, unknown_time.unknown_offset) == (0, True)
    assert (known_stamp.offset_minutes, known_stamp.unknown_offset) == (0, False)
    assert (unknown_stamp.offset_minutes, unknown_stamp.unknown_offset) == (0, True)
    assert str(known_time) == "01:02:03.000004+00:00"
    assert str(unknown_time) == "01:02:03.000004Z"
    assert known_stamp.text("rfc3339") == "2026-01-02T03:04:05.000006Z"
    assert unknown_stamp.text("rfc3339") == "2026-01-02T03:04:05.000006-00:00"
    # The instant is the same, and so is the way back: the host's value holds no mark.
    assert compare_times(known_time, unknown_time) == 0
    assert known_stamp.to_datetime() == unknown_stamp.to_datetime() == moment
    assert known_time.to_time() == unknown_time.to_time() == clock


def test_the_choice_for_a_zero_offset_is_required_and_has_no_default() -> None:
    cases: list[tuple[Any, Any]] = [
        (OffsetTime.from_time, host.time(1, 2, 3, tzinfo=UTC)),
        (OffsetDateTime.from_datetime, host.datetime(2026, 1, 2, tzinfo=UTC)),
    ]
    for method, value in cases:
        parameter = inspect.signature(method).parameters["zero_offset"]
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
        assert parameter.default is inspect.Parameter.empty
        with pytest.raises(TypeError, match="zero_offset"):
            method(value)
        with pytest.raises(TypeError):
            method(value, "known")
        # Required, whatever the offset is: it is judged where it moves nothing.
        zone = host.timezone(host.timedelta(minutes=30))
        with pytest.raises(TypeError, match="zero_offset"):
            method(value.replace(tzinfo=zone))
        for bad in ("Known", "UNKNOWN", "", "utc", "yes"):
            with pytest.raises(ValueError, match="zero_offset"):
                method(value, zero_offset=bad)
            with pytest.raises(ValueError, match="zero_offset"):
                method(value.replace(tzinfo=zone), zero_offset=bad)
        for worse in (None, True, 0, b"known"):
            with pytest.raises(TypeError, match="zero_offset"):
                method(value, zero_offset=worse)


def test_a_host_value_with_no_offset_is_refused_whatever_the_choice() -> None:
    for choice in CHOICES:
        with pytest.raises(ValueError, match="no offset"):
            OffsetTime.from_time(host.time(1, 2, 3), zero_offset=choice)
        with pytest.raises(ValueError, match="no offset"):
            OffsetDateTime.from_datetime(host.datetime(2026, 1, 2), zero_offset=choice)


def test_the_unknown_offset_goes_to_the_host_as_utc_and_comes_back_as_the_caller_says() -> None:
    unknown = DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T10:00:00Z")
    assert unknown.unknown_offset
    back = unknown.to_datetime()
    assert back == host.datetime(2026, 1, 31, 10, tzinfo=UTC)
    assert OffsetDateTime.from_datetime(back, zero_offset="unknown") == unknown
    assert OffsetDateTime.from_datetime(back, zero_offset="known") != unknown
    assert OffsetDateTime.from_datetime(
        back, zero_offset="known"
    ) == DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T10:00:00+00:00")
