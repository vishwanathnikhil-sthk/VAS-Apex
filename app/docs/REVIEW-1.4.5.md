# The outside review of Apex 1.4.5, and what 1.4.6 corrects

30-Dec-2026. The review numbers its points by section. They are called here H1 to H3 (high), M1 to M11 (medium), L1 to L20 (low), S1 to S6 (shared mode and window, in the order of the review) and G1 to G5 (functional). Each was checked against the code. For what was wrong, a test was written that fails on 1.4.5 and passes on 1.4.6, unless the table says that there is none. The tests carry the number of the point: `tests/test_shared.py` has those about the window and OneDrive, and `tests/test_review_145.py` has the others.

## Result

| Verdict | Points |
|---|---|
| Right, corrected | H1, H2, M1, M2, M4, M6, M7, M8, M11, L1, L2, L5, L6, L7, L8, L10, L16, L19, S4, S5, S6 |
| No harm found, made stricter or plainer all the same | L14, S2 |
| Not a fault, or left as it is on purpose | H3, M3, M5, M9, M10, L3, L4, L9, L11, L12, L13, L15, L17, L18, L20, S1, S3 |
| Functional: answered below | G1 to G5 |

The layout of the records is not changed. Nothing in the settings has to be changed by hand.

**A credit note to an unregistered customer (M1)** now lowers the sales to unregistered customers in the GST report, and is no longer in the list of credit notes. Invoices above Rs 1,00,000 to unregistered customers in other states have a list of their own.
**A project does not close (M4)** while a vendor bill on it waits for approval.
**Names in another script (H2).** If two such customers or vendors were already joined into one in the accounts, they are not taken apart by themselves. See H2.

## High

### H1: a credit note on a paid bill raises the value for TDS. Right, corrected
The bill was lowered by the note, and what the note left with the vendor was then counted as an advance, with its GST. It is now treated like an advance of an earlier year: its TDS is settled, and it is used up first. Leaving the entry out, as the review suggests, is not enough. When the next bill uses that amount, or the vendor pays it back, a true advance would be lowered in its place.

### H2: names in another script are taken for one. Right, corrected
The key now keeps the letters, vowel signs and digits of every script. For a name in plain English letters the key is what it was. A name that has an accent or another script gets a new key, and its record is found by its name and takes the new key the next time it is used. The comparison of names for advances (`party_name_key`) dropped the vowel signs of Indian scripts, so two names could look the same there too. It uses the same rule now, and so does the key of a product with no model.
**What stays:** two customers that an earlier version joined stay joined for the documents they have. Nothing records which was meant. If this has happened, correct the documents one by one.

### H3: a cancelled bill leaves its released retention. Not a fault
Purchase refuses it: "Retention of this bill has been released. Cancel the release first." The check is in `trade/api/payables.py`, with the ones for payments and debit notes, and not in the bridge. Only the last release can be cancelled, one after the other, and then the bill. A test shows it, and that nothing is left in the accounts.

## Medium

| Point | Verdict | Reason, or what was done |
|---|---|---|
| M1 | Corrected | Table 7 of GSTR-1 is net of credit notes. A note against an inter-state invoice above Rs 1,00,000 to an unregistered customer stays listed by itself (table 9B), and so do those invoices (table 5). The totals for GSTR-3B were right and are the same |
| M2 | Corrected | On both, saving and issuing. The refund could never be paid twice, because its approval looks again, but the approval failed at the end |
| M3 | Not a fault | The column is declared `COLLATE NOCASE`, so the comparison and the unique index both ignore capitals. Shown by a test |
| M4 | Corrected | Variation orders are checked before the handover, and retention not yet received was checked already |
| M5 | Left as it is | Goods are often found faulty after the bill has come, and they must go back. Blocking that would leave the stock wrong. The order goes back to Part Received because the vendor owes the goods again. The next bill is stopped if it exceeds what was received, and a credit note is entered on the bill |
| M6 | Corrected | The usual rate is used, with a warning on that row. Words such as Nil and Exempt give 0%, also with a warning |
| M7 | Corrected | The page keeps a row in one group only, so this could come only from outside the page. The first group now has the row |
| M8 | Corrected | A comment is listed only for a person who may open its page |
| M9 | Not a fault | `amend_order` only works out the amendment and returns it. It is saved after the check. Shown by a test |
| M10 | Left as it is | A proof can only name a turn that a PC with the folder really had, and an older turn never replaces a newer one. The order is on purpose: if the PC proves its turn and then cannot be reached, this PC must still know of the turn, or it could take older records from OneDrive for the latest. Moving the line would open that gap |
| M11 | Corrected | Both parts. With an older WebView2, find on page, print and reload were off |

