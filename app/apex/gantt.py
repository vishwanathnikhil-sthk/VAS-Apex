"""Places tasks on a time scale for the timeline and the Gantt chart. Only numbers here; the page draws them."""
from datetime import date, timedelta

ROW, HEAD = 32, 44


def scale(first, last):
    span = max(14, (last - first).days + 4)
    px = max(2.2, min(26.0, 790 / span))
    return first - timedelta(days=2), span, px


def ticks(start, span, px):
    out, weeks = [], []
    d = start
    end = start + timedelta(days=span)
    while d <= end:
        if d.day == 1 or d == start:
            x = (d - start).days * px
            if not out or x - out[-1]["x"] > 46:
                out.append({"x": round(x, 1), "t": d.strftime("%b %Y") if d.month in (1, 4) or not out else d.strftime("%b")})
            elif d.day == 1:
                out[-1] = {"x": round(x, 1), "t": d.strftime("%b %Y")}
        if d.weekday() == 0 and px * 7 >= 17:
            weeks.append({"x": round((d - start).days * px, 1), "t": str(d.day)})
        d += timedelta(days=1)
    return out, weeks


def chart(rows, handover, today=None):
    """rows: dicts with name, url, start, finish, and maybe base_start, base_finish, line, pct, critical, milestone, waits, id, stage."""
    today = today or date.today()
    dated = [r for r in rows if r.get("start")]
    if not dated:
        return None
    first = min([r["start"] for r in dated] + [r["base_start"] for r in dated if r.get("base_start")])
    last = max([r["finish"] for r in dated] + [r["base_finish"] for r in dated if r.get("base_finish")] + ([handover] if handover else []))
    start, span, px = scale(first, last)
    X = lambda d: round((d - start).days * px, 1)  # noqa: E731
    bars, where, y = [], {}, HEAD
    for r in rows:
        b = {**r, "y": y, "mid": y + ROW / 2}
        if r.get("start") and r.get("finish"):
            b["x"], b["w"] = X(r["start"]), round(max(px, ((r["finish"] - r["start"]).days + 1) * px), 1)
            b["done"] = round(b["w"] * r.get("pct", 0) / 100, 1)
            if r.get("base_start") and r.get("base_finish"):
                b["bx"], b["bw"] = X(r["base_start"]), round(((r["base_finish"] - r["base_start"]).days + 1) * px, 1)
            where[r.get("id")] = b
        bars.append(b)
        y += ROW
    links = []
    for b in bars:
        for w in b.get("waits", []):
            a = where.get(w)
            if a and "x" in b:
                x1, x2 = a["x"] + (px / 2 if a.get("milestone") else a["w"]), b["x"] + (px / 2 if b.get("milestone") else 0)
                mid = max(x1 + 5, x2 - 6) if x2 >= x1 + 8 else x1 + 5
                turn = (a["y"] + ROW if b["y"] > a["y"] else a["y"])
                d = f"M{x1} {a['mid']}H{mid:.1f}V{b['mid']}H{x2}" if x2 >= x1 + 8 else f"M{x1} {a['mid']}H{mid:.1f}V{turn}H{x2 - 6:.1f}V{b['mid']}H{x2}"
                links.append({"d": d, "crit": bool(a.get("critical") and b.get("critical"))})
    months, weeks = ticks(start, span, px)
    return {"bars": bars, "links": links, "months": months, "weeks": weeks, "width": round(span * px), "height": y, "now": X(today) if start <= today <= start + timedelta(days=span) else None,
            "end": X(handover + timedelta(days=1)) if handover else None, "row": ROW, "head": HEAD, "px": px}
