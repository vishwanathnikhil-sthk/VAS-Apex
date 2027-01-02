"""The database: one SQLite file. Schema, upgrades, transactions, history, numbering and settings.

Rules kept here so no screen can get round them:
  * every change runs inside tx(): it is saved whole or not at all (F5)
  * history and error rows can be added but never changed or removed (E2) - database triggers refuse it
  * lines of a quotation can change only while it is a Draft (E2) - database triggers refuse it
"""
import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .schema_v2 import V2
from .schema_v4 import V4
from .schema_v5 import V5
from .schema_v6 import V6
from .schema_v7 import V7
from .schema_v8 import V8
from .schema_v9 import V9
from .schema_v10 import V10
from .schema_v11 import V11
from .schema_v12 import V12
from .schema_v13 import V13
from .schema_v14 import V14
from .schema_v15 import V15
from .schema_v16 import V16

SCHEMA_VERSION = 16

V1 = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE users (
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL, role TEXT NOT NULL,
  pw_hash TEXT NOT NULL, must_change INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 1,
  fails INTEGER NOT NULL DEFAULT 0, locked_until TEXT NOT NULL DEFAULT '', last_seen TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL);
CREATE TABLE sessions (
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), csrf TEXT NOT NULL,
  created_at TEXT NOT NULL, seen_at TEXT NOT NULL);
