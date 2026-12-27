"""
What the tests share of the formats: each format's read and write by the name of its value, so
that one test asks them all. A test that asks one format calls its methods by their own names.
"""

import sys
from typing import Any

from ltr8.datetime import (
    Date,
    DateFormat,
    DateTimeConstraintError,
    DateTimeFormat,
    Duration,
    DurationFormat,
    EpochInstant,
    EpochSecondsFormat,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodFormat,
    SpanConstraintError,
    TimeFormat,
)

# Each format, the value it reads and writes, and the name of that value in its methods.
NAMED: dict[Any, tuple[type, str]] = {
    DateFormat: (Date, "date"),
    TimeFormat: (OffsetTime, "offset_time"),
    DateTimeFormat: (OffsetDateTime, "offset_date_time"),
    DurationFormat: (Duration, "duration"),
    PeriodFormat: (Period, "period"),
    EpochSecondsFormat: (EpochInstant, "epoch_instant"),
}
FORMATS = tuple(NAMED)
# The format of each value.
FORMAT_OF: dict[type, Any] = {value: fmt for fmt, (value, _) in NAMED.items()}


def read_of(fmt: Any, text: Any, pos: Any = 0, endpos: Any = sys.maxsize) -> Any:
    """The format's read to its value."""
    return getattr(fmt, f"read_{NAMED[type(fmt)][1]}")(text, pos, endpos)


def try_read_of(fmt: Any, text: Any, pos: Any = 0, endpos: Any = sys.maxsize) -> Any:
    """The format's read to its value that answers None in place of a refusal."""
    return getattr(fmt, f"try_read_{NAMED[type(fmt)][1]}")(text, pos, endpos)


def write_of(fmt: Any, value: Any) -> str:
    """The format's write of its value."""
    written: str = getattr(fmt, f"write_{NAMED[type(fmt)][1]}")(value)
    return written


def is_writable_of(fmt: Any, value: Any) -> bool:
    """Whether the format writes its value."""
    answer: bool = getattr(fmt, f"is_writable_{NAMED[type(fmt)][1]}")(value)
    return answer


def violation(fmt: Any, value: Any) -> str | None:
    """
    The constraint that the format's write of the value names, or None where it writes it: the
    option that the value breaks, the first in the order the contract names them.
    """
    try:
        write_of(fmt, value)
    except (DateTimeConstraintError, SpanConstraintError) as error:
        if is_writable_of(fmt, value):
            raise AssertionError("is_writable is true of a value the write refuses") from None
        return error.constraint
    if not is_writable_of(fmt, value):
        raise AssertionError("is_writable is false of a value the write writes")
    return None
