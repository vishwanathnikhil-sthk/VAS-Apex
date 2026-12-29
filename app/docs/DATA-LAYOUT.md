# Data layout, version 14

Everything is in one SQLite file, `apex.db`, an open format that many free tools can read. On Windows it is in `%LOCALAPPDATA%\VijethaArc\Apex`. Photos and papers are in the `files` folder beside it. Quotations, orders, purchases, bills and payments are JSON files in the `business` folder, one file each, with their PDFs and attachments beside them. The rows with an `ext` value here are copies made from those files. `secret.key` signs the sign-in cookies.

Dates are `YYYY-MM-DD`. Times are local, `YYYY-MM-DDTHH:MM:SS`. Money in totals is whole paise. Rates are text, so no digit is lost.

Years to keep each record: to be confirmed with the accountant. Apex deletes nothing by itself.

## `expenses`
Site expenses that an employee paid: approved by a second person, posted to the project, then reimbursed.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `project_id` | integer | Links to projects |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `account` | integer | Links to accounts |
| `dated` | text |  |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |
| `payee` | text |  |
| `bill_no` | text |  |
| `note` | text |  |
| `paid_by` | integer | Links to users |
| `status` | text |  |
| `reason` | text |  |
| `money_id` | integer | Links to moneys |
| `entered_by` | integer | Links to users |
| `approved_by` | integer | Links to users |
| `status_at` | text | When the status last changed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `cash_plan`
Planned receipts and payments of the cash flow forecast, such as salaries and rent.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `name` | text |  |
| `side` | text |  |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |
| `due` | text |  |
| `every` | text | Once, Monthly, Quarterly or Yearly |
| `until` | text | Last due date, or empty |
| `user_id` | integer | Links to users |
| `created_at` | text |  |

## `advance_use`
How much of each customer advance went to which invoice, RA bill or refund.

| Column | Kind | Note |
|---|---|---|
| `kind` | text | Type of row or record |
| `ref_id` | integer | The record it is about |
| `money_id` | integer | Links to moneys |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |

## `advance_tax`
GST on advances received for services, one row for each receipt that holds an advance.

| Column | Kind | Note |
|---|---|---|
| `money_id` | integer | Links to moneys |
| `number` | text | GST receipt voucher number |
| `advance` | integer | Paise received and not against a bill |
| `service` | integer | Paise, the part for services, including GST |
| `gst_pct` | text |  |
| `taxable` | integer | Paise |
| `cgst` | integer | Paise |
| `sgst` | integer | Paise |
| `igst` | integer | Paise |
| `mobilisation` | integer | 1 when it is recovered in RA bills |

## `meta`
The version of the layout.

| Column | Kind | Note |
|---|---|---|
| `key` | text |  |
| `value` | text |  |

## `settings`
One row for each group in Settings, as JSON.

| Column | Kind | Note |
|---|---|---|
| `key` | text |  |
| `value` | text | JSON |

## `users`
People who can sign in.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `username` | text |  |
| `name` | text |  |
| `role` | text |  |
| `pw_hash` | text | Scrambled password (scrypt) |
| `must_change` | integer | 1 until they choose their own password |
| `active` | integer | 1 in use, 0 switched off |
| `fails` | integer | Wrong passwords in a row |
| `locked_until` | text |  |
| `last_seen` | text |  |
| `created_at` | text |  |

## `sessions`
Who is signed in now.

| Column | Kind | Note |
|---|---|---|
| `token` | text | A fingerprint of the sign-in, not the sign-in itself |
| `user_id` | integer | Links to users |
| `csrf` | text | Proves a form came from Apex |
| `created_at` | text |  |
| `seen_at` | text | When it was last used |

## `history`
Who did what, when. Rows can never be changed or removed.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `at` | text | When |
| `user_id` | integer |  |
| `who` | text |  |
| `kind` | text | Type of row or record |
| `ref_id` | integer | The record it is about |
| `action` | text |  |
| `detail` | text |  |

## `errors`
Things that went wrong, for the Admin.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `at` | text | When |
| `who` | text |  |
| `page` | text |  |
| `detail` | text |  |

## `series`
The next number for each kind of record and year.

| Column | Kind | Note |
|---|---|---|
| `key` | text |  |
| `next` | integer |  |

## `customers`
Customer list.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `name` | text |  |
| `gstin` | text |  |
| `state_code` | text | GST state code |
| `address` | text |  |
| `contact` | text |  |
| `phone` | text |  |
| `email` | text |  |
| `active` | integer | 1 in use, 0 switched off |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |
| `city` | text |  |
| `pin` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |

