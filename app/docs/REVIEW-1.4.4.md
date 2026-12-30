# The outside review of Apex 1.4.4, and what 1.4.5 corrects

30-Dec-2026. The review has 31 points, R-01 to R-31. Each was checked against the code. For what was right, a test was written that fails on 1.4.4 and passes on 1.4.5. The tests carry the number of the point: `tests/test_shared.py` has those about records in OneDrive (R-02, 04, 25 and 27), and `tests/test_review_144.py` has the others.

## Result

| Verdict | Points |
|---|---|
| Right, corrected | R-01, R-07, R-10, R-11, R-14, R-17 to R-20, R-23, R-24, R-29 |
| Right in part, corrected in that part | R-04 |
| No harm found, made stricter all the same | R-02, R-13, R-21, R-25, R-28 |
| Not a fault, or left as it is on purpose | R-03, R-05, R-06, R-08, R-09, R-12, R-15, R-16, R-22, R-26, R-27, R-30, R-31 |

The layout of the records is not changed. Nothing in the settings has to be changed by hand.

**An import can now leave rows out (R-11).** A row that could not be typed in is not imported either. The rows left out are listed with the reason, and the others are imported.

**Check one e-invoice under reverse charge (R-01).** The file was corrected, but not in the way the review suggests. Upload the first such file on the portal's trial site before relying on it. See R-01.

## High

### R-01: the e-invoice file of a supply under reverse charge. Right, corrected in another way
Both faults were there. The items had tax and the totals had none, and the tax of a customer in another state was split into CGST and SGST. The place of supply now decides between IGST and CGST with SGST.
**The items keep their tax.** The review suggests 0 for each item. But the portal works the tax out from the taxable value and the rate, and refuses an item where they differ, so an item at 18% with no tax would probably be refused. The file now states the tax for each item and as a total of each tax, and leaves it out of the value of the item and of the invoice, as the customer does not pay it to the company. India Compliance, a widely used open program for ERPNext, writes the file in the same way.
**What stays open:** the portal's own pages could not be opened from where this was made, so this was not checked against them.

### R-02: names in a turn file are not checked. No harm found, made stricter
Whoever can write in `Turns` can write in the whole folder, and a file is used only when its checksum agrees and it is a sound database of Apex. So nothing could be reached that way. All the same, a turn file whose PC key or file names are not of the form that Apex gives is now treated as damaged.

### R-03: the size of a pack is read from its header only. Not a fault
This was RV-07 in the review of 1.4.2. Python's `zipfile` reads no more than the size in the header, for `z.read()` and for `z.open()` alike, and then the checksum fails. `test_rv07_a_pack_that_says_it_is_small_is_not_unpacked_further` shows it.

### R-04: papers that could not be sent. Right in part, corrected in that part
**Corrected:** when Apex closed while a photo or PDF could not be sent, nobody was told. The person is now told to close the program that has it open, and to open Apex on that PC again.
**Not changed:** the paper stays in the list. The other PC then knows that one is missing and fetches it when it arrives. Without it in the list, nobody would know. The turn is still given back, as the records themselves are complete in the folder, and one open PDF must not stop the whole office.

## Medium

