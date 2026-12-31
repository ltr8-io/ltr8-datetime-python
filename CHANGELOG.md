# Changelog

What each version of `ltr8-datetime` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## 1.1.0 - YYYY-MM-DD

The parsers become five formats, each of which reads its type and writes it, as the Java port's
`main` has it for ltr8-io/ltr8-io-standards#99, and a sixth reads and writes a count of seconds
from the epoch (ltr8-io/ltr8-datetime#58). Against 1.0.0 it removes released names.

What a caller of 1.0.0 loses:

- `DateParser`, `OffsetTimeParser`, `OffsetDateTimeParser`, `DurationParser` and `PeriodParser`,
  with their `parse`, `try_parse`, `is_valid` and `violation`.
- The class methods `parse`, `try_parse` and `is_valid` of `Date`, `OffsetTime`,
  `OffsetDateTime`, `Duration` and `Period`.
- Breaking: the `args` of `DateTimeConstraintError` and of `SpanConstraintError` hold four items,
  `(message, constraint, bound, count)`, where 1.0.0's held three, `(message, constraint, bound)`.
  A caller that unpacked them, as `message, constraint, bound = error.args`, now raises
  `ValueError`; it unpacks four, or reads `error.constraint`, `error.bound` and `error.count`. Each
  is still made with three arguments, its `count` then `None`.

What it gains:

- `DateFormat`, `TimeFormat`, `DateTimeFormat`, `DurationFormat` and `PeriodFormat`: each one
  immutable object that reads its type and writes it, made by its constructor with the options of
  the parser it replaces, every one by keyword, and `read_refusal` and `write_refusal`. `STANDARD`
  is each of no option, and each option answers what holds, the default included. The reads are
  `read`, to the format's own type, a `Date`, an `OffsetTime`, an `OffsetDateTime`, a `Duration`
  or a `Period`; a span's `read_int`, its count of nanoseconds or months; `read_str`, the text as
  given; and `read_value`, which hands a function of the caller's the fields the hub names, by
  position, once the whole text is judged. Each has a `try_` beside it, and `is_valid`, each of a
  text and of a range of one by `pos` and `endpos`. The writes are `write`, of the own type,
  `write_int`, of a span's count, `write_value`, of the same fields, and `write_str`, each
  answering a `str`, with an `is_writable` of each, true exactly where the write would write.
- A read takes octets as well as a `str`: `bytes`, a `bytearray` or a `memoryview` of bytes, read
  in place, its index counting octets. The suite's cases of `octets` are now run.
- `ReadRefusal` and `WriteRefusal` of each format, the methods a refusal of the caller's has, which
  answer the exception a refused read or write raises. A read refusal is handed the very object the
  read was given, its range, the format and why. A write refusal is handed the text the write would
  answer, or the caller's text to `write_str`; its `length` and `unwritable` are handed no text, and
  none is handed the value. `DEFAULT_READ_REFUSAL` and `DEFAULT_WRITE_REFUSAL` are the library's
  own. Each protocol is named in the package, as `ltr8.datetime.DateFormat.ReadRefusal`, in its
  `repr`, a signature, a pickle and a type checker's message, as every public class is.
- `DateTimeTextError` and `SpanTextError`, each a `ValueError` and no refusal of a text, with a
  `reason`, a `DateTimeTextReason` (`'YEAR'`, `'FRACTION'`) or a `SpanTextReason` (`'MAGNITUDE'`,
  `'MONTHS_RANGE'`): what `write_value` and a span's `write_int` raise by default for fields that
  no text holds, a year outside 0000 to 9999, a duration past 2^63 - 1 nanoseconds either way, or a
  period past 32 bits of months, and what a write of an `EpochInstant` raises for a fraction of a
  second. The suite's cases of `YEAR`, `MAGNITUDE`, `MONTHS_RANGE` and `FRACTION` are now run, and
  the port lacks no capability.
- `EpochSecondsFormat`, which reads a count of seconds from 1970-01-01T00:00:00Z of the form
  `["-"] 1*DIGIT` and writes it, refusing a text for one reason, `'DIGIT'`. Its options are
  `allow_leading_zeros`, `max_length` and `min_length` (64 and 0 by default, 512 at most),
  `max_digits`, 1 to 512, and the four bounds, integers, which hold the years 0000 to 9999 on a
  side where none is set and may reach 999999999999999 either side. Its reads are `read`, the
  count, `read_epoch_instant`, `read_str` and `read_value`, which hands the count; its writes
  `write`, `write_epoch_instant`, `write_value` and `write_str`. Its `ReadRefusal` and
  `WriteRefusal` have a method of their own, `max_digits`, handed the bound and the index of the
  first digit past it.
- `EpochInstant`, an instant of a count of nanoseconds from the epoch of any size, with
  `epoch_seconds`, `nanosecond`, `to_datetime` and `from_datetime`, and a `repr` that shows the
  count to 2048 bits and past them its size alone, so that it never meets the host's limit on the
  digits of an `int`; and
  `OffsetDateTime.from_epoch_seconds`, the date-time of a count at the unknown offset.
- The type `Octets`.
- `count` of `DateTimeConstraintError` and `SpanConstraintError`, the code points of the text
  refused for its length, of the range read or of the text a write would have written, beside the
  `bound`; `None` on a constraint that is no length. It is the fourth of `args`, the break above.
  The count is a length's alone; the bound is the figure of any option broken that is a whole
  number (What it must change).

What it must change:

- Each removed call becomes a call on a format, and the README's table gives the one for each.
- `violation(value)` becomes `is_writable` of the value, or the `constraint` of the error that its
  write raises. A span's write is held to the format's `max_length` and `min_length`, as a read is,
  so `DurationFormat(max_length=3)` refuses to write the value it reads of `P1D`, whose one text is
  `PT24H`, and `DurationFormat(min_length=4)` that of `PT1H`.
  `str(value)` and `text(z_reading)` are not held, and write what they wrote.
- A read of octets, a `TypeError` in 1.0.0, is read.
- The `bound` of a `DateTimeConstraintError` or a `SpanConstraintError` of `'FRACTION_DIGITS'`, of
  a time, a date-time or a duration, is the format's `fraction_digits`, an `int`, where 1.0.0's was
  `None`: the figure the caller's `fraction_digits` refusal is handed, never the digits of the
  text (Refs ltr8-io/ltr8-io-standards#118). A caller that told a length from another constraint by
  `bound is None` tells it by `constraint`.
- The `bound` of a `DateTimeConstraintError` of a count of seconds' `'MIN'`, `'EXCLUSIVE_MIN'`,
  `'MAX'` and `'EXCLUSIVE_MAX'` is the count of seconds of the option broken, an `int`, where it was
  `None`: the exclusive one itself, and -62167219200 or 253402300799, the default, where no bound
  of that side is set. It is the figure the caller's `bound` refusal is handed. A constraint's
  bound held as a date, a time, a date-time, a duration or a period, `'MULTIPLE_OF'` among them,
  stays `None`.

What it fixes of 1.0.0's answers:

- An object is told by its own type, and never by the class its `__class__` claims. In 1.0.0 an
  object of another type that claimed a `str`, an `int`, a `bool`, a host's `date`, `time`,
  `datetime` or `timedelta`, or a value of the library's, was taken for one: its own attributes and
  methods were then called, so that `==` and the order of a value with it raised `AttributeError`
  or answered as the object's attributes said. Each is now the library's `TypeError`; a value is
  equal to no such object, and has no order with one.
- A `timedelta` of a subclass is read by its fields alone: `Duration.from_timedelta`, and the
  offset that a caller's `tzinfo` answers to `from_time` and `from_datetime`. In 1.0.0 the
  subclass's own `__floordiv__` and `__mod__` were called, so that one whose `__floordiv__`
  answered 7 gave `Duration(7000)` for a second, and an offset of such a subclass was the minutes
  its methods answered. `EpochInstant.from_datetime` reads the offset so too.

The values' other members, `compare_times` and `compare_date_times`, the refusals but for the
`count` of a constraint, their reasons, constraints and limits are unchanged but for the fixes
above, and so is every answer of a read of a `str`.

## 1.0.0 - 2026-12-17

The first release. It implements the project's contract at its first version, and passes the
hub's conformance suite of 5,364 cases in 26 files, but for the cases of the four capabilities it
declares lacking: `octets`, `YEAR`, `MAGNITUDE` and `MONTHS_RANGE`, which a `str` and a value of
its own types cannot ask (ltr8-io/ltr8-datetime#18).

### Added

- The values: `Date`, `OffsetTime` and `OffsetDateTime` of RFC 3339 section 5.6, and `Duration` and
  `Period` of XML Schema 1.1 Part 2 sections 3.4.26 and 3.4.27, each immutable, with `parse`,
  `try_parse` and `is_valid`, which take `pos` and `endpos`, and `str()`, the canonical text.
  `to_date`, `to_time`, `to_datetime` and `to_timedelta` convert to the host's types and `from_date`
  and its like from them, each refusing what it cannot hold. `compare_times` and
  `compare_date_times` are the orders of a time and a date-time, and `epoch_nanoseconds()` the
  instant of a date-time.
- The reading of `Z`, `z_reading`, of `OffsetTimeParser` and `OffsetDateTimeParser`, and
  `text(z_reading)` of a time and a date-time
  ([ltr8-io/ltr8-datetime#24](https://github.com/ltr8-io/ltr8-datetime/issues/24)). Under
  `"rfc9557"`, the default, `Z`, `z` and `-00:00` are the unknown offset (`unknown_offset` true,
  `offset_minutes` 0) and `+00:00` is a known 0, as RFC 9557 section 2.2 reads them; under
  `"rfc3339"`, `Z`, `z` and `+00:00` are a known 0 and `-00:00` the unknown offset, as RFC 3339
  first had it. `str()` writes the unknown offset `Z` and a known 0 `+00:00`. The order and every
  bound are the same under both, and no setting refuses a text. `ZReading` and `ZeroOffset` are
  the types of the strings that name a reading and what a host's zero offset is.
- The host's types: `from_time` and `from_datetime` take `zero_offset`, `"known"` or `"unknown"`, a
  required keyword with no default: a host's `time` and `datetime` hold no mark of the unknown
  offset, so the caller says what an offset of 0 is. `to_time` and `to_datetime` answer UTC for
  both, and lose the mark.
- The parsers: `DateParser`, `OffsetTimeParser`, `OffsetDateTimeParser`, `DurationParser` and
  `PeriodParser`, with the options `min_length` and `max_length` of a duration and a period, in code
  points, 64 by default and 512 at most; `fraction_digits`; `min`, `exclusive_min`, `max` and
  `exclusive_max`; and `multiple_of`. `violation` names the option a value breaks.
- The refusals, each a `ValueError` under `DateTimeParserError` or `SpanParserError`, and no other
  ([ltr8-io/ltr8-datetime#43](https://github.com/ltr8-io/ltr8-datetime/issues/43)):
  `DateTimeSyntaxError` and `SpanSyntaxError`, with `reason` and `index`;
  `DateTimeConstraintError` and `SpanConstraintError`, with `constraint` and `bound`, the figure a
  text's length was held to, or `None` for every other constraint; and `DateTimeLimitError` and
  `SpanLimitError`, with `limit` (`FRACTION_LENGTH`, `MAGNITUDE` or `MONTHS_RANGE`), `bound` and
  `index`. A refusal holds nothing of the text, in its message or an attribute, so it can be
  logged. A later minor version may add a kind, a reason, a constraint or a limit, so a caller that
  matches every one keeps a default arm.

The library depends on `ltr8-unicode-units` (`>=1.0,<2`), of the same family, which counts a
length in code points, and on nothing else.
