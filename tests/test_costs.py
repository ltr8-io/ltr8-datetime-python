"""
What a read costs, as the README states it: each text of its tables is the one that
``scripts/measure.py`` builds, and the memory of its read is held to the figure of its row. No test
holds a clock, so the times are the README's own; the calls a refused read of octets makes are held
in their place.
"""

import gc
import importlib.util
import re
import sys
import tracemalloc
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from ltr8.datetime import (
    DateFormat,
    DateTimeFormat,
    DurationFormat,
    EpochSecondsFormat,
    PeriodFormat,
    TimeFormat,
)
from tests.test_readme import README

ROOT = Path(__file__).resolve().parent.parent


def load_measure() -> ModuleType:
    """The script that prints the figures, loaded as the module it is."""
    spec = importlib.util.spec_from_file_location(
        "ltr8_datetime_measure", ROOT / "scripts/measure.py"
    )
    if spec is None or spec.loader is None:
        raise AssertionError("scripts/measure.py cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MEASURE = load_measure()
ROWS: list[Any] = MEASURE.rows()
# The README states 3.11 and 3.15. The Pythons between differ from the nearer by less than 0.4 KB.
COLUMN = 4 if sys.version_info < (3, 12) else 5


def _table() -> dict[str, list[str]]:
    table = {}
    for line in README.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 6:
            table[cells[0]] = cells[1:]
    return table


def _kilobytes(cell: str) -> float:
    found = re.fullmatch(r"([0-9.]+) KB", cell)
    assert found is not None, cell
    return float(found[1])


def test_every_text_of_the_script_is_a_row_of_the_readme_and_the_other_way() -> None:
    table = _table()
    labels = {row.label for row in ROWS}
    in_the_readme = set(table) - {"One read", "The dearest refusals", "---"}
    # The script holds texts that the README does not tabulate: a read of a text of a few octets
    # stands for none of them, and the table has the rest.
    assert in_the_readme <= labels, in_the_readme - labels
    assert len(in_the_readme) == 17
    assert labels - in_the_readme == set()


@pytest.mark.parametrize("row", ROWS, ids=[row.label for row in ROWS])
def test_a_read_holds_what_its_row_states(row: Any) -> None:
    cells = _table()[row.label]
    assert int(cells[0].replace(",", "")) == row.octets
    assert len(row.text.encode()) == row.octets
    peak = MEASURE._peak(row.read, row.text)
    stated = _kilobytes(cells[COLUMN - 1]) * 1000
    # A figure is stated to a tenth of a kilobyte, and is good within 5% or 0.4 KB.
    assert abs(peak - stated) <= max(0.05 * stated, 400), (row.label, peak, stated)
    assert MEASURE.result_of(row.read, row.text) == row.result


def test_the_memory_of_a_read_does_not_follow_the_length_of_the_text() -> None:
    small = MEASURE._peak(
        MEASURE.DateTimeFormat.STANDARD.read,
        "2026-01-31T23:59:59." + "1" * 10 + "Z",
    )
    large = MEASURE._peak(
        MEASURE.DateTimeFormat.STANDARD.read,
        "2026-01-31T23:59:59." + "1" * 10**7 + "Z",
    )
    assert large - small < 600, (small, large)
    first = MEASURE._peak(MEASURE.DateFormat.STANDARD.read, "2026-01-31" + "1" * 10)
    last = MEASURE._peak(MEASURE.DateFormat.STANDARD.read, "2026-01-31" + "1" * 10**7)
    assert last - first < 600, (first, last)


def test_nothing_that_the_search_tries_peaks_higher_than_the_dearest_text() -> None:
    peak, _ = MEASURE.search()
    text = MEASURE._text(MEASURE.DEAREST)
    assert len(text) == 512
    assert MEASURE._peak(MEASURE.DURATION, text) >= peak - MEASURE.NEAR, peak


def test_a_value_read_from_a_part_of_a_large_text_keeps_no_more_than_one_read_alone() -> None:
    def kept(text: str, pos: int) -> int:
        gc.collect()
        tracemalloc.start()
        try:
            value = MEASURE.DateTimeFormat.STANDARD.read(text, pos)
            held, _ = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert value.nanosecond == 500_000_000
        return held

    part = "2026-01-31T23:59:59.5Z"
    alone = kept(part, 0)
    inside = kept("x" * 10**7 + part, 10**7)
    assert inside - alone < 400, (alone, inside)


def _largest_block_of_the_reader(read: Any, text: str) -> float:
    """
    The largest average size, in bytes, of what the reader's own lines still hold once a read is
    done and its value is kept. A run of 500 zeros made an ``int`` is of 224 bytes and more.
    """
    read(text)  # what a first read makes once, as the pattern's cache, is not the value's
    gc.collect()
    tracemalloc.start()
    try:
        value = read(text)
        snapshot = tracemalloc.take_snapshot()
    finally:
        tracemalloc.stop()
    assert value is not None
    sizes = [
        stat.size / stat.count
        for stat in snapshot.statistics("lineno")
        if stat.traceback[0].filename.endswith("_scan.py")
    ]
    return max(sizes, default=0.0)


def test_a_value_kept_holds_no_room_for_the_zeros_that_its_text_began_with() -> None:
    duration = MEASURE.DurationFormat(max_length=512).read
    period = MEASURE.PeriodFormat(max_length=512).read
    zeros = "0" * 500
    for read, plain, padded in (
        (period, "P123456M", f"P{zeros}123456M"),
        (period, "-P7Y123456M", f"-P{zeros[:300]}7Y{zeros[:150]}123456M"),
        (duration, "P12345D", f"P{zeros}12345D"),
        (duration, "PT123456S", f"PT{zeros}123456S"),
        (duration, "P1DT2H3M4.5S", f"P{zeros[:100]}1DT{zeros[:100]}2H{zeros[:100]}3M4.5S"),
        (duration, "PT0S", f"PT{zeros}S"),
        (period, "P0M", f"P{zeros}M"),
    ):
        # A block of the reader's is a small int or a tuple, 72 bytes at the most.
        assert _largest_block_of_the_reader(read, padded) <= 128, (plain, padded)


# A valid head of each format, after which the worst run of octets follows: a span and a count of
# seconds count every code point of a range refused for its length, and a time scans its fraction.
_HEADS: dict[str, tuple[Any, bytes]] = {
    "date": (DateFormat.STANDARD, b"2026-01-01"),
    "time": (TimeFormat.STANDARD, b"12:00:00."),
    "date-time": (DateTimeFormat.STANDARD, b"2026-01-01T12:00:00."),
    "duration": (DurationFormat.STANDARD, b"PT1"),
    "duration at 512": (DurationFormat(max_length=512), b"PT1"),
    "period": (PeriodFormat.STANDARD, b"P1"),
    "epoch-seconds": (EpochSecondsFormat.STANDARD, b"1"),
    "epoch-seconds at 512": (EpochSecondsFormat(max_length=512), b"1"),
}
# Each run is of one unit: digits, a character of four octets, and each kind of ill-formed subpart,
# a lone FF, a cut E2 82, an encoded surrogate, an octet past U+10FFFF and an overlong.
_UNITS = {
    "digits": b"7",
    "U+1F600": b"\xf0\x9f\x98\x80",
    "FF": b"\xff",
    "E2 82": b"\xe2\x82",
    "ED A0 80": b"\xed\xa0\x80",
    "F4 90 80 80": b"\xf4\x90\x80\x80",
    "C0 AF": b"\xc0\xaf",
    "a FF": b"a\xff",
}


def _calls_of_a_refused_read(read: Any, octets: Any) -> int:
    """The calls a refused read makes, of Python's functions and of the host's."""
    made = 0

    def count(frame: Any, event: str, arg: object) -> None:
        nonlocal made
        if event in {"call", "c_call"}:
            made += 1

    sys.setprofile(count)
    try:
        try:
            answer = read(octets)
        except ValueError:
            answer = None
    finally:
        sys.setprofile(None)
    assert answer is None or answer is False, "the octets were read"
    return made


@pytest.mark.parametrize("form", _HEADS)
def test_a_refused_read_of_octets_makes_a_few_calls_and_none_a_character(form: str) -> None:
    fmt, head = _HEADS[form]
    for unit, octets in _UNITS.items():
        text = head + octets * ((100_000 - len(head)) // len(octets))
        for holder in (text, bytearray(text)):
            # About 150 at the most today, for 100,000 octets: one a character or a subpart would
            # be tens of thousands.
            for read in (fmt.read, fmt.try_read, fmt.is_valid):
                assert _calls_of_a_refused_read(read, holder) < 1_000, (form, unit, read)
