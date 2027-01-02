# Data layout, version 16

Everything is in one SQLite file, `apex.db`, an open format that many free tools can read. On Windows it is in `%LOCALAPPDATA%\VijethaArc\Apex`. Photos and papers are in the `files` folder beside it. Quotations, orders, purchases, bills and payments are JSON in the table `docs`, one row for each document. The rows with an `ext` value here are copies made from those files. `secret.key` signs the sign-in cookies.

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
| `post` | text |  |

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
| `purpose` | text |  |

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
| `order_line_id` | integer |  |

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

## `docs`
Documents: quotations, orders, purchases, receipts, bills and payments, as JSON.

| Column | Kind | Note |
|---|---|---|
| `path` | text |  |
| `folder` | text | Kind of document |
| `data` | text |  |
| `mt` | integer |  |

## `set_aside`
The version of a record that did not count when two PCs changed it at the same time.

| Column | Kind | Note |
|---|---|---|
| `key` | text |  |
| `at` | text | When |
| `path` | text |  |
| `name` | text |  |
| `who` | text |  |
| `pc` | text |  |
| `kept` | text |  |
| `data` | text |  |
| `done_at` | text | When it was closed |
| `done_by` | text |  |

## `opps`
Opportunities.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `lead` | text |  |
| `customer` | text | Customer details as they were that day, JSON |
| `contact` | text |  |
| `phone` | text |  |
| `email` | text |  |
| `gstin` | text |  |
| `state_code` | text | GST state code |
| `title` | text |  |
| `site` | text |  |
| `city` | text |  |
| `requirement` | text |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `sector` | text |  |
| `source` | text |  |
| `known` | integer |  |
| `value` | integer | Paise, before GST |
| `chance` | integer |  |
| `month` | text |  |
| `owner_id` | integer | Links to users |
| `consultant` | text |  |
| `competitor` | text |  |
| `next_on` | text |  |
| `next_what` | text |  |
| `stage` | text |  |
| `stage_at` | text |  |
| `reason` | text |  |
| `quote` | text |  |
| `ordered` | text |  |
| `closed_at` | text |  |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `opp_stages`
When an opportunity reached each stage.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `opp_id` | integer | Links to opps |
| `stage` | text |  |
| `at` | text | When |
| `user_id` | integer | Links to users |

## `calls`
Follow-ups with customers and vendors, and what they promised.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `kind` | text | Type of row or record |
| `ref` | text | The linked record, as kind:id, or the address of a project |
| `on_day` | text |  |
| `how` | text |  |
| `note` | text |  |
| `promised` | text |  |
| `next_on` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |

## `packages`
Parts of a job, such as False Ceiling or CCTV.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `name` | text |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `active` | integer | 1 in use, 0 switched off |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |

## `designs`
Design work for an opportunity.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `opp_id` | integer | Links to opps |
| `title` | text |  |
| `note` | text |  |
| `owner_id` | integer | Links to users |
| `due` | text |  |
| `status` | text |  |
| `paid` | integer |  |
| `by_id` | integer | Links to users |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `deliverables`
Drawings and papers of a design.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `design_id` | integer | Links to designs |
| `name` | text |  |
| `kind` | text | Type of row or record |
| `package` | text |  |
| `owner_id` | integer | Links to users |
| `due` | text |  |
| `version` | integer |  |
| `status` | text |  |
| `approved_by` | integer | Links to users |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `remarks`
Review comments on a deliverable or a BOQ.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `kind` | text | Type of row or record |
| `ref_id` | integer | The record it is about |
| `line_id` | integer |  |
| `source` | text |  |
| `who` | text |  |
| `text` | text |  |
| `reply` | text |  |
| `status` | text |  |
| `for_id` | integer | Links to users |
| `user_id` | integer | Links to users |
| `at` | text | When |
| `closed_at` | text |  |
| `closed_by` | integer | Links to users |

## `boqs`
Final BOQs. Each version is its own row.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `version` | integer |  |
| `opp_id` | integer | Links to opps |
| `title` | text |  |
| `status` | text |  |
| `reason` | text |  |
| `by_id` | integer | Links to users |
| `frozen_by` | integer | Links to users |
| `frozen_at` | text |  |
| `quote` | text |  |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `boq_lines`
Lines of a BOQ, with the budget, margin and selling rate of each.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `boq_id` | integer | Links to boqs |
| `pos` | integer | Order on the page |
| `uid` | text |  |
| `package` | text |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `section` | text |  |
| `descr` | text |  |
| `make` | text |  |
| `model` | text |  |
| `alternatives` | text |  |
| `hsn` | text |  |
| `unit` | text |  |
| `qty` | text |  |
| `gst_pct` | text |  |
| `budget` | text | Paise |
| `budget_note` | text |  |
| `added` | text |  |
| `margin` | text |  |
| `rate` | text | Rupees for one unit, as text |

