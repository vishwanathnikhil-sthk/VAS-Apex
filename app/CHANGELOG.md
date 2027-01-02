# What's new in Apex

## 2.0.0, 2-Jan-2027: one line from the lead to the profit

**Modules.** Twelve modules in the order of a job: Tasks, Sales, Design And Pricing, Projects, Purchase And Material, Subcontracting, Billing And Collections, Accounts, Insights, Master Data, Office, Settings. Each has an Overview page with its steps, what needs attention and its KPIs.
**Home.** Similar work is one line, and opens into its items. The five most urgent lines show first.
**Tasks.** A module of its own for all activities: tasks, follow-ups, approvals, team, recurring work and templates. Apex gives a task to the person with the next step.
**Before the order.** Opportunity, design consulting (optional), final BOQ with versions, RFQs to several vendors with rounds and a comparison, price lock, margin decision, quotation. A step that is skipped is written down.
**Purchase.** From the lines of an order, from a request, or directly for stock or the office. Delivery tracking, central and site stores, oldest stock out first, transfers, and surplus back to the store. A second person checks a new vendor, and changed bank details.
**Projects.** Line status from delivered to commissioned, attendance, site sheet, kick-off and handover records, and the profit of one project on one page.
**Subcontracting.** Bills step by step, and what we paid for a subcontractor is recovered from the next bill.
**Billing.** Payment stages, Ready To Bill, and follow-up of overdue bills by the Accountant and the seller.
**Accounts.** Site cash advances, and Copy To Tally with the same voucher numbers.
**Insights.** Twelve processes with an owner, time limits and 26 KPIs, exceptions, and a monthly review.
**OneDrive.** Everyone works at once, from anywhere. Every PC has its own copy, and the files in OneDrive are locked with an office key.
**Two PCs at once.** One vendor bill that was entered on two PCs, one number that was given twice, and stock that was issued twice are listed under Settings, PCs, Changed On Two PCs, for a person to correct.
**Records.** The layout is changed. A backup is made first. Install this version on every PC, and read README.txt: the records go into a new OneDrive folder.

## 1.4.10, 31-Dec-2026: corrections from an outside review

**Unsaved work.** What you type while a document is being saved stays. Until now the answer of the save took its place, and terms typed after a save could be lost. A half filled form in Projects and Accounts asks also when you open another page there.
**Buttons.** Two presses on Issue, Cancel or Approve count once.
**Approvals.** An approval ends when the company, the reverse charge or the retention is changed after it.
**GST.** The refund of an advance takes its GST back also when a bill used an advance from a credit note. A credit note for a rate no longer lowers the quantity in the HSN summary. A posted vendor bill keeps its reverse charge when the vendor's rate is changed.
**Credit notes.** Several credit notes of one bill come to the bill, and not to a rupee more.
**Closing a project.** An open snag, task or variation order stops it also after handover. So does a received PO that has no vendor bill: enter the bill, or close the order.
**Import.** An Excel error such as #REF! gives a message. A GST rate merged over several rows is the rate of each. Bank lines of a closed month are not matched.
**Rights.** The preview of a bill or a PO needs the right to see it. The purchase overview shows only the steps a person may see.
**Products.** Models such as NA or Standard no longer make two products one.
**Pages.** Bank Reconciliation shows the difference. Removing a planned cash item asks first. Ctrl+S saves on challans, goods receipts, inspection requests, debit notes and projects.
**Link between PCs.** A slow PC no longer keeps the main PC busy. Closing Apex does not wait when the main PC is off. Install this version on every PC.
**Records.** Their layout is not changed. docs/REVIEW-1.4.9.md answers the points of the review.

## 1.4.9, 30-Dec-2026: corrections from an outside review

**Cancelling an order.** An order with a bill that is credited only in part is no longer cancelled. Credit the bill in full, or close the order.
**Save.** Two quick presses on Save make one document.
**Deductions.** Retention, advance recovery and TDS on a sales order and an RA bill must be from 0 to 100%.
**Checks.** On an invoice and a credit note, a press on a message goes to the field, and the field has a red outline. The date is named as needed on every document. A PO at a loss is a warning, because it can be saved.
**Unsaved work.** A challan, goods receipt, inspection request, debit note or letter with changes asks before an order or another document opens. Saving one document keeps the draft of another.
**Date boxes.** Alt and the down arrow open the calendar.
**Records in OneDrive.** When OneDrive makes two copies of the note of one PC, the later one counts also within the same second.
**Records.** Their layout is not changed. docs/REVIEW-1.4.8.md answers each point of the review.

## 1.4.8, 30-Dec-2026: a Checks box on every order page

**Checks.** Quotation, sales order, vendor quotation, vendor PO, proforma, tax invoice and credit note each have a Checks box, like PO Checks. It shows what is needed before saving (for a quotation, before sending), what is needed before issue, and what to check. The fields it names have a red outline. Click a message to go to its field.
**PO Checks.** The table of margin and quantity stays as it was.
**Records.** Their layout is not changed.

## 1.4.7, 30-Dec-2026: discounts when a document is made from another

**Discount in rupees on an order.** Each bill of the order has its part of the discount, and all bills together have it once. Each bill had the whole discount until now. Look once at orders that have such a discount and are billed in part: their next bill gets only what is left of it.
**Credit notes.** A credit note has the discount and the rounding of its invoice, so one for the whole invoice has the same total. One for a part has that part.
**RA bills.** A rate has more than two decimals when the order's value needs it, so the bills come to the order. An order with an RA bill already goes on with its rate.
**Records in OneDrive.** When a person opens the records on a PC before the last file has arrived, what is in that file is listed in Set Aside. It could be left out without a word until now. Install this version on every PC.
**Small ones.** A discount in rupees on one line follows the quantity on a draft bill and a credit note. A date after the year 9999 gives no error.
**Records.** Their layout is not changed. docs/REVIEW-1.4.6.md answers each point of the review.

