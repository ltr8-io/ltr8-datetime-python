"""The refusals of a text, and the types of what they carry."""

from typing import Literal, TypeAlias

# A minor version may add a reason; a caller that matches every reason keeps a default arm.
DateTimeReason: TypeAlias = Literal[
    "DIGIT",
    "SEPARATOR",
    "OFFSET",
    "END",
    "TRAILING",
    "MONTH",
    "DAY",
    "HOUR",
    "MINUTE",
    "SECOND",
    "LEAP_SECOND",
    "OFFSET_HOUR",
    "OFFSET_MINUTE",
]
# A minor version may add a reason; a caller that matches every reason keeps a default arm.
SpanReason: TypeAlias = Literal[
    "DIGIT",
    "DESIGNATOR",
    "COMPONENT",
    "ORDER",
    "END",
    "TRAILING",
    "EMPTY",
]
# A minor version may add a limit; a caller that matches every limit keeps a default arm.
Limit: TypeAlias = Literal["FRACTION_LENGTH", "MAGNITUDE", "MONTHS_RANGE"]
# A minor version may add a reason; a caller that matches every reason keeps a default arm.
DateTimeTextReason: TypeAlias = Literal["YEAR", "FRACTION"]
# A minor version may add a reason; a caller that matches every reason keeps a default arm.
SpanTextReason: TypeAlias = Literal["MAGNITUDE", "MONTHS_RANGE"]
# A minor version may add a constraint; a caller that matches every constraint keeps a default arm.
Constraint: TypeAlias = Literal[
    "MIN_LENGTH",
    "MAX_LENGTH",
    "FRACTION_DIGITS",
    "MIN",
    "EXCLUSIVE_MIN",
    "MAX",
    "EXCLUSIVE_MAX",
    "MULTIPLE_OF",
]


class DateTimeParserError(ValueError):
    """
    Raised by the library's refusal of every read of a date, a time or a date-time that refuses,
    and of every write that its options refuse. It is always a ``DateTimeSyntaxError``, a
    ``DateTimeConstraintError`` or a ``DateTimeLimitError``, and no other. A later version may add
    a kind, so a caller keeps a default arm. Its name is the one released with the parsers, which
    the formats replace; it is kept, so that a caller's ``except`` still holds.
    """


class SpanParserError(ValueError):
    """
    Raised by the library's refusal of every read of a duration or a period that refuses, and of
    every write that its options refuse. It is always a ``SpanSyntaxError``, a
    ``SpanConstraintError`` or a ``SpanLimitError``, and no other. A later version may add a kind,
    so a caller keeps a default arm. Its name is the one released with the parsers, which the
    formats replace; it is kept, so that a caller's ``except`` still holds.
    """


