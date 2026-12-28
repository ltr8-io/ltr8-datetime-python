"""What the formats share: the range of a read, a view of octets, the options' checks, the bounds
and the faults of an option. Nothing here raises a refusal of a text."""

from collections.abc import Callable
from operator import index
from typing import Any, NamedTuple, TypeAlias, TypeGuard, cast

from ._errors import Constraint

Octets: TypeAlias = bytes | bytearray | memoryview
"""The octets a read takes beside a ``str``: ``bytes``, a ``bytearray`` or a ``memoryview``."""

BOUNDS = ("min", "exclusive_min", "max", "exclusive_max")
MAX_LENGTH = 64
UPPER_BOUND = 8 * MAX_LENGTH


class LengthFault(NamedTuple):
    """Why a text is refused for its length: the bound broken, and the bound in force."""

    constraint: Constraint
    bound: int


class BoundFault(NamedTuple):
    """Why a value read is refused by an option on it: the option broken, the first in order."""

    constraint: Constraint


def clamp(size: int, pos: int, endpos: int) -> tuple[int, int]:
    """
    The range that ``pos`` and ``endpos`` give of a text of ``size``, each held to it as ``re``
    holds it. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``.
    """
    start = min(max(index(pos), 0), size)
    return start, max(min(index(endpos), size), start)


# What ``memoryview`` asks of a buffer, ``inspect.BufferFlags.FULL_RO``: its format, its shape and
# its strides, read only.
_FULL_RO = 0x11C
# The buffers of the built-in types, from Python 3.12, where a class may give one of its own. Before
# it none can, and ``memoryview`` reads the built-in's.
_BYTES_BUFFER: Callable[[bytes, int], memoryview] | None = getattr(bytes, "__buffer__", None)
_BYTEARRAY_BUFFER: Callable[[bytearray, int], memoryview] | None = getattr(
    bytearray, "__buffer__", None
)


def _buffer(octets: Octets) -> memoryview:
    """A view of the octets, taken by the buffer of the built-in type they are."""
    kind = type(octets)
    if kind is bytes or kind is bytearray or kind is memoryview or _BYTES_BUFFER is None:
        return memoryview(octets)
    # A subclass of ``bytes`` or ``bytearray``: ``memoryview`` has none.
    if issubclass(kind, bytes):
        return _BYTES_BUFFER(octets, _FULL_RO)  # type: ignore[arg-type]
    if _BYTEARRAY_BUFFER is None:
        raise AssertionError("bytearray has a buffer where bytes has one")
    return _BYTEARRAY_BUFFER(octets, _FULL_RO)  # type: ignore[arg-type]


def byte_view(octets: Octets) -> memoryview:
    """
    The octets as one view of bytes, which the caller releases, so that a ``bytearray`` can be
    resized after a read, a refused one among them. Made with no ``with``, so that a quiet read
    raises nothing, not even a generator's end. The octets are taken through the buffer of
    ``bytes`` or ``bytearray`` itself, never through a subclass's methods: from Python 3.12 a class
    may give ``memoryview`` a buffer of its own by ``__buffer__``, which would read other octets.
    """
    whole = _buffer(octets)
    if not whole.c_contiguous:
        whole.release()
        raise TypeError("the octets must be one run of bytes")
    if whole.format == "B" and whole.ndim == 1:
        return whole
    if whole.itemsize != 1:
        whole.release()
        raise TypeError("the octets must be a run of bytes, not of wider items")
    view = whole.cast("B")
    whole.release()
    return view


def is_str(text: object) -> TypeGuard[str]:
    """
    Whether ``text`` is a ``str``, of a subclass or not, by its type: ``isinstance`` asks an
    object's ``__class__`` where its type fails, which a subclass of octets may answer itself.
    """
    return issubclass(type(text), str)


def octets_of(text: object) -> Octets:
    """The text as octets, or a ``TypeError`` where it is neither a ``str`` nor octets."""
    # Of the type, and not ``isinstance``, as ``is_str`` says.
    if not issubclass(type(text), bytes | bytearray | memoryview):
        raise TypeError(
            f"the text must be a str, bytes, a bytearray or a memoryview, not {type(text).__name__}"
        )
    return cast(Octets, text)


def check_str(text: object) -> None:
    """A ``TypeError`` where the text to write as given is no ``str``."""
    if not is_str(text):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")


