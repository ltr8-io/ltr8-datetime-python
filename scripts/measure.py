"""
Prints the time and the memory of a read of the dearest texts at the greatest length, 512 octets,
of a duration, a period and a count of seconds, and of the texts of a time and a date-time whose
fraction is the longest run, which have no limit of length. The README's What a read costs states
them. No test holds a clock: this is run by hand, after the last change to the code. The memory is
held by a test.

    python scripts/measure.py
"""

import contextlib
import gc
import itertools
import pathlib
import sys
import time
import tracemalloc
from collections.abc import Callable
from typing import Any, NamedTuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from ltr8.datetime import (
    DateFormat,
    DateTimeFormat,
    DateTimeParserError,
    DurationFormat,
    EpochSecondsFormat,
    PeriodFormat,
    SpanParserError,
    TimeFormat,
)

SIZE = 512
DURATION = DurationFormat(max_length=SIZE).read_duration
PERIOD = PeriodFormat(max_length=SIZE).read_period
# A count of seconds at its greatest length, under the widest bounds, with zeros to lead it.
COUNT = EpochSecondsFormat(
    allow_leading_zeros=True, max_length=SIZE, min=-(10**15) + 1, max=10**15 - 1
).read_int
REFUSALS = (DateTimeParserError, SpanParserError)


class Shape(NamedTuple):
    """
    A text of ``SIZE`` octets of the form ``form``, whose runs of digits are of the lengths that
    ``runs`` gives, the rest made up by the first of them, made of ``digit``.
    """

    form: str
    runs: tuple[int, ...]
    digit: str


# The dearest that ``search`` finds, within ``NEAR`` octets of the most that any shape peaks at, on
# each Python. Every read of the formats peaks within a few hundred octets of every other, so the
# order of the dearest few is that of the noise of a Python's allocations, and differs between them.
DEAREST = Shape("P{}DT{}H{}M{}.{}S", (0, 1, 1, 1), "1")
NEAR = 64
FORMS = (
    "P{}DT{}H{}M{}.{}S",
    "-P{}DT{}H{}M{}.{}S",
    "P{}W",
    "PT{}.{}S",
    "P{}DT{}S",
    "P{}Y{}M",
    "-P{}Y{}M",
    "P{}M",
)


def _text(shape: Shape) -> str:
    """
    The text of the shape: the first run is made to the length that fills ``SIZE`` octets, and the
    last of a form that ends in a fraction is of 9 digits, the most that is read.
    """
    slots = shape.form.count("{}")
    runs = [*shape.runs, *([0] * (slots - len(shape.runs)))]
    if shape.form.endswith(".{}S"):
        runs[-1] = 9
    fixed = len(shape.form) - 2 * slots
    runs[0] = SIZE - fixed - sum(runs[1:])
    assert runs[0] >= 1, shape
    return shape.form.format(*(shape.digit * length for length in runs))


# The dearest by time is a long fraction that ends in a character that Python holds in two bytes: a
# run over a string of that width is slower than over ASCII's, which Python holds in one.
SLOWEST = ("23:59:59.", "\u20ac")
SLOWEST_LABEL = "A time with a fraction of 1,000,000 digits, then U+20AC"
TAILS = ("Z", "", "x", "\u00e9", "\u20ac", "\U0001f600", "\ud800")


def _fraction(start: str, tail: str) -> str:
    return start + "1" * 1_000_000 + tail


def slowest() -> tuple[float, tuple[str, str]]:
    """
    The slowest read, by time, of a time and a date-time with a fraction of 1,000,000 digits and
    each tail that a string of another width or none could end in: the time, and the shape.
    """
    best: tuple[float, tuple[str, str]] | None = None
    for start, read in (
        ("23:59:59.", TimeFormat.STANDARD.try_read_offset_time),
        ("2026-01-31T23:59:59.", DateTimeFormat.STANDARD.try_read_offset_date_time),
    ):
        for tail in TAILS:
            seconds = _time(read, _fraction(start, tail))
            if best is None or seconds > best[0]:
                best = (seconds, (start, tail))
    assert best is not None
    return best


def search() -> tuple[int, Shape]:
    """
    The dearest read, by the memory it peaks at, of the forms with their runs of digits cut at each
    place, of ones, nines and zeros: the peak, and the shape.
    """
    best: tuple[int, Shape] | None = None
    cuts = (0, 1, 9, 50, 100, 170, 250, 400)
    # What a first read makes once, of the formats and of the host, is no cost of a text.
    for read in (DURATION, PERIOD):
        _peak(read, _text(DEAREST))
    for form in FORMS:
        slots = form.count("{}")
        read = PERIOD if "Y" in form or form.endswith("M") else DURATION
        for digit in "019":
            for runs in itertools.product(cuts, repeat=min(slots - 1, 3)):
                shape = Shape(form, (0, *runs), digit)
                try:
                    text = _text(shape)
                except AssertionError:
                    continue
                if len(text) != SIZE:
                    continue
                peak = _peak(read, text)
                if best is None or peak > best[0]:
                    best = (peak, shape)
    assert best is not None
    return best


class Row(NamedTuple):
    """A text, what it is read to and how many octets it has, as the README states it."""

    label: str
    text: str
    result: str
    octets: int
    read: Callable[[str], Any]


