"""
Reads and writes the dates, times and date-times of RFC 3339 section 5.6, the durations and
periods that XML Schema 1.1 Part 2 sections 3.4.26 and 3.4.27 cut from ISO 8601's duration, and a
count of seconds from the epoch as POSIX counts them, each strictly.

Five values, each a small immutable type of this library's own, since the standard library's
``datetime`` begins at year 1 and drops the places past six of a second: ``Date``, ``OffsetTime``,
``OffsetDateTime``, ``Duration`` and ``Period``. ``str`` of each is its text. ``to_date``,
``to_time``, ``to_datetime`` and ``to_timedelta`` convert to the host's types, and ``from_date``
and its like from them, each refusing a value that would lose a digit or a year. An
``EpochInstant`` is an instant, a count of nanoseconds from the epoch of any size.

A format reads a text to a value and writes one back as text, under one set of options:
``DateFormat``, ``TimeFormat``, ``DateTimeFormat``, ``DurationFormat``, ``PeriodFormat`` and
``EpochSecondsFormat``, each with ``STANDARD``, the format of no option. A read takes a ``str`` or
octets, and a range of it. Beside each read is one whose name begins ``try_``, which answers None
in place of a refusal, and ``is_valid``; ``read_value`` hands a function of the caller's the
fields, and ``write_value`` writes them back.

A refusal of a text is a ``DateTimeParserError`` or a ``SpanParserError``, each a ``ValueError``:
a ``DateTimeSyntaxError`` or ``SpanSyntaxError`` with a reason and an index, a constraint error
that names the option broken, or a limit error, ``DateTimeLimitError`` or ``SpanLimitError``, with
the limit, its ``bound`` and an index. A write of fields that the form has no text for is a
``DateTimeTextError`` or a ``SpanTextError``. A format made with refusals of the caller's own
raises what they answer.

A trailing ``Z`` is the unknown offset, as RFC 9557 section 2.2 reads it, and ``+00:00`` a known 0.
``TimeFormat`` and ``DateTimeFormat`` take ``z_reading="rfc3339"`` to read and write RFC 3339 as
first written, and ``text(z_reading)`` of a value writes under either reading.

A duration or a period of more than 64 code points is refused before it is read, unless a
``DurationFormat`` or a ``PeriodFormat`` is made with a larger ``max_length``, to 512 at most. A
write is held to the same length.

The package is ``ltr8.datetime``. Import its names, ``from ltr8.datetime import Date``: ``from
ltr8 import datetime`` hides the standard library's module of the same name.
"""

from ._errors import (
    Constraint,
    DateTimeConstraintError,
    DateTimeLimitError,
    DateTimeParserError,
    DateTimeReason,
    DateTimeSyntaxError,
    DateTimeTextError,
    DateTimeTextReason,
    Limit,
    SpanConstraintError,
    SpanLimitError,
    SpanParserError,
    SpanReason,
    SpanSyntaxError,
    SpanTextError,
    SpanTextReason,
)
from ._formats import (
    DateFormat,
    DateTimeFormat,
    DurationFormat,
    EpochSecondsFormat,
    PeriodFormat,
    TimeFormat,
)
from ._options import Octets
from ._values import (
    Date,
    Duration,
    EpochInstant,
    OffsetDateTime,
    OffsetTime,
    Period,
    ZeroOffset,
    ZReading,
    compare_date_times,
    compare_times,
)

__all__ = [
    "Constraint",
    "Date",
    "DateFormat",
    "DateTimeConstraintError",
    "DateTimeFormat",
    "DateTimeLimitError",
    "DateTimeParserError",
    "DateTimeReason",
    "DateTimeSyntaxError",
    "DateTimeTextError",
    "DateTimeTextReason",
    "Duration",
    "DurationFormat",
    "EpochInstant",
    "EpochSecondsFormat",
    "Limit",
    "Octets",
    "OffsetDateTime",
    "OffsetTime",
    "Period",
    "PeriodFormat",
    "SpanConstraintError",
    "SpanLimitError",
    "SpanParserError",
    "SpanReason",
    "SpanSyntaxError",
    "SpanTextError",
    "SpanTextReason",
    "TimeFormat",
    "ZReading",
    "ZeroOffset",
    "compare_date_times",
    "compare_times",
]

# Shown, and pickled, by the name a caller imports it by.
for _public in (
    Date,
    DateFormat,
    DateTimeConstraintError,
    DateTimeFormat,
    DateTimeLimitError,
    DateTimeParserError,
    DateTimeSyntaxError,
    DateTimeTextError,
    Duration,
    DurationFormat,
    EpochInstant,
    EpochSecondsFormat,
    OffsetDateTime,
    OffsetTime,
    Period,
    PeriodFormat,
    SpanConstraintError,
    SpanLimitError,
    SpanParserError,
    SpanSyntaxError,
    SpanTextError,
    TimeFormat,
    compare_date_times,
    compare_times,
):
    _public.__module__ = __name__
# And the protocols of a refusal of the caller's, which each format holds, by the same name:
# ``DateFormat.ReadRefusal`` is found by it in this package.
for _format in (
    DateFormat,
    DateTimeFormat,
    DurationFormat,
    EpochSecondsFormat,
    PeriodFormat,
    TimeFormat,
):
    _format.ReadRefusal.__module__ = __name__
    _format.WriteRefusal.__module__ = __name__
del _public, _format
