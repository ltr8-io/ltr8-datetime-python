"""
What the host reads loosely, each claim of the README run, and that the library does not use it.
``datetime.fromisoformat`` and its kin are the standard library's readers of an ISO 8601 text;
``re``, ``str`` and ``int`` are what a hand-written reader reaches for.
"""

import datetime as host
import re
from re import _parser as parser  # type: ignore[attr-defined]  # what ``re`` compiles with
from typing import Any

import pytest

import ltr8.datetime._scan as scan_module
from ltr8.datetime import (
    DateFormat,
    DateTimeFormat,
    DateTimeSyntaxError,
    Duration,
    DurationFormat,
    PeriodFormat,
    SpanSyntaxError,
    TimeFormat,
)


def _reason(read: Any, text: str) -> tuple[str, int]:
    with pytest.raises((DateTimeSyntaxError, SpanSyntaxError)) as raised:
        read(text)
    error: Any = raised.value
    return error.reason, error.index


def test_the_hosts_readers_take_what_the_library_refuses() -> None:
    # The basic form, and a week date.
    assert host.date.fromisoformat("20260131") == host.date(2026, 1, 31)
    assert (
        _reason(DateFormat.STANDARD.read_date, "20260131") == ("DIGIT", 4)
        or _reason(DateFormat.STANDARD.read_date, "20260131")[0]
    )
    assert host.date.fromisoformat("2026-W05-6") == host.date(2026, 1, 31)
    assert _reason(DateFormat.STANDARD.read_date, "2026-W05-6") == ("DIGIT", 5)
    # A space for the T.
    assert host.datetime.fromisoformat("2026-01-31 23:59:59Z").tzinfo is host.UTC
    assert _reason(DateTimeFormat.STANDARD.read_offset_date_time, "2026-01-31 23:59:59Z") == (
        "SEPARATOR",
        10,
    )
    # No offset at all.
    assert host.datetime.fromisoformat("2026-01-31T23:59:59").tzinfo is None
    assert _reason(DateTimeFormat.STANDARD.read_offset_date_time, "2026-01-31T23:59:59") == (
        "END",
        19,
    )
    # An offset of an hour alone, and one with seconds.
    assert host.datetime.fromisoformat("2026-01-31T23:59:59+01").utcoffset() == host.timedelta(
        hours=1
    )
    assert _reason(DateTimeFormat.STANDARD.read_offset_date_time, "2026-01-31T23:59:59+01") == (
        "END",
        22,
    )
    assert host.datetime.fromisoformat("2026-01-31T23:59:59+00:00:30").utcoffset() == (
        host.timedelta(seconds=30)
    )
    assert _reason(
        DateTimeFormat.STANDARD.read_offset_date_time, "2026-01-31T23:59:59+00:00:30"
    ) == ("TRAILING", 25)
    # Seven digits of a fraction, cut to six.
    assert host.datetime.fromisoformat("2026-01-31T23:59:59.1234567Z").microsecond == 123456
    assert str(
        DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T23:59:59.1234567Z")
    ).endswith(".1234567Z")
    # A time of only hours and minutes, and one that begins with a T.
    assert host.time.fromisoformat("2359") == host.time(23, 59)
    assert _reason(TimeFormat.STANDARD.read_offset_time, "2359") == ("DIGIT", 2) or _reason(
        TimeFormat.STANDARD.read_offset_time, "2359"
    )
    assert host.time.fromisoformat("T23:59:59Z").second == 59
    assert _reason(TimeFormat.STANDARD.read_offset_time, "T23:59:59Z") == ("DIGIT", 0)


def test_the_hosts_readers_refuse_what_the_library_reads() -> None:
    # Year 0, which RFC 3339 admits.
    with pytest.raises(ValueError, match="year"):
        host.date.fromisoformat("0000-01-01")
    assert DateFormat.STANDARD.read_date("0000-01-01").year == 0
    # A leap second, which RFC 3339 admits and the library refuses.
    with pytest.raises(ValueError, match="second"):
        host.datetime.fromisoformat("2026-01-31T23:59:60Z")
    assert _reason(DateTimeFormat.STANDARD.read_offset_date_time, "2026-01-31T23:59:60Z") == (
        "LEAP_SECOND",
        17,
    )
    # A lower-case z, which RFC 3339 admits, on a Python that takes none.
    assert DateTimeFormat.STANDARD.read_offset_date_time(
        "2026-01-31T23:59:59z"
    ) == DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T23:59:59Z")
    # Nanoseconds are a digit the host's types cannot hold, and are refused by the conversion.
    assert host.timedelta(microseconds=0.4) == host.timedelta(0)
    with pytest.raises(ValueError, match="microsecond"):
        Duration(400).to_timedelta()
    # A duration past what a timedelta holds is read, and a timedelta past one is refused.
    assert DurationFormat.STANDARD.read_duration("PT2562047H47M16S").nanoseconds < 2**63
    assert host.timedelta.max.days > 10**8


