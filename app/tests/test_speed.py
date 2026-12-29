"""At least five years of data, against the limits in the profile (Release Gate 8: G6). Lists 1 s, search 0.3 s, reports 5 s."""
import random
import time

import pytest
from conftest import World

from apex import db


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    w = World(tmp_path_factory.mktemp("big"))
    r, con = random.Random(5), w.con
    st = ["Draft"] * 2 + ["Waiting For Approval"] + ["Approved", "Sent", "Sent"] + ["Won"] * 5 + ["Lost"] * 9 + ["Replaced"] * 8
    with db.tx(con):
        con.execute("DROP TRIGGER lines_ins")
        con.executemany("INSERT INTO customers (id, name, state_code, created_at) VALUES (?,?,'36','2022-01-01T00:00:00')", [(i, f"Customer {i} {r.choice(['Labs', 'Hospitals', 'Colleges'])}") for i in range(1, 1201)])
        con.executemany("INSERT INTO items (id, code, name, line, unit, gst_pct, cost, margin_pct, priced_on, created_at) VALUES (?,?,?,?,'nos.','18','100','16','2026-01-01','2022-01-01T00:00:00')",
                        [(i, f"IT{i}", f"Item number {i} {r.choice(['cable', 'panel', 'board'])}", r.choice(["in", "it", "re"])) for i in range(1, 4001)])
        con.executemany("INSERT INTO enquiries (id, number, customer_id, title, line, value, owner_id, follow_up, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,'2024-01-01T00:00:00')",
                        [(i, f"E{i}", r.randint(1, 1200), f"Work {i}", r.choice(["in", "it", "re"]), 10 ** 8, r.randint(1, 5), "2026-12-01", "Open" if i % 40 == 0 else "Lost") for i in range(1, 5001)])
        con.executemany("INSERT INTO quotes (id, number, customer_id, customer, title, dated, valid_until, status, owner_id, status_at, taxable, total_cost, created_at, follow_up) VALUES (?,?,?,'{\"name\":\"c\",\"gstin\":\"\",\"state_code\":\"36\",\"address\":\"\",\"contact\":\"\"}',?,'2024-01-01','2024-02-01',?,?,'2026-12-01T00:00:00',?,?,'2024-01-01T00:00:00',?)",
                        [(i, f"VA/Q/{i}", r.randint(1, 1200), f"Office work {i}", s, r.randint(1, 5), 10 ** 8, 8 * 10 ** 7, "2026-12-01" if s == "Sent" else "") for i in range(1, 7001) for s in [r.choice(st)]])
        con.executemany("INSERT INTO quote_lines (quote_id, pos, kind, line, no, descr, unit, qty, cost, rate, gst_pct) VALUES (?,?,?,?,?,?,'nos.','2','80','100','18')",
                        ((q, p, "section" if p % 20 == 0 else "item", "in" if p < 20 else "it", str(p), "A usual description of an item in a BoQ") for q in range(1, 7001) for p in range(40)))
        con.executemany("INSERT INTO history (at, user_id, who, kind, ref_id, action) VALUES ('2026-11-01T00:00:00',?,?,'quote',?,?)", ((1, "x", q, a) for q in range(1, 7001) for a in ("Started", "Saved", "Saved", "Sent to customer")))
        won = con.execute("SELECT id, customer_id FROM quotes WHERE status = 'Won'").fetchall()
        con.executemany("INSERT INTO projects (number, quote_id, customer_id, title, po_number, po_date, handover, manager_id, value, budget, status, created_at) VALUES (?,?,?,?,?,'2024-01-01','2027-03-01',6,1,1,'Live','2024-01-01T00:00:00')",
                        [(f"P{i}", q["id"], q["customer_id"], f"Project {i}", f"PO{i}") for i, q in enumerate(won)])
        _work_and_money(r, con)
    yield w
    con.close()


