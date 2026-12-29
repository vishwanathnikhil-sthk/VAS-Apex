# ruff: noqa: F811 - s is a fixture of test_trade.py
"""The printed documents, their optional parts, letters, measurement by sales order line and inspection requests (1.2.9)."""
import re

import pytest
from pypdf import PdfReader
from test_subcon import work
from test_trade import VEND, day, full, job, line, lines_of, part, s  # noqa: F401 - s is a fixture

import apex  # noqa: F401 - puts trade/ on the path
from core.storage import StorageError as Refused  # noqa: I001


def words(r):
    return " ".join(" ".join(p.extract_text() for p in PdfReader(r["path"]).pages).split())


def sectioned(s):
    return job(s, [part("Cameras"), line("cam", 10, rate="1000"), part("Fixing"), line("fix", 5, rate="200")])


def challan(s, o, dated=-6):
    dc = s.do("sales", "save_dc", {**s.do("sales", "new_dc", o["id"]), "date": day(dated)})
    return s.do("sales", "set_dc_status", dc["id"], "Issued", {})


# ------------------------------------------------------------------ the documents
def test_a_section_shows_its_total_below_its_last_line(s):
    o = sectioned(s)
    pi = s.do("accounts", "bill_from_order", "proforma", o["id"])
    pi = s.do("accounts", "save_bill", "proforma", pi)
    for r in (s.do("owner", "export_order_pdf", o["id"], False), s.do("accounts", "export_bill_pdf", "proforma", pi["id"], False)):
        t = words(r)
        assert t.index("Total, A. Cameras") > t.index("10,000.00"), t
        assert t.index("Total, A. Cameras") < t.index("B Fixing") < t.index("Total, B. Fixing") < t.index("Taxable value")


def test_the_total_of_a_section_in_an_ra_bill_is_before_this_bill_and_to_date(s):
    o = sectioned(s)
    a, b = (x["line_id"] for x in lines_of(o))
    s.issue(s.bill("ra_bill", o, {a: 2}, day(-9)))
    ra = s.issue(s.bill("ra_bill", o, {a: 3, b: 1}, day(-5)))
    t = words(s.do("accounts", "export_bill_pdf", "ra_bill", ra["id"], False))
    assert re.search(r"Total, A\. Cameras 2,000\.00 3,000\.00 5,000\.00", t), t
    assert "Value of this bill (A - B) 3,200.00" in t


def test_the_advance_box_is_off_until_it_is_switched_on_and_agrees_with_the_terms(s):
    o = sectioned(s)
    pi = s.do("accounts", "save_bill", "proforma", {**s.do("accounts", "bill_from_order", "proforma", o["id"]), "adv_mode": "pct", "adv_value": "40"})
    t = words(s.do("accounts", "export_bill_pdf", "proforma", pi["id"], False))
    assert "Please pay the advance" not in t and "advance" not in t.split("Payment.")[-1].split("A GST tax invoice")[0]
    s.do("accounts", "set_print_parts", "proforma", pi["id"], {"advance_box": True, "made_up": True})
    t = words(s.do("accounts", "export_bill_pdf", "proforma", pi["id"], False))
    due = f"{float(pi['totals']['grand_total']) * .4:,.2f}"
    assert t.count(due) == 2 and "Please pay the advance, 40%" in t and "40% advance" in t
    saved = s.trade.store().get_doc("proforma", pi["id"])
    assert saved["parts"] == {"advance_box": True} and saved["version"] == pi["version"] and saved["totals"] == pi["totals"]


def test_a_document_follows_the_standard_until_it_has_its_own_choice(s):
    o = sectioned(s)
    app = s.do("owner", "init")["app"]
    bank = {"name": "Example Bank", "branch": "Main", "account": "111222333", "ifsc": "EXMP0000001"}
    ents = s.trade.store().read_setting("entities", None)
    ents[0]["bank"] = bank
    s.do("owner", "save_entities", ents)
    pdf = lambda: words(s.do("owner", "export_order_pdf", o["id"], False))        # noqa: E731
    assert "111222333" in pdf()
    s.do("owner", "save_app_settings", {**app, "print_parts": {"sales_order": {"bank": False, "nothing": True}, "none": {"x": True}}})
    assert "111222333" not in pdf()
    assert s.do("owner", "init")["app"]["print_parts"] == {"sales_order": {"bank": False}}
    s.do("owner", "set_print_parts", "sales_order", o["id"], {"bank": True})
    assert "111222333" in pdf()
    inv = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-1)))
    assert "111222333" in words(s.do("accounts", "export_bill_pdf", "invoice", inv["id"], False)), "each document has its own switch"


