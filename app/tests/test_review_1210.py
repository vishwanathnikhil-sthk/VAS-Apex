# ruff: noqa: F811 - s and full are fixtures of test_trade.py
"""The faults found in 1.2.9 by two reviews (docs/REVIEW-1.2.10.md). Those of 1.2.8 that had come back are in test_review_128.py."""
import re

import pytest
from test_print_129 import challan, letter, words
from test_subcon import SUBCON
from test_trade import call, day, full, job, line, lines_of, part, s, sign_in  # noqa: F401 - fixtures

import apex  # noqa: F401 - puts trade/ on the path
from core import billpdf, inspection, letters, logipdf, orderpdf, paper, pdfgen  # noqa: I001
from core.defaults import ENTITIES
from core.storage import StorageError as Refused

LONG = "Design, supply, installation, testing and commissioning of integrated security, networking, interiors and rooftop solar works for the new Kakatiya block, phase II"


def request(s, dc, qty=None, issue=True, **more):
    """an inspection request for a challan, issued unless said otherwise"""
    m = {**s.do("sales", "new_mir", dc["id"]), "date": day(-5), "inspect_on": day(-4), **more}
    if qty is not None:
        m["items"] = [{**i, "qty": str(qty)} for i in m["items"]]
    m = s.do("sales", "save_mir", m)
    return s.do("sales", "set_mir_status", m["id"], "Issued", None) if issue else m


def result(s, m, each, overall=None):
    return s.do("sales", "set_mir_status", m["id"], "Inspected", {"results": [{"result": each}] * len(m["items"]), "result": overall or each, "inspected_by": "Client engineer", "inspected_on": day(-4)})


def pending(s):
    return [x["id"] for x in s.do("sales", "challans_to_inspect")]


def one_line(path, *amounts):
    t = " ".join(p.extract_text() for p in paper_pages(path)).replace("\xa0", " ")
    for a in amounts:
        assert a.replace("\xa0", " ") in t, (a, t[-1500:])


def paper_pages(path):
    from pypdf import PdfReader
    return PdfReader(path).pages


# ------------------------------------------------------------------ R-02: characters the heading font does not have
def test_r02_headings_take_a_missing_character_from_a_font_that_has_it():
    for text in ("Release of ₹ 5,00,000", "Āryabhaṭa Labs", '6′ 4″ door', "Ω"):
        out, now = [], pdfgen.FONT_HEAD
        for tag, name, rest in re.findall(r'(<font name="([^"]+)">|</font>)?([^<]*)', pdfgen.esc(text, True, pdfgen.FONT_HEAD)):
            now = name if name else pdfgen.FONT_HEAD if tag else now
            out += [(ch, now) for ch in rest]
        assert "".join(ch for ch, _ in out) == text
        assert not [x for x in out if ord(x[0]) not in pdfgen._cmap(x[1])], text
    assert pdfgen.esc("Plain & simple", True, pdfgen.FONT_HEAD) == "Plain &amp; simple"
    p = paper.Paper({"kind": "letter"}, {}).P("₹ 5", font=pdfgen.FONT_HEAD)
    assert p.frags[0].fontName != pdfgen.FONT_HEAD


# ------------------------------------------------------------------ R-03 and R-14: what the law asks for is on the paper
def test_r03_a_challan_names_the_consignee_the_state_and_the_place_of_supply(s):
    o = job(s, address="Road 9, Bengaluru", state_code="29", gstin="")
    d = s.do("sales", "save_dc", {**s.do("sales", "new_dc", o["id"]), "date": day(-6), "ship_to": "Another site, Pune"})
    t = words(s.do("sales", "export_dc_pdf", d["id"], False))
    for w in ("State: Karnataka (29)", "Place of supply: Karnataka (29)", "Another site, Pune", "Address of the customer: Road 9, Bengaluru", d["doc_no"], o["customer"]["name"], "HSN / SAC", "Qty"):
        assert w in t, (w, t)
    same = s.do("sales", "save_dc", {**d, "ship_to": "Road 9, Bengaluru"}, d["version"])
    assert "Address of the customer" not in words(s.do("sales", "export_dc_pdf", same["id"], False)), "the same address is not printed twice"


def test_r14_a_tax_invoice_has_the_particulars_of_rule_46(s):
    o = job(s)
    b = s.issue(s.bill("invoice", o, {lines_of(o)[0]["line_id"]: 1}, day(-3)))
    ent, cu, t = s.trade.store().read_setting("entities", None)[0], o["customer"], words(s.do("accounts", "export_bill_pdf", "invoice", b["id"], False))
    for w in (ent["legal_name"], ent["gstin"], "Tax invoice", b["doc_no"], cu["name"], "Place of supply", "HSN / SAC", "Taxable value", "Reverse charge", "Authorised signatory", "Ship to"):
        assert w in t, w