CREATE TABLE history (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, user_id INTEGER, who TEXT NOT NULL, kind TEXT NOT NULL,
  ref_id INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
CREATE INDEX history_ref ON history(kind, ref_id, id);
CREATE TABLE errors (id INTEGER PRIMARY KEY, at TEXT NOT NULL, who TEXT NOT NULL, page TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE series (key TEXT PRIMARY KEY, next INTEGER NOT NULL);
CREATE TABLE customers (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, gstin TEXT NOT NULL DEFAULT '', state_code TEXT NOT NULL,
  address TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE UNIQUE INDEX customers_gstin ON customers(gstin) WHERE gstin <> '';
CREATE INDEX customers_name ON customers(name);
CREATE TABLE items (
  id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL, line TEXT NOT NULL, unit TEXT NOT NULL,
  make TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '', gst_pct TEXT NOT NULL, parts TEXT NOT NULL DEFAULT '[]',
  wastage_pct TEXT NOT NULL DEFAULT '0', cost TEXT NOT NULL, margin_pct TEXT NOT NULL, priced_on TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX items_name ON items(name);
CREATE TABLE enquiries (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, customer_id INTEGER NOT NULL REFERENCES customers(id), title TEXT NOT NULL,
  site TEXT NOT NULL DEFAULT '', line TEXT NOT NULL, value INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '',
  owner_id INTEGER NOT NULL REFERENCES users(id), follow_up TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX enquiries_status ON enquiries(status, follow_up);
CREATE TABLE quotes (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, enquiry_id INTEGER REFERENCES enquiries(id),
  customer_id INTEGER NOT NULL REFERENCES customers(id), customer TEXT NOT NULL, title TEXT NOT NULL, site TEXT NOT NULL DEFAULT '',
  dated TEXT NOT NULL, valid_until TEXT NOT NULL, terms TEXT NOT NULL DEFAULT '', disc_pct TEXT NOT NULL DEFAULT '0',
  status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', needs TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id),
  submitted_by INTEGER REFERENCES users(id), approved_by INTEGER REFERENCES users(id), follow_up TEXT NOT NULL DEFAULT '',
  status_at TEXT NOT NULL, total_cost INTEGER NOT NULL DEFAULT 0, taxable INTEGER NOT NULL DEFAULT 0, tax INTEGER NOT NULL DEFAULT 0,
  grand INTEGER NOT NULL DEFAULT 0, returned INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
  UNIQUE(number, version));
CREATE INDEX quotes_status ON quotes(status, id);
CREATE INDEX quotes_customer ON quotes(customer_id);
CREATE INDEX quotes_enquiry ON quotes(enquiry_id);
CREATE TABLE quote_lines (
  id INTEGER PRIMARY KEY, quote_id INTEGER NOT NULL REFERENCES quotes(id), pos INTEGER NOT NULL, kind TEXT NOT NULL,
  line TEXT NOT NULL DEFAULT '', no TEXT NOT NULL DEFAULT '', descr TEXT NOT NULL, make TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '',
  unit TEXT NOT NULL DEFAULT '', qty TEXT NOT NULL DEFAULT '0', cost TEXT NOT NULL DEFAULT '0', rate TEXT NOT NULL DEFAULT '0',
  gst_pct TEXT NOT NULL DEFAULT '0', parts TEXT NOT NULL DEFAULT '[]', wastage_pct TEXT NOT NULL DEFAULT '0',
  item_id INTEGER REFERENCES items(id), UNIQUE(quote_id, pos));
CREATE TABLE projects (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, quote_id INTEGER NOT NULL UNIQUE REFERENCES quotes(id),
  customer_id INTEGER NOT NULL REFERENCES customers(id), title TEXT NOT NULL, site TEXT NOT NULL DEFAULT '', po_number TEXT NOT NULL,
  po_date TEXT NOT NULL, handover TEXT NOT NULL, manager_id INTEGER NOT NULL REFERENCES users(id), value INTEGER NOT NULL,
  budget INTEGER NOT NULL, status TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);

CREATE TRIGGER history_no_update BEFORE UPDATE ON history BEGIN SELECT RAISE(ABORT, 'History cannot be changed'); END;
CREATE TRIGGER history_no_delete BEFORE DELETE ON history BEGIN SELECT RAISE(ABORT, 'History cannot be removed'); END;
CREATE TRIGGER lines_ins BEFORE INSERT ON quote_lines WHEN (SELECT status FROM quotes WHERE id = NEW.quote_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER lines_upd BEFORE UPDATE ON quote_lines WHEN (SELECT status FROM quotes WHERE id = OLD.quote_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER lines_del BEFORE DELETE ON quote_lines WHEN (SELECT status FROM quotes WHERE id = OLD.quote_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER quotes_no_delete BEFORE DELETE ON quotes BEGIN SELECT RAISE(ABORT, 'Quotations are never removed'); END;
CREATE TRIGGER quotes_money BEFORE UPDATE OF number, version, customer_id, customer, title, site, dated, valid_until, terms, disc_pct,
  total_cost, taxable, tax, grand ON quotes WHEN OLD.status <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
"""

# number -> SQL that takes a database from that number minus one to it. Never edit one that has shipped: add the next.
V3 = """
CREATE TABLE pcs (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL UNIQUE, added_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL, seen_at TEXT, removed_at TEXT, removed_by INTEGER REFERENCES users(id));
DELETE FROM settings WHERE key = 'look';
"""
MIGRATIONS = {1: V1, 2: V2, 3: V3, 4: V4, 5: V5, 6: V6, 7: V7, 8: V8, 9: V9, 10: V10, 11: V11, 12: V12, 13: V13, 14: V14, 15: V15, 16: V16}

DEFAULTS = {
    "company": {"name": "VijethaArc Synergies Private Limited", "gstin": "36AAMCV3708M1ZS", "cin": "U62099TS2026PTC218167",
                "city": "Hyderabad", "pin": "501301",
                "address": "2nd Floor, Plot no. 2A-3B, Kommu Valley, Near Silver Oak Bungalows, Cherlapally, Hyderabad - 501301",
                "phone": "", "email": "", "signatory": "", "bank": ""},
    "limits": {"min_margin": "15", "quote_value": "2500000", "price_days": 90, "valid_days": 30, "idle_minutes": 30, "po_value": "500000", "pay_value": "100000", "expense_value": "100000", "wastage": "5"},
    "tax": {"goods_tds": False},                                 # TDS on goods: only a buyer whose turnover was above ₹10 crore last year
    "gst_rates": ["0", "5", "18", "40"],
    "units": ["nos.", "sq m", "sq ft", "rm", "metre", "kg", "set", "lot", "job", "kWp", "point", "days"],
    "numbering": {"enquiry": "VA/E/{fy}/{n:03d}", "quote": "VA/Q/{fy}/{n:03d}", "project": "VA/P/{fy}/{n:03d}", "change": "VA/X/{fy}/{n:03d}", "po": "VA/PO/{fy}/{n:03d}",
                  "work": "VA/WO/{fy}/{n:03d}", "grn": "VA/GR/{fy}/{n:03d}", "vbill": "VA/VB/{fy}/{n:03d}", "invoice": "VA/{fy}/{n:04d}", "credit": "VA/CN/{fy}/{n:03d}",
                  "receipt": "VA/OR/{fy}/{n:03d}", "payment": "VA/PY/{fy}/{n:03d}", "expense": "VA/EX/{fy}/{n:03d}", "entry": "VA/JV/{fy}/{n:05d}", "opp": "VA/OP/{fy}/{n:03d}", "design": "VA/DE/{fy}/{n:03d}", "boq": "VA/BQ/{fy}/{n:03d}", "rfq": "VA/RFQ/{fy}/{n:03d}", "request": "VA/RQ/{fy}/{n:03d}", "held": "VA/SC/{fy}/{n:03d}"},
    "terms": "1. Prices are valid until the date shown above.\n2. GST is charged as shown and at the rate in force on the bill date.\n"
             "3. Payment: 30% with the order, balance against running bills within 30 days.\n"
             "4. Variation orders are executed only after written approval, at the rates in this quotation.",
    "po_terms": "1. Quote this order number on the challan and the bill.\n2. Goods are accepted after checking at site. Rejected goods will be returned at the vendor's cost.\n"
                "3. The credit period runs from the date of a correct tax invoice or of receipt of goods, whichever is later.",
    "invoice_terms": "Payment by bank transfer to the account shown. Quote the invoice number.",
    "holidays": ["2027-01-26", "2027-08-15", "2027-10-02"],
    "office": {"id": "", "code": "", "until": "", "by": None},
    "books": {"locked_to": ""},
    "backup": {"folder": "", "keep": 30},
    "process": {"owners": {}, "clocks": {}, "targets": {}, "steps_off": []},
    "margin": {"points": "1", "value": "50000"},                 # a project is listed when it is below its plan by this much
    "tally": {"company": "", "names": {}},
    "duties": {"sales": "", "customers": "", "prices": "", "security": ""},
}


class Problem(Exception):
    """Something the person can put right. The message is shown as it is."""


class Missing(Problem):
    """The record is not there."""


class Conflict(Problem):
    """The record changed after this person opened it."""


def now():
    return datetime.now().isoformat(timespec="seconds")


def today():
    return datetime.now().date().isoformat()


IDS = {}                                                    # {path of a database: what gives its new records their IDs}. Empty while only one PC works in the records (apex/sync)
_HERE = threading.local()                                   # the transaction this thread is in, by database
_INSERT, _ROWS = re.compile(r"\s*INSERT\s+(?:OR\s+\w+\s+)?INTO\s+(\w+)\s*\(\s*(\w+)", re.I), re.compile(r"\)\s*(VALUES\s*\(|SELECT\s+(?:DISTINCT\s+)?)", re.I)


class Con(sqlite3.Connection):
    """A connection that gives a new record an ID no other PC can give, when several PCs work in the records."""
    path, ids, own, span = "", None, (), False

    def _with_id(self, sql):
        m = _INSERT.match(sql)
        if not m or m[1] not in self.own or m[2].lower() == "id":
            return sql
        r = _ROWS.search(sql, m.end())
        return f"{sql[:m.start(2)]}id, {sql[m.start(2):r.end()]}new_id(), {sql[r.end():]}"

    def execute(self, sql, *a):
        return super().execute(self._with_id(sql) if self.ids else sql, *a)

    def executemany(self, sql, *a):
        return super().executemany(self._with_id(sql) if self.ids else sql, *a)


class _Same:
    """The connection of the transaction this thread is in already. Who asked for it does not close it."""

    def __init__(self, con):
        self.__dict__["_con"] = con

    def __getattr__(self, k):
        return getattr(self._con, k)

    def __setattr__(self, k, v):
        setattr(self._con, k, v)

    def close(self):
        pass


def _mine():
    if not hasattr(_HERE, "cons"):
        _HERE.cons = {}
    return _HERE.cons


def connect(path):
    path = str(path)
    if path in _mine():
        return _Same(_mine()[path])
    con = sqlite3.connect(path, isolation_level=None, timeout=10, factory=Con)
    con.path = path
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 30000")
    con.execute("PRAGMA synchronous = FULL")
    ids = IDS.get(path)
    if ids:
        con.create_function("new_id", 0, ids.new)
        con.ids, con.own = ids, ids.tables
    return con


@contextmanager
def tx(con):
    """Everything inside is saved together, or nothing is. Inside another one, it is a part of that one: a failure takes back this part only."""
    con = getattr(con, "_con", con)
    if con.span and not con.in_transaction:
        con.execute("BEGIN IMMEDIATE")                          # the first thing that a whole step saves. Its end is the end of the step: span()
    if con.in_transaction:
        con.execute("SAVEPOINT part")
        try:
            yield con
        except BaseException:
            if con.in_transaction:                              # a full disk ends it by itself; the first error is the one to show
                con.execute("ROLLBACK TO part")
                con.execute("RELEASE part")
            raise
        con.execute("RELEASE part")
        return
    con.execute("BEGIN IMMEDIATE")
    mine, first = _mine(), con.path not in _mine()
    if first:
        mine[con.path] = con                                    # the documents that are saved meanwhile belong to the same transaction
    try:
        yield con
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        if first:
            del mine[con.path]
    con.execute("COMMIT")


@contextmanager
def together(path):
    """One transaction for everything this thread saves in the database at `path`, whoever saves it."""
    path = str(path)
    if path in _mine():
        with tx(_mine()[path]) as con:
            yield con
        return
    con = connect(path)
    try:
        with tx(con):
            yield con
    finally:
        con.close()


@contextmanager
def span(path):
    """A whole step of one person. All it saves is kept together at its end, or nothing is when it fails. It holds nobody up before it saves something."""
    path, mine = str(path), _mine()
    if path in mine:
        with tx(mine[path]) as con:
            yield con
        return
    con = connect(path)
    con.span = True
    mine[path] = con
    try:
        yield con
        if con.in_transaction:
            con.execute("COMMIT")
    finally:
        del mine[path]
        if con.in_transaction:
            con.execute("ROLLBACK")
        con.close()


def version_of(con):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'meta'").fetchone():
        return 0
    r = con.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
    if not r:
        raise Problem("The records file is not complete, so it was not opened. Restore the latest backup.")
    return int(r[0])


def upgrade(path, before=None, migrations=None):
    """Create or upgrade the database. `before(path)` takes the pre-upgrade backup (G1). A failed step leaves it as it was."""
    migrations = migrations or MIGRATIONS
    target = max(migrations)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = connect(path)
    try:
        con.execute("PRAGMA journal_mode = WAL")
        have = version_of(con)
        if have > target:
            raise Problem(f"This data was created by a newer version of Apex (layout {have}). Please use the newer version.")
        if have == target:
            return have
        if have and before:
            before(path)
        from .sync import unwatch
        unwatch(con)                                            # every PC changes the layout itself: that is not a change to send
        for n in range(have + 1, target + 1):
            con.execute("BEGIN IMMEDIATE")
            try:
                for stmt in _statements(migrations[n]):
                    con.execute(stmt)
                con.execute("INSERT INTO meta VALUES ('schema', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(n),))
                con.execute("COMMIT")
            except BaseException:
                if con.in_transaction:                          # as in tx(): a full disk ends it by itself
                    con.execute("ROLLBACK")
                raise
        return target
    finally:
        con.close()


def _statements(sql):
    buf = ""
    for ln in sql.splitlines():
        buf += ln + "\n"
        if sqlite3.complete_statement(buf):
            if buf.strip():
                yield buf
            buf = ""
    if buf.strip():
        raise ValueError("Unfinished statement in a migration: " + buf[:80])


def log(con, user, kind, ref_id, action, detail=""):
    con.execute("INSERT INTO history (at, user_id, who, kind, ref_id, action, detail) VALUES (?,?,?,?,?,?,?)",
                (now(), user["id"] if user else None, user["name"] if user else "Apex", kind, ref_id, action, detail))


def history(con, kind, ref_id):
    return con.execute("SELECT * FROM history WHERE kind = ? AND ref_id = ? ORDER BY id DESC", (kind, ref_id)).fetchall()


def get_setting(con, key):
    row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    base = DEFAULTS[key]
    if not row:
        return json.loads(json.dumps(base))
    val = json.loads(row[0])
    return {**base, **val} if isinstance(base, dict) else val


def put_setting(con, user, key, value):
    old = get_setting(con, key)
    if old == value:
        return
    con.execute("INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))
    if isinstance(value, dict):
        diff = "; ".join(f"{k}: {old.get(k)} to {v}" for k, v in value.items() if old.get(k) != v)
    else:
        diff = f"{old} to {value}"
    log(con, user, "settings", 0, f"Changed {key}", diff[:1000])


def put_quiet(con, key, value):
    """A value Apex looks after by itself, so it is not written in the history."""
    con.execute("INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))


def next_number(con, kind, dated, pc=None):
    """The next number of a series, per financial year. Call inside tx(), so two people can never get the same one. pc: a series of this PC alone, for numbers that stay in the office."""
    from .rules.calc import financial_year
    fy = financial_year(dated)
    key = f"{kind}:{fy}" if pc is None else f"{kind}:{fy}:{pc}"
    row = con.execute("SELECT next FROM series WHERE key = ?", (key,)).fetchone()
    n = row[0] if row else 1
    con.execute("INSERT INTO series VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET next = excluded.next", (key, n + 1))
    fy = fy if pc is None else f"{fy}/{pc + 1:02d}"
    return get_setting(con, "numbering")[kind].format(fy=fy, n=n)
