# The independent review of 0.4.0, row by row (Apex 0.4.2)

147 points: 141 fixed, 6 fixed in part, with the reason. The rows are in the order of the review.
"Own test" means a test written for that point, in `tests/test_review.py`, `tests/test_review_money.py` or `tests/test_books.py`. The others are covered by the general tests, or need a real Windows PC.

| Row | Priority | Where | Result | What was done | Own test |
|---|---|---|---|---|---|
| 1 | Critical | app/trade/api/billing.py | Fixed | A save keeps the bill as Draft and takes the number, issuer and dates only from the main PC. | Yes |
| 2 | Critical | app/trade/api/billing.py | Fixed | A cancelled proforma is locked and cannot be cancelled twice. | Yes |
| 3 | Critical | app/trade/core/backup.py:39-43, 70-74 | Fixed | A folder that holds the records is refused. An empty or incomplete backup is never made to replace a good one. | Yes |
| 4 | Critical | app/trade/core/importer.py:187, 207 and app/apex/rules/importer.py:187, 207 | Fixed | Only the figure is read, so Rs. 500 is 500. Both copies. | Yes |
| 5 | Critical | app/trade/core/v4extra.py:202-205, 213-214 | Fixed | The receipt is the only credit; the adjusted advance is a line to read. The same mistake with an RA bill's recovery was found and fixed too. | Yes |
| 6 | Critical | app/apex/bridge.py:291-295 | Fixed | The entry is reversed when the document is deleted or goes back. | Yes |
| 7 | Critical | app/apex/bridge.py:24, 351-353 | Fixed | Invoices and receipts are taken by date, and what depends on something not yet copied is tried again. | Yes |
| 8 | Critical | app/apex/bridge.py:517-518 | Fixed | The vendor credit record is updated with the entry. | Yes |
| 9 | High | app/apex/bill.py:227-233, 246-264 | Fixed | The same line twice is refused, and earlier notes are counted line by line. | Yes |
| 10 | High | app/trade/core/approvals.py:94-96, 117-120 | Fixed | The one rule for a line's value is used, with fixed discounts. | Yes |
| 11 | High | app/trade/core/approvals.py:171-179, 198-200 | Fixed | The approval covers these fields. A change to any of them asks again. | Yes |
| 12 | High | app/apex/pages_trade.py:317-332 and app/trade/host.py:63 | Fixed | Only the Owner changes approval limits, the history names the person, and 0 is accepted. In these pages 0 means no limit. | Yes |
| 13 | High | app/trade/api/purchase.py | Fixed | Saves keep the status. A status chosen on the form goes through its own step, with that step's right and checks. A lost, cancelled or replaced quotation cannot become an order. | Yes |
| 14 | High | app/trade/api/session.py | Fixed | Approving and rejecting are locked and only work on what is waiting. The person who prepared it is remembered by ID. | Yes |
| 15 | High | app/trade/api/logistics.py | Fixed | Only a PDF that this person's own window made can be attached. | Yes |
| 16 | High | app/trade/api/base.py | Fixed | Each call needs the right of its module, and cost is taken out for those who may not see it. | Yes |
| 17 | High | app/apex/pages_trade.py:92-119 | Fixed | The right is checked before anything is looked up. | Yes |
| 18 | High | app/trade/api/quotes.py | Fixed | Cost is taken out of what the save sends back. | Yes |
| 19 | High | app/trade/ui/apex.js:46-50, 125-143, 173-177 | Fixed | Only an address of Apex itself is opened. | Yes |
| 20 | High | app/trade/ui/app.js:1102-1106 | Fixed | The values are made safe before they are shown. | Yes |
| 21 | High | app/apex/link.py:60-99 | Fixed | The answer still arrives after one side stops sending, and a hung link ends. The advice as written used up all connections in the twelve-PC test, so a closed window is let go at once. | Yes |
| 22 | High | app/apex/link.py:381-399 | Fixed | A new address is kept only after the main PC has proved its key. | Yes |
| 23 | High | app/apex/link.py:163-164, 205-209, 224-231 | Fixed | Wrong codes are counted per address, only while a code is active, and the code stays valid for the others. | Yes |
| 24 | High | app/apex/backup.py:72-81 | Fixed | Any sign in the path works. | Yes |
| 25 | High | app/apex/backup.py:46-69, 156-164 | Fixed | Built beside the present records first, then moved in one step, and undone if anything fails. Sizes are limited. | Yes |
| 26 | High | app/apex/templates/viewer.html:2-3 | Fixed | The address in the viewer is encoded. | Yes |
| 27 | High | app/apexwin/pc.py:194, 206-207, 217 | Fixed | Both checks added. | No |
| 28 | High | BUILD.bat:78-79 | Fixed | The old folder is moved aside whole. If Apex is open, nothing of it is touched. If the copy fails, the old one is put back. | Yes |
| 29 | High | app/apexwin/app.py:65-72, 199-210 | Fixed | The waiting page goes on by itself. | Yes |
| 30 | High | app/trade/core/pdfgen.py:239, 270-276, api/quotes.py (~L240, ~L293) ... | Fixed | The stamp belongs to one PDF, and the name in the log to one request. | Yes |
| 31 | High | app/trade/api/purchase.py | Fixed | An issued PO can be amended. The amendment is a draft and is approved again. | Yes |
| 32 | High | app/trade/api/billing.py | Fixed | The advance is checked again at issue, and cannot be cancelled while a bill uses it. | Yes |
| 33 | High | app/trade/api/billing.py | Fixed | Negative amounts are refused, and repeated rows are added together before checking. | Yes |
| 34 | High | app/trade/api/quotes.py | Fixed | A revision is always a new record, and renumbering or deleting is limited to what is not used. | Yes |
| 35 | High | app/trade/host.py (~L115–120) and api/base.py | Fixed | Whoever may see the quotation can open its PDF. | Yes |
| 36 | High | app/apex/bridge.py:250 | Fixed | Received goods show in site stock. Existing orders are corrected by the V5 upgrade. | Yes |
| 37 | High | app/apex/bridge.py:341-345 | Fixed | A credit takes what is owed, then retention, then becomes an advance. | Yes |
| 38 | High | app/apex/bridge.py:524-531, 557-566 | Fixed | Settled in the account the bill was booked to. | Yes |
| 39 | High | app/apex/bridge.py:439-479 | Fixed | The GST credit of the old entry is taken back first. | Yes |
| 40 | High | app/apex/bridge.py:325-331 | Fixed | The added sign no longer stops later updates. | Yes |
| 41 | High | app/apex/bill.py:613-615 | Fixed | An advance without an order goes to the project's own service line. | Yes |
| 42 | High | app/apex/bill.py:665 and app/apex/bridge.py:552, 565 | Fixed | The comparison works with empty values. Existing records are corrected by the V5 upgrade. | Yes |
| 43 | High | app/trade/core/orders.py:182-187, 222-234 and logistics.py:268-271 | Fixed | Supply and installation are counted apart. | Yes |
| 44 | High | app/trade/core/purchase.py:103, 291-298 | Fixed | The tax follows the place where we are billed. | Yes |
| 45 | High | app/trade/core/purchase.py:182-184, 253-254 | Fixed | The rate less every discount, and only the supply part, is compared. | Yes |
| 46 | High | app/trade/core/billing.py:318-331, logistics.py:136-143, 207-213, purchase.py:240-266 | Fixed | Repeated rows in one document are added together before checking. | Yes |
| 47 | High | app/trade/core/billing.py:204-228 | Fixed | Rates print as numbers, units are kept apart, and the table adds up to the bill. | Yes |
| 48 | High | app/trade/core/billing.py:393-402, 499-502, 507-509 | Fixed | Refunds and cancelled receipts are taken into account. | Yes |
| 49 | High | app/trade/core/users.py:285-315 | Fixed | Locked, and an older list is refused. | Yes |
| 50 | High | app/trade/core/backup.py:117, 180-188 | Fixed | Limits on size and number, no links, and unpacking is counted. | Yes |
| 51 | High | app/trade/core/pdfgen.py:125-167 | Fixed | Signs a PDF cannot hold are left out. | Yes |
| 52 | High | app/trade/core/billpdf.py:341-355 | Fixed | The bill prints with a note in place of the QR code. | Yes |
| 53 | High | app/trade/core/analytics.py:187-190, 203, 224-226 | Fixed | Credit notes come off, and the filters apply. | Yes |
| 54 | High | app/trade/core/importer.py:58-65, 90-102, v43.py:413-421, pdfimport.py:95-103 | Fixed | Limits on file size, rows and merged cells, in all three readers. | Yes |
| 55 | High | app/trade/core/v43.py:133-155 | Fixed | An exact list. A call that is not on it counts as a change. | Yes |
| 56 | High | app/trade/core/v4extra.py:259-278 | Fixed | Everything bought counts, less the order's discount and debit notes. | Yes |
| 57 | High | app/trade/ui/studio.js:39 | Fixed | The right name is called. | Yes |
| 58 | High | app/trade/ui/v43.js:223-224 | Fixed | Asked once, with words when it fails. | Yes |
| 59 | High | app/trade/ui/auth.js:445-447 and index.html:1506-1510 | Fixed | Apex starts from the end of the last file. | Yes |
| 60 | Medium | app/apex/access.py:107-127 | Fixed | Every try counts, a very long password is not worked on, and a name that does not exist gets the same answers, including the wait. | Yes |
| 61 | Medium | app/apex/export.py:32-38 | Fixed | All text stays text. | Yes |
| 62 | Medium | app/apex/export.py:17-18 | Fixed | A number under No., Item or similar stays as typed. Very long figures stay text. | Yes |
| 63 | Medium | app/apex/printing.py | Fixed | TEST BUILD is printed on these papers too. | Yes |
| 64 | Medium | app/apex/desk.py:10, 42, 147-162 | Fixed | All five points. | Yes |
| 65 | Medium | app/apex/db.py:81, schema_v2.py:176-182, schema_v4.py:13-14 | Fixed | New V5 upgrade step. The shipped ones are untouched. | Yes |
| 66 | Medium | app/apexwin/templates/restore.html:3 | Fixed | The label is made safely, with the file name as a last resort. | Yes |
| 67 | Medium | app/apexwin/app.py:170-185 and start.py:66-69 | Fixed | Both points. A second click does nothing. | Yes |
| 68 | Medium | app/apexwin/server.py:154-171, 190-197 and pc.py:109 | Fixed | All three. On a Windows in another language, the rule being there is enough, because the words differ. | Yes |
| 69 | Medium | app/apexwin/window.py:40-41, 106-112, 135 | Fixed | Guarded. Only a real Windows window can prove this one. | No |
| 70 | Medium | BUILD.bat:50-60, 119 and RUN-PRACTICE.bat:27-37, 57 | Fixed | All five points. | Yes |
| 71 | Medium | app/apex/bridge.py:53 | Fixed | Only paid refunds count. | Yes |
| 72 | Medium | app/apex/bridge.py:416-427 | Fixed | Refused with a clear message. | Yes |
| 73 | Medium | app/apex/bridge.py:565 | Fixed | Subcontractor advances have their own account, shared over all the bills. | Yes |
| 74 | Medium | app/apex/bridge.py:273-279 | Fixed | An edited or repeated receipt updates its lines. | Yes |
| 75 | Medium | app/apex/bridge.py:456-457, 516 | In part | CGST and SGST are always equal, and a missing GSTIN is handled. Reverse charge: these bills have no such field, so there is nothing to carry over. | Yes |
| 76 | Medium | app/apex/bridge.py:79-80, 95, 118-125 | Fixed | An edit in a closed month is refused in clear words. Deleted documents are handled once. | Yes |
| 77 | Medium | app/apex/books.py:540-542 | Fixed | The report shows the position at that date. | Yes |
| 78 | Medium | app/apex/books.py:381-393 | Fixed | Both checks added. | Yes |
| 79 | Medium | app/apex/plan.py:183-199 | Fixed | Only the days that are left count. | Yes |
| 80 | Medium | app/apex/plan.py:451-458 | Fixed | Checked. | Yes |
| 81 | Medium | app/apex/buy.py:432-439 | Fixed | Words in the total are refused. | Yes |
| 82 | Medium | app/apex/pages_work.py:374-376 and pages_trade.py:135-145 | Fixed | Everything is checked before the order is touched. | No |
| 83 | Medium | app/apex/pages_trade.py:117, 207 | Fixed | A clear message, or the copy in the accounts. | Yes |
| 84 | Medium | app/apex/pages_trade.py:372-391 | Fixed | Undone if the order is not saved, also after a power cut. | Yes |
| 85 | Medium | app/apex/pages_trade.py:85-89, 214-243 | Fixed | Handed over inside Apex, once, and not in the address. | Yes |
| 86 | Medium | app/apex/pages_trade.py:290-294 | Fixed | A wrong figure counts as 0. | Yes |
| 87 | Medium | app/apex/pages_trade.py:149-158 | Fixed | Refused with a message. | Yes |
| 88 | Medium | app/apex/pages_trade.py:265-266 and app/trade/host.py:209 | Fixed | A short code made from the key is used, never the key. | Yes |
| 89 | Medium | app/apex/pages_money.py:397-398 | Fixed | An unknown code is shown as it is. | Yes |
| 90 | Medium | app/apex/static/quote.js:181-196 | Fixed | Newer typing is kept and saved before it is sent. | No |
| 91 | Medium | app/trade/host.py | In part | All points except one: the folder for logs is still set once for the program, because one program keeps one set of records. | Yes |
| 92 | Medium | app/trade/api/orders.py (~L277), purchase.py (~L378), payables.py (~L270) | Fixed | Only documents, pictures, drawings, emails and zips. Downloads were already sent safely. | Yes |
| 93 | Medium | app/trade/api/billing.py | Fixed | Only bills of the same year are compared. | Yes |
| 94 | Medium | app/trade/api/billing.py | Fixed | An empty record is handled. | Yes |
| 95 | Medium | app/trade/api/billing.py | Fixed | All three checks. | Yes |
| 96 | Medium | app/trade/api/purchase.py | Fixed | Stops with a message. | Yes |
| 97 | Medium | app/trade/api/stock.py, logistics.py, presales.py, controls.py | Fixed | Each of these now runs one at a time. | No |
| 98 | Medium | app/trade/api/presales.py | Fixed | Always taken from the main PC. | Yes |
| 99 | Medium | app/trade/api/quotes.py | Fixed | Cleared at the start. | Yes |
| 100 | Medium | app/trade/api/logistics.py | Fixed | The zip itself goes to the PC that asked. | Yes |
| 101 | Medium | app/trade/api/logistics.py | Fixed | The cancel right and a reason are needed. | Yes |
| 102 | Medium | app/trade/api/orders.py | Fixed | Removed files are kept per document. | Yes |
| 103 | Medium | app/trade/api/controls.py | Fixed | All points. | Yes |
| 104 | Medium | app/trade/version.py:2, host.py | Fixed | All points. The two GST links now copy the address, because Apex has no browser. | Yes |
| 105 | Medium | app/trade/api/base.py (~L186, 252, 309) | Fixed | All points. | Yes |
| 106 | Medium | app/trade/core/storage.py:652-658 | Fixed | The name is checked. | Yes |
| 107 | Medium | app/trade/core/storage.py:696-705, 768-786 | Fixed | The file's own time and size, its status and number are compared. | Yes |
| 108 | Medium | app/trade/core/storage.py:744-760, 940-961, 189-232 | Fixed | Own counter files, a damaged counter stops the numbering, and a lock in use is never broken. | Yes |
| 109 | Medium | app/trade/core/calc.py:114-118, 213-224, 298-306, 69-77, 148-153 ... | Fixed | All points, in both copies. | Yes |
| 110 | Medium | app/trade/core/billing.py:193-200, 257-262, 419-426, 463-478, 492, 504 | Fixed | All points. | Yes |
| 111 | Medium | app/trade/core/payables.py:49-51, 73, 117-120, 185-189 | Fixed | All points. | Yes |
| 112 | Medium | app/trade/core/backup.py:61-64, 136 | Fixed | The newer backup of the same second comes first. | Yes |
| 113 | Medium | app/trade/core/users.py:240-248, 395-448 | Fixed | All points. | Yes |
| 114 | Medium | app/trade/core/series.py:161, 183, 222 | Fixed | All points. | Yes |
| 115 | Medium | app/trade/core/csvsafe.py:7 | Fixed | Both added. | Yes |
| 116 | Medium | app/trade/core/imagesafe.py:42-76 and colors.py:58-60 | Fixed | All points. | Yes |
| 117 | Medium | app/trade/core/hsnlist.py:29-51 | Fixed | All points. | Yes |
| 118 | Medium | app/trade/core/orders.py:107-115, purchase.py:186, 218, logistics.py:198-203, 254-266 | Fixed | All points. | Yes |
| 119 | Medium | app/trade/core/pdfgen.py:397, 868, 875-877 and billpdf.py:221-222 | Fixed | Both points. | Yes |
| 120 | Medium | app/trade/core/importer.py:46-50, 160-162, 290-296, 328-330, 421-432, 502-565 | Fixed | All points. | Yes |
| 121 | Medium | app/trade/core/pdfimport.py:121-137, 322-327 | Fixed | All points. The screen says when only the first 40 pages were read. | Yes |
| 122 | Medium | app/trade/core/letterpdf.py:155, 188, letterhtml.py:11, 351-363, 415-425 ... | Fixed | All points. | Yes |
| 123 | Medium | app/trade/core/analytics.py, insight.py, reports.py, v43.py, v4extra.py, v44.py ... | In part | All points except one: bank matching by company, because Apex has one company. | Yes |
| 124 | Medium | app/trade/ui/billing.js:194-209 | Fixed | All points. | Yes |
| 125 | Medium | app/trade/ui/apex.js:61-75, 87, 126-138 | Fixed | All points. | Yes |
| 126 | Medium | app/trade/ui/v214.js:36-41, 194-205 | Fixed | Both points. | Yes |
| 127 | Medium | app/trade/ui/v5.js:248, 374, 420, 444 | Fixed | Both points. | Yes |
| 128 | Medium | app/trade/ui/vz.js:29-33, 128-144 | Fixed | Bars below zero grow to the left. | Yes |
| 129 | Medium | app/trade/ui/v44.js:239-251, 360-377 | Fixed | Asks before leaving, and saves before the PDF. | Yes |
| 130 | Medium | app/trade/ui/ux211.js:63 | Fixed | Fixed. | Yes |
| 131 | Medium | app/trade/ui/app.js:304 | Fixed | Fixed. | Yes |
| 132 | Medium | app/trade/ui/registers.js:73-86 | Fixed | The next click or key ends it. | Yes |
| 133 | Medium | app/trade/ui/docs.js:410 | Fixed | The row you choose is used. | Yes |
| 134 | Medium | app/trade/ui/v216.js:552-591, v43.js:277-284, auth.js:117, home.js:40-41 | Fixed | The old timers and links are gone, or lead to Apex's own pages. | Yes |
| 135 | Low | app/apex/db.py:162, 171 | Fixed | Both points. | No |
| 136 | Low | app/apex/link.py:151-156, 182, 236-238, 259 and apexwin/pc.py:121 | In part | All points except the last: limiting the Windows rule to private networks would cut off offices whose network Windows calls public. The rule stays limited to the same local network, and the link needs a key. | No |
| 137 | Low | app/apex/backup.py:87-94, 119, 164 | Fixed | All three. | No |
| 138 | Low | app/apex/gantt.py:42-46, printing.py:260, 268, practice.py:147 ... | Fixed | All points. | Yes |
| 139 | Low | app/apexwin/pc.py:51, app.py:165-167, 203, server.py:150, check.py:68 | In part | All points except one: extra Windows permissions on the small run file. It lies in the person's own Windows profile, which other people cannot read. | No |
| 140 | Low | app/apex/bill.py:176-177, 320-335, 387, buy.py:331-342, books.py:340-347 ... | Fixed | All points. | Yes |
| 141 | Low | app/apex/web.py:304-306, 341-343, 552, 823-835, pages_money.py:504-505 ... | Fixed | All points. | Yes |
| 142 | Low | app/trade/core/billpdf.py:427 | Fixed | Added. | Yes |
| 143 | Low | app/trade/core/pdfgen.py:421-430, 595-600, 996-1025, letterhtml.py:14, 181-183 ... | Fixed | All points. | Yes |
| 144 | Low | app/trade/core/v44.py:103-107, v4extra.py:144-206, v5.py:119-125 ... | Fixed | All points. | Yes |
| 145 | Low | app/trade/core/storage.py:808-812, 898-906, users.py:114-120, 195-201, 322-333 ... | Fixed | All points. | Yes |
| 146 | Low | app/trade/api/desk.py, quotes.py:441, stock.py:105, purchase.py:248 ... | Fixed | All points. A draft debit note has no number until it is issued. | Yes |
| 147 | Low | app/trade/ui/nav.js:244-255, app.js:1300, 1309, billing.js | In part | All points except one: challans, goods received, debit notes and cost sheets do not get the "being edited by" mark or kept drafts yet. A save there already refuses to write over somebody else's change. | No |
