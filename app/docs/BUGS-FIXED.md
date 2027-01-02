# Corrected while 2.0.0 was tested

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | OneDrive | Two PCs that joined before they saw each other could take the same PC number, and then give the same journal number | A PC tells its number as soon as it joins. If two still have the same one, one of them changes it |
| 2 | OneDrive | A number counter could differ between PCs in its time, though not in its number | It ends the same on every PC |
| 3 | OneDrive | One vendor bill entered on two PCs was not listed when the numbers of the two entries differed | It is listed, so that it is paid once |
| 4 | OneDrive | Stock issued on two PCs could pass the quantity in the store without a word | It is listed |
| 5 | Home | The list took many seconds with more than 100 open projects | About half a second |
| 6 | Line Status | A line could be installed but not delivered, when nobody recorded the receipt. A payment due on delivery was then not ready to bill | What is installed counts as delivered |
| 7 | Attendance | A wrong date in the address stopped the page | The page opens on today |
| 8 | Packages | A name that another package has stopped the page | Words say that the name is in use |
| 9 | Financials | Ready to bill had another amount than the page Ready To Bill, because it did not know the payment stages | It is called Measured, not billed |
| 10 | Overviews | Overdue tasks of projects and overdue leads were counted but not listed | They are listed |

Tests: `tests/test_shared.py`, `tests/test_delivery.py`, `tests/test_presale.py`, `tests/test_speed.py`.

# Corrected in 1.4.7

These come from an outside review of 1.4.6. `docs/REVIEW-1.4.6.md` answers each of its points. The tests are in `tests/test_review_146.py`, and for number 7 at the end of `tests/test_shared.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Credit notes (1) | The discount on the whole invoice was left out, so a full credit note was more than the invoice | It has the discount and the rounding of the invoice |
| 2 | Bills of an order (2) | Each bill had the whole of a discount in rupees | All bills together have it once |
| 3 | RA bills (3) | The rate was rounded to the paisa, which could lose the discount on a large quantity | It has the decimals that the value needs |
| 4 | Lines (1) | A discount in rupees on a line stayed whole when the quantity was lowered on a draft bill or a credit note | It follows the quantity |
| 5 | Credit notes (1) | The last of several could be refused for less than a rupee of rounding | It takes the difference |
| 6 | Due dates (4) | A date after the year 9999 gave an error | It is empty |
| 7 | Records in OneDrive (own check) | When a PC was made to go on before the last file had arrived, the entries in that file were left out and not listed | They are listed in Set Aside |

# Corrected in 1.4.6

These come from an outside review of 1.4.5. `docs/REVIEW-1.4.5.md` answers each of its points, also those that were not a fault. The tests are in `tests/test_review_145.py` and at the end of `tests/test_shared.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | TDS (H1, L6) | A credit note on a paid bill was counted as an advance, with its GST. TDS taken back on a bill of last year was counted in this year | Neither is |
| 2 | Names (H2) | Customers, vendors and products with names in another script were taken for one | Each is its own |
| 3 | GST report (M1) | A credit note to an unregistered customer was listed like one to a registered customer | It lowers the sales to unregistered customers |
| 4 | Invoices (M2, L7) | An advance that was being refunded could be used on a bill. A change of the Company's own state was not saved in a draft | Corrected |
| 5 | Projects (M4, L8) | A project could close with a vendor bill waiting for approval, or take a payment in the moment it closed | Refused |
| 6 | Import of an item list (M6, M7) | Words in the GST column gave 0%. A row in two groups counted twice | The usual rate and a warning. It counts once |
| 7 | Workspace (M8) | A Project Manager could read comments on payments | Only who may open the page |
| 8 | Vendor bills, inspection, discounts (L1, L2, L5, L10) | GST of one paisa became reverse charge, a customer that was gone gave an error, an item kept an old result, a discount on nothing counted | Corrected |
| 9 | Pages (L16, L19) | More than 200 pages waiting to open were all forgotten. The entry of a vendor's credit note led nowhere | Only the oldest goes. It leads to the bill |
| 10 | Window and OneDrive (M11, S2, S4 to S6) | Settings of an older WebView2, words that were not shown, title bar buttons missing, a question from Windows too early, too short a wait | Corrected |

