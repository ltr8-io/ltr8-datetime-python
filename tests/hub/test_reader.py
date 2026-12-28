"""
The reader's own tests, over the made-up library of ``made_up.py``: each hold of ``suite.py``, and
each of the contract's "A reader's own tests", fails where it is turned off or planted wrong.

One file in every Python port, the same bytes in each (``__init__.py``).
"""

import copy
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from . import made_up
from .made_up import CASES, PIN, adapter, planted, write_hub
from .suite import (
    ABSENT,
    TALLY,
    Case,
    Counts,
    Difference,
    Expected,
    Hub,
    IndexFault,
    Input,
    Line,
    OfRow,
    Outcome,
    Plant,
    PortRefusal,
    _words_faults,
    altered_text,
    bound_of,
    caller_refusal,
    code_point_of_octet,
    export_faults,
    file_text,
    form_fault,
    givens,
    judge_case,
    judged,
    lifted_options,
    marks,
    open_hub,
    partner_of,
    partners_of,
    read_readme,
    refusal_differs,
    run,
    same_json,
    spelling_out_of_bounds,
    within,
)

Cases = dict[str, list[dict[str, Any]]]


def _hub(root: Path, cases: Cases | None = None, **changes: Any) -> Hub:
    write_hub(root, cases)
    return open_hub(adapter(root, **changes), root)


def _line(root: Path, cases: Cases | None = None, **changes: Any) -> Line:
    return run(_hub(root, cases, **changes), figures=False)


def _cases(change: Callable[[Cases], None]) -> Cases:
    changed = copy.deepcopy(CASES)
    change(changed)
    return changed


def _case(cases: Cases, name: str) -> dict[str, Any]:
    return next(c for family in cases.values() for c in family if c["id"] == name)


def _readme(root: Path, change: Callable[[str], str]) -> None:
    path = root / "conformance" / "cases" / "README.md"
    path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")


def test_the_made_up_library_passes(tmp_path: Path) -> None:
    """The control of every test here: the made-up library, as it is, passes its made-up hub."""
    line = _line(tmp_path)
    assert line.ok, line.text()
    assert line.run == line.cases == sum(len(rows) for rows in CASES.values())
    assert line.differences == 1


# 1. Each comparison, tally, builder and entry point has a planted wrong answer that fails.

WRONG_ANSWERS = [
    "index",  # the index
    "reason",  # the reason
    "value",  # the value read
    "write-wrong",  # the text written
    "write-str-wrong",  # the write of a text
    "str-subclass",  # a write that answers no exact str
    "write-kind",  # the kind of a write's refusal
    "writable-lies",  # the check of a write
    "valid-int",  # a read that answers whether, and answers no bool
    "valid-lies",  # the verdict of a read that answers whether
    "try-raises",  # a quiet read that raises
    "quiet-calls-refusal",  # a quiet read that calls the caller's refusal
    "count-missing",  # the count
    "count-wrong",
    "bound-missing",  # the bound
    "octet-index",  # an index of octets counted in code points
    "value-fn-refused",  # a value function called for a text refused
    "value-fn-twice",
    "bool-for-zero",  # a value read that holds a bool for a number
    "limit-bound",  # the figure of a limit
    "check-calls-refusal",  # a check of a write that calls the caller's refusal
    "check-text-calls-refusal",  # a check of a write of a text that calls it
    "write-no-length",  # a write that skips a length
    "why-index",  # why and where, answered as data
    "why-mutable",  # a refusal as data that is not frozen
    "name",  # a format of no text
    "unnamed-mutable",
    "options-class",  # the class of a refusal of options
    "no-difference",  # a difference answered as the hub does
    "index-far",  # an index no loop could reach
    "subclass",  # the class of a refusal
    "foreign",
]


def test_the_planted_answers_are_each_a_fault_of_the_library(tmp_path: Path) -> None:
    """No planted answer is a no-op: each changes an answer of the made-up library."""
    count = made_up.CountFormat()
    assert count.read("12") == made_up.Count(12)
    with planted("index"), pytest.raises(made_up.MadeSyntaxError) as found:
        count.read("1x")
    assert found.value.index == 2


@pytest.mark.parametrize("name", WRONG_ANSWERS)
def test_each_answer_planted_wrong_fails(name: str, tmp_path: Path) -> None:
    with planted(name):
        line = _line(tmp_path)
    assert not line.ok, f"{name} passed"


def test_each_entry_alone_wrong_fails(tmp_path: Path) -> None:
    """Each entry point, its answer alone put to another in the first case that asks it, fails
    that case; and so does each of the reader's own steps and each function of the package."""
    hub = _hub(tmp_path)
    first: dict[str, Case] = {}
    for case in hub.cases:
        judged(hub, case)
        for name in TALLY.case:
            first.setdefault(name, case)
    assert {
        "read(str)",
        "write_value",
        "read back",
        "read again",
        "CountFormat",
        "digit_name",
    } <= set(first)
    survivors = []
    for name, case in sorted(first.items()):

        def flip(member: str, tallied: str, outcome: Outcome, name: str = name) -> Outcome:
            if tallied != name:
                return outcome
            return Outcome(raised=RuntimeError()) if outcome.ok else Outcome(value=object())

        hub.plant = Plant(answer=flip)
        if not judged(hub, case):
            survivors.append(name)
        hub.plant = Plant()
    assert not survivors, survivors


