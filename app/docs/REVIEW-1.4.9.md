# The outside review of Apex 1.4.9, and what 1.4.10 corrects

31-Dec-2026. The paper came twice. The second one has everything of the first, and a section 7 with a second pass. Every point was read against the code. Those that are right are corrected. The others are listed with the reason. The tests are in `tests/test_review_149.py` and `tests/test_window.py`.

The layout of the records is not changed.

## Corrected

| Section | What was wrong | Now | Files |
|---|---|---|---|
| 1.1 | The refund of an advance did not take its GST back when a bill had already used an advance made by a credit note | Only what is held of the credit note counts, and the rest of the refund takes its GST back | apex/advance.py, bill.py |
| 1.1 | A receipt voucher whose advance was used up stood as CANCELLED in the sales register | It says Adjusted | trade/core/reports.py |
| 1.1 | A credit note for a rate took quantity off the HSN summary | Only notes for goods or work given back do | trade/core/reports.py |
| 1.1 | A bill that was posted without GST could take the reverse charge set for the vendor later | A posted bill keeps the treatment and the rate it had | apex/bridge.py, tax.py |
| 1.1 | A debit note a rupee above its bill gave a small ITC below zero | Never below zero | apex/buy.py |
| 1.1 | The collection period took the recovery of an advance off twice | Once | trade/core/analytics.py |
| 1.1 | The bills offered for a receipt were found by name only | By GSTIN too, as the advances are | trade/api/billing.py |
| 1.1 | SAC, company, GSTIN and state of a receipt could change after its voucher had a number | They stay | trade/api/billing.py |
| 1.2 | An approval stayed when the company, the reverse charge or the retention was changed after it | It must be given again. Approvals given before stay | trade/core/approvals.py |
| 1.2 | The preview of a bill or PO, and the steps of the purchase overview, asked only for the right to quotations or POs | Each asks for the right to its own kind | trade/api/base.py, session.py |
| 1.2 | Two requests at the same moment could share one note of the posting | Each has its own | apex/bridge.py |
| 1.3 | The link between the PCs used a full processor when the other side was slow, and held a lock while it read the records | It waits, and reads before it locks. A refused connection is closed | apex/link.py |
| 1.3 | A file for the system folder would have been taken from the shared folder | It is refused | apexwin/shared.py |
| 1.3 | Closing Apex waited up to 10 seconds when the main PC was off. A title bar that could not be put in counted as put in | Two seconds at most. It counts only when it is there | apex/link.py, apexwin/app.py, window.py |
| 1.4 | A half filled form in Projects or Accounts was left without a question when another page there was opened | It asks | trade/ui/apex.js |
| 1.4 | What was typed while a save was on its way was replaced by the answer. Terms typed after a save were lost in the same way, which the paper does not have | It stays, and is shown as not saved. This holds for every document page and for letters | trade/ui/app.js, billing.js, purchase.js, v4.js, v216.js, mir.js, v44.js, v52.js |
| 1.4 | Two presses on Issue, Cancel, Approve and the like sent two requests. In Projects and Accounts a second press counted after 4 seconds | The second gets the answer of the first. The button is free again with the next page, or after a minute | trade/ui/app.js, apex/static/app.js |
| 1.4 | A slow answer for a GSTIN, a number series or a search could come after a newer one | It is left out | trade/ui/app.js, docs.js, apex/static/app.js, quote.js |
| 2 | Importing a bank statement could match lines of a closed month. The value date could be taken for the date, and one line that came back turned the signs of all | A closed month stays. The date comes first. The sign follows most of the lines | apex/books.py, pages_money.py |
| 2 | The unit price in the e-invoice file could differ from the amount by more than a rupee for a large quantity | The file has a price and a small discount that come to the amount | apex/bill.py |
| 2 | The same bank reference could be used twice for refunds and paid expenses | It is refused, as for receipts and payments | apex/bill.py, expense.py |
| 2 | An error of the database in the daily backup was only in the log. A company used only on challans, letters, leads and the like could be deleted. An order could be cancelled while a bill was being issued on it. A duplicate vendor bill was found only when the name was typed alike | All four corrected | apex/backup.py, trade/api/settings.py, orders.py, payables.py |
| 2 | Quotations with the older status Negotiation were not in the analytics. Ctrl+S did nothing on five pages. A list with more than 1,500 rows was cut without a word. Sign Out Other Devices was refused while Apex is read-only | All four corrected | trade/core/analytics.py, trade/ui/v216.js, docs.js, apex/web.py |
| 7.1 | The PDF that Accounts makes of a bill under reverse charge said No, and showed CGST and SGST for another state. The bill itself, from Sales, was right | It says Yes, and states the tax as payable by the recipient | apex/printing.py, bill.py, pages_money.py |
| 7.1 | A long mark in a PDF took much time when the columns were looked for | The time no longer depends on the width | trade/core/pdfimport.py |
| 7.1 | Products with a model such as NA or Standard were taken for one. Names in two scripts were compared by their English words only | They are different products. Lists saved before are read in the same way | trade/core/masters.py, hsn.py |
| 7.1 | The Credit Note button was shown to people who cannot make one | It is not | apex/templates/invoice.html |
| 7.2 | Several credit notes, each rounded to the rupee, could come to a rupee more than their bill | They come to the bill. The last one has the difference as round off | apex/bill.py |
| 7.2 | An Excel error such as #REF! was imported as text | The cell is blank and the row has a message | apex/rules/importer.py |
| 7.2 | A GST rate merged over several rows was taken for one price of those rows | Each row has the rate | apex/rules/importer.py |
| 7.2 | A project that is handed over could be closed with an open snag, task or variation order. A received PO that has no vendor bill was not named | Both stop it, and the message says which | apex/plan.py |
| 7.2 | Of two warnings about one bank guarantee, the less urgent was shown. Of the follow-ups, six were taken first and then those that are due | The most urgent is shown. The due ones are taken first | trade/core/v5.py, trade/api/desk.py |
| 7.2 | Cancelled orders counted in the price history. The log of a person could have lines of another with a similar name. The check on the user list did not hold between two requests | All three corrected | trade/core/masters.py, users.py |
| 7.2 | Making a quotation from a lead or tender wrote over what another person saved at that moment | Only the link to the quotation is written | trade/api/leads.py, presales.py |
| 7.2 | On a lead, another stage lost an activity being written, and Delete, then Cancel, closed the lead | Both stay | trade/ui/leads.js |
| 7.2 | The year archive did not offer the year that ended last March. The letterhead preview could show the date of yesterday | Both corrected | trade/ui/v43.js, v52.js |
| 7.2 | A practice copy that was cut off while it was made did not open again | It is made again | apex/practice.py |
| 7.2 | The source zip could take in keys with capital letters in their names, or sign.bat. A test build made by hand had the name of the real one. A setting left by another window could reach the Mac build | All three corrected | tools/package.py, build_windows.py, BUILD-MAC.command, .gitignore |
| 7.2, 7.3 | A withdrawal below zero in a bank statement was not read as money that came back. A joined letter in a pasted text changed the square metre sign to m2 | Both corrected | trade/core/v43.py, apex/rules/textclean.py |
| 7.4 | The reconciliation page did not show the difference. A planned cash item was removed at once. A printed page had its tabs and cut its tables | The difference is shown. It asks first. The print is complete | apex/templates/bank.html, cash.html, vendor_tax.html, apex/static/app.css |
| 5.1 | Matching a long bank statement, and posting many documents, took more time than needed | Both go through the list once | apex/books.py, bridge.py |