## `rfqs`
RFQs to vendors.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `purpose` | text |  |
| `boq_id` | integer | Links to boqs |
| `project_id` | integer | Links to projects |
| `request_id` | integer |  |
| `title` | text |  |
| `reply_by` | text |  |
| `note` | text |  |
| `status` | text |  |
| `by_id` | integer | Links to users |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `rfq_lines`
Lines of an RFQ.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `rfq_id` | integer | Links to rfqs |
| `pos` | integer | Order on the page |
| `boq_line_id` | integer | Links to boq_lines |
| `order_line_id` | integer |  |
| `request_line_id` | integer |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `descr` | text |  |
| `make` | text |  |
| `hsn` | text |  |
| `unit` | text |  |
| `qty` | text |  |
| `gst_pct` | text |  |

## `rfq_vendors`
Vendors that an RFQ goes to.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `rfq_id` | integer | Links to rfqs |
| `vendor` | text |  |
| `master` | text |  |
| `email` | text |  |
| `status` | text |  |
| `sent_at` | text |  |

## `offers`
Prices of a vendor. Each round is its own row and is never changed.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `rfq_vendor_id` | integer | Links to rfq_vendors |
| `round` | integer |  |
| `dated` | text |  |
| `valid_until` | text |  |
| `ref` | text | The linked record, as kind:id, or the address of a project |
| `delivery` | text |  |
| `warranty` | text |  |
| `terms` | text |  |
| `freight` | integer |  |
| `packing` | integer |  |
| `insurance` | integer |  |
| `customs` | integer |  |
| `spoke_to` | text |  |
| `note` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |

## `offer_rates`
The rate of each line in one round.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `offer_id` | integer | Links to offers |
| `rfq_line_id` | integer | Links to rfq_lines |
| `rate` | text | Rupees for one unit, as text |

## `locks`
Locked prices: one vendor and one round for a quantity of a line.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `rfq_line_id` | integer | Links to rfq_lines |
| `boq_uid` | text |  |
| `boq_id` | integer |  |
| `offer_id` | integer | Links to offers |
| `vendor` | text |  |
| `master` | text |  |
| `qty` | text |  |
| `rate` | text | Rupees for one unit, as text |
| `landed` | text |  |
| `first_rate` | text |  |
| `valid_until` | text |  |
| `reason` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |
| `undone_at` | text |  |
| `undone_why` | text |  |
| `po` | text |  |

## `margin_calls`
Margin decisions, each on the figures of that day.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `boq_id` | integer | Links to boqs |
| `cost` | integer | Rupees for one unit, as text |
| `sell` | integer |  |
| `margin` | text |  |
| `mark` | text |  |
| `note` | text |  |
| `status` | text |  |
| `asked_by` | integer | Links to users |
| `asked_at` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |

## `requests`
Purchase and material requests.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `kind` | text | Type of row or record |
| `purpose` | text |  |
| `project_id` | integer | Links to projects |
| `needed` | text |  |
| `note` | text |  |
| `status` | text |  |
| `outside` | integer |  |
| `reason` | text |  |
| `by_id` | integer | Links to users |
| `decided_by` | integer | Links to users |
| `decided_at` | text |  |
| `accepted_at` | text |  |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |
| `created_at` | text |  |

## `request_lines`
Lines of a request.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `request_id` | integer | Links to requests |
| `pos` | integer | Order on the page |
| `order_line_id` | integer |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `descr` | text |  |
| `make` | text |  |
| `hsn` | text |  |
| `unit` | text |  |
| `qty` | text |  |
| `cost` | text | Rupees for one unit, as text |
| `gst_pct` | text |  |

## `stores`
The central store and the store of each site.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `name` | text |  |
| `kind` | text | Type of row or record |
| `project_id` | integer | Links to projects |
| `state_code` | text | GST state code |
| `active` | integer | 1 in use, 0 switched off |

## `lots`
What came into a store, with its cost.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `store_id` | integer | Links to stores |
| `item` | text |  |
| `descr` | text |  |
| `unit` | text |  |
| `line` | text | `in` Interiors, `it` IT & ELV, `re` Renewable Energy, `co` Consulting |
| `order_line_id` | integer |  |
| `qty` | text |  |
| `cost` | text | Rupees for one unit, as text |
| `day` | text |  |
| `ref_kind` | text |  |
| `ref` | text | The linked record, as kind:id, or the address of a project |
| `ref_line` | text |  |
| `from_lot` | integer | Links to lots |
| `user_id` | integer | Links to users |
| `at` | text | When |

