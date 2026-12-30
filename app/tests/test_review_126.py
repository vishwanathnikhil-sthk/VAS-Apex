# ruff: noqa: F811 - s and full are fixtures of other files
"""Documents are read once in a step and kept once for everybody (1.2.6). What a person sees stays the same, and a change by anyone shows at once."""
import gc
import json
import re
import sys
import threading
from contextlib import contextmanager, nullcontext

from test_trade import CUST, call, day, full, job, lines_of, s, sign_in  # noqa: F401 - s and full are fixtures

from apex import practice as pr
from core import storage


def host(x):
    return sys.modules[type(x.trade).__module__]


def window(x, who):
    c = x.app.test_client()
    sign_in(c, who)
    return c


def steps(x):
    """Every step that only reads, with what a screen asks of it."""
    st = x.trade.store()
    so = st.load_docs("orders", None)[0][0]
    ask = {"list_bills": [(k,) for k in ("proforma", "invoice", "ra_bill", "credit_note", "receipt")], "list_vendor_docs": [("vendor_quote",), ("vendor_po",)], "list_master": [("customer",), ("vendor",), ("product",)],
           "order_view": [(so["id"],)], "project_get": [(so["id"],)], "customer_view": [(so["customer"]["name"],)], "search_all": [("Example",), ("VA/",), ("camera",)], "product_search": [("camera",)],
           "document_checks": [("so", so), *((k, d) for k, f, kind in (("inv", "invoices", "invoice"), ("cn", "invoices", "credit_note"), ("po", "purchase", "vendor_po")) for d in st.load_docs(f, None)[0][:40] if d["kind"] == kind)]}
    return [(n, a) for n in sorted(host(x).READS) for a in ask.get(n, [()])]


# ------------------------------------------------------------------ one copy for a step
def test_a_step_that_reads_changes_nothing_and_answers_the_same(full, monkeypatch):
    changed, plain, at = [], storage.read_once, [""]

    @contextmanager
    def watched():
        with plain():
            yield
            for (st, key), (c, docs) in storage._ONCE.kept.items():
                for on_disk, given in zip(c[2], docs, strict=True):
                    was = st._named(key[0], storage._copy(on_disk))
                    if was != given:
                        changed.append((at[0], key[0], [k for k in {**was, **given} if was.get(k) != given.get(k)]))
    for who in ("owner", "accounts", "manager", "sales"):
        c = window(full, who)
        for name, args in steps(full):
            got = []
            for way in (watched, nullcontext):
                at[0] = name
                monkeypatch.setattr(host(full).storage, "read_once", way)
                for a in full.trade.open.values():
                    a.__dict__.pop("_memo", None)                              # nothing kept from the call before
                got.append(re.sub(r"\d\d:\d\d:\d\d", "", json.dumps(call(c, name, *args), sort_keys=True)))
            assert got[0] == got[1], (who, name, args)
            assert who != "owner" or json.loads(got[0])["ok"], (name, args, got[0][:200])
    assert not changed


def test_the_same_list_is_copied_once_in_a_step_and_afresh_after_a_save(s):
    o, st = job(s), s.trade.store()
    a, b = st.load_docs("orders", None)[0][0], st.load_docs("orders", None)[0][0]
    a["subject"] = "changed by the caller"
    assert a is not b and b["subject"] != a["subject"], "outside such a step everyone gets a copy"
    with storage.read_once():
        one = st.load_docs("orders", None)[0]
        assert st.load_docs("orders", None)[0][0] is one[0]
        one.clear()
        assert st.load_docs("orders", None)[0], "the list itself belongs to the caller"
        st.save_doc("orders", {**st.get_doc("orders", o["id"]), "subject": "New words"})
        assert st.load_docs("orders", None)[0][0]["subject"] == "New words"
    assert st.load_docs("orders", None)[0][0]["subject"] == "New words" and storage._ONCE.kept is None


def test_no_step_that_saves_is_among_them(s):
    from api.base import NEED
    reads = host(s).READS
    assert reads <= set(NEED)
    assert not [n for n in reads if re.match(r"save|new|set|delete|issue|cancel|approve|reject|record|amend|import|export|attach|remove|restore|revise|update|add|email", n)]


