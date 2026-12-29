"""Layout 5, from the independent review of 0.4.0. Shipped with Apex 0.4.2, so it is never edited again.

  * A line cannot be moved into a locked document by changing the document it belongs to.
  * Vendor POs that came from the purchase module count as purchases, so what they bring is seen in stock.
  * An advance to a vendor names its project, so it can be found again when the payment is reversed.
  * Every copied document is looked at once more at the next start, so what 0.4.0 copied wrongly is put right."""

_BOTH = {
    "invoice_lines_upd": ("invoice_lines", "(SELECT status <> 'Draft' AND ext = '' FROM invoices WHERE id = OLD.invoice_id) OR (SELECT status <> 'Draft' AND ext = '' FROM invoices WHERE id = NEW.invoice_id)", "An issued invoice cannot be changed"),
    "po_lines_upd": ("po_lines", "(SELECT status <> 'Draft' AND ext = '' FROM pos WHERE id = OLD.po_id) OR (SELECT status <> 'Draft' AND ext = '' FROM pos WHERE id = NEW.po_id)", "Only a draft can be changed"),
    "lines_upd": ("quote_lines", "(SELECT status FROM quotes WHERE id = OLD.quote_id) <> 'Draft' OR (SELECT status FROM quotes WHERE id = NEW.quote_id) <> 'Draft'", "Only a draft can be changed"),
}

_NEW = "\n".join(f"DROP TRIGGER {n};\nCREATE TRIGGER {n} BEFORE UPDATE ON {t} WHEN {w} BEGIN SELECT RAISE(ABORT, '{m}'); END;" for n, (t, w, m) in _BOTH.items())  # noqa: S608 - fixed words
V5 = _NEW + """
ALTER TABLE invoices ADD COLUMN retention_pct TEXT NOT NULL DEFAULT '';
UPDATE pos SET kind = 'Purchase' WHERE ext <> '' AND kind = 'Material';
UPDATE money_for SET doc_id = (SELECT m.project_id FROM moneys m WHERE m.id = money_for.money_id)
  WHERE doc_kind = 'advance' AND doc_id IS NULL AND amount > 0 AND money_id IN (SELECT id FROM moneys WHERE ext <> '' AND kind = 'Payment');
UPDATE mirror SET ver = '';
"""  # noqa: S608 - fixed words