# ------------------------------------------------------------------ R-04: a line of the sales order that is split by place
def measured(s, items, *sheets):
    o = job(s, [part("W"), line("fix", 250, rate="200")])
    at = lines_of(o)[0]["line_id"]
    d = s.do("manager", "new_work_order", o["id"])
    d.update(vendor=dict(SUBCON), date=day(-15), delivery_date=day(20), items=[part("W"), *({**line("fix", q, rate="100"), "for_line": at, "desc": n} for n, q in items)])
    d = s.agree("vendor_po", s.do("manager", "save_vendor_doc", "vendor_po", d))
    s.do("manager", "set_vendor_status", "vendor_po", d["id"], "Issued", {})
    for k, qs in enumerate(sheets):
        g = s.do("manager", "new_grn", d["id"])
        for x, q in zip(g["items"], qs, strict=True):
            x["qty"] = str(q)
        g.update(date=day(k - 9), vendor_dc_no="MB")
        g = s.do("manager", "record_grn", s.do("manager", "save_grn", g)["id"])
    return g


def test_r04_two_places_add_up(s):
    g = measured(s, [("Floor 1", 100), ("Floor 2", 150)], (90, 100), (10, 40))
    assert [x["so_before"] for x in g["items"]] == ["190", "190"]
    t = words(s.do("manager", "export_grn_pdf", g["id"], False))
    assert "240" in t and "96%" in t, "the last line of the sheet shows what is done in all"


def test_r04_two_steps_of_the_same_work_do_not(s):
    g = measured(s, [("Fixing", 200), ("Finishing", 200)], (90, 60), (10, 40))
    assert [x["so_before"] for x in g["items"]] == ["90", "90"] and not any("so_here" in x for x in g["items"])


# ------------------------------------------------------------------ R-05, R-06, R-12, M-01, M-02: inspection requests
def test_r05_a_challan_stays_while_its_material_is_on_a_request(s):
    dc = challan(s, job(s))
    m = request(s, dc)
    with pytest.raises(Refused, match=m["doc_no"]):
        s.do("owner", "set_dc_status", dc["id"], "Cancelled", {"reason": "wrong"})
    result(s, m, "Rejected")
    assert s.do("owner", "set_dc_status", dc["id"], "Cancelled", {"reason": "goods sent back"})["status"] == "Cancelled", "rejected material may go back"
    with pytest.raises(Refused, match="is cancelled"):
        result(s, m, "Accepted")


def test_r06_a_challan_is_pending_while_a_quantity_is_not_covered(s):
    dc = challan(s, job(s))
    assert pending(s) == [dc["id"]]
    draft = request(s, dc, 1, issue=False)
    assert pending(s) == [], "a first draft is on its way"
    s.do("sales", "set_mir_status", draft["id"], "Issued", None)
    assert pending(s) == [dc["id"]], "a part only"
    result(s, draft, "Accepted")
    assert not s.do("sales", "challans_to_inspect")[0]["again"]
    rest = {**s.do("sales", "new_mir", dc["id"]), "date": day(-5), "inspect_on": day(-4)}
    rest["items"] = [{**i, "qty": str(float(i["qty"]) - 1)} for i in rest["items"]]
    rest = s.do("sales", "save_mir", rest)
    result(s, s.do("sales", "set_mir_status", rest["id"], "Issued", None), "Accepted")
    assert pending(s) == []


def test_r06_rejected_material_leaves_the_list_once_it_is_accepted(s):
    dc = challan(s, job(s))
    result(s, request(s, dc), "Rejected")
    assert s.do("sales", "challans_to_inspect")[0]["again"]
    result(s, request(s, dc), "Accepted")
    assert pending(s) == []


def test_r12_a_request_is_not_dated_before_its_challan(s):
    with pytest.raises(Refused, match="before the date of challan"):
        request(s, challan(s, job(s)), date=day(-7))


def test_m01_a_corrected_result_cannot_accept_the_same_material_twice(s):
    dc = challan(s, job(s))
    first = request(s, dc)
    result(s, first, "Rejected")
    second = request(s, dc)
    for r in ("Accepted", "Accepted with comments"):
        with pytest.raises(Refused, match="another request covers the same material"):
            result(s, first, r)
    assert s.do("sales", "get_mir", first["id"])["result"] == "Rejected"
    s.do("owner", "set_mir_status", second["id"], "Cancelled", {"reason": "raised by mistake"})
    assert result(s, first, "Accepted")["result"] == "Accepted"


