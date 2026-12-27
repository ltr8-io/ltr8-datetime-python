"""
The README's examples, run as they are written, and the figures it states of the limits and of the
suite. In an example, an expression with a comment after it has the value whose ``repr`` the
comment is.
"""

import ast
import operator
import re
import sys
from pathlib import Path
from typing import Any

import pytest

import ltr8.datetime as library
from ltr8.datetime import (
    DateFormat,
    DateTimeFormat,
    Duration,
    DurationFormat,
    EpochSecondsFormat,
    PeriodFormat,
    TimeFormat,
)

README = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
# The prose as one line, which is wrapped.
PROSE = " ".join(README.split())
# A block within a list is indented, and so is its fence.
_BLOCK = re.compile(r"^( *)```python\n(.*?)^\1```$", re.MULTILINE | re.DOTALL)
_STATED = re.compile(r"  # (.*)$")


class _Stated(ast.NodeTransformer):
    """Passes each expression that has a comment to ``check``, with the comment."""

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines
        self.count = 0

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        assert node.end_lineno is not None
        comment = _STATED.search(self._lines[node.end_lineno - 1])
        if comment is None:
            return node
        self.count += 1
        arguments = [node.value, ast.Constant(comment[1])]
        return ast.Expr(ast.Call(ast.Name("check", ast.Load()), arguments, []))


def test_the_examples_answer_as_written() -> None:
    def check(value: object, stated: str) -> None:
        assert repr(value) == stated

    # One after another, as a reader meets them, so a later one uses the names of an earlier.
    names: dict[str, Any] = {"check": check}
    blocks = _BLOCK.findall(README)
    assert len(blocks) == README.count("```python") == 13
    stated = 0
    for indent, block in blocks:
        source = "".join(line.removeprefix(indent) for line in block.splitlines(keepends=True))
        transformer = _Stated(source.splitlines())
        tree = ast.fix_missing_locations(transformer.visit(ast.parse(source)))
        exec(compile(tree, "README.md", "exec"), names)
        # A comment after anything but an expression would not be checked.
        assert transformer.count == len(re.findall(_STATED.pattern, source, re.MULTILINE))
        stated += transformer.count
    assert stated == 50


def test_names_every_public_name() -> None:
    for name in library.__all__:
        assert f"`{name}" in README, name


def test_states_the_limits_and_the_conformance_counts() -> None:
    assert "| A duration | 64 | 512 |" in PROSE
    assert "| A period | 64 | 512 |" in PROSE
    assert "| A count of seconds | 64 | 512 |" in PROSE
    assert "6,815 cases of 33 files" in PROSE
    assert "The port lacks no capability, and runs every case: the 511 of octets" in PROSE
    assert "the 27 of a lone surrogate" in PROSE
    assert "the 1,451 of a count of seconds, 360 of them of `max_digits`" in PROSE
    assert "the 29 that state fields of a value that no text holds" in PROSE
    # The figures are those the library holds.
    for kind in (DurationFormat, PeriodFormat, EpochSecondsFormat):
        assert kind(max_length=512).max_length == 512
        with pytest.raises(ValueError, match="max_length"):
            kind(max_length=513)
        with pytest.raises(ValueError, match="max_length"):
            kind(max_length=0)
        assert kind().max_length == 64
        assert kind(min_length=64).min_length == 64
    assert DurationFormat.STANDARD.read_duration("PT" + "0" * 61 + "S") == Duration(0)
    assert not DurationFormat.STANDARD.is_valid("PT" + "0" * 62 + "S")
    assert "so does a lone surrogate, which UTF-8 does not encode" in PROSE
    assert not DurationFormat.STANDARD.is_valid("\ud800" * 65)
    assert DurationFormat.STANDARD.try_read_duration("\ud800" * 64) is None
    assert "A `bool` is no number: it is a `TypeError`" in PROSE
    with pytest.raises(TypeError):
        DurationFormat(max_length=True)


def test_states_the_rules_a_newcomer_meets() -> None:
    assert "Python 3.11 or later" in PROSE
    assert sys.version_info >= (3, 11)
    assert not TimeFormat.STANDARD.is_valid("23:59:59")
    assert TimeFormat.STANDARD.read_offset_time(
        "23:59:59z"
    ) == TimeFormat.STANDARD.read_offset_time("23:59:59-00:00")
    assert TimeFormat.STANDARD.read_offset_time(
        "23:59:59z"
    ) != TimeFormat.STANDARD.read_offset_time("23:59:59+00:00")
    assert str(TimeFormat.STANDARD.read_offset_time("23:59:59+00:00")) == "23:59:59+00:00"
    unknown = TimeFormat.STANDARD.read_offset_time("23:59:59Z")
    assert (unknown.offset_minutes, unknown.unknown_offset, str(unknown)) == (0, True, "23:59:59Z")
    assert "`Z` is the unknown offset by default" in PROSE
    assert DateFormat.STANDARD.read_date("0000-02-29").year == 0
    with pytest.raises(ValueError, match="year"):
        DateFormat.STANDARD.read_date("0000-02-29").to_date()
    assert not TimeFormat.STANDARD.is_valid("23:59:60Z")
    assert TimeFormat.STANDARD.read_offset_time("23:59:59.999999999Z").nanosecond == 999_999_999
    assert not TimeFormat.STANDARD.is_valid("23:59:59.0000000000Z")
    assert str(TimeFormat.STANDARD.read_offset_time("23:59:59.100Z")) == "23:59:59.1Z"
    assert str(TimeFormat.STANDARD.read_offset_time("23:59:59.000Z")) == "23:59:59Z"
    assert str(DurationFormat.STANDARD.read_duration("P3W")) == "PT504H"
    assert str(DurationFormat.STANDARD.read_duration("P0D")) == "PT0S"
    assert str(PeriodFormat.STANDARD.read_period("P0Y")) == "P0M"
    assert not DurationFormat.STANDARD.is_valid("P1Y")
    assert not PeriodFormat.STANDARD.is_valid("P1D")
    assert not DurationFormat.STANDARD.is_valid("P1W1D")
    assert DurationFormat.STANDARD.read_duration("PT9223372036.854775807S").nanoseconds == 2**63 - 1
    assert not DurationFormat.STANDARD.is_valid("PT9223372036.854775808S")
    assert PeriodFormat.STANDARD.read_period("P2147483647M").months == 2**31 - 1
    assert PeriodFormat.STANDARD.read_period("-P2147483648M").months == -(2**31)
    assert not PeriodFormat.STANDARD.is_valid("P2147483648M")
    assert not DateTimeFormat.STANDARD.is_valid("2026-13-01x")
    assert DateTimeFormat.STANDARD.try_read_offset_date_time("2026-13-01x") is None
    assert not DateTimeFormat.STANDARD.is_valid("2026-01-31 23:59:59Z")
    assert "`2026-13-01x` is refused for the `x`, at 10" in PROSE
    # The unit of an order.
    assert DateFormat.STANDARD.read_date("2026-01-31") < DateFormat.STANDARD.read_date("2026-02-01")
    time: Any = TimeFormat.STANDARD.read_offset_time("23:59:59Z")
    with pytest.raises(TypeError):
        operator.lt(time, time)
