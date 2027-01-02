"""Serves the modules that came from Compass. In Compass each PC has its own program and a shared folder. In Apex the main PC
keeps the folder, and each signed-in window gets an Api object of its own here, with that person's name and role."""
import hashlib
import json
import logging
import mimetypes
import os
import secrets
import sys
import threading
import time
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import quote

LOG = logging.getLogger("apex.trade")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))                                   # its parts import each other as core.x and api.x, as they did in Compass

import api.base as base  # noqa: E402
from core import storage, users  # noqa: E402

_NOW = threading.local()                                        # what the present request made: files to open, documents saved


class _Refused(Exception):  # noqa: N818 - not an error: the step was refused, with words for the person
    pass


def _tracked(fn):
    def run(self, folder, d, *a, **kw):
        out = fn(self, folder, d, *a, **kw)
        saved = getattr(_NOW, "saved", None)
        if saved is not None:
            saved.append((folder, d["id"] if isinstance(d, dict) else d))
        return out
    return run


def _setting(fn):
    def run(self, name, data):
        fn(self, name, data)
        if getattr(_NOW, "saved", None) is not None:
            _NOW.saved.append(("settings/" + name, ""))
    return run


storage.SharedStore.write_setting = _setting(storage.SharedStore.write_setting)
for _n in ("save_doc", "touch_doc", "delete_doc"):
    setattr(storage.SharedStore, _n, _tracked(getattr(storage.SharedStore, _n)))


def _opened(path):
    """Compass opened a finished file on the PC it ran on. Here the window that asked gets it."""
    if os.path.isfile(path):
        getattr(_NOW, "files", []).append(path)
    else:
        _NOW.note = f"The folder is on the main PC: {path}"


base.open_with_os = _opened                                     # before the parts below take their own copy of the name

from api.billing import BillingMixin  # noqa: E402
from api.controls import ControlsMixin  # noqa: E402
from api.desk import DeskMixin  # noqa: E402
from api.letters import LettersMixin  # noqa: E402
from api.logistics import LogisticsMixin  # noqa: E402
from api.inspection import InspectionMixin  # noqa: E402
from api.orders import OrdersMixin  # noqa: E402
from api.payables import PayablesMixin  # noqa: E402
from api.leads import LeadsMixin  # noqa: E402
from api.presales import PresalesMixin  # noqa: E402
from api.purchase import PurchaseMixin  # noqa: E402
from api.quotes import QuotesMixin  # noqa: E402
from api.session import SessionMixin  # noqa: E402
from api.settings import SettingsMixin  # noqa: E402
from api.stock import StockMixin  # noqa: E402
from api.system import SystemMixin  # noqa: E402

ROLE = {"Owner": "admin", "Admin": "admin", "Sales": "sales", "Project Manager": "manager", "Site Engineer": "site", "Design Engineer": "design", "Accountant": "accounts"}
# asked of Compass's own sign-in, window, folder and Atlas link. Apex has its own, so nobody can call these.
OFF = {"setup_admin", "sign_in", "sign_out", "lock", "set_local", "browse_folder", "browse_pdf_folder", "browse_backup_folder", "tint_title_bar", "win_info", "win_ctl", "win_edge", "win_move", "win_frame",
       "save_user", "reset_user_pin", "forget_user_pc", "forget_this_pc", "unlock_user", "change_my_pin", "save_pdf_copy_settings", "save_pdf_as", "atlas_settings", "save_atlas_settings", "open_atlas_folder",
       "atlas_projects", "handoffs", "handoff_accept", "handoff_decline", "set_min_version", "set_period_lock", "open_data_folder", "open_backup_folder", "open_order_folder", "open_vendor_folder",
       "open_link", "backup_due", "backup_settings", "save_backup_settings", "backup_now", "list_backups", "restore_backup", "team_backup_settings", "save_team_backup", "restore_drill"}      # these would act on the main PC, whoever asked


