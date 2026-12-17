# ltr8-datetime-python

`ltr8-datetime` reads and writes the dates, times and date-times of [RFC
3339](https://www.rfc-editor.org/rfc/rfc3339) section 5.6, and the durations and periods that [XML
Schema 1.1 Part 2](https://www.w3.org/TR/xmlschema11-2/) cuts from ISO 8601's duration (sections
3.4.26 and 3.4.27). It reads a text strictly, says why and where it refuses one, and writes a value
as one canonical text. It reads no other format: a date without an offset, a week date, a basic
form without separators and the rest of ISO 8601 are not here.

The standard library's `datetime` begins at year 1, holds no digit past the microsecond, and has no
duration of years and months. So the five values are small immutable types of this library's own:
`Date`, `OffsetTime`, `OffsetDateTime`, `Duration` and `Period`. A conversion to and from the
host's types is beside each, and refuses a value that would lose a digit or a year. The text is a
`str`. No read takes `bytes`.

It is the Python port of the ltr8-datetime project, whose hub is
[ltr8-io/ltr8-datetime](https://github.com/ltr8-io/ltr8-datetime). Every port reads and refuses
alike, by the project's conformance suite. The documentation of the ltr8 libraries is published at
https://ltr8.io.

## Requirements

- Python 3.11 or later.
- One dependency, `ltr8-unicode-units` (`>=1.0,<2`), of the same family, which counts a text in
  code points. Nothing outside the family.
- Typed: the package carries `py.typed`, and its own types pass `mypy --strict`.

Install it with `pip install ltr8-datetime`. It is imported as `ltr8.datetime`, and `ltr8` is a
namespace package that other ltr8 libraries share, and `ltr8-unicode-units` is one of them. Import
its names from `ltr8.datetime`, as `from ltr8.datetime import Date`: `from ltr8 import datetime`
names a module of the same name as the standard library's, and hides it.

## A first look

```python
from ltr8.datetime import Date, Duration, OffsetDateTime, Period

stamp = OffsetDateTime.parse("2026-01-31t23:59:59.500Z")
stamp.hour  # 23
stamp.nanosecond  # 500000000
str(stamp)  # '2026-01-31T23:59:59.5Z'
stamp.unknown_offset  # True
OffsetDateTime.parse("2026-01-31T23:59:59+00:00").unknown_offset  # False
Date.parse("0000-02-29")  # Date(0, 2, 29)
Duration.parse("P3W")  # Duration(1814400000000000)
str(Duration.parse("P1DT2H"))  # 'PT26H'
str(Period.parse("P18M"))  # 'P1Y6M'
```

A text that is refused raises a `ValueError` that says why and where. The message holds no
character of the text:

```python
from ltr8.datetime import DateTimeSyntaxError

try:
    Date.parse("2026-02-30")
except DateTimeSyntaxError as error:
    error.reason  # 'DAY'
    error.index  # 8
    str(error)  # 'the day at index 8 is not 01 to the length of the month'
```

Beside each read is one whose name begins `try_`, which answers `None` where it refuses, and one
that answers whether:

```python
Date.try_parse("2026-1-1")  # None
Date.is_valid("2026-01-31")  # True
```

A parser takes options. They are all by keyword, and each is unset where it is `None`. Two parsers
made of the same options, once resolved, are equal, and equal parsers answer every text alike. The
bounds are values, and not texts:

```python
from ltr8.datetime import DurationParser, OffsetTime, OffsetTimeParser

parser = OffsetTimeParser(fraction_digits=3, max=OffsetTime(12, 0, 0, offset_minutes=0))
parser.is_valid("11:59:59.123Z")  # True
parser.is_valid("11:59:59.1234Z")  # False
parser.violation(OffsetTime.parse("12:00:01Z"))  # 'MAX'
minutes = DurationParser(max_length=512, multiple_of=Duration.parse("PT1M"))
minutes.is_valid("PT90S")  # False
minutes.violation(Duration.parse("PT90S"))  # 'MULTIPLE_OF'
```

A part of a larger text is read where it stands, with `pos` and `endpos` as the standard library's
`re` takes them. An index counts from the start of the whole text, and nothing is copied:

```python
line = "date=2026-01-31;next=2026-02-30"
Date.parse(line, 5, 15)  # Date(2026, 1, 31)
Date.is_valid(line, 21)  # False
```

The host's types are reached by a conversion, which refuses what they cannot hold:

```python
Date.parse("2026-01-31").to_date()  # datetime.date(2026, 1, 31)
Duration.parse("PT1.5S").to_timedelta()  # datetime.timedelta(seconds=1, microseconds=500000)
OffsetDateTime.parse(
    "2026-01-31T00:00:00Z"
).to_datetime().isoformat()  # '2026-01-31T00:00:00+00:00'
```

## The reading of `Z`

An offset is a known number of minutes, 0 included, or the unknown offset: the time is known in
UTC, and the offset to local time is not. A trailing `Z` has two meanings in the standards.
RFC 3339 section 4.3, as first written, gives the unknown offset to `-00:00`, and says that `Z` and
`+00:00` imply that UTC is the preferred reference.
[RFC 9557](https://www.rfc-editor.org/rfc/rfc9557) section 2.2 updates it: `Z` says that UTC is
known and the local offset is not, and `+00:00` alone says that UTC is the preferred reference.
Almost every date-time in use ends in `Z`, so the meaning of it is an option, `z_reading`, of
`OffsetTimeParser` and `OffsetDateTimeParser`, and of the writers. The default is RFC 9557's.

| Text | `"rfc9557"`, the default | `"rfc3339"` |
|---|---|---|
| `Z`, `z` | the unknown offset | a known 0 |
| `+00:00` | a known 0 | a known 0 |
| `-00:00` | the unknown offset | the unknown offset |

| Value | `"rfc9557"`, the default | `"rfc3339"` |
|---|---|---|
| The unknown offset | `Z` | `-00:00` |
| A known 0 | `+00:00` | `Z` |

The offset 0 of a value is `offset_minutes` 0, and `unknown_offset` says which it is. `Z` and
`+00:00` are two values under the default, and `Z` and `-00:00` are one; under `"rfc3339"` it is the
other way. Every other offset is written `+hh:mm` or `-hh:mm` under both. The option is no
constraint: it refuses no text, and no order or bound moves, since the instant is the same. A
value does not keep the reading it was read under, so `text(z_reading)` takes it, and a text that
is read and written under one reading gives back what it said. `str()` writes under the default.
A caller who reads under one reading and writes under the other changes what the text says.

```python
from ltr8.datetime import OffsetDateTimeParser

rfc3339 = OffsetDateTimeParser(z_reading="rfc3339")
text = "2026-01-31T23:59:59Z"
OffsetDateTime.parse(text).unknown_offset  # True
rfc3339.parse(text).unknown_offset  # False
OffsetDateTime.parse("2026-01-31T23:59:59-00:00").text()  # '2026-01-31T23:59:59Z'
OffsetDateTime.parse("2026-01-31T23:59:59-00:00").text("rfc3339")  # '2026-01-31T23:59:59-00:00'
rfc3339.parse(text).text("rfc3339")  # '2026-01-31T23:59:59Z'
```

A value made from a host's value follows one rule. A `datetime.time` or `datetime.datetime` that
names an offset other than 0 is a known offset. A zero offset, `timezone.utc` or another, is the
caller's to say, since the host's value holds no mark of the unknown offset: `from_time` and
`from_datetime` take `zero_offset`, `"known"` or `"unknown"`, by keyword, with no default, and
the library decides it neither way. A value with no offset at all is still refused. The way back,
`to_time` and `to_datetime`, answers UTC for a known 0 and for the unknown offset alike, and the
mark is lost.

```python
from datetime import datetime, timezone

OffsetDateTime.from_datetime(
    datetime(2026, 1, 31, tzinfo=timezone.utc), zero_offset="unknown"
).text()  # '2026-01-31T00:00:00Z'
OffsetDateTime.from_datetime(
    datetime(2026, 1, 31, tzinfo=timezone.utc), zero_offset="known"
).text()  # '2026-01-31T00:00:00+00:00'
```

## The public surface

| Name | What it is |
|---|---|
| `Date` | The value: immutable, hashable, ordered. `year`, `month`, `day`; `Date(year, month, day)`; `parse`, `try_parse`, `is_valid`; `from_date`, `to_date`; `str()` |
| `OffsetTime` | A time of day with its offset. `hour`, `minute`, `second`, `nanosecond`, `offset_minutes`, `unknown_offset`; the reads; `from_time(value, zero_offset=...)`, `to_time`; `text(z_reading)` |
| `OffsetDateTime` | A date and an `OffsetTime`'s fields. The reads; `from_datetime(value, zero_offset=...)`, `to_datetime`; `text(z_reading)`; `epoch_nanoseconds()` |
| `Duration` | A signed count of `nanoseconds`, held to 2^63 - 1 either way. The reads; `from_timedelta`, `to_timedelta`; ordered |
| `Period` | A signed count of `months`, held to 32 bits. The reads; ordered |
| `compare_times`, `compare_date_times` | `-1`, `0` or `1`: a time as the time of day at UTC, and a date-time as the instant |
| `DateParser`, `OffsetTimeParser`, `OffsetDateTimeParser`, `DurationParser`, `PeriodParser` | A read made with options. `parse`, `try_parse`, `is_valid` as the value's, and `violation(value)`. The time's and the date-time's take `z_reading` too |
| `ZReading`, `ZeroOffset` | The types of the strings that name a reading of `Z` (`"rfc9557"` or `"rfc3339"`) and what a host's zero offset is (`"known"` or `"unknown"`), for a caller to annotate |
| `DateTimeParserError`, `SpanParserError` | A `ValueError`, and the base of every refusal of a date, a time or a date-time, and of a duration or a period: a syntax, a constraint or a limit error, and no other. A later version may add a kind, so a caller keeps a default arm |
| `DateTimeSyntaxError`, `SpanSyntaxError` | The text is none of them: `reason`, a `DateTimeReason` or a `SpanReason`, and `index`, an `int` |
| `DateTimeConstraintError`, `SpanConstraintError` | The length of the text or the value read breaks an option: `constraint`, a `Constraint`, and `bound`, the figure a length was held to, or `None` for every other constraint |
| `DateTimeLimitError`, `SpanLimitError` | The text passes a limit that no option moves: `limit`, a `Limit`; `bound`, the figure, an `int`; and `index`, an `int` |
| `DateTimeReason`, `SpanReason`, `Constraint`, `Limit` | The types of the strings they carry, for a caller to annotate. A minor version may add a reason, a constraint or a limit; a caller that matches every one keeps a default arm |

The text of every read, and the one argument of `violation` and of each conversion, is by place
alone, so that its name is no promise. Every option is by keyword. `==` compares what was written:
`01:00:00+01:00` and `00:00:00Z` are two times, and `compare_times` finds them equal; so are `Z` and
`+00:00`, which differ in the offset, unknown or known. Only `Date`, `Duration` and `Period` have an
order of their own (`<`); a time and a date-time have the functions, since the order of two of them
is a choice that the type should not make for a caller. A value is made by a read, and also by its
constructor, which raises a `ValueError` where a field is out of its range and a `TypeError` where
it is no `int`. A `bool` is no number.

## Conformance

The tests read the project's conformance suite at the hub commit that `SUITE_PIN` names: 5,364
cases of 26 files. The port reads a `str` and no `bytes`, so it lacks the capability `octets` and
skips the 488 cases of octets. It runs the 20 cases of a lone surrogate, which a `str` holds. Its
values refuse in their making a year outside 0000 to 9999, a duration of more than 2^63 - 1
nanoseconds and a period of more than 32 bits of months, so it lacks `YEAR`, `MAGNITUDE` and
`MONTHS_RANGE`, and skips the 14 cases that state a value of one of them for a writer to refuse.
The reads of `MAGNITUDE` and `MONTHS_RANGE` are run: only the writer's cases are skipped. It runs
4,862 and skips 502. Each case is asked of the plain read, of a parser made with its options or
with none, of the read that answers `None`, of the one that answers whether, of a range of a larger
text, of the judgement of the value by the options, and of the writer. A wrong answer planted in a
copy of the cases is shown to fail the reader, in each member that a case can state.

## The limits

A duration and a period are held to a length before any character of them is read, in code points
of the text: a character counts one however many octets its UTF-8 takes, and so does a lone
surrogate, which UTF-8 does not encode. The count is ltr8-unicode-units', the library's one
dependency.

| What is read | Default maximum | Upper bound |
|---|---:|---:|
| A duration | 64 | 512 |
| A period | 64 | 512 |

These limits are the library's own: neither RFC 3339 nor XML Schema 1.1 bounds the length of a text.
A date, a time and a date-time have a form of a length of their own, and no maximum: a text that
goes on past it, as a fraction of a million digits does, is refused for it, at the tenth digit, in a
time that is linear in the text. A `DurationParser` and a `PeriodParser` raise the maximum with
`max_length`, to the upper bound and no further. The default admits the usual text, and a larger one
is a caller's explicit choice. A text beyond the upper bound is for a parser of one's own.
`min_length` is the least, 0 where it is not set. A text of a length the options refuse is refused
for that, whatever else is wrong with it, with a `SpanConstraintError` that names the option:

```python
from ltr8.datetime import SpanConstraintError

try:
    Duration.parse("PT" + "0" * 70 + "S")
except SpanConstraintError as error:
    error.constraint  # 'MAX_LENGTH'
```

The length is of the text as it is written, and a part of a larger text is held to its own length.
The options are refused, with a `ValueError`, where `max_length` is 0 or above 512, where
`min_length` is below 0 or above the maximum, set or by default, where `fraction_digits` is outside
0 to 9, where `multiple_of` is not above 0, and where the bounds contradict each other (`min` with
`exclusive_min`, `max` with `exclusive_max`, a lower bound after the upper, or at it where either
is exclusive). A `bool` is no number: it is a `TypeError`.

## What a read costs

Measured by `scripts/measure.py`, on one machine that was not idle, so each time is good to about
a fifth: the best of five runs of the call alone, its answer, its reason and its index checked
before the clock starts. The memory is the most that `tracemalloc` saw allocated beyond the text
given. Python 3.11 is 3.11.18, and the 3.15 is 3.15.3. No test of the library holds a clock, and
`tests/test_costs.py` holds each figure of memory to its row, within 5% or 0.4 KB, on the Python it
runs on: the 3.11 column for 3.11, and the 3.15 column for 3.12 and later.

| One read | Octets | Time, 3.11 | Time, 3.15 | Memory, 3.11 | Memory, 3.15 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A short duration, `P1DT2H3M4.5S` | 12 | 4.4 us | 4.1 us | 2.2 KB | 2.1 KB |
| A short period, `P1Y2M` | 5 | 2.2 us | 1.8 us | 2.0 KB | 1.9 KB |
| A date-time, `2026-01-31T23:59:59.5Z` | 22 | 4.7 us | 4.2 us | 1.8 KB | 1.7 KB |
| Seconds of 509 zeros | 512 | 2.7 us | 2.3 us | 2.0 KB | 1.8 KB |
| A text of 100 million characters, refused for its length | 100,000,000 | 0.9 us | 0.8 us | 1.7 KB | 1.9 KB |

| The dearest refusals | Octets | Time, 3.11 | Time, 3.15 | Memory, 3.11 | Memory, 3.15 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A day count of 510 ones | 512 | 5.0 us | 5.0 us | 2.6 KB | 2.8 KB |
| A month count of 510 ones | 512 | 4.9 us | 4.6 us | 2.4 KB | 2.5 KB |
| A fraction of 507 zeros | 512 | 2.8 us | 2.7 us | 2.4 KB | 2.5 KB |
| Zeros, and no designator | 512 | 2.3 us | 2.1 us | 2.2 KB | 2.4 KB |
| A day count of 482 ones, then `T1H1M1.` and 9 digits | 512 | 6.7 us | 6.5 us | 3.1 KB | 3.1 KB |
| A time with a fraction of 1,000,000 digits | 1,000,010 | 1.4 ms | 1.4 ms | 2.3 KB | 2.5 KB |
| A time with a fraction of 1,000,000 digits, then U+20AC | 1,000,012 | 1.9 ms | 2.5 ms | 2.3 KB | 2.5 KB |
| A date-time with a fraction of 10,000,000 digits | 10,000,021 | 14 ms | 14 ms | 2.3 KB | 2.5 KB |
| A date, and 10,000,000 characters after it | 10,000,010 | 1.7 us | 1.6 us | 1.9 KB | 2.0 KB |

- **The memory is the same whatever the text is.** A read holds a few kilobytes, of which most is
  the refusal and its traceback, and no more for a text of 10 million characters than for one of 12.
  A duration or a period is cut once to the range that is read, at most 512 code points, and each
  run of digits is made an `int` once, at most 512 digits long, below the 640 digits that Python
  limits an `int` of a text to.
- **The worst time of a duration or a period** is 6.7 us, at 512 code points. The dearest text that
  the search finds is a day count of 482 ones, then `T1H1M1.` and 9 digits: every component is read
  before the sum of them is found to pass 2^63 - 1 nanoseconds. `scripts/measure.py` searches for
  it, over the forms of a duration and a period with their runs of digits cut at each place, of
  ones, nines and zeros, and asserts that nothing it tries peaks higher.
- **A time and a date-time have no maximum of their own**, since the contract states none for them.
  A fraction of any length is read by a run in C, 1.4 us for each thousand digits, the form is
  judged before the length of the fraction, and the tenth digit is the refusal. A text of 10 million
  characters takes 14 ms, and holds no copy of itself. The dearest by time is a fraction of a
  million digits that ends in a character that Python holds in two bytes, such as U+20AC, or in a
  lone surrogate: 2.5 ms on 3.15 and 1.9 ms on 3.11, since a run over such a string is slower than
  over ASCII's. `scripts/measure.py` ranks its search by time as well as by memory, over the tails
  of each width, and asserts that this is the slowest it finds. A caller who takes a text from
  outside bounds its length first.
- **A text over the limit is not looked at.** A refusal for the length of a text of 100 million
  characters takes a microsecond and holds no copy of it. The length of a `str` is its code points,
  so the count is a subtraction and no text is encoded or read.
- **A part of a larger text is not copied.** What stands around it is neither read nor held.

## Rules a newcomer meets

- **The grammar is RFC 3339's**, a date-time as `full-date`, `T` or `t`, and `full-time`. The offset
  is `Z`, `z` or `+hh:mm` and `-hh:mm`, and one is always there: a time without one is refused.
- **`Z` is the unknown offset by default**, as RFC 9557 section 2.2 reads it (The reading of `Z`).
  `Z`, `z` and `-00:00` are read to `offset_minutes` 0 with `unknown_offset` true and written `Z`,
  and `+00:00` is a known 0, written `+00:00`, and is not equal to `Z`. The parsers' `z_reading` of
  `"rfc3339"` gives RFC 3339 as first written, where `Z` is a known 0 and only `-00:00` is the
  unknown offset.
- **The year is 0000 to 9999, and year 0 is a leap year**, as ISO 8601 has it. The host's `date`
  begins at year 1, and a conversion of year 0 is a `ValueError`.
- **A second of 60 is refused**, with the reason `LEAP_SECOND`, whose index is that of the second.
  RFC 3339 admits it, and no type of the host can hold it.
- **The fraction is of 1 to 9 digits**, and a tenth is refused, whatever the digits are, as the
  limit `FRACTION_LENGTH`, with a `bound` of 9. A fraction is written with no trailing zero, and
  none where it is zero.
- **A duration is written in hours**, carrying days and weeks (`P3W` is `PT504H`), with the zero as
  `PT0S`; a period is written as years and months, with the zero as `P0M`. A duration has no year
  and no month, and a period has no day: `P1Y` is refused as a duration, and `P1D` as a period,
  with the reason `COMPONENT`. A week stands alone: `P1W1D` is refused.
- **The magnitude is held**: a duration to 2^63 - 1 nanoseconds either way, and a period to 2^31 - 1
  months, or 2^31 negative. A text past them is refused as the limit `MAGNITUDE` or
  `MONTHS_RANGE`, with the figure it passed as `bound`, at the first digit of the component that
  carries the running sum past the range. A limit is its own kind of refusal, a `DateTimeLimitError`
  or a `SpanLimitError`, that no option moves: the value is to be stored another way.
- **The form is judged before the values**, from the left, then the length of the fraction, then
  each field from the left: `2026-13-01x` is refused for the `x`, at 10, and not for the month.
- **A refusal's index counts code points** from the start of the text passed, and is always an
  `int`. At the end of a text it is the end of the range read.
- **A refusal holds neither the text nor the value.** It names the option or the reason. A caller
  who wants the value that an option refused reads the text with a parser that has no option on the
  value, and asks `parser.violation(value)` which option it breaks.
- **The bounds of a time compare the time of day at UTC**, wrapping at midnight, and those of a
  date-time compare the instant. An unknown offset is the offset 0.
- **The options on a value are judged after the text is read**, in the order `fraction_digits`,
  `min`, `exclusive_min`, `max`, `exclusive_max`, `multiple_of`, and a text that is no value is
  refused for that first.
- **A `str` subclass is read as the `str` it is.** Its own methods are not run.
- **A text that is not a `str`** is a `TypeError`, also from a read whose name begins `try_`. A
  `bytes` is not read.
- **An unknown offset does not survive a conversion**: `to_datetime` gives UTC, and the mark is
  lost. A value with a digit past the microsecond, or a `datetime` with no offset or an offset that
  is no whole number of minutes, is a `ValueError`. A conversion from a `datetime` takes the
  caller's `zero_offset`, which says what an offset of 0 is.
- **`to_datetime()` of a year-1 value with an offset ahead of UTC** gives a `datetime` that
  `astimezone(timezone.utc)` refuses with an `OverflowError`, since the instant is before the
  host's year 1. That is the host's limit, and the library does not work round it.

## Why the standard library's answers differ

`datetime.date.fromisoformat`, `datetime.time.fromisoformat` and `datetime.datetime.fromisoformat`
read ISO 8601 widely. Each claim is run by `tests/test_host.py`, on every Python of the build:

- They take the basic form (`20260131`) and a week date (`2026-W05-6`), a space for the `T`, a text
  with no offset, an offset of hours alone (`+01`) or with seconds (`+00:00:30`), and a fraction of
  seven digits, which they cut to six.
- They refuse year 0, and a second of 60 that RFC 3339 admits. `timedelta(microseconds=0.4)` is
  zero, and loses the digit without a word.

A hand-written reader reaches for `\d`, `int`, `str.isdigit`, `re.IGNORECASE` and `$`. Each takes
more than the standards do: U+0661 is a digit, `int` reads it, and `$` matches before a line feed
that ends the text. The library judges a character against ASCII's ranges, and its one pattern,
`[0-9]*`, holds no class of the host's, no group and no possessive run, which `tests/test_host.py`
checks. An `int` is made of a run only after the run is found to be of ASCII's digits.

CPython 3.11.0 to 3.11.4 has a fault in `re`: a possessive or atomic group whose body fails
part-way does not go back. No pattern of this library has such a group, and CI runs Python 3.11.0.

## Building

```
python -m pip install --group dev    # pip 25.1 or later
ruff check
ruff format --check
mypy
scripts/fetch-suite.sh               # fetches the project's conformance suite into .suite/
pytest
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment and imports it
python scripts/measure.py            # the figures of What a read costs
```

The tests include the conformance suite, and fail where it is not fetched. They also run the
examples of this page, set the library against a second reading of the five formats over every text
of a small alphabet, and read texts of tens of millions of characters to show that a text over a
limit is refused without a look at it.

## Issues and contributions

This library is the Python port of the ltr8-datetime project, whose hub is
[ltr8-io/ltr8-datetime](https://github.com/ltr8-io/ltr8-datetime). Every port at the same
`MAJOR.MINOR` has the same surface and gives the same answers; the patch is each port's own. The
project's documentation is published at https://ltr8.io.

A problem with this library is reported at the hub's
[issues](https://github.com/ltr8-io/ltr8-datetime/issues). Pull requests are not accepted here: the
ports must stay in conformance, so a change is made by the project across every port at once, from
an issue at the hub, which a pull request to one port cannot do. The hub's
[CONTRIBUTING.md](https://github.com/ltr8-io/ltr8-datetime/blob/main/CONTRIBUTING.md) gives the
policy in full.

## Origin

This port was written from the hub's documents, its conformance suite, and the RFC Editor's text of
RFC 3339 sections 4.3, 5.6 and 5.7 and its Appendix A, RFC 9557 section 2.2, and the W3C's text of
XML Schema 1.1 Part 2 sections 3.3.6, 3.4.26 and 3.4.27 and Appendix E.2, and from no other port's
code. The verified errata that the RFC Editor lists for RFC 3339 are 4110, 293, 1584 and 3710, and
none changes an answer. Three more are held for document update: 5783, 5624 and 6533. Erratum 5783
is about the note in section 5.6 on the separator of a date and a time, and the library judges the
separator by the ABNF, which admits `T` and `t` and no space, not by that note. Like every port of
the project, it knows nothing of TSON and is useful without it.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](https://github.com/ltr8-io/ltr8-datetime-python/blob/main/LICENSE).