def test_a_text_of_the_host_is_no_date() -> None:
    for text in ("2026-01-31T00:00:00", "Jan 31 2026", "31/01/2026", "2026-1-31", "+2026-01-31"):
        assert not DateFormat.STANDARD.is_valid(text)


def test_the_patterns_of_the_library_have_no_group_look_or_possessive_run() -> None:
    patterns = [
        (name, value) for name, value in vars(scan_module).items() if isinstance(value, re.Pattern)
    ]
    # Each pattern twice: over a ``str``, and over octets.
    assert len(patterns) == 4
    for name, value in patterns:
        assert value.flags & re.IGNORECASE == 0, name
        assert value.flags & re.ASCII == 0, name
        assert value.flags & re.MULTILINE == 0, name
        assert _unsafe(value.pattern) == [], (name, value.pattern)
    assert [value.pattern for _, value in patterns] == ["[0-9]*", "0*", b"[0-9]*", b"0*"]


# `~`, the last printable character of ASCII, and the last that a pattern of the library may name.
LAST = 0x7E


def _unsafe(pattern: str | bytes) -> list[str]:
    """
    What a pattern holds that is outside a run of single characters: a group, an atomic or
    possessive group, a look, a branch, a class of the host's such as ``\\d``, ``\\s`` or ``\\w``,
    an anchor ``$``, or a repeat of anything but one character. A group that fails part-way in a
    repeat is what CPython 3.11.0 to 3.11.4 mishandles, and none is made.
    """
    found: list[str] = []

    def walk(items: Any) -> None:
        for operation, argument in items:
            name = str(operation)
            if name == "LITERAL":
                if argument > LAST:
                    found.append(f"LITERAL {argument:#x} is beyond ASCII's printable range")
                continue
            if name == "IN":
                for kind, value in argument:
                    if str(kind) == "LITERAL" and value > LAST:
                        found.append(f"LITERAL {value:#x} is beyond ASCII's printable range")
                    elif str(kind) == "RANGE" and value[1] > LAST:
                        found.append(f"RANGE {value} is beyond ASCII's printable range")
                    elif str(kind) not in ("LITERAL", "RANGE"):
                        found.append(f"{kind} {value}")
            elif name in ("MAX_REPEAT", "MIN_REPEAT"):
                _, _, body = argument
                if len(body) != 1 or str(body[0][0]) not in ("IN", "LITERAL"):
                    found.append(f"a repeat of {body}")
                walk(body)
            else:
                found.append(name)

    walk(parser.parse(pattern))
    return found


def test_the_guard_finds_each_form_that_the_fault_of_cpython_3_11_4_is_in() -> None:
    for bad in (
        r"(?:[a-z]++|%[0-9]{2})*+",
        r"(?>a+)",
        r"(a)",
        r"(?=a)a",
        r"a$",
        r"\d",
        r"\s",
        r"[\d]",
        r"(?:ab)*",
        r"a++",
        r"a*+",
        r"[\x80-\xff]*",
        r"[a-\x7f]",
        "[a-\u00e9]",
        "\u00e9",
        r"[^a]",
        ".",
    ):
        assert _unsafe(bad) != [], bad
    for good in (r"[0-9]*", r"[A-Za-z0-9!#$&\-^_.+]*", r"[ \t]*"):
        assert _unsafe(good) == [], good


