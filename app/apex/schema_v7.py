"""Layout 7. Shipped with Apex 1.0.4, so it is never edited again.

  * A vendor bill from before 0.4 also keeps its reverse charge, TDS kind, project and year. Only its other fields were locked.
  * Everybody signs in once more: from now on the records hold a fingerprint of each sign-in, not the sign-in itself.
  * Credit notes, debit notes and vendor payments are looked at once more, so that what 1.0.4 corrects is corrected in open months too."""

V7 = """
DROP TRIGGER vbills_locked;
CREATE TRIGGER vbills_locked BEFORE UPDATE OF vendor_id, po_id, project_id, bill_no, bill_date, fy, taxable, cgst, sgst, igst, round_off, total, tds, tds_kind, retention, payable, reverse_charge ON vbills WHEN OLD.ext = '' BEGIN SELECT RAISE(ABORT, 'A vendor bill is cancelled and entered again, never changed'); END;
DELETE FROM sessions;
UPDATE mirror SET ver = '' WHERE folder IN ('invoices', 'vendor_debit_notes', 'vendor_payments');
"""