# Corrected in 1.4.5

These come from an outside review of 1.4.4. `docs/REVIEW-1.4.4.md` answers each of its 31 points, also those that were not a fault. The tests are in `tests/test_review_144.py` and at the end of `tests/test_shared.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | E-invoice file (R-01) | Under reverse charge the items had tax and the totals had none, and a customer in another state got CGST and SGST | The items and totals agree, and the place of supply decides |
| 2 | Records in OneDrive (R-04) | Nobody was told at the end that a photo or PDF could not be sent | The person is told |
| 3 | Expenses (R-07) | Two people could pay the same bill at the same moment | The second one is refused |
| 4 | Notes on a customer (R-10) | Customers with long names that begin alike, or with names in another script, shared their notes | Each has their own |
| 5 | Import of a list (R-11) | A row was not checked, and could write over what a colleague had just saved | It is checked, and listed when it is left out |
| 6 | Journals (R-14) | A reversal could have a date to come | Refused |
| 7 | Quotations (R-23) | The same product at two costs got one cost for both when a person who does not see costs saved it | Both stay |
| 8 | Pages (R-17, R-18, R-29) | A page could lose what it was to show, a long answer file was cut, and the window failed when Apex had stopped | Corrected |
| 9 | Challans, zip of PDFs, copies of documents (R-19, R-20, R-24) | A sent challan took new particulars, two PDFs in a zip had one name, and a damaged document stopped the list | Corrected |
| 10 | Checks (R-02, R-13, R-21, R-25, R-28) | No harm was found | Stricter |

# Corrected in 1.4.4

These come from an outside review of 1.4.3. `docs/REVIEW-1.4.3.md` answers each of its 26 points, also those that were not a fault. The tests are in `tests/test_review_143.py` and at the end of `tests/test_shared.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Bills (F-01) | A document could be opened, issued or deleted as another kind | Refused |
| 2 | Vendor tax details (F-02) | Whoever can change vendors could switch TDS on goods for the company | Only who can change settings |
| 3 | Records in OneDrive (F-03) | Any device on the network could make a PC close the records | The other PC must prove that it has the folder |
| 4 | Start in OneDrive (F-04) | The records were copied while they were in use, and a failed start left files in the folder | They are closed first. The folder is emptied again |
| 5 | Pages (F-05, F-14, F-26) | Some values were not written as text | They are |
| 6 | Comments (F-06) | A Site Engineer could comment on any expense | Only on their own |
| 7 | GSTR-1 (F-07) | A bill cancelled in a later period showed as an advance received | It lowers what is adjusted |
| 8 | Numbers (F-08, F-20) | A vendor bill, payment, challan or debit note that was refused used a number | It does not |
| 9 | Payments to vendors (F-10) | Notes of a paid payment could not be changed once its bill was disputed | They can |
| 10 | Records in OneDrive (F-11, F-23) | Five cases in which a step that failed left something undone, and one in which the wrong reason was shown | Corrected |
| 11 | Windows (F-12, F-13, F-25) | A listener stayed after each comparison of quotations. The preview was not waited for | Corrected |
| 12 | PCs (F-15) | A PC that asked for approval pushed out one that waited | Those that wait keep their place |
| 13 | Mac (F-16, F-22) | Small gaps with downloads and with keeping the Mac awake | Closed |
| 14 | Work templates (F-17) | A removed one could still be used | Refused |
| 15 | Bank (F-19) | A line could be matched with a cancelled receipt or a draft payment | Refused |
| 16 | Reopening (F-21) | The message named an Admin | Only the Owner |

# Corrected in 1.4.3

