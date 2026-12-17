# Changelog

What each version of `ltr8-datetime` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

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
