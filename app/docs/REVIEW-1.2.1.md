# Review of Apex 1.2.0, and what 1.2.1 corrects

28-Dec-2026. The source was read, the program was run with made-up records, and every fault below was reproduced on 1.2.0 before it was corrected. The records of the Company were not available and were not used.

## Result
Sixteen numbered faults were found and corrected: four high, eight medium, four low. None needs a change to the layout of the records. All of them are in the parts that are new in 1.2.0 or in how those parts meet the earlier ones. Six points are left for the Owner to decide.

The base is sound. All tests that came with 1.2.0 passed. They did not cover what happens when an order, a bill or a vendor changes after the first entry, and most of the faults were there.

## After the upgrade: what to look at
1. **Subcontractors (fault 2).** If a PO was amended into a work order in 1.2.0 and is not on the Subcontractors page, open it and save it once.
2. **Retention (faults 1 and 4).** Compare each issued work order with the signed copy: the type of work, and a retention of 0% that should be 5% or more. Correct it with an amendment. Then open its RA bills and check the retention held.
3. **Site Expenses (faults 7 and 8).** Look for two entries with the same payee, bill number and amount. Reverse the extra one.
4. **Payable accounts (fault 12).** If a vendor became a subcontractor, or its MSME class was changed, open the vendor's tax details and save them once. This moves the open bills to the right account.

## Faults corrected

### 1. High: retention lost when a work order was changed to a purchase
**Effect.** The retention held on booked RA bills became payable at once.
**To repeat on 1.2.0.** Issue a work order with 5% retention, measure, and book an RA bill. Amend the order and select Purchase of Material. Change the notes of the booked bill and save. Retention Payable To Subcontractors goes from Rs. 200 to 0, and the bill is payable in full.
**Cause.** `save_vendor_doc` accepted the change, and a bill without a work order holds no retention.
**Correction.** `save_vendor_doc` in `trade/api/purchase.py` refuses it once the order was issued. One type of work can still be changed to another, and a new draft can be either.

### 2. High: a PO amended into a work order was missing from Subcontractors
**Effect.** Its value, work and retention were in no total of the Subcontractors page or the project.
**To repeat on 1.2.0.** Issue a PO, amend it, select a type of work, and issue the amendment.
**Cause.** The kind of order was stored only when the order was first seen.
**Correction.** `_purchase` in `apex/bridge.py` stores it each time.

### 3. High: some work could not be measured
**Effect.** For the installation of a product marked Serial numbers: Yes, Record Measurement was refused for want of serial numbers. Without a measurement no RA bill matches.
**Correction.** `_serial_check` in `trade/api/stock.py` leaves out work measurements. Material still needs its serial numbers.

### 4. Medium: retention typed as text became 0%
**Effect.** "five" or "abc" was saved as 0% without a message.
**Correction.** `clean_work` in `trade/core/purchase.py` refuses it.

### 5. Medium: less retention than agreed, without approval
**Effect.** An Accountant could set the retention of an RA bill to 0. The bill was booked with no approval and no note.
**Correction.** `match` in `trade/core/payables.py` compares it with the work order. A lower figure needs approval. A difference of up to one rupee does not.

### 6. Medium: retention of another work order
**Effect.** On a saved draft, selecting a second work order kept the retention amount of the first. In the test, 5% stayed on an order with 10%.
**Correction.** The change of PO in `trade/ui/v216.js` clears it, and the page shows the percentage of the order selected.

### 7. High: an expense saved although an error was shown
**Effect.** With more than 30 files the page said that the files were refused, but the expense was already posted. The person enters it again, and the cost is counted twice.
**Correction.** `papers` in `apex/pages_subcon.py` counts the files before anything is saved.

### 8. Medium: one bill entered twice
**Effect.** The check for the same bill covered only what employees paid. The same bill could be entered again as paid by the Company.
**Correction.** `_once` in `apex/expense.py` is used for both. A reversed payment or refused expense does not count.

### 9. Medium: approving one's own reimbursement
**Effect.** An Admin could not record their own reimbursement, but could approve it when it was above the payment limit and recorded by another person.
**Correction.** `decide_money` in `apex/bill.py` refuses it. The Owner is not limited, as elsewhere.

### 10. Low: links to a refusal
**Effect.** On the expenses of a project, a Project Manager saw links to payments that only Owner, Admin and Accountant may open.
**Correction.** `apex/pages_subcon.py` shows them as text.

### 11. Medium: payables on an earlier date
**Effect.** Retention released on 20 December showed as payable in a report as on 10 December.
**Correction.** `payables` in `trade/core/payables.py` counts releases up to the date of the report.

