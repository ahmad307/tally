"""Tests for tally/exchange_rates.py: one class per method."""

from decimal import Decimal

import pytest

from tally.exchange_rates import ExchangeRate
from tally.money import Currency
from tests.helpers import BHD_TO_AED_RATE, OPENED_AT, aed, bhd


class TestExchangeRatePostInit:
    def test_rejects_a_rate_between_the_same_currency(self) -> None:
        with pytest.raises(ValueError):
            ExchangeRate(Currency.AED, Currency.AED, Decimal("1"), "test", OPENED_AT)

    def test_rejects_a_zero_rate(self) -> None:
        with pytest.raises(ValueError):
            ExchangeRate(Currency.BHD, Currency.AED, Decimal("0"), "test", OPENED_AT)

    def test_rejects_a_float_rate(self) -> None:
        with pytest.raises(TypeError):
            ExchangeRate(Currency.BHD, Currency.AED, 9.7673, "test", OPENED_AT)  # type: ignore[arg-type]


class TestConvert:
    def test_converts_aed_to_bhd_and_rounds_ties_up(self) -> None:
        assert BHD_TO_AED_RATE.convert(aed("25.00")) == bhd("2.560")

    def test_converts_bhd_to_aed(self) -> None:
        assert BHD_TO_AED_RATE.convert(bhd("10")) == aed("97.67")