def _row(label: str, text: str, result: str, read: Callable[[str], Any]) -> Row:
    return Row(label, text, result, len(text.encode("utf-8", "surrogatepass")), read)


DEAREST_LABEL = "A day count of 482 ones, then `T1H1M1.` and 9 digits"


def rows() -> list[Row]:
    """The texts of the README's table, by the label of the row."""
    return [
        _row(
            "A short duration, `P1DT2H3M4.5S`",
            "P1DT2H3M4.5S",
            "read",
            DurationFormat.STANDARD.read_duration,
        ),
        _row("A short period, `P1Y2M`", "P1Y2M", "read", PeriodFormat.STANDARD.read_period),
        _row(
            "A date-time, `2026-01-31T23:59:59.5Z`",
            "2026-01-31T23:59:59.5Z",
            "read",
            DateTimeFormat.STANDARD.read_offset_date_time,
        ),
        _row("Seconds of 509 zeros", "PT" + "0" * 509 + "S", "read", DURATION),
        _row(
            "A count of seconds, `1659578233`",
            "1659578233",
            "read",
            EpochSecondsFormat.STANDARD.read_int,
        ),
        _row("A count of 511 zeros and a 1, led by zeros", "0" * 511 + "1", "read", COUNT),
        _row("A count of 512 nines", "9" * 512, "MAX", COUNT),
        _row("A day count of 510 ones", "P" + "1" * 510 + "D", "MAGNITUDE at 1", DURATION),
        _row("A month count of 510 ones", "P" + "1" * 510 + "M", "MONTHS_RANGE at 1", PERIOD),
        _row(
            "A fraction of 507 zeros",
            "PT0." + "0" * 507 + "S",
            "FRACTION_LENGTH at 13",
            DURATION,
        ),
        _row("Zeros, and no designator", "P" + "0" * 510 + "1", "END at 512", DURATION),
        _row(DEAREST_LABEL, _text(DEAREST), "MAGNITUDE at 1", DURATION),
        _row(
            "A text of 100 million characters, refused for its length",
            "a" * 100_000_000,
            "MAX_LENGTH",
            DurationFormat.STANDARD.read_duration,
        ),
        _row(
            "A time with a fraction of 1,000,000 digits",
            "23:59:59." + "1" * 1_000_000 + "Z",
            "FRACTION_LENGTH at 18",
            TimeFormat.STANDARD.read_offset_time,
        ),
        _row(
            SLOWEST_LABEL,
            _fraction(*SLOWEST),
            "OFFSET at 1000009",
            TimeFormat.STANDARD.read_offset_time,
        ),
        _row(
            "A date-time with a fraction of 10,000,000 digits",
            "2026-01-31T23:59:59." + "1" * 10_000_000 + "Z",
            "FRACTION_LENGTH at 29",
            DateTimeFormat.STANDARD.read_offset_date_time,
        ),
        _row(
            "A date, and 10,000,000 characters after it",
            "2026-01-31" + "1" * 10_000_000,
            "TRAILING at 10",
            DateFormat.STANDARD.read_date,
        ),
    ]


def _time(read: Callable[[str], object], text: str) -> float:
    turns = 20 if len(text) > 100_000 else 2_000
    best = float("inf")
    for _ in range(5):
        start = time.perf_counter()
        for _ in range(turns):
            with contextlib.suppress(*REFUSALS):
                read(text)
        best = min(best, (time.perf_counter() - start) / turns)
    return best


def _peak(read: Callable[[str], object], text: str) -> int:
    gc.collect()
    tracemalloc.start()
    with contextlib.suppress(*REFUSALS):
        read(text)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak


def result_of(read: Callable[[str], object], text: str) -> str:
    """What a read answers to the text, as the README writes it."""
    try:
        read(text)
    except (DateTimeParserError, SpanParserError) as error:
        if hasattr(error, "reason"):
            return f"{error.reason} at {error.index}"
        if hasattr(error, "limit"):
            return f"{error.limit} at {error.index}"
        return str(error.constraint)  # type: ignore[attr-defined]
    return "read"


def main() -> None:
    print(sys.version.split()[0])
    print(f"{'text':58} {'octets':>10} {'result':22} {'time':>12} {'peak':>7}")
    # The text that the README calls the dearest is the dearest that the search finds, within NEAR.
    found = search()
    assert _peak(DURATION, _text(DEAREST)) >= found[0] - NEAR, found
    # The slowest by time is the slowest that the search finds, within the noise of a clock: its
    # own time is within a tenth of the best.
    seconds, shape = slowest()
    own = _time(TimeFormat.STANDARD.try_read_offset_time, _fraction(*SLOWEST))
    assert own >= 0.9 * seconds, (seconds, shape, own)
    for row in rows():
        # What the README says of each text is checked before it is timed.
        result = result_of(row.read, row.text)
        assert result == row.result, (row.label, result)
        micros = _time(row.read, row.text) * 1e6
        peak = _peak(row.read, row.text)
        print(f"{row.label[:58]:58} {row.octets:10,} {result:22} {micros:9.1f} us {peak:7,}")


if __name__ == "__main__":
    main()