def test_m02_all_rejected_is_not_accepted_with_comments():
    def missing(*each):
        m = {"items": [{"qty": "1"} for _ in each]}
        return inspection.apply_result(m, {"results": [{"result": r} for r in each], "result": "Accepted with comments", "inspected_by": "X"})
    assert missing("Rejected", "Rejected") and not missing("Rejected", "Accepted") and not missing("Accepted")


# ------------------------------------------------------------------ M-03: a page that was open before the print options changed
def test_m03_an_open_page_does_not_bring_back_old_print_options(s):
    dc = challan(s, job(s))
    m = request(s, dc, issue=False)
    s.do("sales", "set_print_parts", "mir", m["id"], {"documents": False})
    kept = s.do("sales", "save_mir", {**m, "notes": "typed on the open page"}, m["version"])
    assert kept["parts"] == {"documents": False} and kept["notes"] == "typed on the open page"
    kept = s.do("sales", "save_mir", {**kept, "parts": {"documents": True, "mm_two": True}}, kept["version"])
    assert kept["parts"] == {"documents": False}
    o = job(s)
    q = {k: v for k, v in o.items() if k != "id"} | {"parts": {"summary": False}}
    assert s.trade.store().save_doc("orders", q)["parts"] == {"summary": False}, "a new document brings its own"


# ------------------------------------------------------------------ R-07: an amount stays on one line
COMPANY = {**ENTITIES[0], "legal_name": "Example Private Limited"}
CUSTOMER = {"name": "Example Customer", "address": "Road 9", "gstin": "", "state_code": "36"}


def goods(n, rate, **more):
    out = []
    for k in range(n):
        out += [{"type": "section", "desc": f"Area {k}", "sline": ("in", "it", "re", "co")[k % 4]}, {"type": "item", "line_id": f"L{k}", "desc": "Work", "unit": "Nos", "hsn": "9954", "qty": "1", "rate": rate, "gst_pct": "18", **more}]
    return out


def test_r07_amounts_stay_on_one_line(tmp_path):
    out = str(tmp_path / "x.pdf")
    doc = {"date": "2026-12-28", "customer": CUSTOMER, "kind": "invoice", "status": "Issued", "doc_no": "VA/1", "tax_mode": "INTRA"}
    for net in ("26850000", "1234567890.55"):
        billpdf.tax_invoice({**doc, "items": goods(1, net)}, COMPANY, out, payment={"grand": net, "adjust": [("Less: advance", 1)], "net": net})
        one_line(out, pdfgen.money(net))
    ra = {**doc, "kind": "ra_bill", "bill_seq": 2, "abstract": {"net_payable": "1234567890.55"}, "items": goods(4, "9900000.55", boq_qty="10", prev_qty="3")}
    billpdf.ra_bill(ra, COMPANY, out)
    one_line(out, "11,88,00,006.60", "3,96,00,002.20", "15,84,00,008.80", "₹ 1,23,45,67,890.55")
    orderpdf.build({**doc, "kind": "quote", "items": goods(4, "29123456.78")}, COMPANY, out)
    one_line(out, "₹ 2,91,23,456.78")
    logipdf.customer_statement({"customer": CUSTOMER, "closing": "12345678901.55", "overdue": "0", "rows": []}, COMPANY, out)
    one_line(out, "₹ 12,34,56,78,901.55")
    logipdf.debit_note({"vendor": CUSTOMER, "taxable": "123456789.55", "gst": "22222222.12", "total": "145679011.67", "items": [{"desc": "Goods", "qty": "1", "rate": "123456789.55", "taxable": "123456789.55", "gst": "22222222.12", "gst_pct": "18"}]}, COMPANY, out)
    assert " ".join(p.extract_text() for p in paper_pages(out)).count("12,34,56,789.55") == 3, "the rate, the line and the taxable value"
    one_line(out, "2,22,22,222.12", "₹ 14,56,79,011.67")


# ------------------------------------------------------------------ R-08, R-09: letters
def test_r08_print_options_of_a_letter_about_a_person_need_the_same_right(full):
    s, c = full, full.app.test_client()
    sign_in(c, "sales")
    hr, plain = letter(s, "experience"), letter(s, "general")
    for ask in (("print_parts", "letter", hr["id"]), ("set_print_parts", "letter", hr["id"], {"format_2": True})):
        r = call(c, *ask)
        assert not r["ok"] and "Owner and Admin only" in r["error"]
    assert s.do("owner", "set_print_parts", "letter", hr["id"], {"format_2": True})["parts"] == {"format_2": True}
    assert s.do("owner", "print_parts", "letter", plain["id"])["own"] == {}


