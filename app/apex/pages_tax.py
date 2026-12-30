"""Pages for tax work: vendor tax details, and using ITC. The rules live in tax.py."""
from flask import abort, flash, g, jsonify, redirect, render_template, request, url_for

from . import bill, books, buy, db, tax
from .access import can
from .db import Problem
from .rules.calc import fmt_inr
from .web import act, con, like, listing, need, rid_of


def add(app):
    @app.route("/accounts/vendors", methods=["GET", "POST"])
    @need("books.view")
    def vendor_tax():
        c, err, q, todo = con(), None, request.values.get("q", ""), request.values.get("todo") == "1"
        if request.method == "POST":
            if not can(g.user, "vendors.edit"):
                abort(403)
            if request.form.get("goods_form"):                 # for every vendor, so it is a setting of the company
                if not can(g.user, "settings.edit"):
                    abort(403)
                with db.tx(c):
                    db.put_setting(c, g.user, "tax", {"goods_tds": request.form.get("goods_tds") == "1"})
                flash("Saved. TDS on purchase of goods is " + ("applied." if request.form.get("goods_tds") == "1" else "not applied."), "ok")
                return redirect(url_for("vendor_tax", q=q))
            try:
                old = tax.save_vendor(c, g.user, rid_of(request.form.get("vid")), request.form)
                flash("Tax details saved.", "ok")
                if old:
                    flash(f"{old} bill{'s' if old > 1 else ''} without GST from this vendor {'were' if old > 1 else 'was'} entered before this change and keep{'' if old > 1 else 's'} the reverse charge of that day. Cancel and re-enter any incorrect bill, or consult your chartered accountant.", "warn")
                return redirect(url_for("vendor_tax", q=q, todo="1" if todo else None))
            except Problem as e:
                err = str(e)
        rows, pg = listing("SELECT * FROM vendors v WHERE active = 1 AND (? = 0 OR tax_at = '') AND (name LIKE ? ESCAPE '\\' OR gstin LIKE ? ESCAPE '\\')", (int(todo), like(q), like(q)), "tax_at <> '', name")
        held = dict(c.execute("SELECT party_id, SUM(amount) FROM entry_lines WHERE party_kind = 'vendor' AND account IN (?, ?) GROUP BY party_id", (books.VEND_ADVANCE, books.SUB_ADVANCE)).fetchall())      # paid, and no bill has used it
        return render_template("vendor_tax.html", rows=[(v, tax.tds_of(c, v, db.today()) if v["tds_kind"] else None) for v in rows], pg=pg, q=q, todo=todo, err=err, pan=tax.pan_of, goods=db.get_setting(c, "tax")["goods_tds"], kinds=buy.VENDOR_KINDS, back={v["id"]: x for v in rows if (x := held.get(v["id"], 0)) > 0}, modes=bill.MODES, accts=[(a, books.one_account(c, a)["name"]) for a in bill.ACCOUNTS], msme=buy.MSME, tds=tax.TDS, rcm=[(r, f"{r}%") for r in tax.RCM_RATES if r],
                               left=c.execute("SELECT COUNT(*) FROM vendors WHERE active = 1 AND tax_at = ''").fetchone()[0]), 400 if err else 200

    @app.post("/accounts/gst/use-credit")
    @need("books.edit")
    def gst_use():
        return act(lambda: tax.post_set_off(con(), g.user, request.form), "ITC is set off against the GST liability. The balance is payable in cash.", lambda _: url_for("gst", **{k: request.form[k] for k in ("from", "to") if request.form.get(k)}))

    @app.get("/accounts/tds-now")
    @need("buy.view")
    def tds_now():
        """For the payment page: what should be cut from this vendor now."""
        from core import masters
        c = con()
        name = request.args.get("vendor", "")[:200]
        now = app.config["TRADE"].store().name_now("vendor", name.strip())
        v = c.execute("SELECT * FROM vendors WHERE ext = ? OR name = ? COLLATE NOCASE ORDER BY ext = ? DESC, id LIMIT 1", (key := "n:" + masters.customer_key(now), now, key)).fetchone() if now else None
        if not v:
            return jsonify(known=False)
        if not v["tds_kind"]:
            return jsonify(known=True, checked=bool(v["tax_at"]), kind="", amount="0")
        t = tax.tds_of(c, v, db.today())
        return jsonify(known=True, checked=True, kind=v["tds_kind"], pct=v["tds_pct"], amount=f"{t['short'] / 100:.2f}", show=fmt_inr(books.Decimal(t["short"]) / 100), cut=fmt_inr(books.Decimal(t["cut"]) / 100))