def test_an_entry_left_out_is_a_fault_of_the_reader(tmp_path: Path) -> None:
    """The entry points asked of a case are held to those its shape requires, both ways."""
    hub = _hub(tmp_path)
    case = next(c for c in hub.cases if c.id == "count-reads.a.1")
    for name in (
        "read",
        "try_read",
        "read_str",
        "write",
        "is_writable_value",
        "read back",
        "write_str",
    ):
        hub.plant = Plant(drop=frozenset({name}))
        differs = judge_case(hub, case)
        assert any("the shape asks" in d for d in differs), name
    hub.plant = Plant()
    asks_more = adapter(tmp_path).formats["digit-name"]
    more = replace(asks_more, more_required=lambda case: [])
    hub = _hub(tmp_path, formats={**adapter(tmp_path).formats, "digit-name": more})
    case = next(c for c in hub.cases if c.format == "digit-name")
    assert any("which the shape does not ask" in d for d in judge_case(hub, case))


def test_the_figures_of_a_run_are_held_exactly(tmp_path: Path) -> None:
    clean = _line(tmp_path)
    counts = Counts(clean.run, dict(clean.skipped), dict(clean.asked))
    hub = _hub(tmp_path, counts=counts)
    assert run(hub).ok
    for name in sorted(counts.asked)[:: max(1, len(counts.asked) // 12)]:
        wrong = Counts(counts.run, counts.skipped, {**counts.asked, name: counts.asked[name] - 1})
        assert not run(_hub(tmp_path, counts=wrong)).ok, name
    assert not run(_hub(tmp_path, counts=replace(counts, run=counts.run + 1))).ok
    assert not run(_hub(tmp_path, counts=replace(counts, asked={**counts.asked, "more": 1}))).ok


# 2. The README is read, not restated, and held to the listing both ways; the pin.


@pytest.mark.parametrize(
    ("planted_readme", "why"),
    [
        (lambda t: t.replace("version 3 of", "version 2 of"), "another version"),
        (
            lambda t: t.replace("The cases are written to version 3 of the case format.\n", ""),
            "no version",
        ),
        (lambda t: t.replace("| `octets` | 2 |", "| `octets` | 3 |"), "a capability's count"),
        (lambda t: t.replace("| `words` | 6 |", ""), "a capability's row"),
        (
            lambda t: t.replace("| [`words`](words.json) | 6 |", "| [`words`](words.json) | 5 |"),
            "a family's count",
        ),
        (lambda t: t.replace("| Total | 37 |", "| Total | 36 |"), "the total"),
        (lambda t: t.replace("| `count` | 8 | 64 |", "| `count` | 8 | 63 |"), "a ceiling"),
        (lambda t: t.replace("| `count` | 8 | 64 |", ""), "no ceiling of a max_length"),
        (lambda t: t.replace("| a count | 2^31 - 1 |", "| a count | many |"), "a limit's bound"),
        (
            lambda t: t.replace(
                "| `RANGE` | `count` | a count past", "| `RANGE` | `word` | a count past"
            ),
            "a writer's reason's formats",
        ),
        (
            lambda t: t.replace("| `EMPTY` | `count`, `word` |", "| `EMPTY` | `count` |"),
            "a reason's formats",
        ),
        (
            lambda t: t.replace(
                "| `EMPTY` | `count`, `word` |",
                "| `EMPTY` | `count`, `word` |\n| `EXTRA` | `count` |",
            ),
            "a reason the listing lacks",
        ),
        (lambda t: t.replace("| `max` | `count` | a count |\n", ""), "an option's row"),
        (
            lambda t: t.replace("| `word` | ASCII lower-case letters | `word` |\n", ""),
            "a format's row",
        ),
        (
            lambda t: t.replace(
                "| `max_digits` | `count` | `CHARACTER` |", "| `max_digits` | `count` | `OTHER` |"
            ),
            "a digit bound's reason",
        ),
        (
            lambda t: t.replace("| `allow_plus` | `count` |\n", "| `allow_plus` | `word` |\n"),
            "a writer's option",
        ),
        (lambda t: t.replace("<!-- common: end -->\n", ""), "the contract's markers"),
        (lambda t: t + "\n## The formats\n", "a heading twice"),
    ],
)
def test_the_readme_is_read_and_held_to_the_listing_both_ways(
    planted_readme: Callable[[str], str], why: str, tmp_path: Path
) -> None:
    write_hub(tmp_path)
    _readme(tmp_path, planted_readme)
    hub = open_hub(adapter(tmp_path), tmp_path)
    line = run(hub, figures=False)
    assert not line.ok, why


def test_the_listing_is_held_to_the_readme_both_ways(tmp_path: Path) -> None:
    formats = adapter(tmp_path).formats
    count = formats["count"]
    more = replace(count.listing, reasons={**count.listing.reasons, "UNTABLED": True})
    assert _hub(tmp_path, formats={**formats, "count": replace(count, listing=more)}).faults
    # A name the README states in prose, placed under the section that names it, is no fault of the
    # tables; placed under one that names it not, it is.
    write_hub(tmp_path)
    _readme(
        tmp_path, lambda t: t.replace("## The options\n", "## The options\n\n`UNTABLED` too.\n")
    )
    stated = adapter(
        tmp_path,
        formats={**formats, "count": replace(count, listing=more)},
        uncased={"count": {"UNTABLED": "prose"}, "word": {}},
    )
    assert not open_hub(
        replace(stated, untabled={"reason UNTABLED": "The options"}), tmp_path
    ).faults
    assert open_hub(replace(stated, untabled={"reason UNTABLED": "The formats"}), tmp_path).faults
    # A name a listing gives that no case of its format states is a fault, but where the adapter
    # says why no case can.
    fewer = _cases(lambda c: c["count-options"].remove(_case(c, "count-options.max.1")))
    fewer["count-writes"].remove(_case(fewer, "count-writes.w.4"))
    assert any("no case of it states" in f for f in _hub(tmp_path, fewer).faults)
    assert not _hub(tmp_path, fewer, uncased={"count": {"max": "made up"}, "word": {}}).faults


def test_a_checkout_at_another_commit_or_none_is_a_fault(tmp_path: Path) -> None:
    write_hub(tmp_path, pin="2" * 40)
    assert any("is at 2222" in f for f in open_hub(adapter(tmp_path), tmp_path).faults)
    (tmp_path / "PIN").unlink()
    assert any("states no commit" in f for f in open_hub(adapter(tmp_path), tmp_path).faults)


def test_the_environment_names_the_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_hub(tmp_path / "there")
    made = adapter(tmp_path / "here")
    monkeypatch.setenv(made.variable, str(tmp_path / "there"))
    assert made.variable == "LTR8_HUB_MADE_UP"
    assert not open_hub(made).faults
    monkeypatch.delenv(made.variable)
    assert open_hub(made).faults


def test_the_readme_s_sections_are_held_by_the_entry_point_every_test_uses(tmp_path: Path) -> None:
    write_hub(tmp_path)
    _readme(tmp_path, lambda t: t.replace("| Total | 37 |", "| Total | 1 |"))
    line = run(open_hub(adapter(tmp_path), tmp_path), figures=False)
    assert any("total" in f for f in line.faults)


def test_the_readme_s_figures_are_read_as_the_hub_s_tool_reads_them() -> None:
    assert bound_of("2^63 - 1") == (2**63 - 1, 2**63 - 1)
    assert bound_of("nine digits") == (9, 9)
    assert bound_of("-6176 to 6144") == (-6176, 6144)
    assert bound_of("-2^63 to 2^63 - 1") == (-(2**63), 2**63 - 1)
    assert bound_of("many") is None
    assert bound_of("9 to 1") is None


# 3. A refusal held whole.


@pytest.mark.parametrize(
    "name",
    [
        "subclass",
        "foreign",
        "cause-host",
        "context",
        "cause-library-leak",
        "count-missing",
        "bound-missing",
    ],
)
def test_a_refusal_is_held_whole(name: str, tmp_path: Path) -> None:
    with planted(name):
        assert not _line(tmp_path).ok, name


def test_a_library_cause_is_held_as_a_refusal_in_turn(tmp_path: Path) -> None:
    with planted("cause-library"):
        line = _line(tmp_path)
    assert line.ok, line.text()


def test_the_adapter_s_reading_of_a_refusal_is_held_to_its_class(tmp_path: Path) -> None:
    def misread(thrown: BaseException) -> PortRefusal | None:
        read = made_up._refusal(thrown)
        return (
            None
            if read is None
            else replace(read, kind="limit" if read.kind == "syntax" else read.kind)
        )

    assert not _line(tmp_path, refusal=misread).ok

    def other_index(thrown: BaseException) -> PortRefusal | None:
        read = made_up._refusal(thrown)
        return None if read is None or read.index is None else replace(read, index=read.index - 1)

    line = _line(tmp_path, refusal=other_index)
    assert any("the error holds" in d for ds in line.failed.values() for d in ds)


def test_a_refusal_of_no_module_of_the_library_fails(tmp_path: Path) -> None:
    classes = {**adapter(tmp_path).refusal_classes, "syntax": (made_up.MadeSyntaxError, ValueError)}

    def read(thrown: BaseException) -> PortRefusal | None:
        if type(thrown) is ValueError:
            return PortRefusal("syntax", "CHARACTER", index=1)
        return made_up._refusal(thrown)

    with planted("foreign"):
        line = _line(tmp_path, refusal_classes=classes, refusal=read)
    assert any("no module of the library" in d for ds in line.failed.values() for d in ds)


def test_refusal_differs_holds_each_part() -> None:
    port = PortRefusal("constraint", "MAX_LENGTH", count=9, bound=8)
    assert (
        refusal_differs(
            port, Expected("constraint", "max_length", None, ("is", 9), (8,), True), None
        )
        is None
    )
    assert refusal_differs(port, Expected("constraint", "max_length", None, ("is", 8), (8,)), None)
    assert refusal_differs(port, Expected("constraint", "max_length", None, ("is", 9), (7,)), None)
    assert refusal_differs(port, Expected("constraint", "min_length", None, ("is", 9)), None)
    assert refusal_differs(port, Expected("syntax", "MAX_LENGTH"), None)
    assert refusal_differs(
        replace(port, count=None), Expected("constraint", "max_length", None, ("is", 9)), None
    )
    assert refusal_differs(port, Expected("constraint", "max_length", None, ("absent",)), None)
    assert (
        refusal_differs(
            port, Expected("constraint", "max_length", None, ("breaks", "max_length", 8)), None
        )
        is None
    )
    assert refusal_differs(
        port, Expected("constraint", "max_length", None, ("breaks", "max_length", 9)), None
    )
    assert refusal_differs(
        replace(port, bound=None),
        Expected("constraint", "max_length", None, ("is", 9), (8,), True),
        None,
    )
    syntax = PortRefusal("syntax", "CHARACTER", index=3)
    assert refusal_differs(syntax, Expected("syntax", "CHARACTER", 3), None) is None
    assert refusal_differs(syntax, Expected("syntax", "CHARACTER", 2), None)
    assert refusal_differs(syntax, Expected("syntax", "CHARACTER", None), None)
    assert refusal_differs(replace(syntax, index=None), Expected("syntax", "CHARACTER", 3), None)
    assert refusal_differs(syntax, Expected("syntax", "CHARACTER", ABSENT), None) is None
    assert refusal_differs(syntax, Expected("syntax", "CHARACTER", 3), "read")


# 4. A refusal holds nothing of the input.

LEAKS = [
    "leak-message",
    "leak-args",
    "leak-attribute",
    "leak-property",
    "leak-method",
    "leak-note",
    "leak-char",
    "message-varies",
]


@pytest.mark.parametrize("name", LEAKS)
def test_a_refusal_holds_nothing_of_the_input(name: str, tmp_path: Path) -> None:
    with planted(name):
        line = _line(tmp_path)
    assert not line.ok, name
    assert any("refusal" in d for ds in line.failed.values() for d in ds), line.text()


def test_a_member_the_adapter_lists_for_no_refusal_fails(tmp_path: Path) -> None:
    fields = {k: v for k, v in adapter(tmp_path).refusal_fields.items() if k != "index"}
    line = _line(tmp_path, refusal_fields=fields)
    assert any("lists for no refusal" in d for ds in line.failed.values() for d in ds)
    fields = {**adapter(tmp_path).refusal_fields, "reason": "figure"}
    assert not _line(tmp_path, refusal_fields=fields).ok


def test_a_figure_of_the_refusal_is_no_leak_of_the_text() -> None:
    """A text that is the figure the refusal carries is set aside by whole equality alone; a
    string the options state, by a message the same for the text altered."""
    given = Input((("123", "the whole text"),), frozenset(), "{}", frozenset({"123"}))
    assert not _words_faults("message", "bound 123", given, False)
    assert _words_faults("message", "bound 123", replace(given, figures=frozenset({"12"})), False)
    stated = replace(given, figures=frozenset(), stated='{"max": "123"}')
    assert _words_faults("message", "max 123", stated, False)
    assert not _words_faults("message", "max 123", stated, True)
    lone = Input((), frozenset({"\u00e9"}), "{}", frozenset())
    assert _words_faults("message", "at \u00e9", lone, False)
    assert _words_faults("message", "at \\xe9", lone, False)
    assert not _words_faults("message", "at 1", lone, False)


def test_a_write_s_refusal_holds_nothing_of_the_text_it_would_write(tmp_path: Path) -> None:
    with planted("write-leak"):
        line = _line(tmp_path)
    assert "count-writes.w.3" in line.failed, line.text()


def test_altered_text_moves_the_last_letter_past_the_index() -> None:
    assert altered_text("1x", 0) == "1y"
    assert altered_text("19", 0) == "10"
    assert altered_text("1x", 1) is None
    assert altered_text("1\u00e9", 0) is None


def test_a_write_s_refusal_holds_nothing_of_the_value(tmp_path: Path) -> None:
    with planted("leak-value"):
        line = _line(tmp_path)
    assert "words.v.2" in line.failed, line.text()
    # The strings an adapter names as caller text alone are held, and the others noted.
    word = adapter(tmp_path).formats["word"]
    narrowed = replace(word, value_texts=lambda case, fields: [])
    with planted("leak-value"):
        line = _line(tmp_path, formats={**adapter(tmp_path).formats, "word": narrowed})
    assert "words.v.2" not in line.failed
    assert any("set aside" in n and "Hidden" in n for n in line.notes)
    wrong = replace(word, value_texts=lambda case, fields: ["not of the value"])
    assert not _line(tmp_path, formats={**adapter(tmp_path).formats, "word": wrong}).ok


# 5. A caller's refusal held to what the library hands it.


@pytest.mark.parametrize(
    "name", ["handed-copy", "handed-unclamped", "handed-fmt", "caller-ignored"]
)
def test_a_caller_refusal_is_held_to_what_it_was_handed(name: str, tmp_path: Path) -> None:
    with planted(name):
        assert not _line(tmp_path).ok, name


def test_a_caller_refusal_raised_as_the_library_s_fails(tmp_path: Path) -> None:
    hub = _hub(tmp_path)
    hub.plant = Plant(caller_as_library=True)
    assert not run(hub, figures=False).ok


def test_a_caller_refusal_has_each_method_of_its_protocol() -> None:
    made = caller_refusal(made_up.CountFormat.ReadRefusal, "read")
    error = made.syntax("t", 0, 1, None, "CHARACTER", 0)
    assert error.handed == {
        "text": "t",
        "pos": 0,
        "endpos": 1,
        "fmt": None,
        "reason": "CHARACTER",
        "index": 0,
    }
    assert isinstance(made.length("t", 0, 1, None, "MAX_LENGTH"), TypeError)


# 6. A spelling out of bounds, and the read back of written as a value.


def test_a_spelling_out_of_bounds_and_the_read_back(tmp_path: Path) -> None:
    hub = _hub(tmp_path)
    case = next(c for c in hub.cases if c.id == "count-options.spelt.1")
    spelling = spelling_out_of_bounds(hub, case)
    assert spelling is not None
    assert spelling.broken == (("min_length", True),)
    assert lifted_options(hub, case, spelling) == {"allow_plus": True, "max_length": 5}
    with planted("write-no-length"):
        assert "count-options.spelt.1" in _line(tmp_path).failed
    hub.plant = Plant(drop=frozenset({"read back"}))
    assert judge_case(hub, case)
    hub.plant = Plant()
    # A max_length broken by its default is lifted to the ceiling, and past the ceiling nothing is
    # lifted.
    unset = replace(case, options={"allow_plus": True}, written="123456789")
    spelt = spelling_out_of_bounds(hub, unset)
    assert spelt is not None
    assert lifted_options(hub, unset, spelt) == {
        "allow_plus": True,
        "max_length": 64,
    }
    past = replace(case, options={"allow_plus": True}, written="1" * 65)
    spelt = spelling_out_of_bounds(hub, past)
    assert spelt is not None
    assert spelt.past_ceiling
    assert lifted_options(hub, past, spelt) is None


def test_the_read_back_is_held_as_a_value(tmp_path: Path) -> None:
    hub = _hub(tmp_path)
    case = next(c for c in hub.cases if c.id == "count-reads.a.1")

    def other(member: str, tallied: str, outcome: Outcome) -> Outcome:
        return Outcome(value=made_up.Count(13)) if tallied == "read back" else outcome

    hub.plant = Plant(answer=other)
    assert any("read back as" in d for d in judge_case(hub, case))


# 7. The hub's plants, which hub_tests.py runs over a port's suite; here, the faults of a file.


def _faulted(root: Path, change: Callable[[Cases], None]) -> list[str]:
    hub = _hub(root, _cases(change))
    return hub.faults + [f for family in hub.families for f in family.faults]


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (lambda c: _case(c, "count-reads.a.1").update(extra=1), "a key the contract does not name"),
        (lambda c: _case(c, "count-reads.a.1").pop("written"), "a key required missing"),
        (lambda c: _case(c, "count-reads.a.1").update(octets="31"), "two subjects"),
        (
            lambda c: _case(c, "count-reads.a.1").update(refused={"reason": "EMPTY", "index": 0}),
            "two answers",
        ),
        (lambda c: _case(c, "count-reads.a.1").update(id="other.1"), "an id of another family"),
        (lambda c: _case(c, "count-reads.a.2").update(id="count-reads.a.1"), "an id twice"),
        (
            lambda c: _case(c, "count-reads.a.1").update(accepted={"n": 1.5}),
            "a number that is no integer",
        ),
        (
            lambda c: _case(c, "count-reads.a.1").update(accepted={"n": 2**53}),
            "a number past 2^53 - 1",
        ),
        (lambda c: _case(c, "count-reads.a.1").update(accepted=None), "a null"),
        (
            lambda c: _case(c, "count-reads.a.1").update(input="1\ud800"),
            "a string with a lone surrogate",
        ),
        (
            lambda c: _case(c, "count-reads.lone.1").update(input=[55, 56]),
            "code points of no lone surrogate",
        ),
        (lambda c: _case(c, "count-reads.octets.1").update(octets="31FF32"), "upper-case octets"),
        (lambda c: _case(c, "count-reads.octets.1").update(octets="3132"), "octets that are UTF-8"),
        (lambda c: _case(c, "count-reads.a.1").update(format="other"), "a format no listing has"),
        (
            lambda c: _case(c, "count-reads.a.1").update(options={"other": 1}),
            "an option no listing has",
        ),
        (
            lambda c: _case(c, "count-reads.r.1").update(refused={"reason": "OTHER", "index": 1}),
            "a reason no listing has",
        ),
        (
            lambda c: _case(c, "count-reads.r.1").update(refused={"reason": "CHARACTER"}),
            "a reason of an index without one",
        ),
        (
            lambda c: _case(c, "count-reads.r.1").update(
                refused={"reason": "CHARACTER", "index": 9}
            ),
            "an index past the text",
        ),
        (
            lambda c: _case(c, "count-reads.r.1").update(
                refused={"reason": "NEGATIVE", "index": 0}
            ),
            "a writer's reason beside input",
        ),
        (
            lambda c: _case(c, "count-options.max.1").update(
                refused={"constraint": "max", "count": 2}
            ),
            "a count beside no length",
        ),
        (
            lambda c: _case(c, "count-options.long.1").update(refused={"constraint": "max_length"}),
            "a length without a count",
        ),
        (
            lambda c: _case(c, "count-options.max.1").update(options=None),
            "a constraint not in force",
        ),
        (
            lambda c: _case(c, "count-reads.a.1").update(options={"max_length": 65}),
            "a max_length past its ceiling beside a subject",
        ),
        (
            lambda c: _case(c, "count-options.bad.1").update(
                refused={"options": True, "reason": "X"}
            ),
            "a refusal of options holding more",
        ),
        (
            lambda c: _case(c, "count-writes.w.1").update(value={"n": 5}, accepted={"n": 5}),
            "a value beside accepted",
        ),
        (
            lambda c: _case(c, "digit-names.n.1").update(input="1"),
            "a text of a format that reads none",
        ),
        (lambda c: c["words"].clear(), "a family the README counts otherwise"),
    ],
)
def test_the_suite_s_faults_are_found(
    change: Callable[[Cases], None], why: str, tmp_path: Path
) -> None:
    assert _faulted(tmp_path, change), why


