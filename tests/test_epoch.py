"""A count of seconds from the epoch: its format, its instant, and the date-time of a count."""

import copy
import datetime as host
import pickle
import random
import sys
from typing import Any

import pytest

from ltr8.datetime import (
    DateTimeConstraintError,
    DateTimeFormat,
    DateTimeSyntaxError,
    DateTimeTextError,
    EpochInstant,
    EpochSecondsFormat,
    OffsetDateTime,
)
from tests.test_format import Caught, Refusal

LEAST = -62_167_219_200
GREATEST = 253_402_300_799
WIDEST = 999_999_999_999_999
WIDE = EpochSecondsFormat(min=-WIDEST, max=WIDEST, max_length=512)


def _refused(call: Any) -> tuple[object, ...]:
    """What a refusal holds past its message: of a length, the constraint, the bound and the
    count; of another constraint, the constraint and the bound, the count of seconds of the
    option broken or of the default."""
    with pytest.raises((DateTimeSyntaxError, DateTimeConstraintError, DateTimeTextError)) as caught:
        call()
    error = caught.value
    if isinstance(error, DateTimeConstraintError) and error.count is None:
        assert error.args[1:] == (error.constraint, error.bound, None)
        assert type(error.bound) is int
        return error.args[1:3]
    return error.args[1:]


def _reference(text: str, zeros: bool, most: int | None) -> int | tuple[str, int]:
    """The count the form reads, or ``DIGIT`` and where, written from the hub's README."""
    at = 1 if text.startswith("-") else 0
    if at == len(text) or text[at] not in "0123456789":
        return ("DIGIT", at)
    if text[at] == "0" and not zeros and at + 1 < len(text):
        return ("DIGIT", at + 1)
    end = at
    while end < len(text) and text[end] in "0123456789":
        end += 1
    if most is not None and end - at > most:
        return ("DIGIT", at + most)
    if end < len(text):
        return ("DIGIT", end)
    return int(text[at:end]) * (-1 if at else 1)


def test_reads_a_count_as_the_form_writes_it() -> None:
    fmt = EpochSecondsFormat.STANDARD
    assert fmt.read("0") == 0
    assert fmt.read("-0") == 0
    assert fmt.read("1659578233") == 1_659_578_233
    assert fmt.read("-1") == -1
    assert fmt.read(str(LEAST)) == LEAST
    assert fmt.read(str(GREATEST)) == GREATEST
    assert fmt.read_epoch_instant("-1") == EpochInstant(-(10**9))
    assert fmt.read_str("-0") == "-0"
    assert type(fmt.read_str(b"7")) is str
    for text, index in (
        ("", 0),
        ("-", 1),
        ("+1", 0),
        (" 1", 0),
        ("1 ", 1),
        ("007", 1),
        ("-01", 2),
        ("00", 1),
        ("1.0", 1),
        ("1e3", 1),
        ("1_000", 1),
        ("--1", 1),
        ("\u0661", 0),
        ("1\uff11", 1),
        ("1\U0001d7cf", 1),
        ("1\ud800", 1),
    ):
        assert _refused(lambda t=text: fmt.read(t)) == ("DIGIT", index), text
        assert fmt.try_read(text) is None
        assert not fmt.is_valid(text)


def test_leading_zeros_and_max_digits() -> None:
    zeros = EpochSecondsFormat(allow_leading_zeros=True)
    assert zeros.read("007") == 7
    assert zeros.read("-00") == 0
    assert zeros.read_str("-00") == "-00"
    assert zeros.write_str("007") == "007"
    # A write is of the one spelling, with no zero to lead it.
    assert zeros.write(7) == "7"
    digits = EpochSecondsFormat(allow_leading_zeros=True, max_digits=3)
    assert digits.read("-999") == -999
    assert digits.read("000") == 0
    # The digit past the bound is refused where it stands, its zeros counted and its sign not.
    assert _refused(lambda: digits.read("0001")) == ("DIGIT", 3)
    assert _refused(lambda: digits.read("-1000")) == ("DIGIT", 4)
    # A character that is no digit before the bound is refused as itself.
    assert _refused(lambda: digits.read("1x00")) == ("DIGIT", 1)
    assert _refused(lambda: digits.read("100x")) == ("DIGIT", 3)
    assert digits.write(999) == "999"
    assert _refused(lambda: digits.write(1000)) == ("DIGIT", 3)
    assert _refused(lambda: digits.write(-1000)) == ("DIGIT", 4)
    assert not digits.is_writable(-1000)
    # RFC 9651's Date after its "@".
    rfc9651 = EpochSecondsFormat(allow_leading_zeros=True, max_digits=15, min=-WIDEST, max=WIDEST)
    assert rfc9651.read("-" + "9" * 15) == -WIDEST
    assert _refused(lambda: rfc9651.read("1" * 16)) == ("DIGIT", 15)


