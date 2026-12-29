"""
Work measurement against the lines of the sales order (1.2.9). A subcontractor's measurement is a goods received note of a work
order: its quantities stay on the work order's lines (`po_line`), so his RA bills work as before. Each line also names the line of
our sales order it belongs to (`for_line`, never `so_line`, or it would count as material received). From that, the sheet shows
what the customer ordered, what was measured before, this time and to date. Pure functions, no file access.
"""
from decimal import Decimal

from core.orders import D, _first, _n

SHOWN = ("so_sno", "so_desc", "so_ordered", "so_before", "so_here")              # what a measurement keeps of the sales order as it was that day


def line_numbers(order):
    """line of the sales order -> its S.No, as printed on the order"""
    lines = [it for it in (order or {}).get("items") or [] if it.get("type") != "section"]
    return {it.get("line_id"): str(it.get("sno") or n) for n, it in enumerate(lines, 1) if it.get("line_id")}


def split_lines(order, work_orders, grns=()):
    """{(line of the sales order, work order)} where the work order splits the line by place, such as floor 1 and floor 2, so its
    quantities add up. That is when they are together not more than the sales order has. More than that is the same work in
    steps, such as fixing and finishing."""
    of = {it.get("line_id"): D(it.get("qty")) for po in work_orders for it in po.get("items") or []}
    has = {it.get("line_id"): D(it.get("qty")) for it in (order or {}).get("items") or [] if it.get("type") != "section"}
    parts: dict = {}
    for po in work_orders:
        for it in po.get("items") or []:
            parts.setdefault((it.get("so_line") or it.get("for_line"), po.get("id")), {})[it.get("line_id")] = D(it.get("qty"))
    for g in grns:                                                                # a line linked on the measurement only
        for it in g.get("items") or []:
            if it.get("for_line"):
                parts.setdefault((it["for_line"], g.get("po_id")), {})[it.get("po_line")] = of.get(it.get("po_line"), D(it.get("ordered")))
    return {k for k, v in parts.items() if k[0] in has and len(v) > 1 and sum(v.values(), Decimal(0)) <= has[k[0]]}


def measured(grns, work_orders=(), split=()):
    """line of the sales order -> quantity recorded as measured. Two lines of one work order for the same line of the sales order (such as
    fixing and finishing) are the same work, so the larger one counts, unless the line is split by place (split_lines); the work of two work orders is added up.
    grns: recorded measurements only. One recorded before 1.2.9 has no link of its own: it is read from its work order."""
    of = {it.get("line_id"): it.get("so_line") or it.get("for_line") for po in work_orders for it in po.get("items") or []}
    by_order: dict = {}
    for g in grns:
        for it in g.get("items") or []:
            line = it.get("for_line") or of.get(it.get("po_line"))
            if line:
                k = (line, g.get("po_id"), it.get("po_line"))
                by_order[k] = by_order.get(k, Decimal(0)) + D(it.get("qty"))
    most: dict = {}
    for (line, po, _), q in by_order.items():
        so_far = most.get((line, po), Decimal(0))
        most[(line, po)] = so_far + q if (line, po) in split else max(so_far, q)
    out: dict = {}
    for (line, _), q in most.items():
        out[line] = out.get(line, Decimal(0)) + q
    return out


def link(g, order, others, work_orders=()):
    """Puts the sales order's line, its quantity and what was measured before on every line of the measurement.
    others: the other recorded measurements of the same sales order; work_orders: its work orders. A line that is not on the order is left without a link."""
    split = split_lines(order, work_orders, [*others, g])
    nos, done, here = line_numbers(order), measured(others, work_orders, split), {}
    lines = {it.get("line_id"): it for it in (order or {}).get("items") or [] if it.get("type") != "section"}
    for it in g.get("items") or []:
        for k in SHOWN:
            it.pop(k, None)
        so = lines.get(it.get("for_line"))
        if not so:
            it["for_line"] = ""
            continue
        it.update({"so_sno": nos.get(it["for_line"], ""), "so_desc": _first(so), "so_ordered": _n(D(so.get("qty"))), "so_before": _n(done.get(it["for_line"], Decimal(0)))})
        if (it["for_line"], g.get("po_id")) in split:                             # another place on this sheet goes on from the one above it, so the last one shows what is done in all
            it["so_here"] = _n(here.get(it["for_line"], Decimal(0)))
            here[it["for_line"]] = D(it["so_here"]) + D(it.get("qty"))
    g["customer_name"] = ((order or {}).get("customer") or {}).get("name") or ""
    for k in ("subject", "cust_po_no"):
        g[k] = (order or {}).get(k) or ""
    return g


def choices(order):
    """the lines of the sales order, to select from"""
    nos = line_numbers(order)
    return [{"line": it["line_id"], "sno": nos[it["line_id"]], "desc": _first(it), "unit": it.get("unit") or "", "ordered": _n(D(it.get("qty")))} for it in (order or {}).get("items") or [] if it.get("type") != "section" and it.get("line_id")]