# the lists and overviews that only read. Each kind of document is copied once for the whole step (storage.read_once). A test makes sure that none of them changes what it read.
READS = {"desk_home", "dashboard", "search_all", "approvals_pending", "list_quotes", "list_leads", "list_tenders", "list_orders", "order_view", "list_dcs", "list_vendor_docs", "list_grns", "pos_to_receive",
         "list_bills", "list_vendor_bills", "list_vendor_payments", "list_debit_notes", "payables_summary", "list_master", "product_search", "serial_list", "project_list", "project_get", "p2p_overview",
         "ageing_list", "follow_up_list", "customer_view", "analytics", "exceptions_now", "measures", "list_mirs", "challans_to_inspect", "document_checks"}


class Local(dict):
    """What Compass kept for each PC (the last company, columns, sizes) is kept for each person."""

    def __init__(self, path, folder):
        super().__init__(storage.read_json(path, default={}) or {})
        self.path = path
        self["shared_folder"] = folder

    def set(self, **kw):
        self.update(kw)
        storage.atomic_write_json(self.path, dict(self))


class Api(SessionMixin, SettingsMixin, QuotesMixin, OrdersMixin, PurchaseMixin, BillingMixin, PayablesMixin, SystemMixin, LogisticsMixin, InspectionMixin, DeskMixin, StockMixin, LettersMixin, PresalesMixin, LeadsMixin, ControlsMixin):
    """One signed-in window."""

    def __init__(self, folder, person, locked=None):
        if locked:
            self._period_lock = locked                          # Apex's Month-End Closing is the only place where a month is closed
        self._made = set()                                      # finished files this window made
        self._window = self._import = self._store = self._me = None
        self._lock = threading.RLock()
        self._no_auto = True
        self._local = Local(os.path.join(folder, "_System", "people", f"{person['id']}.json"), folder)
        self._person = person
        me = next((x for x in users.UserStore(storage.SharedStore(folder)).load() if x.get("id") == person["id"]), None) or {}
        self._used = time.monotonic()
        self._open_store()
        self._set_me({**person, "help_seen": me.get("help_seen") or ""})
        self._me_checked = float("inf")                         # who this is and what the role allows comes from Apex's Users page with every call (window()), never from the copy in the folder, which may be older


def _late():
    def import_sheet(self, sheet):
        if not getattr(self, "_import_b64", None):
            raise base.StorageError("Read a file first, then choose its sheet.")
        r = Api.import_file(self, self._import_name, self._import_b64, sheet)
        if not r["ok"]:
            raise base.StorageError(r["error"])
        return r["data"]

    def open_pdf(self, qid):
        q = self._store.get_quote(qid)
        if not q:
            raise base.StorageError("Save the quotation first.")
        if users.can(self._roles(), "quote", "I"):
            return self._export_pdf(q)                          # made again, so it is never older than the quotation
        return self._export_pdf(q, look=os.path.join(storage.local_config_dir(), "preview", "u" + "".join(c for c in str(self._me["id"]) if c.isalnum())))      # to look at only: the office's own copy and the record stay as they are
    Api.import_sheet, Api.open_pdf = base.api_method(import_sheet), base.api_method(open_pdf)


_late()