## `items`
Price list.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `code` | text |  |
| `name` | text |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `unit` | text |  |
| `make` | text |  |
| `hsn` | text |  |
| `gst_pct` | text |  |
| `parts` | text | Cost build-up as JSON: name, kind, amount |
| `wastage_pct` | text |  |
| `cost` | text | Rupees for one unit, as text |
| `margin_pct` | text | Usual margin, share of the selling rate |
| `priced_on` | text | When the price was last checked |
| `active` | integer | 1 in use, 0 switched off |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `enquiries`
What customers asked for.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `customer_id` | integer | Links to customers |
| `title` | text |  |
| `site` | text |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `value` | integer | Paise, before GST |
| `source` | text |  |
| `owner_id` | integer | Links to users |
| `follow_up` | text |  |
| `note` | text |  |
| `status` | text |  |
| `reason` | text |  |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `quotes`
Quotations. Each version is its own row.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `version` | integer |  |
| `enquiry_id` | integer | Links to enquiries |
| `customer_id` | integer | Links to customers |
| `customer` | text | Customer details as they were that day, JSON |
| `title` | text |  |
| `site` | text |  |
| `dated` | text |  |
| `valid_until` | text |  |
| `terms` | text |  |
| `disc_pct` | text | The quotation's discount |
| `status` | text |  |
| `reason` | text |  |
| `needs` | text | Why it needed approval |
| `owner_id` | integer | Links to users |
| `submitted_by` | integer | Links to users |
| `approved_by` | integer | Links to users |
| `follow_up` | text |  |
| `status_at` | text | When the status last changed |
| `total_cost` | integer | Paise |
| `taxable` | integer | Paise, after discount |
| `tax` | integer | Paise |
| `grand` | integer | Paise, rounded to the rupee |
| `returned` | integer | How many times it was sent back |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |

## `quote_lines`
Sections and items of a quotation, in order.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `quote_id` | integer | Links to quotes |
| `pos` | integer | Order on the page |
| `kind` | text | Type of row or record |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `no` | text |  |
| `descr` | text |  |
| `make` | text |  |
| `hsn` | text |  |
| `unit` | text |  |
| `qty` | text |  |
| `cost` | text | Rupees for one unit, as text |
| `rate` | text | Rupees for one unit, as text |
| `gst_pct` | text |  |
| `parts` | text | Cost build-up as JSON: name, kind, amount |
| `wastage_pct` | text |  |
| `item_id` | integer | Links to items |

## `projects`
One for each project: internal, against a sales order, or with the sales order awaited.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `quote_id` | integer | Links to quotes |
| `customer_id` | integer | Links to customers |
| `title` | text |  |
| `site` | text |  |
| `po_number` | text |  |
| `po_date` | text |  |
| `handover` | text |  |
| `manager_id` | integer | Links to users |
| `value` | integer | Paise, before GST |
| `budget` | integer | Paise |
| `status` | text |  |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |
| `extra_value` | integer | Paise, approved variation orders |
| `extra_budget` | integer | Paise |
| `retention_pct` | text |  |
| `pay_days` | integer |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |
| `kind` | text | `Internal`, `Order` or `Awaited` |
| `ref` | text | The project's own key before it has a sales order |
| `lines` | text | JSON |
| `account` | integer | Links to accounts |
| `est_value` | integer | Paise |
| `est_budget` | integer | Paise |
| `order_by` | text | Who linked the sales order |
| `so_no` | text | Number of the linked sales order |

## `order_lines`
What the customer ordered, with approved variation orders. Progress, purchase and bills count against these.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `change_id` | integer | Links to changes |
| `pos` | integer | Order on the page |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `part` | text |  |
| `no` | text |  |
| `descr` | text |  |
| `make` | text |  |
| `hsn` | text |  |
| `unit` | text |  |
| `qty` | text |  |
| `rate` | text | Rupees for one unit, as text |
| `cost` | text | Rupees for one unit, as text |
| `gst_pct` | text |  |
| `disc_pct` | text | The quotation's discount |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |

## `changes`
Variation orders and their approval.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `project_id` | integer | Links to projects |
| `title` | text |  |
| `reason` | text |  |
| `days` | integer |  |
| `status` | text |  |
| `lines` | text | JSON |
| `value` | integer | Paise, before GST |
| `cost` | integer | Paise, before GST |
| `customer_ref` | text | The customer's written yes |
| `owner_id` | integer | Links to users |
| `submitted_by` | integer | Links to users |
| `approved_by` | integer | Links to users |
| `status_at` | text | When the status last changed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `tasks`
The plan of each project.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `phase` | text |  |
| `title` | text |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `kind` | text | Type of row or record |
| `owner_id` | integer | Links to users |
| `team` | text |  |
| `start` | text |  |
| `finish` | text |  |
| `base_start` | text | Agreed date |
| `base_finish` | text | Agreed date |
| `done_pct` | integer |  |
| `status` | text |  |
| `held` | text | Reason for hold |
| `checklist` | text | JSON |
| `note` | text |  |
| `pos` | integer | Order on the page |
| `done_at` | text | When it was closed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `task_links`
Which task waits for which.

| Column | Kind | Note |
|---|---|---|
| `task_id` | integer | Links to tasks |
| `waits_for` | integer | Links to tasks |

## `notes`
Comments.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `kind` | text | Type of row or record |
| `ref_id` | integer | The record it is about |
| `at` | text | When |
| `user_id` | integer | Links to users |
| `text` | text |  |
| `for_id` | integer | Links to users |
| `closed_at` | text |  |

## `files`
Photos and documents. The file itself is in the `files` folder, named by its fingerprint.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `kind` | text | Type of row or record |
| `ref_id` | integer | The record it is about |
| `name` | text |  |
| `type` | text |  |
| `size` | integer |  |
| `sha` | text | Fingerprint and file name |
| `at` | text | When |
| `user_id` | integer | Links to users |

## `site_days`
Daily site reports.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `day` | text |  |
| `people` | integer |  |
| `weather` | text |  |
| `work` | text |  |
| `held_by` | text |  |
| `held` | text | Reason for hold |
| `days_lost` | text |  |
| `user_id` | integer | Links to users |
| `created_at` | text |  |

## `measures`
Work measured at site. Added to, never changed.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `order_line_id` | integer | Links to order_lines |
| `day` | text |  |
| `qty` | text |  |
| `place` | text |  |
| `user_id` | integer | Links to users |
| `created_at` | text |  |

## `snags`
Defects to be rectified.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `title` | text |  |
| `place` | text |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `owner_id` | integer | Links to users |
| `due` | text |  |
| `status` | text |  |
| `raised_by` | integer | Links to users |
| `fixed_by` | integer | Links to users |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `vendors`
Vendors and subcontractors.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `name` | text |  |
| `kind` | text | Type of row or record |
| `gstin` | text |  |
| `state_code` | text | GST state code |
| `address` | text |  |
| `contact` | text |  |
| `phone` | text |  |
| `email` | text |  |
| `msme` | text |  |
| `tds_kind` | text |  |
| `tds_pct` | text |  |
| `pay_days` | integer |  |
| `active` | integer | 1 in use, 0 switched off |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |
| `rcm_pct` | text |  |
| `tax_at` | text |  |
| `pan` | text | PAN, when it is not in the GSTIN |

## `needs`
Material each project needs, and by when.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `order_line_id` | integer | Links to order_lines |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `descr` | text |  |
| `unit` | text |  |
| `qty` | text |  |
| `on_site` | text |  |
| `lead_days` | integer | How many days before the due date the task is created |
| `order_by` | text | Date needed, less the vendor's days, less 5 |
| `cost` | text | Rupees for one unit, as text |
| `dropped` | integer | 1 when not needed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `pos`
Orders to vendors and subcontractors.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `kind` | text | Type of row or record |
| `vendor_id` | integer | Links to vendors |
| `project_id` | integer | Links to projects |
| `dated` | text |  |
| `due` | text |  |
| `place` | text |  |
| `terms` | text |  |
| `retention_pct` | text |  |
| `status` | text |  |
| `reason` | text |  |
| `needs_ok` | text | Why it needed approval |
| `taxable` | integer | Paise, after discount |
| `tax` | integer | Paise |
| `grand` | integer | Paise, rounded to the rupee |
| `owner_id` | integer | Links to users |
| `submitted_by` | integer | Links to users |
| `approved_by` | integer | Links to users |
| `status_at` | text | When the status last changed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |

## `po_lines`
Items of an order.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `po_id` | integer | Links to pos |
| `pos` | integer | Order on the page |
| `need_id` | integer | Links to needs |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `account` | integer | Links to accounts |
| `descr` | text |  |
| `hsn` | text |  |
| `unit` | text |  |
| `qty` | text |  |
| `rate` | text | Rupees for one unit, as text |
| `gst_pct` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |

## `grns`
Receipts at site.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `po_id` | integer | Links to pos |
| `day` | text |  |
| `challan` | text |  |
| `note` | text |  |
| `user_id` | integer | Links to users |
| `created_at` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |

## `grn_lines`
Items of a receipt.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `grn_id` | integer | Links to grns |
| `po_line_id` | integer | Links to po_lines |
| `qty` | text |  |
| `rejected` | text |  |

## `stock_moves`
Material used, wasted or sent back.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `po_line_id` | integer | Links to po_lines |
| `kind` | text | Type of row or record |
| `qty` | text |  |
| `day` | text |  |
| `note` | text |  |
| `user_id` | integer | Links to users |
| `created_at` | text |  |

## `vbills`
Vendor bills.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `vendor_id` | integer | Links to vendors |
| `po_id` | integer | Links to pos |
| `project_id` | integer | Links to projects |
| `bill_no` | text |  |
| `bill_date` | text |  |
| `fy` | text | Financial year, such as 26-27 |
| `due` | text |  |
| `reverse_charge` | integer |  |
| `status` | text |  |
| `reason` | text |  |
| `needs_ok` | text | Why it needed approval |
| `taxable` | integer | Paise, after discount |
| `cgst` | integer | Paise |
| `sgst` | integer | Paise |
| `igst` | integer | Paise |
| `round_off` | integer | Paise |
| `total` | integer | Paise |
| `tds_kind` | text |  |
| `tds` | integer | Paise |
| `retention` | integer | Paise |
| `payable` | integer | Paise, after TDS and retention |
| `in_2b` | text | Date the vendor's filing showed the bill |
| `entered_by` | integer | Links to users |
| `approved_by` | integer | Links to users |
| `status_at` | text | When the status last changed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |

## `vbill_lines`
Items of a vendor bill.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `vbill_id` | integer | Links to vbills |
| `pos` | integer | Order on the page |
| `po_line_id` | integer | Links to po_lines |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `account` | integer | Links to accounts |
| `descr` | text |  |
| `qty` | text |  |
| `rate` | text | Rupees for one unit, as text |
| `gst_pct` | text |  |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |

## `vcredits`
Credit notes from vendors, each against one bill.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `vbill_id` | integer | Links to vbills |
| `note_no` | text | The vendor's own number |
| `dated` | text |  |
| `reason` | text |  |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |
| `cgst` | integer | Paise |
| `sgst` | integer | Paise |
| `igst` | integer | Paise |
| `round_off` | integer | Paise |
| `total` | integer | Paise |
| `advance` | integer | Paise |
| `status` | text |  |
| `user_id` | integer | Links to users |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |
| `before_2b` | integer |  |

## `invoices`
Tax invoices and credit notes.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `kind` | text | Type of row or record |
| `project_id` | integer | Links to projects |
| `against_id` | integer | Links to invoices |
| `customer` | text | Customer details as they were that day, JSON |
| `dated` | text |  |
| `due` | text |  |
| `note` | text |  |
| `status` | text |  |
| `taxable` | integer | Paise, after discount |
| `cgst` | integer | Paise |
| `sgst` | integer | Paise |
| `igst` | integer | Paise |
| `round_off` | integer | Paise |
| `grand` | integer | Paise, rounded to the rupee |
| `retention` | integer | Paise |
| `advance` | integer | Paise |
| `retention_due` | text |  |
| `irn` | text |  |
| `ack_no` | text |  |
| `ack_at` | text |  |
| `qr` | text |  |
| `owner_id` | integer | Links to users |
| `issued_by` | integer | Links to users |
| `status_at` | text | When the status last changed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |
| `retention_pct` | text |  |
| `reverse_charge` | integer | 1 when the recipient pays the GST |

## `invoice_lines`
Items of an invoice.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `invoice_id` | integer | Links to invoices |
| `pos` | integer | Order on the page |
| `order_line_id` | integer | Links to order_lines |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `account` | integer | Links to accounts |
| `descr` | text |  |
| `hsn` | text |  |
| `unit` | text |  |
| `qty` | text |  |
| `rate` | text | Rupees for one unit, as text |
| `gst_pct` | text |  |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |

## `moneys`
Receipts and payments.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `kind` | text | Type of row or record |
| `party_kind` | text | `customer` or `vendor` |
| `party_id` | integer |  |
| `project_id` | integer | Links to projects |
| `dated` | text |  |
| `account` | integer | Links to accounts |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |
| `tds` | integer | Paise |
| `gst_tds` | integer |  |
| `mode` | text |  |
| `ref` | text | UTR or cheque number |
| `note` | text |  |
| `status` | text |  |
| `entered_by` | integer | Links to users |
| `approved_by` | integer | Links to users |
| `status_at` | text | When the status last changed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |

## `money_for`
What each receipt or payment settles.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `money_id` | integer | Links to moneys |
| `doc_kind` | text | The bill this amount belongs to |
| `doc_id` | integer |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `account` | integer |  |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |

## `accounts`
The chart of accounts.

| Column | Kind | Note |
|---|---|---|
| `code` | integer |  |
| `name` | text |  |
| `type` | text |  |
| `split` | text | `line` needs a service line, `company` is always Company, `either` can be both |
| `head` | text |  |
| `grp` | text |  |
| `side` | text |  |
| `note` | text |  |
| `active` | integer | 1 in use, 0 switched off |

## `entries`
Entries in the accounts. Never changed or removed.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `dated` | text |  |
| `kind` | text | Type of row or record |
| `ref_id` | integer | The record it is about |
| `note` | text |  |
| `reverses` | integer | Links to entries |
| `user_id` | integer | Links to users |
| `who` | text |  |
| `at` | text | When |
| `seal` | text | Fingerprint of this entry and the one before it |

## `entry_lines`
Lines of an entry. They add up to zero.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `entry_id` | integer | Links to entries |
| `account` | integer | Links to accounts |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `project_id` | integer | Links to projects |
| `party_kind` | text | `customer` or `vendor` |
| `party_id` | integer |  |
| `doc_kind` | text | The bill this amount belongs to |
| `doc_id` | integer |  |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |

## `mirror`
Which document of the business folder each copied row came from, and what stopped it when something did.

| Column | Kind | Note |
|---|---|---|
| `folder` | text | Kind of document |
| `ext` | text | The document this row is copied from. Empty for a row made in Apex itself or before 0.4.0 |
| `ref_id` | integer | The record it is about |
| `sig` | text | Fingerprint of what is posted, so nothing is posted twice |
| `ver` | text | The version of the document that was copied |
| `number` | text |  |
| `problem` | text | Why it could not be copied or posted. Tried again at each start |
| `at` | text | When |

## `pcs`
PCs that may open Apex over the office link.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `name` | text |  |
| `key` | text | The secret this PC proves itself with. Anyone with this file could join as that PC, so backups are kept private |
| `added_by` | integer | Links to users |
| `created_at` | text |  |
| `seen_at` | text | When it was last used |
| `removed_at` | text |  |
| `removed_by` | integer | Links to users |

## `bank_lines`
Lines read from bank statements.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `account` | integer | Links to accounts |
| `day` | text |  |
| `text` | text |  |
| `ref` | text | Reference on the statement |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |
| `same` | integer | Counts identical lines in one statement |
| `entry_line_id` | integer | Links to entry_lines |
| `matched_by` | text |  |

## `work_series`
Recurring tasks. Each creates a row in `work` when it falls due.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `title` | text |  |
| `note` | text |  |
| `kind` | text | Type of row or record |
| `party` | text | Whom to follow up with |
| `owner_id` | integer | Links to users |
| `by_id` | integer | Links to users |
| `priority` | text |  |
| `checklist` | text | JSON |
| `every` | text | How often it repeats |
| `day_no` | integer | Day of the month it falls on |
| `lead_days` | integer | How many days before the due date the task is created |
| `next_due` | text | Due date of the next task |
| `until` | text | Last due date, or empty |
| `active` | integer | 1 in use, 0 switched off |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `work`
Tasks and follow-ups that belong to no project.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `title` | text |  |
| `note` | text |  |
| `kind` | text | `Task` or `Follow-Up` |
| `party` | text | Whom to follow up with |
| `owner_id` | integer | Links to users |
| `by_id` | integer | Links to users |
| `due` | text |  |
| `first_due` | text | The due date as first agreed |
| `priority` | text |  |
| `status` | text |  |
| `held` | text | Reason for hold |
| `checklist` | text | JSON |
| `outcome` | text | What the assignee reported |
| `ref` | text | The linked record, as kind:id, or the address of a project |
| `ref_name` | text | The name of the linked record |
| `series_id` | integer | Links to work_series |
| `ask_due` | text | New due date requested, until it is answered |
| `ask_why` | text | Reason for the request |
| `moved` | integer | How many times the due date was changed |
| `returned` | integer | How many times it was sent back |
| `returned_why` | text | What is to be corrected |
| `started_at` | text |  |
| `submitted_at` | text | When the assignee submitted it |
| `done_at` | text | When it was closed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `work_watch`
Who is kept informed of a task.

