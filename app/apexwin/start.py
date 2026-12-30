"""The pages before Apex itself: what this PC is for, joining the office, bringing back a backup, and what to say when the main PC is away.
They are served to this window only, at an address with a secret part, and use the same look as Apex."""
import contextlib
import logging
import re
import secrets
import threading
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, url_for
from jinja2 import ChoiceLoader, FileSystemLoader

import apex
from apex import __version__, backup, link, web
from apex.db import Problem

from . import pc, shared

LOG = logging.getLogger("apex.start")
HERE = Path(__file__).resolve().parent


def label(p):
    """20 Dec 2026, 09:30, daily. A file that somebody renamed is shown by its name."""
    m = re.fullmatch(r"apex-(\d{8})-(\d{4})\d*(?:-\d+)?-(\w+)", p.stem)
    try:
        return f"{datetime.strptime(m[1] + m[2], '%Y%m%d%H%M'):%d-%b-%Y, %H:%M}, {m[3].replace('_', ' ')}" if m else p.name
    except ValueError:
        return p.name


class StartPages:
    """`choose(conf)` is called when the person has decided. It works in the background and then moves the window on."""

    def __init__(self, choose, bring_back, address=lambda: "", find_port=link.FIND_PORT, to=None, at_rest=contextlib.nullcontext):
        from waitress import create_server
        self.choose, self.bring_back, self.address, self.look = choose, bring_back, address, (find_port, to)
        self.at_rest = at_rest                                 # closes the record keeper for a step, and lets it go on when the step fails
        self.own_bar, self.key, self.problem, self.lost_why = False, secrets.token_urlsafe(18), "", "Apex stopped answering."
        self.ready_url, self.guard, self.busy = "", threading.Lock(), False
        self.held, self.doing = "", ""                         # with records in OneDrive: "take" when the person may open them here, "wait" when it is only tried again; and what is being done now
        self.app = self._app()
        srv = create_server(self.app, host="127.0.0.1", port=0, threads=4, ident=None)
        self.root = f"http://127.0.0.1:{srv.effective_port}"
        threading.Thread(target=srv.run, daemon=True).start()

    def url(self, page=""):
        return f"{self.root}/{self.key}/{page}"

    def cannot(self, why, saving=False, sent=False):
        """The page shown in place of one that the main PC could not send."""
        with self.app.test_request_context():
            return render_template("cannot.html", why=why, saving=saving, sent=sent, shared=pc.load().get("use") == "shared").replace('"/static/', f'"{self.root}/static/')

    def _app(self):
        app = Flask("apexwin", root_path=str(HERE), static_folder=str(Path(apex.__file__).resolve().parent / "static"), static_url_path="/static")
        app.jinja_env.loader = ChoiceLoader([FileSystemLoader(HERE / "templates"), FileSystemLoader(Path(apex.__file__).resolve().parent / "templates")])
        app.jinja_env.trim_blocks = app.jinja_env.lstrip_blocks = True
        web._filters(app)
        app.secret_key = secrets.token_hex(24)
        app.context_processor(lambda: {"user": None, "own_bar": self.own_bar, "version": __version__, "at": self.url(), "csrf": "", "crumb": None, "keep_drafts": True, "pc": pc.pc_name(), "on_mac": pc.MAC})

        @app.before_request
        def mine():
            if request.host.partition(":")[0] not in ("127.0.0.1", "localhost") or request.method == "POST" and request.headers.get("Origin", "http://" + request.host) != "http://" + request.host:
                abort(400)                                     # a web page elsewhere that points its own name at this PC, or posts to it, gets nothing
            if request.endpoint != "static" and not secrets.compare_digest((request.view_args or {}).get("key", "").encode(), self.key.encode()):
                abort(404)

        @app.after_request
        def headers(r):                                        # as in apex/web.py. "same-origin" keeps the secret address from other places, and a form of this page still says where it is from
            r.headers["Content-Security-Policy"] = web.CSP
            r.headers["X-Content-Type-Options"], r.headers["X-Frame-Options"], r.headers["Referrer-Policy"] = "nosniff", "DENY", "same-origin"
            if request.endpoint != "static":
                r.headers["Cache-Control"] = "no-store"
            return r

        @app.get("/<key>/")
        def first(key):
            now = pc.load()
            return render_template("first.html", now=now, gone=now.get("use") == "shared" and not Path(now["folder"]).is_dir())

        @app.get("/<key>/wait")
        def wait(key):
            if self.ready_url and not self.problem:
                return redirect(self.ready_url)
            return render_template("wait.html", problem=self.problem, held=self.held, doing=self.doing)

        @app.get("/<key>/lost")
        def lost(key):
            return render_template("cannot.html", why=self.lost_why, back=self.url("again"))

        @app.get("/<key>/again")
        def again(key):
            return redirect(self.address() or self.url())

        def take():
            with self.guard:                                       # a second click does not start it a second time
                if self.busy:
                    return False
                self.busy, self.problem, self.ready_url = True, "", ""
                return True

        def go(conf, taken=False):
            if not taken and not take():
                return redirect(url_for("wait", key=self.key))

            def work():
                try:
                    self.choose(conf)
                finally:
                    self.busy = False
            threading.Thread(target=work, daemon=True).start()
            return redirect(url_for("wait", key=self.key))

        @app.post("/<key>/main")
        def main(key):
            return go({"use": "main"})

        @app.post("/<key>/practice")
        def practice(key):
            return go({"use": "practice"})

        @app.route("/<key>/join", methods=["GET", "POST"])
        def join(key):
            err = None
            if request.method == "POST":
                f = request.form
                try:
                    where = (f.get("other") or "").strip() or f.get("main", "")
                    if not where:
                        raise link.LinkError("Enter the name of the main PC, as shown on its PCs page.")
                    host, _, port = where.partition(" ")
                    return go({"use": "join", "main": link.join(host, f.get("code"), pc.pc_name(), int(port) if port.isascii() and port.isdigit() else link.PORT)})
                except link.LinkError as e:
                    err = str(e)
            return render_template("join.html", err=err, found=link.look_round(1.5, *self.look), v=request.form, now=pc.load()), 400 if err else 200

        @app.route("/<key>/shared", methods=["GET", "POST"])
        def in_onedrive(key):
            """The records in a OneDrive folder: the PC that has them puts them there, and the others open them."""
            now, err, there = pc.load(), None, shared.found()
            if request.method == "POST":
                f = request.form
                begin, folder = f.get("do") == "start", (f.get("other") or "").strip() or f.get("folder", "")
                try:
                    if begin and now.get("use") in ("join", "shared"):
                        raise Problem("Do this on the main PC, which has the records. On this PC, choose Open The Records There." if now["use"] == "join" else "The records are in OneDrive already.")
                    if begin:
                        shared.empty(folder, pc.data_folder())     # nothing is closed for a folder that cannot be used
                    joined = None if begin else shared.join(folder, pc.data_folder())      # Windows asks nothing for a folder that cannot be used
                    if not pc.office_open():                       # every PC may have the records open one day, and the others must reach it then
                        pc.open_office()
                    if joined:
                        return go(joined)
                    if not take():
                        return redirect(url_for("wait", key=self.key))
                    try:
                        with self.at_rest():
                            conf = shared.start(folder, pc.data_folder(), pc.pc_name())
                    except BaseException:
                        self.busy = False
                        raise
                    return go(conf, taken=True)
                except Problem as e:
                    err = str(e)
                except OSError:
                    LOG.exception("The folder could not be used")
                    err = "That folder cannot be used. Check that OneDrive is running and that there is space, then try again."
            return render_template("shared.html", err=err, now=now, there=there, suggest=shared.suggest(), have=(pc.data_folder() / "apex.db").exists(), v=request.form), 400 if err else 200

        @app.route("/<key>/take", methods=["GET", "POST"])
        def take_over(key):
            now = pc.load()
            if now.get("use") != "shared":
                return redirect(self.url())
            if request.method == "POST":
                return go({**now, "take": True})
            s = shared.Shared(now, pc.data_folder(), pc.pc_name())
            try:
                look, err = s.look(), None
                look["why"] = s.why(look) if look["state"] in ("held", "coming") else ""
            except shared.Elsewhere as e:                      # what a turn says cannot be read: the person may go on all the same
                look, err = {"why": str(e), "who": "the other PCs"}, None
            except Problem as e:
                look, err = {}, str(e)
            return render_template("take.html", look=look, err=err)

        @app.route("/<key>/restore", methods=["GET", "POST"])
        def restore(key):
            err, folder = None, pc.data_folder() / "backups"
            if request.method == "POST":
                file = (request.form.get("other") or "").strip().strip('"') or request.form.get("file", "")
                try:
                    there = bool(file) and Path(file).is_file()
                except (OSError, ValueError):                  # too long, or not a path at all
                    there = False
                if not there:
                    err = "That file was not found. Check the path."
                elif not backup.check(file):
                    err = "That file is not a sound Apex backup. Choose another one."
                else:
                    if not take():
                        return redirect(url_for("wait", key=self.key))
                    try:
                        err = self.bring_back(file, request.form.get("papers") == "yes")
                    except Exception:
                        self.busy = False
                        raise
                    if not err:
                        now = pc.load()
                        return go(now if now.get("use") == "shared" else {"use": "main"}, taken=True)
                    self.busy = False
            return render_template("restore.html", err=err, rows=[(str(p), label(p)) for p in backup.listing(folder)[:30]], have=(pc.data_folder() / "apex.db").exists(), shared=pc.load().get("use") == "shared", v=request.form), 400 if err else 200
        return app
