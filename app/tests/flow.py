"""Short ways through the pages of 2.0.0, used by several tests: what a person types and presses, as one call each."""
import contextlib
import html
import re

from conftest import PW, ahead

from apex import access, db


class Flow:
    def __init__(self, s):
        self.s, self.app, self.path = s, s.app, s.app.config["DB"]
        with contextlib.closing(db.connect(self.path)) as c:
            if not c.execute("SELECT 1 FROM users WHERE username = 'designer'").fetchone():
                with db.tx(c):
                    for u, r in (("designer", "Design Engineer"), ("designer2", "Design Engineer"), ("admin2", "Admin")):
                        access.add_user(c, None, u, u.title() + " Person", r, PW, must_change=False)
        self.open = {}

    def client(self, who):
        if who not in self.open:
            from apex.practice import WORDS
            c = self.app.test_client()
            for pw in (PW, WORDS):
                if c.post("/sign-in", data={"username": who, "password": pw}).status_code == 302:
                    break
            else:
                raise AssertionError(who)
            c.token = re.search(r'name="csrf" value="([^"]+)"', c.get("/help").text)[1]
            self.open[who] = c
        return self.open[who]

    def get(self, who, url, code=200):
        r = self.client(who).get(url)
        assert r.status_code == code, (url, r.status_code, self.sql("SELECT detail FROM errors ORDER BY id DESC LIMIT 1") if r.status_code == 500 else r.text[-1500:])
        return html.unescape(r.text)

    def post(self, who, url, ok=True, **f):
        """ok: True when it must work, words when it must be refused with them. Returns where it leads."""
        c = self.client(who)
        r = c.post(url, data={"csrf": c.token, **{k.replace("__", "-"): v for k, v in f.items()}}, content_type="multipart/form-data" if any(isinstance(v, tuple) for v in f.values()) else None)
        with c.session_transaction() as sess:
            said = sess.pop("_flashes", [])
        words = " ".join(w for _, w in said) + (html.unescape(re.sub(r"<[^>]+>", " ", " ".join(re.findall(r'role="alert">(.*?)</div>', r.text, re.S)))) if r.status_code != 302 else "")
        bad = r.status_code not in (302, 303) or any(k == "bad" for k, _ in said)
        if ok is True:
            assert not bad, (url, r.status_code, words, self.sql("SELECT detail FROM errors ORDER BY id DESC LIMIT 1") if r.status_code >= 500 else "")
        else:
            assert bad and ok in words, (url, r.status_code, words)
        return r.location or ""

    def sql(self, q, *a):
        with contextlib.closing(db.connect(self.path)) as c:
            return [tuple(r) for r in c.execute(q, a)]

    def one(self, table, rid):
        with contextlib.closing(db.connect(self.path)) as c:
            return dict(c.execute(f"SELECT * FROM {table} WHERE id = ?", (rid,)).fetchone())      # noqa: S608

    def last(self, table):
        return self.sql(f"SELECT MAX(id) FROM {table}")[0][0]      # noqa: S608

    def uid(self, who):
        return self.sql("SELECT id FROM users WHERE username = ?", who)[0][0]

    def rev(self, table, rid):
        return self.one(table, rid)["rev"]

    def store(self):
        return self.app.config["TRADE"].store()

    # ---------------- the steps before the order
    def opp(self, who="sales", **f):
        v = {"title": "Clinic fit-out", "customer": "Lotus Clinics", "line": "in", "value": "3000000", "chance": "50", "month": ahead(40)[:7], "owner_id": self.uid(who), "next_on": ahead(3), "next_what": "Visit the site", "state_code": "36", "sector": "Healthcare", "source": "Referral", **f}
        return int(self.post(who, "/opportunities/new", **v).rsplit("/", 1)[1])

    BOQ = [("CCTV", "it", "IP dome camera, 4 MP", "Hikvision", "40", "nos."), ("CCTV", "it", "CAT6 cable", "D-Link", "600", "metre"), ("False Ceiling", "in", "Mineral fibre ceiling", "Armstrong", "200", "sq m")]

    def boq(self, opp, rows=None, freeze=True):
        b = int(self.post("designer", f"/opportunities/{opp}/boq", title="Clinic BOQ").rsplit("/", 1)[1])
        rows = rows or self.BOQ
        self.post("designer", f"/boqs/{b}", rev=self.rev("boqs", b), title="Clinic BOQ", uid=[""] * len(rows), package=[r[0] for r in rows], line=[r[1] for r in rows], section=[""] * len(rows), descr=[r[2] for r in rows], make=[r[3] for r in rows], model=[""] * len(rows), alternatives=[""] * len(rows),
                  hsn=["8525"] * len(rows), unit=[r[5] for r in rows], qty=[r[4] for r in rows], gst_pct=["18"] * len(rows))
        if freeze:
            self.post("designer", f"/boqs/{b}/move", rev=self.rev("boqs", b), to="For Review")
            self.post("manager", f"/boqs/{b}/move", rev=self.rev("boqs", b), to="Frozen")
        return b

    def rfq(self, boq=None, vendors=("Alpha Traders", "Beta Systems", "Gamma Supplies"), who="sales", lines=None, **f):
        key = {"boq": boq} if boq else {}
        ids = lines or [str(r[0]) for r in self.sql("SELECT id FROM boq_lines WHERE boq_id = ? ORDER BY pos", boq or 0)]
        r = int(self.post(who, "/rfqs/new", **{**key, **f}, title="Cameras and cable", reply_by=ahead(5), pick=ids, more="\n".join(vendors)).rsplit("/", 1)[1])
        for (v,) in self.sql("SELECT id FROM rfq_vendors WHERE rfq_id = ? ORDER BY id", r):
            self.post(who, f"/rfq-vendors/{v}/move", to="Sent")
        return r

    def offer(self, rfq, vendor, rates, who="sales", ok=True, valid=None, **f):
        v = self.sql("SELECT id FROM rfq_vendors WHERE rfq_id = ? AND vendor = ?", rfq, vendor)[0][0]
        ids = [r[0] for r in self.sql("SELECT id FROM rfq_lines WHERE rfq_id = ? ORDER BY pos", rfq)]
        self.post(who, f"/rfq-vendors/{v}/offer", ok, dated=ahead(0), valid_until=valid or ahead(30), terms="30 days", delivery="2 weeks", **{f"r{i}": str(x) for i, x in zip(ids, rates, strict=False)}, **f)
        return v

    def lock(self, rfq, picks, who="sales", ok=True, **f):
        """picks: {line position: vendor or (vendor, quantity)}"""
        ids = [r[0] for r in self.sql("SELECT id FROM rfq_lines WHERE rfq_id = ? ORDER BY pos", rfq)]
        v = {r[1]: r[0] for r in self.sql("SELECT id, vendor FROM rfq_vendors WHERE rfq_id = ?", rfq)}
        for n, x in picks.items():
            name, q = x if isinstance(x, tuple) else (x, "")
            f |= {f"v{ids[n]}": str(v[name]), f"q{ids[n]}": str(q)}
        self.post(who, f"/rfqs/{rfq}/lock", ok, **f)

    def prices(self, boq, who="sales", **every):
        ids = [r[0] for r in self.sql("SELECT id FROM boq_lines WHERE boq_id = ? ORDER BY pos", boq)]
        cols = {k: [str(v)] * len(ids) if not isinstance(v, list) else [str(x) for x in v] for k, v in {"budget": "", "budget_note": "", "added": "", "margin": "", "rate": "", **every}.items()}
        self.post(who, f"/pricing/{boq}", rev=self.rev("boqs", boq), id=ids, **cols)

    def quoted(self, margin=25):
        """One job up to its quotation. Returns (opportunity, BOQ, RFQ, quotation)"""
        o = self.opp()
        b = self.boq(o)
        r = self.rfq(b)
        self.offer(r, "Alpha Traders", [4000, 42, 500])
        self.offer(r, "Beta Systems", [3800, 45])
        self.offer(r, "Beta Systems", [3600, 44])
        self.lock(r, {0: "Beta Systems", 1: "Alpha Traders", 2: "Alpha Traders"})
        self.prices(b, margin=margin)
        self.post("sales", f"/pricing/{b}/move", to="ask")
        self.post("owner", f"/pricing/{b}/move", to="Approved")
        q = self.post("sales", f"/pricing/{b}/move", to="quote").rsplit(":", 1)[1]
        return o, b, r, q
