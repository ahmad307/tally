# Tally

An in-memory, append-only ledger for AED and BHD accounts, with overdraft fees, daily interest and authorization holds.
See [DESIGN.md](DESIGN.md) for the rules it follows.

## Running the simulation

The simulation plays the scripted events E1–E10 against a new ledger over Days 1–6 and prints a report for each day.
It needs only Python 3.14 and no installed packages. From the project root:

```bash
python3 -m tally.simulation
```

The events are defined in `SCENARIO_EVENTS` in [tally/simulation.py](tally/simulation.py). They're replayed strictly in
the order they're listed:

1. Each event is played on its day. An event listed after a later day's event arrives late and is played on the
   current day instead.
2. When the next event belongs to a later day, the current day is closed for every account (this expires holds,
   charges fees, and credits interest on Day 6) and its report is printed.
3. After the last event, the remaining days of the window are closed the same way.

## Reading the output

Each day prints one block:

```text
=== Day 4 (2026-01-04) ===
Closing ledger balance:
  ACC-001: 650.00 AED
  ACC-002: 0.000 BHD
Fee assessments: none
Authorization states:
  Auth-A: active (200.00 AED)
Errors:
  E5: SettlementAmountMismatchError: hold is for 200.00 AED, but settlement is for 185.00 AED
  E6: HoldNotActiveError: Auth-Z has no preceding authorization
```

| Section | Meaning |
|---|---|
| **Closing ledger balance** | Each account's balance at the close of the day, counting every transaction dated that day or earlier. Holds are not subtracted. |
| **Fee assessments** | Overdraft fees charged at the close of the day (AED 25.00, converted for BHD accounts), shown as negative amounts. `(for Day N)` is the day the fee is for: a backdated entry can turn an earlier day negative, and that day's fee is then charged late. `none` if no fee was charged. |
| **Interest credited** | Only appears on Day 6, when each account receives the sum of its daily interest, worked out from each day's final balance. The credit counts from Day 7, so it isn't in Day 6's closing balance. |
| **Authorization states** | Every authorization so far, with its held amount. `active` holds still reserve money; the others are `captured`, `released`, `expired` or `declined`. |
| **Errors** | Events the ledger refused that day, as `event: error type: reason`. A refused event changes nothing. |

## Running the tests

```bash
env/bin/pip install -e ".[dev]"
```

```bash
env/bin/pytest
```

### Failing testcase
One test is expected to fail, so the run ends with `1 xfailed`:
`TestCapture::test_settles_a_hold_for_less_than_the_held_amount_and_frees_the_rest` in
[tests/test_ledger.py](tests/test_ledger.py). It tries to settle a hold for less than it reserved, which the design
refuses (see [REJECTED.md](REJECTED.md)). If partial captures are ever allowed, the test passes and the suite fails
until its `xfail` marker is removed.

## Project structure

```text
tally/
  money.py           Currency and Money: exact amounts, rounding ties up
  accounts.py        Account and its types (customer and the ledger's own accounts)
  exchange_rates.py  ExchangeRate and the rate provider interface
  transactions.py    Transaction and AccountPosting: balanced movements of money
  events.py          Every event the ledger can record, and RecordedEvent
  event_store.py     EventStore: the append-only history
  balances.py        Balances: balances and holds worked out from the history
  ledger.py          Ledger: the operations (deposit, transfer, authorize, close_day, ...)
  simulation.py      LedgerSimulation: plays the E1–E10 scenario and prints daily reports
  errors.py          Every error the ledger raises, all subclasses of LedgerError
tests/               One test file per module, one class per method
```

The main dependencies between modules (each arrow points to a module the other one uses):

```mermaid
flowchart TD
    simulation[simulation.py<br/>LedgerSimulation] --> ledger[ledger.py<br/>Ledger]
    ledger --> balances[balances.py<br/>Balances]
    ledger --> event_store[event_store.py<br/>EventStore]
    balances --> event_store
    event_store --> events[events.py<br/>events]
    events --> transactions[transactions.py<br/>Transaction]
    events --> accounts[accounts.py<br/>Account]
    transactions --> exchange_rates[exchange_rates.py<br/>ExchangeRate]
    transactions --> accounts
    exchange_rates --> money[money.py<br/>Money]
    accounts --> money
```

To keep the diagram readable, it leaves out `errors.py` (used by most modules) and shortcut imports, such as
`ledger.py` using `transactions.py` directly.
