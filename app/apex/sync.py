"""Everyone works at the same time (2.0.0). Each PC has the whole database; here the PCs exchange what changed.

  * Triggers note every change of a record in here_changes. pack() turns them into one packet: what was added, which fields were changed, what was removed.
  * Each change has a time that is later than everything its PC knew (not only the clock of the PC), so every PC finds the same one to be the latest.
  * take() puts the packet of another PC in. Two people who changed different fields both keep their change; for the same field the later one counts.
  * A packet says what its PC had seen. It waits until this PC has seen that too, so a change never arrives before the record it belongs to.
  * A document (quotation, order, bill) counts as a whole. Of two that were changed at the same time the later one counts, and the other is kept in set_aside.
  * What two PCs did twice, such as one number given twice, is found by issues() for a person. Nothing is thrown away by itself.

Nothing here knows about OneDrive: apexwin/shared.py carries the packets."""
import contextlib
import json
import logging
import sqlite3
import threading
import time
from datetime import datetime

from . import db

LOG = logging.getLogger("apex.sync")
FORMAT = 1
SINCE = 1767225600                                        # 1 January 2026: the IDs count the seconds from here
ALONE = ("here_", "sync_")                                # tables of this PC, or looked after here
OWN = {"meta", "sessions", "errors", "pcs", "sqlite_sequence"}
QUIET = {"users": {"fails", "locked_until", "last_seen"}, "docs": {"mt"}}
NOT_SENT = {"settings": "NEW.key NOT IN ('office', 'backup')"}
DERIVED = {"set_aside"}                          # every PC finds them by itself; only the mark that they are dealt with is sent
KEYED = ("7 Masters/", "0 Leads and Tenders/")             # documents whose fields count one by one
COUNTERS, SETTINGS = "_System/counters/", "_System/settings/"
NAMES = ("number", "code", "username", "name", "ext", "gstin", "ref", "bill_no", "key")      # a second one with the same name is marked with a star
SAME = {"bank_lines", "work", "work_watch", "mirror"}      # the same thing made on two PCs: one of them is enough
BY_PAPER = {"pdf", "touched", "updated_at", "updated_by", "version", "status_history", "created_at"}


class Newer(db.Problem):
    """A packet of a newer Apex."""


class Ids:
    """Numbers for new records: the second, the number of the PC, and a count. They grow with time, and no two PCs can give the same one."""

    def __init__(self, no, tables, last=0):
        self.no, self.tables, self.guard = int(no), frozenset(tables), threading.Lock()
        self.sec, self.n = max(int(time.time()) - SINCE, (last >> 19) + 1), 0

    def new(self):
        with self.guard:
            now = int(time.time()) - SINCE
            if now > self.sec:
                self.sec, self.n = now, 0
            elif self.n == 1023:
                self.sec, self.n = self.sec + 1, 0
            else:
                self.n += 1
            return self.sec << 19 | self.no << 10 | self.n


def maker(rid):
    """The number of the PC that made a record, or None when it is from before the PCs worked together."""
    return rid >> 10 & 511 if rid >= 1 << 32 else None


