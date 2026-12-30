# Scorecard of Apex 0.3.0 against C4 v3.0 (0.4.0 is not rated yet)

**Out of date.** These ratings were made for 0.3.0 and were not made again for any later version. They say nothing about the present one.

Rated 25-Dec-2026 by Claude, who also built it. The Owner should check the ratings.

**75 of 96 points, 78%.** Met 28, Partly 19, Not met 1, Not applicable 1.

This is a **trial release**. F2, F3, F4, G1, G4 and E9 can block a release. E9 is Met. Each of the others is Partly, inside the 90 days the standard allows, which end on 24-Mar-2027. Do not rely on it for live work until gate 7 is done on your own PC.

## Release Gate
| | Check | Result |
|---|---|---|
| 1 | Processes, first step to last | Pass |
| 2 | Every page for every role | Pass |
| 3 | Screens: 1280 x 720 up to 2560 x 1440, and 200% scaling | Pass |
| 4 | Keyboard, focus, high contrast | Pass |
| 5 | Nothing outside the design tokens | Pass |
| 6 | Safe release | Pass on copies made by 0.1.0 and 0.2.0. Your own data has not been tried |
| 7 | Restore drill and access check this quarter | **Open.** Restore passes in the tests. Both must be done on the office PC |
| 8 | Disconnect, conflict and speed | Pass |
| 9 | Links | The link between PCs passes: right, wrong, old and removed keys, a lost main PC, a new address, twelve PCs at once. No links to other applications |
| 10 | Scorecard | This page |

**Not tested on a real Windows PC.** The finished Windows program was run here under Wine, a stand-in for Windows. There it kept the records, let another PC join over a network, made the PDFs and Excel files, stopped, started again, put its icon on the desktop, and moved, sized and closed a window. What could not be tried is WebView2, the part of Windows that shows the pages in that window, and with it the drawn title bar, the save box and the PDF view. The pages themselves were tested in Chromium, the same engine. Also not tried: a real office network with its firewall and antivirus, the e-invoice portal, and a screen reader.

**No chartered accountant has checked the accounts.** Run them beside your accountant's books until three month ends agree.