### 12. Medium: open amounts under the earlier class
**Effect.** When a subcontractor's class was changed to Micro, a later release still went to account 1304 and not 1303. When a vendor received its first work order, its open bills stayed under vendors. The total payable was correct, but the MSME split was not.
**Correction.** `_releases` and `_purchase` in `apex/bridge.py` use the same step as a change in the tax details.

### 13. Low: advances of a project always 0
**Effect.** A payment without a bill names no project, so the figure on the project's Subcontractors page never showed.
**Correction.** `advances` in `apex/subcon.py` shows the unused advances of the subcontractors of that project. An advance to a subcontractor who works on two projects shows on both.

### 14. Medium: opening balances left out of the forecast
**Effect.** What customers and vendors owed at the start was in the ageing but not in the Cash Flow Forecast.
**Correction.** `_open_bills` in `apex/expected.py` puts them in the first week, because they have no due date.

### 15. Low: rounding, and closing a project
**Effect.** When a subcontractor billed Rs. 1,000 for Rs. 1,000.20 of work, the 20 paise showed as work not billed. Closing a project did not name its pending expenses.
**Correction.** `work_orders` in `apex/subcon.py` ignores up to one rupee. `before_close` in `apex/plan.py` names the expenses.

### 16. Low: words and links
**Effect.** A work order was printed with Terms Of Purchase, a measurement had GRN in the footer, and the email subject said Purchase Order. The entry of a release or an expense did not lead to its document.
**Correction.** In `trade/api/purchase.py`, `trade/core/logipdf.py`, `trade/api/logistics.py`, `trade/ui/v4.js` and `apex/pages_money.py`.

## Plan of the change, and files not touched
Each fault was corrected where it starts, with the functions that were already there. Nothing was added to the dependencies.

Checked and not changed: `apex/schema_v*.py` (a step already run must never be edited), `apex/seed.py`, `apex/rules`, `apexwin`, the .bat files, `tools`, `requirements`, the existing tests, the rates of GST and TDS, and the first page of the desk.

## Tests, migrations, screens and build files
| Part | What was done | Result |
|---|---|---|
| Existing tests | All were run on 1.2.0 | 1,192 passed. None was changed |
| Migrations | Databases of the earlier layouts were upgraded to 14 and compared with a new one | The same tables, columns and accounts |
| Screens | Every page was opened as each of the six roles. A work order, measurement, RA bill and change of order were done in a browser. The scripts were checked with a linter | Fault 6. No error on any page |
| Damaged requests | The new steps and forms were called with 16 to 18 kinds of damaged value | None gave an unexpected error |
| Speed | 600 work orders with 1,800 measurements and 1,800 bills were added | Subcontractors 0.11 seconds, forecast 0.03 seconds. No change needed |

## Features reviewed
| Module | What was looked at | Result |
|---|---|---|
| Work Orders | New, amendment, approval, type of work, retention, print, email | Faults 1, 2, 4 and 16 |
| Work Measurement | Quantity, serial numbers, cancel, print | Faults 3 and 16 |
| RA bills of subcontractors | Matching, retention, change of order, numbers, disputes, debit notes | Faults 5 and 6 |
| Release of retention | Part, full, cancel, payment, reports, accounts | Faults 11, 12 and 16 |
| Subcontractors page | Totals, advances, rights | Faults 2, 13 and 15 |
| Site Expenses | Entry, files, approval, reimbursement, rights | Faults 7 to 10 |
| Cash Flow Forecast | Weeks, open bills, orders, taxes, planned items | Fault 14 |
| Project overview | Value, cost, committed cost, estimate, closing | Fault 15 |
| Sidebar | Pages of each role, Show All Pages, search | No fault found |
| Upgrade from 13 to 14 | Step, backup, new tables | No fault found |
| Rest of the program | Its tests, and the pages as each role. It was reviewed for 1.1.1 | No new fault found |

## For the Owner to decide
1. **Cancelling a measurement that is already billed** is accepted, as for a GRN. Recommended: refuse it until the RA bill is cancelled. **Agreed, and done in 1.2.2.**
2. **Approval of site expenses.** A Project Manager can approve a claim of any amount. Recommended: a limit, as for payments. **Agreed, and done in 1.2.3.**
3. **Forecast.** Advances include GST, and the orders they are taken from do not. The forecast is an estimate, so the difference was left.
4. **Two debit notes on one bill**, open since 1.1.1. When one is cancelled, the split of the other between the payable and the advance is not worked out again. The total is correct.
5. **Two stores.** Documents are files and the accounts are a database. Faults 2 and 12 came from this.
6. **Encryption of backups**, open since 1.0.9.

## Not checked
- The program was not built or opened on Windows. The tests ran on Linux.
- No restore or upgrade of the Company's own records was tried. Do step 3 of the release list in `HANDOVER.md` first.
- The .bat files were read, not run.
- Rates and the treatment of retention under GST and TDS are to be confirmed by your chartered accountant.
