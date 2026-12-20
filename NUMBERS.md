# Numbers

Every constant in Tally: where it lives and why it has this value.

## Currency precision

### AED: 2 decimal places
- **Where:** `Currency.AED` in [tally/money.py](tally/money.py).
- **Why:** 1 AED is 100 fils, so 2 decimal places is the smallest unit that exists.

### BHD: 3 decimal places
- **Where:** `Currency.BHD` in [tally/money.py](tally/money.py).
- **Why:** 1 BHD is 1000 fils, so 3 decimal places is the smallest unit that exists.

## Fees and interest

### Overdraft fee: AED 25.00
- **Where:** `OVERDRAFT_FEE` in [tally/ledger.py](tally/ledger.py).
- **Why:** given requirement.
- **Notes:** BHD accounts pay the same AED 25.00, converted at the rate when the day is closed (BHD 2.560 at the
  simulation's fixed rate).

### Daily interest rate: 0.04% (0.0004)
- **Where:** `DAILY_INTEREST_RATE` in [tally/ledger.py](tally/ledger.py).
- **Why:** given requirement.

### Interest credit day: Day 6
- **Where:** `INTEREST_CREDIT_DAY` in [tally/ledger.py](tally/ledger.py).
- **Why:** given requirement.
- **Notes:** the credit counts toward the balance from Day 7, so it isn't in Day 6's closing balance.

## Holds

### Hold duration: 6 days
- **Where:** `HOLD_DURATION_DAYS` in [tally/ledger.py](tally/ledger.py).
- **Why:** it gives a hold the same length as the window.
- **Notes:** a hold expires at the close of the day 6 days after it was placed, and can still be captured on that day.
  A hold placed on Day 1 lasts until the close of Day 7.

## Days and dates

### Window: 6 days (Day 1 to Day 6)
- **Where:** `days_in_window` in [tally/simulation.py](tally/simulation.py).
- **Why:** given requirement.

### The opening day is Day 1
- **Where:** `Account.day_number_on` in [tally/accounts.py](tally/accounts.py).
- **Why:** it matches the spec's numbering, where accounts start at zero and E1 happens on Day 1.

### First day: 1 January 2026
- **Where:** `first_day` in [tally/simulation.py](tally/simulation.py).
- **Why:** the spec only numbers days, so any date works. This one is easy to read, and the window doesn't cross a
  month end.
- **Notes:** any other date gives the same results; only the dates printed in the report change.

## Currency conversion

### Exchange rate: 1 BHD = 9.7673 AED
- **Where:** `FixedExchangeRateProvider` in [tally/simulation.py](tally/simulation.py) and `BHD_TO_AED_RATE` in
  [tests/helpers.py](tests/helpers.py).
- **Why:** both currencies are fixed to the US dollar (1 USD = 3.6725 AED, 1 USD = 0.376 BHD), so
  3.6725 / 0.376 = 9.7673 is close to the real rate.

## Record keeping

### Sequence numbers start at 1
- **Where:** `EventStore.append` in [tally/event_store.py](tally/event_store.py).
- **Why:** the first recorded event is event number 1, which reads naturally.

### A transaction needs at least 2 postings
- **Where:** `Transaction` in [tally/transactions.py](tally/transactions.py).
- **Why:** money leaving one account has to enter another, so at least two accounts are always involved.
- **Notes:** a currency conversion uses 4 postings, two in each currency.