class Engine:
    """The records of this PC, as one of several. me: the key of this PC; no: its number, 0 to 511."""

    def __init__(self, path, me, no, name=""):
        self.path, self.me, self.no, self.name = str(path), me, int(no), name
        con = db.connect(path)
        try:
            self.layout = db.version_of(con)
            self.cols, self.keys, self.unique = {}, {}, {}
            for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
                if t.startswith(ALONE) or t in OWN:
                    continue
                info = con.execute(f'PRAGMA table_info("{t}")').fetchall()
                self.cols[t] = [r["name"] for r in info]
                self.keys[t] = [r["name"] for r in sorted(info, key=lambda r: r["pk"]) if r["pk"]]
                self.unique[t] = [[c["name"] for c in con.execute(f'PRAGMA index_info("{i["name"]}")')] for i in con.execute(f'PRAGMA index_list("{t}")').fetchall() if i["unique"] and i["origin"] != "pk"]
            self.numbered = {t for t, k in self.keys.items() if k == ["id"]}
            last = max([0, *(con.execute(f'SELECT MAX(id) FROM "{t}"').fetchone()[0] or 0 for t in self.numbered)])      # noqa: S608 - names from the database itself
            self._watch(con)
            with db.tx(con):
                self._state(con, "me", {"pc": me, "no": self.no})
        finally:
            con.close()
        db.IDS[self.path] = Ids(self.no, self.numbered, last if last >= 1 << 32 else 0)

    def renumber(self, no):
        """This PC goes on with another number. What it made before stays as it is."""
        with contextlib.closing(db.connect(self.path)) as con, db.tx(con):
            self._state(con, "me", {"pc": self.me, "no": no})
        self.no, db.IDS[self.path] = no, Ids(no, self.numbered, (db.IDS[self.path].sec + 1) << 19)

    def close(self):
        db.IDS.pop(self.path, None)

    # ------------------------------------------------------------ noting what changes
    def _watch(self, con):
        unwatch(con)
        for t, cols in self.cols.items():
            row = lambda side, cs: "json_object(" + ", ".join(f"'{c}', {side}.\"{c}\"" for c in cs) + ")"      # noqa: E731
            seen = [c for c in cols if c not in QUIET.get(t, ())]
            old = row("OLD", cols) if t != "docs" else f"json_object('path', OLD.path, 'folder', OLD.folder, 'data', CASE WHEN {' OR '.join(f'OLD.path LIKE {chr(39)}{k}%{chr(39)}' for k in KEYED)} THEN OLD.data END)"
            when = NOT_SENT.get(t)
            todo = [("UPDATE", "u", f"WHEN ({' OR '.join(f'OLD.{chr(34)}{c}{chr(34)} IS NOT NEW.{chr(34)}{c}{chr(34)}' for c in seen)}){' AND ' + when if when else ''}", old, row("NEW", cols))]
            if t not in DERIVED:
                todo += [("INSERT", "i", f"WHEN {when}" if when else "", "NULL", row("NEW", cols)), ("DELETE", "d", "", old, "NULL")]
            for what, op, cond, a, b in todo:
                con.execute(f'CREATE TRIGGER "here_{t}_{op}" AFTER {what} ON "{t}" {cond} BEGIN INSERT INTO here_changes (tbl, op, old, new) VALUES (\'{t}\', \'{op}\', {a}, {b}); END')      # noqa: S608 - names from the database itself

    # ------------------------------------------------------------ small things kept on this PC
    @staticmethod
    def _state(con, key, value=None):
        if value is not None:
            con.execute("INSERT INTO here_state VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))
            return value
        r = con.execute("SELECT value FROM here_state WHERE key = ?", (key,)).fetchone()
        return json.loads(r[0]) if r else None

    def seen(self, con=None):
        """{PC: number of its last packet that is in these records}, this PC included"""
        if con is not None:
            return self._state(con, "seen") or {}
        con = db.connect(self.path)
        try:
            return self._state(con, "seen") or {}
        finally:
            con.close()

    def _stamp(self, con, other=""):
        """A time later than all this PC knows of."""
        ms, n = self._state(con, "clock") or [0, 0]
        if other:
            ms, n = max([ms, n], [int(other[:13]), int(other[13:19])])
        now = int(time.time() * 1000)
        ms, n = (now, 0) if now > ms else (ms, n + 1)
        self._state(con, "clock", [ms, n])
        return f"{ms:013d}{n:06d}{self.no:03x}"

    def _stamps(self, con, t, pk):
        r = con.execute("SELECT stamps FROM sync_rows WHERE tbl = ? AND pk = ?", (t, pk)).fetchone()
        return json.loads(r[0]) if r else {}

    @staticmethod
    def _keep(con, t, pk, stamps):
        con.execute("INSERT INTO sync_rows VALUES (?,?,?) ON CONFLICT(tbl, pk) DO UPDATE SET stamps = excluded.stamps", (t, pk, json.dumps(stamps)))

    def _pk(self, t, row):
        return json.dumps([row[k] for k in self.keys[t]], ensure_ascii=False)

    def _where(self, t, pk):
        return " AND ".join(f'"{k}" = ?' for k in self.keys[t]), json.loads(pk)

    # ------------------------------------------------------------ what this PC changed
    def pack(self, files=None):
        """What changed since the last time, as the next packet of this PC. It stays in here_out until it is handed over."""
        con = db.connect(self.path)
        try:
            if not files and not con.execute("SELECT 1 FROM here_changes LIMIT 1").fetchone():
                return None
            with db.tx(con):
                return self._pack(con, files)
        finally:
            con.close()

    def _pack(self, con, files=None):
        rows = con.execute("SELECT * FROM here_changes ORDER BY seq").fetchall()
        if not rows and not files:
            return None
        ops = []
        for r in rows:
            t, op, old, new = r["tbl"], r["op"], json.loads(r["old"] or "null"), json.loads(r["new"] or "null")
            stamp = self._stamp(con)
            pk = self._pk(t, new or old)
            if op == "u" and self._pk(t, old) != pk:             # its key changed: for the others the old one is gone and a new one is there
                was = self._pk(t, old)
                ops.append(["d", t, was, stamp, self._stamps(con, t, was).get("*", "")])
                self._gone(con, t, was, stamp, "")
                op, stamp = "i", self._stamp(con)
            marks = self._stamps(con, t, pk)
            if op == "d":
                ops.append(["d", t, pk, stamp, marks.get("*", "")])
                self._gone(con, t, pk, stamp, marks.get("*", ""))
                continue
            if t == "docs" and new["path"].startswith(KEYED) and op == "u":
                a, b = json.loads(old["data"]), json.loads(new["data"])
                part = {k: b.get(k) for k in {*a, *b} if a.get(k) != b.get(k) or (k in a) != (k in b)}
                ops.append(["k", t, pk, stamp, part, [k for k in a if k not in b]])
                marks |= {"k:" + k: stamp for k in part}
            elif op == "i" or t == "docs":
                row = {k: v for k, v in new.items() if k not in QUIET.get(t, ()) or t == "users"}
                ops.append(["i", t, pk, stamp, row, marks.get("*", "")])
                marks = {"*": stamp}
            else:
                part = {k: v for k, v in new.items() if v != old[k] and k not in QUIET.get(t, ())}
                if not part:
                    continue
                ops.append(["u", t, pk, stamp, part])
                marks |= dict.fromkeys(part, stamp)
            if t not in self.numbered or op != "i":              # a record with a number of its own is made once: nothing is to be remembered of that
                self._keep(con, t, pk, marks)
        con.execute("DELETE FROM here_changes")
        seen = self.seen(con)
        n = seen.get(self.me, 0) + 1
        d = {"v": FORMAT, "layout": self.layout, "pc": self.me, "no": self.no, "name": self.name, "n": n, "seen": {k: v for k, v in seen.items() if k != self.me}, "at": datetime.now().isoformat(timespec="seconds"), "ops": ops, "files": files or {}}
        con.execute("INSERT INTO here_out VALUES (?, ?)", (n, json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode()))
        self._state(con, "seen", {**seen, self.me: n})
        return n

    def waiting(self):
        con = db.connect(self.path)
        try:
            return [(r[0], bytes(r[1])) for r in con.execute("SELECT n, data FROM here_out ORDER BY n")]
        finally:
            con.close()

    def handed(self, n):
        con = db.connect(self.path)
        try:
            con.execute("DELETE FROM here_out WHERE n = ?", (n,))
        finally:
            con.close()

    # ------------------------------------------------------------ what another PC changed
    def ready(self, d, seen=None):
        """Whether this packet is the next one of its PC, and this PC has seen all that it had."""
        seen = self.seen() if seen is None else seen
        return d["n"] == seen.get(d["pc"], 0) + 1 and all(seen.get(k, 0) >= v for k, v in d["seen"].items() if k != self.me)

    def take(self, d):
        """Puts one packet in. Returns what came with it: {tables, docs, contested, files}"""
        if d["v"] > FORMAT or d["layout"] > self.layout:
            raise Newer(f"{d['name']} has a newer version of Apex. Install the same version on this PC, then its changes are taken in.")
        con = sqlite3.connect(self.path, isolation_level=None, timeout=30)
        con.row_factory = sqlite3.Row
        try:
            con.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_TRIGGER, False)      # the rules were kept where the change was made, and it is not a change of this PC
            con.execute("PRAGMA foreign_keys = OFF")
            con.execute("PRAGMA synchronous = FULL")
            con.execute("BEGIN IMMEDIATE")
            try:
                self._pack(con)                                # what this PC did before it knew of this packet
                seen = self.seen(con)
                if not self.ready(d, seen):
                    con.execute("COMMIT")
                    return None
                got = {"tables": set(), "docs": [], "contested": [], "files": d["files"], "pc": d["pc"], "no": d["no"], "name": d["name"]}
                for o in d["ops"]:
                    if o[1] in self.cols:
                        self._one(con, o, got)
                        got["tables"].add(o[1])
                if d["ops"]:
                    self._stamp(con, d["ops"][-1][3])
                self._state(con, "seen", {**seen, d["pc"]: d["n"]})
                con.execute("COMMIT")
                return got
            except BaseException:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise
        finally:
            con.close()

    def _one(self, con, o, got):
        kind, t, pk, stamp = o[:4]
        gone = con.execute("SELECT stamp FROM sync_gone WHERE tbl = ? AND pk = ?", (t, pk)).fetchone()
        dead, of = (gone[0] + "|").split("|")[:2] if gone else ("", "")
        sql, key = self._where(t, pk)
        here = con.execute(f'SELECT * FROM "{t}" WHERE {sql}', key).fetchone()      # noqa: S608 - names from the database itself
        marks = self._stamps(con, t, pk)
        if kind == "d":
            if t == "docs" and here and marks.get("*", "") != o[4]:      # it was changed here at the same time: a document with work in it stays
                return
            con.execute(f'DELETE FROM "{t}" WHERE {sql}', key)      # noqa: S608
            self._gone(con, t, pk, stamp, o[4])
        elif kind == "i":
            row = {k: v for k, v in o[4].items() if k in self.cols[t]}
            if gone and dead > stamp and not (t == "docs" and o[5] == of):
                return
            if t == "docs":
                self._doc(con, o, here, marks, got)
            elif here:
                new = {k: v for k, v in row.items() if stamp > marks.get(k, marks.get("*", ""))}
                if t == "series":
                    new["next"] = max(here["next"], row["next"])
                if t in self.numbered:
                    return                                          # it is here already
                self._write(con, t, pk, new, got)
                self._keep(con, t, pk, {**{k: v for k, v in marks.items() if v > stamp}, "*": max(stamp, marks.get("*", ""))})
            else:
                self._add(con, t, row, got)
                if t not in self.numbered:
                    self._keep(con, t, pk, {"*": stamp})
        elif kind == "k":
            self._fields(con, o, here, marks, got)
        elif here:
            new = {k: v for k, v in o[4].items() if k in self.cols[t] and stamp > marks.get(k, marks.get("*", ""))}
            if t == "series":
                new = {"next": max(here["next"], o[4].get("next", 0))}
            self._write(con, t, pk, new, got)
            self._keep(con, t, pk, {**marks, **{k: max(stamp, marks.get(k, "")) for k in o[4]}})
        elif not gone and t not in DERIVED:
            LOG.warning("A change of %s %s has no record here", t, pk)

    @staticmethod
    def _gone(con, t, pk, stamp, of):
        con.execute("DELETE FROM sync_rows WHERE tbl = ? AND pk = ?", (t, pk))
        con.execute("INSERT INTO sync_gone VALUES (?,?,?) ON CONFLICT(tbl, pk) DO UPDATE SET stamp = MAX(stamp, excluded.stamp)", (t, pk, f"{stamp}|{of}"))

    # ---------------- one record
    def _write(self, con, t, pk, new, got):
        if not new:
            return
        sql, key = self._where(t, pk)
        do = lambda v: con.execute(f'UPDATE "{t}" SET {", ".join(f"{chr(34)}{k}{chr(34)} = ?" for k in v)} WHERE {sql}', (*v.values(), *key))      # noqa: E731, S608
        try:
            do(new)
        except sqlite3.IntegrityError:
            row = {**dict(con.execute(f'SELECT * FROM "{t}" WHERE {sql}', key).fetchone()), **new}      # noqa: S608
            row = self._room(con, t, row, got)
            if row is None:
                con.execute(f'DELETE FROM "{t}" WHERE {sql}', key)      # noqa: S608
            else:
                do(row)

    def _add(self, con, t, row, got):
        do = lambda v: con.execute(f'INSERT INTO "{t}" ({", ".join(f"{chr(34)}{k}{chr(34)}" for k in v)}) VALUES ({",".join("?" * len(v))})', tuple(v.values()))      # noqa: E731, S608
        try:
            do(row)
        except sqlite3.IntegrityError:
            row = self._room(con, t, row, got)
            if row is not None:
                do(row)

    def _room(self, con, t, row, got):
        """Another record has the same name. The one that was made later gets a star, on every PC the same one. None: this record is not needed."""
        order = lambda r: [str(r[k]).rjust(20) for k in self.keys[t]]      # noqa: E731
        for cols in self.unique[t]:
            if any(row.get(c) in (None, "") for c in cols):
                continue
            a, b = self._where(t, self._pk(t, row))
            for other in con.execute(f'SELECT * FROM "{t}" WHERE {" AND ".join(f"{chr(34)}{c}{chr(34)} = ? COLLATE NOCASE" for c in cols)} AND NOT ({a})', (*(row[c] for c in cols), *b)).fetchall():      # noqa: S608
                mine, other = order(row) > order(other), dict(other)
                loser = row if mine else other
                name = next((c for c in NAMES if c in cols), None)
                if t in SAME or not name:
                    if mine:
                        return None
                    w, k = self._where(t, self._pk(t, other))
                    con.execute(f'DELETE FROM "{t}" WHERE {w}', k)      # noqa: S608
                    continue
                was = loser[name]
                loser[name] = f"{str(was).split('*')[0]}*{maker(loser.get('id') or 0) or 0}"
                if not mine:
                    w, k = self._where(t, self._pk(t, other))
                    con.execute(f'UPDATE "{t}" SET "{name}" = ? WHERE {w}', (loser[name], *k))      # noqa: S608
                if name == "ext":
                    got["contested"].append((t, was.split("*")[0], maker(loser.get("id") or 0)))
        return row

    # ---------------- documents
    def _put(self, con, path, words):
        folder = path.rpartition("/")[0]
        last = con.execute("SELECT MAX(mt) FROM docs WHERE folder = ?", (folder,)).fetchone()[0] or 0
        con.execute("INSERT INTO docs VALUES (?,?,?,?) ON CONFLICT(path) DO UPDATE SET data = excluded.data, mt = excluded.mt", (path, folder, words, max(time.time_ns(), last + 1)))

    def _doc(self, con, o, here, marks, got):
        _, t, pk, stamp, row, of = o
        path, now = row["path"], marks.get("*", "")
        got["docs"].append(path)
        if path.startswith(COUNTERS) and here:
            a, b = json.loads(here["data"]), json.loads(row["data"])
            self._put(con, path, json.dumps(max(a, b, key=lambda x: (int(x.get("last") or 0), json.dumps(x, sort_keys=True))), ensure_ascii=False))      # the higher number, and of two equal ones the same one on every PC, in whatever order they arrive
            self._keep(con, t, pk, {"*": max(stamp, now)})
            return
        if here and now != of and here["data"] != row["data"] and not path.startswith(SETTINGS):
            self._aside(con, path, *((here["data"], now, row["data"]) if stamp > now else (row["data"], stamp, here["data"])), got)
        if stamp > now or not here:
            self._put(con, path, row["data"])
            self._keep(con, t, pk, {"*": stamp})

    def _fields(self, con, o, here, marks, got):
        _, t, pk, stamp, part, without = o
        if not here:
            return
        d = json.loads(here["data"])
        for k, v in part.items():
            if stamp > marks.get("k:" + k, marks.get("*", "")):
                if k in without:
                    d.pop(k, None)
                else:
                    d[k] = v
                marks["k:" + k] = stamp
        got["docs"].append(here["path"])
        self._put(con, here["path"], json.dumps(d, ensure_ascii=False, indent=1))
        self._keep(con, t, pk, marks)

    def _aside(self, con, path, lost, stamp, kept, got):
        a, b = json.loads(lost), json.loads(kept)
        if all(a.get(k) == b.get(k) for k in {*a, *b} - BY_PAPER):
            return                                              # only the PDF or the time of it is another one
        diff = sorted(k.replace("_", " ") for k in {*a, *b} - BY_PAPER if a.get(k) != b.get(k))
        no = int(stamp[19:], 16) if len(stamp) > 19 else -1
        con.execute("INSERT OR IGNORE INTO set_aside (key, at, path, name, who, pc, kept, data) VALUES (?,?,?,?,?,?,?,?)",
                    (f"{path}:{stamp}", str(a.get("updated_at") or "")[:19], path, str(a.get("doc_no") or a.get("quote_no") or a.get("name") or "Draft"), str(a.get("updated_by") or ""), str(no), f"Saved by {b.get('updated_by') or 'another person'}. Different: {', '.join(diff)[:300]}", lost))
        got["contested"].append(("docs", path, no))