def whole(name: str, given: object) -> int | None:
    """An option of a figure as a plain ``int``, or None where it is unset."""
    if given is None:
        return None
    # A bool is an int in Python, and no number of code points or digits.
    if not issubclass(type(given), int) or type(given) is bool:
        raise TypeError(f"{name} must be an int, not {type(given).__name__}")
    # A plain int, made before it is compared: an ``int`` subclass may compare as it likes, and an
    # ``IntEnum`` would otherwise be shown and pickled as itself.
    return int.__index__(cast(int, given))


def field(name: str, given: object) -> int:
    """A part given to a write: a plain ``int``, which a ``bool`` is not."""
    if not issubclass(type(given), int) or type(given) is bool:
        raise TypeError(f"{name} must be an int, not {type(given).__name__}")
    return int.__index__(cast(int, given))


def digits(given: object) -> int:
    """The most fraction digits, 9 where none is set, since a fraction is of nine at the most."""
    most = whole("fraction_digits", given)
    if most is None:
        return 9
    if not 0 <= most <= 9:
        raise ValueError("fraction_digits is not 0 to 9")
    return most


def lengths(min_length: object, max_length: object) -> tuple[int, int]:
    """The least and the most, each at what unset is, once the options are judged."""
    least = whole("min_length", min_length)
    most = whole("max_length", max_length)
    if least is not None and least < 0:
        raise ValueError("min_length is below 0")
    if most is not None and most <= 0:
        raise ValueError("max_length is not above 0")
    if most is not None and most > UPPER_BOUND:
        raise ValueError(f"max_length is above {UPPER_BOUND}, the upper bound")
    resolved = MAX_LENGTH if most is None else most
    if least is not None and least > resolved:
        raise ValueError("min_length is above max_length, set or by default")
    return 0 if least is None else least, resolved


def refusal(name: str, given: object, methods: tuple[str, ...]) -> None:
    """A ``TypeError`` where a refusal lacks a method its protocol names."""
    for method in methods:
        if not callable(getattr(given, method, None)):
            raise TypeError(f"{name} has no method {method}, which a refusal answers")


def made(value: object) -> None:
    """A ``TypeError`` where a value function answered None, which no read answers."""
    if value is None:
        raise TypeError("the value function answered None, which no read answers")


# The nanoseconds in a unit of 10^-n seconds, for n from 0 to 9.
STEPS = (10**9, 10**8, 10**7, 10**6, 10**5, 10**4, 10**3, 10**2, 10, 1)


class Bounds:
    """The four bounds of a format and what each judges, held with the order key of each."""

    __slots__ = ("keys", "values")

    keys: tuple[Any, ...]
    values: tuple[Any, ...]

    def __init__(
        self,
        kind: type,
        key: Callable[[Any], Any],
        bounds: tuple[object, object, object, object],
    ) -> None:
        for name, bound in zip(BOUNDS, bounds, strict=True):
            if bound is not None and type(bound) is not kind:
                raise TypeError(f"{name} must be a {kind.__name__}, not {type(bound).__name__}")
        low, low_exclusive, high, high_exclusive = bounds
        if low is not None and low_exclusive is not None:
            raise ValueError("min and exclusive_min are both set")
        if high is not None and high_exclusive is not None:
            raise ValueError("max and exclusive_max are both set")
        keys = tuple(None if bound is None else key(bound) for bound in bounds)
        lower = keys[0] if keys[0] is not None else keys[1]
        upper = keys[2] if keys[2] is not None else keys[3]
        if lower is not None and upper is not None:
            if lower > upper:
                raise ValueError("the lower bound is after the upper")
            if lower == upper and (low_exclusive is not None or high_exclusive is not None):
                raise ValueError("the lower bound is at the upper, and one of them is exclusive")
        self.values = bounds
        self.keys = keys

    def broken(self, key: Any) -> Constraint | None:
        """The bound that the key breaks, the first of the four in the order that they are named."""
        low, low_exclusive, high, high_exclusive = self.keys
        if low is not None and key < low:
            return "MIN"
        if low_exclusive is not None and key <= low_exclusive:
            return "EXCLUSIVE_MIN"
        if high is not None and key > high:
            return "MAX"
        if high_exclusive is not None and key >= high_exclusive:
            return "EXCLUSIVE_MAX"
        return None

    def of(self, constraint: Constraint) -> Any:
        """The bound that holds the constraint."""
        return self.values[_PLACES[constraint]]

    def given(self) -> dict[str, Any]:
        return {n: v for n, v in zip(BOUNDS, self.values, strict=True) if v is not None}


_PLACES: dict[Constraint, int] = {"MIN": 0, "EXCLUSIVE_MIN": 1, "MAX": 2, "EXCLUSIVE_MAX": 3}