@pytest.mark.parametrize(
    ("plant", "why"),
    [
        (lambda t: t.replace('"id": ', '"id":  ', 1), "a second space"),
        (
            lambda t: t.replace(
                '{"id": "count-reads.a.1", "format": "count"',
                '{"format": "count", "id": "count-reads.a.1"',
                1,
            ),
            "keys out of order",
        ),
        (
            lambda t: t.replace(
                '"about": "The made-up count-reads."',
                '"about": "The made-up count-reads\u00e9."',
                1,
            ),
            "a byte beyond ASCII",
        ),
        (lambda t: "\ufeff" + t, "a byte order mark"),
        (lambda t: t.replace("]}\n", "]}"), "no last line feed"),
        (
            lambda t: t.replace(
                '{"id": "count-reads.a.1"', '{"id": "count-reads.a.1", "id": "count-reads.a.1"', 1
            ),
            "a key twice",
        ),
        (lambda t: t.replace('"n": 12}', '"n": NaN}', 1), "a constant of no JSON"),
        (
            lambda t: t.replace('"family": "count-reads"', '"family": "other"', 1),
            "a family not the file's",
        ),
        (
            lambda t: t.replace('"about": "The made-up count-reads."', '"about": "no sentence"', 1),
            "an about that is no sentence",
        ),
    ],
)
def test_the_layout_of_a_file_is_held(
    plant: Callable[[str], str], why: str, tmp_path: Path
) -> None:
    write_hub(tmp_path)
    path = tmp_path / "conformance" / "cases" / "count-reads.json"
    path.write_bytes(plant(path.read_text(encoding="ascii")).encode("utf-8"))
    hub = open_hub(adapter(tmp_path), tmp_path)
    assert any(f for family in hub.families for f in family.faults), why


