# ruff: noqa: F811 - s is a fixture of test_trade.py
"""What the printed documents and letters say (1.2.8)."""
import copy

from pypdf import PdfReader
from test_subcon import work
from test_trade import VEND, day, job, line, lines_of, s  # noqa: F401 - s is a fixture

CIN = "U62099TS2026PTC218167"


def words(r):
    return " ".join(" ".join(p.extract_text() for p in PdfReader(r["path"]).pages).split())


def test_the_cin_is_on_every_document_and_letter(s):
    o = job(s)
    k = lines_of(o)[0]["line_id"]
    wo = work(s, order=o)
    g = s.got(wo, 2, day(-8), "MB-1")
    bill = s.issue(s.bill("invoice", o, {k: 1}, day(-1)))
    ra_order = job(s)
    ra = s.issue(s.bill("ra_bill", ra_order, {lines_of(ra_order)[0]["line_id"]: 1}, day(-1)))
    dc = s.do("sales", "save_dc", {**s.do("sales", "new_dc", o["id"]), "date": day(-1)})
    letter = s.do("owner", "new_letter", "general")
    letter = s.do("owner", "save_letter", letter.get("letter", letter))
    prints = {"order": ("export_order_pdf", o["id"], False), "wo": ("export_vendor_po_pdf", wo["id"], False), "grn": ("export_grn_pdf", g["id"], False), "invoice": ("export_bill_pdf", "invoice", bill["id"], False),
              "ra": ("export_bill_pdf", "ra_bill", ra["id"], False), "dc": ("export_dc_pdf", dc["id"], False), "letter": ("export_letter_pdf", letter["id"], False), "letterhead": ("export_letterhead_pdf", False)}
    for name, step in prints.items():
        assert CIN in words(s.do("owner", *step)), name
    ents = copy.deepcopy(s.trade.store().read_setting("entities", None))
    ents[0]["cin"] = ""
    s.do("owner", "save_entities", ents)
    for name in ("order", "invoice", "letterhead"):
        assert "CIN" not in words(s.do("owner", *prints[name])), "nothing is printed when the box is empty"


def test_a_work_order_is_in_the_words_of_a_subcontract(s):
    wo = work(s, penalty="0.5% of order value per week of delay, max 5%")
    t = words(s.do("manager", "export_vendor_po_pdf", wo["id"], False))
    for w in ("Work order", "Subcontractor", "Site of work", "Complete by", "Accepted by the subcontractor", "carry out this work"):
        assert w in t, w
    for w in ("Vendor", "Deliver to", "Deliver by", "Please supply", "Purchase order no", "Late delivery"):
        assert w not in t, w
    assert t.count("per week of delay") == 1
    wo = work(s, penalty="")
    assert words(s.do("manager", "export_vendor_po_pdf", wo["id"], False)).count("per week of delay") == 1, "without the box, the standard term stays"


def test_a_purchase_order_is_in_the_words_of_a_purchase(s):
    po = s.vendor_po(VEND, job(s), [line("cam", 10, rate="500")], day(-15), day(-5))
    t = words(s.do("manager", "export_vendor_po_pdf", po["id"], False))
    for w in ("Purchase order", "Vendor", "Deliver to", "Deliver by", "Accepted by the vendor", "Please supply the following", "Late delivery"):
        assert w in t, w
    assert "Make" in t


def test_measurement_and_letterhead(s):
    place = "Sample Software Park, third floor, east wing, Gachibowli"
    wo = work(s, deliver_to=place)
    g = s.got(wo, 4, day(-8), "MB-1")
    t = words(s.do("manager", "export_grn_pdf", g["id"], False))
    assert "Measured" in t and "Accepted" not in t and place in t
    t = words(s.do("owner", "export_letterhead_pdf", False))
    assert "Registered office" in t and "Telangana" not in t
