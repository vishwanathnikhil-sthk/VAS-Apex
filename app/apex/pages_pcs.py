"""Office, PCs: which computers may open Apex, and adding one with a join code."""
import json

from flask import flash, g, redirect, render_template, request, url_for

from . import link, sync
from .db import Problem, get_setting, log, now, put_quiet, tx
from .sales import one
from .web import act, app_config, con, need


def _words(v):
    """A value of a document, for a person who compares two versions of it."""
    if isinstance(v, list):
        return "; ".join(_words(x) for x in v)[:600]
    if isinstance(v, dict):
        return ", ".join(f"{k.replace('_', ' ')}: {_words(x)}" for k, x in v.items() if x not in ("", None, [], {}) and not k.endswith("id"))[:300]
    return "" if v is None else str(v)[:300]


def add(app):
    app.config.setdefault("HOST", None)          # the Apex program puts the link here; without it other PCs cannot join
    app.config.setdefault("OPEN_TO_OFFICE", lambda: True)
    app.config.setdefault("TURN", lambda: None)      # where the records are in OneDrive, when they are

    @app.get("/pcs")
    @need("pcs.edit")
    def pcs():
        c, host = con(), app_config("HOST")
        if app.config.get("SHARED"):
            return render_template("pcs_shared.html", t=app.config["SHARED"].status())
        code = link.code_now(c) if host else ""
        office, turn = get_setting(c, "office"), app_config("TURN")()
        own = link.pc_key(office["secret"], turn["pc"]) if turn else ""      # this PC may be in the list from a day when another had the records
        rows = c.execute("SELECT p.*, u.name AS who FROM pcs p JOIN users u ON u.id = p.added_by WHERE p.removed_at IS NULL AND p.key <> ? ORDER BY p.name, p.id", (own,)).fetchall()
        gone = c.execute("SELECT p.*, u.name AS who FROM pcs p LEFT JOIN users u ON u.id = p.removed_by WHERE p.removed_at IS NOT NULL ORDER BY p.removed_at DESC LIMIT 20").fetchall()
        return render_template("pcs.html", rows=rows, gone=gone, host=host, code=link.show_code(code), minutes=link.CODE_MINUTES, turn=turn, out=office.get("out", {}), ask=office.get("ask", {}), live=host.in_use_now() if host else set(),
                               open_=app_config("OPEN_TO_OFFICE")(), here=request.headers.get("User-Agent", "").partition("ApexWindow/")[2].startswith("main"))

    @app.post("/pcs/off")
    @need("pcs.edit")
    def pc_off():
        s, who = app.config.get("SHARED"), request.form.get("pc", "")
        p = next((x for x in s.status()["others"] if x["pc"] == who), None) if s else None
        if not p:
            raise Problem("That PC was not found.")
        s.remove(who)
        with tx(con()):
            log(con(), g.user, "pc", 0, "Removed", p["name"])
        flash(f"{p['name']} is removed.", "ok")
        return redirect(url_for("pcs"))

    @app.get("/both")
    @need("pcs.edit")
    def both():
        """What two PCs did at the same time, for a person to put right."""
        c = con()
        where = {"projects": "/projects/", "invoices": "/invoices/", "vbills": "/vendor-bills/", "expenses": "/expenses/", "stores": "/stores?store="}
        rows = [(what, words, where[t] + str(rid) if t in where else "") for what, words, t, rid in sync.issues(c)]
        aside = []
        for r in c.execute("SELECT * FROM set_aside WHERE done_at = '' ORDER BY at DESC LIMIT 100"):
            a, now_ = json.loads(r["data"]), c.execute("SELECT data FROM docs WHERE path = ?", (r["path"],)).fetchone()
            b = json.loads(now_[0]) if now_ else {}
            aside.append({**dict(r), "diff": [(k.replace("_", " ").capitalize(), _words(a.get(k)), _words(b.get(k))) for k in sorted({*a, *b} - sync.BY_PAPER) if a.get(k) != b.get(k)][:40]})
        return render_template("both.html", rows=rows, aside=aside)

    @app.post("/both/done")
    @need("pcs.edit")
    def both_done():
        with tx(con()):
            con().execute("UPDATE set_aside SET done_at = ?, done_by = ? WHERE key = ? AND done_at = ''", (now(), g.user["name"], request.form.get("key", "")))
        return redirect(url_for("both"))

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

    def _let_in(name, key):
        return con().execute("INSERT INTO pcs (name, key, added_by, created_at) VALUES (?,?,?,?)", (name, key, g.user["id"], now())).lastrowid

    @app.post("/pcs/approve")
    @need("pcs.edit")
    def pc_approve():
        """A PC that has the OneDrive folder and is not known here, after another one was removed."""
        key = request.form.get("key", "")
        with tx(con()):
            v = get_setting(con(), "office")
            ask = dict(v.get("ask", {}))
            if name := ask.pop(key, ""):
                put_quiet(con(), "office", {**v, "ask": ask})
                log(con(), g.user, "pc", _let_in(name, key), "Joined", f"{name}, approved")
        flash(f"{name} can open Apex now." if name else "That PC is approved already.", "ok" if name else "bad")
        return redirect(url_for("pcs"))

    @app.post("/pcs/clear")
    @need("pcs.edit")
    def pc_clear():
        """Nobody on the list is let in. A PC that opens Apex again is on it again."""
        with tx(con()):
            v = get_setting(con(), "office")
            if n := len(v.get("ask", {})):
                put_quiet(con(), "office", {**v, "ask": {}})
                log(con(), g.user, "pc", 0, "Approval list cleared", str(n))
        flash("The list is cleared.", "ok")
        return redirect(url_for("pcs"))

    @app.post("/pcs/<int:rid>/allow")
    @need("pcs.edit")
    def pc_allow(rid):
        """A removed PC that has the OneDrive folder may come back."""
        p = one(con(), "pcs", rid, "PC")
        with tx(con()):
            v = get_setting(con(), "office")
            back = {k: x for k, x in v.get("out", {}).items() if k != str(rid)}
            if done := len(back) < len(v.get("out", {})):
                put_quiet(con(), "office", {**v, "out": back})
                _let_in(p["name"], v["out"][str(rid)])
                log(con(), g.user, "pc", rid, "Allowed again", p["name"])
        flash(f"{p['name']} can open Apex again." if done else f"{p['name']} joins with a new join code.", "ok" if done else "bad")
        return redirect(url_for("pcs"))
