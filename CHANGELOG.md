# Changelog

What each version of `ltr8-datetime` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

### Added

- The first implementation: `Date`, `OffsetTime` and `OffsetDateTime` of RFC 3339 section 5.6, and
  `Duration` and `Period` of XML Schema 1.1 Part 2 sections 3.4.26 and 3.4.27, each with the read of
  a text, the canonical text, and the conversion to and from the host's `datetime` types, which
  refuses what they cannot hold. `compare_times` and `compare_date_times`. `DateParser`,
  `OffsetTimeParser`, `OffsetDateTimeParser`, `DurationParser` and `PeriodParser` with the options
  `min_length`, `max_length`, `fraction_digits`, `min`, `exclusive_min`, `max`, `exclusive_max` and
  `multiple_of` and the judgement `violation`, and the refusals `DateTimeSyntaxError`,
  `DateTimeConstraintError`, `SpanSyntaxError` and `SpanConstraintError`. It passes the project's
  conformance suite and skips the cases of `octets`, `YEAR`, `MAGNITUDE` and `MONTHS_RANGE`, which
  a `str` and a value of its own types cannot ask. (ltr8-io/ltr8-datetime#18)

### Changed

- A duration's and a period's length limits, `min_length` and `max_length`, count code points of
  the text and no longer octets of UTF-8. Their defaults (64) and upper bound (512) are the same,
  and a character of any width and a lone surrogate each count one. The message of a refusal for a
  length says "code points" where it said "octets of UTF-8".
- The library depends on `ltr8-unicode-units` (`>=1.0,<2`), which counts the length. It had no
  dependency. A refusal holds nothing of the text, as it did before, and a test now holds that no
  message, argument or attribute of a refusal holds a character of the text.
