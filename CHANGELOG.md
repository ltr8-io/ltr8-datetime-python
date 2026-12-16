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
  `multiple_of` and the judgement `violation`, `z_reading` of the time's and the date-time's parser
  and `text(z_reading)` of the time and the date-time, and the refusals `DateTimeSyntaxError`,
  `DateTimeConstraintError`, `SpanSyntaxError` and `SpanConstraintError`. It passes the project's
  conformance suite and skips the cases of `octets`, `YEAR`, `MAGNITUDE` and `MONTHS_RANGE`, which
  a `str` and a value of its own types cannot ask. (ltr8-io/ltr8-datetime#18)

### Changed

- **`Z` is now the unknown offset by default, and `Z` and `+00:00` are two values.** The library
  read RFC 3339 as first written, where `Z` and `+00:00` are one known offset of 0 and only
  `-00:00` is the unknown offset. It now reads as RFC 9557 section 2.2 does: `Z`, `z` and `-00:00`
  are the unknown offset (`unknown_offset` true, `offset_minutes` 0), and `+00:00` is a known 0.
  A time and a date-time that end in `Z` read to `unknown_offset` true where they read to false,
  and are no longer equal to the same text ending in `+00:00`. `str()` writes the unknown offset
  `Z` and a known 0 `+00:00`: a value read from `-00:00` is written `Z` where it was written
  `-00:00`, and a value read from `+00:00` is written `+00:00` where it was written `Z`. The order
  and every bound are unchanged, since the instant is the same, and no text is refused or accepted
  that was not before. A caller who needs RFC 3339's reading makes `OffsetTimeParser` or
  `OffsetDateTimeParser` with `z_reading="rfc3339"`, where `Z`, `z` and `+00:00` are a known 0 and
  `-00:00` is the unknown offset, and writes with `text("rfc3339")`
  ([ltr8-io/ltr8-datetime#24](https://github.com/ltr8-io/ltr8-datetime/issues/24)).
- **New exports `ZReading` and `ZeroOffset`**, the types of the strings that name a reading of `Z`
  and what a host's zero offset is.
- **`from_time` and `from_datetime` take `zero_offset`**, `"known"` or `"unknown"`, a required
  keyword with no default. A host's `time` and `datetime` hold no mark of the unknown offset, so the
  caller says what an offset of 0 is, `timezone.utc` and `timezone(timedelta(0))` among them. An
  offset other than 0 is known whatever the argument is. They took no such argument, and made a
  known 0 of every zero offset. `to_time` and `to_datetime` are as they were, and lose the mark.
- **A limit is its own kind of refusal.** `FRACTION_LENGTH` of a date-time or a time, and
  `FRACTION_LENGTH`, `MAGNITUDE` and `MONTHS_RANGE` of a duration or a period, were reasons of a
  syntax error. They are now a `DateTimeLimitError` or a `SpanLimitError`, with `limit`, a `Limit`;
  `bound`, the figure passed, an `int` (9, 2^63 - 1, and 2^31 - 1 or -2^31); and `index`, as before.
  They are no longer in `DateTimeReason` or `SpanReason`. A caller that catches the syntax error for
  them catches the base, and a caller that matches every kind keeps a default arm
  ([ltr8-io/ltr8-datetime#43](https://github.com/ltr8-io/ltr8-datetime/issues/43)).
- **The base of every refusal is `DateTimeParserError` or `SpanParserError`**, each a `ValueError`,
  named after the parser that raises it, and no longer `DateTimeError` or `SpanError`. Each is its
  syntax, constraint or limit error, and no other.
- **A constraint error carries `bound`**: the figure a text's length was held to, in code points,
  for `MIN_LENGTH` and `MAX_LENGTH`, and `None` for every other constraint. It is the bound and
  nothing of the text.
- The conformance suite is pinned to hub commit `fdc663a` (5,364 cases). The reader maps the hub
  README's list of limits onto the limit errors.
- A duration's and a period's length limits, `min_length` and `max_length`, count code points of
  the text and no longer octets of UTF-8. Their defaults (64) and upper bound (512) are the same,
  and a character of any width and a lone surrogate each count one. The message of a refusal for a
  length says "code points" where it said "octets of UTF-8".
- The library depends on `ltr8-unicode-units` (`>=1.0,<2`), which counts the length. It had no
  dependency. A refusal holds nothing of the text, as it did before, and a test now holds that no
  message, argument or attribute of a refusal holds a character of the text.