def _work_and_money(r, con):
    """Five years of a busy firm: 200 projects a year, 60 people's worth of tasks, 6,000 invoices, 12,000 vendor bills, 110,000 ledger lines."""
    ps = [x[0] for x in con.execute("SELECT id FROM projects ORDER BY id")]
    con.execute("UPDATE projects SET status = 'Closed' WHERE id % 12 <> 0")
    con.execute("INSERT INTO order_lines (project_id, pos, line, no, descr, unit, qty, rate, cost, gst_pct) SELECT p.id, l.pos, l.line, l.no, l.descr, l.unit, l.qty, l.rate, l.cost, l.gst_pct FROM projects p JOIN quote_lines l ON l.quote_id = p.quote_id WHERE l.kind = 'item'")
    day = lambda: f"{r.randint(2022, 2026)}-{r.randint(1, 12):02}-{r.randint(1, 28):02}"  # noqa: E731
    con.executemany("INSERT INTO tasks (project_id, phase, title, line, owner_id, start, finish, status, pos, created_at) VALUES (?,'Site Work',?,'in',?,?,?,?,?,'2024-01-01T00:00:00')", ((p, f"Task {i}", r.randint(1, 8), a, max(a, day()), "Not Started" if p % 12 == 0 else "Done", i) for p in ps for i in range(40) for a in [day()]))
    con.executemany("INSERT INTO vendors (id, name, kind, state_code, created_at) VALUES (?,?,'Vendor','36','2022-01-01T00:00:00')", [(i, f"Vendor {i}") for i in range(1, 801)])
    con.executemany("INSERT INTO needs (project_id, line, descr, unit, qty, on_site, lead_days, order_by, created_at) VALUES (?,'in',?,'nos.','5',?,10,?,'2024-01-01T00:00:00')", ((p, f"Board {i}", day(), day()) for p in ps for i in range(20)))
    con.executemany("INSERT INTO pos (id, number, kind, vendor_id, project_id, dated, due, status, taxable, tax, grand, owner_id, status_at, created_at) VALUES (?,?,'Purchase',?,?,'2024-01-01',?,?,1000000,180000,1180000,6,'2024-01-01','2024-01-01')",
                    ((i, f"PO{i}", r.randint(1, 800), r.choice(ps), day(), "Sent" if i % 30 == 0 else "Received") for i in range(1, 12001)))
    con.execute("DROP TRIGGER po_lines_ins")
    con.executemany("INSERT INTO po_lines (po_id, pos, line, account, descr, unit, qty, rate, gst_pct) VALUES (?,?,'in',4003,'Board','nos.','10','1000','18')", ((i, k) for i in range(1, 12001) for k in range(4)))
    con.executemany("INSERT INTO invoices (id, number, kind, project_id, customer, dated, due, status, taxable, cgst, sgst, grand, owner_id, status_at, created_at) VALUES (?,?,'Invoice',?,?,?,?,'Issued',10000000,900000,900000,11800000,6,'2024-01-01','2024-01-01')", ((i, f"VA/{i}", r.choice(ps), '{"name":"C","gstin":"","state_code":"36","pos":"36"}', day(), day()) for i in range(1, 6001)))
    con.executemany("INSERT INTO vbills (id, number, vendor_id, po_id, bill_no, bill_date, fy, due, status, taxable, cgst, sgst, igst, round_off, total, payable, entered_by, status_at, created_at) SELECT ?,?,vendor_id,id,?,?,'24-25',?,'Posted',1000000,90000,90000,0,0,1180000,1180000,8,'2024-01-01','2024-01-01' FROM pos WHERE id = ?", ((i, f"BL{i}", f"B{i}", day(), day(), i) for i in range(1, 12001)))
    inv = con.execute("SELECT v.id, v.project_id, v.dated, p.customer_id FROM invoices v JOIN projects p ON p.id = v.project_id").fetchall()
    bills = con.execute("SELECT b.id, o.project_id, b.bill_date, b.vendor_id FROM vbills b JOIN pos o ON o.id = b.po_id").fetchall()
    ents, lines, n = [], [], 0

    def put(kind, ref, dated, rows):
        nonlocal n
        n += 1
        ents.append((n, f"JE{n}", dated, kind, ref))
        lines.extend((n, *x) for x in rows)
    for v in inv:
        put("invoice", v[0], v[2], [(2301, "in", v[1], "customer", v[3], "invoice", v[0], 11800000), (3001, "in", v[1], "", None, "", None, -10000000), (1411, "hq", None, "", None, "", None, -1800000)])
        if v[0] % 5:
            put("money", v[0], v[2], [(2402, "hq", None, "", None, "", None, 11800000), (2301, "in", v[1], "customer", v[3], "invoice", v[0], -11800000)])
    for b in bills:
        put("vbill", b[0], b[2], [(4003, "in", b[1], "", None, "", None, 1000000), (2514, "hq", None, "", None, "", None, 180000), (1302, "in", b[1], "vendor", b[3], "vbill", b[0], -1180000)])
        if b[0] % 5:
            put("money", b[0], b[2], [(1302, "in", b[1], "vendor", b[3], "vbill", b[0], 1180000), (2402, "hq", None, "", None, "", None, -1180000)])
    con.executemany("INSERT INTO entries (id, number, dated, kind, ref_id, note, who, at, seal) VALUES (?,?,?,?,?,'Made for the test','x','2024-01-01','x')", ents)
    con.executemany("INSERT INTO entry_lines (entry_id, account, line, project_id, party_kind, party_id, doc_kind, doc_id, amount) VALUES (?,?,?,?,?,?,?,?,?)", lines)


