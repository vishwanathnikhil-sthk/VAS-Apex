# Handover pack

For a developer taking over Apex. Python 3.13 or 3.14, because the link between PCs needs it.

## Run it
    python -m venv .venv
    .venv\Scripts\activate          (Windows)      source .venv/bin/activate   (Linux, Mac)
    pip install -r requirements-dev.txt
    playwright install chromium
    python run.py

To build the program, double-click `BUILD-TEST.bat` or `BUILD.bat` in the folder above `app`, or `BUILD-MAC.command` on a Mac. `.github/workflows/build.yml` builds the Windows program and both Mac versions on GitHub.

## Where things are
| File | Holds |
|---|---|
| `apex_window.py`, `apexwin/app.py` | The program. `--serve` keeps the records without a window, `--practice`, `--setup`, `--quit`, `--check REPORT` |
| `apexwin/server.py` | The one process that opens the records, on the main PC. Pages answer to that PC only |
| `apexwin/shared.py` | Records in a OneDrive folder: whose turn it is, sending, fetching, and what is set aside |
| `apex/link.py`, `apex/pages_pcs.py` | The private link between PCs, join codes, the PCs page |
| `apexwin/window.py`, `apexwin/start.py`, `apexwin/pc.py` | The window and its title bar, the first pages, and what is asked of Windows or the Mac |
| `apexwin/macwindow.py` | The window on a Mac. It takes the place of `window.py` there |
| `apex/menu.py` | Modules, sub-modules and pages of the sidebar |
| `run.py` | Pages without the window, for work on Apex itself. `--port`, `--restore FILE` |
| `apex/db.py` | Tables, upgrades, transactions, history, numbering, settings |
| `apex/access.py` | Roles, rights, passwords, sessions |
| `apex/words.py` | How a stored status or group is worded on screen. The stored word never changes |
| `apex/schema_v2.py` to `schema_v14.py`, `apex/rules/accounts.json` | Layouts 2 to 14 and the chart of accounts. Frozen once shipped |
| `apex/sales.py` | Customers, items, enquiries, quotations, orders. Screens never hold a rule |
| `apex/plan.py`, `apex/gantt.py` | Tasks, dates, critical path, progress, variation orders, daily site reports, snags |
| `apex/buy.py` | Vendors, material, orders, receipts, stock, vendor bills and their credit notes |
| `apex/bill.py` | Invoices, credit notes, e-invoice, receipts, payments, advances |
| `apex/books.py` | The entries. Everything that touches money ends in `post()`. Reports read only from here |
| `apex/tax.py`, `apex/pages_tax.py` | TDS limits, reverse charge, vendor tax details, use of GST credit, Schedule III papers. The TDS table is for tax year 2026-27: check it after each Budget |
| `trade/ui/map.js` | The dashboard map |
| `trade/` | The modules from Compass 5.2.9: `core` (rules), `api` (steps), `ui` (pages). `docs/COMPASS-MODULES.md` lists what differs |
| `trade/host.py` | Runs them for each signed-in person, on the main PC |
| `apex/work.py`, `apex/pages_team.py` | Regular work: tasks, follow-ups, recurring tasks, templates, KPIs, and their pages. The rules are in `work.py` |
| `apex/starts.py` | The three types of project: created without an order, changed, and linked to the sales order when it arrives |
| `trade/core/leads.py`, `trade/api/leads.py`, `trade/ui/leads.js` | Leads: fields, qualification, activities, closing reasons, board and pipeline figures |
| `apex/advance.py` | GST on advances for services: posted with the receipt, taken back when the advance is adjusted, recovered or refunded |
| `apex/reading.py` | Reads amounts, dates and lines from a document, for `bridge.py` |
| `apex/bridge.py` | After each save, copies the document into the project and posts its entry. `mirror` keeps what failed, and it is tried again |
| `apex/subcon.py`, `trade/ui/subcon.js` | Subcontractors. A work order is a vendor PO with `work_type` and `retention_pct`, a work measurement is its GRN, and an RA bill is its vendor bill with `retention` and `retention_releases` |
| `trade/core/paper.py` | The common parts of the printed documents: page, company details, items table in its looks, totals, terms, signatures. The documents themselves are in `orderpdf.py`, `billpdf.py` and `logipdf.py`, and the letters in `letterpdf.py` |
| `trade/core/paperparts.py`, `trade/ui/printparts.js` | The optional parts of each document. The one list: add a part here, and read it in the document as `px.on["name"]`. A letter's own text parts are in `letters.py`, between `{?name}` and `{/name}` |
| `trade/core/measurement.py` | Measurement by sales order line: `for_line` on a measured line, never `so_line`, which would count it as material received |
| `trade/core/inspection.py`, `trade/api/inspection.py`, `trade/ui/mir.js` | Material inspection requests |
| `tools/make_print_fonts.py` | Makes the fonts of the prints in `trade/fonts` from Inter and Manrope |
| `apex/expense.py`, `apex/pages_subcon.py` | Site expenses, reimbursements, and the pages for them and for subcontractors |
| `apex/expected.py` | The cash flow forecast and its planned items |
| `trade/core/modules.py` | The modules that can be disabled, and what each covers. The one list: add a step, page or report of a module here |
| `apex/pages_trade.py` | The addresses round them, and the upgrade from 0.3.0 |
| `apex/files.py`, `apex/export.py` | Photos and papers. Excel files |
| `apex/rules/` | GST and money (`calc.py`), pricing, Excel reading. `calc.py`, `importer.py` and `textclean.py` came from Compass 5.2.9 |
| `apex/desk.py` | What the dashboard shows |
| `apex/printing.py` | The PDFs |
| `apex/backup.py` | Backup, checking, restore |
| `apex/web.py`, `apex/pages_work.py`, `apex/pages_money.py` | Pages and the security round them |
| `apex/static/tokens.css` | Every colour, text size and corner. Nowhere else |

