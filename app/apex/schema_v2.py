"""Layout 2: planning, purchase, billing and accounts. Shipped with Apex 0.2.0, so it is never edited again; a change is layout 3."""
import json
from pathlib import Path

_CHART = json.loads((Path(__file__).parent / "rules" / "accounts.json").read_text(encoding="utf-8"))


def _q(s):
    return "'" + str(s).replace("'", "''") + "'"


V2 = """
ALTER TABLE customers ADD COLUMN city TEXT NOT NULL DEFAULT '';
ALTER TABLE customers ADD COLUMN pin TEXT NOT NULL DEFAULT '';
ALTER TABLE projects ADD COLUMN extra_value INTEGER NOT NULL DEFAULT 0;
ALTER TABLE projects ADD COLUMN extra_budget INTEGER NOT NULL DEFAULT 0;
ALTER TABLE projects ADD COLUMN retention_pct TEXT NOT NULL DEFAULT '0';
ALTER TABLE projects ADD COLUMN pay_days INTEGER NOT NULL DEFAULT 30;

CREATE TABLE order_lines (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), change_id INTEGER REFERENCES changes(id), pos INTEGER NOT NULL,
  line TEXT NOT NULL, part TEXT NOT NULL DEFAULT '', no TEXT NOT NULL, descr TEXT NOT NULL, make TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '',
  unit TEXT NOT NULL, qty TEXT NOT NULL, rate TEXT NOT NULL, cost TEXT NOT NULL, gst_pct TEXT NOT NULL, disc_pct TEXT NOT NULL DEFAULT '0');
CREATE INDEX order_lines_project ON order_lines(project_id, pos);
CREATE TABLE changes (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, project_id INTEGER NOT NULL REFERENCES projects(id), title TEXT NOT NULL, reason TEXT NOT NULL,
  days INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, lines TEXT NOT NULL, value INTEGER NOT NULL DEFAULT 0, cost INTEGER NOT NULL DEFAULT 0,
  customer_ref TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id), submitted_by INTEGER REFERENCES users(id),
  approved_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX changes_project ON changes(project_id);
CREATE TABLE tasks (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), phase TEXT NOT NULL, title TEXT NOT NULL, line TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'Task', owner_id INTEGER REFERENCES users(id), team TEXT NOT NULL DEFAULT '', start TEXT NOT NULL, finish TEXT NOT NULL,
  base_start TEXT NOT NULL DEFAULT '', base_finish TEXT NOT NULL DEFAULT '', done_pct INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, held TEXT NOT NULL DEFAULT '',
  checklist TEXT NOT NULL DEFAULT '[]', note TEXT NOT NULL DEFAULT '', pos INTEGER NOT NULL DEFAULT 0, done_at TEXT NOT NULL DEFAULT '',
  rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX tasks_project ON tasks(project_id, pos);
CREATE INDEX tasks_owner ON tasks(owner_id, status, finish);
CREATE TABLE task_links (task_id INTEGER NOT NULL REFERENCES tasks(id), waits_for INTEGER NOT NULL REFERENCES tasks(id), PRIMARY KEY (task_id, waits_for));
CREATE TABLE notes (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref_id INTEGER NOT NULL, at TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id), text TEXT NOT NULL,
  for_id INTEGER REFERENCES users(id), closed_at TEXT NOT NULL DEFAULT '');
CREATE INDEX notes_ref ON notes(kind, ref_id, id);
CREATE INDEX notes_for ON notes(for_id, closed_at);
CREATE TABLE files (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref_id INTEGER NOT NULL, name TEXT NOT NULL, type TEXT NOT NULL, size INTEGER NOT NULL, sha TEXT NOT NULL,
  at TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id));
CREATE INDEX files_ref ON files(kind, ref_id);
CREATE TABLE site_days (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), day TEXT NOT NULL, people INTEGER NOT NULL DEFAULT 0, weather TEXT NOT NULL DEFAULT '',
  work TEXT NOT NULL, held_by TEXT NOT NULL DEFAULT '', held TEXT NOT NULL DEFAULT '', days_lost TEXT NOT NULL DEFAULT '0', user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
CREATE INDEX site_days_project ON site_days(project_id, day);
CREATE TABLE measures (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), order_line_id INTEGER NOT NULL REFERENCES order_lines(id), day TEXT NOT NULL,
  qty TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
CREATE INDEX measures_line ON measures(order_line_id);
CREATE INDEX measures_project ON measures(project_id);
CREATE TABLE snags (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), title TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', line TEXT NOT NULL,
  owner_id INTEGER NOT NULL REFERENCES users(id), due TEXT NOT NULL, status TEXT NOT NULL, raised_by INTEGER NOT NULL REFERENCES users(id),
  fixed_by INTEGER REFERENCES users(id), rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX snags_project ON snags(project_id, status);

CREATE TABLE vendors (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, kind TEXT NOT NULL, gstin TEXT NOT NULL DEFAULT '', state_code TEXT NOT NULL, address TEXT NOT NULL DEFAULT '',
  contact TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', msme TEXT NOT NULL DEFAULT '', tds_kind TEXT NOT NULL DEFAULT '',
  tds_pct TEXT NOT NULL DEFAULT '0', pay_days INTEGER NOT NULL DEFAULT 30, active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX vendors_name ON vendors(name);
CREATE TABLE needs (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), order_line_id INTEGER REFERENCES order_lines(id), line TEXT NOT NULL, descr TEXT NOT NULL,
  unit TEXT NOT NULL, qty TEXT NOT NULL, on_site TEXT NOT NULL, lead_days INTEGER NOT NULL, order_by TEXT NOT NULL, cost TEXT NOT NULL DEFAULT '0',
  dropped INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX needs_project ON needs(project_id, order_by);
CREATE TABLE pos (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, vendor_id INTEGER NOT NULL REFERENCES vendors(id), project_id INTEGER REFERENCES projects(id),
  dated TEXT NOT NULL, due TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', terms TEXT NOT NULL DEFAULT '', retention_pct TEXT NOT NULL DEFAULT '0', status TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '', needs_ok TEXT NOT NULL DEFAULT '', taxable INTEGER NOT NULL DEFAULT 0, tax INTEGER NOT NULL DEFAULT 0, grand INTEGER NOT NULL DEFAULT 0,
  owner_id INTEGER NOT NULL REFERENCES users(id), submitted_by INTEGER REFERENCES users(id), approved_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL,
  rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX pos_status ON pos(status, due);
CREATE INDEX pos_project ON pos(project_id);
CREATE INDEX pos_vendor ON pos(vendor_id);
CREATE TABLE po_lines (
  id INTEGER PRIMARY KEY, po_id INTEGER NOT NULL REFERENCES pos(id), pos INTEGER NOT NULL, need_id INTEGER REFERENCES needs(id), line TEXT NOT NULL,
  account INTEGER NOT NULL REFERENCES accounts(code), descr TEXT NOT NULL, hsn TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL, qty TEXT NOT NULL, rate TEXT NOT NULL, gst_pct TEXT NOT NULL);
CREATE INDEX po_lines_po ON po_lines(po_id, pos);
CREATE INDEX po_lines_need ON po_lines(need_id);
CREATE TABLE grns (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, po_id INTEGER NOT NULL REFERENCES pos(id), day TEXT NOT NULL, challan TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
  user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
CREATE INDEX grns_po ON grns(po_id);
CREATE TABLE grn_lines (
  id INTEGER PRIMARY KEY, grn_id INTEGER NOT NULL REFERENCES grns(id), po_line_id INTEGER NOT NULL REFERENCES po_lines(id), qty TEXT NOT NULL, rejected TEXT NOT NULL DEFAULT '0');
CREATE INDEX grn_lines_line ON grn_lines(po_line_id);
CREATE TABLE stock_moves (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), po_line_id INTEGER NOT NULL REFERENCES po_lines(id), kind TEXT NOT NULL, qty TEXT NOT NULL,
  day TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
CREATE INDEX stock_moves_project ON stock_moves(project_id, po_line_id);
CREATE TABLE vbills (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, vendor_id INTEGER NOT NULL REFERENCES vendors(id), po_id INTEGER REFERENCES pos(id), project_id INTEGER REFERENCES projects(id),
  bill_no TEXT NOT NULL COLLATE NOCASE, bill_date TEXT NOT NULL, fy TEXT NOT NULL, due TEXT NOT NULL, reverse_charge INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '', needs_ok TEXT NOT NULL DEFAULT '', taxable INTEGER NOT NULL, cgst INTEGER NOT NULL, sgst INTEGER NOT NULL, igst INTEGER NOT NULL, round_off INTEGER NOT NULL,
  total INTEGER NOT NULL, tds_kind TEXT NOT NULL DEFAULT '', tds INTEGER NOT NULL DEFAULT 0, retention INTEGER NOT NULL DEFAULT 0, payable INTEGER NOT NULL, in_2b TEXT NOT NULL DEFAULT '',
  entered_by INTEGER NOT NULL REFERENCES users(id), approved_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE UNIQUE INDEX vbills_once ON vbills(vendor_id, bill_no, fy) WHERE status <> 'Cancelled';
CREATE INDEX vbills_status ON vbills(status, due);
CREATE INDEX vbills_po ON vbills(po_id);
CREATE TABLE vbill_lines (
  id INTEGER PRIMARY KEY, vbill_id INTEGER NOT NULL REFERENCES vbills(id), pos INTEGER NOT NULL, po_line_id INTEGER REFERENCES po_lines(id), line TEXT NOT NULL,
  account INTEGER NOT NULL REFERENCES accounts(code), descr TEXT NOT NULL, qty TEXT NOT NULL, rate TEXT NOT NULL, gst_pct TEXT NOT NULL, amount INTEGER NOT NULL);
CREATE INDEX vbill_lines_bill ON vbill_lines(vbill_id, pos);
CREATE INDEX vbill_lines_po ON vbill_lines(po_line_id);
CREATE TABLE vcredits (
  id INTEGER PRIMARY KEY, vbill_id INTEGER NOT NULL REFERENCES vbills(id), note_no TEXT NOT NULL, dated TEXT NOT NULL, reason TEXT NOT NULL, amount INTEGER NOT NULL,
  cgst INTEGER NOT NULL, sgst INTEGER NOT NULL, igst INTEGER NOT NULL, round_off INTEGER NOT NULL, total INTEGER NOT NULL, advance INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Posted',
  user_id INTEGER NOT NULL REFERENCES users(id), rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX vcredits_bill ON vcredits(vbill_id);

CREATE TABLE invoices (
  id INTEGER PRIMARY KEY, number TEXT UNIQUE, kind TEXT NOT NULL, project_id INTEGER NOT NULL REFERENCES projects(id), against_id INTEGER REFERENCES invoices(id), customer TEXT NOT NULL,
  dated TEXT NOT NULL, due TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, taxable INTEGER NOT NULL DEFAULT 0, cgst INTEGER NOT NULL DEFAULT 0, sgst INTEGER NOT NULL DEFAULT 0,
  igst INTEGER NOT NULL DEFAULT 0, round_off INTEGER NOT NULL DEFAULT 0, grand INTEGER NOT NULL DEFAULT 0, retention INTEGER NOT NULL DEFAULT 0, advance INTEGER NOT NULL DEFAULT 0,
  retention_due TEXT NOT NULL DEFAULT '', irn TEXT NOT NULL DEFAULT '', ack_no TEXT NOT NULL DEFAULT '', ack_at TEXT NOT NULL DEFAULT '', qr TEXT NOT NULL DEFAULT '',
  owner_id INTEGER NOT NULL REFERENCES users(id), issued_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX invoices_project ON invoices(project_id);
CREATE INDEX invoices_status ON invoices(status, due);
CREATE TABLE invoice_lines (
  id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id), pos INTEGER NOT NULL, order_line_id INTEGER REFERENCES order_lines(id), line TEXT NOT NULL,
  account INTEGER NOT NULL REFERENCES accounts(code), descr TEXT NOT NULL, hsn TEXT NOT NULL, unit TEXT NOT NULL, qty TEXT NOT NULL, rate TEXT NOT NULL, gst_pct TEXT NOT NULL, amount INTEGER NOT NULL);
CREATE INDEX invoice_lines_bill ON invoice_lines(invoice_id, pos);
CREATE INDEX invoice_lines_order ON invoice_lines(order_line_id);
CREATE TABLE moneys (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, party_kind TEXT NOT NULL, party_id INTEGER, project_id INTEGER REFERENCES projects(id), dated TEXT NOT NULL,
  account INTEGER NOT NULL REFERENCES accounts(code), amount INTEGER NOT NULL, tds INTEGER NOT NULL DEFAULT 0, gst_tds INTEGER NOT NULL DEFAULT 0, mode TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, entered_by INTEGER NOT NULL REFERENCES users(id), approved_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL,
  rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX moneys_party ON moneys(party_kind, party_id);
CREATE INDEX moneys_status ON moneys(status, dated);
CREATE TABLE money_for (
  id INTEGER PRIMARY KEY, money_id INTEGER NOT NULL REFERENCES moneys(id), doc_kind TEXT NOT NULL, doc_id INTEGER, line TEXT NOT NULL DEFAULT '', account INTEGER, amount INTEGER NOT NULL);
CREATE INDEX money_for_money ON money_for(money_id);
CREATE INDEX money_for_doc ON money_for(doc_kind, doc_id);

CREATE TABLE accounts (
  code INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, type TEXT NOT NULL, split TEXT NOT NULL, head TEXT NOT NULL, grp TEXT NOT NULL, side TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE entries (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, dated TEXT NOT NULL, kind TEXT NOT NULL, ref_id INTEGER, note TEXT NOT NULL, reverses INTEGER REFERENCES entries(id),
  user_id INTEGER REFERENCES users(id), who TEXT NOT NULL, at TEXT NOT NULL, seal TEXT NOT NULL);
CREATE INDEX entries_dated ON entries(dated);
CREATE INDEX entries_ref ON entries(kind, ref_id);
CREATE UNIQUE INDEX entries_reversed_once ON entries(reverses) WHERE reverses IS NOT NULL;
CREATE TABLE entry_lines (
  id INTEGER PRIMARY KEY, entry_id INTEGER NOT NULL REFERENCES entries(id), account INTEGER NOT NULL REFERENCES accounts(code), line TEXT NOT NULL, project_id INTEGER REFERENCES projects(id),
  party_kind TEXT NOT NULL DEFAULT '', party_id INTEGER, doc_kind TEXT NOT NULL DEFAULT '', doc_id INTEGER, amount INTEGER NOT NULL CHECK (amount <> 0));
CREATE INDEX entry_lines_entry ON entry_lines(entry_id);
CREATE INDEX entry_lines_account ON entry_lines(account, line);
CREATE INDEX entry_lines_doc ON entry_lines(doc_kind, doc_id, account);
CREATE INDEX entry_lines_project ON entry_lines(project_id, account);
CREATE INDEX entry_lines_party ON entry_lines(party_kind, party_id, account);
CREATE TABLE bank_lines (
  id INTEGER PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts(code), day TEXT NOT NULL, text TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '', amount INTEGER NOT NULL, same INTEGER NOT NULL,
  entry_line_id INTEGER REFERENCES entry_lines(id), matched_by TEXT NOT NULL DEFAULT '', UNIQUE(account, day, text, ref, amount, same));
CREATE UNIQUE INDEX bank_lines_once ON bank_lines(entry_line_id) WHERE entry_line_id IS NOT NULL;

INSERT INTO order_lines (project_id, pos, line, part, no, descr, make, hsn, unit, qty, rate, cost, gst_pct, disc_pct)
  SELECT p.id, l.pos, l.line, COALESCE((SELECT s.descr FROM quote_lines s WHERE s.quote_id = l.quote_id AND s.kind = 'section' AND s.pos < l.pos ORDER BY s.pos DESC LIMIT 1), ''),
         l.no, l.descr, l.make, l.hsn, l.unit, l.qty, l.rate, l.cost, l.gst_pct, q.disc_pct
  FROM projects p JOIN quotes q ON q.id = p.quote_id JOIN quote_lines l ON l.quote_id = q.id AND l.kind = 'item';

CREATE TRIGGER entries_no_update BEFORE UPDATE ON entries BEGIN SELECT RAISE(ABORT, 'Entries cannot be changed'); END;
CREATE TRIGGER entries_no_delete BEFORE DELETE ON entries BEGIN SELECT RAISE(ABORT, 'Entries cannot be removed'); END;
CREATE TRIGGER entry_lines_no_update BEFORE UPDATE ON entry_lines BEGIN SELECT RAISE(ABORT, 'Entries cannot be changed'); END;
CREATE TRIGGER entry_lines_no_delete BEFORE DELETE ON entry_lines BEGIN SELECT RAISE(ABORT, 'Entries cannot be removed'); END;
CREATE TRIGGER invoices_locked BEFORE UPDATE OF number, kind, project_id, against_id, customer, dated, taxable, cgst, sgst, igst, round_off, grand, retention, advance ON invoices
  WHEN OLD.status <> 'Draft' BEGIN SELECT RAISE(ABORT, 'An issued invoice cannot be changed'); END;
CREATE TRIGGER invoices_no_delete BEFORE DELETE ON invoices BEGIN SELECT RAISE(ABORT, 'Invoices are never removed'); END;
CREATE TRIGGER invoice_lines_ins BEFORE INSERT ON invoice_lines WHEN (SELECT status FROM invoices WHERE id = NEW.invoice_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'An issued invoice cannot be changed'); END;
CREATE TRIGGER invoice_lines_upd BEFORE UPDATE ON invoice_lines WHEN (SELECT status FROM invoices WHERE id = OLD.invoice_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'An issued invoice cannot be changed'); END;
CREATE TRIGGER invoice_lines_del BEFORE DELETE ON invoice_lines WHEN (SELECT status FROM invoices WHERE id = OLD.invoice_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'An issued invoice cannot be changed'); END;
CREATE TRIGGER po_lines_ins BEFORE INSERT ON po_lines WHEN (SELECT status FROM pos WHERE id = NEW.po_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER po_lines_upd BEFORE UPDATE ON po_lines WHEN (SELECT status FROM pos WHERE id = OLD.po_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER po_lines_del BEFORE DELETE ON po_lines WHEN (SELECT status FROM pos WHERE id = OLD.po_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER vbills_locked BEFORE UPDATE OF vendor_id, po_id, bill_no, bill_date, taxable, cgst, sgst, igst, round_off, total, tds, retention, payable ON vbills
  BEGIN SELECT RAISE(ABORT, 'A vendor bill is cancelled and entered again, never changed'); END;
CREATE TRIGGER vcredits_locked BEFORE UPDATE OF vbill_id, note_no, dated, amount, cgst, sgst, igst, round_off, total, advance ON vcredits
  BEGIN SELECT RAISE(ABORT, 'A vendor credit note is cancelled and entered again, never changed'); END;
CREATE TRIGGER moneys_locked BEFORE UPDATE OF kind, party_kind, party_id, project_id, dated, account, amount, tds, gst_tds ON moneys
  BEGIN SELECT RAISE(ABORT, 'A payment is reversed and entered again, never changed'); END;
""" + "\n".join(f"INSERT INTO accounts (code, name, type, split, head, grp, side, note) VALUES ({a[0]}, {', '.join(_q(x) for x in a[1:])});" for a in _CHART) + "\n"