@pytest.mark.parametrize(("url", "limit"), [("/", 1), ("/quotes?status=All", 1), ("/quotes", 1), ("/quotes?status=All&page=100", 1), ("/customers", 1), ("/items", 1), ("/enquiries?status=All", 1), ("/projects", 1),
                                            ("/quotes/3500", 1), ("/quotes/3500/pdf", 5), ("/search?q=Customer 77", .3), ("/search?q=zzzz", .3), ("/items/find?q=cable", .3), ("/system", 1),
                                            ("/workspace", 1), ("/timeline", 1), ("/projects?status=All", 1), ("/projects/12", 1), ("/projects/12/plan", 1), ("/projects/12/plan?view=gantt", 1), ("/projects/12/order", 1), ("/projects/12/material", 1), ("/projects/12/progress", 1), ("/projects/12/money", 1), ("/projects/12/bill", 1), ("/orders", 1), ("/orders?status=All", 1),
                                            ("/orders/77", 1), ("/vendors", 1), ("/vendors/5", 1), ("/vendor-bills", 1), ("/vendor-bills?status=All", 1), ("/vendor-bills/9", 1), ("/invoices", 1), ("/invoices/9", 1), ("/receipts", 1), ("/receipts/new?party_id=70", 1), ("/payments/new?party_id=5", 1), ("/cash", 1), ("/accounts/entries", 1), ("/accounts", 5), ("/accounts/sheet", 5), ("/accounts/trial", 5),
                                            ("/accounts/ledger/2402", 5), ("/accounts/gst", 5), ("/accounts/ages", 5), ("/accounts/bank", 5), ("/accounts/close", 5), ("/accounts/journal", 1)])
def test_limits(big, url, limit):
    c = big.client("owner")
    c.get(url)
    took = []
    for _ in range(3):
        t = time.perf_counter()
        assert c.get(url).status_code == 200
        took.append(time.perf_counter() - t)
    print(f"{url:32} {sorted(took)[1] * 1000:7.0f} ms")
    assert sorted(took)[1] < limit


def test_saving_a_long_quotation(w):
    from conftest import item, section
    qid = w.quote()
    t = time.perf_counter()
    w.fill(qid, [section()] + [item(descr=f"Item {i}") for i in range(1000)])
    assert time.perf_counter() - t < 2