## Rules for a change
1. Name the principles it touches. Write its test with it.
2. A database change is a new number in `MIGRATIONS`. Never edit one that has shipped.
3. Every new page needs `@need("right")`. A test fails without it.
4. Every save goes through `tx()` and checks `rev`.
5. Money is Decimal, or whole paise in the database. Never a float.
6. Entries, issued invoices, posted vendor bills and payments are never updated. The database refuses it. Reverse and post again.
7. After a database change, run `python tools/layout.py`.

## Release
1. Raise `__version__` in `apex/__init__.py` and add its heading to `CHANGELOG.md`.
2. `ruff check .` and `python -m pytest`. All must pass.
3. Restore a copy of the real data and start the new version on it, with `APEX_DATA` set to a test folder.
4. Fill in `docs/SCORECARD.md`, then `python tools/package.py` for the source zip.
5. On Windows, or under Wine, with Python 3.13 or 3.14 and `requirements-window.txt`: `python tools/build_windows.py`. It tests the finished program before it zips it.
6. Open the new folder on a real Windows PC and join a second PC to it.
7. Keep the previous zips.

## Tests
`test_static` checks the code. `test_access`, `test_forms`, `test_screens`, `test_recovery`, `test_print` and `test_speed` check pages, forms, screens and recovery. `test_rules`, `test_process`, `test_books` and `test_simulation` check the rules, with months of random use. Set `APEX_SEEDS=40` for a longer run. `test_whole_job` does one job through the pages from order to closed project, `test_many_pcs` has twelve PCs press at once, `test_link` tries the link between PCs with real connections, right and wrong keys and a main PC that goes away, and `test_program` starts, stops and replaces the program.

## How the link works
The main PC listens on TCP 8061 and answers a search on UDP 8062. Its pages listen on 127.0.0.1:8060 only. Each joined PC holds a 256-bit key and opens a TLS 1.2 connection with it (ECDHE-PSK, ChaCha20-Poly1305), then its own window is served through that connection. There is no certificate and no web address. A join code is a key that works for 30 minutes, and 20 wrong tries end it.

## How records in OneDrive work
SQLite in a synced folder gets damaged, so each PC works in its own data folder and `apexwin/shared.py` carries whole copies. A PC takes a turn: the next number, in `Turns/<its key>.json`, which only it writes. `Records/` holds the packed copies with their fingerprints. The highest turn counts, and of two equal ones the smaller key, so every PC finds the same winner without a server. `line` in a turn lists the copies it goes on from, which tells whether a PC's last work is in the present records. If not, it goes to `Set Aside`. Nothing is merged. A turn ends about a minute after no window needs it. PCs on the network use the link, with a key worked out from the secret in `Apex Office.json`. Real OneDrive is not in the tests: `bring()` in `test_shared` takes its place, late, out of order or not at all. `test_no_entry_is_ever_lost` is the one to run with more seeds after a change. `test_shared_pcs` runs the real programs.

## To close G4
A second person builds a release from this page alone, and signs here with the date: ____________
