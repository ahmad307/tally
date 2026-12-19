"""Exchange rates between currencies. There is no conversion fee."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from tally.errors import CurrencyMismatchError
from tally.money import Currency, Money


@dataclass(frozen=True, slots=True)
class ExchangeRate:
    """One exchange rate between two currencies, saved with the transaction that used it.

    It reads as: 1 `from_currency` = `rate` × `to_currency`.
    For example, from_currency=BHD, to_currency=AED, rate=9.7673 means 1 BHD = 9.7673 AED.
    It can convert in either direction.
    """

    from_currency: Currency
    to_currency: Currency
    rate: Decimal
    provider_name: str
    quoted_at: datetime

    def __post_init__(self) -> None:
        """Reject rates that are meaningless or not exact."""
        if self.from_currency is self.to_currency:
            raise ValueError("an exchange rate needs two different currencies")
        if not isinstance(self.rate, Decimal):
            raise TypeError("rate must be a Decimal")
        if self.rate <= 0:
            raise ValueError("rate must be above zero")
        if self.quoted_at.tzinfo is None:
            raise ValueError("quoted_at must include a timezone")

    def convert(self, money: Money) -> Money:
        """Convert money into the rate's other currency, rounding ties up."""
        if money.currency is self.from_currency:
            return Money.from_amount_rounded(money.amount * self.rate, self.to_currency)
        if money.currency is self.to_currency:
            return Money.from_amount_rounded(money.amount / self.rate, self.from_currency)
        raise CurrencyMismatchError(f"{money.currency} isn't part of the {self.from_currency}/{self.to_currency} rate")

    def includes_currencies(self, currencies: set[Currency]) -> bool:
        """Return True if every given currency is one of this rate's two currencies."""
        return currencies <= {self.from_currency, self.to_currency}


class ExchangeRateProvider(Protocol):
    """An outside service that supplies exchange rates."""

    def get_rate(self, from_currency: Currency, to_currency: Currency, at: datetime) -> ExchangeRate:
        """Return the rate between two currencies at the given moment."""
        ...
