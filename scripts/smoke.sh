#!/usr/bin/env bash
# Installs the wheel built into dist/ into a fresh virtual environment and imports it from outside
# the source tree. The tests run against src/, so nothing else finds a module, the type marker or a
# licence file the wheel leaves out.
#
# Build first (python -m build). PYTHON names the interpreter the environment is made with.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

shopt -s nullglob
wheels=("$ROOT"/dist/ltr8_datetime-*.whl)
if [ "${#wheels[@]}" -ne 1 ]; then
  echo "smoke: expected one wheel in dist/, found ${#wheels[@]}; build first" >&2
  exit 1
fi

"$PYTHON" -m venv "$WORK/venv"
VENV_PYTHON="$WORK/venv/bin/python"

packages() {
  "$VENV_PYTHON" -m pip list --format=freeze --disable-pip-version-check
}

echo "==> one dependency, of the family"
before="$(packages)"
# The one dependency, ltr8-unicode-units, comes from the index.
"$VENV_PYTHON" -m pip install --quiet --disable-pip-version-check "${wheels[0]}"
added="$(comm -13 <(printf '%s\n' "$before" | sort) <(packages | sort))"
names="$(printf '%s\n' "$added" | sed -E 's/==.*//' | sort | tr '\n' ' ')"
if [ "$names" != "ltr8-datetime ltr8-unicode-units " ]; then
  echo "smoke: the wheel installed more than itself and ltr8-unicode-units" >&2
  printf '%s\n' "$added" >&2
  exit 1
fi

cat > "$WORK/check.py" <<'PY'
import pathlib
import sys

import ltr8.datetime
from ltr8.datetime import (
    DateFormat,
    DateTimeFormat,
    DateTimeParserError,
    DateTimeSyntaxError,
    DurationFormat,
    EpochSecondsFormat,
    OffsetDateTime,
    PeriodFormat,
    SpanSyntaxError,
)

installed = pathlib.Path(ltr8.datetime.__file__).resolve()
if not installed.is_relative_to(pathlib.Path(sys.prefix).resolve()):
    sys.exit(f"imported from {installed}, not from the environment")

moment = DateTimeFormat.STANDARD.read_offset_date_time("2026-01-31T23:59:59Z")
if str(moment) != "2026-01-31T23:59:59Z" or moment.year != 2026:
    sys.exit(f"wrong date-time {moment!r}")
if DateTimeFormat.STANDARD.write_offset_date_time(moment) != "2026-01-31T23:59:59Z":
    sys.exit("wrong date-time written")
if DurationFormat.STANDARD.write_int(DurationFormat.STANDARD.read_int("P3W")) != "PT504H":
    sys.exit("wrong duration text")
if PeriodFormat.STANDARD.write_period(PeriodFormat.STANDARD.read_period("P12M")) != "P1Y":
    sys.exit("wrong period text")
if str(DateFormat.STANDARD.read_date(bytearray(b"0000-02-29"))) != "0000-02-29":
    sys.exit("year 0 was not read from octets")
if DurationFormat(max_length=3).is_valid("PT10S"):
    sys.exit("a text past max_length was read")
try:
    DurationFormat(max_length=4).read_duration("PT\U0001f600S")
except DateTimeParserError:
    sys.exit("wrong error")
except SpanSyntaxError:
    pass
else:
    sys.exit("a character beyond ASCII was read")
if DurationFormat(max_length=3).is_valid("PT\U0001f600S") or not DurationFormat(max_length=4).is_valid("PT0S"):
    sys.exit("a length was not counted in code points")
if EpochSecondsFormat.STANDARD.read_int(b"-1659578233") != -1659578233:
    sys.exit("wrong count of seconds")
if str(OffsetDateTime.from_epoch_seconds(253402300799)) != "9999-12-31T23:59:59Z":
    sys.exit("wrong date-time of a count")
if EpochSecondsFormat.STANDARD.is_valid("007"):
    sys.exit("a leading zero was read")
try:
    DateFormat.STANDARD.read_date("2026-02-30")
except DateTimeSyntaxError as error:
    if (error.reason, error.index) != ("DAY", 8):
        sys.exit(f"refused for {error.reason} at {error.index}")
else:
    sys.exit("a day past the month was not refused")
PY

cat > "$WORK/package.py" <<'PY'
import importlib.metadata
import pathlib
import sys

import ltr8.datetime

if not (pathlib.Path(ltr8.datetime.__file__).parent / "py.typed").is_file():
    sys.exit("no py.typed")

distribution = importlib.metadata.distribution("ltr8-datetime")
licence_files = distribution.metadata.get_all("License-File") or []
for name in ("LICENSE", "NOTICE"):
    if name not in licence_files:
        sys.exit(f"the metadata names no {name}: {licence_files}")
    if not distribution.read_text(f"licenses/{name}"):
        sys.exit(f"the distribution carries no {name}")
# ltr8 is shared with the other libraries of the family. A file of its own there, ltr8/__init__.py
# above all, would hide ltr8.uuid and the rest.
stray = [
    str(file)
    for file in distribution.files or sys.exit("the distribution lists no files")
    if file.parts[:2] != ("ltr8", "datetime") and not file.parts[0].endswith(".dist-info")
]
if stray:
    sys.exit(f"the wheel holds files outside ltr8/datetime: {stray}")
if distribution.metadata["License-Expression"] != "Apache-2.0":
    sys.exit(f"licence {distribution.metadata['License-Expression']}")
PY

# Isolated, and from a directory that is not the checkout, so only the environment is importable.
echo "==> imports from outside the source tree, reads and refuses"
(cd "$WORK" && "$VENV_PYTHON" -I check.py)

echo "==> carries its type marker, licence and notice, and nothing outside ltr8/datetime"
(cd "$WORK" && "$VENV_PYTHON" -I package.py)

echo "smoke: OK"
