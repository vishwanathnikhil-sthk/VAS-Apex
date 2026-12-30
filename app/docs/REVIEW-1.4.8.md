# The outside review of Apex 1.4.8, and what 1.4.9 corrects

30-Dec-2026. The review has 27 faults, some smaller points and suggestions P1 to P5. The faults are numbered here in its order. Twelve are right and corrected. The other fifteen are not faults, or are left as they are, each with the reason. The tests are in `tests/test_review_148.py`, `tests/test_form_checks.py` and `tests/test_window.py`.

A second paper, "Recommendations, Apex 1.4.6", came with it. It is answered at the end.

The layout of the records is not changed.

## Corrected

| Point | What was wrong | Now | Files |
|---|---|---|---|
| 1 | The abstract of an RA bill charged GST also under reverse charge. No page can set that for an RA bill, so no bill had it | The abstract, the HSN summary and the PDF work it out alike | trade/core/billing.py |
| 2 | An order could be cancelled when a bill had a credit note for a part only | The credit notes of a bill must cover it in full | trade/api/orders.py |
| 3 | A credit period of very many days on an order went to its project as it was, and could then give a date that does not exist | At most ten years, as for the due date of an invoice. A date past the last one is the last one | apex/reading.py, apex/bridge.py |
| 5 | The Checks box said "Needed before saving" for a PO at a loss, which can be saved | It is under "Please check". A press on it goes to the rate or the quantity. The approval of a low margin is as before | trade/core/purchase.py |
| 6 | Two quick presses on Save could make a new document twice | The second press gets the answer of the first. This holds for every form that saves | trade/ui/app.js |
| 9 | When OneDrive made two copies of the note of one PC with the same second, the open one could count, though the PC had closed | The closed one counts | apexwin/shared.py |
| 15 | The box said that a date can be empty, and that a quotation can be saved without a customer name. The page stops both | The box says so too | trade/core/formchecks.py, trade/ui/purchase.js |
| 16 | On an invoice and a credit note, a press on a message did not go to the field, and nothing was outlined | Address, state, GSTIN, date, HSN / SAC and quantity are found and outlined | trade/core/formchecks.py, trade/api/purchase.py |
| 17 | A slow answer could come after a newer one, and the box of one document stood for a moment on the next | Only the latest answer is shown. The box is empty until the next document is checked. The check reads each kind of record once | trade/ui/purchase.js, trade/host.py |
| 18 | A challan, goods receipt, inspection request, debit note or letter with changes was left without a question when an order or another document was opened from it | Every such page asks | trade/ui/billing.js, app.js, docs.js, purchase.js, apex.js |
| 19 | Saving one document removed the draft kept of another new one of the same kind | Only its own draft goes | trade/ui/a11y.js |
| 22 | A retention, advance or TDS below 0% raised what the customer had to pay | An order or RA bill is saved only with 0 to 100% | trade/core/billing.py, trade/api/billing.py, orders.py |
| Small | On a PC with Python 3.14 only, and without its launcher, the build did not find it. A name with & was shown wrongly in one dialog. The calendar of a date box could not be opened from the keyboard | Python 3.14 is found. The name is right. Alt and the down arrow open the calendar | BUILD.bat, RUN-PRACTICE.bat, trade/ui/v217.js, ux211.js |

## Not changed, with the reason

| Point | Reason |
|---|---|
| 4, line discount in rupees | It has no box on any page, so nobody can type over it. It follows the quantity |
| 7, letter text | The text is read in a document that runs nothing. Then only its words and a short list of formats are written again, so nothing else gets through |
| 8, a second Set Aside | The next look finds the same work and says it again. Marking it earlier could lose the list of what was not sent, which is worse |
| 10, papers compared by size and time | On purpose. Reading every paper in each round is slow with many files. A file that is sent has its checksum checked |
| 11, a restore with papers missing | The records are restored in that case, and the message says how many papers are not. Sending them is right |
| 12, size of a zip | Python reads no more of a part than the size in its header, and that size is checked before |
| 13, TEST records in Documents | They are for trying things out. Moving them would hide the test records that people have |
| 14, network rule without the program | The rule is for two ports, for PCs on the same network, on private and company networks. With the path of the program in it, the link would stop with each new version in a new folder |
| 20, a paisa of GST on an advance | CGST and SGST are always equal, so the sum is even |
| 21, more recovered than is held | The RA bill takes no more than is outstanding, before it reaches the accounts |
| 23, open bills by name | The list is by the name on the page. When the receipt is saved, only bills from that list are taken |
| 24, an amended order with RA bills and invoices | True, and small: the part of a discount in rupees that the earlier RA bills had is worked out with the present order. It touches only an order that has such a discount, both kinds of bill, and an amendment of its lines. The totals box shows the part before issue |
| 25, e-invoice | A credit note for a rate has quantity 1 and its value, which the format permits. SEZ and export are a new function, see P5 |
| 26, a credit note is cancelled after its advance was refunded | The accounts stay right: the customer owes the amount again. A test shows it |
| 27, round off of a credit note | On purpose, for the last credit note of a bill. It is below one rupee, and is shown |

**Smaller points not changed.** Retention is not in the list of overdue customers, because it is not due yet; the ageing for the year end has it. TDS uses the vendor's present rate for the year: a rate for each period is in P5. The same bank reference with the same amount on the same account is refused also for another party, because it is nearly always the same payment. The sign that the program runs does not keep a person signed in: that is so already. Dates after today are refused in the accounts, so the year 9999 is not reached there. The old zip is deleted before the new one is made, but the new program is there by then. The scorecard says at its top that it is of 0.3.0.

## Suggestions

| Point | Answer |
|---|---|
| P1, keyboard and screen readers | The calendar key is there, and an outlined field is marked for a screen reader. The box is not read aloud at each change, because it changes while a person types |
| P2, page heights | Not changed. The tests open every page at 1280 x 720 up to 2560 x 1440 and at 200%, and nothing is cut off |
| P3, refused network rule | Not changed. The PCs page says whether other PCs can reach this one |
| P4, fewer layers in the pages | Agreed, not in a release of corrections. It changes much and gives no new function |
| P5, Bill of Supply, export and SEZ, debit note to a customer, e-way bill file, comparison with GSTR-2B, TDS returns with a rate for each period | New functions. The Owner decides which are needed |

## The paper on Apex 1.4.6

| Point | Answer |
|---|---|
| Priority 1, credit notes, discounts on part bills, rates of RA bills, due dates | Corrected in 1.4.7, each with tests (`tests/test_review_146.py`). They pass here too |
| Priority 2, the pages | Answered in docs/REVIEW-1.4.6.md, P1 to P5. Since then the Checks box is on every document (1.4.8), and says where each gap is (1.4.9) |
| Priority 3, forecasting, scorecards of vendors, baselines, drill-down | New functions. Several need fields that are not entered today, such as the reason lost. These are proposed in the workbook of input fields. Accountant-approved examples: agreed, and still the most useful next step |
| Priority 4, sums in one place | They are: `trade/core/calc.py` and `trade/core/billing.py` for documents, `apex/books.py` for the accounts |
| Priority 4, tests from end to end | They are there for part bills, credit notes, cancellations and amendments. Point 2 above was a gap, and is closed |
| Priority 4, speed with many records | `tests/test_speed.py` does it |
| Priority 4, Windows, Mac, printing, screen readers | Not possible from here. It needs the real PCs and people |

## What was not tried

The built programs for Windows and Mac, real OneDrive folders, a screen reader, and the GST and e-invoice portals. The change in BUILD.bat was read, not run.