## Principles
| | Principle | Rating | Why | Gap closes |
|---|---|---|---|---|
| F1 | Data protection | Partly | Passwords are scrambled, pages need a right, and everything between PCs is encrypted with a key for each PC. The data file and its backups are not encrypted | BitLocker on the main PC and private backups, by 24-Mar-2027 |
| F2 | Tested recovery | Partly | Daily checked copies, with photos and papers in the second folder, and a tested restore. No second folder until you set one, and no drill on your PC yet | Set up and practise by 10-Jan-2027 |
| F3 | Access lifecycle | Partly | Roles, same-day switch-off, checklists, and a recorded check. The first check is not done | First check by 10-Jan-2027 |
| F4 | Personal data privacy | Partly | Notice and purpose are in Help. How long to keep each item is not decided | Owner and legal adviser, by 24-Mar-2027 |
| F5 | Validated at the door | Met | Every form tried with bad values as every role. Killing Apex in mid-save changes nothing |  |
| F6 | Sync and offline resilience | Met | Twelve PCs pressing at once, two people on one record, and the server lost in mid-edit, all tested. If the main PC goes away, the page says so and a quotation being typed is kept. A site without the office network cannot use Apex |  |
| F7 | Security incident and breach protocol | Partly | Playbook written. No named person, no practice yet | Names by 10-Jan-2027, practice by 24-Mar-2027 |
| X1 | Spatial consistency | Met | One frame for every page, with modules, sub-modules and pages always in the same place |  |
| X2 | Progressive disclosure | Met | One module and one sub-module open at a time. Cost build-up, corrections and history stay folded until asked for |  |
| X3 | Visual hierarchy | Met | At most one main button in each page head, tested |  |
| X4 | Data-dense ergonomics | Met | Compact tables, an in-place builder |  |
| X5 | Match with the real world | Met | Same words on screen and on the printed papers |  |
| X6 | Error prevention and forgiveness | Met | Undo for a removed line, a question before steps that cannot be undone, and a recorded way to correct every entry |  |
| X7 | Design system, tokens and motion | Met | No colour, size or corner outside the tokens. Dark only on sign-in, the dashboard and what is selected. Both tested |  |
| X8 | Accessibility (WCAG 2.2 AA) | Partly | Contrast, names, target size, focus and high contrast tested by machine. Not tried with a screen reader | By 24-Mar-2027 |
| X9 | Consistent help, no repeated entry | Met | Help in one place. Enquiry details carry to the quotation and project |  |
| X10 | Visibility of status, empty and error states | Met | Save state always shown. Empty and error pages say what to do next |  |
| X11 | Protecting work, shared devices and conflicts | Met | Unsaved work is kept, idle sign-out, conflicts explained |  |
| X12 | Keyboard-first entry | Partly | A whole quotation is made without the mouse, tested. Every new page can be used from the keyboard, but choosing several tasks to wait for needs Ctrl | Release 0.4 |
| X13 | Local formats and inline checks | Partly | Indian grouping, DD-Mon-YYYY, GSTIN checked as typed. HSN is checked on saving, and date boxes follow the PC's own setting | Release 0.4 |
| X14 | Print and export parity | Met | Five papers from one layout, and reports in Excel with real numbers and dates, tested |  |
| X15 | Eye-path priority | Met | Titles say what needs attention. Lists start top left |  |
| E1 | Single source of truth | Met | One list each of customers, items, vendors and accounts. Balances are read from the entries, never kept twice |  |
| E2 | Immutable, auditable records | Met | The database refuses changes to history, issued invoices, vendor bills, payments and entries. Entries are sealed in a chain |  |
| E3 | Strict state-machine workflows | Met | Only valid next steps are offered. Reopening is a separate right |  |
| E4 | End-to-end traceability | Met | From an enquiry to the entry in the accounts, and back, by links |  |
| E5 | Segregation of duties | Partly | Own approval is blocked on quotations, extra work, orders, bills and payments. Snags are closed by a second person. Sales people still see each other's quotations | Owner to decide by 31-Jan-2027 |
| E6 | Management by exception | Met | The dashboard lists what is late or over a limit for each person, oldest first |  |
| E7 | Operational and financial separation | Met | Each document posts its own entry, linked both ways. Months of random work always balance, tested |  |
| E8 | Configuration over hardcoding | Partly | Limits, rates, units, numbering, terms and company are settings. Roles and the logo are in the code | Release 0.4 |
| E9 | Period close | Met | Months close in order after a checklist. Reopening needs the Owner and a reason, and is logged |  |
| E10 | Reconciliation | Partly | Bank lines are matched and differences stay listed. GST figures equal the entries, tested. They are not yet compared with GSTR-2B line by line, or with your accountant's books | Three month ends beside the accountant's books, by 24-Mar-2027 |
| E11 | Master data ownership | Partly | Duplicate checks and dated prices. The people who own the lists are not named yet | Names by 10-Jan-2027 |
| E12 | Integration contracts | Not applicable | Shares nothing with another application |  |
| P1 | End-to-end value stream | Met | Both whole processes are done through the pages by the people who do them, in one test |  |
| P2 | One common language | Met | Meanings in Help and on each status |  |
| P3 | Clear process ownership | Partly | Shown in Help. Names are not filled in yet | By 10-Jan-2027 |
| P4 | Readiness gates at handoffs | Met | Checklists stop a quotation, an invoice, a handover, a project close and a month close that are not ready |  |
| P5 | Standard path, controlled exceptions | Met | Exceptions need a right and a reason, and are logged |  |
| P6 | Measurement built in | Met | Win rate, days to send and right first time on the dashboard |  |
| P7 | Continuous improvement | Not met | No monthly review yet | Owner to start on 31-Jan-2027 |
| P8 | Every handoff has a clock | Met | Every open enquiry, quotation, task, order, bill and approval has a person, a date and an age |  |
| P9 | Statutory readiness | Partly | Invoice numbers, HSN, place of supply, GSTIN and the government's e-invoice layout are checked. The e-invoice file has not been tried on the portal, and your accountant has not confirmed the GST on advances for services (from 1.0.10) | With your accountant, before turnover crosses 5 crore, and by 24-Mar-2027 |
| G1 | Safe release | Partly | Real 0.1.0 and 0.2.0 files are upgraded and used, tested. The version before is kept. Your own data has not been tried | At your first upgrade |
| G2 | Errors are seen | Partly | Errors are kept with a reference. The weekly look has not started | From the first live week |
| G3 | Built to last | Partly | Layout written, open format. Years to keep records are not decided | With the accountant, by 24-Mar-2027 |
| G4 | No single point of knowledge | Partly | Handover pack written. Nobody else has built a release from it | By 24-Mar-2027 |
| G5 | Adoption is verified | Partly | What's New, a training page and a practice copy. Nobody is trained yet | Before live use |
| G6 | Performance and scale budgets | Met | Five years of records, with 110,000 lines in the accounts: lists under 0.3 s, search under 0.02 s, reports under 0.2 s on the test machine |  |
