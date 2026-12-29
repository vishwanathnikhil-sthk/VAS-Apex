# Reply to the two audits of the 1.0.9 design, 26-Dec-2026

Numbers 1 to 12, P2 and P3 are from the audit report (PDF). F01 to F38 are from the ERP design audit. Both read the design document and not the program, so each point was checked in the program first.

| Point | Subject | Result | Note |
|---|---|---|---|
| 1, F01 | Two stores, posting after save | Safe today, larger change open | Saving and posting are two steps. A failure is kept, shown on Home, Month-End Closing and Backups And Error Log with Try Again, tried at every start, and blocks closing. Posting twice adds nothing (tested). One database for both is a change for version 2.0 |
| 2, F07 | TDS twice on RA bills | Fixed |  |
| 3 | ITC on reverse charge | Fixed | Held until the tax is paid. This is the strict reading; your chartered accountant may prefer the credit in the same return |
| 4 | Reverse Charge = Yes | Fixed | The audit asked for a check; it was a real fault |
| 5, F33 | Built only under Wine | Open | Needs a check on your PC. The upgrade from earlier versions is tested with real older files |
| 6 | Data folder, keys, backup encryption | Open | Recommended for 1.1. Windows protects the folder by user |
| 7, F37 | DSO | Not as described, improved | The program used GST-inclusive billing already. Credit notes are now deducted |
| 8, F05 | GST on advances | Fixed |  |
| 9 | Credit notes in one account | No change | 3007 is under Revenue from Operations and is kept by service line, so the statements are right |
| 10a | Save steps with only a view right | Already right | Each save checks the edit right inside. The document showed only the first check |
| 10b | Steps open to all signed-in users | Already right | Each checks the role inside. Now tested for four roles |
| 10c | Admin creates an Admin | Fixed | Approval of one's own document was already refused when another approver exists |
| 10d | Accountant cancels statutory documents | Done in 1.1.0 | The Owner or an Admin approves an Accountant's cancellation of a tax invoice or RA bill |
| 10e | Menu and page mismatches | Already right | The pages named are from before 0.4 and are not in the menu. Purchase analytics is removed for Sales by the program |
| 11, F04 | TDS table | Partly fixed | PAN and turnover added. Both the bill and the payment are looked at, and the month-end entry covers unpaid bills. Rates are changed once a year with an update |
| 12 | Credit note number length | Already right | VA/CN/26-27/001 is 15 characters. Up to 9,999 notes a year fit in 16 |
| P2 | Keys and indexes missing in the document | Document corrected | They exist and are enforced |
| P2, F25 | GSTIN checks, identity | Fixed | Masters have their own identity; a renamed party stays one party (1.0.9) |
| P2 | Contra accounts | Already right | Each has a credit or debit side and is shown as a deduction |
| P2 | 2514 under Other Current Assets | Not so | It is under Short-Term Loans and Advances |
| P2, F08 | Inventory | Your decision | Material is charged to the project when it is billed. Received and not billed is provided for at month end |
| P2 | Subcontractor RA bills | Your decision |  |
| P2 | Export, SEZ, LUT | Not planned | Not used by the Company now |
| P2 | Units, sessions, Purchased % | Fixed |  |
| P2 | Error text on the errors page | No change | Only the Owner and Admin see it. The error shown was from a test version before 1.0.7 |
| P3 | Texts | Fixed, or document corrected |  |
| F02 | Three-way match | Fixed |  |
| F03 | E-invoice and IRN | Already right | When e-invoicing is on, the PDF is not released without the IRN. It is off below ₹5 crore |
| F06 | Revenue recognition | CA to confirm | Income is the work measured. Listed in docs/PROFILE.md |
| F09 | Month-end roll-forward | Already right | Each month-end entry is reversed on the first of the next month, and posting it again posts only the difference |
| F10 | Drafts counted as billed | Document corrected | Billed figures count issued bills only. Drafts reserve quantity when a new bill is prepared |
| F11 | Rate change in RA bills | Already right | This bill is its own quantity at today's rate. Earlier work is not priced again |
| F12 | Measurement below billed | Fixed |  |
| F13 | Retention after all work is billed | Fixed |  |
| F14 | Cash and TDS | Already right | Tested: ₹900 and ₹100 clear ₹1,000 |
| F15 | Returns and price notes | Already right | The reason of the note decides whether quantity changes |
| F16 | Ineligible credit | Open | Enter it in the Day Book today. A Not Eligible step is recommended for 1.1 |
| F17 | Set-off order | Document corrected | CGST and SGST credit is used on IGST, and never on each other (tested) |
| F18 | Place of supply | Already right | State of supply is kept apart from ship-to. A changed tax type is part of what is approved |
| F19 | E-way bill limit | Fixed |  |
| F20 | Dispatched and delivered | Document corrected | Issued means dispatched; Delivered records who received it |
| F21 | Supply and installation | Already right | They are billed and limited separately |
| F22 | Cost forecast | Already right for material | Orders, or bills if higher, plus what is still to be bought. Only the other cost heads use the larger of budget and actual |
| F23 | Work before the order | As you decided on 26-Dec | Planning and purchase are allowed, billing and progress wait for the order |
| F24 | Cancelling an order | Fixed |  |
| F26 | Self-approval | Fixed | One rule for all: only when no other approver exists, with a reason. It is now listed in the monthly exceptions log |
| F27 | Bank matching | Already right | A line is matched by itself only when one entry fits. Identical lines are both kept |
| F28 | Schedule | Partly open | Links, Sundays and holidays are counted. Only the latest baseline is kept; a list of earlier baselines is recommended for 1.1 |
| F29 | MSME due date | CA to confirm | Counted from the bill date, up to 45 days |
| F30 | Rounding | Already right | One calculation for screen, PDF and accounts |
| F31 | Numbering | Already right | The number is taken last. Missing numbers are reported |
| F32 | Two PCs at once | Already right | Balances are checked again under a lock at issue, receipt and payment |
| F34 | Schedule III Division I | CA to confirm |  |
| F35 | Over-purchase and credit limit | No change | A warning is shown, and approval is by value and margin |
| F36 | Recurring tasks | Already right | One task for each due date, also after a PC was off |
| F38 | Cash forecast | Already right | The page states what it leaves out |
