"""Layout 9. Shipped with Apex 1.0.6, so it is never edited again.

  * A vendor's credit or debit note keeps whether the bill's ITC was availed less that note. Until now this was read from the order of the entries,
    which changes when an entry is posted again. A note counts when its first entry is older than the ITC entry in force.
  * Debit notes are looked at once more, so that a note that took ITC back twice is corrected in the months that are open."""

V9 = """
ALTER TABLE vcredits ADD COLUMN before_2b INTEGER NOT NULL DEFAULT 0;
UPDATE vcredits SET before_2b = 1 WHERE status = 'Posted' AND EXISTS (SELECT 1 FROM vbills b JOIN entries g ON g.kind = 'gst_credit' AND g.ref_id = b.id AND g.reverses IS NULL AND g.id NOT IN (SELECT reverses FROM entries WHERE reverses IS NOT NULL)
  WHERE b.id = vcredits.vbill_id AND b.in_2b <> '' AND b.reverse_charge = 0 AND g.id > (SELECT MIN(e.id) FROM entries e WHERE e.kind = 'vcredit' AND e.ref_id = vcredits.id AND e.reverses IS NULL));
UPDATE mirror SET ver = '' WHERE folder = 'vendor_debit_notes';
"""
