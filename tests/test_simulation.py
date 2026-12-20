"""Tests for tally/simulation.py: one class per method."""

import pytest

from tally.simulation import SCENARIO_ACCOUNTS, SCENARIO_EVENTS, LedgerSimulation
from tests.helpers import day


def run_scenario(capsys: pytest.CaptureFixture[str]) -> str:
    LedgerSimulation(SCENARIO_EVENTS, SCENARIO_ACCOUNTS, first_day=day(1)).run()
    return capsys.readouterr().out


class TestRun:
    def test_prints_a_report_for_each_of_the_six_days(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = run_scenario(capsys)
        assert all(f"=== Day {number} " in output for number in range(1, 7))
        assert "=== Day 7 " not in output

    def test_reports_the_events_the_ledger_refuses(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = run_scenario(capsys)
        assert "E5: SettlementAmountMismatchError" in output
        assert "E6: HoldNotActiveError" in output
        assert "E7: ValueDateClosedError" in output
        assert "E9: UnknownTransactionError" in output

    def test_reports_closing_balances_and_day_six_interest(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = run_scenario(capsys)
        assert "ACC-001: 650.00 AED" in output
        assert "ACC-002: 10.000 BHD" in output
        assert "ACC-001: 1.24 AED" in output
