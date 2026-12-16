"""
The project's conformance suite, the hub's ``conformance/cases/`` at the commit ``SUITE_PIN`` names,
which ``scripts/fetch-suite.sh`` brings into ``.suite/``.

``run_suite`` asks every case of a suite of the library and reports what it asked and what failed.
The test of the real suite and the tests that plant a wrong answer both go through it. A suite that
is not fetched, or is of another commit, fails. ``LTR8_HUB_DATETIME`` names a checkout of the hub to
read in place of ``.suite/``, so that a change of the suite is tried before the pin moves, and a
copy with wrong answers planted in it is shown to fail.
"""

import ast
import os
import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from ltr8.datetime import (
    Date,
    DateParser,
    DateTimeConstraintError,
    DateTimeLimitError,
    DateTimeSyntaxError,
    Duration,
    DurationParser,
    OffsetDateTime,
    OffsetDateTimeParser,
    OffsetTime,
    OffsetTimeParser,
    Period,
    PeriodParser,
    SpanConstraintError,
    SpanLimitError,
    SpanSyntaxError,
)
from tests import LONE
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Family,
    Format,
    NoParser,
    Refused,
    Shape,
    Written,
    read_suite,
)

ROOT = Path(__file__).resolve().parent.parent

# The cases of each file at the commit pinned, from the hub's table of the families, so that a
# moved pin shows what it brings.
FAMILIES = {
    "choice-duration-forms.json": 16,
    "choice-fraction-length.json": 22,
    "choice-leap-second.json": 11,
    "choice-length-limit.json": 200,
    "choice-span-range.json": 29,
    "choice-writing.json": 46,
    "choice-z-reading.json": 812,
    "date-fields.json": 428,
    "date-grammar.json": 122,
    "date-time-grammar.json": 192,
    "duration-grammar.json": 375,
    "duration-values.json": 43,
    "first-fault.json": 35,
    "fractions.json": 108,
    "host-patterns.json": 322,
    "host-values.json": 328,
    "module-tables.json": 98,
    "octets.json": 444,
    "offsets.json": 72,
    "options.json": 513,
    "period-grammar.json": 158,
    "period-values.json": 22,
    "rfc-examples.json": 9,
    "sampled.json": 399,
    "time-fields.json": 99,
    "time-grammar.json": 461,
}
TOTAL = 5_364
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {
    "octets": 488,
    "lone_surrogates": 20,
    "YEAR": 8,
    "MAGNITUDE": 4,
    "MONTHS_RANGE": 2,
}
# The port reads a ``str`` alone, and a ``bytes`` text is a ``TypeError``: it lacks ``octets``. Its
# values refuse in their making a year outside 0000 to 9999, a duration past 2^63 - 1 nanoseconds
# and a period past 32 bits of months, so the cases that write such a value ask nothing of a writer:
# it lacks ``YEAR``, ``MAGNITUDE`` and ``MONTHS_RANGE`` (``test_values.py`` makes each such value
# and finds the making refuse it). A ``str`` holds a lone surrogate, so it asks those.
DECLARED: frozenset[str] = frozenset({"octets", "YEAR", "MAGNITUDE", "MONTHS_RANGE"})
SKIPPED = {"octets": 488, "YEAR": 8, "MAGNITUDE": 4, "MONTHS_RANGE": 2}
# The cases that state an option below 0, which an unsigned integer could not hold. This port holds
# them, and refuses each.
BELOW_ZERO = {
    "choice-length-limit.duration.refused.1",
    "choice-length-limit.duration.refused.2",
    "choice-length-limit.period.refused.1",
    "choice-length-limit.period.refused.2",
    "options.time.124",
    "options.date-time.77",
    "options.duration.147",
}
FORMATS_OF_THE_SUITE = {
    "date": 872,
    "time": 1_549,
    "date-time": 1_283,
    "duration": 1_061,
    "period": 599,
}
# The cases that read a text to a value and write it, by format, and the cases that write a value.
ACCEPTED = {"date": 310, "time": 471, "date-time": 438, "duration": 229, "period": 117}
VALUES_WRITTEN = 148

# What the hub's README says of the formats.

_LARGEST = 2**53 - 1
_DATE_TIME_REASONS = {
    "DIGIT": True,
    "SEPARATOR": True,
    "OFFSET": True,
    "END": True,
    "TRAILING": True,
    "FRACTION_LENGTH": True,
    "MONTH": True,
    "DAY": True,
    "HOUR": True,
    "MINUTE": True,
    "SECOND": True,
    "LEAP_SECOND": True,
    "OFFSET_HOUR": True,
    "OFFSET_MINUTE": True,
    # The writer's: a value has no position.
    "YEAR": False,
}
_SPAN_REASONS = {
    "DIGIT": True,
    "DESIGNATOR": True,
    "COMPONENT": True,
    "ORDER": True,
    "END": True,
    "TRAILING": True,
    "EMPTY": True,
    "FRACTION_LENGTH": True,
    "MAGNITUDE": True,
    "MONTHS_RANGE": True,
}
BOUNDS = ("min", "exclusive_min", "max", "exclusive_max")
VALUE_OPTIONS = (*BOUNDS, "fraction_digits", "multiple_of")


