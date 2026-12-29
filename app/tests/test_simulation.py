"""Layer 3b: 60 working days of random use by several people, then rules that must always hold."""
import json
import random
from decimal import Decimal

import pytest
from conftest import ahead, item, section

from apex import db, desk, sales
from apex.db import Problem
from apex.rules import pricing


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_sixty_days(w, seed):
    rnd = random.Random(seed)
    people = ["sales", "sales2", "admin", "owner", "owner2"]
    cust = [w.customer(f"Customer {i}", state=rnd.choice(["36", "37", "29"])) for i in range(8)]
    quotes, refused, done = [], 0, 0

    def lines():
        out = []
        for _ in range(rnd.randint(1, 3)):
            out.append(section(rnd.choice(["in", "it", "re", "co"])))
            for _i in range(rnd.randint(1, 6)):
                cost = Decimal(rnd.randint(0, 500000)) / 100
                out.append(item(cost=str(cost), rate=str((cost * Decimal(rnd.choice(["1.05", "1.18", "1.25", "1.4"]))).quantize(Decimal("0.01")) or 1), qty=str(Decimal(rnd.randint(1, 90000)) / 100), gst=rnd.choice(["5", "18"])))
        return out

    for _day in range(60):
        for _ in range(rnd.randint(12, 30)):
            by = rnd.choice(people)
            qid = rnd.choice(quotes) if quotes else None
            rev = w.q(qid)["rev"] - (rnd.random() < .05) if qid else 0
            u, c = w.u(by), w.con
            jobs = [lambda: quotes.append(w.quote(rnd.choice(cust), lines(), by if by != "x" else "sales"))]
            if qid:
                jobs += [lambda: w.fill(qid, lines(), by, disc_pct=rnd.choice(["0", "0", "3", "12.5"])), lambda: sales.submit(c, u, qid, rev), lambda: sales.submit(c, u, qid, rev),
                         lambda: sales.decide(c, u, qid, rev, rnd.random() < .7, "Checked"), lambda: sales.decide(c, u, qid, rev, True), lambda: sales.withdraw(c, u, qid, rev),
                         lambda: sales.send(c, u, qid, rev, ahead(rnd.randint(-1, 9))), lambda: sales.send(c, u, qid, rev, ahead(3)), lambda: sales.lose(c, u, qid, rev, "Price"),
                         lambda: sales.reopen(c, u, qid, rev, "Again", ahead(2)), lambda: quotes.append(sales.new_version(c, u, qid, rev, "Change")),
                         lambda: sales.win(c, u, qid, rev, {"po_number": f"PO{rnd.randint(1, 60)}", "po_date": db.today(), "handover": ahead(40), "manager_id": w.u("pm")["id"]})]
            try:
                rnd.choice(jobs)()
                done += 1
            except Problem:
                refused += 1
    assert done > 250 and refused > 100, (done, refused)
    con = w.con
    rows = con.execute("SELECT * FROM quotes").fetchall()
    assert len({(r["number"], r["version"]) for r in rows}) == len(rows)
    for r in rows:
        ln = sales.lines_of(con, r["id"])
        t = sales.figures(con, ln, r["disc_pct"], json.loads(r["customer"]))
        assert [pricing.paise(Decimal(t[k])) for k in ("cost", "taxable", "tax", "grand")] == [r["total_cost"], r["taxable"], r["tax"], r["grand"]], "stored totals always equal the lines"
        h = [x for x in db.history(con, "quote", r["id"])][::-1]
        if r["approved_by"] and r["status"] in ("Approved", "Sent", "Won", "Lost"):
            assert r["approved_by"] not in {x["user_id"] for x in h if x["action"] in ("Started", "Saved", "New version", "Sent for approval")}, "nobody approved their own work"
        if r["status"] in ("Approved", "Sent", "Won") and not r["approved_by"]:
            assert not sales.approval_reasons(con, r, ln, t), "nothing over a limit slipped through"
        if r["status"] in ("Sent", "Won", "Lost"):
            assert any(x["action"].startswith("Approved") for x in h)
    for (no,) in con.execute("SELECT DISTINCT number FROM quotes"):
        assert con.execute("SELECT COUNT(*) FROM quotes WHERE number = ? AND status <> 'Replaced'", (no,)).fetchone()[0] == 1, "one live version of each quotation"
    won = con.execute("SELECT COUNT(*) FROM quotes WHERE status = 'Won'").fetchone()[0]
    assert won == con.execute("SELECT COUNT(*) FROM projects").fetchone()[0] > 0
    assert not con.execute("SELECT 1 FROM projects GROUP BY customer_id, lower(po_number) HAVING COUNT(*) > 1").fetchone()
    flow = desk.money(con)
    for step, st in ((1, ("Draft", "Waiting For Approval")), (2, ("Approved", "Sent")), (3, ("Won", "Won"))):
        assert sum(x["values"][step] for x in flow) == con.execute("SELECT COALESCE(SUM(taxable), 0) FROM quotes WHERE status IN (?, ?)", st).fetchone()[0], "Home adds up to the paisa"
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and not con.execute("PRAGMA foreign_key_check").fetchall()
