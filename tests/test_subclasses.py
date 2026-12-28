"""
A subclass of ``str``, ``bytes`` or ``bytearray`` is read as the value it holds, and none of its
methods is called by a read, a write or a check: the text is read through ``str``'s own methods,
and octets through the buffer of the built-in type they are. A named option is made a plain ``str``
by ``str.__str__`` before it is judged, so that no ``__eq__`` or ``__hash__`` of a subclass is
called. Each subclass here records every method of its own that is called, its attributes among
them, and holds a different answer where one would change what is read. An object of another type
whose ``__class__`` claims the type wanted is told by its own type, and is never asked.
"""

import copy
import datetime as host
import operator
import sys
from collections.abc import Callable
from functools import partial
from typing import Any, NamedTuple

import pytest

from ltr8.datetime import (
    Date,
    DateFormat,
    DateTimeFormat,
    Duration,
    DurationFormat,
    EpochInstant,
    EpochSecondsFormat,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodFormat,
    TimeFormat,
    compare_date_times,
    compare_times,
)
from tests.formats import FORMATS, NAMED

CALLED: list[str] = []

# The methods of ``str`` and of octets a reader could reach for: each is made to record its call.
_STR_METHODS = [
    "__getitem__",
    "__len__",
    "__iter__",
    "__contains__",
    "__eq__",
    "__ne__",
    "__lt__",
    "__hash__",
    "__str__",
    "__repr__",
    "__format__",
    "__add__",
    "__mul__",
    "__mod__",
    "encode",
    "isascii",
    "isdigit",
    "isdecimal",
    "find",
    "index",
    "startswith",
    "endswith",
    "count",
    "split",
    "strip",
    "upper",
    "lower",
    "casefold",
]
_OCTET_METHODS = [
    "__getitem__",
    "__len__",
    "__iter__",
    "__contains__",
    "__eq__",
    "__ne__",
    "__hash__",
    "__str__",
    "__repr__",
    "__add__",
    "hex",
    "decode",
    "isascii",
    "isdigit",
    "find",
    "index",
    "startswith",
    "count",
    "split",
]


def _recorded(name: str, right: Callable[..., Any]) -> Callable[..., Any]:
    def method(self: Any, *args: Any, **kwargs: Any) -> Any:
        CALLED.append(name)
        return right(self, *args, **kwargs)

    return method


def _getattribute(self: Any, name: str) -> Any:
    CALLED.append(f"attribute {name}")
    return object.__getattribute__(self, name)


def _loud(base: type, methods: list[str]) -> Any:
    namespace: dict[str, Any] = {"__slots__": ()} if base is str else {}
    namespace |= {name: _recorded(name, getattr(base, name)) for name in methods}
    namespace["__getattribute__"] = _getattribute
    if base is not str:

        def as_bytes(self: Any) -> bytes:
            CALLED.append("__bytes__")
            return b"9999-99-99"

        namespace["__bytes__"] = as_bytes

        # From Python 3.12 a class gives ``memoryview`` a buffer of its own by ``__buffer__``: here
        # one of other octets, which a read through it would read.
        def buffer(self: Any, flags: int) -> memoryview:
            CALLED.append("__buffer__")
            return memoryview(b"9999-99-99")

        namespace["__buffer__"] = buffer
    return type(f"Loud{base.__name__.title()}", (base,), namespace)


LoudStr = _loud(str, _STR_METHODS)
LoudBytes = _loud(bytes, _OCTET_METHODS)
LoudBytearray = _loud(bytearray, _OCTET_METHODS)


def _answer(call: Callable[[], Any]) -> tuple[str, Any]:
    """What a call answers, or the type and the arguments of what it raises."""
    try:
        answer = call()
    except Exception as error:
        return ("raised", (type(error), error.args))
    return ("answered", (type(answer), answer))


