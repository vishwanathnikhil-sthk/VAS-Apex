"""Layout 10. Shipped with Apex 1.0.7, so it is never edited again.

  * A project has one of three types: Internal, against a sales order, or with its sales order awaited. Every project until now is against an order.
  * ref is the project's own key on vendor POs, vendor bills and receipts made before it has a sales order. It stays when the order is linked.
  * lines, account, est_value and est_budget are what was entered when the project was created without an order."""

V10 = """
ALTER TABLE projects ADD COLUMN kind TEXT NOT NULL DEFAULT 'Order';
ALTER TABLE projects ADD COLUMN ref TEXT NOT NULL DEFAULT '';
ALTER TABLE projects ADD COLUMN lines TEXT NOT NULL DEFAULT '';
ALTER TABLE projects ADD COLUMN account INTEGER REFERENCES accounts(code);
ALTER TABLE projects ADD COLUMN est_value INTEGER NOT NULL DEFAULT 0;
ALTER TABLE projects ADD COLUMN est_budget INTEGER NOT NULL DEFAULT 0;
ALTER TABLE projects ADD COLUMN order_by TEXT NOT NULL DEFAULT '';
ALTER TABLE projects ADD COLUMN so_no TEXT NOT NULL DEFAULT '';
UPDATE projects SET so_no = number WHERE ext <> '' AND ext NOT LIKE '%:%';
CREATE UNIQUE INDEX projects_ref ON projects(ref) WHERE ref <> '';
"""
