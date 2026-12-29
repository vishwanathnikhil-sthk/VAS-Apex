# Review of Apex 1.1.0, and what 1.1.1 corrects

28-Dec-2026. The source was read, the program was run with made-up records, and every fault below was reproduced on 1.1.0 before it was corrected. The records of the Company were not available and were not used.

## Result
Nine faults were found and corrected: three high, four medium, two low. None of them needs a change to the layout of the records. Five points are left for the Owner to decide.

The base is sound. Amounts are whole paise or Decimal, an entry is never changed, only reversed, each save is one transaction, and each page and step checks a right. The faults were at the edges: between two steps, at a second print, and in what is accepted as a date, and in what a page keeps when a name is changed.

## Faults corrected

### 1. High: the accounts could keep a cancelled document
**Effect.** An invoice shows as Cancelled, but the customer still owes it in the ledger, the balance sheet and GST And TDS.
**To repeat on 1.1.0.** Issue an invoice. Cancel it, and stop the PC before the reversal is posted. Start Apex again. The balance stays, and nothing is reported.
**Cause.** At each start Apex compares the version and time of each document with those it last posted. A cancellation, an IRN and a status set by a goods receipt change neither, so that a screen that is open can still save.
**Correction.** `touch_doc` in `trade/core/storage.py` counts these changes in the document, and `ver` in `apex/reading.py` includes the count. It also marks a cancelled document, so a cancellation missed by an earlier version is posted at the first start.
**After the upgrade.** Compare Receivables and Payables before and after the first start. A difference is a cancellation that was missed. Its reversal is dated on the day of the upgrade.
**Limit.** An IRN missed in this way before the upgrade is not found by itself. Save the e-invoice details of that invoice again.

### 2. High: an issued RA bill could print with other figures
**Effect.** A second print of RA bill 1, after RA bill 2 is issued, showed the value of the later bill as "previous". The customer could hold two papers with one number and different amounts.
**To repeat on 1.1.0.** Issue three RA bills on one order and print the first again. In the test, the previous value went from Rs. 0 to Rs. 62,650.
**Cause.** `_bill_pdf` in `trade/api/billing.py` calculated the abstract again for every print.
**Correction.** An issued or cancelled bill prints the abstract it was issued with. A draft is still calculated.
**After the upgrade.** The records and the accounts were always correct. If an earlier RA bill was printed or saved again after a later one was issued, export its PDF again and compare it with the copy sent.

### 3. Medium: disabled modules in search and on Home
**Effect.** With Projects or Team Work disabled, Ctrl K still listed their records, and Home still showed Next handovers. The links led to a refusal.
**Correction.** `found` and `with_projects` in `apex/pages_trade.py` ask the same list of modules as the pages.

### 4. Medium: dates that cannot be right
**Effect.** A receipt or payment could be posted with a later date or with none. An entry with no date counts in the balances, but it is in no period report. A vendor's invoice could be booked with a date 40 days ahead or with text in place of a date.
**Correction.** One check, `day_or_fail` in `trade/api/base.py`, is used for receipts, vendor payments when they are marked Paid, vendor bills when they are booked, debit notes when they are issued, GRNs when they are recorded, and deliveries.
**What still works.** A payment can be prepared for a later day. A receipt saved earlier with such a date can still get its notes; its date is checked when the date is changed.
**After the upgrade.** Look in Receipts and Vendor Payments for a blank or later date, and correct it.

### 5. Medium: the account head of a booked vendor bill
**Effect.** The page does not allow the change, but the main PC accepted it from a damaged or altered request. The bill was posted again and stayed Booked with its approval pending.
**Correction.** `save_vendor_bill` in `trade/api/payables.py` keeps the head and the service line, as it does the amounts.

### 6. High: details of another customer, and the wrong kind of GST
**Effect.** A document starts with the state of the Company. Choosing a customer in another state filled in the address but not the state, so CGST and SGST were charged in place of IGST. When a second name was chosen, the address, GSTIN and link of the first stayed. On the receipt and vendor bill pages these are not shown, so the amount could be posted to the first party.
**To repeat on 1.1.0.** Start a quotation, invoice or receipt and choose "Trial Foods", which is in Karnataka. The tax stays CGST + SGST. Then choose "Example Hospitals". The address of Trial Foods stays.
**Correction.** `partyFrom` in `trade/ui/app.js` fills in the details of the chosen record. The receipt, vendor bill and vendor payment pages start again with the new name. `_save_receipt_` refuses the sales order of another customer, and takes a missing state from the customer list. A quotation made from a lead or a tender does the same.
**After the upgrade.** Look through the issued quotations, orders, invoices and receipt vouchers for customers outside your state. If one shows CGST and SGST, ask your chartered accountant how to correct it. Look also for a receipt or vendor bill under the wrong name.