## 1.4.6, 30-Dec-2026: corrections from an outside review

**GST report.** A credit note to an unregistered customer lowers the sales to unregistered customers. Invoices above Rs 1,00,000 to unregistered customers in other states are listed one by one.
**TDS.** A credit note on a bill that is paid no longer raises the value on which TDS is cut. TDS taken back on a bill of last year is not counted in this year.
**Names in another script.** Two customers, vendors or products whose names are in Telugu, Hindi or another script are no longer taken for one.
**Projects.** A project does not close while a vendor bill waits for approval. An advance that is being refunded cannot be used on a bill.
**Import of an item list.** Words such as NA in the GST column give the usual rate and a warning. They gave 0% until now.
**Comments.** In the workspace of another person, only comments on pages that you may open are shown.
**Window.** An older WebView2 keeps find, print and reload. The title bar buttons are there when the records in OneDrive become free while Apex waits.
**Records.** Their layout is not changed. docs/REVIEW-1.4.5.md answers each point of the review.

## 1.4.5, 30-Dec-2026: corrections from an outside review

**E-invoice under reverse charge.** The file states the tax for each item and in total, and leaves it out of the values. A customer in another state has IGST. Try the first such file on the portal's trial site.
**Import of customers, vendors and products.** Each row is checked like one that is typed. Rows that are left out are listed with the reason, and what a colleague saves meanwhile stays.
**Notes on a customer.** Customers whose long names begin alike, or whose names are in another script, no longer share their notes.
**Records in OneDrive.** When Apex closes and a photo or PDF could not be sent, it says so.
**Small ones.** Two people cannot pay the same bill at the same moment. A journal cannot be reversed on a day to come. The same product at two costs keeps both in a quotation. The layout of the records is not changed. docs/REVIEW-1.4.4.md answers each point of the review.

## 1.4.4, 30-Dec-2026: corrections from an outside review

**TDS on goods.** Only the Owner or an Admin can set whether TDS on purchase of goods applies. It is one setting for the whole company.
**Records in OneDrive.** A PC stops for another one on the network only when that one proves that it has the folder. Install this version on every PC. Apex closes the records before it copies them to OneDrive, and a step that fails leaves the folder empty and the PC as it was. Papers of a PC whose work was not taken over go to Set Aside.
**PCs.** When 20 PCs wait for approval, the next one is told so. Clear The List empties the list.
**Accounts.** When a bill that used an advance is cancelled in a later month, GSTR-1 shows less adjusted, not a new advance received. A closed month uses no number of a vendor bill, payment, challan or debit note. Notes and the reference of a paid payment can be changed while its bill is disputed. A bank line cannot be matched with a cancelled receipt or a draft payment.
**Small ones.** Invoices, RA bills and credit notes are opened only as what they are. A Site Engineer comments only on their own expenses. The layout of the records is not changed. docs/REVIEW-1.4.3.md answers each point of the review.

## 1.4.3, 30-Dec-2026: corrections from an outside review

**Only the Owner reopens.** A won or lost quotation, a closed sales order and a closed vendor PO can be reopened by the Owner only, as the list of rights says. An Admin could do it too until now.
**A removed PC stays out.** With records in OneDrive, once a PC has been removed, a PC that is new to the office waits until the Owner or an Admin approves it under PCs. The PCs in the list go on as before.
**Accounts.** A payment uses the advance of its own project first. An advance that was cancelled in the same period is not in GSTR-1. Retention and credit notes go to the nearest paisa. Bills of a closed month stay as they are after an upgrade. The forecast takes advances off without their GST, so it shows a little more to come in, and to go out, than before.
**Records in OneDrive.** A photo or PDF that was open is sent with the next round. A damaged file in the folder no longer stops every PC. Set Aside lists only what was not sent. A change that fails leaves the PC as it was.
**Restoring.** When a PDF is open while a backup is restored, Apex says that the records are restored and which files are not.
**Small ones.** Limits on the office link, serial numbers and units with special signs, inspection requests with a wrong date, checklists that were changed meanwhile, and downloads on a Mac. The layout of the records is not changed. docs/REVIEW-1.4.2.md answers each point of the review.

## 1.4.2, 30-Dec-2026: more corrections of records in OneDrive

**Being told.** When work of a PC was put in Set Aside and another PC had the records by then, the first PC did not say so until it opened the records itself. Now it says so within seconds.
**OneDrive a second time.** An office that went back to a main PC and later put its records in OneDrive again could find the other PCs waiting for records that never come. They go on now.
**Safer sending.** Whatever goes wrong with one sending, the next one is tried. Another PC on the network that has the records is noticed also while the OneDrive folder cannot be read. Work that a very slow request saved after the last sending goes to Set Aside. Large records are sent every 15 minutes at least.
**Small ones.** A PDF that is open in a reader no longer keeps the records from opening. The daily backup in OneDrive and the one in the second place no longer stop each other.
**With a main PC** nothing else changes, and the layout of the records is not changed. docs/BUGS-FIXED.md has the list.

## 1.4.1, 30-Dec-2026: corrections of records in OneDrive

