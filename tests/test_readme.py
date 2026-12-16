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
    Date,
    Duration,
    DurationParser,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodParser,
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
    assert len(blocks) == README.count("```python") == 9
    stated = 0
    for indent, block in blocks:
        source = "".join(line.removeprefix(indent) for line in block.splitlines(keepends=True))
        transformer = _Stated(source.splitlines())
        tree = ast.fix_missing_locations(transformer.visit(ast.parse(source)))
        exec(compile(tree, "README.md", "exec"), names)
        # A comment after anything but an expression would not be checked.
        assert transformer.count == len(re.findall(_STATED.pattern, source, re.MULTILINE))
        stated += transformer.count
    assert stated == 32


def test_names_every_public_name() -> None:
    for name in library.__all__:
        assert f"`{name}" in README, name


def test_states_the_limits_and_the_conformance_counts() -> None:
    assert "| A duration | 64 | 512 |" in PROSE
    assert "| A period | 64 | 512 |" in PROSE
    assert "5,364 cases of 26 files" in PROSE
    assert "skips the 488 cases of octets" in PROSE
    assert "It runs the 20 cases of a lone surrogate" in PROSE
    assert "skips the 14 cases that state a value" in PROSE
    assert "It runs 4,862 and skips 502" in PROSE
    # The figures are those the library holds.
    for parser in (DurationParser, PeriodParser):
        assert parser(max_length=512).max_length == 512
        with pytest.raises(ValueError, match="max_length"):
            parser(max_length=513)
        with pytest.raises(ValueError, match="max_length"):
            parser(max_length=0)
        assert parser().max_length == 64
        assert parser(min_length=64).min_length == 64
    assert Duration.parse("PT" + "0" * 61 + "S") == Duration(0)
    assert not Duration.is_valid("PT" + "0" * 62 + "S")
    assert "so does a lone surrogate, which UTF-8 does not encode" in PROSE
    assert not Duration.is_valid("\ud800" * 65)
    assert Duration.try_parse("\ud800" * 64) is None
    assert "A `bool` is no number: it is a `TypeError`" in PROSE
    with pytest.raises(TypeError):
        DurationParser(max_length=True)


def test_states_the_rules_a_newcomer_meets() -> None:
    assert "Python 3.11 or later" in PROSE
    assert sys.version_info >= (3, 11)
    assert not OffsetTime.is_valid("23:59:59")
    assert OffsetTime.parse("23:59:59z") == OffsetTime.parse("23:59:59-00:00")
    assert OffsetTime.parse("23:59:59z") != OffsetTime.parse("23:59:59+00:00")
    assert str(OffsetTime.parse("23:59:59+00:00")) == "23:59:59+00:00"
    unknown = OffsetTime.parse("23:59:59Z")
    assert (unknown.offset_minutes, unknown.unknown_offset, str(unknown)) == (0, True, "23:59:59Z")
    assert "`Z` is the unknown offset by default" in PROSE
    assert Date.parse("0000-02-29").year == 0
    with pytest.raises(ValueError, match="year"):
        Date.parse("0000-02-29").to_date()
    assert not OffsetTime.is_valid("23:59:60Z")
    assert OffsetTime.parse("23:59:59.999999999Z").nanosecond == 999_999_999
    assert not OffsetTime.is_valid("23:59:59.0000000000Z")
    assert str(OffsetTime.parse("23:59:59.100Z")) == "23:59:59.1Z"
    assert str(OffsetTime.parse("23:59:59.000Z")) == "23:59:59Z"
    assert str(Duration.parse("P3W")) == "PT504H"
    assert str(Duration.parse("P0D")) == "PT0S"
    assert str(Period.parse("P0Y")) == "P0M"
    assert not Duration.is_valid("P1Y")
    assert not Period.is_valid("P1D")
    assert not Duration.is_valid("P1W1D")
    assert Duration.parse("PT9223372036.854775807S").nanoseconds == 2**63 - 1
    assert not Duration.is_valid("PT9223372036.854775808S")
    assert Period.parse("P2147483647M").months == 2**31 - 1
    assert Period.parse("-P2147483648M").months == -(2**31)
    assert not Period.is_valid("P2147483648M")
    assert not OffsetDateTime.is_valid("2026-13-01x")
    assert OffsetDateTime.try_parse("2026-13-01x") is None
    assert not OffsetDateTime.is_valid("2026-01-31 23:59:59Z")
    assert "`2026-13-01x` is refused for the `x`, at 10" in PROSE
    # The unit of an order.
    assert Date.parse("2026-01-31") < Date.parse("2026-02-01")
    time: Any = OffsetTime.parse("23:59:59Z")
    with pytest.raises(TypeError):
        operator.lt(time, time)