def test_r09_a_letter_has_the_office_of_its_own_company(s):
    ents = s.trade.store().read_setting("entities", None)
    first = letter(s, "general", subject="T", body="<p>x</p>")
    s.do("owner", "save_entities", [*ents, {**ents[0], "id": "SC", "short": "SC", "legal_name": "Second Company LLP", "address": "99 Other Street, Bengaluru 560001", "gstin": "", "pan": "", "cin": "", "state_code": "29", "email": "two@example.com"}])
    second = letter(s, "general", subject="T", body="<p>x</p>", entity_id="SC")
    a, b = (words(s.do("owner", "export_letter_pdf", x["id"], False)) for x in (first, second))
    own = " ".join(ents[0]["address"].split())[:20]
    assert "Second Company LLP" in b and "99 Other Street" in b and "two@example.com" in b and own not in b
    assert own in a and "Other Street" not in a


# ------------------------------------------------------------------ R-10, R-11, R-13: words and long texts
def test_r10_a_credit_note_says_why_in_good_english(tmp_path):
    billpdf.tax_invoice({"kind": "credit_note", "status": "Issued", "doc_no": "VA/CN/1", "inv_no": "VA/1", "customer": CUSTOMER, "reason": "Goods returned", "items": goods(1, "100"), "tax_mode": "INTRA"}, COMPANY, str(tmp_path / "x.pdf"), credit=True)
    t = words({"path": str(tmp_path / "x.pdf")})
    assert "because of: goods returned." in t, t


def places(page):
    """(text, left, bottom, size) of the words of a page"""
    out = []
    page.extract_text(visitor_text=lambda t, cm, tm, _f, size: out.append((t.strip(), tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5], size)) if t.strip() else None)
    return out


def test_r11_long_texts_stay_in_their_place(tmp_path):
    out = str(tmp_path / "x.pdf")
    base = {"date": "2026-12-28", "customer": CUSTOMER, "vendor": CUSTOMER, "status": "Issued", "items": goods(1, "100")}
    orderpdf.build({**base, "kind": "vendor_po", "work_type": "Labour", "subject": LONG}, COMPANY, out)
    page = places(paper_pages(out)[0])
    assert LONG in words({"path": out}) and min(y for t, _, y, _ in page) > 8, "the project is not cut off at the foot"
    po = "GOVT/TS/RIAMSR/PROC/SEC-NET-INT-SOL/2026-27/PO/000123456 (Amendment 2)"
    orderpdf.build({**base, "kind": "sales_order", "cust_po_no": po, "cust_po_date": "2026-12-01"}, COMPANY, out)
    page = places(paper_pages(out)[0])
    assert min(y for t, _, y, _ in page if "Amendment 2" in t) - 7 > max(y for t, _, y, _ in page if t == "Customer"), "the number is above the customer"
    logipdf.customer_statement({"customer": {**CUSTOMER, "name": LONG}, "closing": "1", "overdue": "0", "rows": []}, COMPANY, out)
    foot = [x for x in places(paper_pages(out)[0]) if x[2] < 25]
    assert any(t.endswith("...") for t, *_ in foot) and any(t.startswith("Page 1") for t, *_ in foot), foot


def test_r13_one_heading_terms_and_the_customer_on_older_sheets(s, tmp_path):
    out = str(tmp_path / "x.pdf")
    doc = {"date": "2026-12-28", "customer": CUSTOMER, "status": "Issued", "doc_no": "VA/1", "tax_mode": "INTRA", "terms": ["Warranty: 12 months"]}
    billpdf.tax_invoice({**doc, "kind": "invoice", "items": goods(1, "100")}, COMPANY, out)
    assert len(re.findall(r"\bTerms\b", words({"path": out}))) == 1
    billpdf.ra_bill({**doc, "kind": "ra_bill", "bill_seq": 1, "abstract": {}, "items": goods(1, "100", boq_qty="1")}, COMPANY, out)
    t = words({"path": out})
    assert len(re.findall(r"\bTerms\b", t)) == 1 and "Other terms" in t
    g = measured(s, [("All", 100)], (10,))
    old = s.trade.store()
    old.touch_doc("grns", g["id"], customer_name="")
    assert old.get_doc("orders", g["so_id"])["customer"]["name"] in words(s.do("manager", "export_grn_pdf", g["id"], False))


# ------------------------------------------------------------------ two office addresses on the letterhead
def test_r09_the_second_office_of_a_letterhead_is_kept():
    two = [{"title": "Registered office", "lines": ["a"]}, {"title": "Bengaluru", "lines": ["b"]}]
    assert letters.clean_letterhead({"offices": two, "own_contacts": True})["offices"] == two


def test_the_new_lists_only_read(s):
    from trade import host
    assert {"list_mirs", "challans_to_inspect"} <= host.READS
