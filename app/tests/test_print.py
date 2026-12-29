"""The printed quotation: complete, legible, and never broken by odd content (X14)."""
import io

import pytest
from conftest import ahead, item, section

from apex import sales

pypdf = pytest.importorskip("pypdf")


def pdf(w, qid, who="sales"):
    r = w.client(who).get(f"/quotes/{qid}/pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    return [p.extract_text() for p in pypdf.PdfReader(io.BytesIO(r.data)).pages]


def test_everything_the_customer_needs(w):
    cid = w.customer("Deccan Office Parks", gstin="36AAMCV3708M1ZS")
    qid = w.quote(cid, [section(), item(cost="1210.60", rate="1450", qty="180")])
    draft = " ".join(pdf(w, qid))
    assert "DRAFT" in draft
    sales.submit(w.con, w.u("sales"), qid, w.q(qid)["rev"])
    t = " ".join(pdf(w, qid, "acc"))
    for x in ("DRAFT", "Cost", "1,210.60", "argin"):
        assert x not in t, x
    for x in ("VijethaArc Synergies Private Limited", "36AAMCV3708M1ZS", "Deccan Office Parks", "VA/Q/", "₹", "2,61,000.00", "CGST @ 9%", "23,490.00", "3,07,980.00", "Three Lakh Seven Thousand Nine Hundred Eighty Only", "Page 1 of 1", "Gypsum partition"):
        assert x in t, x


def test_long_ones_repeat_their_headings(w):
    lines = [x for s in range(6) for x in [section("in", f"Section {s}")] + [item(descr=f"Item {s}-{i} " + "with a fair length of words " * 4) for i in range(25)]]
    pages = pdf(w, w.quote(lines=lines))
    assert len(pages) > 5 and all("Page %d of %d" % (i + 1, len(pages)) in p for i, p in enumerate(pages))
    body = [p for p in pages if "Item " in p]
    assert all("Description" in p and "Amount (₹)" in p for p in body)
    joined = " ".join(pages)
    assert all(f"Item {s}-{i} " in joined for s in range(6) for i in range(25)), "no line is lost"


@pytest.mark.parametrize("descr", ["x" * 4000, "word " * 790, "line\n" * 700, "<b>bold</b> & <font color='red'>", "₹ 100 – “quoted” ½ m²", "अपार्टमेंट"])
def test_odd_descriptions(w, descr):
    assert pdf(w, w.quote(lines=[section(), item(descr=descr, make="Make & Co <x>")], terms=descr, valid_until=ahead(9)))


def text_of(w, url, who="owner"):
    r = w.client(who).get(url)
    assert r.status_code == 200 and r.mimetype == "application/pdf", (url, r.status_code)
    return [p.extract_text() for p in pypdf.PdfReader(io.BytesIO(r.data)).pages]


@pytest.fixture
def full(w):
    from test_access import fill_world
    fill_world(w)
    w.ids = w.works
    return w


def test_the_other_papers(full):
    """Rule 46 of the CGST Rules for the invoice, and what a vendor or a customer needs on the rest."""
    w, i = full, full.ids
    v = w.con.execute("SELECT * FROM invoices WHERE id = ?", (i["invoice"],)).fetchone()
    t = " ".join(text_of(w, f"/invoices/{i['invoice']}/pdf", "acc"))
    for x in ("Tax Invoice", v["number"], "36AAMCV3708M1ZS", "Bill to", "Place of supply: Telangana (36)", "HSN/SAC", "9954", "CGST @ 9%", "SGST @ 9%", "Total (₹)", "Tax under reverse charge: No", "Retention, due", "Less: Advance adjusted", "300.00", "Net amount payable", "Only", "The Owner"):
        assert x in t, x
    assert "DRAFT" not in t and "ur cost" not in t
    assert "DRAFT" in " ".join(text_of(w, f"/invoices/{i['draft']}/pdf", "acc"))
    t = " ".join(text_of(w, f"/invoices/{i['credit']}/pdf", "acc"))
    assert "Credit Note" in t and v["number"] in t and "Bank details" not in t
    for st, mark in (("Draft", "DRAFT"), ("Waiting For Approval", "NOT APPROVED"), ("Cancelled", "CANCELLED"), ("Sent", "Purchase Order")):
        t = " ".join(text_of(w, f"/orders/{i['order'][st]}/pdf", "pm"))
        assert mark in t and "Boards And Ply" in t and (st != "Sent" or "DRAFT" not in t and "NOT APPROVED" not in t), st
    t = " ".join(text_of(w, f"/extra/{i['change']['With Customer']}/pdf", "pm"))
    assert "Variation Order" in t and "Extension of time: 2 days" in t and "Approved by" in t and "480.00" in t and "300.00" not in t


def test_odd_words_on_the_other_papers(full):
    from works import po_rows

    from apex import buy
    w, i = full, full.ids
    for d in ("x" * 990, "word " * 190, "<b>bold</b> & <font color='red'>", "₹ 100 – “quoted” ½ m²"):
        o = buy.save_po(w.con, w.u("pm"), {"kind": "Purchase", "vendor_id": i["vendor"], "project_id": i["project"], "due": ahead(5), "terms": d, "place": "<i>Lobby & hall</i>"}, po_rows([(4003, "in", d, "1", "50", "18")] * 40))
        pages = text_of(w, f"/orders/{o}/pdf", "pm")
        assert all(f"Page {n + 1} of {len(pages)}" in p for n, p in enumerate(pages))
