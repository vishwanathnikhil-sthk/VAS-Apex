"""Layout 14. Shipped with Apex 1.2.0, so it is never edited again. Site expenses paid by employees, and planned receipts and payments for the cash flow forecast."""

V14 = """
CREATE TABLE expenses (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, project_id INTEGER NOT NULL REFERENCES projects(id), line TEXT NOT NULL, account INTEGER NOT NULL REFERENCES accounts(code), dated TEXT NOT NULL,
  amount INTEGER NOT NULL CHECK (amount > 0), payee TEXT NOT NULL DEFAULT '', bill_no TEXT NOT NULL DEFAULT '', note TEXT NOT NULL, paid_by INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL CHECK (status IN ('Waiting For Approval', 'Posted', 'Refused', 'Reversed')), reason TEXT NOT NULL DEFAULT '', money_id INTEGER REFERENCES moneys(id),
  entered_by INTEGER NOT NULL REFERENCES users(id), approved_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX expenses_project ON expenses(project_id, status);
CREATE INDEX expenses_person ON expenses(paid_by, status);
CREATE TRIGGER expenses_fixed BEFORE UPDATE OF number, project_id, line, account, dated, amount, paid_by ON expenses
  BEGIN SELECT RAISE(ABORT, 'An expense is never changed. Reverse it and enter it again'); END;
CREATE TABLE cash_plan (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, side TEXT NOT NULL CHECK (side IN ('Payment', 'Receipt')), amount INTEGER NOT NULL CHECK (amount > 0), due TEXT NOT NULL,
  every TEXT NOT NULL CHECK (every IN ('Once', 'Monthly', 'Quarterly', 'Yearly')), until TEXT NOT NULL DEFAULT '', user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
"""