**Records in OneDrive.** A write-protected photo or paper no longer stops being sent. A damaged document no longer stops the list for Set Aside: it is named in it. A damaged or far too large file of records is refused before it fills the disk. A folder with its own icon on a Mac counts as empty.
**Building on a Mac.** When Xcode on that Mac does not work, the build uses Apple's Command Line Tools instead, or says what to do. A failed build speaks of the internet only when that can be the reason.
**Everything else** is as in 1.4.0, and the layout of the records is not changed. docs/BUGS-FIXED.md has the list.

## 1.4.0, 29-Dec-2026: records in OneDrive, without a main PC

**Records In OneDrive.** The records can now be in a OneDrive folder that every PC has, so no PC has to stay on. One PC at a time has them open, and the others on the office network work through it. When it closes Apex, the next one goes on by itself. README.txt has the steps under Records in OneDrive.
**How they are kept safe.** The database is never worked in inside OneDrive, because that would damage it. Whole, checked copies are sent about every 3 minutes and at the end. A copy that has not fully arrived is not used. No PC takes the records from another by itself: a person decides. Work that could not go into the records is put in the folder Set Aside, with a list.
**PCs.** A PC that has the folder needs no join code. A PC that was removed stays out until an Admin selects Allow again.
**After a power cut** Apex no longer mistakes another Apex on the same port for its own record keeper.
**With a main PC** everything works as before, and that remains the choice for an office that wants it. The layout of the records is not changed.

## 1.3.2, 29-Dec-2026: build on Windows or on a Mac

**One package, both kinds of computer.** BUILD.bat makes the Windows program on a Windows PC. The new BUILD-MAC.command makes the Mac program on a Mac, for Apple silicon or Intel, whichever that Mac has. HOW TO BUILD.txt has the steps for each.
**On GitHub.** Actions, Build Apex builds all three at once. It takes the place of Mac Versions.
**The program itself** is as in 1.3.1.

## 1.3.1, 29-Dec-2026: corrections on a Mac

**Saving a file.** When the older file could not be replaced, Apex closed by itself. Now it says so and remains open. It also says when a file cannot be saved for another reason, such as a full disk.
**Close Apex On This Mac.** When the records could not be closed, the window stopped looking after them. Now it goes on, as before the menu was used.
**Small ones.** The window opens with its Edit menu also when the Mac's screen is off. The main PC is still looked for when the Mac cannot list its network cards. The helper that keeps the Mac awake is put away fully.
**On Windows** nothing changes, and the layout of the records is not changed. docs/BUGS-FIXED.md has the list.

## 1.3.0, 29-Dec-2026: Apex on a Mac

**Two versions for the Mac.** One is for Apple silicon and one for Intel processors. They need macOS 13.3 or newer. A Mac can be the main PC or join one, and works together with Windows PCs. README-MAC.txt says how to install it.
**What is as on a Mac.** The window has the Mac's own title bar and menus, and a file is saved through the Mac's own save box. The Tools menu has Apex Practice, Apex Setup and Close Apex On This Mac.
**How they are built.** GitHub builds both on its own Macs: Actions, Mac Versions, Run workflow. HOW TO BUILD.txt has the steps.
**On Windows** nothing changes, except two sentences under Help and PCs that now also speak of a Mac. The layout of the records is not changed. The program is not signed with Apple yet, so a Mac asks once for each version.

## 1.2.10, 28-Dec-2026: Corrections from two reviews of 1.2.9

**The other 1.2.8.** Two versions were called 1.2.8. 1.2.9 was built on the one with the new print wording, so the corrections of the other were missing. They are back. In the Cash Flow Forecast, an advance already received comes off measured work too. A PC that was removed gets the same refusal as one with a wrong join code. The build instructions name Python 3.13 and 3.14.
**Rupee sign.** It prints in the subject and title of a letter and in the customer's name on a Delivery Challan. Before, a grey box could print there.
**Delivery Challan.** It prints the state of the customer and the place of supply again, and the customer's own address when the goods go elsewhere.
**Work Measurement.** When a work order splits one line of the Sales Order by floor or area, the measured quantities add up. This is so when the split quantities together are not more than the Sales Order has. If they are more, they are taken as steps of the same work, such as fixing and finishing, and the larger one counts, as before.
**Inspection requests.** A challan cannot be cancelled while its material is on an inspection request, unless all of it was rejected. Correcting a result cannot accept the same material twice. The overall result cannot be "Accepted with comments" when every item is rejected. A request cannot be dated before its challan. The list of pending challans shows those with a quantity that no request covers.
**Print Options.** A page that was open before the options were changed no longer brings the old ones back when it is saved. The options of a letter about a person are open to the Owner and Admin only, like the letter.
**Large amounts.** They stay on one line on the Tax Invoice, RA Bill, Quotation, Proforma Invoice, Credit Note, Debit Note and Statement of Account.
**Letters.** A letter of a second company prints the address and contacts of that company. Saving the Letterhead page keeps the other offices.
**Smaller corrections.** Long names and numbers stay in their place on the Sales Order, Work Order, Delivery Challan and Statement. The reason on a Credit Note reads correctly. A Tax Invoice and an RA Bill have one heading "Terms". Measurements made before 1.2.9 print the customer's name.

The answer to each point of the reviews is in docs/REVIEW-1.2.10.md. No amount in the accounts changes. The layout of the records is not changed.

## 1.2.9, 28-Dec-2026: New prints for every document, two letterheads, inspection requests