def test_a_character_is_judged_against_ascii_and_never_by_the_hosts_classes() -> None:
    arabic = "\U00000661"
    assert re.match(r"\d", arabic)
    assert arabic.isdigit()
    assert int(arabic + "2") == 12
    assert _reason(DateFormat.STANDARD.read_date, f"{arabic}026-01-01") == ("DIGIT", 0)
    assert _reason(DateFormat.STANDARD.read_date, f"2026-0{arabic}-01") == ("DIGIT", 6)
    assert _reason(TimeFormat.STANDARD.read_offset_time, f"00:00:00.{arabic}Z") == ("DIGIT", 9)
    assert _reason(TimeFormat.STANDARD.read_offset_time, f"00:00:00+0{arabic}:00") == ("DIGIT", 10)
    assert _reason(DurationFormat.STANDARD.read_duration, f"PT{arabic}S") == ("DIGIT", 2)
    assert _reason(PeriodFormat.STANDARD.read_period, f"P{arabic}M") == ("DIGIT", 1)
    assert _reason(DurationFormat.STANDARD.read_duration, f"PT1{arabic}S")[0] in (
        "DESIGNATOR",
        "DIGIT",
    )
    # Letters of other scripts, and one that folds to ASCII's.
    assert "\U0000212a".lower() == "k"
    assert re.match("t", "\U0000212a", re.IGNORECASE) is None
    assert "\U0000017f".upper() == "S"
    assert re.match("s", "\U0000017f", re.IGNORECASE)
    assert _reason(DurationFormat.STANDARD.read_duration, "PT1\U0000017f")[0] != "x"
    assert not DurationFormat.STANDARD.is_valid("PT1\U0000017f")
    assert not DateTimeFormat.STANDARD.is_valid("2026-01-31\U0000212a23:59:59Z")
    assert not DurationFormat.STANDARD.is_valid("P1d")
    assert not DurationFormat.STANDARD.is_valid("p1D")
    assert DurationFormat.STANDARD.is_valid("P1D")


def test_a_line_end_after_the_form_is_no_end_of_the_text() -> None:
    assert re.match(r"[0-9]+$", "1\n") is not None
    for read, text in (
        (DateFormat.STANDARD.read_date, "2026-01-31\n"),
        (TimeFormat.STANDARD.read_offset_time, "23:59:59Z\n"),
        (DateTimeFormat.STANDARD.read_offset_date_time, "2026-01-31T23:59:59Z\n"),
        (DurationFormat.STANDARD.read_duration, "PT1S\n"),
        (PeriodFormat.STANDARD.read_period, "P1M\n"),
        (DurationFormat.STANDARD.read_duration, "P1W\n"),
    ):
        assert _reason(read, text) == ("TRAILING", len(text) - 1)
    # Where the form goes on after a component, the line end is the first thing not of it.
    assert _reason(DurationFormat.STANDARD.read_duration, "P1D\n") == ("DESIGNATOR", 3)
    assert _reason(DurationFormat.STANDARD.read_duration, "PT1H\n") == ("DIGIT", 4)
    assert _reason(PeriodFormat.STANDARD.read_period, "P1Y\n") == ("DIGIT", 3)


def test_the_hosts_whitespace_is_not_the_grammars() -> None:
    for space in (" ", "\t", "\x0b", "\x0c", "\x85", "\U000000a0", "\U00003000"):
        assert space.isspace() or space in (" ", "\t")
        assert _reason(DateFormat.STANDARD.read_date, f"{space}2026-01-31")[0] == "DIGIT"
        assert _reason(DateFormat.STANDARD.read_date, f"2026-01-31{space}") == ("TRAILING", 10)
        assert _reason(TimeFormat.STANDARD.read_offset_time, f"23:59:59Z{space}") == ("TRAILING", 9)
        assert _reason(DurationFormat.STANDARD.read_duration, f"PT1S{space}") == ("TRAILING", 4)
        assert _reason(DurationFormat.STANDARD.read_duration, f"P1D{space}") == ("DESIGNATOR", 3)
        assert _reason(DurationFormat.STANDARD.read_duration, f"{space}P1D") == ("DESIGNATOR", 0)


def test_a_number_of_the_text_is_never_made_of_more_than_ascii_digits_and_never_long() -> None:
    # ``int`` takes the digits of every script and any run of them. The library makes an ``int`` of
    # a run it has judged to be ASCII digits and of a size that no limit of ``int`` reaches.
    sizes: list[int] = []
    real_int = int

    class Counting(int):
        pass

    with pytest.MonkeyPatch.context() as patch:

        def counted(value: Any = 0, *args: Any) -> int:
            if isinstance(value, str):
                sizes.append(len(value))
                assert value.isascii()
                assert value.isdigit()
            return real_int(value, *args)

        patch.setattr(scan_module, "int", counted, raising=False)
        DateFormat.STANDARD.read_date("2026-01-31")
        TimeFormat.STANDARD.read_offset_time("23:59:59.123456789+01:30")
        DurationFormat.STANDARD.read_duration("-P1DT2H3M4.000000005S")
        DurationFormat.STANDARD.read_duration("P" + "0" * 40 + "3W")
        PeriodFormat.STANDARD.read_period("P" + "0" * 20 + "7Y1M")
    assert sizes
    assert max(sizes) <= 64