class Trade:
    """All the windows of one Apex. `after(saved, user id)` runs after a call that saved documents (apex/bridge.py).
    `check(name, args, api)` may refuse a call before it runs. `locked()` gives the day up to which the books are closed."""

    IDLE = 3 * 3600

    def __init__(self, folder, people, after=None, check=None, locked=None, span=nullcontext):
        self.span = span                                       # all that one step saves, its entry in the accounts included, is kept together
        self.folder, self.people, self.after, self.check = str(folder), people, after, check
        os.makedirs(os.path.join(self.folder, "_System", "people"), exist_ok=True)
        os.makedirs(os.path.join(self.folder, "_System", "work"), exist_ok=True)
        work = os.path.join(self.folder, "_System", "work")
        for m in [storage, *[x for n, x in list(sys.modules.items()) if n.split(".")[0] in ("api", "core") and hasattr(x, "local_config_dir")]]:
            m.local_config_dir = lambda work=work: work         # its logs and email drafts, with the records and not in a Windows profile
        self.locked = locked
        self.open, self.files, self.guard = {}, {}, threading.Lock()
        self.former = dict                                     # the names users had before; Apex sets it (pages_trade.py)
        self._store = None

    def stopped(self):
        """The read-only switch under Settings, Controls & Audit holds for Apex's own pages too."""
        return bool((self.store().read_setting("readonly", {}) or {}).get("on"))

    def open_work(self, name):
        """Open leads and quotations of a person who leaves."""
        from core import leads, v4extra
        return sum(d.get("owner") == name and d.get("stage") not in leads.CLOSED for d in self.store().load_docs("leads", None)[0]) \
            + sum(q.get("created_by") == name and (q.get("status") or "Draft") in v4extra.OPEN_Q for q in self.store().load_all_quotes()[0])

    def exported(self, u, what):
        """An Excel file of Apex's own pages, in the same exports log as the others."""
        users.audit(self.store(), self.person(u), "export_report", "accounts", what)

    def store(self):
        if self._store is None:
            Api(self.folder, {"id": "u-0", "name": "Apex", "username": "", "roles": ["admin"], "active": True, "initials": "A", "apps": ["compass"]}, self.locked)       # writes the first settings
            self._store = storage.SharedStore(self.folder, user="Apex")
        return self._store

    def act(self, u, name, *args):
        """A step that Apex takes for a person after checking the right itself, such as a site engineer receiving material."""
        p = {**self.person(u), "roles": ["admin"]}
        a = Api(self.folder, p, self.locked)
        a._set_me(p)
        a._gate = lambda name, args: a._module_on(name, base.NEED.get(name), args) or ""
        pc, users.HERE.pc = getattr(users.HERE, "pc", None), "Apex"
        old, _NOW.saved = getattr(_NOW, "saved", None), []
        files, _NOW.files = getattr(_NOW, "files", None), []
        try:
            if self.check and (stop := self.check(name, args, a)):
                raise base.StorageError(stop)
            with self.span():
                r = getattr(Api, name)(a, *args)
                if not r["ok"] and not r["error"].startswith("Saved"):
                    raise base.StorageError(r["error"])
                note = self.after(_NOW.saved, u["id"]) if self.after and _NOW.saved else ""
        finally:
            _NOW.saved, _NOW.files, users.HERE.pc = old, files, pc
        if not r["ok"]:
            raise base.StorageError(r["error"])
        if note:
            raise base.StorageError(note)
        return r["data"]

    def person(self, u):
        words = u["name"].split()
        return {"id": f"u-{u['id']}", "username": u["username"], "name": u["name"], "initials": "".join(w[0] for w in words[:2]).upper(), "email": "", "roles": [ROLE[u["role"]], *(["deputy"] if u["role"] == "Admin" else [])], "limit": 0,
                "active": bool(u["active"]), "pin": {}, "pcs": [], "apps": ["compass"], "apex_role": u["role"], "created_at": u["created_at"] if "created_at" in u.keys() else "", "created_by": "Apex"}      # noqa: SIM118 - a database row

    def write_people(self):
        """Compass's lists of owners and approvers read this file. Apex's Users page is the only place where people are changed."""
        rows = [self.person(u) for u in self.people()]
        names = {r["name"] for r in rows}
        storage.PEOPLE[os.path.abspath(self.folder)] = {old: new for old, new in self.former().items() if old not in names}
        store = storage.SharedStore(self.folder)
        us = users.UserStore(store)

        def merged():
            seen = {x.get("id"): x.get("help_seen") for x in us.load() if x.get("help_seen")}
            return [{**r, "help_seen": seen[r["id"]]} if r["id"] in seen else r for r in rows]
        if us.load() == merged():
            return
        with store.lock("users"):                                # looked at again: another window may have written it meanwhile
            now = merged()
            if us.load() != now:
                us.save(now)

    def window(self, key, u):
        with self.guard:
            now = time.monotonic()
            old = {k for k, a in self.open.items() if now - a._used > self.IDLE and k != key}
            for k in old:
                del self.open[k]
            for t in [t for t, f in self.files.items() if f[0] in old]:
                del self.files[t]
            a, p = self.open.get(key), self.person(u)
            if a and a._person == p:
                a._used = now
                return a
        made = Api(self.folder, p, self.locked)                  # reads files, so the other windows do not wait for it
        with self.guard:
            a = self.open.get(key)
            if a is None or a._person != p:
                if a is not None:                                 # another role or name now: what the old window was given is not carried over
                    for t in [t for t, f in self.files.items() if f[0] == key]:
                        del self.files[t]
                a = self.open[key] = made
            a._used = now
            return a

    def shut(self, key):
        with self.guard:
            self.open.pop(key, None)
            for t in [t for t, f in self.files.items() if f[0] == key]:
                del self.files[t]

    def shut_person(self, uid, but=None):
        """Every window of one person, after a new password or when the person is switched off. but: the one that stays."""
        with self.guard:
            keys = {k for k, a in self.open.items() if a._person["id"] == f"u-{uid}" and k != but}
        for k in keys:
            self.shut(k)

    def call(self, key, u, pc, name, args):
        fn = getattr(Api, name, None)
        if name.startswith("_") or name in OFF or name not in base.NEED or not callable(fn):
            return {"ok": False, "error": "Apex received a request it does not allow."}
        a = self.window(key, u)
        was = [getattr(users.HERE, "pc", None), getattr(_NOW, "files", None), getattr(_NOW, "note", ""), getattr(_NOW, "saved", None)]
        users.HERE.pc = f"{pc}#{hashlib.sha256(key.encode()).hexdigest()[:6]}"      # tells two windows of one PC apart; the key itself is written nowhere
        _NOW.files, _NOW.note, _NOW.saved = [], "", []
        try:
            with a._lock:
                stop = self.check(name, args, a) if self.check else ""
                if stop:
                    return {"ok": False, "error": stop}
                if name in READS:
                    with storage.read_once():
                        r = fn(a, *args)
                else:
                    try:
                        with self.span():
                            r = fn(a, *args)
                            if not r["ok"] and not r["error"].startswith("Saved"):      # "Saved, but ...": the document itself is to stay
                                raise _Refused
                            if _NOW.saved and self.after:
                                saved, _NOW.saved = _NOW.saved, None
                                try:
                                    _NOW.note = self.after(saved, u["id"]) or _NOW.note
                                except Exception:                # the document is saved; its copy in the accounts is tried again by itself
                                    LOG.exception("After %s", name)
                                    _NOW.note = "Saved, not posted to the accounts. An Admin can select Try Again on the System page."
                    except _Refused:                             # nothing that it had saved already stays
                        pass
            out = dict(r)
            if _NOW.files:
                out["files"] = [self.give(key, p) for p in _NOW.files]
            if _NOW.note:
                out["note"] = _NOW.note
            return out
        finally:
            users.HERE.pc, _NOW.files, _NOW.note, _NOW.saved = was

    def give(self, key, path):
        """An address for one file, good only for the window that asked."""
        t = secrets.token_urlsafe(18)
        with self.guard:
            if len(self.files) > 5000:
                for old in list(self.files)[:1000]:
                    del self.files[old]
            self.files[t] = (key, os.path.abspath(path))
        return {"url": f"/trade/file/{t}/{quote(os.path.basename(path), safe='')}", "name": os.path.basename(path), "type": mimetypes.guess_type(path)[0] or "application/octet-stream"}

    def file(self, key, token):
        with self.guard:
            f = self.files.get(token)
        root = os.path.normcase(os.path.realpath(self.folder)) + os.sep
        if not f or f[0] != key or not os.path.isfile(f[1]) or not os.path.normcase(os.path.realpath(f[1])).startswith(root):
            return None
        return f[1]


def page(token, version, look, menu):
    """Compass's page, with Apex's addresses and the token that proves a request came from it."""
    t = (HERE / "ui" / "index.html").read_text(encoding="utf-8")
    t = t.replace('<meta name="apex-token" content="">', f'<meta name="apex-token" content="{token}">').replace("__V__", version)
    t = t.replace('<script type="application/json" id="apexMenu"></script>', f'<script type="application/json" id="apexMenu">{menu}</script>')
    return t.replace("<html ", f'<html data-window="{look}" ', 1)


def as_json(r):
    return json.dumps(r, ensure_ascii=False, default=str)