def test_agrees_with_the_form_over_random_texts() -> None:
    chance = random.Random("epoch texts")
    pieces = ["0", "1", "9", "-", "+", " ", ".", "e", "\u0663", "\U0001f600", "00", "12345"]
    checked = 0
    for _ in range(20_000):
        text = "".join(chance.choice(pieces) for _ in range(chance.randint(0, 6)))
        zeros = chance.random() < 0.5
        most = chance.choice([None, 1, 2, 5, 12])
        fmt = EpochSecondsFormat(
            allow_leading_zeros=zeros, max_digits=most, min=-WIDEST, max=WIDEST
        )
        wanted = _reference(text, zeros, most)
        if isinstance(wanted, int):
            assert fmt.read(text) == wanted, text
            assert fmt.read(text.encode()) == wanted, text
            checked += 1
        else:
            assert _refused(lambda f=fmt, t=text: f.read(t)) == wanted, text
            assert _refused(lambda f=fmt, t=text: f.read(t.encode())) == wanted, text
        assert fmt.is_valid(text) is isinstance(wanted, int)
    assert checked > 1000


def test_judges_the_length_then_the_form_then_the_bounds() -> None:
    fmt = EpochSecondsFormat(max_length=3, min=0)
    assert _refused(lambda: fmt.read("-0x00")) == ("MAX_LENGTH", 3, 5)
    assert _refused(lambda: fmt.read("-0x")) == ("DIGIT", 2)
    assert _refused(lambda: fmt.read("-1")) == ("MIN", 0)
    # A length is counted in code points.
    assert _refused(lambda: fmt.read("\U0001f600" * 3)) == ("DIGIT", 0)
    assert _refused(lambda: fmt.read(("\U0001f600" * 3).encode())) == ("DIGIT", 0)
    assert _refused(lambda: fmt.read("\U0001f600" * 4)) == ("MAX_LENGTH", 3, 4)
    assert _refused(lambda: fmt.read(("\U0001f600" * 4).encode())) == ("MAX_LENGTH", 3, 4)
    assert _refused(lambda: fmt.read("x" + "\U0001f600" * 5, 1, 5)) == ("MAX_LENGTH", 3, 4)
    assert _refused(lambda: EpochSecondsFormat(min_length=2).read("x")) == ("MIN_LENGTH", 2, 1)
    # The default range is the years 0000 to 9999 on a side where no bound is set.
    assert _refused(lambda: EpochSecondsFormat.STANDARD.read(str(LEAST - 1))) == ("MIN", LEAST)
    assert _refused(lambda: EpochSecondsFormat.STANDARD.read(str(GREATEST + 1))) == (
        "MAX",
        GREATEST,
    )
    upper = EpochSecondsFormat(exclusive_max=10)
    assert upper.read(str(LEAST)) == LEAST
    assert _refused(lambda: upper.read(str(LEAST - 1))) == ("MIN", LEAST)
    assert _refused(lambda: upper.read("10")) == ("EXCLUSIVE_MAX", 10)
    lower = EpochSecondsFormat(exclusive_min=-WIDEST)
    assert lower.read(str(GREATEST)) == GREATEST
    assert _refused(lambda: lower.read(str(-WIDEST))) == ("EXCLUSIVE_MIN", -WIDEST)
    # A write is held to the length, then to max_digits, then to the bounds.
    both = EpochSecondsFormat(max_length=3, max_digits=2, max=5)
    assert _refused(lambda: both.write(-1000)) == ("MAX_LENGTH", 3, 5)
    assert _refused(lambda: both.write(100)) == ("DIGIT", 2)
    assert _refused(lambda: both.write(10)) == ("MAX", 5)
    assert both.write(-99) == "-99"
    # An instant with a fraction of a second is refused before the rest.
    assert _refused(lambda: both.write_epoch_instant(EpochInstant(10**30 + 1))) == ("FRACTION",)
    assert _refused(lambda: both.write_epoch_instant(EpochInstant(-1))) == ("FRACTION",)
    # A count of any size is judged, and its text is not made where its length is refused.
    assert _refused(lambda: WIDE.write(10**100_000)) == ("MAX_LENGTH", 512, 100_001)
    assert _refused(lambda: WIDE.write(-(10**511))) == ("MAX_LENGTH", 512, 513)
    assert not WIDE.is_writable(10**100_000)
    assert _refused(lambda: WIDE.write(10**511 - 1)) == ("MAX", WIDEST)
    assert _refused(lambda: WIDE.read("9" * 512)) == ("MAX", WIDEST)