| Column | Kind | Note |
|---|---|---|
| `work_id` | integer | Links to work |
| `user_id` | integer | Links to users |

## `work_templates`
Sets of tasks that are assigned together.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `name` | text |  |
| `note` | text |  |
| `steps` | text | JSON: task, days after the start, person, priority |
| `active` | integer | 1 in use, 0 switched off |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## Rules the database keeps

Links between tables are enforced (`PRAGMA foreign_keys = ON`): a row cannot point at a record that does not exist. Each table has its first column as primary key, unless shown below.

| Table | Primary key | Unique | Indexes |
|---|---|---|---|
| `expenses` | `id` | `number` | `paid_by+status`, `project_id+status` |
| `cash_plan` | `id` | - | - |
| `advance_use` | `kind`, `ref_id`, `money_id` | - | `money_id` |
| `advance_tax` | `money_id` | - | - |
| `meta` | `key` | - | - |
| `settings` | `key` | - | - |
| `users` | `id` | `username` | - |
| `sessions` | `token` | - | - |
| `history` | `id` | - | `kind+ref_id+id` |
| `errors` | `id` | - | - |
| `series` | `key` | - | - |
| `customers` | `id` | `ext` (where set) | `gstin` (where set), `name` |
| `items` | `id` | `code` | `name` |
| `enquiries` | `id` | `number` | `status+follow_up` |
| `quotes` | `id` | `ext` (where set), `number+version` | `customer_id`, `enquiry_id`, `status+id` |
| `quote_lines` | `id` | `quote_id+pos` | - |
| `projects` | `id` | `ext` (where set), `number`, `quote_id`, `ref` (where set) | - |
| `order_lines` | `id` | `ext` (where set) | `project_id+pos` |
| `changes` | `id` | `number` | `project_id` |
| `tasks` | `id` | - | `owner_id+status+finish`, `project_id+pos` |
| `task_links` | `task_id`, `waits_for` | - | - |
| `notes` | `id` | - | `for_id+closed_at`, `kind+ref_id+id` |
| `files` | `id` | - | `kind+ref_id` |
| `site_days` | `id` | - | `project_id+day` |
| `measures` | `id` | - | `order_line_id`, `project_id` |
| `snags` | `id` | - | `project_id+status` |
| `vendors` | `id` | `ext` (where set) | `gstin` (where set), `name` |
| `needs` | `id` | - | `project_id+order_by` |
| `pos` | `id` | `ext` (where set), `number` | `project_id`, `status+due`, `vendor_id` |
| `po_lines` | `id` | `ext` (where set) | `need_id`, `po_id+pos` |
| `grns` | `id` | `ext` (where set), `number` | `po_id` |
| `grn_lines` | `id` | - | `po_line_id` |
| `stock_moves` | `id` | - | `project_id+po_line_id` |
| `vbills` | `id` | `ext` (where set), `number`, `vendor_id+bill_no+fy` (where set) | `po_id`, `status+due` |
| `vbill_lines` | `id` | - | `po_line_id`, `vbill_id+pos` |
| `vcredits` | `id` | `ext` (where set) | `vbill_id` |
| `invoices` | `id` | `ext` (where set), `number` | `project_id`, `status+due` |
| `invoice_lines` | `id` | - | `invoice_id+pos`, `order_line_id` |
| `moneys` | `id` | `ext` (where set), `number` | `party_kind+party_id`, `status+dated` |
| `money_for` | `id` | - | `doc_kind+doc_id`, `money_id` |
| `accounts` | `code` | `name` | - |
| `entries` | `id` | `number`, `reverses` (where set) | `dated`, `kind+ref_id` |
| `entry_lines` | `id` | - | `account+line`, `doc_kind+doc_id+account`, `entry_id`, `party_kind+party_id+account`, `project_id+account` |
| `mirror` | `folder`, `ext` | - | `problem` (where set) |
| `pcs` | `id` | `key` | - |
| `bank_lines` | `id` | `account+day+text+ref+amount+same`, `entry_line_id` (where set) | - |
| `work_series` | `id` | - | - |
| `work` | `id` | `series_id+first_due` | `by_id+status+due`, `owner_id+status+due` |
| `work_watch` | `work_id`, `user_id` | - | - |
| `work_templates` | `id` | - | - |