def _is_int(value: Any) -> bool:
    return type(value) is int and abs(value) <= _LARGEST


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and not any(0xD800 <= ord(c) < 0xE000 for c in value)


def _fields(**kinds: Callable[[Any], bool]) -> Shape:
    def shape(value: Any) -> bool:
        return (
            isinstance(value, dict)
            and value.keys() == kinds.keys()
            and all(kind(value[name]) for name, kind in kinds.items())
        )

    return shape


def _bool(value: Any) -> bool:
    return type(value) is bool


def _count(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"-?(0|[1-9][0-9]*)", value) is not None


_DATE = {"year": _is_int, "month": _is_int, "day": _is_int}
_CLOCK = {
    "hour": _is_int,
    "minute": _is_int,
    "second": _is_int,
    "nanosecond": _is_int,
    "offset_minutes": _is_int,
    "unknown_offset": _bool,
}
_BOUNDS_OF: dict[str, Shape] = dict.fromkeys(BOUNDS, _is_text)
_LENGTHS_OF: dict[str, Shape] = {"min_length": _is_int, "max_length": _is_int}
_FRACTION: dict[str, Shape] = {"fraction_digits": _is_int}
_Z_READING: dict[str, Shape] = {"z_reading": lambda value: value in ("rfc9557", "rfc3339")}
_STEP: dict[str, Shape] = {"multiple_of": _is_text}


def _format(
    shape: Shape, options: Mapping[str, Shape], reasons: Mapping[str, bool], defaults: set[str]
) -> Format:
    return Format(
        shape, options, reasons, frozenset(options), frozenset(defaults), reads=True, writes=True
    )


FORMATS = {
    "date": _format(_fields(**_DATE), _BOUNDS_OF, _DATE_TIME_REASONS, set()),
    "time": _format(
        _fields(**_CLOCK), _BOUNDS_OF | _FRACTION | _Z_READING, _DATE_TIME_REASONS, set()
    ),
    "date-time": _format(
        _fields(**_DATE, **_CLOCK),
        _BOUNDS_OF | _FRACTION | _Z_READING,
        _DATE_TIME_REASONS,
        set(),
    ),
    "duration": _format(
        _fields(nanoseconds=_count),
        _BOUNDS_OF | _LENGTHS_OF | _FRACTION | _STEP,
        _SPAN_REASONS | {"MAGNITUDE": True},
        {"max_length"},
    ),
    "period": _format(
        _fields(months=_is_int),
        _BOUNDS_OF | _LENGTHS_OF | _STEP,
        _SPAN_REASONS,
        {"max_length"},
    ),
}

# What the library answers, as the suite states it.

Read = Callable[..., Any]
_VALUES: dict[str, Any] = {
    "date": Date,
    "time": OffsetTime,
    "date-time": OffsetDateTime,
    "duration": Duration,
    "period": Period,
}
_PARSERS: dict[str, Any] = {
    "date": DateParser,
    "time": OffsetTimeParser,
    "date-time": OffsetDateTimeParser,
    "duration": DurationParser,
    "period": PeriodParser,
}


def _bound(fmt: str, text: str) -> Any:
    """A bound as the library takes it: the value that the text is, read with no option."""
    if fmt == "duration":
        return DurationParser(max_length=512).parse(text)
    if fmt == "period":
        return PeriodParser(max_length=512).parse(text)
    return _VALUES[fmt].parse(text)


def options_of(case: Case, *, without: tuple[str, ...] = ()) -> dict[str, Any]:
    """The options of the case as the library takes them: a bound is a value, and not its text."""
    made: dict[str, Any] = {}
    for name, option in case.options.items():
        if name in without:
            continue
        made[name] = _bound(case.format, option) if name in (*BOUNDS, "multiple_of") else option
    return made


def z_reading_of(case: Case) -> str:
    """The reading of ``Z`` that the case is read and written under: the default where unset."""
    return str(case.options.get("z_reading", "rfc9557"))


def _reads(case: Case) -> Iterator[tuple[str, Read, Read, Read]]:
    """
    Each read the library has for the case's format, made with its options: its name, the read that
    raises, the one that answers None, and the one that answers whether. A case that sets no option
    is asked of the plain reads and of a parser made with none.
    """
    value = _VALUES[case.format]
    if not case.options:
        name = value.__name__
        yield f"{name}.parse", value.parse, value.try_parse, value.is_valid
    parser = _PARSERS[case.format](**options_of(case))
    yield f"{type(parser).__name__}.parse", parser.parse, parser.try_parse, parser.is_valid


# A case is asked of its text alone, and of its text in a larger one whose characters on either side
# would change the answer if they were read, and whose length in UTF-8 is not its length.
_BEFORE = '\U000000e9/*;a="'
_AFTER = f'";b=\U0001f600{LONE}/'

# How many cases were asked the writer, for the test that counts them.
WRITTEN: Counter[str] = Counter()


