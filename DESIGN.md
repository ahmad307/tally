# Tally — Design

Tally is a ledger built with python, keeping track of money in AED and BHD accounts, including fees, interest and holds.

The following are the assumptions upon which the system was built.

## Accounts and money
- Accounts hold either AED (2 decimal places) or BHD (3 decimal places).
- Every amount is kept and rounded to its own currency's precision. Ties round up.
- Every amount sent to the ledger must be more than zero.
- Accounts have no overdraft limit: a balance may go negative by any amount.
- An account's opening day is Day 1.

## Record keeping
- Nothing is ever changed or deleted; mistakes are fixed by adding a reversing transaction.
- A transaction can be reversed only once.
- Every event records two times: when the system recorded it, and the business date it counts from (value date).
- Balances aren't stored; they're always worked out from the recorded history.
- Every transaction balances: money leaving one account enters another.

## Dates
- Transactions may be backdated: a value date on a day that has already been closed is accepted.
- Transactions dated in the future are allowed.
- Each account's days are closed one at a time, in order, starting with its opening day.

## Currency conversion
- Money can move between AED and BHD accounts.
- A conversion is accepted only if the amounts on both sides match the saved rate.
- Rates come from an outside rate provider; there is no conversion fee.
- The rate used is saved with the transaction.

## Overdraft fee
- At the close of each day, every day so far is checked. Any day whose balance is negative and that hasn't been
  charged yet is charged AED 25.00, dated that day. So a backdated entry can lead to a late fee for an earlier day.
- The balance counts every transaction dated that day or earlier, including earlier fees.
- A fee, once charged, stays even if the entry that caused it is later reversed.
- BHD accounts pay the AED 25.00 converted at the rate when the day is closed.
- The fee is charged again every day the account stays negative.

## Interest
- 0.04% per day on a positive closing balance. Negative balances earn nothing.
- At the end of Day 6, each day's interest is worked out from that day's balance (counting backdated entries),
  rounded and noted. The noted amounts are then paid as one credit that equals their exact sum.
- That credit counts toward the balance from Day 7, not Day 6.

## Authorizations (holds)
- An authorization reserves money without moving it.
- It is approved only if the balance, minus money already reserved, stays at zero or above. Transactions dated in the future don't count.
- Declined authorizations are recorded.
- A hold is either captured in full once, released, or expires.
- A settlement must be for exactly the held amount; any other amount is refused and the hold stays active.
- A settlement for an authorization that doesn't exist is refused, and no money moves.
- Captured money leaves the ledger through its settlement account.
- Every hold expires at the close of the day 6 days after it was placed. It can still be captured on that day.

## Replaying events (simulation)
- Events are replayed strictly in the order they're listed, over a window of Days 1–6.
- An event listed after a later day's event arrives late: it's played on the current day, keeping its own value date.
- When the next event belongs to a later day, the current day is closed for every account and reported.
- Refused events are reported as errors and change nothing.