These come from an outside review of 1.4.2. `docs/REVIEW-1.4.2.md` answers each of its 34 points, also those that were declined. The tests are in `tests/test_review_142.py` and at the end of `tests/test_shared.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | PCs, records in OneDrive (RV-01) | A removed PC could join again as a new one | After a removal, a new PC waits for approval |
| 2 | Closed months (RV-02) | After an upgrade that counts in another way, a bill of a closed month changed in the lists while its entry stayed | Both stay |
| 3 | Payments (RV-03) | An advance of another project could be used first | That of the project of the bill comes first |
| 4 | Sending (RV-04, RV-05) | A paper that was open was not sent until something else was saved. A fault while removing old files undid a sending | It is tried again. The sending stands |
| 5 | Damaged file in `Turns` (RV-06) | Every PC stopped | The PC with the records goes on. Another one asks the person |
| 6 | Set Aside (RV-08) | All work was listed when the other PC was only heard on the network | Only what was not sent |
| 7 | Changing how a PC works (RV-09, RV-10, RV-24) | A step that failed left the PC half changed | It is as before |
| 8 | Restore (RV-11) | A PDF that was open made it say that nothing was restored | It says what is restored and what is not |
| 9 | Rights (RV-12) | An Admin could reopen what is finished | Only the Owner |
| 10 | Link (RV-13, 14, 26, 28, 30, 31) | No limit for calls and connections, and the name of the PC came from the browser | Limits, and the link gives the name |
| 11 | GSTR-1 (RV-16) | An advance cancelled in the same period was in 11A and 11B | In neither |
| 12 | Amounts (RV-17) | Retention, credit notes and the GST of a vendor's credit note were cut to the paisa below | To the nearest one |
| 13 | Record of who did what (RV-18) | When it was full, it could be replaced | Only the oldest entries make room |
| 14 | Documents (RV-19 to RV-21) | A unit with `&` or `<` stopped the challan. A refused inspection request used a number | Corrected |
| 15 | Sign Out and Sign Out Other Sessions (RV-29) | The state of those windows was kept for hours | It goes with the sign-in |
| 16 | Files (RV-22, 23, 25, 27) | Small gaps when power fails, at the end, and with two windows | Closed |
| 17 | Forecast, checklists, retention (RV-34) | Advances of customers and to vendors counted with GST. A changed checklist was ticked by position. A release of a closed month could be cancelled | Corrected |

# Corrected in 1.4.2

These come from an own review of 1.4.1. Each was shown with a test first. The tests are at the end of `tests/test_shared.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Set Aside | The person was told only when this PC opened the records itself, not when it joined another PC | The window looks for it all the time |
| 2 | OneDrive, a main PC, then OneDrive again | The office stays the same, so turns of the first folder were compared with those of the second. A PC could wait for good | Turns are noted with their folder |
| 3 | The sending beside the server | A fault of an unexpected kind ended it, and nothing was sent until Apex closed | It is written to the log, and the next round tries again |
| 4 | Another PC takes the records | A PC heard on the network was not looked at while the folder could not be read | The network is looked at first |
| 5 | Closing | Work saved after the last sending, by a request of more than 10 seconds, was replaced without a word | It goes to Set Aside |
| 6 | Taking the records | A paper that a reader had open stopped the opening | It stays where it is |
| 7 | Large records | They were sent once a minute for each megabyte, so 50 MB only every 50 minutes | Every 15 minutes at least |
| 8 | Daily backup | A missing second place stopped the backup in OneDrive, and the other way round | Each is made on its own |

# Corrected in 1.4.1

