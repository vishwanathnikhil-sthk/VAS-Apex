"""RFQs to several vendors, renegotiation in rounds, price lock, and the margin decision.

  * Every price a vendor gives is a round of its own and is never changed, so the saving is always visible.
  * A lock selects one vendor and one round for a quantity of a line. It ends on the day the vendor's price ends.
  * The cost of a line is the landed rate: the vendor's rate with its share of freight, packing, insurance and customs.
  * A margin decision belongs to the figures it was made on. When one of them changes before the order, it counts no longer."""
import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal

from .access import can
from .db import Problem, get_setting, log, next_number, now, today, tx
from .presale import boq_lines, done, move_stage, num, pass_by, propose, rupees_in
from .rules.calc import r2, to_dec
from .rules.pricing import LINES
from .sales import as_id, choice, day, one, same_rev, text

PURPOSES = ("Quotation", "Project", "Stock", "Office")
V_STATUS = ("To Be Sent", "Sent", "Replied", "No Reply", "Declined")
EXTRA = (("freight", "Freight"), ("packing", "Packing"), ("insurance", "Insurance"), ("customs", "Customs duty"))
SOON = 7
MEANINGS = [("RFQ", s, w) for s, w in (("Draft", "Not sent yet"), ("Sent", "With the vendors"), ("Closed", "Prices are selected, or it is not needed"))] + [("RFQ vendor", s, w) for s, w in (
    ("To Be Sent", "The RFQ did not go to this vendor yet"), ("Sent", "Waits for the vendor"), ("Replied", "At least one price is entered"), ("No Reply", "The vendor did not answer"), ("Declined", "The vendor does not quote"))] \
    + [("Margin decision", s, w) for s, w in (("Asked", "Waits for the decision"), ("Approved", "May be quoted"), ("Refused", "Prices are to be changed"), ("Changed Since", "A price changed after the decision, so it is to be made again"))]


def D(v):
    return to_dec(v) or Decimal(0)


# ------------------------------------------------------------------ the RFQ
def create(con, user, f, lines, vendors):
    """lines: rows for rfq_lines. vendors: [(name, master id, email)]"""
    purpose = choice(f.get("purpose"), PURPOSES, "Purpose")
    if not lines:
        raise Problem("Select at least one line.")
    names, seen = [], set()
    for n, master, email in vendors:
        n = text(n, "Vendor", 120)
        if n and n.lower() not in seen:
            seen.add(n.lower())
            names.append((n, str(master or "")[:40], text(email, "Email", 80)))
    if not names:
        raise Problem("Select at least one vendor.")
    if len(names) > 20:
        raise Problem("One RFQ can go to 20 vendors.")
    with tx(con):
        v = {"number": next_number(con, "rfq", today()), "purpose": purpose, "boq_id": f.get("boq_id"), "project_id": f.get("project_id"), "request_id": f.get("request_id"), "title": text(f.get("title"), "Title", 160, need=True),
             "reply_by": day(f.get("reply_by"), "Reply by", not_before=today()), "note": text(f.get("note"), "Note to the vendors", 1000), "status": "Draft", "by_id": user["id"], "created_at": now()}
        rid = con.execute(f"INSERT INTO rfqs ({', '.join(v)}) VALUES ({','.join('?' * len(v))})", tuple(v.values())).lastrowid  # noqa: S608 - fixed column names
        keys = ("boq_line_id", "order_line_id", "request_line_id", "line", "descr", "make", "hsn", "unit", "qty", "gst_pct")
        con.executemany(f"INSERT INTO rfq_lines (rfq_id, pos, {', '.join(keys)}) VALUES (?,?,{','.join('?' * len(keys))})", [(rid, n, *(x.get(k) for k in keys)) for n, x in enumerate(lines)])  # noqa: S608
        con.executemany("INSERT INTO rfq_vendors (rfq_id, vendor, master, email, status) VALUES (?,?,?,?,'To Be Sent')", [(rid, *n) for n in names])
        log(con, user, "rfq", rid, "Created", f"{len(lines)} lines, {', '.join(n[0] for n in names)}"[:300])
    return rid