def test_a_write_holds_a_count_to_the_range_its_read_holds() -> None:
    # A write of no option is held to the default range, the years 0000 to 9999, as its read is.
    fmt = EpochSecondsFormat.STANDARD
    for count, broken in (
        (LEAST - 1, "MIN"),
        (GREATEST + 1, "MAX"),
        (WIDEST, "MAX"),
        (-WIDEST, "MIN"),
        (WIDEST + 1, "MAX"),
        (-WIDEST - 1, "MIN"),
        (2**53 - 1, "MAX"),
        (-(2**53 - 1), "MIN"),
    ):
        figure = LEAST if broken == "MIN" else GREATEST
        for write in (fmt.write, fmt.write_value):
            assert _refused(lambda w=write, n=count: w(n)) == (broken, figure), count
        instant = EpochInstant(count * 10**9)
        assert _refused(lambda i=instant: fmt.write_epoch_instant(i)) == (broken, figure)
        assert not fmt.is_writable(count)
        assert not fmt.is_writable_value(count)
        assert not fmt.is_writable_epoch_instant(instant)
    assert fmt.write(LEAST) == str(LEAST)
    assert fmt.write(GREATEST) == str(GREATEST)
    # A bound set on a side replaces that side's default, for a write as for a read.
    assert EpochSecondsFormat(max=WIDEST).write(GREATEST + 1) == "253402300800"
    assert EpochSecondsFormat(min=-WIDEST).write(LEAST - 1) == "-62167219201"
    upper = EpochSecondsFormat(exclusive_max=300_000_000_000)
    assert upper.write(GREATEST + 1) == "253402300800"
    assert _refused(lambda: upper.write(300_000_000_000)) == ("EXCLUSIVE_MAX", 300_000_000_000)
    assert _refused(lambda: upper.write(LEAST - 1)) == ("MIN", LEAST)
    # A write makes no leading zero, so a least length that a text reaches by its zeros alone
    # refuses the write of the count it reads.
    zeros = EpochSecondsFormat(allow_leading_zeros=True, min_length=3)
    assert zeros.read("007") == 7
    assert _refused(lambda: zeros.write(7)) == ("MIN_LENGTH", 3, 1)
    assert zeros.write_str("007") == "007"


def test_the_length_of_a_count_is_counted_at_every_size() -> None:
    fmt = EpochSecondsFormat(min_length=0, max_length=512, min=-WIDEST, max=WIDEST)
    for digits in range(1, 700):
        for count in (10 ** (digits - 1), 10**digits - 1, -(10 ** (digits - 1))):
            size = len(str(count)) if digits < 600 else digits + (count < 0)
            writable = size <= 512 and -WIDEST <= count <= WIDEST
            assert fmt.is_writable(count) is writable, count
            if size > 512:
                assert _refused(lambda c=count: fmt.write(c)) == ("MAX_LENGTH", 512, size)
    # A refusal of the caller's is handed the code points the text would have, at every size.
    refusal = Refusal()
    counted = EpochSecondsFormat(write_refusal=refusal)
    for count in (10**599, 10**600 - 1, 10**600, 10**601 - 1, -(10**600), 10**1000, -(10**4000)):
        with pytest.raises(Caught) as caught:
            counted.write(count)
        assert caught.value.handed == ("length", counted, "MAX_LENGTH", len(str(count)), 64)


