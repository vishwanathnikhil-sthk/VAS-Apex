"""The subcontractors of a project: each work order with what is measured, billed, paid and held. The documents are vendor POs, goods received notes and vendor bills (bridge.py)."""
from decimal import Decimal

from . import buy
from .books import PAYABLES, SUB_ADVANCE, SUB_RETENTION, VEND_ADVANCE
from .rules.calc import to_dec
from .rules.pricing import paise

PAY = ",".join(map(str, PAYABLES))


def work_orders(con, pid=None):
    """[{id, ext, number, vendor, status, due, value, measured, billed, to_bill, payable, held}] in paise, without GST except payable. No project: of every project.
    billed is after the vendor's credit notes. to_bill is work that no bill covers: a credit note takes back a charge, and leaves nothing to be billed a second time (as for customers, plan.billed_work)."""
    out = []
    for o in con.execute("SELECT o.*, v.name vend, p.title proj FROM pos o JOIN vendors v ON v.id = o.vendor_id LEFT JOIN projects p ON p.id = o.project_id WHERE o.kind = 'Work' AND o.status NOT IN ('Draft', 'Cancelled') "
                         "AND (? IS NULL OR o.project_id = ?) ORDER BY o.dated DESC, o.id DESC", (pid, pid)).fetchall():
        got = buy.got_by_line(con, o["id"])
        measured = paise(sum((min(got.get(x["id"], Decimal(0)), to_dec(x["qty"])) * to_dec(x["rate"]) for x in buy.po_lines(con, o["id"])), Decimal(0)))
        bills = con.execute("SELECT id, taxable FROM vbills WHERE po_id = ? AND status = 'Posted'", (o["id"],)).fetchall()
        ids = ",".join(str(b["id"]) for b in bills) or "0"
        back = con.execute(f"SELECT COALESCE(SUM(amount), 0) FROM vcredits WHERE status = 'Posted' AND vbill_id IN ({ids})").fetchone()[0]  # noqa: S608 - record numbers
        owed = -con.execute(f"SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE doc_kind = 'vbill' AND doc_id IN ({ids}) AND account IN ({PAY})").fetchone()[0]  # noqa: S608
        held = -con.execute(f"SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE doc_kind = 'vretention' AND doc_id IN ({ids}) AND account = ?", (SUB_RETENTION,)).fetchone()[0]  # noqa: S608
        billed = sum(b["taxable"] for b in bills)
        to_bill = measured - billed if measured - billed > 100 else 0      # a rupee of rounding on the bill is not work left to bill
        out.append({"id": o["id"], "ext": o["ext"], "number": o["number"], "vendor": o["vend"], "project_id": o["project_id"], "project": o["proj"] or "", "status": o["status"], "due": o["due"], "value": o["taxable"], "measured": measured,
                    "billed": billed - back, "to_bill": to_bill, "payable": owed, "held": held})
    return out


def advances(con, pid):
    """Advances with the subcontractors of this project that no bill has used yet. A payment without a bill names no project, so it shows on each project of that subcontractor."""
    return con.execute("SELECT COALESCE(SUM(amount), 0) FROM entry_lines WHERE account IN (?, ?) AND party_kind = 'vendor' AND (project_id IS NULL OR project_id = ?) "
                       "AND party_id IN (SELECT vendor_id FROM pos WHERE project_id = ? AND kind = 'Work' AND status NOT IN ('Draft', 'Cancelled'))", (VEND_ADVANCE, SUB_ADVANCE, pid, pid)).fetchone()[0]
