"""Layout 12. Shipped with Apex 1.0.10, so it is never edited again. GST on advances for services, input tax credit on reverse charge until the tax is paid, and a vendor's PAN."""

V12 = """
CREATE TABLE advance_tax (
  money_id INTEGER PRIMARY KEY REFERENCES moneys(id), number TEXT NOT NULL DEFAULT '', advance INTEGER NOT NULL, service INTEGER NOT NULL, gst_pct TEXT NOT NULL, taxable INTEGER NOT NULL,
  cgst INTEGER NOT NULL, sgst INTEGER NOT NULL, igst INTEGER NOT NULL, mobilisation INTEGER NOT NULL DEFAULT 0);
ALTER TABLE vendors ADD COLUMN pan TEXT NOT NULL DEFAULT '';
ALTER TABLE invoices ADD COLUMN reverse_charge INTEGER NOT NULL DEFAULT 0;
INSERT OR IGNORE INTO accounts (code, name, type, split, head, grp, side, note) VALUES (2523, 'Input CGST on Reverse Charge: Pending Payment', 'Asset', 'company', 'Short-Term Loans and Advances', 'Balance sheet', 'Dr', 'Transferred to 2511 when the tax is paid in cash');
INSERT OR IGNORE INTO accounts (code, name, type, split, head, grp, side, note) VALUES (2524, 'Input SGST on Reverse Charge: Pending Payment', 'Asset', 'company', 'Short-Term Loans and Advances', 'Balance sheet', 'Dr', 'Transferred to 2512 when the tax is paid in cash');
INSERT OR IGNORE INTO accounts (code, name, type, split, head, grp, side, note) VALUES (2525, 'Input IGST on Reverse Charge: Pending Payment', 'Asset', 'company', 'Short-Term Loans and Advances', 'Balance sheet', 'Dr', 'Transferred to 2513 when the tax is paid in cash');
UPDATE accounts SET note = 'Service advances only. Posted with the receipt and reversed when the advance is adjusted or refunded' WHERE code = 2519;
"""