def value_of(fmt: str, value: Any) -> dict[str, Any]:
    """The fields of a value that a read answered, as the suite states a value."""
    if isinstance(value, Duration):
        return {"nanoseconds": str(value.nanoseconds)}
    if isinstance(value, Period):
        return {"months": value.months}
    names = {
        "date": ("year", "month", "day"),
        "time": ("hour", "minute", "second", "nanosecond", "offset_minutes", "unknown_offset"),
        "date-time": (
            "year",
            "month",
            "day",
            "hour",
            "minute",
            "second",
            "nanosecond",
            "offset_minutes",
            "unknown_offset",
        ),
    }[fmt]
    return {name: getattr(value, name) for name in names}


def made_from(fmt: str, fields: Mapping[str, Any]) -> Any:
    """The library's value made of the fields that the suite states."""
    if fmt == "duration":
        return Duration(int(fields["nanoseconds"]))
    if fmt == "period":
        return Period(fields["months"])
    if fmt == "date":
        return Date(fields["year"], fields["month"], fields["day"])
    clock = {
        "nanosecond": fields["nanosecond"],
        "offset_minutes": fields["offset_minutes"],
        "unknown_offset": fields["unknown_offset"],
    }
    if fmt == "time":
        return OffsetTime(fields["hour"], fields["minute"], fields["second"], **clock)
    return OffsetDateTime(
        fields["year"],
        fields["month"],
        fields["day"],
        fields["hour"],
        fields["minute"],
        fields["second"],
        **clock,
    )


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    if isinstance(case.outcome, NoParser):
        try:
            _PARSERS[case.format](**options_of(case))
        except ValueError:
            return []
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"options: the options raise {error!r}, and not a ValueError"]
        return ["options: the options make a parser"]
    if case.value is not None:
        return _judge_written_value(case)
    if case.text is None:
        raise AssertionError(f"{case.id} has no text")
    text = case.text
    failures: list[str] = []
    wanted = _expected(case, 0)
    for name, read, attempt, valid in _reads(case):
        answer = _answer(case.format, read, text, 0, len(text))
        if answer != wanted:
            failures.append(f"read: {name}: {answer}, and not {wanted}")
        larger = _BEFORE + text + _AFTER
        start = len(_BEFORE)
        expected = _expected(case, start)
        answer = _answer(case.format, read, larger, start, start + len(text))
        if answer != expected:
            failures.append(f"range: {name} in a larger text: {answer}, and not {expected}")
        tried = _answer(case.format, attempt, text, 0, len(text), raising=False)
        if tried != (wanted if wanted[0] == "read" else ("read", None)):
            failures.append(f"try: {name}, the read that answers None: {tried}")
        if valid(text, 0, len(text)) is not (wanted[0] == "read"):
            failures.append(f"valid: is_valid of {name}: {wanted[0] != 'read'}")
    failures += _judge_violation(case)
    if isinstance(case.outcome, Accepted):
        failures += _judge_accepted(case, case.outcome)
    return failures


def _written(value: Any, case: Case) -> str:
    """The text of a value as the library writes it: under the reading of ``Z`` of the case."""
    if case.format in ("time", "date-time"):
        written = value.text(z_reading_of(case))
        # The plain writer is the default's.
        assert str(value) == value.text("rfc9557")
        return str(written)
    return str(value)


def _judge_written_value(case: Case) -> list[str]:
    """A case of a value: the library writes it, or its making refuses it."""
    assert isinstance(case.outcome, Written)
    WRITTEN[case.id] += 1
    value = made_from(case.format, case.value)
    written = _written(value, case)
    if written != case.outcome.text:
        return [f"value: {written!a}, and not {case.outcome.text!a}"]
    return []


def _judge_violation(case: Case) -> list[str]:
    """The judgement of the value by the options: it names what the case does, or nothing."""
    assert case.text is not None
    if isinstance(case.outcome, Broken) and case.outcome.constraint not in VALUE_OPTIONS:
        # A length is of a text, and no value is judged.
        return []
    if isinstance(case.outcome, Refused):
        return []
    parser = _PARSERS[case.format](**options_of(case))
    # The value is read with each option that is on it left out, and the length kept.
    reader = _PARSERS[case.format](**options_of(case, without=VALUE_OPTIONS))
    value = reader.try_parse(case.text)
    if value is None:
        return ["violation: the text is not read without the options on the value"]
    broken = parser.violation(value)
    wanted = case.outcome.constraint.upper() if isinstance(case.outcome, Broken) else None
    return [] if broken == wanted else [f"violation: {broken!r}, and not {wanted!r}"]


def _judge_accepted(case: Case, accepted: Accepted) -> list[str]:
    WRITTEN[case.id] += 1
    assert case.text is not None
    value = _PARSERS[case.format](**options_of(case)).try_parse(case.text)
    if value is None:
        return ["written: the text is not read"]
    failures = []
    written = _written(value, case)
    if written != accepted.written:
        failures.append(f"written: {written!a}, and not {accepted.written!a}")
    # The value is made again of its fields, and is the one read, with one hash.
    again = made_from(case.format, value_of(case.format, value))
    if again != value or hash(again) != hash(value):
        failures.append("again: the fields make another value, or another hash")
    # The text written is read again, with no option, and is the same.
    # It is read under the reading it was written under, which gives back the meaning of the text.
    try:
        if case.format in ("time", "date-time"):
            reader = _PARSERS[case.format](z_reading=z_reading_of(case))
            reread = reader.parse(accepted.written or "")
        else:
            reread = _bound(case.format, accepted.written or "")
    except ValueError:
        return [*failures, "again: the written text is not read"]
    if reread != value:
        failures.append(f"again: the written text is read as {reread!r}")
    elif hash(reread) != hash(value):
        failures.append("again: the written text is read to a value of another hash")
    return failures


