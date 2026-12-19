"""Currencies and amounts of money."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

from tally.errors import CurrencyMismatchError


class Currency(Enum):
    """A currency the ledger supports, with how many decimal places it uses."""

    AED = ("AED", 2)
    BHD = ("BHD", 3)

    def __init__(self, code: str, decimal_places: int) -> None:
        """Store the currency's code and number of decimal places."""
        self.code = code
        self.decimal_places = decimal_places

    def __str__(self) -> str:
        """Show the currency as its code, e.g. 'AED'."""
        return self.code


@dataclass(frozen=True, slots=True)
class Money:
    """An exact amount of money in one currency.

    The amount is stored as a whole number of the currency's smallest unit
    (fils), so 10.50 AED is stored as 1050 and 1.050 BHD is stored as 1050.
    """

    minor_units: int
    currency: Currency

    def __post_init__(self) -> None:
        """Reject values that aren't a whole number of minor units in a known currency."""
        if not isinstance(self.minor_units, int) or isinstance(self.minor_units, bool):
            raise TypeError(f"minor_units must be an int, got {type(self.minor_units).__name__}")
        if not isinstance(self.currency, Currency):
            raise TypeError(f"currency must be a Currency, got {self.currency!r}")

    @classmethod
    def zero(cls, currency: Currency) -> Money:
        """Return zero in the given currency."""
        return cls(0, currency)

    @classmethod
    def from_amount(cls, amount: Decimal | str | int, currency: Currency) -> Money:
        """Create money from an exact amount, e.g. Money.from_amount("10.50", Currency.AED).

        Raises ValueError if the amount has more decimal places than the
        currency allows. Floats are refused because they aren't exact.
        """
        exact_amount = _to_decimal(amount)
        minor_units = exact_amount.scaleb(currency.decimal_places)
        if minor_units != minor_units.to_integral_value():
            raise ValueError(f"{amount} has more than {currency.decimal_places} decimal places for {currency}")
        return cls(int(minor_units), currency)

    @classmethod
    def from_amount_rounded(cls, amount: Decimal, currency: Currency) -> Money:
        """Create money from any amount, rounding to the currency's precision (ties round up)."""
        smallest_step = Decimal(1).scaleb(-currency.decimal_places)
        rounded_amount = _to_decimal(amount).quantize(smallest_step, rounding=ROUND_HALF_UP)
        return cls(int(rounded_amount.scaleb(currency.decimal_places)), currency)

    @property
    def amount(self) -> Decimal:
        """The amount as a decimal number, e.g. Decimal('10.50')."""
        return Decimal(self.minor_units).scaleb(-self.currency.decimal_places)

    def is_zero(self) -> bool:
        """Return True if the amount is exactly zero."""
        return self.minor_units == 0

    def is_positive(self) -> bool:
        """Return True if the amount is above zero."""
        return self.minor_units > 0

    def is_negative(self) -> bool:
        """Return True if the amount is below zero."""
        return self.minor_units < 0

    def multiplied_by(self, factor: Decimal) -> Money:
        """Multiply by an exact factor, rounding the result to the currency's precision."""
        return Money.from_amount_rounded(self.amount * _to_decimal(factor), self.currency)

    def __add__(self, other: Money) -> Money:
        """Add two amounts in the same currency."""
        self._require_same_currency(other)
        return Money(self.minor_units + other.minor_units, self.currency)

    def __sub__(self, other: Money) -> Money:
        """Subtract an amount in the same currency."""
        self._require_same_currency(other)
        return Money(self.minor_units - other.minor_units, self.currency)

    def __neg__(self) -> Money:
        """Return the same amount with the opposite sign."""
        return Money(-self.minor_units, self.currency)

    def __lt__(self, other: Money) -> bool:
        """Return True if this amount is less than the other."""
        self._require_same_currency(other)
        return self.minor_units < other.minor_units

    def __le__(self, other: Money) -> bool:
        """Return True if this amount is less than or equal to the other."""
        self._require_same_currency(other)
        return self.minor_units <= other.minor_units

    def __gt__(self, other: Money) -> bool:
        """Return True if this amount is greater than the other."""
        self._require_same_currency(other)
        return self.minor_units > other.minor_units

    def __ge__(self, other: Money) -> bool:
        """Return True if this amount is greater than or equal to the other."""
        self._require_same_currency(other)
        return self.minor_units >= other.minor_units

    def __str__(self) -> str:
        """Show the amount with its currency, e.g. '10.50 AED'."""
        return f"{self.amount} {self.currency}"

    def _require_same_currency(self, other: object) -> None:
        """Raise an error unless the other value is money in the same currency."""
        if not isinstance(other, Money):
            raise TypeError(f"expected Money, got {type(other).__name__}")
        if other.currency is not self.currency:
            raise CurrencyMismatchError(f"cannot combine {self.currency} with {other.currency}")


def _to_decimal(value: Decimal | str | int) -> Decimal:
    """Convert a value to an exact Decimal, refusing floats."""
    if isinstance(value, float):
        raise TypeError("floats aren't exact; pass a Decimal, str or int")
    return value if isinstance(value, Decimal) else Decimal(value)
