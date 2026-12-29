# What came from Compass 5.2.9, and what differs

The folder `trade/` holds Compass's own code. Its pages, steps, checks, reports and papers are the same unless listed here.

| Module | What came over as it is |
|---|---|
| Sales | Leads with a board, activities and qualification, tenders, quotations with revisions and approval, Excel, PDF and pasted BoQ import, sales orders with amendments, delivery challans, customers and their history |
| Purchase | RFQs and comparison, vendor POs, goods receipts, serial numbers, vendor bills with three-way match, debit notes, vendor payments, vendors |
| Billing & Collections | Proforma, tax invoices, RA bills with retention and recovery, credit notes, receipts, ageing, reminders |
| Insights | Business overview, analytics, approvals, exceptions, and every report |
| Catalogue | Products, HSN and SAC |
| Office | Letters and letterhead |
| Settings | Company, numbering, documents and PDF defaults, terms, rules and limits, controls and audit |
| Everywhere | Desks, Ctrl K search, open documents, saved views, follow-ups, autosave, document locks, tour |

| In Compass | In Apex | Why |
|---|---|---|
| Bills are entered in Tally, and the Tally number is typed back | Apex gives the number when the bill is issued, and posts the entry | Apex is its own accounts |
| Period close, bank reconciliation | Accounts: Month-End Closing, Bank Statement | They work on Apex's own entries |
| PIN for each person, roles built in Settings | Apex's sign-in and six roles | One sign-in for everything |
| Shared OneDrive folder | The main PC keeps the records | Several PCs without the web |
| Backup & Restore page | Settings, Data & Backup | One backup holds documents and accounts together |
| Several companies | VijethaArc Synergies only | Asked for |
| Atlas link, site requests | Projects module | Apex has its own projects |
| Network view and intro film | Not in this version | |
| Purple and red | Greys and VijethaArc orange. Dark only on sign-in, the dashboard and what is selected | Asked for |
| No service line | A service line on each document, or each section of it | Accounts by service line |

An advance already taken off a bill can no longer be cancelled or paid back until that bill is changed. Compass 5.2.9 allows it, and the bill then shows a wrong balance.

Since 0.4.2 these rules are stricter than in Compass 5.2.9, after an independent review (`REVIEW-0.4.2.md`): a save never changes a document's status, an approval covers every field that changes the money, a sent challan or a recorded receipt is cancelled only with the Cancel right and a reason, a draft debit note has no number, and only the Owner changes approval limits.