class DateTimeSyntaxError(DateTimeParserError):
    """
    Raised when a text is no date, time or date-time.

    ``str(error)``, the message, is for reading and may be logged whatever the text: it holds
    numbers and no character of the text. No attribute holds the text. The traceback of an error
    that was caught does, as any exception's does: ``error.with_traceback(None)`` lets go of it.

    Attributes:
        reason: Why the text was refused, the first fault that the contract's order meets: the
            form from the left, then each field from the left. The length of the fraction is a
            limit, and a ``DateTimeLimitError``.

            - ``'DIGIT'``: no digit where one belongs, a fraction's first among them.
            - ``'SEPARATOR'``: not the ``-``, ``:`` or ``T`` that the form has there.
            - ``'OFFSET'``: after the seconds or the fraction, neither ``.``, ``Z``, ``z``,
              ``+`` nor ``-``.
            - ``'END'``: the text ends where the form goes on.
            - ``'TRAILING'``: a character after the form is complete.
            - ``'MONTH'``, ``'DAY'``, ``'HOUR'``, ``'MINUTE'``, ``'SECOND'``, ``'OFFSET_HOUR'``,
              ``'OFFSET_MINUTE'``: a field out of its range, as ``index`` is its first digit. A
              day is judged by the calendar of the year and the month, year 0000 a leap year.
            - ``'LEAP_SECOND'``: second ``60``, which the library refuses.
        index: Where, as an index of code points into the text passed, and not into the part that
            ``pos`` and ``endpos`` gave. It is an ``int`` for every reason.
    """

    reason: DateTimeReason
    index: int

    def __init__(self, message: str, reason: DateTimeReason, index: int) -> None:
        # All three are the exception's args, so that it pickles and copies as any exception does.
        super().__init__(message, reason, index)
        self.reason = reason
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class SpanSyntaxError(SpanParserError):
    """
    Raised when a text is no duration or period.

    ``str(error)``, the message, is for reading and may be logged whatever the text: it holds
    numbers and no character of the text. No attribute holds the text. The traceback of an error
    that was caught does, as any exception's does: ``error.with_traceback(None)`` lets go of it.

    Attributes:
        reason: Why the text was refused, judged from the left for its form. A fraction's
            length and the magnitude are limits, and a ``SpanLimitError``.

            - ``'DIGIT'``: no digit where one belongs.
            - ``'DESIGNATOR'``: a character where a designator or the ``P`` belongs.
            - ``'COMPONENT'``: a component that the format does not hold, as ``Y`` in a duration or
              ``D`` in a period.
            - ``'ORDER'``: a designator out of order or repeated.
            - ``'END'``: the text ends where the form goes on.
            - ``'TRAILING'``: a character after the form is complete.
            - ``'EMPTY'``: no component: ``P``, ``-P``, ``PT`` and ``-PT``.
        index: Where, as an index of code points into the text passed, and not into the part that
            ``pos`` and ``endpos`` gave. It is an ``int`` for every reason.
    """

    reason: SpanReason
    index: int

    def __init__(self, message: str, reason: SpanReason, index: int) -> None:
        super().__init__(message, reason, index)
        self.reason = reason
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class DateTimeConstraintError(DateTimeParserError):
    """
    Raised when a format reads or writes a date, a time, a date-time or a count of seconds that its
    options refuse, and a count's text of a length they refuse. The refusal holds nothing of the
    text and no value: a caller who wants the value reads the text with a format of no option on
    it, and asks ``is_writable_`` of the value of the format that has the options, or makes the
    format with a refusal of their own, which is handed the text.

    Attributes:
        constraint: The option broken, one of ``'FRACTION_DIGITS'``, ``'MIN'``,
            ``'EXCLUSIVE_MIN'``, ``'MAX'`` and ``'EXCLUSIVE_MAX'``, and of a count of seconds
            ``'MIN_LENGTH'`` and ``'MAX_LENGTH'``.
        bound: The figure of the option broken, an ``int``, where it is a whole number: for
            ``'MIN_LENGTH'`` and ``'MAX_LENGTH'`` the length a count's text was held to, in code
            points; for ``'FRACTION_DIGITS'`` the format's ``fraction_digits``; for a count of
            seconds' ``'MIN'``, ``'EXCLUSIVE_MIN'``, ``'MAX'`` and ``'EXCLUSIVE_MAX'`` the count
            of seconds the option names, the exclusive one itself, and -62167219200 or
            253402300799 where no bound of that side is set. ``None`` for a bound held as a date,
            a time or a date-time. It is a figure of the format and nothing of the text.
        count: The code points of the count's text refused, for ``'MIN_LENGTH'`` and
            ``'MAX_LENGTH'``: of the range read, or of the text a write would have written.
            ``None`` for every other constraint. It is a count and nothing of the text.
    """

    constraint: Constraint
    bound: int | None
    count: int | None

    def __init__(
        self,
        message: str,
        constraint: Constraint,
        bound: int | None = None,
        count: int | None = None,
    ) -> None:
        super().__init__(message, constraint, bound, count)
        self.constraint = constraint
        self.bound = bound
        self.count = count

    def __str__(self) -> str:
        return str(self.args[0])