These come from a review of 1.4.0, the first version with records in OneDrive, and from a build that failed on a Mac. The tests are in `tests/test_shared.py` and `tests/test_mac.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | List for Set Aside (SH-01) | A document that could not be unpacked, or a copy without documents, ended the list, so the turn could not end | It is listed by its path. Unpacking has the limit of Restore |
| 2 | Records from the folder (SH-02) | No limit for the unpacked size, and a file that is not a proper zip was not caught | 4 GB, as in Restore. It is refused, and what was half unpacked is removed |
| 3 | Sending (SH-03) | Papers were exchanged before looking whether the turn had ended | It looks first |
| 4 | Records from the folder (SH-04) | `Apex Office.json` was read a second time, so a moment without it could stop the start | What was read at the start is used |
| 5 | Photos, papers and PDFs (SH-05) | Write protection was copied too. Such a file could not be sent or replaced | Only the time is copied |
| 6 | An empty folder (SH-06) | The icon file of a Mac counted as content | It does not count |
| 7 | BUILD-MAC.command | It only looked whether Apple's tools are there, so a damaged Xcode ended the build late, with advice about the internet | It tries them first, and uses the Command Line Tools when Xcode does not work |

# Corrected in 1.3.1

These come from a review of 1.3.0, the first version for the Mac, and from checking it. The tests are in `tests/test_mac.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Saving a file on a Mac (MAC-01) | When the older file could not be removed, the whole program ended | The save is ended properly and a message says why |
| 2 | Saving a file on a Mac | Any other fault, such as a full disk, was only written to the log | A message says so. Cancel says nothing |
| 3 | The window on a Mac (MAC-02) | Without a screen, such as when it is off, the size and the Edit menu were not set | The main screen is taken. Without one the size stays as it is, and the menu is there |
| 4 | Keeping the Mac awake (MAC-03) | The ended helper stayed in the list of processes | It is waited for |
| 5 | Looking for the main PC (MAC-04) | A fault of `ifconfig` ended the search, and it had no time limit | Five seconds at most, then the general address is used |
| 6 | Close Apex On This Mac | When the records did not close, the window no longer started them again after a fault | It goes on watching them |

Not changed: the main menu (MAC-05), because pywebview makes it before Apex adds to it. The kinds of processor (MAC-06), because a Mac has only these two and the build should stop on any other.

# Corrected in 1.2.10

These come from two reviews of 1.2.9. The tests are in `tests/test_review_1210.py`, and the answer to each point is in `docs/REVIEW-1.2.10.md`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Cash Flow Forecast, link between PCs, build notes | The corrections of the 1.2.8 of 28-Dec-2026 with the forecast were missing, as 1.2.9 was built on another 1.2.8 | They are back, with their tests in `tests/test_review_128.py` |
| 2 | Letters, Delivery Challan | A character that the heading font does not have, such as the rupee sign, printed as a grey box | It is taken from the body font |
| 3 | Delivery Challan | No state, no place of supply, and no address of the customer when delivered elsewhere | All three are printed |
| 4 | Work Measurement | Of two lines of a work order for the same line of the sales order, only the larger was counted, also when they were two floors | They add up when they are together not more than the sales order has |
| 5 | Delivery Challan | It could be cancelled while its inspection request was live | Refused, with the number of the request. Allowed when all of it was rejected |
| 6 | Challans pending inspection | A rejected challan never left the list. One covered in part left it at once | Listed while a quantity is not covered |
| 7 | Tax Invoice, RA Bill, Quotation, Proforma Invoice, Credit Note, Debit Note, Statement | A large amount broke over two lines | The column is made wider, or the figure smaller |
| 8 | Print options of letters about people | A user without the right to these letters could read and change them | The same right as for the letter |
| 9 | Letters of a second company | The registered office of the first company was printed. Saving the Letterhead page removed the second office | The office of the company of the letter. The other offices stay |
| 10 | Credit Note | "because of a goods returned" | "because of: goods returned" |
| 11 | Sales Order, Work Order, Delivery Challan, Statement | Long texts ran out of their place | The place grows. At the foot of the Statement the name is shortened |
| 12 | Inspection request | It could be dated before its challan | Refused |
| 13 | Tax Invoice, RA Bill, older measurements | Two headings "Terms". No name of the customer on older sheets | One heading. The name is printed |
| 14 | Inspection result | A corrected result could accept material that a second request had offered again, so it was accepted twice | Refused |
| 15 | Inspection result | "Accepted with comments" was taken when every item was rejected | Refused |
| 16 | Print Options | A page opened before the options changed brought the old ones back when it was saved | The options change in their own step only |