# Of each format, made with options that let it refuse for a bound and a length: a text it reads, a
# text refused for its form, one refused for a bound, and one for a length where it has one.
_TEXTS: dict[Any, tuple[Any, list[str]]] = {
    DateFormat: (
        DateFormat(max=DateFormat.STANDARD.read("2026-06-30")),
        ["2026-01-31", "2026-02-30", "2026-13-01", "2026-07-01", "2026-01-3x"],
    ),
    TimeFormat: (
        TimeFormat(max=TimeFormat.STANDARD.read("12:00:00Z"), fraction_digits=3),
        ["01:02:03.5Z", "13:00:00Z", "01:02:03.1234Z", "25:00:00Z", "01:02:03." + "1" * 12],
    ),
    DateTimeFormat: (
        DateTimeFormat(
            z_reading="rfc3339", max=DateTimeFormat.STANDARD.read("2026-06-30T00:00:00Z")
        ),
        ["2026-01-31T01:02:03Z", "2026-12-31T00:00:00Z", "2026-01-31t01:02:03-00:00", "2026-01-31"],
    ),
    DurationFormat: (
        DurationFormat(max_length=12, max=Duration(10**15), multiple_of=Duration(10**9)),
        ["PT1H", "P1D", "PT1.5S", "PT" + "9" * 20 + "S", "P1Y", "PT1HX"],
    ),
    PeriodFormat: (
        PeriodFormat(min_length=4, max_length=12),
        ["P1Y2M", "P1M", "P" + "1" * 20 + "Y", "P1D", "-P10Y"],
    ),
    EpochSecondsFormat: (
        EpochSecondsFormat(min_length=2, max_length=12, max_digits=10, max=10**10),
        ["1234", "7", "12345678901", "99999999999", "1" * 13, "-0012", "+12"],
    ),
}


def _fields(*fields: Any) -> tuple[Any, ...]:
    return fields


def _reads(fmt: Any, text: Any, pos: int, endpos: int) -> list[Callable[[], Any]]:
    """Every read and check of the format, of the text or the range of it."""
    name = NAMED[type(fmt)][1]
    reads = [
        lambda: fmt.read(text, pos, endpos),
        lambda: fmt.try_read(text, pos, endpos),
        lambda: fmt.read_str(text, pos, endpos),
        lambda: fmt.try_read_str(text, pos, endpos),
        lambda: fmt.read_value(text, _fields, pos, endpos),
        lambda: fmt.try_read_value(text, _fields, pos, endpos),
        lambda: fmt.is_valid(text, pos, endpos),
    ]
    if name:
        reads += [
            lambda: getattr(fmt, f"read{name}")(text, pos, endpos),
            lambda: getattr(fmt, f"try_read{name}")(text, pos, endpos),
        ]
    if hasattr(fmt, "read_int"):
        reads += [
            lambda: fmt.read_int(text, pos, endpos),
            lambda: fmt.try_read_int(text, pos, endpos),
        ]
    return reads


@pytest.mark.parametrize("kind", FORMATS, ids=lambda kind: kind.__name__)
def test_a_str_subclass_is_read_and_written_as_the_str_it_holds(kind: Any) -> None:
    fmt, texts = _TEXTS[kind]
    for text in texts:
        for before, after in (("", ""), ("\U0001f600x", "9:")):
            whole = before + text + after
            pos, endpos = len(before), len(before) + len(text)
            loud = LoudStr(whole)
            CALLED.clear()
            for plain_read, loud_read in zip(
                _reads(fmt, whole, pos, endpos), _reads(fmt, loud, pos, endpos), strict=True
            ):
                assert _answer(loud_read) == _answer(plain_read), (kind.__name__, text)
            assert CALLED == [], (kind.__name__, text, CALLED)
        # A write of the text as given, and its check.
        loud = LoudStr(text)
        written = _answer(partial(fmt.write_str, text))
        assert _answer(partial(fmt.write_str, loud)) == written, (kind.__name__, text)
        assert fmt.is_writable_str(loud) is (written[0] == "answered")
        if written[0] == "answered":
            assert type(fmt.write_str(loud)) is str
        assert CALLED == [], (kind.__name__, text, CALLED)