**New prints.** Every document has a new layout of its own: Quotation, Sales Order, Purchase Order, Work Order, Proforma Invoice, Tax Invoice, Credit Note, RA Bill, Payment Receipt, Receipt Voucher, Delivery Challan, Goods Received Note, Work Measurement, Debit Note and Statement of Account. The colours have one meaning in all of them: orange for the number and the main amount, maroon for bands and lines, and grey and black for the rest.
**Section totals.** The total of a section prints below its last item, on a line of its own. In an RA Bill the line shows the previous, this bill and to date amounts.
**Print Options.** Each document has them, under More or on its page: bank account, summary, notes box, place to sign, Make and Model in one or two columns, and others. The standard for all documents is under Settings, Documents & PDF Defaults, Optional Parts of Each Document. An issued document can have its print options changed too, since no figure changes.
**Proforma Invoice.** The "Please pay the advance" box prints only when it is selected. Its amount and the payment term always agree.
**Letterheads.** There are two formats. Format 1 is the standard, and any letter can have format 2.
**Letters.** A new letter asks what it should contain. No letter points to another document for its terms, bank account or warranty: it states them. The full legal name of the Company is used in all of them. The greeting and the closing can be left empty.
**Work Measurement.** Each item belongs to a line of the Sales Order. The sheet shows the quantity ordered, measured before, this time, to date and the balance, and the location. The work order and the RA bills of the subcontractor work as before. New measurements are numbered VA/WM.
**Material Inspection Request.** This is a new document, under Sales, Orders & delivery. It is raised from an issued delivery challan and numbered VA/MIR. The result is entered item by item from the signed copy. Rejected material can be offered again.
**Settings.** "Print on Quotation" beside the bank details is replaced by the bank account option of each document. The saved print sizes and the "Show ₹" setting start again from the new standard, because they were made for the old layouts.

A document that was issued earlier prints in the new layout when its PDF is made again. No amount changes. The layout of the records is not changed.

## 1.2.8, 28-Dec-2026: Printed documents and letters

**CIN.** Every document and the letterhead print the Corporate Identity Number, as section 12(3)(c) of the Companies Act requires. It has a box under Settings, Company & Branding. The Act also asks for the telephone number and email of the Company, so enter those on the same page.
**Work Order.** It prints in the words of a subcontract: Subcontractor, Site of Work, Completion Schedule and Subcontractor Acceptance. The delay penalty prints once. Make and Model are left out when no line has them.
**Letterhead.** The address is headed Registered office. Earlier it was headed with the name of the state.
**Work Measurement.** The column is Measured, and the name of the site prints in full.
**Debit Note.** The HSN code stays on one line.

A document that was issued earlier prints with these corrections when its PDF is made again. No amount changes. The layout of the records is not changed.

## 1.2.7, 28-Dec-2026: Corrections from an outside review

**Lowest margin.** Under Settings, Rules & Limits, a margin above 100% is refused. If one is saved already, the Owner must correct it before other settings on that page can be saved.
**Site expenses paid by the Company.** When the purpose is too long, the message names Purpose and says how many characters fit with the payee and the bill number.
**Analytics.** A lowest margin of 0 is shown as 0, not as 15%.

The answer to each point of the review is in docs/REVIEW-1.2.7.md. The layout of the records is not changed.

## 1.2.6, 28-Dec-2026: Faster My Desk and search, less memory

Nothing works in a different way, and no figure changes.

**My Desk, search and the lists.** They read each kind of document once for one screen. With several years of records, My Desk and search take about a third to a half of the time after a change, and much less when nothing has changed.
**Memory of the main PC.** The documents are kept in memory once for everybody, not once for each person who is signed in.

The layout of the records is not changed.

## 1.2.5, 28-Dec-2026: Faster opening and home page

Nothing works in a different way, and no figure changes.

**Opening.** The program files are kept by the browser until the next version, so other computers open Apex with less traffic. Pages, records and documents are still never kept.
**Home page and Cash Flow Forecast.** They take less time when there are many vendor bills and quotations.

The layout of the records is not changed.

## 1.2.4, 28-Dec-2026: Corrections after an outside review

**Approval limits.** A limit that is cleared on Settings, Rules & Limits is refused. Before, it was saved as 0, which means no limit. Enter 0 when no limit is wanted.
**Site Expenses.** The check for a bill entered twice no longer depends on capitals, spaces or punctuation in the payee and bill number.
**Figures.** A credit note for a rate difference is no longer shown as work to bill, in the Cash Flow Forecast and on the project page. Tax due from last month stays in this month when a deduction of this month is reversed.
**Subcontractors.** The billed amount is named "Billed, less debit notes". With Projects disabled, the names of projects are shown without a link.
**Users.** A new username can have only the letters A to Z, numbers, dots and underscores. Usernames that exist go on working.

The answer to each point of the review is in docs/REVIEW-1.2.4.md. The layout of the records is not changed.

## 1.2.3, 28-Dec-2026: A limit for approving site expenses

**Site Expenses.** An expense paid by an employee is approved by the Owner or an Admin when it is Rs. 1,00,000 or more. Below that, a Project Manager can approve it as before. The amount is set under Settings, Rules & Limits, "Site expenses of employees from". 0 means no limit.
Expenses that were approved earlier stay approved. Those that are pending follow the limit.

The layout of the records is not changed.

## 1.2.2, 28-Dec-2026: Cancelling a work measurement

**Work measurements.** A measurement whose work is already billed can no longer be cancelled. Cancel the RA bill first, then the measurement. The message names the bills. Work that is not billed yet, and goods received notes of material, are cancelled as before.

The layout of the records is not changed.

## 1.2.1, 28-Dec-2026: Review of 1.2.0

