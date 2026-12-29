"""Every step of the modules, asked for by every role with odd, missing and oversized values, on a company with real work in it.
Nothing may crash, and after every change the books and the documents must still agree."""
import copy
import inspect
import logging
import os
import random
import traceback
import uuid

import pytest
from test_trade import sums

from apex import bridge, practice
from apex.practice import Steps
from apex.web import create_app
from trade.host import OFF, Api, base

WHO = ("owner", "admin", "sales", "manager", "site", "accounts")
ODD = ["", " ", None, True, False, 0, -1, 1, 0.1, 1e308, -5, 2.5, "0", "-1", "abc", "1e400", "NaN", "Infinity", "-0", "99999999999999999999", "1,20,000.50", "2026-13-45", "0001-01-01", "9999-12-31", "2026-02-30T00:00",
       "'; DROP TABLE users;--", "<script>x</script>", "x" * 3000, "\x00\x01", "../../etc/passwd", "अपार्टमेंट", "Draft", "Issued", "Paid", "Cancelled", "Booked", "VA", "36", "18", "100", "it", "in", [], {}, [None], [[]], [{}],
       ["a"], {"a": 1}, [1, 2], {"id": None}, "INTRA", "INTER", "pct", "10%", "5 / 0", "\u20b9 5", "०१", "1_000", "+5", "٣"]
SLOW = {"bulk_pdfs", "fy_archive", "export_report", "preview_pdf", "import_hsn_official", "reset_hsn_master"}
KINDS = ["invoice", "ra_bill", "proforma", "credit_note", "receipt", "vendor_po", "vendor_quote", "vendor_bill", "vendor_payment", "order", "quote", "customers", "vendors", "products", "terms", "lead", "dc", "grn", "letter", "x"]
FOLDERS = {"order": "orders", "quote": "quotes", "bill": "invoices"}


def params(name):
    f = getattr(Api, name)
    fn = next((c.cell_contents for c in (f.__closure__ or ()) if callable(c.cell_contents) and getattr(c.cell_contents, "__name__", "") == name), f)
    return list(inspect.signature(fn).parameters.values())[1:]


def names():
    return sorted(n for n in base.NEED if n not in OFF and not n.startswith("_") and callable(getattr(Api, n, None)))


def pools(s):
    st = s.trade.store()
    out = {}
    for what in ("quotes", "orders", "proforma", "invoices", "payments", "purchase", "vendor_quotes", "vendor_bills", "vendor_payments", "vendor_debit_notes", "grns", "dcs", "letters", "leads", "tenders", "bgs", "masters/customers", "masters/vendors", "masters/products"):
        got = st.load_docs(what, None)[0]
        if got:
            out[what] = got
    return out


def spoil(rnd, d, docs):
    """One to three values of a document, at any depth, replaced or removed."""
    d = copy.deepcopy(d)
    for _ in range(rnd.randint(1, 3)):
        x = d
        for _ in range(4):
            keys = list(x) if isinstance(x, dict) else list(range(len(x))) if isinstance(x, list) else []
            if not keys:
                break
            k = rnd.choice(keys)
            if isinstance(x[k], (dict, list)) and x[k] and rnd.random() < .75:
                x = x[k]
                continue
            if rnd.random() < .15:
                del x[k]
            elif rnd.random() < .15 and isinstance(x, list):
                x.append(copy.deepcopy(x[k]))
            else:
                x[k] = copy.deepcopy(rnd.choice(ODD))
            break
    return d


def value(rnd, p, name, docs, ids):
    n = p.name
    if rnd.random() < .2:
        return copy.deepcopy(rnd.choice(ODD))
    if n in ("kind", "bill_kind", "which", "table", "doc_kind"):
        return rnd.choice(KINDS)
    if n.endswith("id") or n.endswith("ids") or n in ("doc", "ref"):
        i = rnd.choice(ids)
        return [i, rnd.choice(ids)] if n.endswith("ids") else i
    if n in ("status", "new_status"):
        return rnd.choice(["Draft", "Issued", "Paid", "Booked", "Cancelled", "Sent", "Won", "Lost", "Confirmed", "Closed", "Disputed", "Accepted", "Delivered", "Received", "Dispatched"])
    whole = [d for v in docs.values() for d in v]
    pick = [d for k, v in docs.items() for d in v if k.rstrip("s")[-5:] in name or name.split("_")[-1][:4] in k] or whole
    if rnd.random() < .8 and n not in ("reason", "note", "text", "q", "date"):
        d = rnd.choice(pick if rnd.random() < .9 else whole)
        return spoil(rnd, d, docs) if rnd.random() < .85 else copy.deepcopy(d)
    return copy.deepcopy(rnd.choice(ODD))


