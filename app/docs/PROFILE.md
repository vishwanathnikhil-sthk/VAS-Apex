# Apex: application profile

| | |
|---|---|
| Purpose | Run VijethaArc's work from enquiry to payment, and keep its accounts by service line |
| Used by | VijethaArc Synergies Private Limited only |
| Users | Owner, Admin, Sales, Project Manager, Site Engineer, Accountant. Up to 25 people |
| Runs on | Windows 10 and 11 and on a Mac, as a program with its own window. The records are on one main PC, and the other PCs join it over the office network. Or every PC has its own copy, and the changes travel through a OneDrive folder |
| Smallest screen | 1280 x 720 |
| Data | One SQLite file and a folder of photos and papers. See DATA-LAYOUT.md |
| Recovery limits | At most one working day of data lost, at most four hours down |
| Speed limits | Lists 1 second, search 0.3 seconds, reports 5 seconds, with five years of records: 7,000 quotations, 1,000 or more projects, 12,000 vendor bills |

## Processes tested from first step to last
1. Order to cash: lead, opportunity, design, BOQ, RFQ, price lock, margin decision, quotation, order, plan, measured work, variation order, bill, receipt, retention, project closed.
2. Procure to pay: material need, order, approval, receipt, goods sent back, vendor bill, credit note, approval, payment.
3. Regular work: task, acceptance, submission, verification, closure; recurring tasks and templates.
4. Books: opening balances, documents, bank statement, month-end entry, month close.

## Decisions taken
1. With a main PC, that PC has the records open and the others work through it. With OneDrive (since 2.0.0), every PC has its own copy and sends only its changes, locked with the office key. A change is never lost: when two PCs change one record, one counts and the other is kept and listed for a person.By the Owner's decision of 25-Dec-2026, Apex is a program on each PC and is not opened in a browser, on a phone or over the internet.
2. Margin is a share of the selling rate after discount.
3. Approval is needed below 15% margin on any item or the whole, with any missing cost, or from Rs 25,00,000 before GST. The Owner can change these.
4. Whoever prepared or submitted any part of a quotation cannot approve it, even in a later round.
5. A sent quotation is never edited. A new version replaces it.
6. Site Engineers never see prices. Accountants never see cost.
7. An invoice gets its number only when it is issued. After that a credit note is the only correction.
8. A vendor bill posts by itself only when it agrees with the order and the receipt. Otherwise a second person decides.
9. A variation order joins the sales order only with the customer's written yes.
10. Balances are always read from the entries, never kept twice. Entries are sealed in a chain, so a change made outside Apex shows.
11. Income each month is the work measured, whether billed or not. **Your chartered accountant must confirm this.**

## Conditional principles that do not apply
E12 starts when Apex shares records with another application. The reason is to be signed by the Owner.