NUMBERED_PAPERS = ("quotes", "orders", "purchase", "proforma", "invoices", "payments", "vendor_bills", "vendor_payments", "dcs", "mirs", "grns", "vendor_debit_notes", "letters")
OVER = (("invoice", "invoices", 1), ("vbill", "vbills", -1))


def issues(con):
    """What two PCs did twice, as it stands now: [(what, words, table, record)]. It is looked up afresh, so it goes by itself when a person has put it right."""
    from core.storage import LAYOUT
    from .books import CUSTOMERS, PAYABLES, inr
    from .rules.calc import to_dec
    out = []
    for f in NUMBERED_PAPERS:
        for r in con.execute("SELECT no, COUNT(*) n, MAX(path) path FROM (SELECT COALESCE(json_extract(data, '$.doc_no'), json_extract(data, '$.quote_no')) no, path FROM docs WHERE folder = ? AND COALESCE(json_extract(data, '$.status'), '') NOT IN ('Cancelled', 'Revised')) "
                             "WHERE no <> '' GROUP BY no HAVING COUNT(*) > 1 ORDER BY no", (LAYOUT[f],)).fetchall():
            out.append(("Number given twice", f"{r['no']} was given to {r['n']} documents on different PCs. Cancel the later one and make it again with the next number.", "docs", r["path"]))
    for t, name in (("projects", "number"), ("expenses", "number"), ("changes", "number"), ("users", "username"), ("items", "code"), ("accounts", "name"), ("work_templates", "name")):
        ext = " AND ext = ''" if t == "projects" else ""
        for r in con.execute(f"SELECT id, {name} v FROM {t} WHERE {name} LIKE '%*%'{ext}" if t != "accounts" else "SELECT code id, name v FROM accounts WHERE name LIKE '%*%'").fetchall():      # noqa: S608 - fixed names
            out.append(("Name or number given twice", f"{r['v'].split('*')[0]} was given on two PCs. The later one is marked {r['v']}.", t, r["id"]))
    for r in con.execute("SELECT json_extract(data, '$.vendor.name') v, json_extract(data, '$.inv_no') no, COUNT(*) n, MAX(path) path FROM docs WHERE folder = ? AND COALESCE(json_extract(data, '$.status'), '') <> 'Cancelled' "
                         "GROUP BY LOWER(v), LOWER(no), json_extract(data, '$.inv_date') HAVING COUNT(*) > 1 AND no <> ''", (LAYOUT["vendor_bills"],)).fetchall():
        out.append(("Vendor bill entered twice", f"Bill {r['no']} of {r['v']} was entered {r['n']} times, on different PCs. Cancel all but one, so that it is paid once.", "docs", r["path"]))
    for kind, t, sign in OVER:
        accounts = (CUSTOMERS,) if kind == "invoice" else PAYABLES
        for r in con.execute(f"SELECT d.id, d.number, SUM(l.amount) v FROM entry_lines l JOIN {t} d ON d.id = l.doc_id WHERE l.doc_kind = ? AND l.account IN ({','.join(map(str, accounts))}) GROUP BY d.id HAVING SUM(l.amount) * ? < 0", (kind, sign)).fetchall():      # noqa: S608 - fixed words
            out.append(("Settled twice", f"{r['number']} is settled for {inr(abs(r['v']))} more than its amount. The same payment may have been entered on two PCs. Cancel the later one.", t, r["id"]))
    used = {}
    for r in con.execute("SELECT lot_id, qty FROM lot_uses").fetchall():
        used[r["lot_id"]] = used.get(r["lot_id"], 0) + to_dec(r["qty"])
    for r in con.execute("SELECT id, store_id, descr, unit, qty FROM lots").fetchall() if used else []:
        if (more := used.get(r["id"], 0) - to_dec(r["qty"])) > 0:
            out.append(("Stock issued twice", f"{more:f} {r['unit']} more of {r['descr'][:80]} was issued than the store had. Count the stock, and correct it under Stores.", "stores", r["store_id"]))
    return out


