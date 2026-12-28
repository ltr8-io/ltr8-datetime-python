"""
The tests a Python port runs over its own library through its adapter: the suite's line, and the
proofs that the reader fails the port where the suite or the library is planted wrong. Each test
that plants a fault names the hold it expects to fail, by the case or the row, and fails on a
fault of another hold and on none.

One file in every Python port, the same bytes in each (``__init__.py``). A port's
``tests/test_hub_suite.py`` holds ``globals().update(hub_tests(ADAPTER))``, and pytest collects the
tests it answers.
"""

import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from functools import cache, partial
from pathlib import Path
from typing import Any

import pytest

from .suite import (
    BEGIN,
    CAPABILITIES_HEADING,
    END,
    FAMILIES_HEADING,
    LIMITS_HEADING,
    READ_HEADINGS,
    TABLED_KINDS,
    TALLY,
    Adapter,
    Case,
    Hub,
    Line,
    Outcome,
    Plant,
    cells_of,
    figure_faults,
    hub_root,
    judged,
    leading_names,
    marks,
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


def _flipped(outcome: Outcome) -> Outcome:
    """Another answer in place of the library's: a refusal in place of a value, and a value that
    is no answer of any case in place of a refusal."""
    if outcome.ok:
        return Outcome(raised=RuntimeError("planted"))
    return Outcome(value=object())


def _flip_one(name: str, member: str, tallied: str, outcome: Outcome) -> Outcome:
    return _flipped(outcome) if tallied == name else outcome


def _line_of(hub: Hub, select: Callable[[Case], bool]) -> Line:
    """A run of the cases ``select`` takes alone, beside the faults of the suite's files and of
    the README; nothing that only a run of every case could clear is held."""
    for family in hub.families:
        family.cases = [c for c in family.cases if select(c)]
    return run(hub, figures=False, whole=False)


def _held_by(line: Line, failed: set[str], words: tuple[str, ...]) -> list[str]:
    """What departs from a plant's named hold: a case failed but those named, or one named that
    passed and of which the suite holds no fault; a fault of no hold ``words`` names, nor of a case
    named; and no fault of the first, where it names one. An answer planted may make the case one
    the contract refuses, which is a fault of that case, or move a capability it marks, which is a
    fault of the README's count of it."""
    faulted = {i for i in failed if any(f": case {i}: " in f for f in line.faults)}
    out = [f"failed, and not named: {i}" for i in sorted(set(line.failed) - failed)]
    out += [f"named, and passed: {i}" for i in sorted(failed - set(line.failed) - faulted)]
    out += [
        f"a fault of another hold: {f}"
        for f in line.faults
        if not any(w in f for w in words)
        and not any(f": case {i}: " in f for i in faulted)
        and not (failed and f.startswith(_MARKED))
    ]
    if words and not any(words[0] in f for f in line.faults):
        out.append(f"no fault of {words[0]!a}")
    return out


_MARKED = ("README.md: the capability ", "the capability ")

Expected = tuple[set[str], tuple[str, ...], Callable[[Case], bool]]

# Each note of the hub's tool, by its words: the cases a run of what it planted fails, the holds
# whose faults it gives (the first among them), and the cases that run judges. A note of no row is
# a plant the reader has not been taught, and fails the test.
_NOTES: tuple[tuple[str, Callable[[re.Match[str]], Expected]], ...] = (
    (
        r"(?P<id>[a-z0-9][a-z0-9.-]*)",
        lambda m: ({m["id"]}, (), _of_id(m["id"])),
    ),
    (
        r"(?P<file>\S+\.json): keys out of order in \S+",
        lambda m: (set(), (f"{m['file']}: its layout departs",), _of_file(m["file"])),
    ),
    (
        r"(?P<file>\S+\.json): a second space after a comma",
        lambda m: (set(), (f"{m['file']}: its layout departs",), _of_file(m["file"])),
    ),
    (
        r"(?P<file>\S+\.json): the id (?P<id>\S+) repeated",
        lambda m: (set(), (f"the id {m['id']} appears 2 times",), _of_file(m["file"])),
    ),
    (
        r"(?P<file>\S+\.json): a byte beyond ASCII in about",
        lambda m: (
            set(),
            (f"{m['file']}: a byte is neither printable ASCII nor a line feed",),
            _of_file(m["file"]),
        ),
    ),
    (
        r"(?P<id>\S+): the count dropped from a refusal for a length",
        lambda m: (set(), (f"case {m['id']}: a refusal for",), _of_id(m["id"])),
    ),
    (
        r"(?P<id>\S+): the count set to the \S+ it names",
        lambda m: ({m["id"]}, (), _of_id(m["id"])),
    ),
    (
        r"(?P<id>\S+): the count moved by one from the text's code points",
        lambda m: ({m["id"]}, (), _of_id(m["id"])),
    ),
    (
        r"(?P<id>\S+): a count put beside a length of two units the text is within",
        lambda m: (set(), (f"case {m['id']}: a read's refusal of a length",), _of_id(m["id"])),
    ),
    (
        r"(?P<id>\S+): the count dropped where a length of two units needs one",
        lambda m: (set(), (f"case {m['id']}: a refusal for",), _of_id(m["id"])),
    ),
    (
        r"(?P<id>\S+): a count beside (?P<c>\S+)",
        lambda m: (set(), (f"case {m['id']}: a refusal for {m['c']} holds",), _of_id(m["id"])),
    ),
    (
        r"(?P<id>\S+): options of a length beside a value that held none",
        lambda m: (set(), ("the capability write_options marks",), _of_id(m["id"])),
    ),
    (
        r"(?P<id>\S+): an accepted text's max_length set below its length",
        lambda m: ({m["id"]}, (), _of_id(m["id"])),
    ),
    (
        r"README\.md: the row of the writer's reason (?P<r>\S+) dropped",
        lambda m: (
            set(),
            (
                f"the writer's reason {m['r']}, which no row of its table The writer's reasons",
                f"the format has no reason '{m['r']}'",
                f"the capability {m['r']} marks",
            ),
            _none,
        ),
    ),
    (
        r"README\.md: the row of the constraint (?P<c>\S+) no write breaks dropped",
        lambda m: (
            set(),
            (f"the constraint no write breaks {m['c']}, which no row of its table",),
            _none,
        ),
    ),
)


def _of_id(name: str) -> Callable[[Case], bool]:
    return lambda case: case.id == name


def _of_file(file: str) -> Callable[[Case], bool]:
    return lambda case: case.file == file


def _none(case: Case) -> bool:
    return False


def _expected(note: str) -> Expected | None:
    for pattern, expected in _NOTES:
        if (m := re.fullmatch(pattern, note)) is not None:
            return expected(m)
    return None


def _lines_by_id(directory: Path) -> dict[str, tuple[str, str]]:
    """Each case's line of the files of ``directory``, by its id, with its file."""
    out: dict[str, tuple[str, str]] = {}
    for path in sorted(directory.glob("*.json")):
        for line in path.read_text(encoding="latin-1").split("\n")[1:-2]:
            try:
                case = json.loads(line.rstrip(","))
            except ValueError:
                continue
            if isinstance(case, dict) and isinstance(case.get("id"), str):
                out.setdefault(case["id"], (path.name, line))
    return out


def _one_plant(original: Path, planted: Path, note: str, out: Path) -> Path:
    """A copy of the suite with the one plant ``note`` names, of the planted files: the README, a
    file, or a case's line in its file."""
    shutil.copytree(original.parent.parent, out, dirs_exist_ok=False)
    cases = out / "conformance" / "cases"
    head = note.split(": ", maxsplit=1)[0]
    if head == "README.md" or head.endswith(".json"):
        shutil.copyfile(planted / head, cases / head)
        return out
    name = head.split(":")[0]
    file, line = _lines_by_id(planted)[name]
    was = _lines_by_id(original)[name][1]
    path = cases / file
    text = path.read_text(encoding="latin-1")
    assert text.count(was) == 1, f"the case {name} is not once in {file}"
    path.write_bytes(text.replace(was, line).encode("latin-1"))
    return out


# ── the README's tables, planted ─────────────────────────────────────────────────────────────

ReadmePlant = tuple[str, list[str], tuple[str, ...], str | None]
"""A plant of the README: what it plants, the README's lines planted, the words of the faults it
gives (the first among them, at least), and the name every fault holds, where it drops a row."""

_NAMED = (*TABLED_KINDS, "writer's reason", "writer's option", "limit", "bound")


def _tables(lines: list[str]) -> Iterator[tuple[str, list[str], list[int]]]:
    """Each table outside the contract: its section's heading, its head's cells, and the line of
    each of its rows."""
    heading, inside = "", False
    head: list[str] | None = None
    rows: list[int] = []
    for at, line in enumerate([*lines, ""]):
        if line == BEGIN:
            inside = True
        if inside:
            inside = line != END
            continue
        if line.startswith("|"):
            if head is None:
                head, rows = cells_of(line), []
            elif not set(line) <= set("|-: "):
                rows.append(at)
            continue
        if head is not None:
            yield heading, head, rows
            head = None
        if line.startswith("## "):
            heading = line[3:]


def _readme_plants(hub: Hub) -> Iterator[ReadmePlant]:
    """Each table of the README the reader reads, planted: the first row of names dropped, of a
    table the reader reads by its heading or whose names no other table holds, held to the
    adapter's listing, every fault naming it; a figure of
    a capability, a family and the families' total, and a ceiling, moved by one; the version."""
    lines = (hub.root / "conformance" / "cases" / "README.md").read_text(encoding="utf-8")
    lines_of = lines.split("\n")
    tables = list(_tables(lines_of))
    named: Counter[str] = Counter()
    for _, _, rows in tables:
        for at in rows:
            named.update(set(leading_names(cells_of(lines_of[at])[0])))

    def changed(at: int, line: str) -> list[str]:
        return [*lines_of[:at], line, *lines_of[at + 1 :]]

    def moved(at: int, column: int) -> str:
        cells = cells_of(lines_of[at])
        cells[column] = str(int(cells[column].replace(",", "")) + 1)
        return "| " + " | ".join(cells) + " |"

    for heading, head, rows in tables:
        if not rows:
            continue
        first = cells_of(lines_of[rows[0]])
        if heading == CAPABILITIES_HEADING:
            name = leading_names(first[0])[0]
            yield heading, changed(rows[0], moved(rows[0], 1)), (f"capability {name} marks",), None
        elif heading == FAMILIES_HEADING:
            total = next(at for at in rows if cells_of(lines_of[at])[0] == "Total")
            family = re.match(r"\[`([^`]+)`\]", first[0])
            assert family is not None, first
            both = changed(rows[0], moved(rows[0], 1))
            both[total] = moved(total, 1)
            yield heading, both, (f"the family {family[1]} holds",), None
            yield heading, changed(total, moved(total, 1)), ("its families' total is",), None
        elif heading == LIMITS_HEADING and head[0].startswith("`max_length`"):
            column = len(head) - 1
            yield heading, changed(rows[0], moved(rows[0], column)), ("not eight times",), None
        elif heading in READ_HEADINGS or head[0].lower() in _NAMED:
            for at in rows:
                names = leading_names(cells_of(lines_of[at])[0])
                if names and (heading in READ_HEADINGS or all(named[n] == 1 for n in names)):
                    yield heading, [*lines_of[:at], *lines_of[at + 1 :]], (names[0],), names[0]
                    break
    version = [line.replace("version 3 of", "version 9 of", 1) for line in lines_of]
    yield "the version", version, ("the suite is of version 9",), None


# ── the figures, counted from the cases ──────────────────────────────────────────────────────

_WHOLE_OCTETS = (
    "bytes",
    "bytearray",
    "memoryview",
    "a memoryview of a part",
    "a bytes whose methods lie",
)
_RANGED_OCTETS = ("a range of bytes", "a range of a bytearray", "a range of a memoryview")
UNCOUNTED = ("by ", "read back", "read again", "written past the ceiling")
"""The names ``counted`` does not count: the format each call is asked of, and what is asked of
a value read again, which the cases do not state; the run alone holds them. A write of a value
read is counted by no case file either, since the value a read makes is the library's: a write's
figure is held to be at least its count of the cases of a value."""


def _raw_cases(hub: Hub) -> Iterator[dict[str, Any]]:
    """Each case as its file states it, read as JSON and by nothing of the reader."""
    for path in sorted((hub.root / "conformance" / "cases").glob("*.json")):
        yield from json.loads(path.read_text(encoding="ascii"))["cases"]


def counted(hub: Hub) -> Counter[str]:
    """Each question of a case's text, of the write of a text, of a value written or read and of
    options refused, counted from the case files and the adapter's entries, asking no entry
    point. A difference is judged twice, as the hub and the port answer it."""
    adapter = hub.adapter
    by_id = {c.id: c for c in hub.cases}
    out: Counter[str] = Counter()
    for raw in _raw_cases(hub):
        case = by_id[raw["id"]]
        if (marks(hub, case) & set(adapter.declared)) - {"write_reasons", "count"}:
            continue
        for _ in range(2 if raw["id"] in adapter.differences else 1):
            _count(hub, raw, case, out)
    return out


def _count(hub: Hub, raw: dict[str, Any], case: Case, out: Counter[str]) -> None:
    fa = hub.adapter.formats[raw["format"]]
    options = raw.get("options")
    refused = raw.get("refused")
    callers = fa.protocols is not None
    asked = 1 + (options is None and fa.standard is not None) + callers
    if fa.more_required is not None:
        out.update(fa.more_required(case))
    if refused is not None and refused.get("options") is True:
        out[fa.factory] += 1
        out[f"{fa.factory} with the reader's refusals"] += callers
        return

    def writes(fields: Any, times: int) -> None:
        held = fields if fa.value is None else fa.value(fields)
        for entry in fa.writes:
            if entry.args(fields, held) is not None:
                out[entry.name] += times
                out[entry.check or ""] += times if entry.check else 0

    if "value" in raw:
        writes(raw["value"], asked)
        return
    listing = fa.listing
    if not listing.reads_text:
        return
    text = raw.get("input")
    if isinstance(text, list):
        text = "".join(map(chr, text))
    ranged = fa.ranged_case(case) if fa.ranged_case is not None else True
    forms: list[tuple[str, bool]] = []
    if text is not None and fa.reads_strings:
        forms += [("str", False)] + ([("a range of a str", True)] if ranged else [])
    lone = text is not None and any(0xD800 <= ord(c) <= 0xDFFF for c in text)
    if fa.reads_octets and ("octets" in raw or (text is not None and not lone)):
        forms += [(kind, False) for kind in _WHOLE_OCTETS]
        forms += [(kind, True) for kind in _RANGED_OCTETS] if ranged else []
    for kind, of_range in forms:
        for entry in fa.reads:
            if not of_range or entry.ranged:
                out[f"{entry.name}({kind})"] += asked
    if fa.write_text is not None and text is not None:
        for name in (fa.write_text.name, fa.write_text.check):
            if name is not None:
                out[name] += asked
                if fa.write_text.ranged and ranged:
                    out[f"{name}(a range of a str)"] += asked
    if listing.writes_by_text and text is not None:
        writes(text, asked)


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
    def test_each_plant_of_the_hub_fails_by_its_hold(kind: str, tmp_path: Path) -> None:
        """Each plant of one kind the hub's tool makes, alone in a copy of the suite carrying the
        pin, fails the reader by the hold its note names: the case it planted, or a fault of that
        hold, and nothing else."""
        hub = opened()
        cases = hub.root / "conformance" / "cases"
        planted = tmp_path / "planted"
        tool = hub.root / "conformance" / "tools" / "ltr8cases.py"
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
        departs: dict[str, list[str]] = {}
        for number, note in enumerate(notes):
            expected = _expected(note)
            if expected is None:
                departs[note] = ["the reader has no hold of this plant"]
                continue
            failed, words, select = expected
            copy = _one_plant(cases, planted, note, tmp_path / f"copy-{number}")
            shutil.copyfile(hub.root / "PIN", copy / "PIN")
            result = _line_of(open_hub(adapter, copy), select)
            held = _held_by(result, failed, words)
            if held:
                departs[note] = held
        assert not departs, departs

    def test_each_table_of_the_readme_is_held_both_ways(tmp_path: Path) -> None:
        """Each table of the README the reader reads, planted alone in a copy, is a fault of the
        hold that reads it: a row of names dropped is a fault that names it, held to the adapter's
        listing, and every fault names it but a capability's count that the row moves; a figure
        moved is a fault of its figure, and of no other hold."""
        plants = list(_readme_plants(opened()))
        assert len(plants) > 8, [p[0] for p in plants]
        departs: dict[str, list[str]] = {}
        for number, (name, lines, words, row) in enumerate(plants):
            copy = _copy(opened(), tmp_path / f"copy-{number}")
            readme = copy / "conformance" / "cases" / "README.md"
            readme.write_text("\n".join(lines), encoding="utf-8")
            faults = _line_of(open_hub(adapter, copy), _none).faults
            held = [] if any(words[0] in f for f in faults) else [f"no fault of {words[0]!a}"]
            if row is not None:
                held += [
                    f"a fault that names not {row}: {f}"
                    for f in faults
                    if row not in f
                    and not (name == "The formats" and "gives it to all" in f)
                    and not f.startswith(_MARKED)
                ]
            else:
                held += [f"a fault of another hold: {f}" for f in faults if words[0] not in f]
            if held:
                departs[f"{name}: {words[0]}"] = held
        assert not departs, departs

    def test_each_entry_planted_wrong_fails() -> None:
        """Each entry point the reader asks, its answer put to another in the first case that
        asks it, fails that case: no answer is asked and left unjudged."""
        hub = opened()
        survivors = []
        for name, case in sorted(first_asking().items()):
            if name.startswith(("held by no write: ", "set aside: ", "by ")) or name in NOTED:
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
            if not any(d.startswith("the shape asks ") for d in differs):
                survivors.append(f"{member} of {case.id}")
        assert not survivors, survivors

    def test_a_library_refusal_in_place_of_a_caller_s_fails() -> None:
        """A format made with the reader's caller refusals that raises the library's refusals
        fails every refused case it is asked, by that hold."""
        hub = opened()
        refused = [c for c in hub.cases if c.refused is not None and not c.options_refused]
        sample = [c for i, c in enumerate(refused) if i % 97 == 0]
        hub.plant = Plant(caller_as_library=True)
        try:
            judgments = {c.id: judged(hub, c) for c in sample}
        finally:
            hub.plant = Plant()
        if all(fa.protocols is None for fa in adapter.formats.values()):
            return
        assert sample
        held = "the library's refusal, and not the reader's caller refusal"
        passed = [i for i, d in judgments.items() if not any(held in each for each in d)]
        assert not passed, passed

    def test_the_figures_of_the_adapter_are_held() -> None:
        """A run held to figures one off the adapter's has a fault of each, by its name."""
        result = line()
        for name in list(adapter.counts.asked)[:5]:
            wrong = dict(adapter.counts.asked) | {name: adapter.counts.asked[name] + 1}
            counts = type(adapter.counts)(adapter.counts.run, adapter.counts.skipped, wrong)
            faults = figure_faults(counts, result)
            assert faults == [
                f"the run asked {name} {wrong[name] - 1} times, and the adapter states"
                f" {wrong[name]}"
            ], faults
        counts = type(adapter.counts)(adapter.counts.run + 1, adapter.counts.skipped, {})
        assert any("the run judged" in f for f in figure_faults(counts, result))

    def test_the_figures_are_counted_from_the_cases() -> None:
        """The adapter's figures are those a count of the case files makes, asking no entry
        point, but those ``UNCOUNTED`` names, which the run alone holds, and a write of a value
        read, held to be at least its count."""
        found = counted(opened())
        stated = adapter.counts.asked
        writes = {
            name
            for fa in adapter.formats.values()
            if not fa.listing.writes_by_text
            for w in fa.writes
            for name in (w.name, w.check)
            if name is not None
        }
        departs = {
            name: (stated.get(name, 0), found.get(name, 0))
            for name in sorted(set(stated) | set(found))
            if not _uncounted(name)
            and (
                stated.get(name, 0) < found.get(name, 0)
                if name in writes
                else stated.get(name, 0) != found.get(name, 0)
            )
        }
        assert not departs, departs
        cases = sum(1 for _ in _raw_cases(opened()))
        assert adapter.counts.run + sum(adapter.counts.skipped.values()) == cases

    def test_an_allowed_difference_is_judged_both_ways() -> None:
        """Each difference the adapter states fails where the port answers as the hub does, and
        no case it lists is missing."""
        hub = opened()
        ids = {c.id for c in hub.cases}
        assert set(adapter.differences) <= ids
        for name in adapter.differences:
            case = next(c for c in hub.cases if c.id == name)
            assert not judged(hub, case)

    def _uncounted(name: str) -> bool:
        return name.startswith(UNCOUNTED) or name.endswith(" again") or not name

    tests: dict[str, Callable[..., Any]] = {
        name: value for name, value in locals().items() if name.startswith("test_")
    }
    return tests
