# Tally — Design

Tally is a ledger built with python, keeping track of money in AED and BHD accounts, including fees, interest and holds.

The following are the assumptions upon which the system was built.

## Accounts and money
- Accounts hold either AED (2 decimal places) or BHD (3 decimal places).
- Every amount is kept and rounded to its own currency's precision. Ties round up.
- Accounts have no overdraft limit: a balance may go negative by any amount.
- An account's opening day is Day 1.

## Record keeping
- Nothing is ever changed or deleted; mistakes are fixed by adding a reversing transaction.
- Every event records two times: when the system recorded it, and the business date it counts from (value date).
- Balances aren't stored; they're always worked out from the recorded history.
- Every transaction balances: money leaving one account enters another.

## Dates
- A transaction dated on or before a day that has already been closed is rejected.
- Transactions dated in the future are allowed.

## Currency conversion
- Money can move between AED and BHD accounts.
- Rates come from an outside rate provider; there is no conversion fee.
- The rate used is saved with the transaction.

## Overdraft fee
- At the close of each day, any account whose balance is negative is charged AED 25.00, dated that day.
- The balance counts every transaction dated that day or earlier.
- BHD accounts pay the AED 25.00 converted at the rate when the day is closed.
- The fee is charged again every day the account stays negative.

## Interest
- 0.04% per day on a positive closing balance. Negative balances earn nothing.
- Each day's interest is rounded and noted, but not paid yet.
- At the end of Day 6, the noted amounts are paid as one credit that equals their exact sum.
- That credit counts toward the balance from Day 7, not Day 6.

## Authorizations (holds)
- An authorization reserves money without moving it.
- It must be for more than zero.
- It is approved only if the balance, minus money already reserved, stays at zero or above. Transactions dated in the future don't count.
- Declined authorizations are recorded.
- A hold is either captured in full once, released, or expires.
- Every hold expires at the close of the day 6 days after it was placed. It can still be captured on that day.
