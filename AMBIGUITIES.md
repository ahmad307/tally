# Ambiguities 

#### 1) An account being debited a value in a different currency
Decided to add a conversion module to calculate the corresponding value in the account's currency then do the debit.

#### 2) Whether to save the balance on the account model
Decided the balance shouldn't be saved but rather computed dynamically from the events log. This is to assure integrity 
by not having 2 sources of truth that might drift due to a bug.
However, we still save the balance per day on the DayClosed event for future reference.

#### 3) What is the max for an authorization hold?
Set to 6 days from the record's date. That is mainly since the whole window is 6 days, otherwise it's typically a business
given number.

#### 4) Can an authorization settlement be partially captured?
Decided authorization settlements will be in full and rejected otherwise. This is mainly for simplification reasons
and partial captures can be added as a future feature.

#### 5) Which time does an event carry?
Decided every recorded event carries the system time it was recorded at (`recorded_at`), and every transaction also
carries the business date its money counts from (`value_date`). The two can differ, e.g. for an entry that arrives
late but is dated in the past.

#### 6) How are rounding ties resolved?
Decided ties round half-up, e.g. 0.005 AED becomes 0.01 AED.

#### 7) Is there an overdraft limit?
Decided there is none, so a balance can go negative by any amount. The daily overdraft fee is what discourages it.
Leaned towards this rather than deciding an arbitrary limit.

#### 8) Are future value dates allowed?
Decided they are. A future-dated transaction only counts toward balances from its value date on.

#### 9) Is the overdraft fee charged once or repeatedly?
Decided it's charged once for every day the account closes negative, not once in total.

#### 10) How much is the overdraft fee for a BHD account?
Decided BHD accounts pay the same AED 25.00, converted to BHD at the rate when the day is closed.

#### 11) Which day is Day 1?
Decided the day the account opens is Day 1.

#### 12) Does the Day 6 interest credit count toward Day 6's closing balance?
Decided it doesn't. The credit is added after Day 6's closing balance is recorded, so it can't cancel that day's
overdraft fee or change the Day 6 report.

#### 13) Are zero-amount authorizations allowed?
Decided they're blocked, and every amount must be greater than zero. A zero hold reserves nothing, so it has no
purpose in this ledger.

#### 14) Are declined authorizations recorded?
Decided they're recorded as events, so the history shows every decision, not only the approvals.

#### 15) Must every hold expire?
Decided all holds expire after 6 days. Otherwise a forgotten hold would reserve money forever.

#### 16) When on its expiry day does a hold expire?
Decided it expires at the close of that day, so it can still be captured during it.
