"""Several PCs at once, against the real server (Release Gate 8: E8). All users presses at the same time; nothing is lost, doubled or stuck."""
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

from conftest import PW, ahead
from test_access import fill_world
from waitress.server import create_server

from apex import bill, books, plan


class PC:
    def __init__(self, base, who):
        self.base, self.go = base, urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        self.post("/sign-in", {"username": who, "password": PW}, csrf=False)
        self.csrf = re.search(r'name="csrf" value="([^"]+)"', self.get("/help")[1])[1]

    def get(self, url):
        try:
            with self.go.open(self.base + url, timeout=40) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def post(self, url, data, csrf=True):
        body = urllib.parse.urlencode({**data, **({"csrf": self.csrf} if csrf else {})}, doseq=True).encode()
        try:
            with self.go.open(self.base + url, body, timeout=40) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")


def test_twelve_pcs_at_the_same_moment(w):
    fill_world(w)
    pid = w.works["project"]
    server = create_server(w.app, host="127.0.0.1", port=0, threads=8)
    threading.Thread(target=server.run, daemon=True).start()
    base = f"http://127.0.0.1:{server.effective_port}"
    con = w.con
    try:
        line = plan.order_lines(con, pid)[0]
        drafts = [bill.save_invoice(con, w.u("pm"), pid, {"pos": "36", "supply": "3001"}, [{"order_line_id": line["id"], "qty": "0.5", "hsn": "9954"}]) for _ in range(4)]
        start, seen = threading.Barrier(12), []
        before = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("site_days", "moneys", "snags")}

        def work(n):
            pc = PC(base, ["acc", "owner", "admin", "pm", "site", "sales"][n % 6])
            start.wait()
            out = []
            for k in range(6):
                out.append(pc.get(["/", "/projects/1", "/projects/1/plan?view=gantt", "/orders", "/timeline", "/workspace"][(n + k) % 6])[0])
                if n % 6 < 3:                                                   # all three race to issue the same drafts, and to record the same receipt
                    d = drafts[k % 4]
                    out.append(pc.post(f"/invoices/{d}/issue", {"rev": "1", "to": "Issued"})[0])
                    out.append(pc.post("/payments/new", {"office": "yes", "dated": ahead(0), "account": "2402", "mode": "UPI", "amount": "10", "ref": f"SAME{k}", "note": "Tea", "account_row": "5101", "line": "hq", "spend_project": "", "amount_row": "10"})[0])
                elif n % 6 < 5:
                    out.append(pc.post(f"/projects/{pid}/site/day", {"day": ahead(0), "people": "3", "work": f"PC {n} pass {k}"})[0])
            seen.append(out)
        ts = [threading.Thread(target=work, args=(n,)) for n in range(12)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(120)
        assert len(seen) == 12 and {s for o in seen for s in o} <= {200, 400, 403}, seen
        assert not con.execute("SELECT page, detail FROM errors").fetchall()
        assert con.execute("SELECT COUNT(*) FROM site_days").fetchone()[0] == before["site_days"] + 24
        assert con.execute("SELECT COUNT(*) FROM moneys WHERE ref LIKE 'SAME%'").fetchone()[0] == 6, "the same payment is recorded once"
        nos = [r[0] for r in con.execute("SELECT number FROM invoices WHERE kind = 'Invoice' AND number IS NOT NULL ORDER BY number")]
        assert [int(x.rsplit("/", 1)[1]) for x in nos] == list(range(1, len(nos) + 1))
        issued = con.execute(f"SELECT COUNT(*) FROM invoices WHERE status = 'Issued' AND id IN ({','.join('?' * 4)})", drafts).fetchone()[0]
        assert 1 <= issued <= 4 and all(con.execute("SELECT COUNT(*) FROM entries WHERE kind = 'invoice' AND ref_id = ?", (d,)).fetchone()[0] <= 1 for d in drafts)
        assert all(o["billed"] <= o["qty_d"] for o in plan.order_lines(con, pid))
        assert books.broken_seal(con) is None and con.execute("SELECT SUM(amount) FROM entry_lines").fetchone()[0] == 0
    finally:
        server.close()