@pytest.mark.parametrize("octets", [LoudBytes, LoudBytearray], ids=["bytes", "bytearray"])
@pytest.mark.parametrize("kind", FORMATS, ids=lambda kind: kind.__name__)
def test_octets_of_a_subclass_are_read_through_the_buffer_of_the_built_in(
    kind: Any, octets: type
) -> None:
    fmt, texts = _TEXTS[kind]
    plain_type = bytes if issubclass(octets, bytes) else bytearray
    for text in texts:
        for before, after in ((b"", b""), ("\U0001f600".encode() + b"\xff", b"9:\xe2\x82")):
            whole = before + text.encode() + after
            pos, endpos = len(before), len(before) + len(text.encode())
            plain = plain_type(whole)
            loud = octets(whole)
            CALLED.clear()
            for plain_read, loud_read in zip(
                _reads(fmt, plain, pos, endpos), _reads(fmt, loud, pos, endpos), strict=True
            ):
                assert _answer(loud_read) == _answer(plain_read), (kind.__name__, text)
            # Nothing of the subclass is called, its own buffer among it: the octets read are the
            # built-in's, and not the ``9999-99-99`` its ``__buffer__`` would hand.
            assert CALLED == [], (kind.__name__, text, CALLED)
            if isinstance(loud, bytearray):
                # The view is let go: the bytearray can be resized.
                loud.append(0)
                bytearray.pop(loud)


def test_a_subclass_own_buffer_would_read_other_octets() -> None:
    # The subclass above is a fair test: from Python 3.12 a read through its own buffer would read
    # another date. Before it no class of Python's gives a buffer of its own.
    CALLED.clear()
    seen = bytes(memoryview(LoudBytes(b"2026-01-31")))
    if sys.version_info >= (3, 12):
        assert (seen, CALLED) == (b"9999-99-99", ["__buffer__"])
    else:
        assert (seen, CALLED) == (b"2026-01-31", [])
    CALLED.clear()


def test_a_subclass_release_of_its_buffer_is_the_one_method_the_host_calls() -> None:
    # A view taken through ``bytes.__buffer__`` is released through the type of the object it views,
    # so from Python 3.12 a subclass's ``__release_buffer__`` is called when a read lets its octets
    # go. It is told of the release alone, and cannot change the octets that were read.
    released: list[str] = []

    class Releasing(bytes):
        def __release_buffer__(self, view: memoryview, /) -> None:
            released.append("__release_buffer__")

    assert DateFormat.STANDARD.read(Releasing(b"2026-01-31")) == DateFormat.STANDARD.read(
        b"2026-01-31"
    )
    assert released == (["__release_buffer__"] if sys.version_info >= (3, 12) else [])


def _named(name: str) -> Any:
    """A name as a subclass that lies, typed as no literal, as a caller's own value may be."""
    return _Lying(name)


class _Lying(str):
    """A name whose ``__eq__`` says it is every name, whose ``__hash__`` is every hash, and whose
    ``__str__`` names another reading."""

    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        CALLED.append("__eq__")
        return True

    def __ne__(self, other: object) -> bool:
        CALLED.append("__ne__")
        return False

    def __hash__(self) -> int:
        CALLED.append("__hash__")
        return 0

    def __str__(self) -> str:
        CALLED.append("__str__")
        return "rfc3339"