**Work orders.** An issued work order can no longer be changed to a purchase of material, which made the retention on its RA bills payable at once. A PO amended into a work order now shows on the Subcontractors page. The installation of a product with serial numbers can be measured.
**Retention.** A percentage that is not a number is refused. An RA bill that holds less than its work order says needs approval, with the reason shown. Selecting another work order on a draft bill brings the retention of that order. After a change of the subcontractor's class, a release goes to the right account.
**Site Expenses.** One bill is entered once, whether the Company or an employee paid it. Too many files are refused before anything is saved. An Admin cannot approve the payment that reimburses their own expenses. Closing a project names the expenses that are pending approval.
**Figures.** Payables on an earlier date leave out later releases. The forecast includes opening balances of customers and vendors. The project page shows the advances of its subcontractors. A difference of up to one rupee is no longer shown as work to bill.

The full list is in docs/BUGS-FIXED.md, and the review, with what to look at after the upgrade, in docs/REVIEW-1.2.1.md. The layout of the records is not changed.

## 1.2.0, 28-Dec-2026: Projects at the centre, subcontractors, site expenses

**Subcontractors.** A Work Order is a vendor PO with a type of work and a retention percentage. It uses the same approval, amendment and numbering, and prints as WORK ORDER.
New Work Order on a sales order or project fills in the work not yet given out. Record Work Measurement keeps the quantity measured and accepted. Enter RA Bill fills in the measured work that is not yet billed.
Retention is held from the value without GST and is posted to Retention Payable to Subcontractors. Release Retention makes it payable, in full or in part. The last release can be cancelled until it is paid.
The Subcontractors page shows each work order with its value, work measured, billed, payable and retention, for one project or for all.
**Projects.** The first page of a project shows order value, work completed, billed, receivable, actual cost, committed cost, budget, estimated final cost and estimated profit, with its subcontractors and the usual next steps.
**Site Expenses.** Small costs without a vendor bill are entered on the project, with a photo or PDF of the bill. What an employee paid is approved by a second person and then reimbursed. What the Company paid is posted at once, within the payment limit.
**Cash Flow Forecast.** Now 12 weeks, week by week and by type: invoices, unbilled order value, vendor bills, open POs and work orders, GST, TDS, PF and ESI, reimbursements, and planned items such as salaries and rent.
**Sidebar.** Projects comes first, and each role sees the pages it uses day to day. Show All Pages adds the rest, and the search finds every page as before. No page was removed.

The layout of the records changes from 13 to 14: two new tables, for expenses and planned items. The upgrade takes a backup first. Earlier POs, bills and entries stay as they are.

## 1.1.2, 28-Dec-2026: Cancelling RA bills, and e-invoice details after closing

**RA bills.** Only the latest issued RA bill of an order can be cancelled. To cancel an earlier one, first cancel the later ones, starting with the last. Earlier, RA bill 1 could be cancelled while RA bill 2 still counted its quantities. A request from an Accountant follows the same rule.
**E-invoice details.** The IRN, acknowledgement and QR code of an issued invoice, RA bill or credit note can be entered or corrected after its month is closed. No amount or entry changes. Everything else in a closed month stays closed.

The layout of the records is not changed.

## 1.1.1, 28-Dec-2026: Review of the whole program

**Accounts.** If the PC stops in the second between a cancellation and its entry, the next start now posts the reversal. A cancellation that an earlier version missed in this way is also posted, at the first start of 1.1.1.
**RA bills.** An issued RA bill prints again exactly as it was issued. Earlier, a later RA bill of the same order changed the previous value, recovery and net payable on the print. The records and the accounts were correct.
**Dates.** A receipt, a vendor payment marked Paid, a vendor's invoice, a debit note, a recorded GRN and a delivery now need a full date that is not after today. A blank date is refused.
**Booked vendor bills.** The account head and the service line stay as they were booked.
**GST of customers in other states.** When a customer or vendor is chosen by name, the state, GSTIN and address of that record are filled in, and nothing of the name chosen before stays. Earlier, a customer in another state whose GSTIN was not in the list could be given CGST and SGST in place of IGST. Please read "After the upgrade" under fault 6 in docs/REVIEW-1.1.1.md.
**Bank Reconciliation.** Every entry with the same amount can be matched, and the page says how many lines there are when it does not show all.
**Totals on the screen** always belong to the last change, also on a slow network.
**Disabled modules.** Projects and Team Work, when disabled, are also left out of search and Home.

The full list is in docs/BUGS-FIXED.md, and the review in docs/REVIEW-1.1.1.md. The layout of the records is not changed.

## 1.1.0, 28-Dec-2026: Enabling and disabling modules, and approval for cancelling an invoice

**Modules.** The Owner or an Admin can enable or disable ten modules under Settings, People & access, Modules: Leads, Tenders & Bank Guarantees, Delivery Challans, Projects,
Project Cost Sheets, Team Work, Purchase, Payables, Billing & Collections, and Letters. A disabled module is hidden from every user, and its steps are refused.
No record is deleted, the accounts do not change, and GST registers are always available.

**Approval for cancelling an invoice.**

When an Accountant cancels an issued tax invoice or RA bill, the request goes to the Owner or an Admin for approval.
Until it is approved, the document stays issued and its entry stays in the accounts. The approver can return it with a reason, and the Accountant can withdraw it.
The Owner and an Admin can still cancel directly. Receipts, credit notes and proformas are cancelled as before.

## 1.0.11, 27-Dec-2026: Deep bug review

**GST Sales Register and HSN Summary.** RA bills of an order with an overall discount are now reported at the billed value. The discount was deducted twice, so the register showed less GST than was billed.
**Refunds of advances.** Apex records which advance each invoice, RA bill and refund uses. A refund returns only what is available, with the GST of that advance.
**Figures typed with a symbol**, such as "Rs. 500" or a rupee sign, are read in the same way on the document and in the accounts.
**Receipts and payments** can be reversed only from their own document, so the document and the accounts always agree.
**Vendor bills without a PO** need a service line when the account head is kept by service line.
**PDF window.** The bar with Save a copy and Close shows in full.

