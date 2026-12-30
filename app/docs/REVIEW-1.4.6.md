# The outside review of Apex 1.4.6, and what 1.4.7 corrects

30-Dec-2026. The review has four faults, called here 1 to 4 in its order, and seven suggestions, P1 to P7. All four faults are right, and all are corrected. Each has tests in `tests/test_review_146.py` that fail on 1.4.6 and pass on 1.4.7.

The layout of the records is not changed. Bills that are issued already stay as they are.

## The rule for a discount in rupees

A discount in rupees on a whole order belongs to the whole order. Each bill made from the order gets its part, in proportion to its sub total. The parts of the bills before it are counted first, so the last bill takes the paisa that is left over, and all bills together have the discount once. The same holds for the invoices of a proforma invoice, and for the credit notes of an invoice. A discount in per cent is taken from each bill, as before.

When a person types a discount on the bill itself, that one is used in full.

## 1: a credit note lost the discount of the invoice. Right, corrected
The credit note now has the discount of its invoice, and also the way in which its GST and its rupees are rounded. A credit note of the whole invoice has the same taxable value, tax and total, also in the accounts. One for a part has that part of the discount.
**An RA bill is different.** Its rates have the discount in them already, so nothing is taken off again.
**Also corrected:** a discount in rupees on one line stayed whole when the quantity was lowered on the credit note, or on a draft invoice, and no page showed it. It follows the quantity now.
**Also corrected:** with several credit notes for one invoice, the last one could be refused because the others had been rounded up. It now takes the difference as its round off, when that is below one rupee before rounding.

## 2: each bill of an order had the whole discount. Right, corrected
See the rule above. Cancelled bills do not count. Goods that came back give their part back. An RA bill of the same order counts with the discount that is in its rates. The part is worked out again when the bill is saved and when it is issued, so two drafts made at the same time are right as well.
**Orders that are billed in part already:** the bills made by 1.4.6 may have had too much discount. The next bill of such an order gets only what is left of it, which may be nothing. The totals box shows this before issuing. Look at these orders once.

## 3: the rounded rate of an RA bill could lose the discount. Right, corrected
The rate keeps two decimals when the whole quantity then comes to the value in the order. When it does not, it has as many more as needed, up to eight. The page, the RA bill and its credit note print the rate with these decimals. Each line of each bill is still rounded to the paisa, so many bills for one line can differ from the order by a few paise.
**Orders with an RA bill already** go on with the rate of those bills. Otherwise the value to date would not agree with the bills before. A difference that such an order has already is best settled with a credit note.

## 4: a due date after the year 9999. Right, corrected
It is empty now, as with any date that cannot be used, and also for vendor bills. A bill with such a date could never be issued, because a date after today is refused.

## Found while checking 1.4.7: work left out without a word

This is not in the review. A test that plays random office days with three PCs found it in 1.4.6 as well.
When a person chose to open the records on a PC to which OneDrive had not brought the last file yet, Apex went on from the file before it, but noted that it had the last one. The PC that had sent the last file then did not list what was in it as left out. Nobody was told that those entries were missing. They were then only in the file in `Records`, which goes after some time when newer ones take its place.
Now that PC sees that they are missing, puts them in Set Aside with a list, and says so. The test is `test_a_forced_opening_from_an_older_file_does_not_know_the_later_one` in `tests/test_shared.py`.

## Suggestions

| Point | Answer |
|---|---|
| P1, show the conversion | Done in part: the totals box says of how much, and on what sub total, the discount is a part. What is left to bill was shown already when the lines are chosen |
| P2, the next step and who does it | Not added. My Work, the approvals and the project page show it in part. A line on every document would be a new function |
| P3, fewer pages | Not added. The sidebar starts with the daily pages of the role since 1.2.0, and the home page differs by role |
| P4, several PCs | Not added. The PCs page has the PC with the records, when they were last sent and any problem. A sign in the main window would be a new function |
| P5, long forms | Not added. Rows with a warning are marked, and say why when pointed at. Totals that stay in view would be a new function |
| P6, test with people | Agreed. It cannot be done from here |
| P7, examples checked by an accountant | Agreed, and the most useful next step. The tests for 1 to 3 have the examples of the review. An accountant has not seen them |

## What was not tried

The built programs for Windows and Mac, real OneDrive folders, and the GST and e-invoice portals. The e-invoice file states a rate with three decimals, as before, and the value of each line exactly.