def test_a_range_is_read_as_re_clamps_it() -> None:
    fmt = EpochSecondsFormat.STANDARD
    text = "5\U0001f600-120"
    assert fmt.read(text, 2) == -120
    assert fmt.read(text, 2, 99) == -120
    assert fmt.read(text, 3, 4) == 1
    assert fmt.read(text.encode(), 5) == -120
    assert fmt.read(text.encode(), 5, 7) == -1
    assert _refused(lambda: fmt.read(text, 2, 2)) == ("DIGIT", 2)
    assert _refused(lambda: fmt.read(text, 0)) == ("DIGIT", 1)
    assert _refused(lambda: fmt.read(text, 99)) == ("DIGIT", 6)
    assert fmt.read(text, -99, 1) == 5
    assert fmt.read(bytearray(b"x42"), 1) == 42
    assert fmt.read(memoryview(b"x42y")[1:3]) == 42


def test_hands_a_refusal_of_the_callers_what_it_is_told() -> None:
    refusal = Refusal()
    fmt = EpochSecondsFormat(
        max_digits=2, max_length=5, min=0, read_refusal=refusal, write_refusal=refusal
    )
    text = bytearray(b"x-1y")

    def caught(call: Any) -> tuple[object, ...]:
        with pytest.raises(Caught) as error:
            call()
        return error.value.handed

    assert caught(lambda: fmt.read(text, 1, 3)) == ("bound", text, 1, 3, fmt, "MIN", 0)
    assert caught(lambda: fmt.read("123", 0)) == ("max_digits", "123", 0, 3, fmt, 2, 2)
    assert caught(lambda: fmt.read("1x", 0)) == ("syntax", "1x", 0, 2, fmt, "DIGIT", 1)
    assert caught(lambda: fmt.read("123456", 0, 99)) == (
        "length",
        "123456",
        0,
        6,
        fmt,
        "MAX_LENGTH",
        6,
        5,
    )
    assert caught(lambda: fmt.write(-1)) == ("bound", "-1", fmt, "MIN", 0)
    assert caught(lambda: fmt.write(100)) == ("max_digits", "100", fmt, 2, 2)
    assert caught(lambda: fmt.write(10**9)) == ("length", fmt, "MAX_LENGTH", 10, 5)
    assert caught(lambda: fmt.write_epoch_instant(EpochInstant(5))) == (
        "unwritable",
        fmt,
        "FRACTION",
    )
    assert caught(lambda: fmt.write_str("0x")) == ("syntax", "0x", fmt, "DIGIT", 1)
    assert caught(lambda: fmt.write_str("123")) == ("max_digits", "123", fmt, 2, 2)
    assert caught(lambda: fmt.write_str("-5")) == ("bound", "-5", fmt, "MIN", 0)
    # -0 is 0, which min=0 admits, and is written as it is given.
    assert fmt.write_str("-0") == "-0"
    # The library's refusals hold nothing of the text.
    for call in (
        lambda: EpochSecondsFormat.STANDARD.read("12345x"),
        lambda: EpochSecondsFormat(max_digits=1).read("12345"),
        lambda: EpochSecondsFormat.STANDARD.read("123456789012345"),
        lambda: EpochSecondsFormat(max_length=3).write(12345),
        lambda: EpochSecondsFormat.STANDARD.write_epoch_instant(EpochInstant(12345)),
    ):
        with pytest.raises((DateTimeSyntaxError, DateTimeConstraintError, DateTimeTextError)) as e:
            call()
        assert "12345" not in str(e.value)
        assert all(type(arg) in {str, int, type(None)} for arg in e.value.args)


def test_refuses_options_that_are_wrong() -> None:
    for options, error in (
        ({"allow_leading_zeros": 1}, TypeError),
        ({"allow_leading_zeros": None}, TypeError),
        ({"max_digits": True}, TypeError),
        ({"max_digits": 0}, ValueError),
        ({"max_digits": 513}, ValueError),
        ({"min": 1.0}, TypeError),
        ({"min": False}, TypeError),
        ({"min": -WIDEST - 1}, ValueError),
        ({"max": WIDEST + 1}, ValueError),
        ({"min": 0, "exclusive_min": 0}, ValueError),
        ({"max": 0, "exclusive_max": 0}, ValueError),
        # A bound past the default of the other side admits nothing.
        ({"min": GREATEST + 1}, ValueError),
        ({"max": LEAST - 1}, ValueError),
        ({"min": 5, "exclusive_max": 5}, ValueError),
        ({"max_length": 0}, ValueError),
        ({"max_length": 513}, ValueError),
        ({"min_length": 5, "max_length": 4}, ValueError),
    ):
        with pytest.raises(error):
            EpochSecondsFormat(**options)
    assert EpochSecondsFormat(min=5, max=5).read("5") == 5
    assert EpochSecondsFormat(min=GREATEST + 1, max=WIDEST).read(str(WIDEST)) == WIDEST