# Corrected in 1.2.9

The tests are in `tests/test_print_129.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Letters | "Bank details are given in the invoice", "terms are as given in the offer" and "as per the terms of the order" sent the reader to another document | Each letter states its own terms and bank account |
| 2 | Six letters | They named VijethaArc Synergies, not the full legal name | The legal name from Settings |
| 3 | Letters | An emptied greeting or closing came back after saving | It stays empty |
| 4 | Request for refund of EMD | The bank account had to be typed | It comes from Settings |
| 5 | Bank details | "Print on Quotation" also removed the bank account from tax invoices | Each document has its own option |
| 6 | Proforma Invoice | The box and the payment term could show different advances | One figure |
| 7 | Sales Order, retention | "Released as per the customer PO" | "Released after completion and the defect liability period" |
| 8 | Work Measurement | It listed the lines of the work order only, so the balance of the sales order could not be seen | It lists the lines of the sales order |

# Corrected in 1.2.8

The tests are in `tests/test_print_128.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | All printed documents and letters | The CIN was not printed | Printed. It has a box in Settings |
| 2 | Work Order | It kept the words of a purchase order, and printed the delay penalty twice | The words of a subcontract. The penalty once |
| 3 | Letterhead | The registered office was headed "Telangana" | Registered office |
| 4 | Work Measurement | A long site name was cut off. The quantity was headed "Accepted" | The name in full. The heading is Measured |
| 5 | Debit Note | The HSN code broke onto two lines | One line |

# Corrected in 1.2.7

These come from an outside review of 1.2.6. The tests are in `tests/test_review_127.py`, and the answer to each point is in `docs/REVIEW-1.2.7.md`.

| No. | Where | What went wrong | Now |
|---|---|---|---|
| 1 | Settings, Rules & Limits | A lowest margin of 150% was accepted. The second margin setting, for vendor POs and exceptions, also took -5 when it was sent without the page | Both must be from 0 to 100 |
| 2 | Site expenses paid by the Company | A purpose of 274 characters could be refused with "Note is too long. The limit is 300 characters", though the page has no Note | Names Purpose and the characters that fit |
| 3 | Analytics | With a lowest margin of 0, the line was drawn at 15% | Drawn at 0 |

# Changed in 1.2.6

These make Apex faster and change no result. The tests are in `tests/test_review_126.py`.

| No. | Where | What was slow | Now |
|---|---|---|---|
| 1 | My Desk, search, purchase overview | One screen asked for the same documents many times, and each time all of them were copied | The steps that only read copy each kind once (`READS` in `trade/host.py`). A test checks that none of them changes what it read |
| 2 | My Desk, search | A folder listed for the first time under another name counted as a change, so what was worked out a moment before was thrown away | Counts as a change only when the files differ |
| 3 | Main PC | Each signed-in person had a copy of all documents in memory | One copy for each folder. It goes when the last window is closed |

# Changed in 1.2.5

These make Apex faster and change no result. The tests are in `tests/test_review_125.py`.

| No. | Where | What was slow | Now |
|---|---|---|---|
| 1 | Opening the desk | About 3 MB of program files were sent at each opening. The instruction to keep them for a day was replaced by a later step | Kept by the browser. The address has the version, so an update is fetched at once |
| 2 | Home page | All posted bills were read again for each vendor with tax details to verify | Read once |
| 3 | Home page | Every line of every quotation was read | Only the lines of the quotations that count |
| 4 | Forecast, lists of work to bill | The same quantities and rates were worked out from text thousands of times | The last 8,192 are remembered |
| 5 | Tests | Tests with a server used one port, so they failed when run side by side | A port for each test process |

# Changed in 1.2.4

