"""The parsers made from options: one for each value."""

import sys
from collections.abc import Callable
from functools import partial
from typing import Any, final

from ._errors import (
    Constraint,
    DateTimeParserError,
    SpanParserError,
    date_time_constraint,
    span_constraint,
)
from ._scan import read_date, read_date_time, read_duration, read_period, read_time, span
from ._values import (
    MAX_LENGTH,
    UPPER_BOUND,
    Date,
    Duration,
    OffsetDateTime,
    OffsetTime,
    Period,
    ZReading,
    _read_span,
    _utc_time_of_day,
    z_reading_of,
)

_BOUNDS = ("min", "exclusive_min", "max", "exclusive_max")


def _no_subclass(cls: type) -> None:
    # ``@final`` binds a type checker alone: a subclass could change what ``violation`` and ``==``
    # read, and the fields are read as they are held.
    raise TypeError(f"a {cls.__name__} cannot be subclassed")


def _whole(name: str, given: object) -> int | None:
    if given is None:
        return None
    # A bool is an int in Python, and no number of code points or digits.
    if not isinstance(given, int) or isinstance(given, bool):
        raise TypeError(f"{name} must be an int, not {type(given).__name__}")
    # A plain int, made before it is compared: an ``int`` subclass may compare as it likes, and an
    # ``IntEnum`` would otherwise be shown and pickled as itself.
    return int.__index__(given)


def _digits(given: object) -> int:
    """The most fraction digits, 9 where none is set, since a fraction is of nine at the most."""
    whole = _whole("fraction_digits", given)
    if whole is None:
        return 9
    if not 0 <= whole <= 9:
        raise ValueError("fraction_digits is not 0 to 9")
    return whole


def _lengths(min_length: object, max_length: object) -> tuple[int, int]:
    """The least and the most, each at what unset is, once the options are judged."""
    least = _whole("min_length", min_length)
    most = _whole("max_length", max_length)
    if least is not None and least < 0:
        raise ValueError("min_length is below 0")
    if most is not None and most <= 0:
        raise ValueError("max_length is not above 0")
    if most is not None and most > UPPER_BOUND:
        raise ValueError(f"max_length is above {UPPER_BOUND}, the upper bound")
    resolved = MAX_LENGTH if most is None else most
    if least is not None and least > resolved:
        raise ValueError("min_length is above max_length, set or by default")
    return 0 if least is None else least, resolved


class _Bounds:
    """The four bounds of a parser and what each judges, held with the order key of each."""

    __slots__ = ("keys", "values")

    keys: tuple[Any, ...]
    values: tuple[Any, ...]

    def __init__(
        self,
        kind: type,
        key: Callable[[Any], Any],
        bounds: tuple[object, object, object, object],
    ) -> None:
        for name, bound in zip(_BOUNDS, bounds, strict=True):
            if bound is not None and not isinstance(bound, kind):
                raise TypeError(f"{name} must be a {kind.__name__}, not {type(bound).__name__}")
        low, low_exclusive, high, high_exclusive = bounds
        if low is not None and low_exclusive is not None:
            raise ValueError("min and exclusive_min are both set")
        if high is not None and high_exclusive is not None:
            raise ValueError("max and exclusive_max are both set")
        keys = tuple(None if bound is None else key(bound) for bound in bounds)
        lower = keys[0] if keys[0] is not None else keys[1]
        upper = keys[2] if keys[2] is not None else keys[3]
        if lower is not None and upper is not None:
            if lower > upper:
                raise ValueError("the lower bound is after the upper")
            if lower == upper and (low_exclusive is not None or high_exclusive is not None):
                raise ValueError("the lower bound is at the upper, and one of them is exclusive")
        self.values = bounds
        self.keys = keys

    def broken(self, key: Any) -> Constraint | None:
        """The bound that the key breaks, the first of the four in the order that they are named."""
        low, low_exclusive, high, high_exclusive = self.keys
        if low is not None and key < low:
            return "MIN"
        if low_exclusive is not None and key <= low_exclusive:
            return "EXCLUSIVE_MIN"
        if high is not None and key > high:
            return "MAX"
        if high_exclusive is not None and key >= high_exclusive:
            return "EXCLUSIVE_MAX"
        return None


