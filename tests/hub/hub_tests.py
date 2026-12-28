"""
The tests a Python port runs over its own library through its adapter: the suite's line, and the
proofs that the reader fails the port where the suite or the library is planted wrong.

One file in every Python port, the same bytes in each (``__init__.py``). A port's
``tests/test_hub_suite.py`` holds ``globals().update(hub_tests(ADAPTER))``, and pytest collects the
tests it answers.
"""

import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from functools import cache, partial
from pathlib import Path
from typing import Any

import pytest

from .suite import (
    BEGIN,
    TALLY,
    Adapter,
    Case,
    Hub,
    Line,
    Outcome,
    Plant,
    figure_faults,
    hub_root,
    judged,
    open_hub,
    run,
)

NOTED = frozenset({"read again, nothing read", "written past the ceiling"})
"""What the tally notes that is no question asked of the library."""


_PLANT = (sys.executable, "-I")
"""The hub's tool is run by the interpreter of the tests, isolated from their paths."""


def _copy(hub: Hub, out: Path) -> Path:
    """A copy of the hub's ``conformance/`` and its ``PIN`` under ``out``, as a checkout is."""
    shutil.copytree(hub.root / "conformance", out / "conformance")
    shutil.copyfile(hub.root / "PIN", out / "PIN")
    return out


def _case_texts(hub: Hub) -> dict[str, str]:
    """Each case's line, by its id, as its file holds it."""
    out: dict[str, str] = {}
    for path in sorted((hub.root / "conformance" / "cases").glob("*.json")):
        for line in path.read_text(encoding="latin-1").split("\n")[1:-2]:
            try:
                case = json.loads(line.rstrip(","))
            except ValueError:
                continue
            if isinstance(case, dict) and isinstance(case.get("id"), str):
                out[case["id"]] = line.rstrip(",")
    return out


def _flipped(outcome: Outcome) -> Outcome:
    """Another answer in place of the library's: a refusal in place of a value, and a value that
    is no answer of any case in place of a refusal."""
    if outcome.ok:
        return Outcome(raised=RuntimeError("planted"))
    return Outcome(value=object())


def _flip_one(name: str, member: str, tallied: str, outcome: Outcome) -> Outcome:
    return _flipped(outcome) if tallied == name else outcome


def _line_of(hub: Hub, select: Callable[[Case], bool], figures: bool = False) -> Line:
    """A run of the cases ``select`` takes alone, beside the faults of the whole suite."""
    for family in hub.families:
        family.cases = [c for c in family.cases if select(c)]
    return run(hub, figures=figures)