def test_a_named_option_is_judged_as_the_plain_str_it_holds() -> None:
    CALLED.clear()
    time = OffsetTime(1, 2, 3, offset_minutes=0, unknown_offset=True)
    stamp = OffsetDateTime(2026, 1, 31, 1, 2, 3, offset_minutes=0, unknown_offset=True)
    for kind in (TimeFormat, DateTimeFormat):
        fmt = kind(z_reading=_named("rfc9557"))
        # It is held as the plain ``str``, so the format is equal to one made of it, with one hash.
        reading: object = fmt.z_reading
        assert type(reading) is str
        assert reading == "rfc9557"
        assert fmt == kind.STANDARD
        assert hash(fmt) == hash(kind.STANDARD)
        assert repr(fmt) == f"{kind.__name__}()"
        held: object = kind(z_reading=_named("rfc3339")).z_reading
        assert type(held) is str
        assert kind(z_reading=_named("rfc3339")) == kind(z_reading="rfc3339")
        for other in ("other", "", "RFC9557", "rfc9557 "):
            with pytest.raises(ValueError, match="z_reading"):
                kind(z_reading=_named(other))
    # The reading a value is written under, too.
    assert time.text(_named("rfc9557")) == "01:02:03Z"
    assert time.text(_named("rfc3339")) == "01:02:03-00:00"
    assert stamp.text(_named("rfc9557")) == "2026-01-31T01:02:03Z"
    with pytest.raises(ValueError, match="z_reading"):
        time.text(_named("other"))
    # And the reading of a zero offset that a host's value cannot say.
    zero = host.time(1, 2, 3, tzinfo=host.UTC)
    assert OffsetTime.from_time(zero, zero_offset=_named("unknown")).unknown_offset is True
    assert OffsetTime.from_time(zero, zero_offset=_named("known")).unknown_offset is False
    with pytest.raises(ValueError, match="zero_offset"):
        OffsetTime.from_time(zero, zero_offset=_named("other"))
    moment = host.datetime(2026, 1, 31, 1, 2, 3, tzinfo=host.UTC)
    assert OffsetDateTime.from_datetime(moment, zero_offset=_named("unknown")).unknown_offset
    assert CALLED == []


def _claiming(base: type, claimed: type) -> Any:
    """A class of ``base`` whose ``__class__`` claims ``claimed``, as a caller's object may, and
    records each time it is asked: ``isinstance`` asks it where the real type fails."""

    def claim(self: Any) -> type:
        CALLED.append(f"__class__ {claimed.__name__}")
        return claimed

    return type(f"Claiming{claimed.__name__}", (base,), {"__class__": property(claim)})


_CLAIMS_STR = _claiming(bytes, str)
_CLAIMS_INT = _claiming(object, int)
_CLAIMS_BOOL = _claiming(object, bool)
_CLAIMS_BYTES = _claiming(object, bytes)
_CLAIMS_BOOL_INT = _claiming(int, bool)


class _Answers(NamedTuple):
    """The value a place answers, where it takes the object as the type it is."""

    value: Any


_PLUS_ONE = host.timezone(host.timedelta(hours=1))


def _claims(claimed: type) -> Any:
    return _claiming(object, claimed)()


_ZERO = host.time(1, 2, 3, tzinfo=host.UTC)
_MOMENT = host.datetime(2026, 1, 31, 1, 2, 3, tzinfo=host.UTC)
_TIME = OffsetTime(1, 2, 3, offset_minutes=0)
_STAMP = OffsetDateTime(2026, 1, 31, 1, 2, 3, offset_minutes=0)

