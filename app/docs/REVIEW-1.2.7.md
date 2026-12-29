# Answer to the outside review of Apex 1.2.6, and what 1.2.7 corrects

28-Dec-2026. An outside review of 1.2.6 listed five new points, N-01 to N-05, and went through the 16 points of the review before it (`docs/REVIEW-1.2.4.md`). Each new point was checked against the running program with made-up records. The records of the Company were not available and were not used.

## Result

| Verdict | Points |
|---|---|
| Fault, corrected | N-02, N-03 |
| Not a fault | N-01, N-05 |
| Not a fault, and the change suggested would give wrong figures | N-04 |
| Found while checking, corrected | Analytics showed a lowest margin of 0 as 15% |

The layout of the records is not changed. The tests are in `tests/test_review_127.py`.

## Point by point

### N-01: documents kept in memory without a lock. Not a fault
Six windows read for 15 seconds while a seventh saved and deleted: 4,367 reads, 390 rounds of saving and deleting, no fault. Each step on the shared list is complete in itself, and at worst a file is read once more. The second list that the review calls unbounded is trimmed whenever a folder is read. It held the 60 files that were there.

### N-02: the lowest margin was not checked. Right, corrected
150% was accepted. The second setting, `min_margin_pct`, also took -5 and 500 when sent without the page. An empty value did no harm, as the old one stayed; it is now refused like the others.
**Correction.** `save_app_settings` in `trade/api/settings.py` takes both from 0 to 100. The review suggests 90, but the box on the page allows 100, and a value saved within that must go on working.

### N-03: "Note is too long" for a site expense. Right, corrected
The payment keeps the purpose, the payee and the bill number in one note of 300 characters.
**Correction.** `pay_now` in `apex/expense.py` checks this first, names Purpose, and says how many characters fit.

### N-04: no date limit on a reversal in the forecast. Not changed
With Rs. 50 due from last month, and Rs. 100 deducted this month and reversed with a date in the next, the forecast shows the Rs. 50 this month, which is right. The total it starts from has no date limit either. With a limit on one of the two, the Rs. 50 moves to next month, which is the fault B-07 again. A test keeps the right result.

### N-05: a bill entered twice, if the note of the payment was changed. Cannot happen
No page or step changes the note of such a payment after it is saved. It is reversed and entered again.

## Points that stay open
- **B-02, encrypted backups.** The Owner decided on 28-Dec-2026 not to do this. The advice stays: limit who can open the OneDrive folder and the backup drive.
- **B-03 and B-04.** For version 2.