## `lot_uses`
What left a lot: transfer, use, wastage or a stock count.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `lot_id` | integer | Links to lots |
| `kind` | text | Type of row or record |
| `qty` | text |  |
| `day` | text |  |
| `project_id` | integer |  |
| `po` | text |  |
| `note` | text |  |
| `ref_kind` | text |  |
| `ref` | text | The linked record, as kind:id, or the address of a project |
| `request_line_id` | integer |  |
| `user_id` | integer | Links to users |
| `at` | text | When |

## `tests`
Tested and commissioned quantities of an order line.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `order_line_id` | integer | Links to order_lines |
| `step` | text |  |
| `day` | text |  |
| `qty` | text |  |
| `report` | text |  |
| `note` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |

## `line_steps`
The steps that an order line needs, its location and package.

| Column | Kind | Note |
|---|---|---|
| `order_line_id` | integer | Links to order_lines |
| `steps` | text | JSON: task, days after the start, person, priority |
| `place` | text |  |
| `package` | text |  |

## `workers`
Our people who work at sites.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `name` | text |  |
| `trade` | text |  |
| `user_id` | integer | Links to users |
| `active` | integer | 1 in use, 0 switched off |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |

## `day_rates`
The day rate of a person, from a date.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `worker_id` | integer | Links to workers |
| `from_day` | text |  |
| `rate` | integer | Rupees for one unit, as text |

## `attendance`
Who was at which site on a day.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `day` | text |  |
| `worker_id` | integer | Links to workers |
| `vendor` | text |  |
| `people` | integer |  |
| `part` | text |  |
| `note` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |

## `site_sheets`
Excel site sheets that were made, and when each was imported.

| Column | Kind | Note |
|---|---|---|
| `key` | text |  |
| `project_id` | integer | Links to projects |
| `day` | text |  |
| `made_by` | integer | Links to users |
| `made_at` | text |  |
| `in_by` | integer | Links to users |
| `in_at` | text |  |

## `papers`
Kick-off, handover and review records of a project.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `kind` | text | Type of row or record |
| `data` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |

## `recoveries`
What is to be recovered from a subcontractor.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `vendor` | text |  |
| `project_id` | integer | Links to projects |
| `po` | text |  |
| `kind` | text | Type of row or record |
| `day` | text |  |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |
| `note` | text |  |
| `ref` | text | The linked record, as kind:id, or the address of a project |
| `status` | text |  |
| `bill` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |
| `done_by` | integer | Links to users |
| `done_at` | text | When it was closed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |

## `bill_steps`
When a subcontractor’s bill was received, measured and certified.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `bill` | text |  |
| `step` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |
| `note` | text |  |

## `cash_held`
Site cash given, spent and returned.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `number` | text |  |
| `user_id` | integer | Links to users |
| `project_id` | integer | Links to projects |
| `kind` | text | Type of row or record |
| `dated` | text |  |
| `amount` | integer | Paise. In the accounts, debits are above zero and credits below |
| `account` | integer |  |
| `note` | text |  |
| `money_id` | integer |  |
| `status` | text |  |
| `by_id` | integer | Links to users |
| `at` | text | When |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |

## `pay_stages`
Payment stages of an order.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `project_id` | integer | Links to projects |
| `pos` | integer | Order on the page |
| `name` | text |  |
| `due_on` | text |  |
| `pct` | text |  |
| `lines` | text | JSON |
| `days` | integer |  |
| `dated` | text |  |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |

## `tally_files`
Files made for Tally, and the entries in each.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `name` | text |  |
| `since` | text |  |
| `upto` | text |  |
| `status` | text |  |
| `entries` | text |  |
| `sums` | text |  |
| `made_by` | integer | Links to users |
| `made_at` | text |  |
| `sent_at` | text |  |
| `confirmed_at` | text |  |
| `note` | text |  |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |

## `vendor_checks`
Checks of new vendors and of changed bank details.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `master` | text |  |
| `vendor` | text |  |
| `what` | text |  |
| `bank` | text |  |
| `status` | text |  |
| `by_id` | integer | Links to users |
| `at` | text | When |
| `decided_by` | integer | Links to users |
| `decided_at` | text |  |
| `reason` | text |  |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |

## `passed`
Checks that were passed with a reason, and steps that were skipped.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `process` | integer |  |
| `what` | text |  |
| `url` | text |  |
| `reason` | text |  |
| `user_id` | integer | Links to users |
| `at` | text | When |

## `actions`
Improvement actions of the monthly review.

| Column | Kind | Note |
|---|---|---|
| `id` | integer |  |
| `month` | text |  |
| `process` | integer |  |
| `what` | text |  |
| `cause` | text |  |
| `action` | text |  |
| `owner_id` | integer | Links to users |
| `due` | text |  |
| `result` | text |  |
| `status` | text |  |
| `by_id` | integer | Links to users |
| `at` | text | When |
| `done_at` | text | When it was closed |
| `rev` | integer | Goes up by one at each save, so two people cannot overwrite each other |