def test_print_options_of_the_wrong_kind_are_refused(s):
    o = sectioned(s)
    for who, kind in (("owner", "proforma"), ("owner", "nothing"), ("owner", "work_order")):
        with pytest.raises(Refused):
            s.do(who, "set_print_parts", kind, o["id"], {"bank": False})


def test_print_options_need_the_right_to_change_the_document(full):
    from test_trade import call, sign_in
    c, k = full.app.test_client(), full.app.test_client()
    sign_in(c, "site")
    sign_in(k, "sales")
    o = full.trade.store().load_docs("orders", None)[0][0]
    assert not call(c, "set_print_parts", "sales_order", o["id"], {"bank": False})["ok"] and not call(c, "print_parts", "sales_order", o["id"])["ok"]
    assert call(k, "set_print_parts", "sales_order", o["id"], {"bank": True})["data"]["parts"] == {"bank": True}
    assert not call(k, "list_mirs", 1)["ok"] and call(k, "list_mirs")["ok"] and not call(c, "list_mirs")["ok"]


def test_make_and_model_in_one_column_or_two(s):
    from core import paperparts, pdfgen
    doc = {"kind": "sales_order", "items": [{"type": "item", "desc": "Camera", "make": "Honeywell", "model": "HC30", "qty": "1", "rate": "5"}]}
    seen = lambda d: [c for c in pdfgen.visible_columns({**d, "_parts": paperparts.resolve(d)}) if c in ("make", "model", "mm")]      # noqa: E731
    assert seen(doc) == ["mm"]
    assert seen({**doc, "parts": {"mm_two": True}}) == ["make", "model"]
    assert seen({**doc, "kind": "vendor_po"}) == ["make", "model"]
    doc["items"][0].update(make="", model="")
    assert seen(doc) == [] and seen({**doc, "kind": "vendor_po"}) == []


def test_long_documents_print_every_line(s):
    items = [x for n in range(6) for x in (part(f"Area {n}"), *[{**line("cam", 3, rate="1000"), "desc": f"Item {n}-{k}\n" + "specification of the item in detail " * (k * 6)} for k in range(9)])]
    o = job(s, items)
    r = s.do("owner", "export_order_pdf", o["id"], False)
    t = words(r)
    assert all(f"Item {n}-{k}" in t for n in range(6) for k in range(9)) and len(PdfReader(r["path"]).pages) > 3
    for p in PdfReader(r["path"]).pages[1:]:
        first = " ".join(p.extract_text().split())
        assert not re.match(r".{0,400}?Amount \(₹\) Total, ", first), "a section total never starts a page by itself"


# ------------------------------------------------------------------ letters
def test_a_letter_states_its_own_terms_and_names_the_company_in_full():
    from core import letters
    for t in letters.TYPES:
        for text in (t["subject"], t["body"]):
            assert "VijethaArc Synergies" not in text, t["key"]
            assert not re.search(r"as given in the|given in the invoice|as per the terms of the", text), t["key"]
        every = letters.with_parts(t["body"], {k: True for k, _, _ in t.get("parts") or []})
        none = letters.with_parts(t["body"], {k: False for k, _, _ in t.get("parts") or []})
        assert not re.search(r"\{[?/]", every + none), t["key"]
        assert len(none) < len(every) or t["key"] == "balance_confirmation" or not t.get("parts"), t["key"]      # its slip is printed below the signature
        assert none.strip(), t["key"]


def letter(s, key, parts=None, **more):
    d = s.do("owner", "new_letter", key, "", "", parts)
    d.update(more)
    return s.do("owner", "save_letter", d)


def test_the_two_letterheads_and_what_can_be_switched_off(s):
    d = letter(s, "general", subject="Test", body="<p>Text of the letter.</p>", signatory={"name": "Test Person", "designation": "Director"}, reference="our order")
    pdf = lambda: words(s.do("owner", "export_letter_pdf", d["id"], False))        # noqa: E731
    one = pdf()
    for w in ("CIN U62099TS2026PTC218167", "GSTIN 36AAMCV3708M1ZS", "Registered office", "Dear Sir / Madam,", "Yours faithfully,", "Reference: our order", "DRAFT"):
        assert w in one, w
    s.do("owner", "set_print_parts", "letter", d["id"], {"format_2": True, "ids": False, "greeting": False, "reference": False, "receipt": True, "seal": True})
    two = pdf()
    for w in ("GSTIN", "Dear Sir", "Yours faithfully", "Reference: our order"):
        assert w not in two, w
    for w in ("CIN U62099TS2026PTC218167", "Registered office", "Received by", "Company seal"):
        assert w in two, w