# The nanoseconds in a unit of 10^-n seconds, for n from 0 to 9.
_STEPS = (10**9, 10**8, 10**7, 10**6, 10**5, 10**4, 10**3, 10**2, 10, 1)


def _fraction_broken(nanoseconds: int, digits: int) -> bool:
    """Whether a fraction is no whole number of 10^-digits seconds."""
    return nanoseconds % _STEPS[digits] != 0


def _date_key(date: Date) -> tuple[int, int, int]:
    return date._key()


def _time_key(time: OffsetTime) -> int:
    return _utc_time_of_day(
        time.hour, time.minute, time.second, time.nanosecond, time.offset_minutes
    )


def _date_time_key(value: OffsetDateTime) -> int:
    return value.epoch_nanoseconds()


def _nanoseconds(duration: Duration) -> int:
    return duration.nanoseconds


def _months(period: Period) -> int:
    return period.months


@final
class DateParser:
    """
    Reads a date as ``Date.parse`` does, with bounds. It is immutable, so it may be shared between
    threads. Two parsers made of the same options are equal, and equal parsers answer every text
    alike. Every option is by keyword and is unset where it is None.

    A bound is a ``Date``, not a text. ``min`` admits the bound and after it, ``exclusive_min``
    after it, ``max`` the bound and before, ``exclusive_max`` before. The options are refused where
    ``min`` and ``exclusive_min`` are both set, or ``max`` and ``exclusive_max``, and where the
    lower bound is after the upper, or at it where either is exclusive.

    Args:
        min: The first date admitted, or None.
        exclusive_min: The date that the dates admitted come after, or None.
        max: The last date admitted, or None.
        exclusive_max: The date that the dates admitted come before, or None.

    Raises:
        TypeError: if a bound is no ``Date``.
        ValueError: if the options admit nothing in the ways above.
    """

    __slots__ = ("_bounds",)

    _bounds: _Bounds

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        min: Date | None = None,
        exclusive_min: Date | None = None,
        max: Date | None = None,
        exclusive_max: Date | None = None,
    ) -> None:
        object.__setattr__(
            self, "_bounds", _Bounds(Date, _date_key, (min, exclusive_min, max, exclusive_max))
        )

    @property
    def min(self) -> Date | None:
        """The first date admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> Date | None:
        """The date that the dates admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> Date | None:
        """The last date admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> Date | None:
        """The date that the dates admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Date:
        """
        As ``Date.parse`` reads, held to the options.

        Raises:
            DateTimeSyntaxError: if the text is no date.
            DateTimeConstraintError: if the date is one that the bounds refuse.
            TypeError: if the text is not a ``str`` or an index is no ``int``.
        """
        date = Date._of(*read_date(text, *span(text, pos, endpos)))
        broken = self._bounds.broken(date._key())
        if broken is not None:
            raise date_time_constraint(broken)
        return date

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Date | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return self.parse(text, pos, endpos)
        except DateTimeParserError:
            return None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return self.try_parse(text, pos, endpos) is not None

    def violation(self, value: Date, /) -> Constraint | None:
        """
        The bound that the date breaks, the first of ``'MIN'``, ``'EXCLUSIVE_MIN'``, ``'MAX'`` and
        ``'EXCLUSIVE_MAX'``, or None.

        Raises:
            TypeError: if the argument is no ``Date``.
        """
        if not isinstance(value, Date):
            raise TypeError(f"a Date is wanted, not a {type(value).__name__}")
        return self._bounds.broken(value._key())

    def _given(self) -> dict[str, Any]:
        return {n: v for n, v in zip(_BOUNDS, self._bounds.values, strict=True) if v is not None}

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DateParser):
            return NotImplemented
        return self._bounds.values == other._bounds.values

    def __hash__(self) -> int:
        return hash((DateParser, *self._bounds.values))

    def __repr__(self) -> str:
        return "DateParser(" + ", ".join(f"{n}={v!r}" for n, v in self._given().items()) + ")"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a DateParser does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a DateParser does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(DateParser, **self._given()), ()