An Excel file that unpacks to more than 100 MB is refused. The limit was 300 MB. One with 20,000 rows is far below it.

## Not changed, with the reason

| Section | Reason |
|---|---|
| 1.1, a discount in rupees and a variation order | The discount belongs to the whole order. The customer confirmed the total, and it is right. Only the rounding of the rate is corrected |
| 1.1, goods received and not billed | It is right until the last bill is entered. A tick "final bill" would be a new field |
| 1.2, a file that cannot be read takes the place of a document | Not possible: a request without a number is refused before that |
| 1.2, a page of Projects or Accounts opened without a look at the rights | The server looks at them for every page and refuses. A look on the screen as well would stop a person's own tasks, which the tests showed |
| 1.2, text of letters | It is read where nothing can run, and only its words and a short list of formats are kept |
| 1.3, two PCs open the records in the same minute | Known and written down. What the second one made is kept in Set Aside |
| 1.3, a repeated answer on the network, the file number after a stopped send, the message when the record keeper ends | Read again. A repeated answer opens nothing, the number is taken again only when nothing was told to others, and the message is needed because the window has gone |
| 1.3, the Mac window stands for 300 seconds | The menu does its work beside the window in the version of pywebview used here. Not tried on a Mac |
| 2, addresses over 200 letters, a ledger over 5,000 lines, papers in a backup, PAN and GSTIN, numbers not used | As before: a limit of the portal, a limit that the page names, and points where no wrong figure was found |
| 2, the colour of lines | On purpose. The later file sets it for all pages |
| 7.1, shares of a discount in rupees | True for lines of a few paise only. The total is right. Another way of rounding would change the figures of bills that are issued |
| 7.1, measured work by place or by step | The rule is written in the program and tested. A tick on the work order would settle it for good, and is a new field |
| 7.1, make and model written together | Two makes and models that read alike when joined were not found. The saved lists use this form |
| 7.2, critical path | Work that has begun is not held up by what came before it |
| 7.2, the cash forecast stops on an empty date | A due date is never empty: it is filled in when the bill is saved |
| 7.2, limit for expenses, a margin of 0%, urgent payables in green, a wrong date, merging of number series | Read again, and not so. The limit is in Settings. The margin is text there, so 0.0 is shown. The green arrow is not used for payables. A wrong date is marked and named. A series for one company comes before the one for all, on purpose |
| 7.2, TDS filled in on a new vendor bill | A suggestion in an open field. The person who enters the bill decides |
| 7.2, closed months and debit notes | The check is in the save itself. The name and time of the person who cancels were missing, and are kept now |
| 7.2, programs that are signed and tested | The test runs before signing. Signing the parts inside needs the certificate, which the office does not have yet |
| 7.3 | The other low points were read. None gives a wrong figure or loses work. Most are matters of taste, or hold only for input that no page sends |
| 7.4, photos in PNG | Not so: every photo is saved as JPEG, and is shown |
| 7.4, 3, wide tables, one long Settings page, a zoom for the time plan | Agreed in part. They change pages that people know, so not in a release of corrections |
| 5, 7.5, speed | The two that grow with the records are corrected. The others were not measured as slow. `tests/test_speed.py` holds the pages to a limit with many records. New indexes need a change of the layout, and none is justified yet |
| 4, export and SEZ, Bill of Supply, e-way bill and the others | New functions. The Owner decides which are needed |

## What was not tried

The built programs for Windows and Mac, real OneDrive folders, a slow network between real PCs, a printer, a screen reader, and the GST and e-invoice portals. The change in BUILD-MAC.command was read, not run.