def test_the_directory_is_held(tmp_path: Path) -> None:
    write_hub(tmp_path)
    cases = tmp_path / "conformance" / "cases"
    (cases / "link.json").symlink_to(cases / "words.json")
    assert any("no regular file" in f for f in open_hub(adapter(tmp_path), tmp_path).faults)
    for path in cases.glob("*.json"):
        path.unlink()
    assert any("no file" in f for f in open_hub(adapter(tmp_path), tmp_path).faults)
    empty: Cases = {name: [] for name in CASES}
    hub = _hub(tmp_path / "empty", empty)
    assert any("no case" in f for f in hub.faults)


def test_the_layout_is_the_contract_s() -> None:
    text = file_text(
        "f",
        "A.",
        [{"id": "f.1", "format": "x", "input": "\u00e9", "refused": {"index": 0, "reason": "R"}}],
    )
    assert (
        text == '{"family": "f", "about": "A.", "cases": [\n'
        '{"id": "f.1", "format": "x", "input": "\\u00e9", "refused": {"reason": "R", "index": 0}}\n'
        "]}\n"
    )


# 8. An allowed difference, held both ways.


def test_an_allowed_difference_is_held_both_ways(tmp_path: Path) -> None:
    assert "count-reads.differs.1" in _line(tmp_path, differences={}).failed
    wrong = {"count-reads.differs.1": Difference("made up", {"accepted": {"n": 8}, "written": "8"})}
    assert "count-reads.differs.1" in _line(tmp_path, differences=wrong).failed
    with planted("no-difference"):
        line = _line(tmp_path)
    assert any("as the hub does" in d for d in line.failed["count-reads.differs.1"])
    unknown = {
        "count-reads.none": Difference("made up", {"refused": {"reason": "EMPTY", "index": 0}})
    }
    assert any("no such case" in f for f in _line(tmp_path, differences=unknown).faults)