@final
class OffsetTimeParser:
    """
    Reads a time with its offset as ``OffsetTime.parse`` does, with bounds and a limit on the
    fraction. It is immutable, so it may be shared between threads. Two parsers made of the same
    options, once resolved, are equal, and equal parsers answer every text alike:
    ``fraction_digits=9`` and none make one parser. Every option is by keyword and is unset where it
    is None.

    A bound is an ``OffsetTime``, not a text, and is judged by the order of ``compare_times``, so
    that a time level with the bound is at it. ``min`` admits the bound and after it,
    ``exclusive_min`` after it, ``max`` the bound and before, ``exclusive_max`` before.
    ``fraction_digits`` admits a fraction that is a whole number of 10^-n seconds, n from 0 to 9.
    The options are refused where ``min`` and ``exclusive_min`` are both set, or ``max`` and
    ``exclusive_max``, where the lower bound is after the upper, or at it where either is exclusive,
    and where ``fraction_digits`` is outside 0 to 9.

    ``z_reading`` says how ``Z`` is read: ``"rfc9557"``, the default, reads ``Z``, ``z`` and
    ``-00:00`` as the unknown offset and ``+00:00`` as a known 0; ``"rfc3339"`` reads ``Z``, ``z``
    and ``+00:00`` as a known 0 and ``-00:00`` as the unknown offset. It is no constraint: it
    refuses no text, and no bound's answer moves. The value does not keep it, so write with the
    same reading, ``value.text(parser.z_reading)``, to give back the meaning of the text.

    The properties answer the options as they are held: ``fraction_digits`` at 9 where it was not
    set, which admits every fraction, and ``z_reading`` at ``"rfc9557"``.

    Args:
        min: The first value admitted, or None.
        exclusive_min: The value that the values admitted come after, or None.
        max: The last value admitted, or None.
        exclusive_max: The value that the values admitted come before, or None.
        fraction_digits: The most digits of a fraction that is not zero past them, or None.
        z_reading: ``"rfc9557"``, the default, or ``"rfc3339"``.

    Raises:
        TypeError: if a bound is no ``OffsetTime``, ``fraction_digits`` no ``int`` or
            ``z_reading`` no ``str``.
        ValueError: if the options admit nothing in the ways above, or ``z_reading`` is neither
            name.
    """

    __slots__ = ("_bounds", "_digits", "_z_reading")

    _bounds: _Bounds
    _digits: int
    _z_reading: ZReading

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        min: OffsetTime | None = None,
        exclusive_min: OffsetTime | None = None,
        max: OffsetTime | None = None,
        exclusive_max: OffsetTime | None = None,
        fraction_digits: int | None = None,
        z_reading: ZReading = "rfc9557",
    ) -> None:
        bounds = _Bounds(OffsetTime, _time_key, (min, exclusive_min, max, exclusive_max))
        object.__setattr__(self, "_digits", _digits(fraction_digits))
        object.__setattr__(self, "_z_reading", z_reading_of(z_reading))
        object.__setattr__(self, "_bounds", bounds)

    @property
    def min(self) -> OffsetTime | None:
        """The first value admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> OffsetTime | None:
        """The value that the values admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> OffsetTime | None:
        """The last value admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> OffsetTime | None:
        """The value that the values admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    @property
    def fraction_digits(self) -> int:
        """The most digits of a fraction that the parser admits: 9 where none was set."""
        return self._digits

    @property
    def z_reading(self) -> ZReading:
        """How the parser reads ``Z``: ``"rfc9557"``, the default, or ``"rfc3339"``."""
        return self._z_reading

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> OffsetTime:
        """
        As ``OffsetTime.parse`` reads, held to the options.

        Raises:
            DateTimeSyntaxError: if the text is not a time with its offset.
            DateTimeConstraintError: if the value is one that the options refuse.
            TypeError: if the text is not a ``str`` or an index is no ``int``.
        """
        value = OffsetTime._of(
            *read_time(text, *span(text, pos, endpos), self._z_reading == "rfc9557")
        )
        broken = self._violation(value)
        if broken is not None:
            raise date_time_constraint(broken)
        return value

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> OffsetTime | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return self.parse(text, pos, endpos)
        except DateTimeParserError:
            return None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return self.try_parse(text, pos, endpos) is not None

    def violation(self, value: OffsetTime, /) -> Constraint | None:
        """
        The option that the value breaks, the first of ``'FRACTION_DIGITS'``, ``'MIN'``,
        ``'EXCLUSIVE_MIN'``, ``'MAX'`` and ``'EXCLUSIVE_MAX'``, or None.

        Raises:
            TypeError: if the argument is no ``OffsetTime``.
        """
        if not isinstance(value, OffsetTime):
            raise TypeError(f"an OffsetTime is wanted, not a {type(value).__name__}")
        return self._violation(value)

    def _violation(self, value: OffsetTime) -> Constraint | None:
        if _fraction_broken(value.nanosecond, self._digits):
            return "FRACTION_DIGITS"
        return self._bounds.broken(_time_key(value))

    def _given(self) -> dict[str, Any]:
        given = {n: v for n, v in zip(_BOUNDS, self._bounds.values, strict=True) if v is not None}
        if self._digits != 9:
            given["fraction_digits"] = self._digits
        if self._z_reading != "rfc9557":
            given["z_reading"] = self._z_reading
        return given

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OffsetTimeParser):
            return NotImplemented
        return (self._bounds.values, self._digits, self._z_reading) == (
            other._bounds.values,
            other._digits,
            other._z_reading,
        )

    def __hash__(self) -> int:
        return hash((OffsetTimeParser, *self._bounds.values, self._digits, self._z_reading))

    def __repr__(self) -> str:
        return "OffsetTimeParser(" + ", ".join(f"{n}={v!r}" for n, v in self._given().items()) + ")"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an OffsetTimeParser does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an OffsetTimeParser does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(OffsetTimeParser, **self._given()), ()


