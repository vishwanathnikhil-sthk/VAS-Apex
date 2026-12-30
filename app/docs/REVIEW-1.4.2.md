# The outside review of Apex 1.4.2, and what 1.4.3 corrects

30-Dec-2026. The review has 34 points, RV-01 to RV-34. Each was checked against the code. For what was right, a test was written that fails on 1.4.2 and passes on 1.4.3. The tests carry the number of the point: `tests/test_shared.py` has those about records in OneDrive (RV-01, 04 to 10 and 24), and `tests/test_review_142.py` has the others.

## Result

| Verdict | Points |
|---|---|
| Right, corrected | RV-02 to 05, 08 to 14, 16 to 32 |
| Right, corrected in part, the rest declined with the reason | RV-01, RV-06, RV-34 |
| Not a fault, now shown by a test | RV-07, RV-33 |
| Meant so, now documented | RV-15 |

The layout of the records is not changed. Nothing in the settings has to be changed by hand.

**One right is narrower (RV-12).** Only the Owner can reopen a won or lost quotation, a closed sales order or a closed vendor PO. In 1.4.2 an Admin could too, although the list of rights said Owner.

**One step is new (RV-01).** With records in OneDrive, once a PC has been removed, every PC that is new to the office waits until the Owner or an Admin approves it on the PCs page. PCs that are in the list go on as before.

## High

### RV-01: a removed PC could come back under another identity. Right, corrected in part
The key of a PC comes from the secret in `Apex Office.json` and an identity that the PC chooses. So a removed PC could delete `who.json` and join again as a new one. Now an unknown PC is let in without a person only while no PC has been removed. After that it waits for approval, and its key is shown on the PCs page with its name. At most 20 can wait.
**Declined: a new secret at each removal, and a random key for each PC.** Whoever can read the folder has a copy of all records already, so a new secret protects nothing in it. It would reach the other PCs late, through OneDrive. Until then they would be shut out, and as the mark of the folder comes from the secret, work not yet sent could be taken for that of another office. A PC that uses the identity of another one gets only as far as the sign-in page. **What stays:** the approval is for joining a PC that has the records open. When no PC has them open, whoever has the folder can still open them with their own Apex, and signs in there. What really takes the records from a person is to stop sharing the folder, and README.txt and SECURITY-PLAYBOOK.md say so.

### RV-02: a document of a closed month changed the lists. Right, corrected
It happened when an upgrade looks at all documents again and now counts one in another way. The entry stayed as posted, but the bill, its lines and its payments were written anew. Now all of it is undone together, and only the mark that it was looked at is kept. A document that a person changes in a closed month was refused before, and still is. E-invoice details can still be entered.

### RV-03: an advance of another project was used first. Right, corrected
An advance is now taken from the projects of the bills that are paid, and from other projects only for what is missing. `advance_left()` did not need a change: it is the total of the customer or vendor less what waits for approval, so it never offers more than can be taken.

## Medium

| Point | Verdict | What was done |
|---|---|---|
| RV-04 | Corrected | A photo, paper or PDF that could not be sent is tried again with the next round, also when nothing else was saved. Until then it stays in the list, so that a PC that takes over says what is missing |
| RV-05 | Corrected | The old files are removed after the turn is written. When that fails, it is written to the log and nothing is removed. The turn stays as written |
| RV-06 | Corrected in part | See below |
| RV-07 | Not a fault | Python reads no more of a file in a zip than the size it states, and then finds that the sum does not fit. The test packs 5 MB and states 1,000 bytes: nothing is written, and the file is refused |
| RV-08 | Corrected | When another PC is only heard on the network, only work that was not sent goes to Set Aside at once. What was sent and not taken over is found when its records arrive. `coming.db` is removed in every case |
| RV-09 | Corrected | A join that fails starts the record keeper or the records in OneDrive again. Starting with Windows is switched off only after the join |
| RV-10 | Corrected | The turn is ended also when the folder cannot be marked as ended |
| RV-11 | Corrected | A photo or PDF that is open elsewhere is tried 5 times, and the others go on. If one is still open, the page says that the records are restored, how many papers are not, and their names. Restoring the same backup again brings the rest |
| RV-12 | Corrected | See above. Closing a month stays as it is |
| RV-13 | Corrected | At most 40 answers a second to one address, and 100 addresses a second |
| RV-14 | Corrected | At most 200 connections at once. If the PC cannot start another thread, the connection is closed and the next one is accepted |
| RV-15 | Documented | See below |
| RV-16 | Corrected | An advance received and cancelled in the same period is in neither 11A nor 11B. One cancelled in a later period is in 11B of that period |
| RV-17 | Corrected | Retention, credit notes and the GST of a vendor's credit note go to the nearest paisa, half upwards. A credit note says when earlier ones already cover the bill |
| RV-18 | Corrected | A full record of who did what accepts only up to 2 new entries of the person who saves, in place of the oldest ones |
| RV-19 | Corrected | The unit on a delivery challan is written as text |
| RV-20 | Corrected | An inspection request needs a proper date, and no number is used when it is refused |
| RV-21 | Corrected | The serial number is written as text |