# 9. Octets: each form held to be what it says.


def test_each_form_of_octets_is_asked_and_held(tmp_path: Path) -> None:
    hub = _hub(tmp_path)
    fa = hub.adapter.formats["count"]
    case = next(c for c in hub.cases if c.id == "count-reads.octets.1")
    kinds = [g.kind for g in givens(case, fa)]
    assert kinds == [
        "bytes",
        "bytearray",
        "memoryview",
        "a memoryview of a part",
        "a bytes whose methods lie",
        "a range of bytes",
        "a range of a bytearray",
        "a range of a memoryview",
    ]
    text = next(c for c in hub.cases if c.id == "count-reads.r.5")
    assert [g.kind for g in givens(text, fa)][:2] == ["str", "a range of a str"]
    assert len(givens(text, fa)) == 10
    lone = next(c for c in hub.cases if c.id == "count-reads.lone.1")
    assert [g.kind for g in givens(lone, fa)] == ["str", "a range of a str"]
    for given in givens(case, fa):
        assert form_fault(given, case.octets, None) is None, given.kind
    wrong = replace(givens(case, fa)[1], text=b"\x31\xff\x32")
    assert form_fault(wrong, case.octets, None)
    plain = replace(givens(case, fa)[5], text=b"a" + (case.octets or b"") + b"b", pos=1, endpos=4)
    assert form_fault(plain, case.octets, None)
    lying = givens(case, fa)[4]
    assert form_fault(replace(lying, of=bytes), case.octets, None) == (
        "the form a bytes whose methods lie is a LyingBytes"
    )