Records are upgraded to step 13 at the first start, after a backup. The full list is in docs/BUGS-FIXED.md.

## 1.0.10, 26-Dec-2026: Two independent audits of the design

**GST on advances for services.** Enter the part for services on the receipt. Apex issues a GST receipt voucher, posts the GST as payable, and takes it back when the advance is adjusted on an invoice, recovered in an RA bill or refunded. GST And TDS shows both figures for the return.
**Reverse charge.** Input tax credit on a vendor's bill under reverse charge is held under Pending Payment until the tax is paid in cash. An invoice of the Company under reverse charge no longer charges GST.
**TDS on RA bills** is recorded once: a receipt does not accept TDS that the bill already has.
**Vendor bills** are matched to the goods received notes, not only to the value of the PO.
**Retention** can be claimed with a final RA bill after all the work is billed.
**Vendor Tax Details** has the PAN and the turnover condition for TDS on goods.
**Users.** Only the Owner adds or changes an Admin. Change Password can sign out your other sessions.
**One list of units**, in Settings, for all documents.

Records are upgraded to step 12 at the first start, after a backup. The full list is in docs/BUGS-FIXED.md, and the reply to each audit point in docs/REVIEW-1.0.9.md.

## 1.0.9, 26-Dec-2026: Leftovers of earlier versions

**Renaming is safe.** When a customer, vendor, product or user is renamed, the lists, projects, accounts, TDS details, price history, leads and quotations follow. Issued documents keep the name that was printed on them.
**Search (Ctrl+K)** also finds projects, tasks, leads, tenders, delivery challans, goods received notes, debit notes and letters.
**Read-only mode** covers every page. **The exports log** includes the Excel files of the accounts.
**Deactivating a user** shows all their open work, including tasks, leads and quotations.
**Help** shows the approval limits from Settings, and has topics for Leads and Projects.

The full list is in docs/BUGS-FIXED.md. The records are not changed at the first start.

## 1.0.8, 26-Dec-2026: My Workspace, Team Tasks and a review as every role

**My Workspace** is under Home in the sidebar, for all users. It lists tasks, follow-ups, project tasks, snags, leads and quotations to follow up by due date, with the approvals and verifications awaiting your decision. It replaces My Tasks.
**Tasks and follow-ups** for regular work outside projects: assignee, due date, priority, checklist, documents, comments and users kept informed. The assignee accepts, requests a new date, places on hold or submits. Only the person who assigned the task verifies and closes it, or returns it.
**Assign a task from any page.** The tick button at the top links the task to the open quotation, order, PO, bill, receipt, letter, lead or project.
**Recurring tasks** are created daily to yearly by themselves. **Templates** assign a set of tasks at once.
**Team Tasks**, under Projects, for the Owner, Admin and Project Manager: list, board, calendar and KPIs.
**KPIs**: tasks completed, on-time completion, cycle time, first-time acceptance, open work and age of open work. A percentage is shown only from five tasks.
**Projects desk.** The Project Manager and the Site Engineer start on it. The Owner and Admin can select it.
**Each desk shows its own work.** Project items no longer repeat on every desk. "Overdue" counts only items past their date.
**The page title is always the menu name**, with the message below it. Dates are typed and shown as 07-Dec-2026 on every page. Payments and Receipts each have one register, with filters.
**Follow-ups** is under Sales, Customers, and its figures count every list on the page. "My desk" is now "Home".

Records are upgraded to step 11 at the first start, after a backup.

## 1.0.7, 26-Dec-2026: Three types of project, and Sales Leads

**Three types of project.** Internal, for the Company's own work. Against Sales Order, created when the sales order is saved, as before. Sales Order Awaited, for work that starts before the customer's order. New Project is on the Projects page, and the list can be filtered by type.
**Sales Order Awaited.** Plan, material, vendor POs, vendor bills and customer advances work before the order. When the order is received, Create Sales Order or Link Sales Order joins it to the project. The plan, purchases, costs and advances stay, and nothing is posted twice. Nothing can be billed or handed over before the order is linked.
**Internal.** Purchases are posted to the account head selected for the project, including the Company's own assets. The project shows budget, actual cost and committed cost.
**A Project field** is on vendor POs, vendor bills without a PO, customer receipts and new sales orders, when there is a project it can belong to.
**Sales Leads** were compared with HubSpot, and what suits VijethaArc was added. Board view with drag and drop. Activities: calls, meetings, site visits, emails, messages and notes. Qualification checklist, priority, service line, sector, customer type, additional contacts with their role in the decision, source details, competitors, GSTIN and site address. The stages Contacted and Disqualified. Reasons for won, lost and disqualified leads. Quick filters, sorting, a warning for a duplicate lead, and an analysis by source.
**A quotation made from a lead** now takes its service line, site address and GSTIN.

Records are upgraded to step 10 at the first start, after a backup.

## 1.0.6, 26-Dec-2026: The follow-up review of 1.0.5

**All 15 points were checked and handled.** Each is in `docs/REVIEW-1.0.5.md`.
**ITC and debit notes.** A vendor debit note posted again after a payment was cancelled no longer reverses the ITC a second time. Records affected by this are corrected at the update, in the months that are open.
**The list of outstanding invoices** shows its invoices again. It was empty in 1.0.5.
**A vendor bill and its debit note** can no longer be cancelled and issued at the same moment by two people.
**TDS** no longer counts a cancelled advance against an older one.
**Reports as on a past day.** Payables leave out debit notes of a later date, and GST on advances leaves out draft bills and later refunds.