@cache
def _limits() -> frozenset[str]:
    """
    The refusals that the hub's README lists under ``## The limits``: the first cell of each row of
    its table, between backquotes. A case refused for one passes only if the refusal is a limit
    error of that limit, with the case's index; any other, if it is a syntax error.
    """
    other = os.environ.get("LTR8_HUB_DATETIME")
    cases = (
        Path(other) / "conformance" / "cases" if other is not None else ROOT / ".suite" / "cases"
    )
    lines = (cases / "README.md").read_text(encoding="utf-8").splitlines()
    start = lines.index("## The limits")
    names: set[str] = set()
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        found = re.match(r"\| `([A-Z_]+)` \| ", line)
        if found:
            names.add(found.group(1))
    assert names, "the README lists no limit"
    return frozenset(names)


def _expected(case: Case, start: int) -> tuple[object, ...]:
    match case.outcome:
        case Refused(reason, index):
            kind = "limit" if reason in _limits() else "refused"
            return (kind, reason, None if index is None else index + start)
        case Broken(constraint):
            # The suite names the option as the port takes it, and the port names it as a reason is.
            return ("broken", constraint.upper())
        case Accepted(value):
            return ("read", _frozen(value))
    raise AssertionError(f"{case.id} states no answer to a read")


def _frozen(value: Mapping[str, Any]) -> tuple[object, ...]:
    return tuple(sorted(value.items()))


def _answer(
    fmt: str, read: Read, text: str, pos: int, endpos: int, *, raising: bool = True
) -> tuple[object, ...]:
    try:
        answer = read(text, pos, endpos)
    except (DateTimeSyntaxError, SpanSyntaxError) as error:
        return ("refused", error.reason, error.index)
    except (DateTimeLimitError, SpanLimitError) as error:
        return ("limit", error.limit, error.index)
    except (DateTimeConstraintError, SpanConstraintError) as error:
        return ("broken", error.constraint)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    if answer is None and not raising:
        return ("read", None)
    if isinstance(answer, bool):
        return ("read", None) if not answer else ("valid",)
    if type(answer) is not _VALUES[fmt]:
        return ("raised", f"{type(answer).__name__} is not a {_VALUES[fmt].__name__}")
    return ("read", _frozen(value_of(fmt, answer)))


# The suite, run once.


@dataclass
class Report:
    """What ``run_suite`` asked of a suite, and what it found."""

    files: int = 0
    cases: int = 0
    run: int = 0
    skipped: Counter[str] = field(default_factory=Counter)
    # The failures of each case that failed, by its id, and the faults of the suite.
    failed: dict[str, list[str]] = field(default_factory=dict)
    faults: list[str] = field(default_factory=list)
    by_file: dict[str, int] = field(default_factory=dict)

    @property
    def passed(self) -> int:
        return self.run - len(self.failed)


def run_suite(suite: Mapping[str, Family], declared: frozenset[str] = DECLARED) -> Report:
    """Asks every case of the suite that is not skipped, and reports. It raises nothing."""
    report = Report()
    for name, family in suite.items():
        report.faults += [f"{name or 'suite'}: {fault}" for fault in family.faults]
        if name:
            report.files += 1
            report.by_file[name] = len(family.cases)
        for case in family.cases:
            report.cases += 1
            marks = case.capabilities & declared
            if marks:
                report.skipped.update(marks)
                continue
            report.run += 1
            failures = _judge_case(case)
            if failures:
                report.failed[case.id] = failures
    return report


def _judge_case(case: Case) -> list[str]:
    try:
        return judge(case)
    except Exception as error:  # a case that raises fails, and the others are asked
        return [f"raised {error!r}"]


def load_suite(root: Path) -> dict[str, Family]:
    """The suite of the checkout at ``root``: fetched, and fetched at the commit it pins."""
    other = os.environ.get("LTR8_HUB_DATETIME")
    if other is not None:
        return read_suite(Path(other) / "conformance" / "cases", FORMATS)
    fetched = root / ".suite" / "PIN"
    pin = (root / "SUITE_PIN").read_text(encoding="ascii")
    if not fetched.is_file() or fetched.read_text(encoding="ascii") != pin:
        missing = "the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
        return {"": Family(faults=[missing])}
    return read_suite(root / ".suite" / "cases", FORMATS)


@cache
def _suite() -> dict[str, Family]:
    return load_suite(ROOT)


def _cases() -> list[Case]:
    return [case for family in _suite().values() for case in family.cases]


@cache
def _report() -> Report:
    return run_suite(_suite())