def test_a_value_compared_holds_a_bool_apart_from_a_number() -> None:
    assert same_json({"n": 0, "a": [1, "x"]}, {"a": [1, "x"], "n": 0})
    assert not same_json(False, 0)
    assert not same_json(1, True)
    assert not same_json({"n": False}, {"n": 0})
    assert not same_json([1], [True])
    assert not same_json(1, 1.0)


@pytest.mark.parametrize(
    "name", ["keeps-view", "uses-methods", "ignores-pos", "past-end", "octet-index"]
)
def test_a_read_of_each_form_that_misreads_it_fails(name: str, tmp_path: Path) -> None:
    with planted(name):
        line = _line(tmp_path)
    assert not line.ok, name


def test_an_index_of_octets_is_mapped_to_a_code_point_or_faulted() -> None:
    assert code_point_of_octet("a\u00e9b", 3) == 2
    with pytest.raises(IndexFault, match="inside a character"):
        code_point_of_octet("a\u00e9b", 2)
    with pytest.raises(IndexFault, match="past the text"):
        code_point_of_octet("ab", 10**12)
    assert within(5, 3, 4) == 2
    for outside in (2, 8, True, 3.0):
        with pytest.raises(IndexFault, match="outside 3 to 7"):
            within(outside, 3, 4)


