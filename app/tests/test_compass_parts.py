"""Four of the hardest functions that came from Compass still give exactly what Compass 5.2.9 gave, on its own recorded cases:
reading a customer's BoQ, reading a PDF table, a running bill and a project's cost sheet. All names and figures in the cases are invented."""
import json
import re
import sys
from pathlib import Path

import pytest

import trade.host  # noqa: F401 - puts core and api where Compass expects them

GOLD = Path(__file__).parent / "data" / "golden"
sys.path.insert(0, str(GOLD))
import goldcodec  # noqa: E402
from core import billpdf, importer, pdfimport, v44  # noqa: E402

FUNCS = {"build_items": importer.build_items, "read_pdf_table": pdfimport.read_pdf_table, "ra_bill": billpdf.ra_bill, "project_view": v44.project_view}
CASES = [pytest.param(n, c, id=f"{n}-{i}") for n in FUNCS for i, c in enumerate(json.loads((GOLD / f"{n}.json").read_text(encoding="utf-8")))]


@pytest.fixture(autouse=True)
def _same_day(monkeypatch):
    for mod in (importer, pdfimport, billpdf, v44):
        for nm, fake in (("date", goldcodec.FrozenDate), ("datetime", goldcodec.FrozenDatetime)):
            if getattr(mod, nm, None) is getattr(goldcodec._dt, nm):
                monkeypatch.setattr(mod, nm, fake)


# 1.0.5: the same results, in official words
WORDS = [("type the lines. You can still keep the scan", "enter the lines. The scan can still be attached")]


def official(x):
    for a, b in WORDS:
        x = x.replace(a, b)
    return " ".join(x.split())


@pytest.mark.parametrize("name,case", CASES)
def test_same_as_compass(name, case, tmp_path, monkeypatch):
    # Three rules are changed on purpose: Compass forgets the rest of a line that is bought in part (tests/test_trade.py has the new rule), what a vendor gave back, and the discount on the whole order (test_m18).
    real = v44.compute
    monkeypatch.setattr(v44, "compute", lambda d: {"taxable": real(d)["subtotal"]})
    monkeypatch.setattr(v44, "bought_cost", lambda ordered, booked, back: max(ordered, booked - back))
    monkeypatch.setattr(v44, "cost_to_buy", lambda items, bought: sum((v44.D(x.get("cost")) * v44.D(x.get("qty")) for x in items if x.get("line_id") not in bought), v44.Decimal(0)))
    a, k = goldcodec.dec(case["args"])
    a = list(a)
    for i, v in enumerate(a):
        if isinstance(v, dict) and set(v) == {"__file__"}:
            p = GOLD / v["__file__"]
            a[i] = p.read_bytes() if name == "read_pdf_table" else str(p)
        elif isinstance(v, dict) and set(v) == {"__out__"}:
            a[i] = str(tmp_path / v["__out__"])
    if "raises" in case:
        with pytest.raises(Exception) as e:  # noqa: B017, PT011 - which one is part of the case
            FUNCS[name](*a, **k)
        assert [type(e.value).__name__, official(str(e.value))] == [case["raises"][0], official(case["raises"][1])]
        return
    out = FUNCS[name](*a, **k)
    if name == "read_pdf_table":                                 # 0.4.2 also says when a long PDF was not read to its end
        assert out[1].pop("truncated") is False and out[1].pop("read") == out[1]["pages"]
    if name == "ra_bill":
        # 1.2.9: another layout, the same figures. Every amount, percentage and number that was printed is still there
        now, was = (set(re.findall(r"\d[\d,]*\.\d\d|[A-Z]{2,}/[\w/-]*\d", " ".join(pages))) for pages in (goldcodec.pdf_text(a[2]), case["out"]))
        assert was and not was - now - {"0.00"}, was - now                    # nothing is a dash now, not 0.00
        return
    assert (json.loads(json.dumps(goldcodec.enc(out), sort_keys=True)) == case["out"])