def unwatch(con):
    """Before the layout changes, or when this PC works alone again."""
    for (n,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND name LIKE 'here\\_%' ESCAPE '\\'").fetchall():
        con.execute(f'DROP TRIGGER "{n}"')


def clean(path):
    """A copy of the records of another PC becomes the start of this one. Returns what it had seen."""
    con = db.connect(path)
    try:
        unwatch(con)
        r = con.execute("SELECT value FROM here_state WHERE key = 'seen'").fetchone()
        papers = {x["path"]: [x["sha"], x["size"]] for x in con.execute("SELECT * FROM here_files")}      # what it had beside the records is brought after that
        had = con.execute("SELECT value FROM here_state WHERE key = 'want'").fetchone()
        with db.tx(con):
            for t in ("here_changes", "here_out", "here_files", "sessions", "errors"):
                con.execute(f"DELETE FROM {t}")      # noqa: S608 - fixed names
            con.execute("DELETE FROM here_state WHERE key NOT IN ('seen', 'clock')")
            con.execute("INSERT INTO here_state VALUES ('want', ?)", (json.dumps({**papers, **(json.loads(had[0]) if had else {})}),))
        return json.loads(r[0]) if r else {}
    finally:
        con.close()


def wake(path):
    """Records that were once in OneDrive have the large IDs. They go on with them, so that the journal numbers and seals stay in order."""
    path = str(path)
    if path in db.IDS:
        return
    con = db.connect(path)
    try:
        r = con.execute("SELECT value FROM here_state WHERE key = 'me'").fetchone()
        if r:
            t = [x[0] for x in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'") if not x[0].startswith(ALONE) and x[0] not in OWN]
            t = [x for x in t if [c["name"] for c in con.execute(f'PRAGMA table_info("{x}")') if c["pk"]] == ["id"]]
            last = max(con.execute(f'SELECT MAX(id) FROM "{x}"').fetchone()[0] or 0 for x in t)      # noqa: S608 - names from the database itself
            db.IDS[path] = Ids(json.loads(r[0])["no"], t, last if last >= 1 << 32 else 0)
    finally:
        con.close()