def test_answers_its_options_and_is_equal_by_them() -> None:
    fmt = EpochSecondsFormat.STANDARD
    assert (fmt.min, fmt.max, fmt.exclusive_min, fmt.exclusive_max) == (LEAST, GREATEST, None, None)
    assert (fmt.max_length, fmt.min_length, fmt.max_digits) == (64, 0, None)
    assert fmt.allow_leading_zeros is False
    assert EpochSecondsFormat(min=LEAST, max=GREATEST) == fmt
    assert hash(EpochSecondsFormat(min=LEAST, max=GREATEST)) == hash(fmt)
    assert repr(fmt) == "EpochSecondsFormat()"
    other = EpochSecondsFormat(exclusive_min=-1, max_digits=3)
    assert (other.min, other.exclusive_min) == (None, -1)
    assert repr(other) == "EpochSecondsFormat(max_digits=3, exclusive_min=-1)"
    assert pickle.loads(pickle.dumps(other)) == other
    assert other != EpochSecondsFormat(min=0, max_digits=3)
    # Each option is of the format's equality, and of its hash.
    for options in (
        {"allow_leading_zeros": True},
        {"max_length": 63},
        {"min_length": 1},
        {"max_digits": 512},
        {"min": LEAST + 1},
        {"max": GREATEST - 1},
        {"exclusive_min": LEAST},
        {"exclusive_max": GREATEST + 1},
    ):
        changed = EpochSecondsFormat(**options)
        assert changed != fmt, options
        assert changed == EpochSecondsFormat(**options)
        assert hash(changed) == hash(EpochSecondsFormat(**options))
    with pytest.raises(AttributeError):
        other.max = 3  # type: ignore[misc]


def test_an_instant_is_a_count_of_nanoseconds() -> None:
    instant = EpochInstant(-1_500_000_000)
    assert (instant.nanoseconds, instant.epoch_seconds, instant.nanosecond) == (
        -1_500_000_000,
        -2,
        500_000_000,
    )
    assert repr(instant) == "EpochInstant(-1500000000)"
    assert instant == EpochInstant(-1_500_000_000)
    assert hash(instant) == hash(EpochInstant(-1_500_000_000))
    assert instant < EpochInstant(0) <= EpochInstant(0) < EpochInstant(1) > instant
    assert instant != -1_500_000_000
    assert pickle.loads(pickle.dumps(instant)) == instant
    assert copy.copy(instant) is instant
    assert copy.deepcopy(instant) is instant
    for wrong in (1.0, True, "1", None):
        with pytest.raises(TypeError):
            EpochInstant(wrong)  # type: ignore[arg-type]
    with pytest.raises(AttributeError):
        instant._nanoseconds = 1
    with pytest.raises(TypeError):

        class Wider(EpochInstant):  # type: ignore[misc]
            pass

    assert EpochInstant(10**700).epoch_seconds == 10**691


def test_the_repr_of_an_instant_of_any_size_raises_nothing() -> None:
    # Under the least limit the host takes on the digits of an ``int``, and at its default.
    before = sys.get_int_max_str_digits()
    widest = 2**2048 - 1
    try:
        for limit in (640, 4300, 0):
            sys.set_int_max_str_digits(limit)
            for count in (0, -1, 10**616, widest, -widest):
                shown = repr(EpochInstant(count))
                assert eval(shown, {"EpochInstant": EpochInstant}) == EpochInstant(count)
            assert repr(EpochInstant(widest + 1)) == "EpochInstant(<an int of 2049 bits>)"
            assert repr(EpochInstant(-widest - 1)) == "EpochInstant(<a negative int of 2049 bits>)"
            assert repr(EpochInstant(10**710)) == "EpochInstant(<an int of 2359 bits>)"
            assert repr(EpochInstant(-(10**5000))) == (
                "EpochInstant(<a negative int of 16610 bits>)"
            )
            assert repr(EpochInstant(10**100_000)).startswith("EpochInstant(<an int of ")
    finally:
        sys.set_int_max_str_digits(before)


