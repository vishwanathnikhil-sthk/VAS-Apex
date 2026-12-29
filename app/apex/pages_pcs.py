"""Office, PCs: which computers may open Apex, and adding one with a join code."""
from flask import flash, g, redirect, render_template, request, url_for

from . import link
from .db import Problem, get_setting, log, now, put_quiet, tx
from .sales import one
from .web import act, app_config, con, need


def add(app):
    app.config.setdefault("HOST", None)          # the Apex program puts the link here; without it other PCs cannot join
    app.config.setdefault("OPEN_TO_OFFICE", lambda: True)
    app.config.setdefault("TURN", lambda: None)      # where the records are in OneDrive, when they are

    @app.get("/pcs")
    @need("pcs.edit")
    def pcs():
        c, host = con(), app_config("HOST")
        code = link.code_now(c) if host else ""
        office, turn = get_setting(c, "office"), app_config("TURN")()
        own = link.pc_key(office["secret"], turn["pc"]) if turn else ""      # this PC may be in the list from a day when another had the records
        rows = c.execute("SELECT p.*, u.name AS who FROM pcs p JOIN users u ON u.id = p.added_by WHERE p.removed_at IS NULL AND p.key <> ? ORDER BY p.name, p.id", (own,)).fetchall()
        gone = c.execute("SELECT p.*, u.name AS who FROM pcs p LEFT JOIN users u ON u.id = p.removed_by WHERE p.removed_at IS NOT NULL ORDER BY p.removed_at DESC LIMIT 20").fetchall()
        return render_template("pcs.html", rows=rows, gone=gone, host=host, code=link.show_code(code), minutes=link.CODE_MINUTES, turn=turn, out=office.get("out", {}), live=set(host.live.values()) if host else set(),
                               open_=app_config("OPEN_TO_OFFICE")(), here=request.headers.get("User-Agent", "").partition("ApexWindow/")[2].startswith("main"))

    @app.post("/pcs/code")
    @need("pcs.edit")
    def pc_code():
        def go():
            if not app_config("HOST"):
                raise Problem("Other PCs can join only while the Apex program runs on the main PC.")
            link.new_code(con(), g.user)
        return act(go, "The join code is ready. Enter it on the other PC.", url_for("pcs"))

    @app.post("/pcs/<int:rid>/remove")
    @need("pcs.edit")
    def pc_remove(rid):
        p = one(con(), "pcs", rid, "PC")
        with tx(con()):
            v = get_setting(con(), "office")
            if v.get("secret") and p["removed_at"] is None:      # it has the OneDrive folder, and would come back by itself
                put_quiet(con(), "office", {**v, "out": {**v.get("out", {}), str(rid): p["key"]}})
            done = con().execute("UPDATE pcs SET removed_at = ?, removed_by = ?, key = 'removed ' || id WHERE id = ? AND removed_at IS NULL", (now(), g.user["id"], rid)).rowcount
            if done:
                log(con(), g.user, "pc", rid, "Removed", p["name"])
        if app_config("HOST"):
            app_config("HOST").drop(rid)
        flash(f"{p['name']} can no longer open Apex." if done else f"{p['name']} was removed already.", "ok" if done else "bad")
        return redirect(url_for("pcs"))

    @app.post("/pcs/<int:rid>/allow")
    @need("pcs.edit")
    def pc_allow(rid):
        """A removed PC that has the OneDrive folder may come back. It is added again when Apex is opened there."""
        p = one(con(), "pcs", rid, "PC")
        with tx(con()):
            v = get_setting(con(), "office")
            back = {k: x for k, x in v.get("out", {}).items() if k != str(rid)}
            if done := len(back) < len(v.get("out", {})):
                put_quiet(con(), "office", {**v, "out": back})
                log(con(), g.user, "pc", rid, "Allowed again", p["name"])
        flash(f"{p['name']} can open Apex again." if done else f"{p['name']} joins with a new join code.", "ok" if done else "bad")
        return redirect(url_for("pcs"))