### 7. Medium: a late answer on the screen
**Effect.** Totals are calculated on the main PC. On a slow network the answer for an earlier figure could arrive last and stay on the screen, also after another document was opened. What was saved was always correct.
**Correction.** `recalc` in `trade/ui/app.js` and `raRecalc` in `trade/ui/billing.js` keep only the last answer.

### 8. Low: long lists in Accounts
**Effect.** Bank Reconciliation looked for a match among the oldest 300 entries only. With more than that open, a newer one was not offered, and a second entry could be made for the same money. The Excel of a ledger over 5,000 lines did not say that it was cut, although the page did.
**Correction.** `bank` and `report` in `apex/pages_money.py`.

### 9. Low: tools, tests and upgrade
**Effect.** `tools/package.py`, run from an unzipped source, left out the .bat files without a word, and `test_the_bat_files` failed there. `tools/layout.py` wrote version 13 whatever the version was. If a full disk stopped an upgrade, the message was about the database and not the disk. The TEST program named the wrong file in its properties.
**Correction.** In those files, and in `upgrade` in `apex/db.py`.

## Tests, migrations, screens and build files
| Part | What was done | Result |
|---|---|---|
| Existing tests | All were run. The one that failed on 1.1.0 was corrected | It now finds the .bat files in both places. No check was weakened |
| Migrations | Steps 1 to 13 were read. A database was made with each layout from 1 to 12 and upgraded to 13, and compared with a new one | The same tables, columns and accounts. No fault, so the files are unchanged. A step already run on your PCs must never be edited |
| Screens | Every page and document was opened as Owner, Accountant and Project Manager, and the scripts were checked with a linter | Faults 6 and 7 |
| Build files | The .bat files and the tools were read | Fault 9. The .bat files are unchanged |

## Features reviewed

| Module | What was looked at | Result |
|---|---|---|
| Accounts | Entries, reversal, closed months, month-end, statements, bank matching, advances | Faults 1 and 8 |
| GST and TDS | Registers, HSN, reverse charge, ITC, GST on advances, TDS | No fault found. Rates are to be confirmed by your chartered accountant |
| Sales | Leads, tenders, quotations, sales orders, amendments, challans | Faults 6 and 7. Fault 4 for deliveries |
| Purchase | RFQs, vendor POs, GRNs, serial numbers | Fault 4 for GRNs |
| Payables | Vendor bills, matching, debit notes, payments | Faults 4, 5 and 6 |
| Billing & Collections | Proformas, invoices, RA bills, credit notes, receipts, cancellation | Faults 2, 4, 6 and 7 |
| Projects, Team Work | Plan, critical path, measurement, variation orders, snags, recurring tasks | Fault 3 |
| Users and rights | Six roles, sign-in, sessions, approvals, read-only mode, modules | Fault 3. No page or step without a check was found |
| Backup and restore | Copy, check, second place, restore, undo of a failed restore | No fault found |
| Link between PCs | Keys, join code, limits, removal of a PC | No fault found |
| Screens | Places where typed text is put on a page | A search and the places it pointed to: no unescaped text found |

As a further test, each of the steps of the modules from Compass was called with 13 kinds of damaged request. None gave "An error occurred".

## For the Owner to decide
These are not faults with one right answer, so 1.1.1 did not change the program for them.

1. **Cancelling an RA bill out of order.** RA bill 1 can be cancelled while RA bill 2 is issued. The accounts are correct, but RA bill 2 still shows the earlier quantity as previous. Recommended: allow only the last RA bill to be cancelled. **Agreed, and done in 1.1.2.**
2. **IRN in a closed month.** The e-invoice details of an invoice cannot be entered after its month is closed. Recommended: allow it, because no amount changes. **Agreed, and done in 1.1.2.**
3. **Two debit notes on one bill.** When one is cancelled, the split of the other between the payable and the advance is not worked out again. The total is correct.
4. **Two stores.** Documents are files and the accounts are a database. Fault 1 came from this. One database, planned since the review of 1.0.9, would remove the cause.
5. **Encryption of backups**, also open since the review of 1.0.9.

## Not checked
- The program was not built or opened on Windows. The tests ran on Linux.
- No restore of the Company's own records was tried. Do step 3 of the release list in `HANDOVER.md` first.
- The .bat files were read, not run.
- The scripts for bills, receipts, vendor bills and payments were read. Most of the others, and the layout code of the PDFs were tested by the program's own tests, but not read line by line.