These come from an outside review of 1.2.3. The tests are in `tests/test_review_124.py`, and the answer to each of its 16 points is in `REVIEW-1.2.4.md`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Settings, Rules & Limits | An approval limit that was cleared, or typed as text or below 0, was saved as 0, which means no limit | Refused. The limit stays |
| 2 | Site Expenses | One bill could be entered twice with a dot or a space more in the payee or bill number | Refused |
| 3 | Cash Flow Forecast, project page | A credit note for a rate difference was shown as work still to bill | Not shown |
| 4 | Cash Flow Forecast | A deduction reversed this month moved the tax due from last month to the next month | It stays in this month |
| 5 | Users | A username could have letters of another script that look the same | Only A to Z, numbers, dots and underscores for a new one |
| 6 | Sales order, editor | A percentage or paper size that held page code would have been shown as code | Shown as text |
| 7 | Subcontractors | "Billed" was after debit notes and did not say so. Links to projects were shown with Projects disabled, and were refused | The heading says so. The name is shown without a link |
| 8 | Users | The note on the Admin role said that it holds all rights | It names what it cannot do |
| 9 | Release of retention | An entry for more than is held would have stopped with a technical message | Refused with the amounts |

# Changed in 1.2.3

Decided by the Owner after the review of 1.2.0. The tests are in `tests/test_review_123.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Site Expenses | A Project Manager could approve an expense of any amount | From the limit in Rules & Limits, only the Owner or an Admin approves it |

# Changed in 1.2.2

Decided by the Owner after the review of 1.2.0. The tests are in `tests/test_review_122.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Work Measurement | A measurement could be cancelled after its work was billed, so an RA bill stayed payable without measured work | Refused until the RA bill is cancelled |

# Bugs found and fixed while making 1.2.1

These come from a review of the whole of 1.2.0 on 28 December 2026. Each has a test in `tests/test_review_121.py`, which fails on 1.2.0. The review is in `REVIEW-1.2.1.md`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Work Orders, Vendor Bills | An amendment could change an issued work order to Purchase of Material. The next save of a booked RA bill then dropped its retention, and the amount became payable | Refused once the order was issued |
| 2 | Subcontractors | A PO amended into a work order did not show on the Subcontractors page or in the project figures | It shows |
| 3 | Work Measurement | Installation of a product marked Serial numbers: Yes could not be measured. It asked for serial numbers | Serial numbers are asked for material only |
| 4 | Work Orders | Retention typed as text, such as "five", was saved as 0% | Refused. 5 and 5% are accepted |
| 5 | Vendor Bills | An RA bill could hold less retention than its work order without approval | It needs approval, and the reason is shown |
| 6 | Vendor Bills | Selecting another work order on a draft kept the retention of the first | It is worked out again |
| 7 | Site Expenses | With more than 30 files an error was shown, but the expense was saved or posted. A second attempt entered it twice | Refused before anything is saved |
| 8 | Site Expenses | One bill could be entered twice when the Company paid it, or once by the Company and once by an employee | Refused when payee, bill number and amount are the same |
| 9 | Site Expenses, Payments | An Admin could approve the payment that reimburses their own expenses | Another person must approve it |
| 10 | Site Expenses | Project Managers and Site Engineers saw links to payments they may not open | Plain text for them |
| 11 | Payables | The report on an earlier date counted retention released after that date | Only releases up to that date |
| 12 | Accounts | A release after a change of the subcontractor's class went to the earlier payable account. A vendor that became a subcontractor kept its open bills under vendors | All open amounts are under the present class |
| 13 | Subcontractors | Unadjusted advances of a project was always 0 | The advances of its subcontractors |
| 14 | Cash Flow Forecast | Opening balances of customers and vendors were left out | In the first week |
| 15 | Subcontractors, Projects | A few paise of rounding showed as measured work not billed. Closing a project did not name its pending expenses | Up to one rupee is ignored. They are named |
| 16 | Papers, entries, messages | A work order was printed with Terms Of Purchase, a measurement with GRN in the footer, and the email said Purchase Order. The entry of a release or an expense had no link to its document | The words of a work order. The link is there |

