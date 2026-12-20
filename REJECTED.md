# Rejected criteria

The criteria Tally does not match, and why. See [DESIGN.md](DESIGN.md) for the rules the system follows.

## Abandoned approach: rejecting backdated entries

At first, Tally rejected any transaction dated on or before a day that had already been closed. A closed day was
treated as final, so a late-arriving debit dated in the past was refused, any overdraft fee it would have caused was
never charged, and a later reversal of it had nothing to undo.

This was dropped because the scenario events have to be replayed one by one, in order, as they arrive. Events can
arrive after the day they belong to, and the spec counts every entry with a value date on or before a day toward
that day's closing balance. So closed days stay open to backdated entries: a late debit is accepted, the earlier day
it belongs to can turn negative, and the fee that day owes is charged late, dated that day.

## "The Day 4 settlement of Auth-A must be accepted."

Auth-A holds AED 200.00, but E5 settles it for AED 185.00. Tally only settles a hold for exactly the amount it
reserved, so E5 is refused and Auth-A stays active until it expires.

This was a deliberate choice: one full capture per hold, with no partial or multiple captures. Accepting E5 would
mean allowing a hold to be settled for less than it reserved, with the rest freed.

## "After E9, all balances and fees return to their pre-E7 values."

E9 reverses E7, so the AED 620.00 debit is undone. The overdraft fee that E7 caused for Day 2 stays, so Day 2 ends at
AED 225.00 instead of 250.00.

In Tally a fee is never undone: it was correctly charged at the time, based on the balance known then. Keeping it is
also what makes "E7 causes exactly one overdraft fee, on Day 2" hold.

## "The three BHD instalments in E10 must each be BHD 3.334."

Three instalments of 3.334 add up to BHD 10.002, not 10.000, so the account would receive 2 fils more than E10 sends.
BHD 10.000 can't be split into three equal amounts at 3 decimal places. Tally posts 3.333 + 3.333 + 3.334, which adds
up exactly, with the leftover fil on the last instalment.

## "If the rounded daily interest accruals do not sum to the capitalized total, the remainder is discarded."

This never happens in Tally, so there is never a remainder to discard. Each day's interest is rounded when it's
noted, and the Day 6 credit is the exact sum of those rounded amounts. This follows the rule that the rounded daily
accruals must sum exactly to the capitalized total.