| Point | Verdict | Reason, or what was done |
|---|---|---|
| R-05 | Left as it is | A paper that a person adds always comes with a record, and that starts a sending. Tried with the exports: what moves no record is a PDF of a sales order that is made again without a change. It goes with the next change or at the end of the turn, and no other PC can open the records before that. Looking at 10,000 papers took 0.9 s a round here, against 0.24 s for 5,000 documents |
| R-06 | Left as it is | The place in table 11B is on purpose (F-07 in the review of 1.4.3). CGST and SGST of an advance are always equal, so their sum has no odd paisa and both ways of halving give the same. Shown by a test |
| R-07 | Corrected | The check for a bill that is entered already is now made inside the transaction that saves the payment, as for claims |
| R-08 | Not a fault | For these receipts the accounts keep one advance for each project, not one for each receipt. When two receipts of 100 came in and 100 is used, either can be reversed once, and the second is refused. The advance never falls below zero. Which receipt was used is recorded only for receipts from the Sales pages, and those are not reversed here. Shown by a test. For a vendor's credit note the same holds |
| R-09 | Left as it is | Each role in Apex that sees a customer also prepares the customer list, so there is nobody to keep out. With "prepare sales orders" as the right, an Accountant could no longer write down what a customer said about a payment. Only the writer or an Admin deletes a note, as before |
| R-10 | Corrected | The name of the file ends with a checksum of the whole name. It was worse than the review says: all customers whose names are in another script shared one file. Notes of before go on with the customer that the file names. If two customers had shared a file, the notes stay with the one who was written to last, as nothing in the file tells them apart |
| R-11 | Corrected | An imported row meets the checks of a typed one: a list rate above 0 and with a date, and no earlier name of another customer. What a colleague saves during the import stays, and that row is listed. As with typing, a GSTIN that is not right is taken into the list, and is refused on a document |
| R-12 | Not a fault | For a supply under reverse charge every tax in the table is set to 0, and only the rate and the value are used, which are the same either way. For the others, IGST on the invoice is the fact that was issued. Shown by a test |

## Low

| Point | Verdict | Reason, or what was done |
|---|---|---|
| R-13 | Made stricter | Each limit that Apex knows is always in the settings, so none could be passed by. A limit that it does not know is now refused too |
| R-14 | Corrected | A journal cannot be reversed on a day to come. The reversal on the first of the next month, which is chosen when the journal is entered, stays |
| R-15 | Not a fault | See R-06 |
| R-16 | Not a fault | Each of these folders holds one kind only, and Apex writes no other kind to it. The one folder with three kinds (invoices, RA bills, credit notes) has the check since 1.4.4 |
| R-17 | Corrected | The entry goes only when the person it is for has fetched it |
| R-18 | Corrected | A longer file is refused with that reason. Until now it was cut, and was then "not the portal's file" |
| R-19 | Corrected | What a sent challan does not have cannot be added |
| R-20 | Corrected | The second one has (1) after its name |
| R-21 | Made stricter | The list has only what the person can open. The figures were never open to others |
| R-22 | Left as it is | The pages send a list of values, never names, so there is nothing to bind |
| R-23 | Corrected in another way | Lines of a quotation have no `line_id`, so it cannot be used. The costs of the same product are now matched in the order of the lines. When one of two such lines is removed by a person who does not see costs, the first cost is the one that stays |
| R-24 | Corrected | Such a file is listed as one that cannot be read |
| R-25 | Made stricter | As suggested |
| R-26 | Left as it is | When some papers are held by another program, the records are restored all the same, and are the present ones. They must be sent, or the other PCs would go on with the old ones. The person is told to restore once more for the papers |
| R-27 | Not a fault | A link is moved as a link, so the file it names stays where it is. Links are neither sent nor put in a backup. Not moving them would lose them. Shown by a test |
| R-28 | Made stricter | The priority is written as text |
| R-29 | Corrected | When Apex has stopped, the browser shows a page of its own in the frame, and the window failed on it |
| R-30 | Left as it is | One looks at most once a frame, the other only at what was added. Nothing slow was measured, so there is no evidence for a change |
| R-31 | Left as it is | `extra` has only fixed text and today's date. A test now keeps that |

## An older test that was changed

`test_n04_a_reversal_dated_later_leaves_last_months_tax_due_now` reversed a journal by hand on a day to come, which is now refused (R-14). It makes the same entry in the way the automatic reversal does. What it checks is the same.

## What was not tried

The e-invoice portal (R-01), real OneDrive folders, PCs on an office network, the built programs for Windows and Mac, and a download in the Mac window. The tests use folders that are copied from one to the other, and the link on one computer.
