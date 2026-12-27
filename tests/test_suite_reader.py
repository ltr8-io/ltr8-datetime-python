"""
The suite's reader finds what the contract does not describe. Each test makes a suite of a format
of its own, so none needs the hub's.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from tests import LONE
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Format,
    NoFormat,
    Refused,
    Written,
    read_suite,
)

VERSION = "The cases are written to version 3 of the case format.\n"
_INT = lambda value: type(value) is int  # noqa: E731
FORMATS = {
    "word": Format(
        value=lambda value: isinstance(value, str),
        options={"max": _INT, "min": _INT, "max_length": _INT, "case": _INT},
        reasons={"BAD": True, "ODD": False},
        constraints=frozenset({"max", "min", "max_length"}),
        defaults=frozenset({"max"}),
        writes=True,
        writer_reasons=frozenset({"WIDE", "ODD"}),
        writer_options=frozenset({"case"}),
    ),
    "test": Format(value=lambda value: isinstance(value, bool), reasons={"BAD": True}),
}


def _write(
    directory: Path, *cases: dict[str, Any], family: str = "f", readme: str = VERSION
) -> None:
    (directory / "README.md").write_text(readme, encoding="utf-8")
    document = {"family": family, "about": "A family.", "cases": list(cases)}
    (directory / f"{family}.json").write_text(json.dumps(document), encoding="ascii")


def _faults(directory: Path) -> list[str]:
    return [fault for family in read_suite(directory, FORMATS).values() for fault in family.faults]


def _cases(directory: Path) -> list[Case]:
    return [case for family in read_suite(directory, FORMATS).values() for case in family.cases]


def test_reads_each_kind_of_case(tmp_path: Path) -> None:
    refused = {"reason": "BAD", "index": 1}
    _write(
        tmp_path,
        {"id": "f.1", "format": "word", "input": "a", "accepted": "b", "written": "c"},
        {"id": "f.2", "format": "word", "input": [0xD800, 97], "refused": refused},
        {"id": "f.3", "format": "word", "octets": "ff00", "refused": {"reason": "ODD"}},
        {"id": "f.4", "format": "word", "input": "abc", "refused": {"constraint": "max"}},
        {"id": "f.5", "format": "word", "options": {"max": -1}, "refused": {"options": True}},
        {"id": "f.6", "format": "word", "value": "a", "written": "b"},
        {"id": "f.7.a-b", "format": "word", "value": "a", "refused": {"reason": "ODD"}},
        {"id": "f.8", "format": "test", "input": "a", "accepted": False},
        {"id": "f.9", "format": "word", "value": "a", "refused": {"reason": "BAD"}},
        {"id": "f.10", "format": "word", "value": "a", "refused": {"reason": "WIDE"}},
        {"id": "f.11", "format": "word", "options": {"min": 2}, "value": "a", "written": "a"},
        {"id": "f.12", "format": "word", "options": {"case": 1}, "value": "a", "written": "a"},
        {
            "id": "f.13",
            "format": "word",
            "options": {"max_length": 1},
            "input": "abc",
            "refused": {"constraint": "max_length", "count": 3},
        },
        {
            "id": "f.14",
            "format": "word",
            "options": {"max_length": 1, "min": 0},
            "value": "ab",
            "refused": {"constraint": "max_length", "count": 2},
        },
        {
            "id": "f.15",
            "format": "word",
            "options": {"min": 2},
            "value": "a",
            "refused": {"constraint": "min"},
        },
    )
    assert _faults(tmp_path) == []
    cases = _cases(tmp_path)
    assert [case.outcome for case in cases] == [
        Accepted("b", "c"),
        Refused("BAD", 1),
        Refused("ODD", None),
        Broken("max"),
        NoFormat(),
        Written("b"),
        Refused("ODD", None),
        Accepted(False, None),
        Refused("BAD", None),
        Refused("WIDE", None),
        Written("a"),
        Written("a"),
        Broken("max_length", 3),
        Broken("max_length", 2),
        Broken("min"),
    ]
    assert [case.text for case in cases[:3]] == ["a", f"{LONE}a", None]
    assert cases[2].octets == b"\xff\x00"
    assert [sorted(case.capabilities) for case in cases] == [
        [],
        ["lone_surrogates"],
        ["octets"],
        [],
        [],
        [],
        ["ODD", "write_reasons"],
        [],
        # A reason of a read that is no writer's reason marks none of its own.
        ["write_reasons"],
        ["WIDE", "write_reasons"],
        ["write_options"],
        # An option that every port's write takes marks nothing.
        [],
        ["count"],
        ["count", "write_options", "write_reasons"],
        ["write_options", "write_reasons"],
    ]


GOOD: dict[str, Any] = {
    "id": "f.1",
    "format": "word",
    "input": "a",
    "refused": {"constraint": "max"},
}


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "g.1"},
        {"id": "f.A"},
        {"id": 1},
        {"format": "letter"},
        {"note": "a"},
        {"options": {"most": 1}},
        {"options": {"max": "1"}},
        {"options": []},
        {"input": None},
        {"input": 1},
        {"input": [97]},
        {"input": []},
        {"input": [0xD800, 0xDC00]},
        {"input": [0xD800, 0x110000]},
        {"octets": "00"},
        {"input": ..., "octets": "0"},
        {"input": ..., "octets": "FF"},
        {"input": ...},
        {"accepted": "b", "written": "a"},
        {"refused": ...},
        {"refused": ..., "accepted": "b"},
        {"refused": ..., "accepted": 1, "written": "b"},
        {"refused": ..., "written": "b"},
        {"refused": {}},
        {"refused": {"options": True}},
        {"refused": {"constraint": "min"}},
        {"refused": {"constraint": "most"}},
        {"refused": {"reason": "WORSE", "index": 0}},
        {"refused": {"reason": "BAD"}},
        {"refused": {"reason": "BAD", "index": -1}},
        {"refused": {"reason": "BAD", "index": 2}},
        {"refused": {"reason": "ODD", "index": 0}},
        # A null is no absence: ``"index": null`` beside a reason that has none, and ``"octets"``.
        {"refused": {"reason": "ODD", "index": None}},
        {"refused": {"reason": "BAD", "index": None}},
        {"input": ..., "octets": None},
        {"octets": None},
        {"refused": {"reason": "BAD", "index": 0, "constraint": "max"}},
        # No format of a hub that carries no value in a refusal has one in its cases.
        {"refused": {"reason": "BAD", "index": 0, "value": "a"}},
        {"refused": {"reason": "BAD", "index": 0, "value": [0xD800]}},
        {"format": "test", "refused": ..., "accepted": True, "written": "a"},
        {"format": "test", "input": ..., "value": True, "refused": ..., "written": "a"},
        # A count beside a constraint that bounds no length, or none beside one that does.
        {"refused": {"constraint": "max", "count": 1}},
        {"options": {"max_length": 1}, "refused": {"constraint": "max_length"}},
        {"options": {"max_length": 1}, "refused": {"constraint": "max_length", "count": -1}},
        {"options": {"max_length": 1}, "refused": {"constraint": "max_length", "count": "3"}},
        {"options": {"max_length": 1}, "refused": {"constraint": "max_length", "count": True}},
        {"refused": {"reason": "BAD", "index": 0, "count": 1}},
        # A writer's reason that is no reason of a read refuses no text.
        {"refused": {"reason": "WIDE", "index": 0}},
        {"refused": {"reason": "WIDE"}},
        # A value is refused with no index.
        {"input": ..., "value": "a", "refused": {"reason": "WIDE", "index": 0}},
        {"input": ..., "value": "a", "refused": {"reason": "BAD", "index": 0}},
    ],
)
def test_finds_a_case_the_contract_does_not_describe(
    tmp_path: Path, changes: dict[str, Any]
) -> None:
    case = {key: value for key, value in (GOOD | changes).items() if value is not ...}
    _write(tmp_path, case)
    assert any("f.1" in fault or "case " in fault or "null" in fault for fault in _faults(tmp_path))
    assert _cases(tmp_path) == []


def test_a_value_is_written_under_its_options(tmp_path: Path) -> None:
    value = {"input": ..., "value": "a", "refused": ..., "written": "a"}
    case = {key: v for key, v in (GOOD | value).items() if v is not ...}
    _write(tmp_path, case | {"options": {"max": 1}})
    assert _faults(tmp_path) == []
    (read,) = _cases(tmp_path)
    assert read.options == {"max": 1}
    assert read.capabilities == {"write_options"}
    # An option the format does not take is a fault of a value as of a text.
    _write(tmp_path, case | {"options": {"most": 1}})
    assert _faults(tmp_path) != []


def test_reads_the_version_first(tmp_path: Path) -> None:
    for readme, fault in (
        (VERSION.replace("3", "2"), "the suite is of version 2, and this reader reads 3"),
        ("No version.\n", "the suite's README states no version, and this reader reads 3"),
        # The contract names the line too, after the hub's own, and does not state a version by it.
        (f"<!-- common: begin -->\n{VERSION}", "the suite's README states no version, and this"),
    ):
        _write(tmp_path, GOOD, readme=readme)
        (found,) = _faults(tmp_path)
        assert found.startswith(fault)
        assert _cases(tmp_path) == []
    (tmp_path / "README.md").unlink()
    assert len(_faults(tmp_path)) == 1


def test_finds_a_fault_of_the_directory(tmp_path: Path) -> None:
    _write(tmp_path, GOOD)
    assert _faults(tmp_path) == []
    _write(tmp_path, GOOD | {"id": "g.1"}, GOOD | {"id": "g.1"}, family="g")
    (tmp_path / "h.json").mkdir()
    (tmp_path / "i.json").symlink_to(tmp_path / "f.json")
    assert _faults(tmp_path) == [
        "h.json is no regular file",
        "i.json is no regular file",
        "the id g.1 appears 2 times",
    ]
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "README.md").write_text(VERSION, encoding="utf-8")
    assert _faults(empty) == ["the suite has no file", "the suite has no case"]


@pytest.mark.parametrize(
    "text",
    [
        '{"family": "f", "about": "A.", "cases": [], "cases": []}',
        '{"family": "g", "about": "A.", "cases": []}',
        '{"family": "f", "cases": []}',
        '{"family": "f", "about": "A.", "cases": {}}',
        '{"family": "f", "about": 1, "cases": []}',
        '{"family": "f", "about": "A.", "cases": [1.5]}',
        '{"family": "f", "about": "A.", "cases": [NaN]}',
        '{"family": "f", "about": "A.", "cases": []} 1',
        '{"family": "f", "about": "A.", "cases": [],}',
        '{"family": "f",\t"about": "A.", "cases": []}',
        '\ufeff{"family": "f", "about": "A.", "cases": []}',
        '{"family": "f", "about": "\u00e9.", "cases": []}',
        "[]",
    ],
)
def test_finds_a_fault_of_a_file(tmp_path: Path, text: str) -> None:
    _write(tmp_path, GOOD, family="other")
    (tmp_path / "other.json").write_text(
        json.dumps({"family": "other", "about": "A.", "cases": [GOOD | {"id": "other.1"}]})
    )
    (tmp_path / "f.json").write_text(text, encoding="utf-8")
    assert len(_faults(tmp_path)) == 1
    assert [case.id for case in _cases(tmp_path)] == ["other.1"]