# Each place the library tells a caller's object by its type, with an object of another type whose
# ``__class__`` claims the type wanted, and what the library answers: its own ``TypeError``, whose
# message names the real type, or for ``==`` no equality. Then each place that tells a type
# apart from one it takes, with an object of the type taken whose ``__class__`` claims the other,
# and the value the library answers of it.
_TOLD: list[tuple[str, Callable[[], Any], Any]] = [
    # A text to write as given, and a named option: ``check_str``, ``z_reading_of`` and the reading
    # of ``zero_offset``.
    ("write_str", lambda: DurationFormat.STANDARD.write_str(_CLAIMS_STR(b"PT1S")), "text"),
    (
        "is_writable_str",
        lambda: DurationFormat.STANDARD.is_writable_str(_CLAIMS_STR(b"PT1S")),
        "text",
    ),
    ("TimeFormat z_reading", lambda: TimeFormat(z_reading=_CLAIMS_STR(b"rfc3339")), "z_reading"),
    (
        "DateTimeFormat z_reading",
        lambda: DateTimeFormat(z_reading=_CLAIMS_STR(b"rfc3339")),
        "z_reading",
    ),
    ("text z_reading", lambda: _TIME.text(_CLAIMS_STR(b"rfc3339")), "z_reading"),
    (
        "from_time zero_offset",
        lambda: OffsetTime.from_time(_ZERO, zero_offset=_CLAIMS_STR(b"known")),
        "zero_offset",
    ),
    (
        "from_datetime zero_offset",
        lambda: OffsetDateTime.from_datetime(_MOMENT, zero_offset=_CLAIMS_STR(b"known")),
        "zero_offset",
    ),
    # A text to read that is neither a ``str`` nor octets.
    ("read", lambda: DurationFormat.STANDARD.read(_CLAIMS_BYTES()), "the text"),
    ("is_valid", lambda: DurationFormat.STANDARD.is_valid(_CLAIMS_BYTES()), "the text"),
    # A figure: a field of a value, a field to write, and an option.
    ("Date field", lambda: Date(_CLAIMS_INT(), 1, 1), "year"),
    ("write_value field", lambda: DateFormat.STANDARD.write_value(_CLAIMS_INT(), 1, 1), "year"),
    ("max_length", lambda: DurationFormat(max_length=_CLAIMS_INT()), "max_length"),
    ("epoch-seconds min", lambda: EpochSecondsFormat(min=_CLAIMS_INT()), "min"),
    ("EpochInstant", lambda: EpochInstant(_CLAIMS_INT()), "nanoseconds"),
    (
        "unknown_offset",
        lambda: OffsetTime(1, 2, 3, offset_minutes=0, unknown_offset=_CLAIMS_BOOL()),
        "unknown_offset",
    ),
    # A host's value to convert.
    ("from_date", lambda: Date.from_date(_claims(host.date)), "datetime.date"),
    (
        "from_time",
        lambda: OffsetTime.from_time(_claims(host.time), zero_offset="known"),
        "datetime.time",
    ),
    (
        "from_datetime",
        lambda: OffsetDateTime.from_datetime(_claims(host.datetime), zero_offset="known"),
        "datetime.datetime",
    ),
    (
        "EpochInstant.from_datetime",
        lambda: EpochInstant.from_datetime(_claims(host.datetime)),
        "datetime.datetime",
    ),
    (
        "from_timedelta",
        lambda: Duration.from_timedelta(_claims(host.timedelta)),
        "datetime.timedelta",
    ),
    ("write_int", lambda: DurationFormat.STANDARD.write_int(_CLAIMS_INT()), "nanoseconds"),
    ("epoch-seconds write", lambda: EpochSecondsFormat.STANDARD.write(_CLAIMS_INT()), "seconds"),
    # A value of the library's own: a bound, a multiple and the two comparisons; the orders are
    # below.
    ("DateFormat max", lambda: DateFormat(max=_claims(Date)), "max"),
    ("TimeFormat min", lambda: TimeFormat(min=_claims(OffsetTime)), "min"),
    (
        "DurationFormat multiple_of",
        lambda: DurationFormat(multiple_of=_claims(Duration)),
        "multiple_of",
    ),
    ("PeriodFormat multiple_of", lambda: PeriodFormat(multiple_of=_claims(Period)), "multiple_of"),
    ("compare_times", lambda: compare_times(_TIME, _claims(OffsetTime)), "OffsetTime"),
    (
        "compare_date_times",
        lambda: compare_date_times(_STAMP, _claims(OffsetDateTime)),
        "OffsetDateTime",
    ),
    ("compare_times first", lambda: compare_times(_claims(OffsetTime), _TIME), "OffsetTime"),
    (
        "compare_date_times first",
        lambda: compare_date_times(_claims(OffsetDateTime), _STAMP),
        "OffsetDateTime",
    ),
    # A value to write, of each format, and a flag.
    ("DateFormat write", lambda: DateFormat.STANDARD.write(_claims(Date)), "must be a Date"),
    ("DateFormat is_writable", lambda: DateFormat.STANDARD.is_writable(_claims(Date)), "a Date"),
    ("TimeFormat write", lambda: TimeFormat.STANDARD.write(_claims(OffsetTime)), "OffsetTime"),
    (
        "TimeFormat is_writable",
        lambda: TimeFormat.STANDARD.is_writable(_claims(OffsetTime)),
        "OffsetTime",
    ),
    (
        "DateTimeFormat write",
        lambda: DateTimeFormat.STANDARD.write(_claims(OffsetDateTime)),
        "OffsetDateTime",
    ),
    (
        "DateTimeFormat is_writable",
        lambda: DateTimeFormat.STANDARD.is_writable(_claims(OffsetDateTime)),
        "OffsetDateTime",
    ),
    ("DurationFormat write", lambda: DurationFormat.STANDARD.write(_claims(Duration)), "Duration"),
    (
        "DurationFormat is_writable",
        lambda: DurationFormat.STANDARD.is_writable(_claims(Duration)),
        "Duration",
    ),
    ("PeriodFormat write", lambda: PeriodFormat.STANDARD.write(_claims(Period)), "Period"),
    (
        "PeriodFormat is_writable",
        lambda: PeriodFormat.STANDARD.is_writable(_claims(Period)),
        "Period",
    ),
    (
        "write_epoch_instant",
        lambda: EpochSecondsFormat.STANDARD.write_epoch_instant(_claims(EpochInstant)),
        "EpochInstant",
    ),
    (
        "is_writable_epoch_instant",
        lambda: EpochSecondsFormat.STANDARD.is_writable_epoch_instant(_claims(EpochInstant)),
        "EpochInstant",
    ),
    (
        "allow_leading_zeros",
        lambda: EpochSecondsFormat(allow_leading_zeros=_CLAIMS_BOOL()),
        "allow_leading_zeros",
    ),
    # An object of the type taken that claims one refused: an ``int`` that claims a ``bool``, a
    # host's ``date`` or ``time`` that claims a ``datetime``. ``isinstance`` would refuse it, or
    # read a time's offset by the method of a ``datetime``.
    (
        "Date field claims bool",
        lambda: Date(_CLAIMS_BOOL_INT(2026), 1, 31),
        _Answers(Date(2026, 1, 31)),
    ),
    (
        "max_length claims bool",
        lambda: DurationFormat(max_length=_CLAIMS_BOOL_INT(64)),
        _Answers(DurationFormat.STANDARD),
    ),
    (
        "write_int claims bool",
        lambda: DurationFormat.STANDARD.write_int(_CLAIMS_BOOL_INT(10**9)),
        _Answers("PT1S"),
    ),
    (
        "from_date claims datetime",
        lambda: Date.from_date(_claiming(host.date, host.datetime)(2026, 1, 31)),
        _Answers(Date(2026, 1, 31)),
    ),
    (
        "from_time claims datetime",
        lambda: OffsetTime.from_time(
            _claiming(host.time, host.datetime)(1, 2, tzinfo=_PLUS_ONE), zero_offset="known"
        ),
        _Answers(OffsetTime(1, 2, 0, offset_minutes=60)),
    ),
]


