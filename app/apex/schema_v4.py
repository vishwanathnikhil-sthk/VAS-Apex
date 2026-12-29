"""Layout 4: rows copied from the sales, purchase and billing documents (apex/bridge.py). Shipped with Apex 0.4.0, so it is never edited again.

A copied row has `ext`, the id of its document. Such a row is refreshed from the document; every other row stays locked as before."""

TABLES = ("customers", "vendors", "quotes", "projects", "order_lines", "pos", "po_lines", "grns", "invoices", "vbills", "vcredits", "moneys")
_LOCKS = {
    "invoices_locked": ("BEFORE UPDATE OF number, kind, project_id, against_id, customer, dated, taxable, cgst, sgst, igst, round_off, grand, retention, advance ON invoices WHEN OLD.status <> 'Draft' AND OLD.ext = ''", "An issued invoice cannot be changed"),
    "vbills_locked": ("BEFORE UPDATE OF vendor_id, po_id, bill_no, bill_date, taxable, cgst, sgst, igst, round_off, total, tds, retention, payable ON vbills WHEN OLD.ext = ''", "A vendor bill is cancelled and entered again, never changed"),
    "vcredits_locked": ("BEFORE UPDATE OF vbill_id, note_no, dated, amount, cgst, sgst, igst, round_off, total, advance ON vcredits WHEN OLD.ext = ''", "A vendor credit note is cancelled and entered again, never changed"),
    "moneys_locked": ("BEFORE UPDATE OF kind, party_kind, party_id, project_id, dated, account, amount, tds, gst_tds ON moneys WHEN OLD.ext = ''", "A payment is reversed and entered again, never changed"),
}
for _t, _p, _k, _m in (("invoice_lines", "invoices", "invoice_id", "An issued invoice cannot be changed"), ("po_lines", "pos", "po_id", "Only a draft can be changed")):
    for _s, _v, _r in (("ins", "INSERT", "NEW"), ("upd", "UPDATE", "OLD"), ("del", "DELETE", "OLD")):
        _LOCKS[f"{_t}_{_s}"] = (f"BEFORE {_v} ON {_t} WHEN (SELECT status <> 'Draft' AND ext = '' FROM {_p} WHERE id = {_r}.{_k})", _m)      # noqa: S608 - fixed text

V4 = "\n".join(f"ALTER TABLE {t} ADD COLUMN ext TEXT NOT NULL DEFAULT '';\nCREATE UNIQUE INDEX {t}_ext ON {t}(ext) WHERE ext <> '';" for t in TABLES) + """
CREATE TABLE mirror (
  folder TEXT NOT NULL, ext TEXT NOT NULL, ref_id INTEGER, sig TEXT NOT NULL DEFAULT '', ver TEXT NOT NULL DEFAULT '', number TEXT NOT NULL DEFAULT '', problem TEXT NOT NULL DEFAULT '', at TEXT NOT NULL,
  PRIMARY KEY (folder, ext));
CREATE INDEX mirror_problem ON mirror(problem) WHERE problem <> '';
DROP INDEX customers_gstin;
CREATE INDEX customers_gstin ON customers(gstin) WHERE gstin <> '';
CREATE INDEX vendors_gstin ON vendors(gstin) WHERE gstin <> '';
""" + "\n".join(f"DROP TRIGGER {n};\nCREATE TRIGGER {n} {w} BEGIN SELECT RAISE(ABORT, '{m}'); END;" for n, (w, m) in _LOCKS.items()) + "\n"
