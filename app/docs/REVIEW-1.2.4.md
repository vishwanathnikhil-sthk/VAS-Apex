# Answer to the outside review of Apex 1.2.3, and what 1.2.4 corrects

28-Dec-2026. An outside review listed 16 points, B-01 to B-16. It was made by reading the source. Here each point was checked against the running program with made-up records. The records of the Company were not available and were not used.

## Result

| Verdict | Points |
|---|---|
| Fault, corrected | B-06, B-07, B-09, and part of B-05, B-10, B-11, B-12, B-13, B-15 |
| Safeguard added, though the fault was not reached | B-08 |
| Not a fault | B-01, B-14, B-16 |
| Known limits, for the Owner to decide | B-02, B-03, B-04, and part of B-12 |

The layout of the records is not changed. The tests are in `tests/test_review_124.py`.

## After the upgrade: what to look at
1. **Approval limits (B-09).** Open Settings, Rules & Limits. A limit of 0 means no limit. If one shows 0 and nobody chose that, enter the right amount.
2. **Site Expenses (B-05).** Look for two entries with the same amount and bill number where the payee is typed a little differently. Reverse the extra one.

## Point by point

### B-01: one paisa lost in the tax of advances. Not a fault
The tax taken back is CGST plus SGST, and the two are always equal, so the total is always even. Halving it loses nothing. The accounts and GSTR-1 read the same entry lines. The new test tries 58 amounts used, odd and even.

### B-02: backups are not encrypted. True, for the Owner to decide
This is open since 1.0.9 and is a choice, not a mistake in the code. An encrypted backup cannot be read by a thief, nor by the Company if the password is lost. It also needs a new library. Until then, keep the second copy on a drive with BitLocker, and limit who can open the OneDrive folder.

### B-03: data folder and the keys of the computers. True, for the Owner to decide
The data is in the folder of the Windows user who runs Apex. The suggested place, ProgramData, can by default be read by every Windows user of the computer, so a move alone would not make it safer. Protecting the keys with Windows (DPAPI) must be built and tested on Windows.

### B-04: two stores. True, and known
A document is saved first and posted to the accounts next. If the power fails in between, the posting is completed at the next start, and Books Check shows what is pending. A test covers this. One database for both is a change for version 2, not for a correction.

### B-05: a bill entered twice. Partly right, corrected
The first claim is not right: a purpose that is too long is refused, not cut, so nothing passes the check that way. The second is right in part: "Raju Transport." and "Raju Transport" were taken as two payees.
**Correction.** `_once` in `apex/expense.py` no longer counts capitals, spaces and punctuation, in the payee and in the bill number.
**Not covered.** "ABC" and "ABC Traders" are still two payees. The program cannot know that they are one.

### B-06: a rate difference made the forecast higher. Right, corrected
A credit note for the rate alone lowers what was billed, not the work that is billed. The forecast showed the difference as work still to bill. The project page had the same fault, which the review did not name.
**Correction.** Both use `billed_work` in `apex/plan.py`, with the rule that the month-end entry follows already. The billed value on the project page is still less the credit note.

### B-07: a reversed deduction moved last month's tax. Right, corrected in another way
With Rs. 50 due from last month, and Rs. 100 deducted and reversed this month, the forecast showed the Rs. 50 next month instead of this month.
**Correction.** `_dues` in `apex/expected.py` leaves out an entry that was reversed, and its reversal. The change that the review suggests was not made: it would count the payment of last month's tax against this month's.

### B-08: a release of more retention than is held. Not reached, safeguard added
The release is checked when it is entered, and the posting reports any error with the document, so nothing was lost or left half done.
**Correction.** `_releases` in `apex/bridge.py` now refuses it with the amounts in the message.

### B-09: a cleared limit became "no limit". Right, corrected
It was so for all the approval limits, not only that of site expenses: the lowest margin, sales orders, vendor POs, payments to vendors.
**Correction.** The page sends what was typed, and `save_app_settings` in `trade/api/settings.py` refuses a blank, text or an amount below 0. The limit stays as it was. 0 is still accepted and means no limit.

### B-10: text shown as part of the page. Mostly not a fault, two places corrected
Names, descriptions, notes and other text fields of made-up records were filled with page code, and 79 pages and 26 documents were opened. No text field was shown as code. A second run filled codes, percentages and numbers, which normally cannot hold text. Two places did not guard against that: the retention and advance on a sales order, and the note on a narrow column. Both are corrected.
The version number, the financial year and the amendment number are set by the program and cannot be typed. The security policy of the pages also stops any script inside such text.

### B-11: letters of other scripts in a username. Right, corrected
A new username can have only the letters A to Z, numbers, dots and underscores. Usernames that exist go on working.

### B-12: rights. Partly right
**Corrected.** The note on the Admin role said that it holds all rights. It now names what it cannot do.
**For the Owner to decide.** An Accountant can cancel issued documents other than invoices. It is so by design.
**Not a fault.** The rights to items and enquiries are used only by pages of the older Apex. No page shown to an Accountant is refused.

### B-13: Billed and To Bill on the Subcontractors page. The label is corrected
"Billed" is after debit notes, and "To bill" does not count them, because a debit note does not mean that work is to be billed again. The amounts are right. The heading now says "Billed, less debit notes".

### B-14: files read twice. Not a fault
The first reading refuses a wrong file before the expense is saved. An upload is limited to 12 MB in all, so the cost is small.

### B-15: Subcontractors with Projects disabled. Partly right, corrected
The pages of a project are refused when Projects is disabled, as intended. The list of all subcontractors stays open, but it still had links to those pages. It now shows the name of the project without the link.

### B-16: numbers and names. Not a fault
VA/CN/26-27/001 has 15 characters, and numbers up to 9999 fit in the 16 that GST allows. Settings refuses a longer format. `settings_tally` is a name inside the program only.

## Not checked
Building and running on Windows, the records of the Company, and the tax rates and rules by a chartered accountant.
