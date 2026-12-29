"""Layout 13. Shipped with Apex 1.0.11, so it is never edited again. Which advance each invoice, RA bill and refund used, so that no advance is used twice."""

V13 = """
CREATE TABLE advance_use (
  kind TEXT NOT NULL CHECK (kind IN ('invoice','refund')), ref_id INTEGER NOT NULL, money_id INTEGER NOT NULL REFERENCES moneys(id), amount INTEGER NOT NULL CHECK (amount > 0),
  PRIMARY KEY (kind, ref_id, money_id));
CREATE INDEX advance_use_money ON advance_use(money_id);
INSERT OR REPLACE INTO meta (key, value) VALUES ('advance_use', 'to fill');
"""