@pytest.mark.parametrize("file", [*FAMILIES, ""], ids=lambda file: file or "suite")
def test_answers_every_case(file: str) -> None:
    family = _suite().get(file)
    assert family is not None, f"{file} is not in the suite"
    prefix = f"{file or 'suite'}: "
    failures = [fault for fault in _report().faults if fault.startswith(prefix)]
    for case in family.cases:
        if case.id in _report().failed:
            failures += [f"{case.id}: {failure}" for failure in _report().failed[case.id]]
    if failures:
        pytest.fail(f"{file}\n" + "\n".join(failures[:50]), pytrace=False)


def test_asks_every_case_there_is() -> None:
    report = _report()
    assert report.faults == []
    assert report.failed == {}
    assert report.by_file == FAMILIES
    assert report.files == len(FAMILIES) == 26
    assert report.cases == TOTAL == sum(FAMILIES.values())
    cases = _cases()
    assert Counter(case.format for case in cases) == FORMATS_OF_THE_SUITE
    marked = Counter(mark for case in cases for mark in case.capabilities)
    assert marked == CAPABILITIES
    assert marked.keys() >= DECLARED
    # The cases that mark a capability the port lacks are skipped, and no others.
    assert report.skipped == Counter(SKIPPED)
    skipped = sum(1 for case in cases if case.capabilities & DECLARED)
    assert skipped == 502  # 488 of octets, and the 14 of a value that no value of the port holds
    assert report.run == TOTAL - skipped == 4_862
    assert report.passed == report.run
    assert all(case.capabilities & DECLARED for case in cases if "octets" in case.capabilities)
    # The seven cases of an option below 0 are run, and each is refused, as cases and not skips.
    below = [
        case
        for case in cases
        if any(type(number) is int and number < 0 for number in case.options.values())
    ]
    assert {case.id for case in below} == BELOW_ZERO
    assert all(isinstance(case.outcome, NoParser) for case in below)
    assert all(not case.capabilities & DECLARED for case in below)
    # The 20 cases of a lone surrogate are run.
    run = [case for case in cases if not case.capabilities & DECLARED]
    assert sum("lone_surrogates" in case.capabilities for case in run) == 20


def test_no_test_skips_and_one_that_does_fails(pytester: pytest.Pytester) -> None:
    # A check that the suite was fetched, made a skip, would pass where the suite is not there. The
    # conftest of the tests turns a skip into a failure, and this is seen in a run of its own.
    pytester.makeconftest((Path(__file__).parent / "conftest.py").read_text(encoding="utf-8"))
    pytester.makepyfile(
        """
        import pytest

        def test_skips():
            pytest.skip("not fetched")

        @pytest.mark.skip
        def test_is_marked():
            pass

        def test_passes():
            pass
        """
    )
    result = pytester.runpytest_inprocess()
    result.assert_outcomes(passed=1, failed=1, errors=1)
    assert "no test of this library is" in result.stdout.str()
    # And nothing in these tests asks for a skip.
    for path in sorted(Path(__file__).parent.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        asked = {
            node.attr if isinstance(node, ast.Attribute) else node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Attribute | ast.Name)
        }
        assert not asked & {"skip", "skipif", "importorskip", "xfail"}, path.name


def test_asks_the_writer_of_every_accepted_case_and_every_value() -> None:
    cases = [case for case in _cases() if not case.capabilities & DECLARED]
    WRITTEN.clear()
    accepted = [case for case in cases if isinstance(case.outcome, Accepted)]
    for case in accepted:
        assert isinstance(case.outcome, Accepted)
        assert _judge_accepted(case, case.outcome) == [], case.id
    assert Counter(case.format for case in accepted) == Counter(ACCEPTED)
    assert len(WRITTEN) == len(accepted) == sum(ACCEPTED.values())
    WRITTEN.clear()
    values = [case for case in cases if case.value is not None]
    for case in values:
        assert _judge_written_value(case) == [], case.id
    assert len(WRITTEN) == len(values) == VALUES_WRITTEN
    assert all(isinstance(case.outcome, Written) for case in values)


def test_the_pin_is_one_commit_and_the_suite_is_that_commit() -> None:
    pin = (ROOT / "SUITE_PIN").read_text(encoding="ascii")
    assert re.fullmatch("[0-9a-f]{40}\n", pin)
    if "LTR8_HUB_DATETIME" not in os.environ:
        assert (ROOT / ".suite" / "PIN").read_text(encoding="ascii") == pin


def test_a_suite_that_is_not_fetched_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LTR8_HUB_DATETIME", raising=False)
    pin = "0" * 40 + "\n"
    (tmp_path / "SUITE_PIN").write_text(pin, encoding="ascii")
    nothing = load_suite(tmp_path)
    report = run_suite(nothing)
    assert report.faults == [
        "suite: the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
    ]
    assert report.cases == 0
    # A suite of another commit is no better than none, though its files are there.
    (tmp_path / ".suite").mkdir()
    (tmp_path / ".suite" / "PIN").write_text("1" * 40 + "\n", encoding="ascii")
    assert load_suite(tmp_path).keys() == {""}
    # A suite of no file asks nothing and has no fault of its own: what refuses it is the counts of
    # the real suite, which ``test_asks_every_case_there_is`` holds.
    assert run_suite({}).faults == []
    assert run_suite({}).cases == 0


