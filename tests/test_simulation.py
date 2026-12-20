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
        assert "E8: AuthorizationDeclinedError" in output
        assert "E7:" not in output and "E9:" not in output

    def test_reports_one_late_fee_for_day_two_after_the_backdated_e7(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = run_scenario(capsys)
        assert output.count("ACC-001: -25.00 AED (for Day 2)") == 1

    def test_plays_e10_late_on_day_six_because_it_is_listed_after_e9(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = run_scenario(capsys)
        day_five_report = output.split("=== Day 5 ")[1].split("=== Day 6 ")[0]
        assert "ACC-002: 0.000 BHD" in day_five_report
        assert "ACC-002: 0.008 BHD (for Day 6)" in output  # interest still counts Days 5 and 6

    def test_reports_closing_balances_and_day_six_interest(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = run_scenario(capsys)
        assert "ACC-001: 5.00 AED" in output
        assert "ACC-001: 625.00 AED" in output
        assert "ACC-002: 10.000 BHD" in output
        assert "ACC-001: 1.19 AED (for Day 6)" in output