@final
class OffsetDateTimeParser:
    """
    Reads a date-time as ``OffsetDateTime.parse`` does, with bounds and a limit on the fraction. It
    is immutable, so it may be shared between threads. Two parsers made of the same options, once
    resolved, are equal, and equal parsers answer every text alike: ``fraction_digits=9`` and none
    make one parser. Every option is by keyword and is unset where it is None.

    A bound is an ``OffsetDateTime``, not a text, and is judged by the order of
    ``compare_date_times``, so that a time level with the bound is at it. ``min`` admits the bound
    and after it, ``exclusive_min`` after it, ``max`` the bound and before, ``exclusive_max``
    before. ``fraction_digits`` admits a fraction that is a whole number of 10^-n seconds, n from 0
    to 9. The options are refused where ``min`` and ``exclusive_min`` are both set, or ``max`` and
    ``exclusive_max``, where the lower bound is after the upper, or at it where either is exclusive,
    and where ``fraction_digits`` is outside 0 to 9.

    ``z_reading`` says how ``Z`` is read: ``"rfc9557"``, the default, reads ``Z``, ``z`` and
    ``-00:00`` as the unknown offset and ``+00:00`` as a known 0; ``"rfc3339"`` reads ``Z``, ``z``
    and ``+00:00`` as a known 0 and ``-00:00`` as the unknown offset. It is no constraint: it
    refuses no text, and no bound's answer moves. The value does not keep it, so write with the
    same reading, ``value.text(parser.z_reading)``, to give back the meaning of the text.

    The properties answer the options as they are held: ``fraction_digits`` at 9 where it was not
    set, which admits every fraction, and ``z_reading`` at ``"rfc9557"``.

    Args:
        min: The first value admitted, or None.
        exclusive_min: The value that the values admitted come after, or None.
        max: The last value admitted, or None.
        exclusive_max: The value that the values admitted come before, or None.
        fraction_digits: The most digits of a fraction that is not zero past them, or None.
        z_reading: ``"rfc9557"``, the default, or ``"rfc3339"``.

    Raises:
        TypeError: if a bound is no ``OffsetDateTime``, ``fraction_digits`` no ``int`` or
            ``z_reading`` no ``str``.
        ValueError: if the options admit nothing in the ways above, or ``z_reading`` is neither
            name.
    """

    __slots__ = ("_bounds", "_digits", "_z_reading")

    _bounds: _Bounds
    _digits: int
    _z_reading: ZReading

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        min: OffsetDateTime | None = None,
        exclusive_min: OffsetDateTime | None = None,
        max: OffsetDateTime | None = None,
        exclusive_max: OffsetDateTime | None = None,
        fraction_digits: int | None = None,
        z_reading: ZReading = "rfc9557",
    ) -> None:
        bounds = _Bounds(OffsetDateTime, _date_time_key, (min, exclusive_min, max, exclusive_max))
        object.__setattr__(self, "_digits", _digits(fraction_digits))
        object.__setattr__(self, "_z_reading", z_reading_of(z_reading))
        object.__setattr__(self, "_bounds", bounds)

    @property
    def min(self) -> OffsetDateTime | None:
        """The first value admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> OffsetDateTime | None:
        """The value that the values admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> OffsetDateTime | None:
        """The last value admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> OffsetDateTime | None:
        """The value that the values admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    @property
    def fraction_digits(self) -> int:
        """The most digits of a fraction that the parser admits: 9 where none was set."""
        return self._digits

    @property
    def z_reading(self) -> ZReading:
        """How the parser reads ``Z``: ``"rfc9557"``, the default, or ``"rfc3339"``."""
        return self._z_reading

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> OffsetDateTime:
        """
        As ``OffsetDateTime.parse`` reads, held to the options.

        Raises:
            DateTimeSyntaxError: if the text is not a date-time.
            DateTimeConstraintError: if the value is one that the options refuse.
            TypeError: if the text is not a ``str`` or an index is no ``int``.
        """
        value = OffsetDateTime._of(
            *read_date_time(text, *span(text, pos, endpos), self._z_reading == "rfc9557")
        )
        broken = self._violation(value)
        if broken is not None:
            raise date_time_constraint(broken)
        return value

    def try_parse(
        self, text: str, /, pos: int = 0, endpos: int = sys.maxsize
    ) -> OffsetDateTime | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return self.parse(text, pos, endpos)
        except DateTimeParserError:
            return None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return self.try_parse(text, pos, endpos) is not None

    def violation(self, value: OffsetDateTime, /) -> Constraint | None:
        """
        The option that the value breaks, the first of ``'FRACTION_DIGITS'``, ``'MIN'``,
        ``'EXCLUSIVE_MIN'``, ``'MAX'`` and ``'EXCLUSIVE_MAX'``, or None.

        Raises:
            TypeError: if the argument is no ``OffsetDateTime``.
        """
        if not isinstance(value, OffsetDateTime):
            raise TypeError(f"an OffsetDateTime is wanted, not a {type(value).__name__}")
        return self._violation(value)

    def _violation(self, value: OffsetDateTime) -> Constraint | None:
        if _fraction_broken(value.nanosecond, self._digits):
            return "FRACTION_DIGITS"
        return self._bounds.broken(_date_time_key(value))

    def _given(self) -> dict[str, Any]:
        given = {n: v for n, v in zip(_BOUNDS, self._bounds.values, strict=True) if v is not None}
        if self._digits != 9:
            given["fraction_digits"] = self._digits
        if self._z_reading != "rfc9557":
            given["z_reading"] = self._z_reading
        return given

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OffsetDateTimeParser):
            return NotImplemented
        return (self._bounds.values, self._digits, self._z_reading) == (
            other._bounds.values,
            other._digits,
            other._z_reading,
        )

    def __hash__(self) -> int:
        return hash((OffsetDateTimeParser, *self._bounds.values, self._digits, self._z_reading))

    def __repr__(self) -> str:
        return (
            "OffsetDateTimeParser("
            + ", ".join(f"{n}={v!r}" for n, v in self._given().items())
            + ")"
        )

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an OffsetDateTimeParser does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an OffsetDateTimeParser does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(OffsetDateTimeParser, **self._given()), ()