# ------------------------------------------------------------------ one copy for everybody
def test_the_documents_are_kept_once_for_all_windows_and_go_with_the_last(tmp_path):
    a, b, other = storage.SharedStore(str(tmp_path / "d"), user="A"), storage.SharedStore(str(tmp_path / "d"), user="B"), storage.SharedStore(str(tmp_path / "e"), user="C")
    assert a._dcache is b._dcache and a._dcache is not other._dcache
    a.save_doc("orders", {"doc_no": "1", "items": [{"desc": "x"}]})
    x, y = a.load_docs("orders")[0][0], b.load_docs("orders")[0][0]
    x["items"][0]["desc"] = "changed on a screen"
    assert y["items"][0]["desc"] == "x" == b.load_docs("orders")[0][0]["items"][0]["desc"] == a.load_docs("orders")[0][0]["items"][0]["desc"]
    root = storage.os.path.abspath(a.root)
    del a, b
    gc.collect()
    assert root not in storage._DOCS, "nothing is held for a folder that no window has open"


def look_again(st):
    for k, v in list(st._lcache.items()):
        st._lcache[k] = (None, *v[1:])


def test_each_window_still_notices_a_change_that_another_saw_first(tmp_path):
    a, b = (storage.SharedStore(str(tmp_path / "d"), user=u) for u in "ab")
    d = a.save_doc("orders", {"doc_no": "1", "note": "one"})
    a.load_docs("orders")
    b.load_docs("orders")
    was = b.gen
    a.touch_doc("orders", d["id"], note="two")                                 # no new version, no new time: only the file differs
    a.load_docs("orders")                                                      # this window has read the new file into what both share
    look_again(b)
    b.notice_all()
    assert b.gen > was and b.load_docs("orders")[0][0]["note"] == "two"


def test_the_first_look_under_another_label_is_no_change(tmp_path):
    a, b = (storage.SharedStore(str(tmp_path / "d"), user=u) for u in "ab")
    a.save_doc("orders", {"doc_no": "1"})
    b.notice_all()
    was = b.gen
    b.load_docs("orders", "doc_no", "sales order")
    b.load_docs("orders", None)
    assert b.gen == was, "what was worked out a moment ago is still right"
    a.save_doc("orders", {"doc_no": "2"})
    look_again(b)
    b.load_docs("orders", "doc_no", "yet another label")
    assert b.gen > was and len(b.load_docs("orders", None)[0]) == 2


def test_search_and_the_home_page_are_worked_out_once(full, monkeypatch):
    c, n = window(full, "owner"), []
    load = storage.SharedStore.load_docs
    monkeypatch.setattr(storage.SharedStore, "load_docs", lambda self, *a, **k: n.append(a) or load(self, *a, **k))
    for name, args in (("search_all", ("Example",)), ("desk_home", ())):
        first = call(c, name, *args)
        n.clear()
        assert call(c, name, *args) == first and len(n) <= 2, (name, len(n))


# ------------------------------------------------------------------ several people at once
def test_people_working_at_the_same_time_see_each_others_work(full):
    x, faults, stop = full, [], threading.Event()
    so = next(d for d in x.trade.store().load_docs("orders", None)[0] if d["status"] == "Open")
    wins = {who: window(x, who) for who in ("owner", "admin", "accounts", "manager")}
    names = [("desk_home", ()), ("search_all", ("Example",)), ("list_orders", ()), ("p2p_overview", ()), ("list_master", ("vendor",)), ("list_bills", ("invoice",))]

    def read(who):
        k = 0
        while not stop.is_set():
            name, args = names[k % len(names)]
            r = call(wins[who], name, *args)
            if not r["ok"] and "not permitted" not in r["error"] and "access" not in r["error"]:
                faults.append((who, name, r["error"]))
            k += 1
    crowd = [threading.Thread(target=read, args=(w,)) for w in ("owner", "admin", "accounts")]
    for t in crowd:
        t.start()
    try:
        for i in range(12):
            d = call(wins["manager"], "new_vendor_doc", "vendor_po")
            v = d["data"] if d["ok"] else {}
            v.update(vendor={"name": f"Crowd Vendor {i}", "state_code": "36"}, date=day(-1), sline="it", items=pr.lines_of(so)[:1])
            r = call(wins["manager"], "save_vendor_doc", "vendor_po", v)
            assert r["ok"], r
            for who in ("manager", "owner"):                                   # the one who saved it, at once; another person, when their list is read again
                if who == "owner":
                    for w in x.trade.open.values():
                        look_again(w._store)
                rows = call(wins[who], "list_vendor_docs", "vendor_po")["data"]["rows"]
                assert any(q["vendor"] == f"Crowd Vendor {i}" for q in rows), (who, i)
    finally:
        stop.set()
        for t in crowd:
            t.join(30)
    assert not faults, faults[:3]
