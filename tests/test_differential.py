"""The library against ``reference.py``: every text of a small alphabet, and random ones."""

import itertools
import random
from collections.abc import Callable
from typing import Any

import pytest

from ltr8.datetime import (
    Date,
    DateFormat,
    DateTimeFormat,
    Duration,
    DurationFormat,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodFormat,
    TimeFormat,
)
from tests import reference
from tests.formats import try_read_of

DATE_FIELDS = ("year", "month", "day")
_FORMATS: dict[Any, Any] = {
    Date: DateFormat,
    OffsetTime: TimeFormat,
    OffsetDateTime: DateTimeFormat,
}
TIME_FIELDS = ("hour", "minute", "second", "nanosecond", "offset_minutes", "unknown_offset")


def _fields(value: Any, names: tuple[str, ...]) -> dict[str, Any]:
    return {name: getattr(value, name) for name in names}


def _read(
    cls: Any, names: tuple[str, ...], z_reading: str | None = None
) -> Callable[[str], dict[str, Any] | None]:
    # A time and a date-time are read by a format of the reading of Z, and a date by its own.
    reader = _FORMATS[cls]() if z_reading is None else _FORMATS[cls](z_reading=z_reading)

    def read(text: str) -> dict[str, Any] | None:
        value = try_read_of(reader, text)
        return None if value is None else _fields(value, names)

    return read


def _duration(text: str) -> int | None:
    value = try_read_of(DurationFormat(max_length=512), text)
    return None if value is None else value.nanoseconds


def _period(text: str) -> int | None:
    value = try_read_of(PeriodFormat(max_length=512), text)
    return None if value is None else value.months


def _agree(ours: Callable[[str], Any], theirs: Callable[[str], Any], texts: Any) -> int:
    count = 0
    for text in texts:
        assert ours(text) == theirs(text), repr(text)
        count += 1
    return count


def _every(alphabet: str, longest: int) -> Any:
    for length in range(longest + 1):
        for chars in itertools.product(alphabet, repeat=length):
            yield "".join(chars)


def test_a_duration_agrees_over_every_text_of_a_small_alphabet() -> None:
    count = _agree(_duration, lambda t: reference.read_duration(t, 512), _every("P-T1WDHMS.", 6))
    assert count > 1_000_000


def test_a_period_agrees_over_every_text_of_a_small_alphabet() -> None:
    count = _agree(_period, lambda t: reference.read_period(t, 512), _every("P-T1YMW.", 7))
    assert count > 100_000


def test_a_date_agrees_over_every_text_of_a_small_alphabet() -> None:
    texts = ("".join(c) for c in itertools.product("01-", repeat=10))
    assert _agree(_read(Date, DATE_FIELDS), reference.read_date, texts) == 3**10
    shaped = (
        f"{y}-{m}-{d}"
        for y in ("0000", "2000", "1900", "2024", "2023")
        for m in ("00", "01", "02", "04", "12", "13")
        for d in ("00", "01", "28", "29", "30", "31", "32")
    )
    assert _agree(_read(Date, DATE_FIELDS), reference.read_date, shaped) == 5 * 6 * 7


def test_a_time_agrees_over_texts_of_each_field_edge() -> None:
    values = ("00", "01", "23", "24", "59", "60", "61")
    offsets = ("Z", "z", "+00:00", "-00:00", "+23:59", "-23:59", "+24:00", "+00:60", "+1:00", "")
    fractions = ("", ".", ".0", ".5", ".123456789", ".1234567890", ".0000000000")
    texts = [
        f"{h}:{m}:{s}{f}{o}"
        for h in values
        for m in values
        for s in values
        for f in fractions
        for o in offsets
    ]
    count = _agree(_read(OffsetTime, TIME_FIELDS), reference.read_time, texts)
    assert count == 7**3 * 7 * 10
    count = _agree(
        _read(OffsetTime, TIME_FIELDS, "rfc3339"),
        lambda text: reference.read_time(text, "rfc3339"),
        texts,
    )
    assert count == 7**3 * 7 * 10
    dates = ("2026-01-31", "2024-02-29", "2023-02-29", "0000-02-29", "2026-13-01", "2026-1-01")
    texts = [f"{d}{t}{x}" for d in dates for t in "Tt " for x in ("00:00:00Z", "23:59:59.9-00:00")]
    assert _agree(
        _read(OffsetDateTime, (*DATE_FIELDS, *TIME_FIELDS)), reference.read_date_time, texts
    ) == len(texts)
    assert _agree(
        _read(OffsetDateTime, (*DATE_FIELDS, *TIME_FIELDS), "rfc3339"),
        lambda text: reference.read_date_time(text, "rfc3339"),
        texts,
    ) == len(texts)