def hub_tests(adapter: Adapter) -> dict[str, Callable[..., None]]:
    """The shared tests of one port's adapter, by their names."""

    @cache
    def opened() -> Hub:
        return open_hub(adapter)

    @cache
    def line() -> Line:
        return run(opened())

    @cache
    def first_asking() -> dict[str, Case]:
        """The first case that asks each entry point, found by the tally of a run of each."""
        found: dict[str, Case] = {}
        hub = opened()
        for case in hub.cases:
            judged(hub, case)
            for name in TALLY.case:
                found.setdefault(name, case)
        return found

    def test_the_suite_passes() -> None:
        """Every case the port does not skip passes, the suite holds no fault, and the run's
        figures are the adapter's exactly."""
        result = line()
        print(result.text())
        assert result.ok, result.text()

    def test_the_line_states_every_figure() -> None:
        result = line()
        text = result.text()
        assert text.startswith(f"the suite of {adapter.pin}: ")
        for figure in (result.files, result.cases, result.run, result.passed):
            assert f" {figure} " in text
        assert result.run + sum(result.skipped.values()) == result.cases

    def test_a_checkout_at_another_commit_or_none_is_a_fault(tmp_path: Path) -> None:
        hub = opened()
        other = _copy(hub, tmp_path / "other")
        (other / "PIN").write_text("0" * 40 + "\n", encoding="ascii")
        assert any("is at 0000" in f for f in open_hub(adapter, other).faults)
        (other / "PIN").unlink()
        assert any("states no commit" in f for f in open_hub(adapter, other).faults)
        assert open_hub(adapter, tmp_path / "none").faults

    def test_the_environment_names_a_checkout_held_to_the_pin(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        hub = opened()
        other = _copy(hub, tmp_path / "other")
        monkeypatch.setenv(adapter.variable, str(other))
        assert hub_root(adapter) == other
        assert not open_hub(adapter).faults
        (other / "PIN").write_text("f" * 40 + "\n", encoding="ascii")
        assert open_hub(adapter).faults

    @pytest.mark.parametrize("kind", ["answer", "layout", "write"])
    def test_each_plant_of_the_hub_fails(kind: str, tmp_path: Path) -> None:
        """A copy of the suite with the hub's plants of one kind, carrying the pin, fails the
        reader at every case planted, or holds a fault that names its file."""
        hub = opened()
        copy = _copy(hub, tmp_path / "copy")
        cases = copy / "conformance" / "cases"
        planted = tmp_path / "planted"
        tool = copy / "conformance" / "tools" / "ltr8cases.py"
        done = subprocess.run(
            [
                *_PLANT,
                str(tool),
                "plant",
                "--kind",
                kind,
                "--cases",
                str(cases),
                "--out",
                str(planted),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        notes = [n for n in done.stdout.split("\n") if n]
        assert notes, f"the plant of {kind} planted nothing"
        shutil.rmtree(cases)
        shutil.copytree(planted, cases)
        before = _case_texts(hub)
        after_hub = open_hub(adapter, copy)
        after = _case_texts(after_hub)
        changed = {i for i, t in after.items() if before.get(i) != t}
        result = _line_of(after_hub, lambda c: c.id in changed)
        found = set(result.failed) | {i for i in changed if any(i in f for f in result.faults)}
        assert result.faults or found, f"the plant of {kind} passed: {notes}"
        if kind == "answer":
            assert changed <= found, f"planted and passed: {sorted(changed - found)}"
        if kind == "layout":
            assert len({f.split(":")[0] for f in result.faults}) >= 1

    def _readme_plants() -> Iterator[tuple[str, Callable[[list[str]], list[str]]]]:
        """Each table of the README the reader reads, planted: its first row dropped, or a figure
        moved by one."""

        def drop_first(heading: str, header: str) -> Callable[[list[str]], list[str]]:
            def planted(lines: list[str]) -> list[str]:
                start = lines.index(f"## {heading}")
                at = next(
                    i
                    for i in range(start, len(lines))
                    if lines[i].startswith(f"| {header}") or lines[i].startswith(f"|{header}")
                )
                return lines[: at + 2] + lines[at + 3 :]

            return planted

        def moved(heading: str, row: int, column: int) -> Callable[[list[str]], list[str]]:
            def planted(lines: list[str]) -> list[str]:
                start = lines.index(f"## {heading}")
                end = next(
                    (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
                    len(lines),
                )
                rows = [i for i in range(start, end) if lines[i].startswith("| ")]
                at = rows[row]
                cells = lines[at].split("|")
                figure = cells[column].strip().replace(",", "")
                cells[column] = f" {int(figure.split()[0]) + 1} "
                return [*lines[:at], "|".join(cells), *lines[at + 1 :]]

            return planted

        readme = opened().readme
        assert readme is not None
        if readme.limits:
            yield "limits", drop_first("The limits", "Refusal")
        if readme.lengths:
            yield "ceilings", moved("The limits", -1, 3)
        if readme.writer_reasons:
            yield "writer's reasons", drop_first("The writer's reasons", "Reason")
        if readme.writer_options:
            yield "writer's options", drop_first("The writer's options", "Option")
        if readme.digit_bounds:
            yield "digit bounds", drop_first("The bounds of a run of digits", "Option")
        if readme.exact_bounds:
            yield "exact bounds", drop_first("The bounds of a text's exact value", "Option")
        if readme.unbroken:
            yield "unbroken", drop_first("The constraints no write breaks", "Constraint")
        yield "capabilities", moved("The capabilities", 1, 2)
        yield "families", moved("The families", 1, 2)
        yield (
            "version",
            lambda lines: [
                line.replace("version 3 of", "version 9 of") if BEGIN not in line else line
                for line in lines
            ],
        )

    def test_a_plant_of_each_table_of_the_readme_fails(tmp_path: Path) -> None:
        """Each table the reader reads, planted in a copy of the README, gives a fault, or fails
        the cases its names are of."""
        hub = opened()
        passed = []
        for number, (name, plant) in enumerate(_readme_plants()):
            copy = _copy(hub, tmp_path / str(number))
            readme = copy / "conformance" / "cases" / "README.md"
            lines = readme.read_text(encoding="utf-8").split("\n")
            planted = plant(lines)
            assert planted != lines, f"the plant of {name} changed nothing"
            readme.write_text("\n".join(planted), encoding="utf-8")
            after = open_hub(adapter, copy)
            if after.faults:
                continue
            dropped = set("\n".join(lines).split("`")) - set("\n".join(planted).split("`"))
            gone = [line for line in lines if line not in planted]
            names = {part for line in gone for part in line.split("`")[1::2]} | dropped

            def touched(case: Case, names: set[str] = names) -> bool:
                refused = case.refused or {}
                return refused.get("reason") in names or refused.get("constraint") in names

            result = _line_of(after, touched)
            if result.ok:
                passed.append(name)
        assert not passed, f"the README planted passed: {passed}"

    def test_each_entry_planted_wrong_fails() -> None:
        """Each entry point the reader asks, its answer put to another in the first case that
        asks it, fails that case: no answer is asked and left unjudged."""
        hub = opened()
        survivors = []
        for name, case in sorted(first_asking().items()):
            if name.startswith(("held by no write: ", "set aside: ")) or name in NOTED:
                continue
            hub.plant = Plant(answer=partial(_flip_one, name))
            try:
                differs = judged(hub, case)
            finally:
                hub.plant = Plant()
            if not differs and name in adapter.counts.asked:
                survivors.append(f"{name} of {case.id}")
        assert not survivors, survivors

    def test_each_entry_left_out_fails() -> None:
        """Each entry point the reader does not ask, in the first case that asks it, fails that
        case by the tally: the shape of a case asks it."""
        hub = opened()
        survivors = []
        members = {
            *(e.name for fa in adapter.formats.values() for e in fa.reads),
            *(w.name for fa in adapter.formats.values() for w in fa.writes),
            *(w.check for fa in adapter.formats.values() for w in fa.writes if w.check),
            "read back",
            "read again",
            *(fa.factory for fa in adapter.formats.values()),
        }
        for name, case in sorted(first_asking().items()):
            member = name.split("(")[0].removesuffix(" again")
            if member not in members:
                continue
            hub.plant = Plant(drop=frozenset({member}))
            try:
                differs = judged(hub, case)
            finally:
                hub.plant = Plant()
            if not differs:
                survivors.append(f"{member} of {case.id}")
        assert not survivors, survivors

    def test_a_library_refusal_in_place_of_a_caller_s_fails() -> None:
        """A format made with the reader's caller refusals that raises the library's refusals
        fails every refused case it is asked."""
        hub = opened()
        refused = [c for c in hub.cases if c.refused is not None and not c.options_refused]
        sample = [c for i, c in enumerate(refused) if i % 97 == 0]
        hub.plant = Plant(caller_as_library=True)
        try:
            passed = [c.id for c in sample if not judged(hub, c)]
        finally:
            hub.plant = Plant()
        protocols = [fa.protocols for fa in adapter.formats.values()]
        if all(p is None for p in protocols):
            return
        assert sample
        assert not passed, passed

    def test_the_figures_of_the_adapter_are_held() -> None:
        """A run held to figures one off the adapter's has a fault of each."""
        result = line()
        for name in list(adapter.counts.asked)[:5]:
            wrong = dict(adapter.counts.asked) | {name: adapter.counts.asked[name] + 1}
            counts = type(adapter.counts)(adapter.counts.run, adapter.counts.skipped, wrong)
            assert any(name in f for f in figure_faults(counts, result))
        counts = type(adapter.counts)(adapter.counts.run + 1, adapter.counts.skipped, {})
        assert figure_faults(counts, result)

    def test_an_allowed_difference_is_judged_both_ways() -> None:
        """Each difference the adapter states fails where the port answers as the hub does, and
        no case it lists is missing."""
        hub = opened()
        ids = {c.id for c in hub.cases}
        assert set(adapter.differences) <= ids
        for name in adapter.differences:
            case = next(c for c in hub.cases if c.id == name)
            assert not judged(hub, case)

    tests: dict[str, Callable[..., Any]] = {
        name: value for name, value in locals().items() if name.startswith("test_")
    }
    return tests