class SpanConstraintError(SpanParserError):
    """
    Raised when a text, read or written, is of fewer code points than the ``min_length`` of a
    format or of more than its ``max_length``, or than the default maximum where none is set, and
    when a duration or a period that a format reads or writes is one that its other options refuse.
    The refusal holds nothing of the text and no value: a caller who wants the value reads the text
    with a format of no option on it, and asks ``is_writable_`` of the value of the format that has
    the options, or makes the format with a refusal of their own, which is handed the text.

    Attributes:
        constraint: The option broken. ``'MAX_LENGTH'`` is also the default maximum, where no
            option is set.
        bound: The figure of the option broken, an ``int``, where it is a whole number: for
            ``'MIN_LENGTH'`` and ``'MAX_LENGTH'`` the length the text was held to, in code points,
            and for ``'FRACTION_DIGITS'`` the format's ``fraction_digits``. ``None`` for a bound
            held as a duration or a period, ``'MULTIPLE_OF'`` among them. It is a figure of the
            format and nothing of the text.
        count: The code points of the text refused, an ``int``, for ``'MIN_LENGTH'`` and
            ``'MAX_LENGTH'``: of the range read, or of the text a write would have written.
            ``None`` for every other constraint. It is a count and nothing of the text.
    """

    constraint: Constraint
    bound: int | None
    count: int | None

    def __init__(
        self,
        message: str,
        constraint: Constraint,
        bound: int | None = None,
        count: int | None = None,
    ) -> None:
        super().__init__(message, constraint, bound, count)
        self.constraint = constraint
        self.bound = bound
        self.count = count

    def __str__(self) -> str:
        return str(self.args[0])


class DateTimeLimitError(DateTimeParserError):
    """
    Raised when a text of a date, a time or a date-time passes a limit that no option moves: the
    value is to be stored another way, or read by another reader. The refusal holds nothing of the
    text, and ``str(error)`` is safe to log.

    Attributes:
        limit: Which limit: ``'FRACTION_LENGTH'``, a fraction of more than nine digits.
        bound: The limit's figure, an ``int``: ``9``, the digits of a fraction.
        index: Where, as an index of code points into the text passed, and not into the part that
            ``pos`` and ``endpos`` gave. For ``'FRACTION_LENGTH'`` it is the tenth digit.
    """

    limit: Limit
    bound: int
    index: int

    def __init__(self, message: str, limit: Limit, bound: int, index: int) -> None:
        super().__init__(message, limit, bound, index)
        self.limit = limit
        self.bound = bound
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class SpanLimitError(SpanParserError):
    """
    Raised when a text of a duration or a period passes a limit that no option moves: the value is
    to be stored another way, or read by another reader. The refusal holds nothing of the text,
    and ``str(error)`` is safe to log.

    Attributes:
        limit: Which limit.

            - ``'FRACTION_LENGTH'``: a fraction of more than nine digits. ``bound`` is ``9``, and
              ``index`` the tenth digit.
            - ``'MAGNITUDE'``: a duration past 2^63 - 1 nanoseconds either side of zero.
              ``bound`` is ``9223372036854775807``.
            - ``'MONTHS_RANGE'``: a period past 2147483647 months, or -2147483648. ``bound`` is
              the one that the text passed. ``index`` of the last two is the first digit of the
              component that carries the sum past the range.
        bound: The limit's figure, an ``int``.
        index: Where, as an index of code points into the text passed, and not into the part that
            ``pos`` and ``endpos`` gave.
    """

    limit: Limit
    bound: int
    index: int

    def __init__(self, message: str, limit: Limit, bound: int, index: int) -> None:
        super().__init__(message, limit, bound, index)
        self.limit = limit
        self.bound = bound
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class DateTimeTextError(ValueError):
    """
    Raised by a format's write, by default, where the fields given to ``write_value`` make a date
    or a date-time that the form has no text for. It is no ``DateTimeParserError``: no text was
    read. It holds nothing of the value, and ``str(error)`` is safe to log.

    Attributes:
        reason: Why.

            - ``'YEAR'``: a year outside 0000 to 9999, which the form's four digits cannot write.
            - ``'FRACTION'``: an ``EpochInstant`` with a fraction of a second, which a count of
              seconds cannot write.
    """

    reason: DateTimeTextReason

    def __init__(self, message: str, reason: DateTimeTextReason) -> None:
        super().__init__(message, reason)
        self.reason = reason

    def __str__(self) -> str:
        return str(self.args[0])