def typed_lines(rows, usual="it"):
    """A list typed for a direct purchase."""
    out = []
    for i, r in enumerate(rows, 1):
        if str(r.get("descr") or "").strip():
            q = num(r.get("qty"), f"Row {i}, quantity", places=3)
            if not q:
                raise Problem(f"Row {i}: enter the quantity.")
            out.append({"line": choice(r.get("line") or usual, list(LINES), f"Row {i}, service line"), "descr": text(r.get("descr"), f"Row {i}, description", 2000, need=True), "make": text(r.get("make"), f"Row {i}, make", 80), "hsn": "".join(c for c in str(r.get("hsn") or "") if c.isdigit())[:8],
                        "unit": text(r.get("unit"), f"Row {i}, unit", 20) or "nos.", "qty": f"{q:f}", "gst_pct": str(r.get("gst_pct") or "18")})
    return out


def add_vendor(con, user, rid, name, master, email):
    with tx(con):
        r = one(con, "rfqs", rid, "RFQ")
        if r["status"] == "Closed":
            raise Problem("This RFQ is closed.")
        name = text(name, "Vendor", 120, need=True)
        if con.execute("SELECT 1 FROM rfq_vendors WHERE rfq_id = ? AND vendor = ? COLLATE NOCASE", (rid, name)).fetchone():
            raise Problem("This vendor is on the RFQ already.")
        con.execute("INSERT INTO rfq_vendors (rfq_id, vendor, master, email, status) VALUES (?,?,?,?,'To Be Sent')", (rid, name, str(master or "")[:40], text(email, "Email", 80)))
        log(con, user, "rfq", rid, "Vendor added", name)


def move_vendor(con, user, vid, to):
    to = choice(to, ("Sent", "No Reply", "Declined"), "Step")
    with tx(con):
        v = one(con, "rfq_vendors", vid, "vendor")
        r = one(con, "rfqs", v["rfq_id"], "RFQ")
        if r["status"] == "Closed":
            raise Problem("This RFQ is closed.")
        con.execute("UPDATE rfq_vendors SET status = ?, sent_at = CASE WHEN ? = 'Sent' AND sent_at = '' THEN ? ELSE sent_at END WHERE id = ?", (to, to, now(), vid))
        if to == "Sent":
            con.execute("UPDATE rfqs SET status = 'Sent', rev = rev + 1 WHERE id = ? AND status = 'Draft'", (r["id"],))
            propose(con, user, r["by_id"], f"Collect the price of {v['vendor']}", r["reply_by"], f"/rfqs/{r['id']}", r["number"], "Follow-Up", v["vendor"])
        else:
            done(con, f"/rfqs/{r['id']}", f"Collect the price of {v['vendor']}")
        log(con, user, "rfq", r["id"], f"{v['vendor']}: {to}")


def close(con, user, rid, rev, again=False):
    with tx(con):
        r = one(con, "rfqs", rid, "RFQ")
        same_rev(r, rev, "RFQ")
        con.execute("UPDATE rfqs SET status = ?, rev = rev + 1 WHERE id = ?", ("Sent" if again else "Closed", rid))
        if not again:
            done(con, f"/rfqs/{rid}")
        log(con, user, "rfq", rid, "Reopened" if again else "Closed")