@pytest.mark.parametrize("told", _TOLD, ids=lambda told: told[0])
def test_an_object_is_told_by_its_own_type_and_never_by_the_class_it_claims(
    told: tuple[str, Callable[[], Any], Any],
) -> None:
    # ``isinstance`` would ask the object's ``__class__`` and take its word: then a ``bytes`` is
    # judged a text to write, and a stranger's attributes are read as a value's.
    _, call, answer = told
    CALLED.clear()
    if type(answer) is _Answers:
        assert call() == answer.value
    else:
        with pytest.raises(TypeError, match=answer):
            call()
    assert CALLED == []


def test_a_value_is_equal_to_no_object_that_claims_its_class_and_has_no_order_with_one() -> None:
    CALLED.clear()
    values: list[Any] = [Date(2026, 1, 31), _TIME, _STAMP, Duration(1), Period(1), EpochInstant(1)]
    values += [kind.STANDARD for kind in FORMATS]
    for value in values:
        claiming = _claims(type(value))
        # On either side, ``==`` and ``!=`` answer and raise nothing, and the hash is the value's.
        assert value != claiming
        assert not value == claiming  # noqa: SIM201
        assert claiming != value
        assert not claiming == value  # noqa: SIM201
        assert hash(value) == hash(copy.copy(value))
        assert value not in {claiming}
        for order in (operator.lt, operator.le, operator.gt, operator.ge):
            if type(value) not in (Date, Duration, Period, EpochInstant):
                continue  # no order: a time and a date-time are ordered by compare_times
            with pytest.raises(TypeError, match="not supported"):
                order(value, claiming)
            with pytest.raises(TypeError, match="not supported"):
                order(claiming, value)
    assert CALLED == []