def test_an_instant_converts_to_and_from_the_hosts_datetime() -> None:
    utc = host.UTC
    assert EpochInstant(0).to_datetime() == host.datetime(1970, 1, 1, tzinfo=utc)
    assert EpochInstant(-1000).to_datetime() == host.datetime(
        1969, 12, 31, 23, 59, 59, 999_999, tzinfo=utc
    )
    plus = host.timezone(host.timedelta(hours=5, minutes=30))
    stamp = host.datetime(2026, 1, 31, 10, 0, 0, 123_456, tzinfo=plus)
    assert EpochInstant.from_datetime(stamp).nanoseconds == int(stamp.timestamp()) * 10**9 + (
        123_456_000
    )
    assert EpochInstant.from_datetime(stamp).to_datetime() == stamp
    assert EpochInstant.from_datetime(host.datetime.max.replace(tzinfo=utc)).to_datetime() == (
        host.datetime.max.replace(tzinfo=utc)
    )
    assert EpochInstant.from_datetime(host.datetime.min.replace(tzinfo=utc)).to_datetime() == (
        host.datetime.min.replace(tzinfo=utc)
    )
    with pytest.raises(ValueError, match="offset"):
        EpochInstant.from_datetime(host.datetime(2026, 1, 1))
    with pytest.raises(TypeError):
        EpochInstant.from_datetime(host.date(2026, 1, 1))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="microsecond"):
        EpochInstant(1).to_datetime()
    with pytest.raises(ValueError, match="years 1 to 9999"):
        EpochInstant(LEAST * 10**9).to_datetime()
    with pytest.raises(ValueError, match="years 1 to 9999"):
        EpochInstant((GREATEST + 1) * 10**9).to_datetime()
    chance = random.Random("instants")
    for _ in range(2_000):
        micros = chance.randint(-62_135_596_800 * 10**6, (GREATEST + 1) * 10**6 - 1)
        instant = EpochInstant(micros * 1000)
        made = instant.to_datetime()
        assert made == host.datetime(1970, 1, 1, tzinfo=utc) + host.timedelta(microseconds=micros)
        assert EpochInstant.from_datetime(made) == instant


def test_a_count_is_a_date_time_of_the_unknown_offset() -> None:
    assert OffsetDateTime.from_epoch_seconds(0) == OffsetDateTime(
        1970, 1, 1, 0, 0, 0, offset_minutes=0, unknown_offset=True
    )
    assert str(OffsetDateTime.from_epoch_seconds(LEAST)) == "0000-01-01T00:00:00Z"
    assert str(OffsetDateTime.from_epoch_seconds(GREATEST)) == "9999-12-31T23:59:59Z"
    assert str(OffsetDateTime.from_epoch_seconds(951_782_400)) == "2000-02-29T00:00:00Z"
    assert str(OffsetDateTime.from_epoch_seconds(-1)) == "1969-12-31T23:59:59Z"
    for outside in (LEAST - 1, GREATEST + 1, 10**100, -(10**100)):
        with pytest.raises(ValueError, match="0000 to 9999"):
            OffsetDateTime.from_epoch_seconds(outside)
    for wrong in (1.0, True, "1"):
        with pytest.raises(TypeError):
            OffsetDateTime.from_epoch_seconds(wrong)  # type: ignore[arg-type]
    chance = random.Random("stamps")
    for _ in range(5_000):
        seconds = chance.randint(LEAST, GREATEST)
        stamp = OffsetDateTime.from_epoch_seconds(seconds)
        assert stamp.epoch_nanoseconds() == seconds * 10**9
        reread = DateTimeFormat.STANDARD.read(str(stamp))
        assert reread == stamp
        if stamp.year >= 1:
            assert stamp.to_datetime() == host.datetime(1970, 1, 1, tzinfo=host.UTC) + (
                host.timedelta(seconds=seconds)
            )


def test_round_trips_every_count_it_writes() -> None:
    chance = random.Random("epoch writes")
    for _ in range(5_000):
        count = chance.choice(
            [chance.randint(LEAST, GREATEST), chance.randint(-WIDEST, WIDEST), 0, -1, 1]
        )
        written = WIDE.write(count)
        assert written == str(count)
        assert WIDE.read(written) == count
        assert WIDE.write_epoch_instant(EpochInstant(count * 10**9)) == written
        assert WIDE.read_epoch_instant(written) == EpochInstant(count * 10**9)
        assert WIDE.write_value(count) == written
        assert WIDE.read_value(written, int) == count
