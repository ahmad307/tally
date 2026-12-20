"""Tests for tally/money.py: one class per method."""

from decimal import Decimal

import pytest

from tally.errors import CurrencyMismatchError
from tally.money import Currency, Money
from tests.helpers import aed, bhd


class TestFromAmount:
    def test_stores_aed_amount_as_whole_fils(self) -> None:
        assert Money.from_amount("10.50", Currency.AED).minor_units == 1050

    def test_stores_bhd_amount_with_three_decimal_places(self) -> None:
        assert Money.from_amount("1.05", Currency.BHD).minor_units == 1050

    def test_rejects_amount_with_more_decimal_places_than_the_currency_allows(self) -> None:
        with pytest.raises(ValueError):
            Money.from_amount("1.005", Currency.AED)

    def test_rejects_float_amounts_because_they_are_not_exact(self) -> None:
        with pytest.raises(TypeError):
            Money.from_amount(1.5, Currency.AED)  # type: ignore[arg-type]


class TestFromAmountRounded:
    def test_rounds_an_exact_half_fil_up(self) -> None:
        assert Money.from_amount_rounded(Decimal("0.005"), Currency.AED) == Money.from_amount("0.01", Currency.AED)

    def test_rounds_less_than_half_a_fil_down(self) -> None:
        assert Money.from_amount_rounded(Decimal("0.0049"), Currency.AED) == Money.zero(Currency.AED)

    def test_rounds_bhd_to_three_decimal_places(self) -> None:
        assert Money.from_amount_rounded(Decimal("2.55956"), Currency.BHD) == Money.from_amount("2.560", Currency.BHD)


class TestMultipliedBy:
    def test_applies_the_daily_interest_rate_and_rounds_to_fils(self) -> None:
        assert aed("1234.56").multiplied_by(Decimal("0.0004")) == aed("0.49")

    def test_rounds_an_exact_half_fil_result_up(self) -> None:
        assert aed("12.50").multiplied_by(Decimal("0.0004")) == aed("0.01")


class TestAdd:
    def test_adds_two_amounts_in_the_same_currency(self) -> None:
        assert aed("10.25") + aed("0.75") == aed("11.00")

    def test_raises_currency_mismatch_when_adding_aed_to_bhd(self) -> None:
        with pytest.raises(CurrencyMismatchError):
            aed("1") + bhd("1")
