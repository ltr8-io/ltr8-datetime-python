"""The proleptic Gregorian calendar, which RFC 3339 section 5.7 and Appendix C give, year 0000 a
leap year."""

_LENGTHS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def is_leap(year: int) -> bool:
    """Whether the year has a 29th of February."""
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(year: int, month: int) -> int:
    """The length of a month, 1 to 12, of a year."""
    if month == 2 and is_leap(year):
        return 29
    return _LENGTHS[month - 1]


def days_from_civil(year: int, month: int, day: int) -> int:
    """
    The days from 1970-01-01 to the date, negative before it. The year may be any integer, which
    the arithmetic of a floor division holds for.
    """
    shifted = year - (1 if month <= 2 else 0)
    era = shifted // 400
    year_of_era = shifted - era * 400
    day_of_year = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    day_of_era = year_of_era * 365 + year_of_era // 4 - year_of_era // 100 + day_of_year
    return era * 146097 + day_of_era - 719468