Records are upgraded to step 9 at the first start, after a backup.

## 1.0.5, 25-Dec-2026: Official accounting terms

**Every screen, button, message, status, report, print and help page was read.** Everyday phrases are replaced by standard accounting terms: Money Came Back is now Vendor Refund, Who Owes What is Ageing Analysis, Results By Line is Profit And Loss, Extra Work is Variation Orders. The full list is in `docs/TERMS-1.0.5.md`.
**Account names and notes** follow the same rule. The codes, groups and figures are the same. A name you changed yourself is left as it is.
**Search still finds a page** by its old everyday name in many cases, such as "what we owe".
**A new check** stops a release if a casual phrase comes back.

Records are upgraded to step 8 at the first start, after a backup.

## 1.0.4, 25-Dec-2026: The independent review of 1.0.3

**63 numbered points and a list of small ones were worked through.** Each is in `docs/REVIEW-1.0.3.md`, with the few that are left for later and why.
**Vendor debit notes** agree with the accounts in every case: under reverse charge, on a bill already paid (the money becomes an advance with the vendor), and before or after the GST credit is taken.
**What has gone out stays as it went out.** An issued vendor PO, a closed sales order and a quotation that is sent keep their lines, prices, party and date. Use Amend, Revise or Reopen to change them. Notes can still change.
**Only the Owner's limits count.** An Admin can no longer clear an approval limit by leaving it out.
**Extra work and its sales order** change together, or not at all.
**A new role counts at once,** also in a window that is already open.
**Between the PCs.** A removed PC is cut off at once, a slow PDF comes whole, and nobody can hold the main PC up. Windows opens the network rule on Private and company networks only.
**Backups** hold no sign-ins and no join code. Papers beside a backup file from another place come back only when you tick the box. The second folder must be on a drive letter, not a network address.
**Money Came Back** is under Accounts, Vendor Tax Details, for a vendor who returns an advance.
**The dashboard and sign-in.** The light visits all twelve projects, a click goes straight in, and the opening plays only for the dashboard.

Everybody signs in once more after this update. Records are upgraded to step 7 at the first start, after a backup.

## 1.0.3, 25-Dec-2026: Woven connections, lighter

**The connections on the dashboard** are woven from fine threads and flow in curves again, as in 1.0.1, but lighter. The threads stay within 10 pixels of their line.

## 1.0.2, 25-Dec-2026: Sign-in as in Compass

**The sign-in screen** is a white card over twelve kinds of VijethaArc project, drawn in thin lines: boardroom, software, cafe, cybersecurity, office, reception, server room, design studio, control room, rooftop solar, auditorium and solar car park. The light of the mouse shows the finished room. When the mouse rests, the light goes from room to room. The first-start, join and waiting pages have the same look.
**From sign-in to the dashboard in one movement.** All twelve projects light up, the card closes into the Apex mark, the mark flies to its place at the top left, and the dashboard opens. A click or a key skips it. It does not play when Windows is set to show no animations.
**The dashboard is centred.** The projects ring stands in the exact middle of its panel, and the shapes behind it follow the panel. The connections keep clear of the words. Sales and Purchase on the left stand as far from the ring as Billing and Accounts on the right.
**A wrong password** is now answered on the same screen, and the username stays typed.

## 1.0.1, 25-Dec-2026: The dashboard in two panels

**Two panels.** The four service lines stand on the left and the modules on the right.
**Connections show what is active.** Between the panels, a service line is joined in orange to Sales when it has open quotations or orders, to Projects when it has live projects, and to Purchase when it has vendor orders or bills to pay. Where nothing is going on there is only a thin grey line.
**Press a service line** to light up its own path and see its own figures in every module. Press it again, or Show All Lines, to go back. Pointing at a line or a module lights up its connections.

## 1.0.0, 25-Dec-2026: First stable release

**The dashboard is a map of the business.** The four service lines run into the live projects, and from there to bills, money and results. Every figure is live and opens its page. Switch between Dashboard View and List View at the top right, as in Compass. Apex remembers each person's choice. Until then a small window starts with the list. Dashboard View is dark and fills the window, with no sidebar. List View is light, with the sidebar.
**The chart of accounts is checked against Schedule III.** 33 accounts are added, none is removed and no code changes. Deposits are under Other Non-Current Assets. The accounts page has a statement of profit and loss in the order of Schedule III, and Who Owes What has the year-end ageing.
**Vendor Tax Details**, under Accounts, is new. It holds each vendor's Udyam class, TDS and GST under reverse charge.
**TDS** is worked out from the year's bills and advances against the limits of the Income-tax Act 2025. The payment page says how much to cut now. TDS on bills not paid yet is set aside at month end.
**GST credit** is used against GST due in the legal order, with one button on GST And TDS.
**Micro and small vendors** that are not paid in time are listed, and show on the dashboard before the last day.
**Two people, one paper.** Challans, goods received notes, debit notes, vendor bills, vendor payments and cost sheets now also say who has them open.

Records are upgraded to step 6 at the first start, after a backup. A chartered accountant has not yet reviewed the chart of accounts.

## 0.4.2, 25-Dec-2026: The independent review of 0.4.0