# ------------------------------------------------------------------ prices, in rounds
def offer(con, user, vid, f, rates):
    """rates: {rfq line id: what was typed}. An empty one means: not quoted."""
    with tx(con):
        v = one(con, "rfq_vendors", vid, "vendor")
        r = one(con, "rfqs", v["rfq_id"], "RFQ")
        if r["status"] == "Closed":
            raise Problem("This RFQ is closed. Reopen it to enter a price.")
        lines = {x["id"]: x for x in con.execute("SELECT * FROM rfq_lines WHERE rfq_id = ?", (r["id"],))}
        got = {}
        for k, t in rates.items():
            if k in lines and str(t).strip():
                n = num(t, f"Line {lines[k]['pos'] + 1}, rate", places=4)
                if n:
                    got[k] = f"{n:f}"
        if not got:
            raise Problem("Enter the rate of at least one line.")
        dated = day(f.get("dated") or today(), "Date of the price")
        if dated > today():
            raise Problem("Date of the price cannot be in the future.")
        n = con.execute("SELECT COALESCE(MAX(round), 0) + 1 FROM offers WHERE rfq_vendor_id = ?", (vid,)).fetchone()[0]
        o = {"rfq_vendor_id": vid, "round": n, "dated": dated, "valid_until": day(f.get("valid_until"), "Valid until", not_before=dated), **{k: text(f.get(k), w, m) for k, w, m in (("ref", "Vendor's reference", 60), ("delivery", "Delivery period", 100), ("warranty", "Warranty", 100), ("terms", "Payment terms", 300), ("spoke_to", "Spoke to", 80), ("note", "Note", 500))},
             **{k: rupees_in(f.get(k), w) for k, w in EXTRA}, "user_id": user["id"], "at": now()}
        oid = con.execute(f"INSERT INTO offers ({', '.join(o)}) VALUES ({','.join('?' * len(o))})", tuple(o.values())).lastrowid  # noqa: S608
        con.executemany("INSERT INTO offer_rates (offer_id, rfq_line_id, rate) VALUES (?,?,?)", [(oid, k, x) for k, x in got.items()])
        con.execute("UPDATE rfq_vendors SET status = 'Replied', sent_at = CASE WHEN sent_at = '' THEN ? ELSE sent_at END WHERE id = ?", (now(), vid))
        con.execute("UPDATE rfqs SET status = 'Sent', rev = rev + 1 WHERE id = ?", (r["id"],))
        done(con, f"/rfqs/{r['id']}", f"Collect the price of {v['vendor']}")
        log(con, user, "rfq", r["id"], f"{v['vendor']}: round {n}", f"{len(got)} of {len(lines)} lines")
    return oid


def board(con, rid):
    """The RFQ side by side: {lines, vendors: [{vendor, rounds, last, first, landed: {line: rate}, total, all_quoted}], best: {line: vendor id}}"""
    lines = con.execute("SELECT * FROM rfq_lines WHERE rfq_id = ? ORDER BY pos", (rid,)).fetchall()
    vendors, best = [], {}
    for v in con.execute("SELECT * FROM rfq_vendors WHERE rfq_id = ? ORDER BY id", (rid,)).fetchall():
        rounds = [dict(o) | {"rates": {x["rfq_line_id"]: x["rate"] for x in con.execute("SELECT * FROM offer_rates WHERE offer_id = ?", (o["id"],))}} for o in con.execute("SELECT * FROM offers WHERE rfq_vendor_id = ? ORDER BY round", (v["id"],)).fetchall()]
        x = {"vendor": v, "rounds": rounds, "last": rounds[-1] if rounds else None, "landed": {}, "first": {}, "total": Decimal(0), "extra": 0, "missing": len(lines)}
        for o in rounds:
            for k, rate in o["rates"].items():
                x["first"].setdefault(k, rate)
        if rounds:
            x["landed"] = landed(rounds[-1], lines)
            x["total"] = sum((x["landed"][y["id"]] * D(y["qty"]) for y in lines if y["id"] in x["landed"]), Decimal(0))
            x["missing"] = sum(y["id"] not in x["landed"] for y in lines)
            for k, rate in x["landed"].items():
                if k not in best or rate < best[k][0]:
                    best[k] = (rate, v["id"])
        vendors.append(x)
    return {"lines": lines, "vendors": vendors, "best": {k: b[1] for k, b in best.items()}}


def landed(o, lines):
    """{line: rate with its share of what comes on top}. The share goes by value."""
    base = {y["id"]: D(o["rates"][y["id"]]) * D(y["qty"]) for y in lines if y["id"] in o["rates"]}
    on_top, whole = Decimal(sum(o[k] for k, _ in EXTRA)) / 100, sum(base.values())
    return {k: D(o["rates"][k]) * (1 + on_top / whole if whole else 1) for k in base}