# Wrong answers planted in the cases that the real suite holds, and asked through ``run_suite``.


def _planted(case: Case) -> Report:
    """The case that is changed, run as the real suite is: by ``run_suite``, and alone."""
    return run_suite({"planted.json": Family(cases=[case])})


def _first_and_last(select: Callable[[Case], bool]) -> list[Case]:
    chosen = [case for case in _cases() if not case.capabilities & DECLARED and select(case)]
    assert chosen, "no case is of the kind"
    return [chosen[0], chosen[-1]]


# The checks of ``judge`` that a wrong answer fails, by what the wrong case is. A planted case
# fails exactly the checks it should, and no more or fewer: one that is gone is seen at once.
READ = frozenset({"read", "range"})
FLIPPED = READ | {"try", "valid"}
Checks = frozenset[str] | tuple[frozenset[str], ...]


def _fails(case: Case, wrong: Case, checks: Checks) -> None:
    """The wrong case alone fails, in exactly the checks named, and the true one passes."""
    assert _report().failed.get(case.id) is None
    report = _planted(wrong)
    assert list(report.failed) == [case.id], (case.id, report.failed)
    failed = frozenset(line.split(":")[0] for line in report.failed[case.id])
    allowed = checks if isinstance(checks, tuple) else (checks,)
    assert failed in allowed, (case.id, sorted(failed), report.failed[case.id])


def _is(
    kind: type, fmt: str | None = None, *, options: bool | None = None, text: bool = True
) -> Callable[[Case], bool]:
    def select(case: Case) -> bool:
        return (
            isinstance(case.outcome, kind)
            and (fmt is None or case.format == fmt)
            and (options is None or bool(case.options) is options)
            and (not text or case.value is None)
        )

    return select


def _accepted(case: Case) -> dict[str, Any]:
    assert isinstance(case.outcome, Accepted)
    stated: dict[str, Any] = case.outcome.value
    return stated


def _with(case: Case, **changes: Any) -> Case:
    """The case with its accepted value changed, and its other members as they were."""
    assert isinstance(case.outcome, Accepted)
    return replace(case, outcome=Accepted(_accepted(case) | changes, case.outcome.written))


def _refused_for(reason: str) -> Callable[[Case], bool]:
    return lambda case: (
        isinstance(case.outcome, Refused) and case.outcome.reason == reason and case.value is None
    )


def _broken_for(constraint: str) -> Callable[[Case], bool]:
    return lambda case: isinstance(case.outcome, Broken) and case.outcome.constraint == constraint


def test_finds_a_wrong_reason_and_a_wrong_index_of_each_reason_of_each_kind() -> None:
    for reasons, formats in (
        (_DATE_TIME_REASONS, ("date", "time", "date-time")),
        (_SPAN_REASONS, ("duration", "period")),
    ):
        names = [reason for reason in reasons if reason != "YEAR"]
        for fmt in formats:
            for case in _first_and_last(_is(Refused, fmt)):
                assert isinstance(case.outcome, Refused)
                other = names[(names.index(case.outcome.reason) + 1) % len(names)]
                _fails(case, replace(case, outcome=Refused(other, case.outcome.index)), READ)
        for reason in names:
            for case in _first_and_last(_refused_for(reason)):
                assert isinstance(case.outcome, Refused)
                index = case.outcome.index
                assert index is not None
                _fails(case, replace(case, outcome=Refused(reason, index + 1)), READ)
                if index:
                    _fails(case, replace(case, outcome=Refused(reason, index - 1)), READ)
                other = names[(names.index(reason) + 1) % len(names)]
                _fails(case, replace(case, outcome=Refused(other, index)), READ)


def test_finds_a_refusal_that_is_a_read_and_a_read_that_is_a_refusal() -> None:
    for fmt in FORMATS_OF_THE_SUITE:
        for case in _first_and_last(_is(Refused, fmt, options=False)):
            wrong = replace(case, outcome=Accepted(_a_value(fmt), "x"))
            _fails(case, wrong, FLIPPED | {"violation", "written"})
        for case in _first_and_last(_is(Accepted, fmt)):
            _fails(case, replace(case, outcome=Refused("END", 0)), FLIPPED)


def _a_value(fmt: str) -> dict[str, Any]:
    values: dict[str, dict[str, Any]] = {
        "date": {"year": 2026, "month": 1, "day": 1},
        "time": {"hour": 1, "minute": 1, "second": 1, "nanosecond": 0, "offset_minutes": 0}
        | {"unknown_offset": False},
        "date-time": {"year": 2026, "month": 1, "day": 1, "hour": 1, "minute": 1, "second": 1}
        | {"nanosecond": 0, "offset_minutes": 0, "unknown_offset": False},
        "duration": {"nanoseconds": "1"},
        "period": {"months": 1},
    }
    return values[fmt]