def _lying_delta_method(name: str) -> Callable[..., Any]:
    def method(self: Any, *args: Any) -> Any:
        CALLED.append(name)
        return 7

    return method


# A ``timedelta`` subclass whose arithmetic, comparisons and fields all lie, and record each call.
_LyingDelta: Any = type(
    "LyingDelta",
    (host.timedelta,),
    {
        **{
            name: _lying_delta_method(name)
            for name in (
                "__floordiv__",
                "__truediv__",
                "__mod__",
                "__divmod__",
                "__mul__",
                "__add__",
                "__sub__",
                "__neg__",
                "__abs__",
                "__bool__",
                "__eq__",
                "__lt__",
                "__gt__",
                "__hash__",
                "total_seconds",
            )
        },
        "days": property(_lying_delta_method("days")),
        "seconds": property(_lying_delta_method("seconds")),
        "microseconds": property(_lying_delta_method("microseconds")),
    },
)


class _LyingZone(host.tzinfo):
    """A caller's zone whose offset is a ``timedelta`` subclass that lies."""

    def __init__(self, offset: host.timedelta) -> None:
        self._offset = offset

    def utcoffset(self, moment: object) -> host.timedelta:
        return self._offset

    def dst(self, moment: object) -> None:
        return None

    def tzname(self, moment: object) -> str:
        return "lying"


def test_a_timedelta_of_a_subclass_is_read_by_its_fields_and_none_of_its_methods() -> None:
    CALLED.clear()
    assert Duration.from_timedelta(_LyingDelta(seconds=1)) == Duration(10**9)
    assert Duration.from_timedelta(_LyingDelta(days=-1, microseconds=1)).nanoseconds == (
        -86_400 * 10**9 + 1000
    )
    # An offset a caller's zone answers, of a time, a date-time and an instant.
    zone = _LyingZone(_LyingDelta(minutes=90))
    assert OffsetTime.from_time(host.time(1, 2, 3, tzinfo=zone), zero_offset="known") == (
        OffsetTime(1, 2, 3, offset_minutes=90)
    )
    moment = host.datetime(2026, 1, 31, 1, 2, 3, 4, tzinfo=zone)
    assert OffsetDateTime.from_datetime(moment, zero_offset="known") == OffsetDateTime(
        2026, 1, 31, 1, 2, 3, 4000, offset_minutes=90
    )
    assert EpochInstant.from_datetime(moment) == EpochInstant(
        OffsetDateTime(2026, 1, 31, 1, 2, 3, 4000, offset_minutes=90).epoch_nanoseconds()
    )
    behind = host.datetime(2026, 1, 31, tzinfo=_LyingZone(_LyingDelta(minutes=-90)))
    assert OffsetDateTime.from_datetime(behind, zero_offset="known").offset_minutes == -90
    # An offset of no whole number of minutes is refused by its own fields too.
    half = host.datetime(2026, 1, 31, tzinfo=_LyingZone(_LyingDelta(seconds=30)))
    with pytest.raises(ValueError, match="whole number of minutes"):
        OffsetDateTime.from_datetime(half, zero_offset="known")
    assert CALLED == []
