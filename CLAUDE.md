# ltr8-datetime — dates, times and durations of RFC 3339 and XML Schema 1.1, a count of seconds

A Python library, `ltr8.datetime`. It depends on ltr8-unicode-units alone, which counts a length in
code points. Every module but `__init__.py` is private:

| File | What it holds |
|---|---|
| `_scan.py` | The reads of a `str` or a view of octets: the order the contract judges in, the form of a date, a time and a date-time, the state machine of a duration and a period, the form of a count of seconds, and the fault of a text, answered as a value and never raised |
| `_values.py` | `Date`, `OffsetTime`, `OffsetDateTime`, `Duration`, `Period`, `EpochInstant`, the conversions to and from the host's types, `compare_times` and `compare_date_times`, the canonical text of each, and the judging of a write's fields |
| `_options.py` | The range that `pos` and `endpos` give, the octets taken and the view of them, the options' validation, and the bounds judged as a value |
| `_formats.py` | The six formats: their reads, their writes, their refusals and the library's defaults of them, equality, `repr` and pickle |
| `_calendar.py` | The days of a month, with year 0 a leap year, the days from a civil date, and the civil date of a count of days |
| `_errors.py` | The refusals, the types of their values, and their messages, which hold numbers alone |

**The values are the library's own.** The host's `datetime` begins at year 1, holds no digit past
the microsecond, and has no duration of years and months, so no host type holds a value of the
standards exactly. A conversion goes to and from the host's types and refuses what they cannot hold
(`test_conversions.py`). The text is a `str` or octets, `bytes`, a `bytearray` or a `memoryview`,
which is read in place through a view released before the read answers. The port reads the grammar
itself and uses the host for nothing that judges a character: its patterns are `[0-9]*` and `0*`,
of a `str` and of octets, run along the text, and an `int` is made only of a run already found to
be ASCII's digits.

`README.md` is the account a consumer reads. Outstanding work is the hub's issues, and this
repository keeps no list of its own.