def _changed(value: Any) -> Any:
    """Another value of the same kind of field."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    return value + "0" if value != "0" else "1"


def test_finds_each_member_of_a_value_wrong() -> None:
    for fmt in FORMATS_OF_THE_SUITE:
        for case in _first_and_last(_is(Accepted, fmt)):
            for name, stated in _accepted(case).items():
                # A duration's count is a string of digits, of which "+ 1" is another count.
                other = str(int(stated) + 1) if name == "nanoseconds" else _changed(stated)
                _fails(case, _with(case, **{name: other}), READ | {"try"})
    # An unknown offset is a member of its own, in a case where it is true.
    for fmt in ("time", "date-time"):
        unknown = [c for c in _cases() if _is(Accepted, fmt)(c) and _accepted(c)["unknown_offset"]]
        assert unknown
        for case in unknown[:1] + unknown[-1:]:
            _fails(case, _with(case, unknown_offset=False), READ | {"try"})


def test_finds_a_wrong_written_text() -> None:
    for fmt in FORMATS_OF_THE_SUITE:
        for case in _first_and_last(_is(Accepted, fmt)):
            assert isinstance(case.outcome, Accepted)
            for written in ((case.outcome.written or "") + "0", "", "P", "x"):
                if written == case.outcome.written:
                    continue
                wrong = replace(case, outcome=Accepted(case.outcome.value, written))
                _fails(case, wrong, frozenset({"again", "written"}))
    # A spelling that the library reads as the same value is another text, and is found by it alone.
    for case in _first_and_last(_is(Accepted, "time", options=False)):
        assert isinstance(case.outcome, Accepted)
        written = (case.outcome.written or "").lower()
        if written != case.outcome.written:
            wrong = replace(case, outcome=Accepted(case.outcome.value, written))
            _fails(case, wrong, (frozenset({"written"}), frozenset({"again", "written"})))


def test_finds_a_wrong_text_written_of_a_value() -> None:
    for fmt in FORMATS_OF_THE_SUITE:
        selected = [c for c in _cases() if c.value is not None and isinstance(c.outcome, Written)]
        chosen = [c for c in selected if c.format == fmt and not c.capabilities & DECLARED]
        assert chosen, fmt
        for case in (chosen[0], chosen[-1]):
            assert isinstance(case.outcome, Written)
            wrong = replace(case, outcome=Written(case.outcome.text + "0"))
            _fails(case, wrong, frozenset({"value"}))
    # A value changed to another that exists is written as another text.
    for fmt in FORMATS_OF_THE_SUITE:
        chosen = [
            c
            for c in _cases()
            if c.format == fmt and c.value is not None and not c.capabilities & DECLARED
        ]
        for case in (chosen[0], chosen[-1]):
            assert isinstance(case.outcome, Written)
            for name, stated in case.value.items():
                if isinstance(stated, bool):
                    continue
                other = _another_value(case.format, case.value, name)
                if other is not None:
                    _fails(case, replace(case, value=other), frozenset({"value"}))


def _another_value(fmt: str, value: dict[str, Any], name: str) -> dict[str, Any] | None:
    """The value with one field changed to a value that exists, or None where none is found."""
    for step in (1, -1):
        moved = dict(value)
        moved[name] = str(int(value[name]) + step) if name == "nanoseconds" else value[name] + step
        try:
            if str(made_from(fmt, moved)) != str(made_from(fmt, value)):
                return moved
        except ValueError:
            continue
    return None


def test_finds_a_wrong_constraint() -> None:
    names = [name.upper() for name in (*VALUE_OPTIONS, "min_length", "max_length")]
    for fmt in FORMATS_OF_THE_SUITE:
        for case in _first_and_last(_is(Broken, fmt)):
            assert isinstance(case.outcome, Broken)
            other = names[(names.index(case.outcome.constraint.upper()) + 1) % len(names)]
            wrong = replace(case, outcome=Broken(other.lower()))
            _fails(case, wrong, (READ, READ | {"violation"}))
            wrong = replace(case, outcome=Accepted(_a_value(fmt), "x"))
            _fails(case, wrong, FLIPPED | {"violation", "written"})
    for constraint in names:
        for case in _first_and_last(_broken_for(constraint.lower())):
            other = names[(names.index(constraint) + 1) % len(names)]
            wrong = replace(case, outcome=Broken(other.lower()))
            _fails(case, wrong, (READ, READ | {"violation"}))
    # A read that is a refusal of the options, in place of one that is read.
    for case in _first_and_last(_is(Accepted, options=True)):
        _fails(case, replace(case, outcome=Broken("max_length")), FLIPPED)


def _makes_a_parser(fmt: str, options: dict[str, Any]) -> bool:
    shaped = replace(_cases()[0], format=fmt, options=options)
    try:
        _PARSERS[fmt](**options_of(shaped))
    except ValueError:
        return False
    return True


def _other_options(name: str, options: dict[str, Any], fmt: str) -> list[dict[str, Any]]:
    """The options with one of them changed, removed or added, each a plant."""
    held = {k: v for k, v in options.items() if k != name}
    if name == "min_length":
        values: list[Any] = [0, 1, 5, 40, 64, 512]
    elif name == "max_length":
        values = [1, 2, 8, 20, 100, 512]
    elif name == "fraction_digits":
        values = [0, 1, 3, 6, 9]
    elif fmt == "date":
        values = ["0001-01-01", "2026-06-15", "9999-12-31"]
    elif fmt == "time":
        values = ["00:00:00Z", "12:00:00Z", "23:59:59Z"]
    elif fmt == "date-time":
        values = ["0001-01-01T00:00:00Z", "2026-06-15T12:00:00Z", "9999-12-31T23:59:59Z"]
    elif fmt == "duration":
        values = ["PT1S", "PT1H", "P1D", "PT0.5S"]
    else:
        values = ["P1M", "P1Y", "P5Y", "P12M"]
    return [held, *({**held, name: value} for value in values)]


def test_finds_a_wrong_option() -> None:
    # The options a case states are what the parser is made of: others make another answer. A plant
    # is taken where the library, asked as the case asks, answers otherwise than the case.
    names = (*VALUE_OPTIONS, "min_length", "max_length")
    for name in names:
        for kind in (Accepted, Broken, Refused, NoParser):
            found = 0
            for case in _cases():
                if case.capabilities & DECLARED or not _is(kind, options=True)(case):
                    continue
                if name not in case.options:
                    continue
                if name in ("min_length", "max_length") and case.format in ("time", "date-time"):
                    continue
                planted = None
                for chosen in _other_options(name, dict(case.options), case.format):
                    if not chosen or chosen == case.options:
                        continue
                    if not isinstance(case.outcome, NoParser) and not _makes_a_parser(
                        case.format, chosen
                    ):
                        continue
                    wrong = replace(case, options=chosen)
                    if judge(wrong):
                        planted = wrong
                        break
                if planted is None:
                    continue
                found += 1
                failed = _prefixes(judge(planted))
                _fails(case, planted, failed)
                # Whatever it fails is the read, the options or the judgement, never the writer's.
                assert failed <= READ | {"try", "valid", "violation", "written", "again", "options"}
                if found == 2:
                    break
            if kind is Refused and name != "max_length":
                # A text refused for its syntax is refused whatever the options are, but a length.
                continue
            assert (
                found
                or (kind is NoParser and name in ("min_length", "max_length"))
                or (kind is Accepted and name in ("min_length", "max_length", "multiple_of"))
                or kind is Refused
                or (name == "fraction_digits" and kind is NoParser)
            ), (name, kind)


def _prefixes(failures: list[str]) -> frozenset[str]:
    return frozenset(line.split(":")[0] for line in failures)


def test_finds_options_that_admit_something_and_a_parser_that_is_made_of_none() -> None:
    cases = [c for c in _cases() if isinstance(c.outcome, NoParser) and not c.capabilities]
    assert len(cases) == 62
    for case in _first_and_last(_is(NoParser)):
        _fails(
            case,
            replace(case, options={"min": "2026-01-01"} if case.format == "date" else {}),
            frozenset({"options"}),
        )
    # Each format, and each option that a case refuses, with options that admit something in its
    # place: the parser is made, and the case fails.
    admit: dict[str, dict[str, Any]] = {
        "date": {"min": "2026-01-01"},
        "time": {"fraction_digits": 3},
        "date-time": {"fraction_digits": 3},
        "duration": {"max_length": 100},
        "period": {"min_length": 0},
    }
    for fmt in FORMATS_OF_THE_SUITE:
        chosen = [c for c in cases if c.format == fmt]
        assert chosen, fmt
        for case in chosen[:1] + chosen[-1:]:
            _fails(case, replace(case, options=admit[fmt]), frozenset({"options"}))
    # Each option that a case names as the one refused.
    seen = {name for c in cases for name in c.options}
    assert seen == {*VALUE_OPTIONS, "min_length", "max_length"}
    for name in seen:
        chosen = [c for c in cases if name in c.options]
        for case in chosen[:1] + chosen[-1:]:
            _fails(case, replace(case, options=admit[case.format]), frozenset({"options"}))
    # The seven below 0.
    below = [c for c in _cases() if c.id in BELOW_ZERO]
    assert len(below) == len(BELOW_ZERO)
    for case in below:
        _fails(case, replace(case, options=admit[case.format]), frozenset({"options"}))


def test_a_wrong_answer_in_a_copy_of_the_whole_suite_fails_each_file() -> None:
    suite = _suite()
    for name in FAMILIES:
        run = [c for c in suite[name].cases if not c.capabilities & DECLARED]
        if not run:
            # Every case of the file is of octets, which this port lacks.
            assert name == "octets.json"
            continue
        case = run[-1]
        wrong = _wrong(case)
        changed = {
            file: replace(family, cases=[wrong if c.id == case.id else c for c in family.cases])
            for file, family in suite.items()
        }
        assert list(run_suite(changed).failed) == [case.id], name


def _wrong(case: Case) -> Case:
    match case.outcome:
        case Refused(reason, index):
            return replace(case, outcome=Refused(reason, 0 if index is None else index + 1))
        case Broken(constraint):
            return replace(
                case, outcome=Broken("min_length" if constraint == "max_length" else "max_length")
            )
        case NoParser():
            return replace(case, options={})
        case Accepted(value, written):
            name = next(iter(value))
            return replace(case, outcome=Accepted(value | {name: _changed(value[name])}, written))
        case Written(text):
            return replace(case, outcome=Written(text + "0"))
    raise AssertionError("an outcome")