def test_a_fault_of_the_library_fails_a_case_by_name(tmp_path: Path) -> None:
    """No loop of the reader advances by an answer of the library: an index past every text fails
    the case it is of, and the run ends."""
    with planted("index-far"):
        line = _line(tmp_path)
    assert "count-reads.r.1" in line.failed
    assert line.run == line.cases


# 10. A library that is no set of formats.


@pytest.mark.parametrize("name", ["name", "unnamed-mutable", "why-index", "why-mutable"])
def test_a_format_of_no_text_and_a_refusal_as_data(name: str, tmp_path: Path) -> None:
    with planted(name):
        assert not _line(tmp_path).ok, name


# The contract's other proofs.


def test_the_names_are_held_to_the_surface_both_ways(tmp_path: Path) -> None:
    hub = _hub(tmp_path)
    line = run(hub, figures=False)
    assert not export_faults(hub, line)
    fewer = {k: v for k, v in hub.adapter.set_aside.items() if k != "Word"}
    assert any(
        "Word" in f
        for f in export_faults(replace(hub, adapter=replace(hub.adapter, set_aside=fewer)), line)
    )
    more = {**hub.adapter.set_aside, "Absent": "made up"}
    assert any(
        "Absent" in f
        for f in export_faults(replace(hub, adapter=replace(hub.adapter, set_aside=more)), line)
    )
    count = hub.adapter.formats["count"]
    less = replace(count, unasked={k: v for k, v in count.unasked.items() if k != "STANDARD"})
    formats = {**hub.adapter.formats, "count": less}
    assert any(
        "STANDARD" in f
        for f in export_faults(replace(hub, adapter=replace(hub.adapter, formats=formats)), line)
    )
    extra = replace(count, unasked={**count.unasked, "absent": "made up"})
    formats = {**hub.adapter.formats, "count": extra}
    assert any(
        "absent" in f
        for f in export_faults(replace(hub, adapter=replace(hub.adapter, formats=formats)), line)
    )
    asked = replace(count, unasked={**count.unasked, "read": "made up"})
    formats = {**hub.adapter.formats, "count": asked}
    assert any(
        "asks it" in f
        for f in export_faults(replace(hub, adapter=replace(hub.adapter, formats=formats)), line)
    )