@final
class DurationParser:
    """
    Reads a duration as ``Duration.parse`` does, with a length of the text, bounds, a limit on the
    fraction and a step. It is immutable, so it may be shared between threads. Two parsers made of
    the same options, once resolved, are equal, and equal parsers answer every text alike:
    ``max_length=64`` and none make one parser, and so do ``min_length=0`` and none, and a
    ``multiple_of`` of one nanosecond, which admits every value, and none. A bound is held as
    written, so that ``min`` of a value and ``exclusive_min`` of the value before it are two
    parsers, although they admit alike. Every option is by keyword and is unset where it is None.

    ``max_length`` and ``min_length`` count the code points of the text, and are judged before
    any character is read: a text of a length they refuse is refused whatever else is wrong with it.
    ``max_length`` is 64 where it is not set, and 512 is the most it can be; ``min_length`` is 0
    where it is not set. A bound is a ``Duration``, not a text. ``min`` admits the bound and after
    it, ``exclusive_min`` after it, ``max`` the bound and before, ``exclusive_max`` before.
    ``multiple_of`` admits a magnitude that is a whole multiple of it, which is above 0. A fraction
    that is a whole number of 10^-n seconds is what ``fraction_digits`` admits, n from 0 to 9.

    The options are refused where ``min_length`` is below 0, where ``max_length`` is 0, below 0 or
    above 512, where ``min_length`` is above the ``max_length``, set or by default, where ``min``
    and ``exclusive_min`` are both set, or ``max`` and ``exclusive_max``, where the lower bound is
    after the upper, or at it where either is exclusive, and where ``multiple_of`` is not above 0 or
    ``fraction_digits`` is outside 0 to 9.

    The properties answer the options as they are held: ``max_length`` and ``min_length`` at their
    values where they were not set (64 and 0), and ``fraction_digits`` at 9.

    Args:
        max_length: The most code points, or None.
        min_length: The fewest, or None.
        min: The first value admitted, or None.
        exclusive_min: The value that the values admitted come after, or None.
        max: The last value admitted, or None.
        exclusive_max: The value that the values admitted come before, or None.
        fraction_digits: The most digits of a fraction that is not zero past them, or None.
        multiple_of: The step, or None.

    Raises:
        TypeError: if an option is of a wrong type, a ``bool`` for a number among them.
        ValueError: if the options admit nothing in the ways above.
    """

    __slots__ = ("_bounds", "_digits", "_least", "_most", "_multiple")

    _bounds: _Bounds
    _digits: int
    _least: int
    _most: int
    _multiple: Duration | None

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        max_length: int | None = None,
        min_length: int | None = None,
        min: Duration | None = None,
        exclusive_min: Duration | None = None,
        max: Duration | None = None,
        exclusive_max: Duration | None = None,
        fraction_digits: int | None = None,
        multiple_of: Duration | None = None,
    ) -> None:
        least, most = _lengths(min_length, max_length)
        bounds = _Bounds(Duration, _nanoseconds, (min, exclusive_min, max, exclusive_max))
        if multiple_of is not None:
            if not isinstance(multiple_of, Duration):
                raise TypeError(f"multiple_of must be a Duration, not {type(multiple_of).__name__}")
            if _nanoseconds(multiple_of) <= 0:
                raise ValueError("multiple_of is not above 0")
        object.__setattr__(self, "_least", least)
        object.__setattr__(self, "_most", most)
        object.__setattr__(self, "_bounds", bounds)
        object.__setattr__(self, "_digits", _digits(fraction_digits))
        # A step of one nanosecond admits every value, as no step does: it is held as none.
        step = None if multiple_of is not None and _nanoseconds(multiple_of) == 1 else multiple_of
        object.__setattr__(self, "_multiple", step)

    @property
    def max_length(self) -> int:
        """The most code points that the parser admits: 64 where none was set."""
        return self._most

    @property
    def min_length(self) -> int:
        """The fewest code points that the parser admits: 0 where none was set."""
        return self._least

    @property
    def min(self) -> Duration | None:
        """The first value admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> Duration | None:
        """The value that the values admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> Duration | None:
        """The last value admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> Duration | None:
        """The value that the values admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    @property
    def fraction_digits(self) -> int:
        """The most digits of a fraction that the parser admits: 9 where none was set."""
        return self._digits

    @property
    def multiple_of(self) -> Duration | None:
        """The step that a magnitude is a whole multiple of, or None."""
        return self._multiple

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Duration:
        """
        As ``Duration.parse`` reads, held to the options in place of the defaults.

        Raises:
            SpanSyntaxError: if the text is no duration.
            SpanConstraintError: if its length or its value is one that the options refuse.
            TypeError: if the text is not a ``str`` or an index is no ``int``.
        """
        value = Duration._of(read_duration(*_read_span(text, pos, endpos, self._least, self._most)))
        broken = self._violation(value)
        if broken is not None:
            raise span_constraint(broken)
        return value

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Duration | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return self.parse(text, pos, endpos)
        except SpanParserError:
            return None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return self.try_parse(text, pos, endpos) is not None

    def violation(self, value: Duration, /) -> Constraint | None:
        """
        The option that the value breaks, the first of ``'FRACTION_DIGITS'``, ``'MIN'``,
        ``'EXCLUSIVE_MIN'``, ``'MAX'``, ``'EXCLUSIVE_MAX'`` and ``'MULTIPLE_OF'``, or None. The
        lengths are of a text and no value has one: they are never named.

        Raises:
            TypeError: if the argument is no ``Duration``.
        """
        if not isinstance(value, Duration):
            raise TypeError(f"a Duration is wanted, not a {type(value).__name__}")
        return self._violation(value)

    def _violation(self, value: Duration) -> Constraint | None:
        if _fraction_broken(value.nanoseconds, self._digits):
            return "FRACTION_DIGITS"
        broken = self._bounds.broken(_nanoseconds(value))
        if broken is not None:
            return broken
        if self._multiple is not None and _nanoseconds(value) % _nanoseconds(self._multiple) != 0:
            return "MULTIPLE_OF"
        return None

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._most != MAX_LENGTH:
            given["max_length"] = self._most
        if self._least != 0:
            given["min_length"] = self._least
        given.update(
            {n: v for n, v in zip(_BOUNDS, self._bounds.values, strict=True) if v is not None}
        )
        if self._digits != 9:
            given["fraction_digits"] = self._digits
        if self._multiple is not None:
            given["multiple_of"] = self._multiple
        return given

    def _key(self) -> tuple[object, ...]:
        return (self._least, self._most, *self._bounds.values, self._digits, self._multiple)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DurationParser):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((DurationParser, *self._key()))

    def __repr__(self) -> str:
        return "DurationParser(" + ", ".join(f"{n}={v!r}" for n, v in self._given().items()) + ")"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a DurationParser does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a DurationParser does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(DurationParser, **self._given()), ()


