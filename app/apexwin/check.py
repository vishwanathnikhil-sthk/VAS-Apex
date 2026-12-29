"""Tests this copy of Apex on this PC: every part is loaded and used once, on made-up records in a temporary folder. Real records are not opened."""
import http.client
import re
import shutil
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

from apex import __version__

from . import pc


def check(report):
    lines, bad = [f"Apex {__version__} on Python {sys.version.split()[0]}, {sys.platform}"], []
    tmp = Path(tempfile.mkdtemp(prefix="apex-check-"))
    box = {}

    def step(name, fn, must=True):
        t = time.monotonic()
        try:
            note = fn()
            lines.append(f"OK      {name}{', ' + str(note) if note else ''} ({time.monotonic() - t:.1f} s)")
        except Exception:
            lines.append(f"{'FAILED' if must else 'NOTE  '}  {name}\n{traceback.format_exc()}")
            if must:
                bad.append(name)

    def records():
        from apex import practice
        practice.build(tmp / "records")

    def keeper():
        from . import server
        up, box["over"] = threading.Event(), threading.Event()

        def ready(port):
            box["port"] = port
            up.set()
        threading.Thread(target=server.run, args=(tmp / "records",), kwargs={"port": 8260, "ready": ready, "stop_event": box["over"], "link_port": 0, "find_port": 0, "address": "127.0.0.1"}, daemon=True).start()
        if not up.wait(60):
            raise RuntimeError("It did not start")

    def joined():
        from apex import db, link
        c = db.connect(tmp / "records" / "apex.db")
        try:
            code = link.new_code(c, c.execute("SELECT * FROM users WHERE role = 'Owner'").fetchone())
        finally:
            c.close()
        import gc
        host = next(x for x in gc.get_objects() if type(x) is link.Host)
        m = link.join("127.0.0.1", code, "Check PC", host.port)
        box["guest"] = link.Guest(m, 0, lambda why, **_k: why)

    def ask(url, method="GET", body=None, **more):
        c = http.client.HTTPConnection("127.0.0.1", box["guest"].page_port, timeout=60)
        try:
            c.request(method, url, body, {"Accept": "text/html", "Cookie": box.get("cookie", ""), **more})
            r = c.getresponse()
            return r.status, r.read(), r
        finally:
            c.close()

    def signed_in():
        from apex import practice
        st, _b, r = ask("/sign-in", "POST", f"username=owner&password={practice.WORDS.replace(' ', '+')}&next=/", **{"Content-Type": "application/x-www-form-urlencoded"})
        if st != 302:
            raise RuntimeError(f"Answer {st}")
        box["cookie"] = (r.getheader("Set-Cookie") or "").split(";")[0]
        if not box["cookie"]:
            raise RuntimeError("Signed in, but the answer had no session")

    def pages():
        slow = 0
        for u in ("/app/", "/app/app.js", "/projects/1", "/projects/1/plan?view=gantt", "/payments", "/accounts", "/accounts/sheet", "/pcs", "/settings", "/system", "/help", "/static/app.css"):
            t = time.monotonic()
            st, body, _r = ask(u)
            slow = max(slow, time.monotonic() - t)
            if st != 200 or b"An error occurred" in body:
                raise RuntimeError(f"{u} gave {st}")
        return f"slowest {slow:.2f} s"

    def papers():
        import json
        token = re.search(rb'apex-token" content="([^"]+)', ask("/app/")[1])[1].decode()

        def step_(name, *args):
            st, body, _r = ask(f"/api/{name}", "POST", json.dumps(args), **{"Content-Type": "application/json", "X-CSRF": token})
            r = json.loads(body)
            if st != 200 or not r["ok"]:
                raise RuntimeError(f"{name}: {r.get('error')}")
            return r

        def first(r):
            rows = r["data"]["rows"] if isinstance(r["data"], dict) else r["data"]
            return next(x for x in rows if x.get("status") != "Draft")
        made = []
        for lst, a, pdf in (("list_quotes", (), lambda i: ("export_pdf", i)), ("list_bills", ("invoice",), lambda i: ("export_bill_pdf", "invoice", i)), ("list_vendor_docs", ("vendor_po",), lambda i: ("export_vendor_po_pdf", i))):
            r = step_(*pdf(first(step_(lst, *a))["id"]))
            made += [f["url"] for f in r.get("files") or []]
        if len(made) != 3:
            raise RuntimeError(f"{len(made)} papers of 3")
        for u, start in ((*((u, b"%PDF") for u in made), ("/accounts/trial?as=xlsx", b"PK"))):
            st, body, _r = ask(u)
            if st != 200 or not body.startswith(start):
                raise RuntimeError(f"{u} gave {st}, {body[:80]!r}")
        import pypdfium2
        return f"{len(pypdfium2.PdfDocument(ask(made[0])[1]))} pages read back from the quotation"

    def start_pages():
        from .server import _DIRECT
        from .start import StartPages
        s = StartPages(lambda c: None, lambda f, papers: "", find_port=9)
        for page in ("", "join", "restore", "wait"):
            with _DIRECT.open(s.url(page), timeout=30) as r:
                if not re.search(rb"<h1>.+</h1>", r.read()):
                    raise RuntimeError(page)
        if s.root not in s.cannot("why"):
            raise RuntimeError("The waiting page")

    def finish():
        box["over"].set()
        end = time.monotonic() + 45
        while (tmp / "records" / "running.json").exists():
            if time.monotonic() > end:
                raise RuntimeError("It did not close")
            time.sleep(.2)
        import logging
        for h in list(logging.getLogger().handlers):                    # its log is in the folder that is removed at the end
            logging.getLogger().removeHandler(h)
            h.close()
        from apex import backup
        if not backup.check(tmp / "records" / "apex.db"):
            raise RuntimeError("The records are damaged")

    def window():
        import ctypes
        if hasattr(ctypes.WinDLL("ntdll"), "wine_get_version"):
            return "not tried, because this is not a real Windows"
        import webview
        from webview.platforms import edgechromium
        from Microsoft.Web.WebView2.Core import CoreWebView2WebMessageReceivedEventArgs as Told
        if not hasattr(Told, "Source"):
            raise RuntimeError("WebView2 does not say where a message is from, so the title bar buttons would do nothing")
        return f"WebView2 parts of pywebview load, {len(edgechromium.EdgeChrome.__dict__)} parts, {webview.__name__}"
    def mac_window():
        from . import macwindow
        return f"{macwindow.ApexView.__name__} loads"
    for name, fn in (("Made-up records", records), ("Record keeper", keeper), ("Another PC joins", joined), ("Sign in over the link", signed_in), ("Pages over the link", pages), ("PDF and Excel over the link", papers), ("Start pages", start_pages), ("Closing", finish)):
        step(name, fn)
    report.write_text("\n".join(lines) + "\nThe window parts ended the program.\n", encoding="utf-8")      # replaced below unless they do
    if pc.WINDOWS:
        step("Window", window, must=False)
        step("Network rule can be read", lambda: "open" if pc.office_open() else "not open yet", must=False)
    elif pc.MAC:
        step("Window", mac_window)
    shutil.rmtree(tmp, ignore_errors=True)
    lines.append("Everything works." if not bad else "Not working: " + ", ".join(bad))
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if bad else 0