def test_an_emptied_greeting_stays_empty(s):
    d = letter(s, "general", salutation="", closing="")
    assert (d["salutation"], d["closing"]) == ("", "")


def test_the_parts_of_a_new_letter(s):
    ents = s.trade.store().read_setting("entities", None)
    ents[0]["bank"] = {"name": "Example Bank", "branch": "Main", "account": "111222333", "ifsc": "EXMP0000001"}
    s.do("owner", "save_entities", ents)
    d = s.do("owner", "new_letter", "payment_request")
    assert "111222333" in d["body"] and "EXMP0000001" in d["body"]
    assert "111222333" not in s.do("owner", "new_letter", "payment_request", "", "", {"bank": False})["body"]
    app = s.do("owner", "init")["app"]
    s.do("owner", "save_app_settings", {**app, "print_parts": {"letter_payment_request": {"bank": False}}})
    assert "111222333" not in s.do("owner", "new_letter", "payment_request")["body"]
    d = letter(s, "balance_confirmation")
    assert "Confirmed by" in words(s.do("owner", "export_letter_pdf", d["id"], False))


def test_a_signature_is_never_alone_on_a_page(s):
    for n in range(17, 27):
        d = letter(s, "general", subject="Test", body="".join(f"<p>Paragraph {k} of the letter, on one line.</p>" for k in range(n)), signatory={"name": "Test Person", "designation": "Director"})
        pages = [p.extract_text() for p in PdfReader(s.do("owner", "export_letter_pdf", d["id"], False)["path"]).pages]
        assert "Paragraph" in next(p for p in pages if "Test Person" in p), n


# ------------------------------------------------------------------ work measurement by sales order line
def test_measurement_shows_the_line_of_the_sales_order(s):
    o = job(s, [part("Work"), line("cam", 4, rate="900"), line("fix", 100, rate="200")])
    fix = lines_of(o)[1]
    wo = work(s, order=o)
    it = {**line("fix", 60, rate="100"), "for_line": fix["line_id"], "desc": "Fixing, first area"}
    two = {**line("fix", 60, rate="20"), "for_line": fix["line_id"], "desc": "Finishing, first area"}
    d = s.do("manager", "new_work_order", o["id"])
    d.update(vendor=wo["vendor"], date=day(-15), delivery_date=day(20), retention_pct="5", items=[part("Work"), it, two])
    d = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", d))
    s.do("manager", "set_vendor_status", "vendor_po", d["id"], "Issued", {})

    def measure(qty, when):
        g = s.do("manager", "new_grn", d["id"])
        for x in g["items"]:
            x["qty"], x["location"] = str(qty), "Grid A"
        g.update(date=day(when), vendor_dc_no="MB")
        g = s.do("manager", "save_grn", g)
        return s.do("manager", "record_grn", g["id"])
    a, b = measure(20, -9), measure(15, -5)
    assert a["doc_no"].startswith("VA/WM/") and [x["so_before"] for x in a["items"]] == ["0", "0"]
    assert [(x["so_sno"], x["so_ordered"], x["so_before"]) for x in b["items"]] == [("2", "100", "20")] * 2, "two lines of one work order for the same line are the same work"
    assert all(not x["so_line"] for x in b["items"]), "it is never counted as material received"
    t = words(s.do("manager", "export_grn_pdf", b["id"], False))
    for w in ("SO line", "Item, as in the sales order", "Grid A", "Work order", "To date", "Balance", "35%", "PO/1"):
        assert w in t or w.lower() in t.lower(), w


def test_older_measurements_count_as_measured_before(s):
    o = job(s, [part("Work"), line("fix", 100, rate="200")])
    wo = work(s, order=o)
    g = s.got(wo, 4, day(-9), "MB-1")
    store = s.trade.store()
    ln = lines_of(o)[0]["line_id"]
    store.touch_doc("purchase", wo["id"], items=[{**x, "for_line": ln} if x.get("type") != "section" else x for x in wo["items"]])
    old = store.get_doc("grns", g["id"])
    store.touch_doc("grns", g["id"], items=[{k: v for k, v in x.items() if k not in ("for_line", "so_sno", "so_ordered", "so_before", "so_desc")} for x in old["items"]], doc_no="VA/GRN/26-27/009")
    n = s.do("manager", "new_grn", wo["id"])
    assert [(x["so_ordered"], x["so_before"]) for x in n["items"]] == [("100", "4")]
    assert "Measured" in words(s.do("manager", "export_grn_pdf", g["id"], False)), "an older one still prints"