def test_a_declaration_skips_exactly_its_cases_and_one_of_no_case_fails(tmp_path: Path) -> None:
    line = _line(tmp_path, declared={"octets": "made up"})
    assert line.skipped == {"octets": 2}
    assert line.ok
    assert line.run == line.cases - 2
    assert not _line(tmp_path, declared={"absent": "made up"}).ok
    with planted("write-kind"):
        assert _line(tmp_path, declared={"write_reasons": "made up"}).ok
    with planted("count-wrong"):
        assert _line(tmp_path, declared={"count": "made up"}).ok


def test_the_capabilities_a_case_marks(tmp_path: Path) -> None:
    hub = _hub(tmp_path)
    by_id = {c.id: c for c in hub.cases}
    assert marks(hub, by_id["count-reads.octets.1"]) == {"octets"}
    assert marks(hub, by_id["count-reads.lone.1"]) == {"lone_surrogates"}
    assert marks(hub, by_id["count-writes.w.2"]) == {"NEGATIVE", "write_reasons"}
    assert marks(hub, by_id["count-writes.w.4"]) == {"write_options", "write_reasons"}
    assert marks(hub, by_id["count-options.long.1"]) == {"count"}
    assert marks(hub, by_id["words.a.1"]) == {"words"}


def test_the_partner_of_a_bound_of_exact_value(tmp_path: Path) -> None:
    hub = _hub(tmp_path)
    assert hub.readme is not None
    hub.readme = replace(hub.readme, exact_bounds=(OfRow("max", ("count",)),))
    accepted = Case("f.1", "count", {"max": 5}, "12", accepted={"n": 12}, written="12")
    partner = Case("f.2", "count", {"max": 5}, "12", refused={"constraint": "max"})
    other_options = Case("f.3", "count", {"max": 6}, "12", refused={"constraint": "max"})
    other_format = Case("f.4", "word", {"max": 5}, "12", refused={"constraint": "max"})
    hub.families[0].cases = [accepted, other_options, other_format]
    hub.partners = partners_of(hub)
    assert partner_of(hub, accepted, "max") is None
    hub.families[0].cases.append(partner)
    hub.partners = partners_of(hub)
    assert partner_of(hub, accepted, "max") is partner
    itself = Case("f.5", "count", {"max": 5}, "13", refused={"constraint": "max"}, written="13")
    hub.families[0].cases = [itself]
    hub.partners = partners_of(hub)
    assert partner_of(hub, itself, "max") is None


def test_no_test_is_skipped(pytester: pytest.Pytester) -> None:
    """A skip is a failure in every port (``tests/conftest.py``)."""
    conftest = Path(__file__).resolve().parent.parent / "conftest.py"
    pytester.makeconftest(conftest.read_text(encoding="utf-8"))
    pytester.makepyfile("import pytest\n\ndef test_skips():\n    pytest.skip('made up')\n")
    result = pytester.runpytest("-p", "no:cacheprovider")
    assert result.ret != 0


def test_the_readme_reader_reads_the_made_up_readme() -> None:
    read = read_readme(made_up.readme_text(CASES))
    assert not isinstance(read, list), read
    assert read.version == 3
    assert [r.name for r in read.writer_reasons] == ["NEGATIVE", "RANGE"]
    assert read.limits[0].low == read.limits[0].high == 2**31 - 1
    assert read.lengths[0].default == 8
    assert read.lengths[0].ceiling == 64
    assert read.capabilities["octets"] == 2
    assert read.total == 37
    assert read.tabled["format"] == {"count", "word", "digit-name"}
    assert isinstance(read_readme(None), list)
    assert PIN == made_up.PIN