## Low

| Point | Verdict | Reason, or what was done |
|---|---|---|
| L1 | Corrected | Reverse charge is decided on the GST as entered |
| L2 | Corrected | The document was saved and gone before it was copied. It gave a line under System, not a failure of the page |
| L3 | Left as it is | Within Apex a lock guards the list, and the time is in nanoseconds. Another program would have to write in the same tick |
| L4 | Left as it is | It concerns only a file that exists as a conflict copy and nowhere else. The name shown is then the present one, and the document is the right one |
| L5 | Corrected | Such an item now asks for its result |
| L6 | Corrected | TDS taken back on a bill of an earlier year is not counted in this one |
| L7 | Corrected | The totals are saved when the tax differs |
| L8 | Corrected | The project is looked at again inside the transaction |
| L9 | Left as it is | Reopening says only that the customer is talking again. An expired quotation is refused when it is won, and a new version is asked for |
| L10 | Corrected | |
| L11 | Not a fault | A discount above 100% cannot be entered or saved |
| L12 | Not a fault | It is asked only for a draft or an order that waits for approval, never for a closed one |
| L13 | Not a fault | The page checks that the person may open the task before the comment is written |
| L14 | Made plainer | No role gets that far: the page is refused before. It uses the common way now |
| L15 | Not a fault | Setting a password ends every session of that user, so no open page can be in this state |
| L16 | Corrected | The oldest entry goes, not all of them |
| L17 | Not a fault | Answered as R-27 in the review of 1.4.4 |
| L18 | Left as it is | A folder above the one of Apex, such as Documents, is a place that a person may choose, and the backups in it do not come into the copy. Only the root of a disk is refused |
| L19 | Corrected | It leads to the bill |
| L20 | Left as they are | `secret` is always there with records in OneDrive, as it is written before the pages open. The lock during the query is on purpose, so that a PC is not let in while it is being removed. A person who can see a task may add a paper after it is done. The width does count the header. The last one pairs lists of one length |

## Shared mode and window

| Point | Verdict | Reason, or what was done |
|---|---|---|
| S1 | Left as it is | A photo or paper that a person adds comes with a record, so there is a difference. What is left is a PDF that Apex made again, and it is moved to `backups` on that PC, not deleted |
| S2 | Made stricter | A turn file that has a part missing is treated as damaged |
| S3 | Left as it is | The order is on purpose. After a power cut between the two, this PC still knows what it had, and says it in the folder the next time |
| S4 | Corrected | When the records became free while the page was waiting, the window lost its own title bar buttons and did not count as the PC with the records |
| S5 | Corrected | The folder is checked first |
| S6 | Corrected | It waits up to 40 seconds. No test, as it is only the time |

## Functional points

**G1, two sets of documents.** The rules that matter are enforced where a document is saved, and the bridge refuses what the accounts cannot take. Of the examples, H3 was not a fault, and the names now follow one rule (H2). Moving all rules into one place would be a large change without a known fault behind it, so it was not made.
**G2, tax and accounting.** M1 is corrected. Still open, and not for a program to decide: the first e-invoice under reverse charge on the portal's trial site, and the chartered accountant's word on income by measured work and on GST on advances. Reading a GSTR-2B file and keeping the TDS on goods setting by year are possible next steps. They are new functions and were not added without being asked for.
**G3, steps of work.** See M4, M5, L9 and M8. That Sales can see each other's quotations is the rule in `RIGHTS`, and is for the Owner to decide.
**G4, OneDrive and work on site.** The PCs page shows when the records were last sent, and any problem. A sign in the main window, and work on site by phone or without the network, would be new functions. By the Owner's decision of 25-Dec-2026 Apex is not opened on a phone or over the internet. `PROFILE.md` now describes records in OneDrive. `SCORECARD.md` was not given a new version in its title, because its ratings were made for 0.3.0. It now says that they are out of date.
**G5, before live use.** Agreed, all of them. None can be done from here.

## What was not tried

The GST and e-invoice portals, real OneDrive folders, PCs on an office network, the built programs for Windows and Mac, and an older WebView2 (its test uses a stand-in). The tests use folders that are copied from one to the other, and the link on one computer.