def test_a_goods_received_note_keeps_its_number_and_has_no_line_of_work(s):
    po = s.vendor_po(VEND, job(s), [line("cam", 10, rate="500")], day(-15), day(-5))
    g = s.got(po, 4, day(-8), "DC-1")
    assert g["doc_no"].startswith("VA/GRN/") and not any("for_line" in x for x in g["items"])


# ------------------------------------------------------------------ material inspection request
def test_the_life_of_an_inspection_request(s):
    o = job(s)
    dc = s.do("sales", "save_dc", {**s.do("sales", "new_dc", o["id"]), "date": day(-6)})
    with pytest.raises(Refused, match="issue it first"):
        s.do("sales", "new_mir", dc["id"])
    dc = s.do("sales", "set_dc_status", dc["id"], "Issued", {})
    assert [x["id"] for x in s.do("sales", "challans_to_inspect")] == [dc["id"]]
    m = s.do("sales", "save_mir", {**s.do("sales", "new_mir", dc["id"]), "date": day(-5), "result": "Accepted", "status": "Inspected"})
    assert m["doc_no"].startswith("VA/MIR/") and m["status"] == "Draft" and not m.get("result") and m["so_no"] == o["doc_no"]
    with pytest.raises(Refused, match="date of inspection"):
        s.do("sales", "set_mir_status", m["id"], "Issued", None)
    m = s.do("sales", "save_mir", {**m, "inspect_on": day(-4)})
    m = s.do("sales", "set_mir_status", m["id"], "Issued", None)
    with pytest.raises(Refused, match="cannot be changed"):
        s.do("sales", "save_mir", m)
    second = s.do("sales", "save_mir", {**s.do("sales", "new_mir", dc["id"]), "date": day(-5), "inspect_on": day(-4)})
    with pytest.raises(Refused, match="more than what challan"):
        s.do("sales", "set_mir_status", second["id"], "Issued", None)
    n = len(m["items"])
    say = lambda each, all_, **k: s.do("sales", "set_mir_status", m["id"], "Inspected", {"results": [{"result": each}] * n, "result": all_, "inspected_by": "Client engineer", "inspected_on": day(-4), **k})      # noqa: E731
    for bad in (("", "Accepted"), ("Rejected", "Accepted"), ("Accepted", "Rejected"), ("Accepted", "")):
        with pytest.raises(Refused):
            say(*bad)
    with pytest.raises(Refused, match="who inspected"):
        say("Accepted", "Accepted", inspected_by=" ")
    done = say("Rejected", "Rejected", result_note="Damaged in transit")
    assert done["status"] == "Inspected"
    t = words(s.do("sales", "export_mir_pdf", m["id"], False))
    for w in ("Material inspection request", o["doc_no"], dc["doc_no"], "Damaged in transit", "Client engineer", "Part B. Result of the inspection"):
        assert w in t, w
    assert s.do("sales", "challans_to_inspect")[0]["id"] == dc["id"], "rejected material is offered again"
    assert s.do("sales", "set_mir_status", second["id"], "Issued", None)["status"] == "Issued"
    with pytest.raises(Refused):
        s.do("sales", "delete_mir", second["id"])


def test_an_inspection_request_changes_nothing_on_the_order_or_in_the_accounts(s):
    from test_trade import sums
    o = job(s)
    dc = challan(s, o)
    was, view = sums(s), s.do("owner", "order_progress", o["id"])["stages"]
    m = s.do("sales", "save_mir", {**s.do("sales", "new_mir", dc["id"]), "date": day(-5), "inspect_on": day(-4)})
    s.do("sales", "set_mir_status", m["id"], "Issued", None)
    assert sums(s) == was and s.do("owner", "order_progress", o["id"])["stages"] == view


def test_a_long_first_item_and_long_words_still_print(s):
    """found by random documents: a section kept its heading with a long first item, a block taller than the page"""
    long = "Panel\n" + "\n".join(f"clause {n} of the specification" for n in range(140))
    items = [part("Work"), {**line("cam", 1, rate="1000"), "desc": long, "make": "M" * 120}, line("cam", 2, rate="1000"), part("Second " * 60), {**line("cam", 3, rate="10"), "unit": "running metre of the length measured at site"}]
    o = job(s, items)
    t = words(s.do("owner", "export_order_pdf", o["id"], False))
    assert "clause 139 of the specification" in t and "Total, A. Work 3,000.00" in t
