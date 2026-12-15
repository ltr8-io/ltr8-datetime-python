"""
What a read costs, as the README states it: each text of its tables is the one that
``scripts/measure.py`` builds, and the memory of its read is held to the figure of its row. No test
holds a clock, so the times are the README's own.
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
    assert len(in_the_readme) == 13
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
    small = MEASURE._peak(MEASURE.OffsetDateTime.parse, "2026-01-31T23:59:59." + "1" * 10 + "Z")
    large = MEASURE._peak(MEASURE.OffsetDateTime.parse, "2026-01-31T23:59:59." + "1" * 10**7 + "Z")
    assert large - small < 600, (small, large)
    first = MEASURE._peak(MEASURE.Date.parse, "2026-01-31" + "1" * 10)
    last = MEASURE._peak(MEASURE.Date.parse, "2026-01-31" + "1" * 10**7)
    assert last - first < 600, (first, last)


def test_nothing_that_the_search_tries_peaks_higher_than_the_dearest_text() -> None:
    peak, shape = MEASURE.search()
    assert shape == MEASURE.DEAREST
    text = MEASURE._text(MEASURE.DEAREST)
    assert len(text) == 512
    assert MEASURE._peak(MEASURE.DURATION, text) == peak


def test_a_value_read_from_a_part_of_a_large_text_keeps_no_more_than_one_read_alone() -> None:
    def kept(text: str, pos: int) -> int:
        gc.collect()
        tracemalloc.start()
        try:
            value = MEASURE.OffsetDateTime.parse(text, pos)
            held, _ = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert value.nanosecond == 500_000_000
        return held

    part = "2026-01-31T23:59:59.5Z"
    alone = kept(part, 0)
    inside = kept("x" * 10**7 + part, 10**7)
    assert inside - alone < 400, (alone, inside)