class SpanTextError(ValueError):
    """
    Raised by a format's write, by default, where the count given to ``write_int`` or
    ``write_value`` is a duration or a period that the library has no text for. It is no
    ``SpanParserError``: no text was read. It holds nothing of the value, and ``str(error)`` is
    safe to log.

    Attributes:
        reason: Why.

            - ``'MAGNITUDE'``: a duration past 2^63 - 1 nanoseconds either side of zero.
            - ``'MONTHS_RANGE'``: a period outside -2147483648 to 2147483647 months.
    """

    reason: SpanTextReason

    def __init__(self, message: str, reason: SpanTextReason) -> None:
        super().__init__(message, reason)
        self.reason = reason

    def __str__(self) -> str:
        return str(self.args[0])


def date_time_unwritable(reason: DateTimeTextReason) -> DateTimeTextError:
    """The refusal of a value that the form has no text for."""
    return DateTimeTextError(_DATE_TIME_TEXT_MESSAGES[reason], reason)


def span_unwritable(reason: SpanTextReason) -> SpanTextError:
    """The refusal of a count that the library has no text for."""
    return SpanTextError(_SPAN_TEXT_MESSAGES[reason], reason)


_DATE_TIME_TEXT_MESSAGES: dict[DateTimeTextReason, str] = {
    "YEAR": "the value has no RFC 3339 text: its year is outside 0000 to 9999",
    "FRACTION": "the value has no text of a count of seconds: it holds a fraction of a second",
}
_SPAN_TEXT_MESSAGES: dict[SpanTextReason, str] = {
    "MAGNITUDE": "the value has no text of the form: its magnitude is past 2^63 - 1 nanoseconds",
    "MONTHS_RANGE": (
        "the value has no text of the form: its months are outside -2147483648 to 2147483647"
    ),
}


def syntax(reason: DateTimeReason, at: int) -> DateTimeSyntaxError:
    """The refusal of a date, a time or a date-time. Raised where it is made and held by no name."""
    return DateTimeSyntaxError(_DATE_TIME_MESSAGES[reason].format(at), reason, at)


def span_syntax(reason: SpanReason, at: int) -> SpanSyntaxError:
    """The refusal of a duration or a period, raised where it is made."""
    return SpanSyntaxError(_SPAN_MESSAGES[reason].format(at), reason, at)


def date_time_limit(at: int) -> DateTimeLimitError:
    """The refusal of a fraction of more than nine digits, in a date, a time or a date-time."""
    return DateTimeLimitError(_FRACTION_MESSAGE.format(at), "FRACTION_LENGTH", FRACTION_DIGITS, at)


def span_limit(limit: Limit, bound: int, at: int) -> SpanLimitError:
    """The refusal of a duration or a period past a limit, raised where it is made."""
    return SpanLimitError(_LIMIT_MESSAGES[limit].format(at), limit, bound, at)


FRACTION_DIGITS = 9
_FRACTION_MESSAGE = "the fraction has ten digits or more, and the tenth is at index {0}"
_LIMIT_MESSAGES: dict[Limit, str] = {
    "FRACTION_LENGTH": _FRACTION_MESSAGE,
    "MAGNITUDE": (
        "the component that begins at index {0} takes the duration past 2^63 - 1 nanoseconds"
    ),
    "MONTHS_RANGE": (
        "the component that begins at index {0} takes the period past 32 bits of months"
    ),
}