# Found and corrected while making 1.2.0

These were found by the tests and the review of the new work before it was released. The tests are in `tests/test_subcon.py`, `tests/test_expense.py` and `tests/test_window.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Debit notes on a subcontractor's bill | A debit note above the amount payable, issued while retention was held, would leave the bill and the accounts with different balances after the release | The retention is released first |
| 2 | Work orders | Installation given to a subcontractor would count as material bought, so the material seemed ordered | It is kept apart from the material |
| 3 | Subcontractor bills | A new draft could carry its own release of retention | Only Release Retention adds one |
| 4 | Subcontractor bills | Two drafts of one work order took the same RA bill number. A changed taxable value kept the earlier retention | The number is given when the bill is booked. The retention is worked out again |
| 5 | Cash Flow Forecast | It took 5 seconds with the records of several years. An advance already received or paid was counted again | Under 1 second. Advances are deducted |
| 6 | Subcontractors | Work orders from before 0.4 showed buttons that do not apply to them | The buttons are left out |

# Changed in 1.1.2

Decided by the Owner after the review of 1.1.0. The tests are in `tests/test_review_112.py`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | RA Bills | An earlier RA bill could be cancelled while a later one still counted its quantities, recovery and retention | Only the latest issued RA bill of an order can be cancelled |
| 2 | Invoices, RA Bills, Credit Notes | The IRN, acknowledgement and QR code were refused after the month was closed | They are accepted. The entry posted in the closed month stays as it is |

# Bugs found and fixed while making 1.1.1

These come from a review of the whole of 1.1.0 on 28 December 2026. Each has a test in `tests/test_review_111.py`, which fails on 1.1.0. The review is in `REVIEW-1.1.1.md`.

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | Accounts | A cancellation is saved first and posted next. If the PC stopped between the two, the entry stayed in the accounts. The next start, Try Again and Month-End Closing did not find it. The same applied to an IRN entered at that moment | Every change to a document is seen at the next start, and posted. One that was missed earlier is posted at the first start of 1.1.1 |
| 2 | RA Bills | The PDF of an issued RA bill was calculated again at each print, with the later RA bills of the order counted as previous ones | It prints as it was issued |
| 3 | Search, Home | Projects and tasks still showed when the Projects or Team Work module was disabled | They are left out |
| 4 | Receipts, Vendor Payments, Vendor Bills, Debit Notes, GRNs, Delivery Challans | Future dates were accepted. Receipts and vendor payments with no date were posted with a blank date, so no period report had them | A full date, not after today. A debit note is not dated before the vendor's invoice, or a delivery before its challan |
| 5 | Vendor Bills | A request could change the account head or service line of a booked bill. It was posted again and the bill went back for approval | Refused, like the other figures of a booked bill |
| 6 | Quotations, Sales Orders, Proformas, Invoices, Receipts, Vendor Bills, Vendor Payments, quotations from a lead or tender | Choosing a customer by name left the state as our own, so one in another state got CGST and SGST in place of IGST. Choosing a second name kept the address, GSTIN and link of the first, and a receipt could be posted to that party. A receipt for one customer was accepted on the sales order of another | The name brings the details of its own record, and nothing of the one before stays. The order must be of the same customer |
| 7 | Quotations, Orders, Bills, RA Bills | A slow answer could replace the totals of a later change, or of another document, on the screen. The saved figures were correct | A late answer is left out |
| 8 | Bank Reconciliation, Ledger | Matches were looked for among the oldest 300 entries only, and the counts stopped at 200 and 300. The Excel of a ledger cut at 5,000 lines did not say so | All entries are looked at, nearest date first. The page and the Excel say what is left out |
| 9 | Tools, tests, upgrade | `tools/package.py` made a zip without the .bat files when run from an unzipped source, and one test failed there. `tools/layout.py` had the version typed in. An upgrade stopped by a full disk could show another error | The files are found in both places, or no zip is made. The version is read. The real error is shown |

# Bugs found and fixed while making 1.0.11

These come from a deep review of 1.0.10 on 27 December 2026. Each has a test in `tests/test_review_1010.py`, `tests/test_deep_forms.py` or `tests/test_deep_inputs.py`.

## Accounts and GST

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 1 | GST Sales Register, HSN Summary | For an RA bill of an order with an overall discount, the discount was deducted twice. The register showed less taxable value and GST than was billed. The accounts and the RA bill total were correct | The three agree with the bill and the accounts |
| 2 | All documents | A quantity or rate typed as "Rs. 500" or with a rupee sign counted on the document but as nil in the project and the accounts | Read in the same way in both |
| 3 | Receipts, Vendor Payments | An older page could reverse a receipt or payment in the accounts while its document stayed Received or Paid. It could also record a receipt against an invoice without a receipt document | Refused, with the page to use |
| 4 | Refund of advance | The refund was recorded against the oldest advance, even one already used on an invoice. The refunded advance still showed as available | Apex records which advance each invoice, RA bill and refund uses |
| 5 | Refund of advance | GST was reversed on all advances in proportion, not on the refunded one | GST is reversed on the refunded advance only |
| 6 | Refund of advance | For up to one second after a refund, another PC could use the same advance | The balance is read again after each refund |
| 7 | Receipts | Cancelling a receipt with a GST voucher changed the GST figures of its earlier month | The earlier month stays. The reversal is in the month of cancellation |
| 8 | Receipts | A mobilisation receipt could be cancelled after an RA bill had recovered part of it | Refused until the RA bill is cancelled |
| 9 | RA Bills | An RA bill could be cancelled after a final RA bill had claimed its retention, so the retention in the accounts went below nil | Refused, with the number of the final bill |
| 10 | RA Bills | The final RA bill claimed retention that a credit note had already covered | Only the retention still held is claimed |
| 11 | Tax Invoice | The same advance listed twice on an invoice used the first amount twice | Each amount is used once |
| 12 | Vendor Payments, Receipts | Up to 50 paise more than the balance could be allocated to a bill, so the ledger differed from the bill | Allocation stops at the balance |
| 13 | Payables | A balance below 50 paise showed as nil, but the ledger still had it | The balance shows. The bill still counts as Paid |
| 14 | Vendor Bills | A bill without a PO could be saved with no service line and was posted to IT & ELV | The service line must be selected, unless the head belongs to the whole company |
| 15 | Vendor Bills | A bill with an account head that is not in the chart of accounts was saved but not posted | Refused when saving |
| 16 | Retention & Advance Ledger | Retention covered by a credit note still showed as held | It agrees with the accounts |
| 17 | Order Book, order lines | With an overall discount, Billed and Balance To Bill were too high | The discount is shared by the lines |
| 18 | Order Book | Cancelled and closed orders showed a balance to bill, and cancelled orders were in the totals | No balance to bill. Cancelled orders are not in the totals |

## Records and settings

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 19 | All documents | A damaged request could change the name of the person who created a document or its status history, or mark it as made by a newer Apex so that it disappeared from the lists | Apex keeps these itself and ignores what is sent |
| 20 | Sales Orders | A new order made from a copy could share its line numbers with the first order, and was then not posted | Each order has its own line numbers |
| 21 | Company & Branding | The company could be saved without a name or code, with an invalid GSTIN, or removed while it had documents | Refused, with the reason |
| 22 | Terms, Settings | A damaged list of terms or an empty number stopped every new quotation from opening | Refused, or the default is used |
| 23 | All forms | About 25 kinds of damaged or incomplete request gave "An error occurred" | A plain message, and nothing is changed |

## Screens

| No. | Where | What was wrong | Now |
|---|---|---|---|
| 24 | PDF window | The bar with the file name, Save a copy and Close was squeezed to a thin strip | It shows in full |
| 25 | PDF | A very long address gave "An error occurred" | The message names the cause |
| 26 | Billing | The message on billing above the order could show a negative balance | It shows 0 |