## `here_state`
What this PC knows of itself in the exchange: its number and its clock.

| Column | Kind | Note |
|---|---|---|
| `key` | text |  |
| `value` | text | Paise, before GST |

## `here_changes`
What changed on this PC since its last packet.

| Column | Kind | Note |
|---|---|---|
| `seq` | integer |  |
| `tbl` | text |  |
| `op` | text |  |
| `old` | text |  |
| `new` | text |  |

## `here_out`
Packets of this PC that are still to be written to OneDrive.

| Column | Kind | Note |
|---|---|---|
| `n` | integer |  |
| `data` | blob |  |

## `here_files`
Files of other PCs that were read.

| Column | Kind | Note |
|---|---|---|
| `path` | text |  |
| `sha` | text | Fingerprint and file name |
| `size` | integer |  |
| `mt` | integer |  |

## `sync_rows`
Which PC changed which columns of a row last, and when.

| Column | Kind | Note |
|---|---|---|
| `tbl` | text |  |
| `pk` | text |  |
| `stamps` | text |  |

## `sync_gone`
Rows that were removed, so that an older change does not bring them back.

| Column | Kind | Note |
|---|---|---|
| `tbl` | text |  |
| `pk` | text |  |
| `stamp` | text |  |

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
| `po_lines` | `id` | `ext` (where set) | `need_id`, `order_line_id`, `po_id+pos` |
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
| `entries` | `id` | `number` | `dated`, `kind+ref_id`, `reverses` (where set) |
| `entry_lines` | `id` | - | `account+line`, `doc_kind+doc_id+account`, `entry_id`, `party_kind+party_id+account`, `project_id+account` |
| `mirror` | `folder`, `ext` | - | `problem` (where set) |
| `pcs` | `id` | `key` | - |
| `bank_lines` | `id` | `account+day+text+ref+amount+same`, `entry_line_id` (where set) | - |
| `work_series` | `id` | - | - |
| `work` | `id` | `series_id+first_due` | `by_id+status+due`, `owner_id+status+due` |
| `work_watch` | `work_id`, `user_id` | - | - |
| `work_templates` | `id` | - | - |
| `docs` | `path` | - | `folder+mt` |
| `set_aside` | `key` | - | - |
| `opps` | `id` | `number` | `stage+next_on` |
| `opp_stages` | `id` | - | `opp_id` |
| `calls` | `id` | - | `kind+ref` |
| `packages` | `id` | `name` | - |
| `designs` | `id` | `number` | `opp_id` |
| `deliverables` | `id` | - | `design_id` |
| `remarks` | `id` | - | `kind+ref_id+status` |
| `boqs` | `id` | `number+version` | `opp_id` |
| `boq_lines` | `id` | - | `boq_id+pos` |
| `rfqs` | `id` | `number` | `status+reply_by` |
| `rfq_lines` | `id` | - | `rfq_id+pos` |
| `rfq_vendors` | `id` | - | `rfq_id` |
| `offers` | `id` | - | `rfq_vendor_id+round` |
| `offer_rates` | `id` | - | `offer_id` |
| `locks` | `id` | - | `boq_id+boq_uid`, `rfq_line_id` |
| `margin_calls` | `id` | - | `boq_id` |
| `requests` | `id` | `number` | `status+needed` |
| `request_lines` | `id` | - | `request_id+pos` |
| `stores` | `id` | `name` | - |
| `lots` | `id` | - | `ref_kind+ref`, `store_id+item+day` |
| `lot_uses` | `id` | - | `lot_id`, `ref_kind+ref` |
| `tests` | `id` | - | `order_line_id+step` |
| `line_steps` | `order_line_id` | - | - |
| `workers` | `id` | - | - |
| `day_rates` | `id` | - | `worker_id+from_day` |
| `attendance` | `id` | - | `project_id+day`, `worker_id+day` |
| `site_sheets` | `key` | - | - |
| `papers` | `id` | - | `project_id+kind` |
| `recoveries` | `id` | - | `vendor+status` |
| `bill_steps` | `id` | - | `bill` |
| `cash_held` | `id` | `number` | `user_id` |
| `pay_stages` | `id` | - | `project_id+pos` |
| `tally_files` | `id` | - | - |
| `vendor_checks` | `id` | - | `master+status` |
| `passed` | `id` | - | `at` |
| `actions` | `id` | - | `status+due` |
| `here_state` | `key` | - | - |
| `here_changes` | `seq` | - | - |
| `here_out` | `n` | - | - |
| `here_files` | `path` | - | - |
| `sync_rows` | `tbl`, `pk` | - | - |
| `sync_gone` | `tbl`, `pk` | - | - |