This repository is the Python port of the ltr8-datetime project, one library in several languages,
managed from its hub, `../ltr8-datetime`
([ltr8-io/ltr8-datetime](https://github.com/ltr8-io/ltr8-datetime)), whose `CLAUDE.md` describes
the flow across repositories. The hub holds what every port shares:

- the issues, for every port: this repository takes none;
- `conformance/cases/`, the conformance suite, whose `README.md` is the contract of what every port
  answers. The tests here read it at the hub commit `SUITE_PIN` names;
- `docs/surface.md`, each public name in each language;
- `docs/differences.md`, the differences between ports that are deliberate, and the capabilities a
  port lacks. This port lacks none, and no case is skipped;
- `docs/releasing.md`, the rules every release keeps.

Three of the project's rules bear on every change here:

- **No port is the reference.** RFC 3339, XML Schema 1.1 and the hub's contract are. What another
  port answers settles nothing.
- **A change starts from an issue at the hub**, which a commit and a pull request name as
  `Refs ltr8-io/ltr8-datetime#N` and never close. Issues are off in this repository, and third
  parties cannot open pull requests here (`CONTRIBUTING.md`).
- **The ports agree on `MAJOR.MINOR`, and the patch is this port's own.** A minor or major
  version is released in every port together, on the owner's word, and this port with nothing to
  change still releases the number. A patch is this port's alone: a fix to a defect against the
  suite, to the cost or to the build, or packaging Python alone needs. It changes no surface and
  no answer the suite asks for, and moves no other port's number. A prerelease is this port's own
  and claims no alignment.

## Provenance

Written from the hub's documents, its conformance suite, and the RFC Editor's text of RFC 3339
sections 4.3, 5.6 and 5.7 and its Appendix A, RFC 9557 section 2.2, and the W3C's text of XML Schema
1.1 Part 2 sections 3.3.6, 3.4.26 and 3.4.27 and Appendix E.2, and from no other port's code. The
verified errata that the RFC Editor lists for RFC 3339 are 4110, 293, 1584 and 3710, and none
changes an answer. Three more are held for document update: 5783, 5624 and 6533. Erratum 5783 is
about the note in section 5.6 on the separator of a date and a time, and the library judges the
separator by the ABNF, which admits `T` and `t` and no space, not by that note. The tests that are
not the suite's are this port's own, and so is the second reading that `tests/reference.py` is,
which `tests/test_differential.py` holds the library to. After the answers passed the suite they
were set beside the Go port's and the TypeScript port's over 308,620 ASCII texts, and the answers
were the same: the verdict, the reason, the index, the constraint, the values and the written text.
The Rust port was not run. Nothing was reported to the hub, since no difference was found.

## Build

**This list is the CI job, in order** (`.github/workflows/ci.yml`).

```bash
python -m pip install --upgrade pip  # a dependency group needs pip 25.1 or later
python -m pip install --group dev
python -m pip install -e .         # ltr8-unicode-units, the one dependency
ruff check
ruff format --check
mypy                                 # --strict, over src and tests
scripts/fetch-suite.sh               # the conformance suite, into .suite/, at SUITE_PIN
pytest
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment, imports it
```

CI runs the job on Python 3.11.0, the oldest `pyproject.toml` admits, on `ubuntu-24.04`, which
`actions/setup-python` offers 3.11.0 to 3.11.14 and `ubuntu-26.04` nothing older than 3.11.15; and
on the newest released line, 3.15, on `ubuntu-26.04`. The names of the two jobs, `Python 3.11` and
`Python 3.15`, are what `main`'s protection asks for. CPython 3.11.0 to 3.11.4 has a fault in
`re`: **nothing in the body of a possessive or atomic group may fail at or after a repeat**, and a
look-ahead that holds a repeat fails in the same way. This library has no such group, which
`tests/test_host.py` holds of every pattern, and the whole suite is also run by hand on 3.11.4
before a change to a pattern.

- The tests run against `src/`, with nothing installed. `scripts/smoke.sh` takes the one wheel in
  `dist/`, so `dist/` holds only what the build just left there.
- `scripts/fetch-suite.sh` takes the suite from the sibling checkout `../ltr8-datetime` where that
  holds the commit, and otherwise from GitHub, with no token. A suite that is not fetched, or is of
  another commit, fails the tests and is never skipped.
- `LTR8_HUB_DATETIME` names another directory of the hub's suite to read the cases of. A git
  checkout of the hub is held by its own commit: its `HEAD` must be `SUITE_PIN`, nothing under its
  `conformance/` may differ from that commit, each file compared with the commit's blob so that no
  index flag or ignore hides a change, and a `PIN` in it is not read. Any other directory is
  held by its `PIN`, as `.suite/` is. To try a change to the suite before the pin moves, commit it
  in a clone of the hub, set `SUITE_PIN` to that commit in the working tree alone, uncommitted, and
  name the clone. With it, the hub's `ltr8cases.py plant` shows that the reader finds a fault: give
  `--out` a directory `conformance/cases` within one that holds a `PIN` of the pin, and name that
  directory.
- `python scripts/measure.py` prints the time and the memory of a read of the dearest texts, which
  the README's What a read costs states. No test holds a clock.

## Shipping a change

Every change reaches `main` through a pull request, prose included.

1. The change serves an issue at the hub, unless it is of prose alone. It is made on a branch from
   an up-to-date `main`.
2. A fix starts from its test, seen to fail without it.
3. The whole of Build passes on Python 3.11 and on 3.15, each in an environment of its own.
4. `README.md` and the Invariants below are true of the branch, and `CHANGELOG.md` has what a user
   sees, under `## Unreleased`.
5. Each commit and the pull request name the issue as `Refs ltr8-io/ltr8-datetime#N`, never with a
   closing keyword.
6. A CI result is believed only once its run is matched to the head commit by its SHA
   (`gh run list --commit <sha>`).
7. A pull request of code is read by someone who did not write it. The manager merges it, with a
   merge commit, and deletes its branch.

## Releasing

A version published on PyPI is permanent, and no version is set anywhere until the owner has agreed
it. `pyproject.toml` holds the next development version, `1.0.1.dev0`, and no classifier
`Private :: Do Not Upload`, which has PyPI refuse a package. `pyproject.toml` names the owner as its
author, by the owner's word.

1. Before the first tag, the owner makes the environment `pypi` in this repository, with themselves
   as required reviewer and the tags `v*` alone admitted, and a pending trusted publisher on PyPI:
   owner `ltr8-io`, repository `ltr8-datetime-python`, workflow `release.yml`, environment `pypi`.
   Without the environment the workflow would wait for nobody.
2. A pull request sets `version`, in PEP 440's spelling, and gives the changelog's section its
   version and day. It is merged, and CI is green for its merge commit on `main`, matched by SHA
   (`gh run list --commit <sha>`). On the owner's word that commit is tagged `v<version>`.
3. The tag runs `.github/workflows/release.yml`. It refuses a tag that is not the version or is not
   on `main`, runs the CI job on Python 3.11, and waits at the environment for the owner, whose
   approval publishes.
4. A pull request sets `version` to the next development version.

## Conventions

- Python 3.11, and one runtime dependency, `ltr8-unicode-units`, of the ltr8 family: nothing
  outside it. The dev tools are the `dev` dependency group, each pinned exactly.
- `ltr8` is a namespace package, with no `src/ltr8/__init__.py`.
- **A comment says why, never what.** Present tense, current contract. The public surface is the one
  place a docstring says what.
- A behaviour is pinned by a test that asserts results exactly. A message is compared whole.
- No control character, bidirectional control or lone surrogate in source or tests, nor a character
  beyond ASCII: an escape, written `\U000000e9` and not the character. A lone surrogate is
  `chr(0xD800)`.
- An internal contradiction is an explicit `raise AssertionError(...)`, never an `assert` statement
  in `src/`, which `python -O` strips.
- A fault is found by the scan as a value, and the refusal is made of it by the format's refusal
  object and raised where it is made, never held by a name of the frame that raises it: the error,
  its traceback and the frame would be a cycle that waits for the collector. It is raised outside
  any `except` block, so that no `__context__` holds the text. A quiet read and a check make no
  exception at all.
- No pattern has a group, a look, a branch, a possessive or atomic run or a class of the host's
  (`\d`, `\s`, `\w`, `$`, `re.IGNORECASE`).
- 100 columns, prose and code, tables and URLs excepted. `ruff format` wraps no comment.
- **No test reads a clock.** A rule that a read looks no further is held by what it looks at, or by
  the memory it holds.

## Invariants

Each is easy to break silently; the test that holds it is named, and was seen to fail with the rule
broken.

- **Every case of the suite is asked, and passes**: 6,932 at the pin, of version 3 of the case
  format, every one run and none skipped: the 511 of `octets` as a `bytearray`, the 1,481 of
  `epoch_seconds`, 368 of them of `max_digits`, the 117 of `write_options`, the 114 of
  `write_reasons`, 36 of them of `YEAR`, `MAGNITUDE`, `MONTHS_RANGE` or `FRACTION`, and the 178 of
  `count`. The suite's reader is `tests/hub/`, the same bytes in every Python port, and
  `tests/hub_adapter.py` is this port's adapter of it, the one file that names the library. The
  count of each file and each capability is asserted, and the capabilities, the README's tables,
  its own sections and the spellings out of bounds are held to the adapter's listing both ways
  (`test_hub_suite.py::test_the_suite_passes`). Each case is asked of every read of the format of
  no option, of the standard format and of one made with the reader's caller refusals, in each form
  of a text and of octets, of every write and every check, and each figure of the run is the
  adapter's exactly, and held to a count of the case files
  (`::test_the_figures_are_counted_from_the_cases`).
  A case is never changed to fit the port. The ten cases of a length, `fraction_digits` or
  `max_digits` below 0 are run, and each is refused. A refusal is compared exactly, its kind, its
  reason or constraint, its index, its count and its bound, of a read and of a write, and holds
  nothing of the caller's text, its surroundings in a range, or its octets. A text of one or two
  code points is not looked for whole, and 207 refused cases of the suite at `SUITE_PIN` have one.
  The run's notes list first, under `NOT HELD:`, what the adapter claims and no reader can hold:
  the sections stated as asking a port nothing, and the values each write declines, which are of
  a year past 9999 or a span past its range for `write`, and of a fraction of a second for the
  epoch's `write` and `write_value`.
- **A suite that is not fetched, or is of another commit, fails** and never skips
  (`::test_a_checkout_at_another_commit_or_none_is_a_fault` and
  `::test_the_environment_names_a_checkout_held_to_the_pin`). Each plant the hub's tool makes, and
  each table of the README planted, fails the reader alone by the hold it names
  (`::test_each_plant_of_the_hub_fails_by_its_hold`,
  `::test_each_table_of_the_readme_is_held_both_ways`). So does an answer planted in the library:
  each entry point answered wrong, or left out, fails the first case that asks it
  (`::test_each_entry_planted_wrong_fails`, `::test_each_entry_left_out_fails`).
- **The suite's reader passes over nothing it does not know**: `tests/hub/test_reader.py` runs it
  over a made-up library and hub (`tests/hub/made_up.py`), each of whose plants fails by the hold
  that catches it. The reader knows nothing of dates, so that another port can take it.
- **No test is skipped**: a skip would pass where the suite is not fetched (`tests/conftest.py`,
  `tests/hub/test_reader.py::test_no_test_is_skipped`).
- **The library agrees with a second reading** that shares no code with it, made of one pattern for
  each format and the arithmetic of `Fraction`, over every text of a small alphabet and over
  random mutations of valid texts (`test_differential.py`).
- **The reasons and indexes are the contract's**, an index in code points from the start of the text
  passed, with a character beyond U+FFFF before it, always an `int`
  (`test_refusals.py::test_the_reason_the_index_and_the_message_are_these`,
  `test_ranges.py::test_an_index_counts_from_the_start_of_the_text_in_code_points`). The order of
  judgement is the contract's (`test_refusals.py::
  test_a_date_time_is_refused_for_its_form_before_its_fraction_before_its_fields` and
  `::test_a_duration_is_judged_for_its_form_then_its_fraction_then_its_magnitude`).
- **The default maximum is 64 and the upper bound 512**, in code points, judged before any
  character is read, a character of any width and a lone surrogate counting one, by
  ltr8-unicode-units' bounds, and a part of a larger text having its own
  length (`test_limits.py`, each test). A text over the limit is refused without a look at it or a
  copy of it (`::
  test_the_length_of_a_range_is_the_ranges_own_and_nothing_is_cut_from_a_large_text`).
- **A time and a date-time have no maximum**, the contract states none, and a fraction of any
  length is refused at its tenth digit in a time linear in the text and a memory that does not
  follow it (`test_limits.py::
  test_a_time_or_date_time_has_no_limit_of_length_but_its_fraction_is_refused_by_length`,
  `test_costs.py::test_the_memory_of_a_read_does_not_follow_the_length_of_the_text`).
- **A read holds the memory its README row states**, the same for a text of 12 octets as one of 10
  million, and nothing that `scripts/measure.py` searches for peaks more than 64 bytes higher than
  its dearest text (`test_costs.py`, each test). Each figure of the README's tables is held within
  5% or 0.4 KB. A refused read of 100,000 octets, its quiet read and its check, of each format and
  of the worst runs of digits, of a character of four octets and of each kind of ill-formed UTF-8,
  make fewer than 1,000 calls, and none a character or a subpart
  (`::test_a_refused_read_of_octets_makes_a_few_calls_and_none_a_character`).
- **No pattern has a group, a look, a possessive run or a class of the host's, and none names a
  character beyond `~`** (`test_host.py::
  test_the_patterns_of_the_library_have_no_group_look_or_possessive_run`), and the guard finds each
  form that the fault of CPython 3.11.0 to 3.11.4 is in
  (`::test_the_guard_finds_each_form_that_the_fault_of_cpython_3_11_4_is_in`). A character is judged
  against ASCII's and never by the host's classes
  (`::test_a_character_is_judged_against_ascii_and_never_by_the_hosts_classes`,
  `::test_a_line_end_after_the_form_is_no_end_of_the_text`,
  `::test_the_hosts_whitespace_is_not_the_grammars`), and an `int` is made of a run of ASCII digits
  alone, of at most 64 characters here and 512 of a span
  (`::test_a_number_of_the_text_is_never_made_of_more_than_ascii_digits_and_never_long`).
- **What the host reads loosely is stated, and each claim is run**
  (`test_host.py::test_the_hosts_readers_take_what_the_library_refuses` and
  `::test_the_hosts_readers_refuse_what_the_library_reads`).
- **A refusal holds nothing of the text**: the message is exactly the one stated, for every reason
  and constraint, and quotes nothing; no attribute holds it; `__context__` and `__cause__` are None
  (`test_refusals.py::test_the_reason_the_index_and_the_message_are_these`,
  `::test_no_attribute_holds_the_text_and_the_context_and_cause_are_empty`,
  `::test_a_constraint_is_named_and_the_message_is_as_stated`). A refusal by an option holds no
  value. A refusal pickles and copies whole (`::test_pickles_and_copies_whole`), leaves no cycle
  (`::test_a_refusal_leaves_no_cycle_for_the_collector`), says the same where
  `sys.set_int_max_str_digits` is low, and the error types are those the surface names
  (`::test_the_error_types`).
- **A constraint error's `bound` is the figure of the option broken, wherever it is a whole
  number**, the one the caller's refusal is handed: a length's, `fraction_digits`, and a count of
  seconds' bound, the exclusive one itself, or the default's where none of that side is set. It is
  `None` where the bound is a date, a time, a date-time, a duration or a period, and never a figure
  read from the text, and the count is a length's alone (`test_refusals.py::
  test_a_constraint_s_bound_is_the_option_s_figure_or_none_where_it_is_a_value`).
- **A value is immutable, hashable, made of ints alone, and its class cannot be subclassed**
  (`test_values.py::test_a_value_is_immutable_and_has_no_dict`,
  `::test_a_value_class_cannot_be_subclassed`, `::test_a_value_is_made_of_ints_alone`). A value out
  of its range is not made (`::test_a_value_out_of_range_is_not_made`), the edges are
  (`::test_the_edges_of_each_range_are_made`), and a value pickles and copies whole
  (`::test_a_value_is_equal_to_its_copy_pickle_and_text`).
- **`==` compares what was written, and an order is a function of another name**
  (`test_values.py::test_equal_means_written_alike_and_not_the_same_instant`,
  `::test_only_date_duration_and_period_have_an_order_and_the_others_have_functions`,
  `::test_compare_times_is_the_time_of_day_at_utc_and_wraps_the_day`,
  `::test_compare_date_times_is_the_instant`).
- **A value is written in one form**: the unknown offset as `Z`, and a known 0 as `+00:00`, a
  duration in hours, a period in years and months
  (`test_values.py::test_a_date_time_is_written_by_the_one_form`,
  `::test_a_duration_is_written_in_hours`, `::test_a_period_is_written_in_years_and_months`).
- **`Z` is the unknown offset by default, and `z_reading` moves it** (ltr8-datetime#24). Under
  `"rfc9557"`, the default, `Z`, `z` and `-00:00` are the unknown offset and `+00:00` a known 0;
  under `"rfc3339"`, `Z`, `z` and `+00:00` are a known 0 and `-00:00` the unknown offset. The
  reading is an option of the time's and the date-time's format and an argument of `text`, and
  `str()` is `text()`. A value keeps no reading. It moves no refusal and no order. A host's `time`
  or `datetime` holds no mark, so `from_time` and `from_datetime` take `zero_offset` as a required
  keyword and decide a zero offset neither way (`test_z_reading.py`, the suite's
  `choice-z-reading`).
- **A conversion refuses a value that would lose a digit or a year**
  (`test_conversions.py`, each test).
- **Two formats made of the same options and refusals, once resolved, are equal**, and equal
  formats answer every text alike, with one hash, one `repr` and one pickle, and an option given
  what unset is is no option (`test_options.py::test_an_option_at_its_default_is_the_same_as_unset`,
  `::test_equal_formats_answer_alike`,
  `::test_a_format_is_immutable_final_and_pickles_whole`). Options that make no format are refused
  (`::test_options_that_make_no_format`, `::test_options_that_make_no_format_of_a_length`).
- **A refusal of the caller's is handed what its protocol names**, the very text given and the range
  of a read, and text and never the value of a write; a quiet read and a check call none and make
  no exception; what a format writes it reads back to the same fields, and a write refuses where a
  read would; a check of fields is false of a date the calendar or a time the clock holds none of;
  a value function is called once, and None from it is a `TypeError`; octets are read in place and
  let go (`test_format.py`, each test). A write judges a writer's reason, `YEAR`, `MAGNITUDE`,
  `MONTHS_RANGE` or `FRACTION`, before the lengths and every option
  (`::test_a_writers_reason_is_judged_before_the_lengths_and_every_option`), and holds a count of
  seconds to the range its read holds, the default range where no bound is set
  (`test_epoch.py::test_a_write_holds_a_count_to_the_range_its_read_holds`).
- **The bounds of a time are the time of day at UTC and of a date-time the instant**, and the
  options are judged in the contract's order (`test_options.py::
  test_a_time_bound_is_the_time_of_day_at_utc_and_a_date_time_bound_is_the_instant`,
  `::test_the_judgement_names_the_first_option_broken_in_the_order_of_the_contract`).
- **A text is a `str` or octets**, and any other type, a view of items wider than an octet or a
  view that is not contiguous is a `TypeError`, also from a read whose name begins `try_`
  (`test_ranges.py::test_octets_are_read_as_the_text_and_another_type_is_a_type_error`). The text
  is positional only and a position is an integer (`test_surface.py::
  test_the_reads_take_the_text_by_place_and_the_range_by_either`,
  `test_ranges.py::test_a_position_that_is_no_int_is_a_type_error`).
- **A `str` subclass is read as the `str` it is**: a subclass that overrides every method fails
  where one is run (`test_ranges.py::
  test_a_str_subclass_is_read_as_the_str_it_holds_and_none_of_its_methods_run`,
  `test_refusals.py::test_a_refusal_holds_nothing_whichever_way_the_text_is_given`). No method of a
  subclass of `str`, `bytes` or `bytearray` is called by a read, a write or a check, its
  `__getattribute__` and its `__buffer__` among them: a text's type is asked of `type`, never of
  `isinstance`, and octets are viewed through the buffer of the built-in type they are
  (`test_subclasses.py`, each test). A named option, `z_reading` or `zero_offset`, is made a plain
  `str` by `str.__str__` before it is judged, so a subclass's `__eq__` and `__hash__` are never
  called (`test_subclasses.py::test_a_named_option_is_judged_as_the_plain_str_it_holds`).
- **`pos` and `endpos` are held to the text as `re` holds them**, and what stands around a part
  changes no answer and is not copied (`test_ranges.py`, in each of its tests).
- **Every type hint of a public class and function resolves**
  (`test_surface.py::test_every_type_hint_resolves`). No module has
  `from __future__ import annotations` (`::test_no_module_postpones_its_annotations`).
- **The wheel holds nothing outside `ltr8/datetime/`** (`scripts/smoke.sh`), and `ltr8` is a
  namespace package (`test_surface.py::test_is_published_in_a_namespace_package`).
- **The public surface is exactly what `test_surface.py` lists** (`::test_publishes_these_names`,
  `::test_a_value_publishes_these_members` and `::test_a_format_publishes_these_members`).
- **The README's examples answer as they are written, and its figures of the limits and of the suite
  are held** (`test_readme.py`).

## Its design in Python

These are this port's own choices, in Python's idiom.

- The six values are small final classes with `__slots__`, and each refuses a subclass at run time:
  `__init_subclass__` raises `TypeError`, since `@final` binds a type checker alone. A pickle holds
  the fields and makes the value again by its constructor, so it cannot make one that a read could
  not.
- A value is made by its constructor as well as by a read, which raises `ValueError` where a field
  is out of range and `TypeError` where a field is not an `int`. `write_value` and a span's
  `write_int` take fields that no value holds, a year past 9999, a duration past 2^63 - 1
  nanoseconds or a period past 32 bits of months, and refuse them through the write refusal's
  `unwritable`, as `DateTimeTextError` or `SpanTextError` by default, so the port has the
  capabilities `YEAR`, `MAGNITUDE` and `MONTHS_RANGE`. A field that is of no date or time at all, a
  month 13, is a `ValueError` of the caller's, raised before any refusal.
- `==` compares the fields. `<` is defined for `Date`, `Duration` and `Period`; the order of two
  times or two date-times is `compare_times` and `compare_date_times`, and `epoch_nanoseconds()`
  gives the instant of a date-time.
- A format is one of six final classes, the constructor its builder, every option by keyword, and
  `STANDARD` the one of none. A bound is a value, and not a text. A format holds its options
  resolved, with `max_length` 64, `min_length` 0 and `fraction_digits` 9 where unset, and an
  `EpochSecondsFormat` with the bounds of the years 0000 to 9999 on a side where none is set, so
  that equality, hash, `repr` and pickle follow. `repr` shows only what differs from the default.
- A count of seconds is an `int`, as the host has it, and `read` answers it. An instant of one
  is an `EpochInstant` of the library's, a count of nanoseconds of any size, since the host's
  `datetime` holds neither the year 0000 nor a digit past the microsecond. Its `to_datetime` and
  `from_datetime` convert. `OffsetDateTime.from_epoch_seconds` makes the date-time of a count, at
  the unknown offset. An instant with a fraction is refused by a write as `FRACTION`, a
  `DateTimeTextError`, so the port has the capabilities `epoch_seconds`, `max_digits` and
  `FRACTION`. The format depends on no other library for its digits: ltr8-number is not one of its
  dependencies, by the owner's word on ltr8-io/ltr8-datetime#58.
- A read is named for the library's type it answers, and there is no read to a host type: the
  host's `date`, `time`, `datetime` and `timedelta` would each refuse a text the format reads, and
  the conversion beside the value is the caller's.
- A refusal holds no value, as the project's rule has it: where the hub's `surface.md` lists
  `error.value`, this port gives none, and the caller reads the text with no option on the value and
  asks `is_writable` of the value, or makes a refusal of their own, which is handed the text.
- `index` is an `int` for every reason: a position in the text, or the end of the range. -1 would be
  an index in Python, where `text[-1]` is the last character, and no reason has none.
- A `try_` read answers None for every refusal, and only for a refusal: a wrong type still raises.
  `is_valid` is true exactly where the read reads. Neither makes an exception.
- A text of a duration or a period is cut once, to the range that is read, and no cut is of more
  than 512 characters. A date, a time and a date-time are read where they stand, and a run of digits
  longer than the form holds is run past, once, by `[0-9]*`, and never made an `int`.
- The port has no read that answers why a text is refused without raising it, for the surface asks
  none of Python.
