# The outside review of Apex 1.4.3, and what 1.4.4 corrects

30-Dec-2026. The review has 26 points, F-01 to F-26. Each was checked against the code. For what was right, a test was written that fails on 1.4.3 and passes on 1.4.4. The tests carry the number of the point: `tests/test_shared.py` has those about records in OneDrive (F-03, 04, 11, 15 and 23), and `tests/test_review_143.py` has the others.

## Result

| Verdict | Points |
|---|---|
| Right, corrected | F-01 to F-08, F-10 to F-17, F-19 to F-23, F-25, F-26 |
| Not a fault, now shown by a test | F-09, F-18, F-24 |

The layout of the records is not changed. Nothing in the settings has to be changed by hand.

**One right is narrower (F-02).** Only the Owner or an Admin can now set whether TDS on purchase of goods applies. In 1.4.3 a Project Manager and an Accountant could too.

**Install 1.4.4 on every PC (F-03).** A PC with 1.4.3 and one with 1.4.4 still work together through the OneDrive folder and the link. But a PC with 1.4.4 stops for another one that it only hears on the network when that one has 1.4.4 too. With an older one it finds out from the folder, a little later.

## High

### F-01: a document could be opened as another kind. Right, corrected
Tax invoices, RA bills and credit notes are in one folder. The checks of a credit note (approval), of an RA bill and of an invoice depend on the kind that was asked for. `get_bill`, `issue_bill`, `update_irn`, `delete_bill` and `export_bill_pdf` now refuse with "That is another kind of document. Nothing was changed." The check is in one place, `_of_kind()`.

### F-02: TDS on goods could be changed with the vendor right. Right, corrected
It is one setting for the whole company, so the step now needs the right to change settings. Without it the page shows whether TDS on goods applies, and no form.

### F-03: any device on the network could claim the turn. Right, corrected
The answer to a call on the network now carries a proof, made from the secret of the OneDrive folder, the office and the turn (HMAC-SHA-256). A PC that has the records open stops only for an answer with a right proof, and only then writes the turn to `seen.json`. A PC that opens Apex looks at answers with a proof first. For the others it asks over the encrypted link, at most three of them.
**What stays:** whoever has a copy of the folder has the secret too. An answer that was recorded can be sent again, but it names a turn that has been, and only a later one counts.

### F-04: records were copied to OneDrive while they were in use. Right, corrected
The record keeper is now closed first, and starts again when the step fails. The folder is checked before that, so nothing is closed for a folder that cannot be used. No number for the office is written to the records before the folder is ready. When a file cannot be written, those that were written are removed, and the same folder can be used for the next try.
Opening records that are in OneDrive already (`join()`) writes only `who.json`, which nothing that runs reads, so it stays as it was.

### F-05: a kind and a number went into a page as they are. Right, corrected
In `v214.js`, both are written as text now.

## Medium

| Point | Verdict | What was done |
|---|---|---|
| F-06 | Corrected | A Site Engineer can comment only on their own expense, as they can open only their own |
| F-07 | Corrected | See below |
| F-08 | Corrected | Vendor bills, payments to vendors and delivery challans are checked against the closed month before a number is used. Issuing a debit note to a vendor had the same fault, and is corrected too |
| F-09 | Not a fault | `f.delv` holds the value delivered and `f.deliv` the share of it. They are two names, and neither is written over. The test issues a challan and reads the ring: value and share are right |
| F-10 | Corrected | Reference, Tally entry and notes of a paid payment can be changed whatever became of its bills. The suggested change, to skip the check for a payment with the status Paid, was not used: the status is set just before the check when a payment is marked Paid, so a disputed bill could have been paid. A test keeps that |
| F-11 | Corrected | See below |
| F-12 | Corrected | The comparison of vendor quotations removes its listener when the window closes |
| F-13 | Corrected | What follows a preview waits until it is painted |
| F-14 | Corrected | The number of the project is written as a number |

### F-07: a cancelled bill showed as an advance received. Right, corrected
Only the entry of a receipt itself goes to table 11A of GSTR-1. Everything else, and its reversal, goes to 11B. When a bill or refund of an earlier period is cancelled in this one, 11B becomes smaller, and can be below zero. The GST page shows it so. Enter it in the return as a reduction of what is adjusted. The liability in total was right before and has not changed.

### F-11: five cases with records in OneDrive. Right, corrected
| Case | Now |
|---|---|
| A damaged file in `Turns` was put aside before the new turn was written | After it. Until then the other PCs still ask |
| Papers of a turn that lost against another one were taken as sent | They are compared with what the turn that counts has, and go to Set Aside |
| A restore that failed left the turn open | The turn ends, and Apex opens the records again |
| `set-aside.txt` held by another program stopped the round that keeps a PC with the records | It is read with the next round, and the words are shown once |
| Apex did not close on the way to another way of working, and nobody watched it after that | What it was before is watched again. The same is done when it goes to another folder or to a main PC |

## Low

| Point | Verdict | What was done |
|---|---|---|
| F-15 | Corrected | At most 20 PCs wait for approval, as before, but those that wait keep their place and the next one is told that the list is full. Clear The List on the PCs page empties it, so that a stranger cannot fill it for good |
| F-16 | Corrected | A link that leads nowhere makes way too. A download is known by itself, not by a number that two can share |
| F-17 | Corrected | A template that was removed cannot be used |
| F-18 | Not a fault | Both sides are whole paise, so half a paisa of slack let nothing through. The slack is removed all the same, as it only raises the question. The test passes on 1.4.3 too |
| F-19 | Corrected | A bank line cannot be matched by hand with a cancelled receipt, or with a payment that is a draft or cancelled. The automatic match did this already |
| F-20 | Corrected | A challan that another user deleted meanwhile is refused before a number is used |
| F-21 | Corrected | The message says that only the Owner can reopen |
| F-22 | Corrected | When `caffeinate` does not end in 5 seconds, it is ended |
| F-23 | Corrected | When the folder cannot be read either, the first reason is the one shown |
| F-24 | Not a fault | A margin is text here. For no margin it is `0.0`, which counts as something, and only a margin that cannot be determined is empty. Shown by a test |
| F-25 | Corrected | A table that is just being painted is passed over |
| F-26 | Corrected | In all six files |

## An older test that was changed

`test_rv01_after_a_removal_an_unknown_pc_waits_for_approval` expected the 21st PC to push out the first one. It now expects it to be told that the list is full (F-15).

## What was not tried

Real OneDrive folders, PCs on an office network, the built programs for Windows and Mac, and a download in the Mac window. The tests use folders that are copied from one to the other, and the link on one computer.
