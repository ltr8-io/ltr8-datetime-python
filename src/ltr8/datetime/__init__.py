"""
Reads and writes the dates, times and date-times of RFC 3339 section 5.6 and the durations and
periods that XML Schema 1.1 Part 2 sections 3.4.26 and 3.4.27 cut from ISO 8601's duration, each
strictly.

Five values, each a small immutable type of this library's own, since the standard library's
``datetime`` begins at year 1 and drops the places past six of a second: ``Date``, ``OffsetTime``,
``OffsetDateTime``, ``Duration`` and ``Period``. Each reads its text with ``parse``, and ``str``
of it is the text written. ``to_date``, ``to_time``, ``to_datetime`` and ``to_timedelta`` convert
to the host's types, and ``from_date`` and its like from them, each refusing a value that would
lose a digit or a year.

A refusal is a ``DateTimeParserError`` or a ``SpanParserError``, each a ``ValueError``: a
``DateTimeSyntaxError`` or ``SpanSyntaxError`` with a reason and an index, a constraint error that
names the option broken, or a limit error, ``DateTimeLimitError`` or ``SpanLimitError``, with the
limit, its ``bound`` and an index. Beside ``parse`` are ``try_parse``, which answers None for a
refusal, and ``is_valid``.

A trailing ``Z`` is the unknown offset, as RFC 9557 section 2.2 reads it, and ``+00:00`` a known 0.
``OffsetTimeParser`` and ``OffsetDateTimeParser`` take ``z_reading="rfc3339"`` to read RFC 3339 as
first written, and ``text(z_reading)`` of a value writes under either reading.

A duration or a period of more than 64 code points is refused before it is read, unless a
``DurationParser`` or a ``PeriodParser`` is made with a larger ``max_length``, to 512 at most. A
parser takes the other options too: ``min_length``, bounds, ``fraction_digits`` and
``multiple_of``.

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
    Limit,
    SpanConstraintError,
    SpanLimitError,
    SpanParserError,
    SpanReason,
    SpanSyntaxError,
)
from ._parsers import (
    DateParser,
    DurationParser,
    OffsetDateTimeParser,
    OffsetTimeParser,
    PeriodParser,
)
from ._values import (
    Date,
    Duration,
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
    "DateParser",
    "DateTimeConstraintError",
    "DateTimeLimitError",
    "DateTimeParserError",
    "DateTimeReason",
    "DateTimeSyntaxError",
    "Duration",
    "DurationParser",
    "Limit",
    "OffsetDateTime",
    "OffsetDateTimeParser",
    "OffsetTime",
    "OffsetTimeParser",
    "Period",
    "PeriodParser",
    "SpanConstraintError",
    "SpanLimitError",
    "SpanParserError",
    "SpanReason",
    "SpanSyntaxError",
    "ZReading",
    "ZeroOffset",
    "compare_date_times",
    "compare_times",
]

# Shown, and pickled, by the name a caller imports it by.
for _public in (
    Date,
    DateParser,
    DateTimeConstraintError,
    DateTimeLimitError,
    DateTimeParserError,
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
    SpanParserError,
    SpanSyntaxError,
    compare_date_times,
    compare_times,
):
    _public.__module__ = __name__
del _public