@pytest.mark.parametrize("seed", range(int(os.environ.get("APEX_SEEDS", 1))))
def test_every_step_with_odd_values_as_every_role(tmp_path, monkeypatch, seed):
    seed += int(os.environ.get("APEX_FROM", 0))
    rnd = random.Random(seed)
    ids_ = random.Random(seed + 1)
    monkeypatch.setattr("uuid.uuid4", lambda: uuid.UUID(int=ids_.getrandbits(128), version=4))        # the same seed gives the same run
    practice.build(tmp_path / "data")
    s = Steps(create_app(tmp_path / "data"))
    wrong, now = {}, [None]

    def crashed(e, *_):
        tb = traceback.extract_tb(e.__traceback__)
        if tb:
            wrong.setdefault((type(e).__name__, f"{os.path.basename(tb[-1].filename)}:{tb[-1].lineno}"), (now[0], str(e)[:200], [f"{os.path.basename(f.filename)}:{f.lineno}" for f in tb[-4:]]))
    # every module of the steps has its own name for it
    import sys
    for m in list(sys.modules.values()):
        if getattr(m, "log_error", None) is base.log_error:
            monkeypatch.setattr(m, "log_error", crashed)
    logging.getLogger("apex").disabled = True
    monkeypatch.setattr(logging.Logger, "exception", lambda self, m, *a, **k: crashed(sys.exc_info()[1]))
    todo, done, ok = names(), 0, 0
    docs = pools(s)
    s.app.config["WINDOW"] = 1
    for turn in range(int(os.environ.get("APEX_STEPS", 900))):
        if turn % 60 == 0:
            docs = pools(s)
            ids = [d["id"] for v in docs.values() for d in v if d.get("id")] + ["", "nothing", "0" * 32]
        name = todo[turn % len(todo)] if rnd.random() < .4 else rnd.choice([n for n in todo if n.startswith(("save", "set", "issue", "cancel", "record", "approve", "amend", "delete"))])
        if name in SLOW and rnd.random() < .9:
            continue
        ps = params(name)
        args = [value(rnd, p, name, docs, ids) for p in ps if p.default is inspect.Parameter.empty or rnd.random() < .6]
        now[0] = (who := rnd.choice(WHO), name, repr(args)[:1500])
        try:
            r = s.trade.call("k" + who, s.who(who), "PC-1", name, args)
        except Exception as e:
            crashed(e)
            continue
        if os.environ.get("APEX_TRACE") and r["ok"] and not name.startswith(("get", "list", "new", "export", "open", "preview")):
            print(turn, who, name, repr(args)[:int(os.environ["APEX_TRACE"])], s.con.execute("SELECT COUNT(*) FROM entries").fetchone()[0])
        done += 1
        ok += r["ok"]
        if r["ok"] and name.startswith(("save", "set", "issue", "cancel", "record", "approve", "amend", "delete")):
            try:
                assert not bridge.waiting(s.con), [(x["folder"], x["ext"], x["note"]) for x in bridge.waiting(s.con)] if s.con.execute("SELECT 1 FROM pragma_table_info('mirror') WHERE name = 'note'").fetchone() else [tuple(x) for x in bridge.waiting(s.con)]
                if done % 5 == 0 or os.environ.get("APEX_TRACE"):
                    sums(s)
            except Exception as e:
                crashed(e)
                break
            except AssertionError as e:
                wrong[("books", name)] = (now[0], str(e)[:600], [x.line for x in traceback.extract_tb(e.__traceback__)[-1:]])
                break
    known = {r[0] for r in s.con.execute("SELECT name FROM users")}
    for what, ds in pools(s).items():
        for d in ds:
            for who, by in (("made by", d.get("created_by")), ("approved by", (d.get("approval") or {}).get("by")), *(("status by", h.get("by")) for h in d.get("status_history") or []), *(("log", h.get("by")) for h in d.get("approval_log") or [])):
                if by and by not in known:
                    wrong[("forged", what, who)] = (d.get("doc_no"), str(by)[:60], "")
    if os.environ.get("APEX_SAY"):
        print("asked", done, "accepted", ok)
    s.con.close()
    assert not wrong, "\n" + "\n".join(f"{k}: {v[1]} {v[2]}\n      {v[0]}" for k, v in wrong.items())