_DATE_TIME_MESSAGES: dict[DateTimeReason, str] = {
    "DIGIT": "the character at index {0} is not a digit, and the form has one there",
    "SEPARATOR": "the character at index {0} is not the separator that the form has there",
    "OFFSET": "the character at index {0} is neither '.', 'Z', 'z', '+' nor '-'",
    "END": "the text ends at index {0}, and the form goes on",
    "TRAILING": "the character at index {0} follows the end of the form",
    "MONTH": "the month at index {0} is not 01 to 12",
    "DAY": "the day at index {0} is not 01 to the length of the month",
    "HOUR": "the hour at index {0} is past 23",
    "MINUTE": "the minute at index {0} is past 59",
    "SECOND": "the second at index {0} is past 60",
    "LEAP_SECOND": "the second at index {0} is 60, a leap second, which the library refuses",
    "OFFSET_HOUR": "the offset hour at index {0} is past 23",
    "OFFSET_MINUTE": "the offset minute at index {0} is past 59",
}

_SPAN_MESSAGES: dict[SpanReason, str] = {
    "DIGIT": "the character at index {0} is not a digit, and the form has one there",
    "DESIGNATOR": "the character at index {0} is neither the P nor a designator that the form has",
    "COMPONENT": "the designator at index {0} is of a component that the format does not hold",
    "ORDER": "the designator at index {0} is out of order or repeated",
    "END": "the text ends at index {0}, and the form goes on",
    "TRAILING": "the character at index {0} follows the end of the form",
    "EMPTY": "the text ends at index {0}, and holds no component",
}


def date_time_constraint(
    name: Constraint, limit: int | None = None, count: int = 0
) -> DateTimeConstraintError:
    """
    The refusal of a date, a time, a date-time or a count of seconds by an option, raised where it
    is made: of a count's lengths, with the figure and the count of the text; of
    ``fraction_digits`` and of a count of seconds' bound, with the option's figure; of a bound
    that is a value, with None.
    """
    if limit is not None and name in ("MIN_LENGTH", "MAX_LENGTH"):
        return DateTimeConstraintError(_length_message(name, limit), name, limit, count)
    return DateTimeConstraintError(_VALUE_MESSAGES[name], name, limit)


def epoch_syntax(at: int) -> DateTimeSyntaxError:
    """The refusal of a text that is no count of seconds, ``DIGIT`` its one reason."""
    return DateTimeSyntaxError(_EPOCH_MESSAGE.format(at), "DIGIT", at)


def epoch_digits(at: int) -> DateTimeSyntaxError:
    """The refusal of a count whose digit at ``at`` is past ``max_digits``: ``DIGIT`` there."""
    return DateTimeSyntaxError(_EPOCH_DIGITS_MESSAGE.format(at), "DIGIT", at)


_EPOCH_MESSAGE = (
    "the character at index {0} is not a digit where a count has one, or follows a leading 0"
)
_EPOCH_DIGITS_MESSAGE = "the digit at index {0} is past max_digits"


def _length_message(name: Constraint, limit: int) -> str:
    if name == "MIN_LENGTH":
        return f"the text is of fewer code points than min_length {limit}"
    return f"the text is of more code points than max_length {limit}"


def span_constraint(
    name: Constraint, limit: int | None = None, count: int = 0
) -> SpanConstraintError:
    """The refusal of a duration or a period by an option, raised where it is made: of a length,
    with the figure and the count of the text; of ``fraction_digits``, with its figure; of a bound
    that is a value, with None."""
    if limit is not None and name in ("MIN_LENGTH", "MAX_LENGTH"):
        return SpanConstraintError(_length_message(name, limit), name, limit, count)
    return SpanConstraintError(_VALUE_MESSAGES[name], name, limit)


_VALUE_MESSAGES: dict[Constraint, str] = {
    "FRACTION_DIGITS": "the value has a fraction of more digits than fraction_digits",
    "MIN": "the value is before min",
    "EXCLUSIVE_MIN": "the value is not after exclusive_min",
    "MAX": "the value is after max",
    "EXCLUSIVE_MAX": "the value is not before exclusive_max",
    "MULTIPLE_OF": "the value is not a multiple of multiple_of",
}