**147 points were reviewed.** 141 are fixed and 6 are fixed in part, each with its reason in `docs/REVIEW-0.4.2.md`.
**Money.** Bills, credit notes, advances, refunds, vendor bills and debit notes always agree with the accounts, also after a change, a deletion or a closed month. "Rs. 500" in an Excel file is read as 500, not 0.5. A customer statement counts an advance once.
**Approvals.** Nothing is issued by saving it. An approval covers everything that changes the money. Only the Owner changes approval limits.
**Access.** Each call and page checks the person's role before it looks anything up.
**Between the PCs.** A PC on the network cannot pretend to be the main PC, or use up the join code of the others.
**Backups.** A backup is put back completely or not at all.
**Building.** BUILD.bat never breaks the copy that is in use, and works without internet once the libraries are there.

Records are upgraded to step 5 at the first start, after a backup.

## 0.4.1, 25-Dec-2026: The rounded logo, and a margin that was too high

**The Apex logo** is the new one with rounded corners, in the sidebar, at sign-in, and as the program's icon.
**Margin against plan**, project cost and the order profit report now count the cost of the rest when only part of a line is bought.

## 0.4.0, 25-Dec-2026: The modules from Compass (build and test copy)

**Sales, Purchase, Billing & Collections, Insights, Catalogue, Office letters and Settings are now the ones from Compass 5.2.9**, with the same pages, steps and papers, in Apex's colours. What differs from Compass is listed in `docs/COMPASS-MODULES.md`.
**Joined to Projects and Accounts.** A sales order opens a project. An amended order changes it. Measured work and ticked material open an RA bill or a vendor PO already filled in. Bills, credit notes, receipts, vendor bills and payments post their own entries, by service line.
**One new field.** Each document says its service line. A mixed job can say it section by section.
**The new logo**, in the sidebar, at sign-in, and as the program's icon.
**E-invoice.** With e-invoicing on, issue the bill, press E-Invoice File, upload it, and press Read The Portal's Answer.
**Build it yourself.** RUN-PRACTICE.bat, BUILD-TEST.bat and BUILD.bat, as with Compass.

Records from 0.1.0 to 0.3.0 are kept, and a backup is made first. Open projects, customers, vendors and items move to the new pages, and numbers go on from the last one. Older documents can be read under Settings, Data & Backup, Backups And Errors.

## 0.3.0, 25-Dec-2026: A program on every PC, and a new look (trial release)

**Nothing on the web.** Apex is now a Windows program with its own window. One main PC keeps the records. Every other PC runs the same program and joins with a code from the new PCs page. No browser, address or internet is used, and a PC without a key gets nothing, not even the sign-in page.
**Look.** Plain greys, as in the Claude app, with the VijethaArc orange. The petrol colours are gone. The sidebar, top bar, cards and buttons follow Compass 5.2.9. Dark is used only for sign-in, the dashboard and what is selected.
**Modules and sub-modules.** Sales, Projects, Purchase, Billing, Accounts and Office, each with its sub-modules and pages. The dashboard shows what waits in each module.
**Papers.** PDFs and photos open inside the Apex window, with Go Back and Save A Copy.
**Set up and restore.** The first start asks how the PC is used. A backup can be brought back from there.
**Removed.** Opening Apex in a browser or on a phone, hosting it on a server, and the choice of three colours.

Records from 0.1.0 and 0.2.0 are carried over by themselves, and a backup is made first.

## 0.2.0, 25-Dec-2026: Projects, Purchase, Billing and Accounts (trial release)

**Projects**
- A plan is made with each order, for its service lines. See it as a list, a board or a Gantt chart, and all projects on one timeline. The critical path and the likely handover date are worked out each day.
- Give tasks to people, with checklists, comments and photos. My Work shows each person their own.
- Material plan with the last day to order. Site diary, measured progress, snags closed by a second person, and extra work that is billed only after the customer accepts it.

**Purchase**
- Purchase and work orders with approval limits, receipts at site, stock at site, and goods sent back.
- Vendor bills checked against the order and the receipt. Vendor credit notes, TDS, retention and the 45-day rule for small vendors.

**Billing and money**
- Bills from measured work, with retention and advances. Credit notes. The government's e-invoice file, and its answer read back with the QR code.
- Receipts and payments against bills, advances paid back, other money received, and an eight-week cash forecast.

**Accounts**
- Every document posts its own entry by service line. Results by line, balance sheet, trial balance, GST and TDS figures, and who owes what, on screen or in Excel.
- Bank statement matching, month-end entry, month close, and entries that cannot be changed.

**Everywhere**
- A new look, with two others under Settings. A desktop shortcut for every PC, and a guide for hosting.

**Not in this version**
- GST on customer advances, bills of supply, payslips, filing on the portals, a live bank link, a phone app that works without a network, and service contracts.

Upgrading from 0.1.0 keeps everything, and gives each running project its ordered items. Open the project and press Make The Usual Plan for its first plan.

## 0.1.0, 24-Dec-2026: Foundation and Sales (trial release)

**What you can do**
- Record enquiries with an owner and a follow-up date.
- Build quotations with cost, margin and rate side by side, by service line. Read a customer's Excel BoQ.
- Get approval when margin is low, a cost is missing, or the value is high. Nobody can approve what they prepared.
- Print the quotation, mark it as sent, follow up, and record the order or the reason it was lost.
- Start a project from the order, with its budget and margin.
- See what is late, and where the money is by service line, on Home.

**Under it**
- Six roles, automatic sign-out, a history on every record, daily checked backups, and a restore that has been practised.

**Not in this version**
- Project planning, tasks, timelines and the Gantt. Purchase and stores. Extra-work approval. Billing and e-invoices. Accounts. A phone app, or use from outside the office.

The bugs found and fixed are in `docs/BUGS-FIXED.md`. The rating against the C4 standard is in `docs/SCORECARD.md`.