# ------------------------------------------------------------------ price lock
def lock(con, user, rid, picks, reason=""):
    """picks: [(rfq line id, rfq vendor id, quantity or '')]. Two vendors can share a line."""
    with tx(con):
        r = one(con, "rfqs", rid, "RFQ")
        b = board(con, rid)
        lines, vendors = {x["id"]: x for x in b["lines"]}, {x["vendor"]["id"]: x for x in b["vendors"]}
        n, higher, why = 0, [], text(reason, "Reason", 300)
        by = {}
        for k, v, q in picks:
            if k not in lines or v not in vendors:
                raise Problem("That line or vendor was not found. Reload the page.")
            by.setdefault(k, []).append((v, D(q) if str(q or "").strip() else None))
        for k, parts in by.items():
            x, free = lines[k], D(lines[k]["qty"]) - sum(D(y["qty"]) for y in live(con, k))
            for v, q in parts:
                w = vendors[v]
                if k not in w["landed"]:
                    raise Problem(f"{w['vendor']['vendor']} did not quote line {x['pos'] + 1}.")
                q = free if q is None else q
                if q <= 0 or q > free:
                    raise Problem(f"Line {x['pos'] + 1}: {free.normalize():f} {x['unit']} can still be locked." if free > 0 else f"Line {x['pos'] + 1} is locked already. Unlock it first.")
                o = w["last"]
                if o["valid_until"] < today():
                    raise Problem(f"The price of {w['vendor']['vendor']} ended on {show(o['valid_until'])}. Enter a new round first.")
                if b["best"][k] != v:
                    higher.append(f"line {x['pos'] + 1}, {w['vendor']['vendor']}")
                uid = con.execute("SELECT uid, boq_id FROM boq_lines WHERE id = ?", (x["boq_line_id"] or 0,)).fetchone()
                con.execute("INSERT INTO locks (rfq_line_id, boq_uid, boq_id, offer_id, vendor, master, qty, rate, landed, first_rate, valid_until, reason, user_id, at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (k, uid["uid"] if uid else "", _current(con, uid["boq_id"]) if uid else None, o["id"], w["vendor"]["vendor"], w["vendor"]["master"], f"{q.normalize():f}", o["rates"][k], f"{w['landed'][k]:.6f}", w["first"][k], o["valid_until"], why, user["id"], now()))
                free -= q
                n += 1
        if higher and not why:
            raise Problem(f"Not the lowest price: {'; '.join(higher[:4])}. Enter the reason.")
        if higher:
            pass_by(con, user, 2 if r["boq_id"] else 3, f"{r['number']}: not the lowest vendor", f"/rfqs/{rid}", why)
        log(con, user, "rfq", rid, "Price locked", f"{n} {'line' if n == 1 else 'lines'}" + (f". {why}" if why else ""))
    return n


def _current(con, boq):
    """A price that comes while the BOQ was revised belongs to the version that counts now."""
    b = con.execute("SELECT * FROM boqs WHERE id = ?", (boq,)).fetchone()
    r = con.execute("SELECT id FROM boqs WHERE number = ? AND status = 'Frozen' ORDER BY version DESC LIMIT 1", (b["number"],)).fetchone()
    return r["id"] if r else boq


def live(con, rfq_line):
    return con.execute("SELECT * FROM locks WHERE rfq_line_id = ? AND undone_at = '' ORDER BY id", (rfq_line,)).fetchall()


def unlock(con, user, lid, reason):
    with tx(con):
        x = one(con, "locks", lid, "price")
        if x["undone_at"]:
            raise Problem("This price is unlocked already.")
        if x["po"]:
            raise Problem("This price is on a vendor PO. Cancel that PO first.")
        con.execute("UPDATE locks SET undone_at = ?, undone_why = ? WHERE id = ?", (now(), text(reason, "Reason", 300, need=True), lid))
        rid = con.execute("SELECT rfq_id FROM rfq_lines WHERE id = ?", (x["rfq_line_id"],)).fetchone()[0]
        log(con, user, "rfq", rid, "Price unlocked", f"{x['vendor']}. {reason}")
    return rid


def show(iso):
    return f"{date.fromisoformat(iso):%d-%b-%Y}"


def ending(con):
    """Locked prices that are still needed, by the day they end."""
    return con.execute("SELECT k.*, l.descr, l.unit, r.number, r.id rfq_id, r.purpose FROM locks k JOIN rfq_lines l ON l.id = k.rfq_line_id JOIN rfqs r ON r.id = l.rfq_id WHERE k.undone_at = '' AND k.po = '' AND r.status <> 'Closed' ORDER BY k.valid_until, k.id").fetchall()


# ------------------------------------------------------------------ the price of a BOQ
def sheet(con, bid):
    """One row for each BOQ line: cost from the locked prices or the budget, what is added, the selling rate and the margin. And the sums by package and service line."""
    lim = D(get_setting(con, "limits")["min_margin"])
    rows, warn, soon = [], [], (date.fromisoformat(today()) + timedelta(days=SOON)).isoformat()
    locks = {}
    for k in con.execute("SELECT * FROM locks WHERE boq_id = ? AND undone_at = '' ORDER BY id", (bid,)):
        locks.setdefault(k["boq_uid"], []).append(k)
    for x in boq_lines(con, bid):
        q, ks = D(x["qty"]), locks.get(x["uid"], [])
        held = sum(D(k["qty"]) for k in ks)
        bought = sum(D(k["qty"]) * D(k["landed"]) for k in ks)
        rest, base = max(q - held, Decimal(0)), "Vendor"
        if rest and x["budget"]:
            bought += rest * D(x["budget"])
            base = "Budget" if not held else "Vendor and budget"
        elif rest:
            base = "None" if not held else "Part"
        ended = [k for k in ks if k["valid_until"] < today()]
        cost = (bought / q if q and base not in ("None", "Part") else Decimal(0)) + D(x["added"]) if base not in ("None", "Part") else None
        rate = D(x["rate"]) if x["rate"] else r2(cost / (1 - D(x["margin"]) / 100)) if cost is not None and x["margin"] else None
        r = {"x": x, "qty": q, "locks": ks, "base": base, "cost": cost, "rate": rate, "ended": bool(ended), "soon": any(today() <= k["valid_until"] <= soon for k in ks), "margin": (rate - cost) / rate * 100 if rate and cost is not None else None}
        r["tcost"], r["tsell"] = (cost * q if cost is not None else Decimal(0)), (rate * q if rate else Decimal(0))
        rows.append(r)
    say = lambda key, words: [str(r["x"]["pos"] + 1) for r in rows if key(r)] and warn.append((words, [str(r["x"]["pos"] + 1) for r in rows if key(r)]))  # noqa: E731
    say(lambda r: r["base"] in ("None", "Part"), "No price yet")
    say(lambda r: "udget" in r["base"], "Budget rate, not from a vendor")
    say(lambda r: r["ended"], "The vendor's price has ended")
    say(lambda r: r["soon"] and not r["ended"], f"The vendor's price ends within {SOON} days")
    say(lambda r: r["rate"] is None, "No selling rate yet")
    say(lambda r: r["margin"] is not None and r["margin"] < 0, "Sold below cost")

    def sums(key):
        out = {}
        for r in rows:
            c = out.setdefault(key(r), [Decimal(0), Decimal(0)])
            c[0] += r["tcost"]
            c[1] += r["tsell"]
        return [(k, c, s, (s - c) / s * 100 if s else None) for k, (c, s) in out.items()]
    cost, sell = sum((r["tcost"] for r in rows), Decimal(0)), sum((r["tsell"] for r in rows), Decimal(0))
    margin = (sell - cost) / sell * 100 if sell else None
    mark = hashlib.sha256(json.dumps([[r["x"]["uid"], str(r["qty"].normalize()), f"{r['cost'] or 0:.4f}", f"{r['rate'] or 0:.4f}"] for r in rows]).encode()).hexdigest()[:32]
    return {"rows": rows, "warn": warn, "packages": sums(lambda r: r["x"]["package"] or "Other"), "lines": sums(lambda r: r["x"]["line"]), "cost": cost, "sell": sell, "margin": margin, "low": margin is not None and margin < lim, "least": lim, "mark": mark,
            "ready": bool(rows) and all(r["rate"] and r["cost"] is not None for r in rows), "backed": sum((sum(D(k["qty"]) * D(k["landed"]) for k in r["locks"]) for r in rows), Decimal(0)) / cost if cost else Decimal(0)}


def save_prices(con, user, bid, rev, rows):
    """rows: {boq line id: {budget, budget_note, added, margin, rate}}"""
    with tx(con):
        b = one(con, "boqs", bid, "BOQ")
        same_rev(b, rev, "BOQ")
        if b["status"] != "Frozen":
            raise Problem("Freeze the BOQ first. Prices belong to a frozen version.")
        here = {x["id"]: x for x in boq_lines(con, bid)}
        for k, r in rows.items():
            x = here.get(k)
            if not x:
                continue
            n = x["pos"] + 1
            v = {c: (f"{num(r.get(c), f'Line {n}, {w}', high=top, places=4):f}" if str(r.get(c) or "").strip() else "") for c, w, top in (("budget", "budget rate", Decimal(10 ** 9)), ("added", "added cost", Decimal(10 ** 9)), ("margin", "margin", Decimal(95)), ("rate", "selling rate", Decimal(10 ** 9)))}
            v["budget_note"] = text(r.get("budget_note"), f"Line {n}, note of the budget rate", 200, need=bool(v["budget"]) and not x["budget"])
            v["added"] = v["added"] or "0"
            con.execute("UPDATE boq_lines SET budget = ?, added = ?, margin = ?, rate = ?, budget_note = ? WHERE id = ?", (v["budget"], v["added"], v["margin"], v["rate"], v["budget_note"], k))
        con.execute("UPDATE boqs SET rev = rev + 1 WHERE id = ?", (bid,))
        move_stage(con, user, b["opp_id"], "Pricing")


def decision(con, bid, s=None):
    """(the last margin decision, whether it still stands)"""
    r = con.execute("SELECT m.*, u.name who, a.name asked FROM margin_calls m LEFT JOIN users u ON u.id = m.user_id JOIN users a ON a.id = m.asked_by WHERE m.boq_id = ? ORDER BY m.id DESC LIMIT 1", (bid,)).fetchone()
    return (r, bool(r) and r["status"] == "Approved" and r["mark"] == (s or sheet(con, bid))["mark"]) if r else (None, False)


def ask(con, user, bid, note):
    with tx(con):
        b, s = one(con, "boqs", bid, "BOQ"), sheet(con, bid)
        if b["status"] != "Frozen" or not s["ready"]:
            raise Problem("Every line needs a cost and a selling rate first.")
        con.execute("UPDATE margin_calls SET status = 'Changed Since' WHERE boq_id = ? AND status = 'Asked'", (bid,))
        mid = con.execute("INSERT INTO margin_calls (boq_id, cost, sell, margin, mark, note, status, asked_by, asked_at) VALUES (?,?,?,?,?,?,'Asked',?,?)", (bid, int(r2(s["cost"]) * 100), int(r2(s["sell"]) * 100), f"{s['margin']:.2f}", s["mark"], text(note, "Note", 500), user["id"], now())).lastrowid
        log(con, user, "boq", bid, "Margin decision asked", f"{s['margin']:.2f}%")
        boss = con.execute("SELECT id FROM users WHERE active = 1 AND role = 'Owner' ORDER BY id LIMIT 1").fetchone()
        if boss and boss["id"] != user["id"]:
            propose(con, user, boss["id"], f"Decide the margin: {b['title']}", today(), f"/pricing/{bid}", b["number"])
    return mid


def decide(con, user, bid, f):
    to = choice(f.get("to"), ("Approved", "Refused"), "Decision")
    with tx(con):
        b, s = one(con, "boqs", bid, "BOQ"), sheet(con, bid)
        m, _ = decision(con, bid, s)
        if not m or m["status"] != "Asked":
            raise Problem("No margin decision is asked for.")
        if not can(user, "margin.decide"):
            raise Problem("The margin is decided by the Owner or an Admin.")
        if m["mark"] != s["mark"]:
            raise Problem("A price changed after the decision was asked for. Ask for it again.")
        if s["low"] and user["role"] != "Owner":
            raise Problem(f"The margin of {s['margin']:.2f}% is below the minimum of {s['least']}%. Only the Owner can approve it.")
        note = text(f.get("reason"), "Note", 500, need=to == "Refused" or s["low"])
        con.execute("UPDATE margin_calls SET status = ?, user_id = ?, at = ?, note = CASE WHEN ? = '' THEN note ELSE ? END WHERE id = ?", (to, user["id"], now(), note, note, m["id"]))
        if to == "Approved" and s["low"]:
            pass_by(con, user, 2, f"{b['number']}: margin {s['margin']:.2f}%, below the minimum", f"/pricing/{bid}", note)
        done(con, f"/pricing/{bid}")
        log(con, user, "boq", bid, f"Margin {to.lower()}", f"{s['margin']:.2f}%. {note}")
    return to


def skipped(con, opp, b=None):
    """The steps of process 2 that a quotation was made without."""
    out = []
    if not con.execute("SELECT 1 FROM designs WHERE opp_id = ?", (opp,)).fetchone():
        out.append("Design")
    if not b:
        return [*out, "Final BOQ", "Vendor prices", "Margin decision"]
    if not con.execute("SELECT 1 FROM rfqs WHERE boq_id IN (SELECT id FROM boqs WHERE number = ?)", (b["number"],)).fetchone():
        out.append("Vendor prices")
    return out


def quote_items(s):
    """The lines of a priced BOQ as lines of a quotation, with a section for each package."""
    out, sec = [], None
    for r in s["rows"]:
        x = r["x"]
        head = (x["package"] or x["section"] or "Items", x["line"])
        if head != sec:
            sec = head
            out.append({"type": "section", "desc": head[0], "sline": head[1]})
        out.append({"type": "item", "desc": x["descr"], "make": x["make"], "model": x["model"], "hsn": x["hsn"], "qty": x["qty"], "unit": x["unit"], "rate": f"{r['rate']:f}", "cost": f"{r['cost']:.4f}", "gst_pct": x["gst_pct"], "sline": x["line"], "package": x["package"], "boq_uid": x["uid"]})
    return out


# ------------------------------------------------------------------ vendor POs from locked prices
def for_po(con, rfq_id=None, boq_id=None):
    """Locked prices that are not on a PO yet, by vendor: {vendor: [lock with its line]}"""
    sql = "SELECT k.*, l.descr, l.make, l.hsn, l.unit, l.gst_pct, l.line, l.order_line_id, l.request_line_id, l.rfq_id FROM locks k JOIN rfq_lines l ON l.id = k.rfq_line_id WHERE k.undone_at = '' AND k.po = '' AND "
    rows = con.execute(sql + ("l.rfq_id = ?" if rfq_id else "k.boq_id = ?") + " ORDER BY k.vendor, l.pos", (rfq_id or boq_id,)).fetchall()
    out = {}
    for r in rows:
        out.setdefault(r["vendor"], []).append(r)
    return out


def recheck(con, k, order_line=None):
    """Why a price of the quotation stage cannot be used as it is (route C): validity, quantity and specification."""
    out = []
    if k["valid_until"] < today():
        out.append(f"The price ended on {show(k['valid_until'])}")
    if order_line:
        if D(order_line["qty"]) > D(k["qty"]):
            out.append(f"The order has {order_line['qty']} {order_line['unit']}, the price is for {k['qty']}")
        if order_line["unit"] != k["unit"]:
            out.append("The unit is another one")
        if order_line["make"] and k["make"] and order_line["make"].lower() != k["make"].lower():
            out.append("The make is another one")
    return out


def used(con, user, ids, po, number_):
    with tx(con):
        for i in ids:
            con.execute("UPDATE locks SET po = ? WHERE id = ? AND po = ''", (po, as_id(i, "Price")))
        for (rid,) in con.execute(f"SELECT DISTINCT l.rfq_id FROM locks k JOIN rfq_lines l ON l.id = k.rfq_line_id WHERE k.id IN ({','.join('?' * len(ids))})", list(ids)).fetchall():  # noqa: S608
            log(con, user, "rfq", rid, "Vendor PO made", number_)


def saving(con, po):
    """(at the first price, at the price of the PO) for a PO that came from an RFQ"""
    r = con.execute("SELECT SUM(CAST(first_rate AS REAL) * CAST(qty AS REAL)) a, SUM(CAST(rate AS REAL) * CAST(qty AS REAL)) b FROM locks WHERE po = ?", (po,)).fetchone()
    return (r["a"], r["b"]) if r["a"] else None