### RV-06: one damaged file in `Turns` stopped the office. Right, corrected in part
The PC that has the turn now goes on, sends and closes. A PC whose own file is damaged uses the one it has itself. When a PC wants the records and the file of another one is damaged, the page names the file and offers Open The Records Here. The damaged file then gets the ending `.damaged`.
**Declined: skipping a damaged file without asking.** It may be the latest turn. Then older records would be opened, and two versions of the records would go on. As everywhere with records in OneDrive, a person decides.

### RV-15: `to_bill` and credit notes of a subcontractor. Meant so, documented
A credit note takes back a charge. It does not mean that the work can be billed a second time. It is the same for customers (`plan.billed_work`, point B-06 of the review of 1.2.4). The text in `subcon.work_orders()` says so now, and a test keeps it.

## Low

| Point | Verdict | What was done |
|---|---|---|
| RV-22 | Corrected | Small private files are on the disk before they replace the old ones |
| RV-23 | Corrected | At the end, Apex waits up to 20 seconds for a backup that is being written |
| RV-24 | Corrected | The folder is written first. When that fails, the files of the PC are as before |
| RV-25 | Corrected | On a Mac, the older file gets another name until the new one is there, and comes back if the download fails. The code was tested without a Mac |
| RV-26 | Corrected | The PCs in use are counted under the lock |
| RV-27 | Corrected | The file of the people is compared again under the lock |
| RV-28 | Corrected | A barred address waits 30 minutes, also when it goes on trying |
| RV-29 | Corrected | The other windows are closed with their sign-in. This showed one more fault: Sign Out did not close the window's state either, as it looked for it under another name. Corrected too |
| RV-30 | Corrected | The link says which PC it is. The name that the browser gives is used only on the main PC itself |
| RV-31 | Corrected | A read can ask for a write only when a link is negotiated anew. Both sides now refuse that, so the case cannot arise |
| RV-32 | Corrected | The check runs for steps that Apex takes for a person too. No list of names was added: they are fixed in the code of Apex and never come from a request |
| RV-33 | Not a fault | `users.username` is `UNIQUE COLLATE NOCASE` in the database |

## RV-34, the small ones

| Part | Verdict | What was done |
|---|---|---|
| `expected.py`, advance with GST | Corrected | Only the part without GST comes off the work that is still to be billed. Advances to vendors had the same difference, and are counted in the same way now. The review of 1.2.1 had left this, as the forecast is an estimate, so three older tests expected the old figure. They were changed |
| `_back()`, odd paisa | Declined | CGST and SGST must be equal, so an odd paisa cannot be split. The last use of the advance takes what is left, so nothing remains over |
| `tick()` | Corrected | A checklist that was changed meanwhile is not ticked by position. The page sends its version |
| `_bill_rows()`, empty quantity | Not a fault | The quantity has 6 decimals before the zeros are removed, so the least is `0`. Shown by a test |
| `_expire_break()` | Corrected | The file is put back only when no other PC has made one meanwhile |
| `mir.js` | Corrected | What was entered is kept beside the request, which stays as saved |
| `open_bills()` and `same_party()` | Declined | A name with two GSTINs is one customer in the accounts, and one payment often settles the bills of two branches. A test keeps this |
| `cancel_retention_release()` | Corrected | A release dated in a closed month cannot be cancelled |
| `esc(r.id)` | Corrected | In `docs.js`, `app.js`, `billing.js` and `purchase.js` |
| `BUILD-MAC.command` | Corrected | It takes the newest disk image, and stops with a message when there is none |
| `build_windows.py`, version | Declined | A version that is not three numbers should stop the build. That is what happens |
| `package.py` | Corrected | `.p12`, `.cer` and `.crt` files are left out too. `sign.bat` is not in the package: only named files outside `app` go in |

## What was not tried

Real OneDrive folders, PCs on an office network, the built programs for Windows and Mac, and a download in the Mac window. The tests use folders that are copied from one to the other, and the link on one computer.