@final
class PeriodParser:
    """
    Reads a period as ``Period.parse`` does, with a length of the text, bounds and a step. It is
    immutable, so it may be shared between threads. Two parsers made of the same options, once
    resolved, are equal, and equal parsers answer every text alike: ``max_length=64`` and none make
    one parser, and so do ``min_length=0`` and none, and a ``multiple_of`` of one month, which
    admits every value, and none. A bound is held as written, so that ``min`` of a value and
    ``exclusive_min`` of the value before it are two parsers, although they admit alike. Every
    option is by keyword and is unset where it is None.

    ``max_length`` and ``min_length`` count the code points of the text, and are judged before
    any character is read: a text of a length they refuse is refused whatever else is wrong with
    it. ``max_length`` is 64 where it is not set, and 512 is the most it can be; ``min_length`` is
    0 where it is not set. A bound is a ``Period``, not a text. ``min`` admits the bound and after
    it, ``exclusive_min`` after it, ``max`` the bound and before, ``exclusive_max`` before.
    ``multiple_of`` admits a magnitude that is a whole multiple of it, which is above 0.

    The options are refused where ``min_length`` is below 0, where ``max_length`` is 0, below 0 or
    above 512, where ``min_length`` is above the ``max_length``, set or by default, where ``min``
    and ``exclusive_min`` are both set, or ``max`` and ``exclusive_max``, where the lower bound is
    after the upper, or at it where either is exclusive, and where ``multiple_of`` is not above 0.

    The properties answer the options as they are held: ``max_length`` and ``min_length`` at their
    values where they were not set (64 and 0).

    Args:
        max_length: The most code points, or None.
        min_length: The fewest, or None.
        min: The first value admitted, or None.
        exclusive_min: The value that the values admitted come after, or None.
        max: The last value admitted, or None.
        exclusive_max: The value that the values admitted come before, or None.
        multiple_of: The step, or None.

    Raises:
        TypeError: if an option is of a wrong type, a ``bool`` for a number among them.
        ValueError: if the options admit nothing in the ways above.
    """

    __slots__ = ("_bounds", "_digits", "_least", "_most", "_multiple")

    _bounds: _Bounds
    _digits: int
    _least: int
    _most: int
    _multiple: Period | None

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        max_length: int | None = None,
        min_length: int | None = None,
        min: Period | None = None,
        exclusive_min: Period | None = None,
        max: Period | None = None,
        exclusive_max: Period | None = None,
        multiple_of: Period | None = None,
    ) -> None:
        least, most = _lengths(min_length, max_length)
        bounds = _Bounds(Period, _months, (min, exclusive_min, max, exclusive_max))
        if multiple_of is not None:
            if not isinstance(multiple_of, Period):
                raise TypeError(f"multiple_of must be a Period, not {type(multiple_of).__name__}")
            if _months(multiple_of) <= 0:
                raise ValueError("multiple_of is not above 0")
        object.__setattr__(self, "_least", least)
        object.__setattr__(self, "_most", most)
        object.__setattr__(self, "_bounds", bounds)
        object.__setattr__(self, "_digits", 9)
        # A step of one month admits every value, as no step does: it is held as none.
        step = None if multiple_of is not None and _months(multiple_of) == 1 else multiple_of
        object.__setattr__(self, "_multiple", step)

    @property
    def max_length(self) -> int:
        """The most code points that the parser admits: 64 where none was set."""
        return self._most

    @property
    def min_length(self) -> int:
        """The fewest code points that the parser admits: 0 where none was set."""
        return self._least

    @property
    def min(self) -> Period | None:
        """The first value admitted, or None."""
        return self._bounds.values[0]  # type: ignore[no-any-return]

    @property
    def exclusive_min(self) -> Period | None:
        """The value that the values admitted come after, or None."""
        return self._bounds.values[1]  # type: ignore[no-any-return]

    @property
    def max(self) -> Period | None:
        """The last value admitted, or None."""
        return self._bounds.values[2]  # type: ignore[no-any-return]

    @property
    def exclusive_max(self) -> Period | None:
        """The value that the values admitted come before, or None."""
        return self._bounds.values[3]  # type: ignore[no-any-return]

    @property
    def multiple_of(self) -> Period | None:
        """The step that a magnitude is a whole multiple of, or None."""
        return self._multiple

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Period:
        """
        As ``Period.parse`` reads, held to the options in place of the defaults.

        Raises:
            SpanSyntaxError: if the text is no period.
            SpanConstraintError: if its length or its value is one that the options refuse.
            TypeError: if the text is not a ``str`` or an index is no ``int``.
        """
        value = Period._of(read_period(*_read_span(text, pos, endpos, self._least, self._most)))
        broken = self._violation(value)
        if broken is not None:
            raise span_constraint(broken)
        return value

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Period | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return self.parse(text, pos, endpos)
        except SpanParserError:
            return None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return self.try_parse(text, pos, endpos) is not None

    def violation(self, value: Period, /) -> Constraint | None:
        """
        The option that the value breaks, the first of ``'MIN'``, ``'EXCLUSIVE_MIN'``,
        ``'MAX'``, ``'EXCLUSIVE_MAX'`` and ``'MULTIPLE_OF'``, or None. The lengths are of a text and
        no value has one: they are never named.

        Raises:
            TypeError: if the argument is no ``Period``.
        """
        if not isinstance(value, Period):
            raise TypeError(f"a Period is wanted, not a {type(value).__name__}")
        return self._violation(value)

    def _violation(self, value: Period) -> Constraint | None:
        broken = self._bounds.broken(_months(value))
        if broken is not None:
            return broken
        if self._multiple is not None and _months(value) % _months(self._multiple) != 0:
            return "MULTIPLE_OF"
        return None

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._most != MAX_LENGTH:
            given["max_length"] = self._most
        if self._least != 0:
            given["min_length"] = self._least
        given.update(
            {n: v for n, v in zip(_BOUNDS, self._bounds.values, strict=True) if v is not None}
        )
        if self._multiple is not None:
            given["multiple_of"] = self._multiple
        return given

    def _key(self) -> tuple[object, ...]:
        return (self._least, self._most, *self._bounds.values, self._multiple)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PeriodParser):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((PeriodParser, *self._key()))

    def __repr__(self) -> str:
        return "PeriodParser(" + ", ".join(f"{n}={v!r}" for n, v in self._given().items()) + ")"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a PeriodParser does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a PeriodParser does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(PeriodParser, **self._given()), ()