def _mutations(seed: str, rng: random.Random, alphabet: str, count: int) -> list[str]:
    texts = [seed]
    for _ in range(count):
        text = list(rng.choice(texts))
        for _ in range(rng.randint(1, 3)):
            place = rng.randrange(len(text) + 1)
            action = rng.choice("ids")
            if action == "i":
                text.insert(place, rng.choice(alphabet))
            elif action == "d" and text:
                del text[min(place, len(text) - 1)]
            elif text:
                text[min(place, len(text) - 1)] = rng.choice(alphabet)
        texts.append("".join(text))
    return texts


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_every_format_agrees_over_random_mutations_of_valid_texts(seed: int) -> None:
    rng = random.Random(seed)
    digits = "0123456789"
    cases: list[tuple[Callable[[str], Any], Callable[[str], Any], str, str]] = [
        (_read(Date, DATE_FIELDS), reference.read_date, "2026-01-31", digits + "-T:Z"),
        (
            _read(OffsetTime, TIME_FIELDS),
            reference.read_time,
            "23:59:59.123456789+01:30",
            digits + ":.+-Zz",
        ),
        (
            _read(OffsetDateTime, (*DATE_FIELDS, *TIME_FIELDS)),
            reference.read_date_time,
            "2026-01-31T23:59:59.5-00:00",
            digits + "-:.+Tt Zz",
        ),
        (
            _duration,
            lambda t: reference.read_duration(t, 512),
            "-P1W",
            digits + "PTWDHMS.-",
        ),
        (
            _duration,
            lambda t: reference.read_duration(t, 512),
            "P1DT2H3M4.000000005S",
            digits + "PTWDHMS.-",
        ),
        (_period, lambda t: reference.read_period(t, 512), "-P12Y11M", digits + "PYMD.-T"),
    ]
    for ours, theirs, seed_text, alphabet in cases:
        assert _agree(ours, theirs, _mutations(seed_text, rng, alphabet, 20_000)) == 20_001


def test_the_edges_of_the_range_agree() -> None:
    for text in (
        "PT9223372036.854775807S",
        "PT9223372036.854775808S",
        "-PT9223372036.854775807S",
        "-PT9223372036.854775808S",
        "P106751DT23H47M16.854775807S",
        "P106751DT23H47M16.854775808S",
        "P" + "0" * 100 + "1D",
        "PT" + "0" * 400 + "1S",
        "PT0.0000000009S",
        "PT0.00000000001S",
    ):
        assert _duration(text) == reference.read_duration(text, 512), text
    for text in (
        "P2147483647M",
        "P2147483648M",
        "-P2147483648M",
        "-P2147483649M",
        "P178956970Y7M",
        "P178956970Y8M",
        "-P178956970Y8M",
        "-P178956970Y9M",
        "P" + "0" * 100 + "1M",
    ):
        assert _period(text) == reference.read_period(text, 512), text


def test_the_written_text_of_a_value_is_read_back_as_the_value() -> None:
    rng = random.Random(7)
    for _ in range(5_000):
        nanoseconds = rng.randint(-(2**63 - 1), 2**63 - 1) >> rng.randint(0, 62)
        duration = Duration(nanoseconds)
        assert DurationFormat.STANDARD.read_duration(str(duration)) == duration
        months = rng.randint(-(2**31), 2**31 - 1) >> rng.randint(0, 30)
        period = Period(months)
        assert PeriodFormat.STANDARD.read_period(str(period)) == period
        stamp = OffsetDateTime(
            rng.randint(0, 9999),
            1,
            rng.randint(1, 28),
            rng.randint(0, 23),
            rng.randint(0, 59),
            rng.randint(0, 59),
            rng.choice([0, rng.randint(0, 10**9 - 1)]),
            offset_minutes=rng.randint(-1439, 1439),
        )
        assert DateTimeFormat.STANDARD.read_offset_date_time(str(stamp)) == stamp
        assert reference.read_date_time(str(stamp)) == _fields(stamp, (*DATE_FIELDS, *TIME_FIELDS))
