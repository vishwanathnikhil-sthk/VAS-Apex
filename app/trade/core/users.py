"""User profiles, PIN sign-in, roles and the audit log (Apex v2.9, "Users and roles").

Everything lives on the main PC, as the rest of the app:
    _System/users.json                     the team: name, initials, email, roles, Rs limit, PIN hash, PCs that remember them
    _System/audit/<user id>-<YYYY-MM>.jsonl one line per sign-in, save, issue, cancel ... (one file per person
                                            per month, so two people writing at once on the office network never clash)
PINs are never stored, only a salted PBKDF2 hash. A shared folder cannot stop someone with Notepad: profiles stop
mistakes and record who did what; hard enforcement needs folder permissions per team (see the design note)."""
import logging
import hashlib
import hmac
import json
import os
import threading
import re
import secrets
import time
from datetime import datetime

from . import modules

# ------------------------------------------------------------------ roles (v2.14: built-in roles + custom roles)
# A role = how far it may go in each area of the app (V view, E create / edit drafts, I issue / send / record)
# plus functions (approve, cancel, reopen, see margins ...). Built-in roles follow segregation of duties: who makes
# a document is not who approves it, and Accounts records what Sales and Purchase prepared. Admin can make more roles
# (Settings › Users); a person's rights are the union of their roles.
AREAS = ["quote", "so", "vq", "po", "vbill", "vpay", "proforma", "invoice", "cn", "receipt", "masters", "letter", "cancel", "settings_tally", "settings", "users"]
AREA_LABEL = {"quote": "Quotations", "so": "Sales orders", "vq": "Vendor RFQs & quotes", "po": "Vendor POs",
              "vbill": "Vendor bills", "vpay": "Payments to vendors",
              "proforma": "Proforma invoices", "invoice": "Tax invoices & RA bills", "cn": "Credit notes",
              "receipt": "Payments received", "masters": "Customers, vendors, products", "letter": "Letters"}
DOC_AREAS = ["quote", "so", "vq", "po", "vbill", "vpay", "proforma", "invoice", "cn", "receipt", "masters", "letter"]
LEVEL = {"": 0, "V": 1, "E": 2, "I": 3}
LEVEL_LABEL = {"": "No access", "V": "View", "E": "Prepare", "I": "Prepare & issue"}
FUNCS = [
    ("approve_quote", "Approve quotations", "Quotations below the minimum margin, or sold below cost"),
    ("approve_so", "Approve sales orders", "Orders at or above the value limit"),
    ("approve_po", "Approve vendor POs", "POs at or above the value limit, or below the minimum margin"),
    ("approve_cn", "Approve credit notes", "Every credit note"),
    ("approve_cancel", "Approve cancellation of invoices", "Cancel an issued tax invoice or RA bill, or approve the request of another user to cancel one"),
    ("approve_vbill", "Approve vendor bills", "Bills that do not match their PO and delivery, or have no PO"),
    ("approve_pay", "Approve payments to vendors", "Payments at or above the limit"),
    ("cancel_issued", "Cancel issued documents", "Cancel issued bills, credit notes, payments and booked vendor bills (the number stays used). Tax invoices and RA bills also need the right above, or an approval"),
    ("reopen", "Reopen finished documents", "Won / lost quotations, closed orders and closed vendor POs"),
    ("see_margins", "See purchase rates and margins", "Costs, purchase rates and margins on every document"),
    ("all_reports", "All reports", "Every report, including receivables, GST and exceptions"),
    ("settings_tally", "Accounts settings", "E-invoice and e-way bill checks, and closing a month"),
    ("close_period", "Close and reopen GST periods", "Lock the books up to a date once the GST return is filed; reopen with a logged reason"),
    ("system", "Users, roles and settings", "Users, roles, numbering, companies and all settings"),
]
FUNC_KEYS = [k for k, _, _ in FUNCS]
_V = dict.fromkeys(DOC_AREAS, "V")
BUILTIN = {
    "admin": {"label": "Admin", "hint": "Full access, including users, roles, numbering and settings",
              "perms": dict.fromkeys(AREAS, "I"), "funcs": list(FUNC_KEYS), "reports": "all"},
    "approver": {"label": "Approver", "hint": "Management: views all records, approves, cancels and reopens; does not prepare documents",
                 "perms": dict(_V), "funcs": ["approve_quote", "approve_so", "approve_po", "approve_cn", "approve_cancel", "approve_vbill",
                                              "approve_pay", "cancel_issued",
                                              "reopen", "see_margins", "all_reports"], "reports": "all"},
    "sales": {"label": "Sales", "hint": "Customers, products, quotations, sales orders; sees bills and payments",
              "perms": dict(quote="I", so="I", vq="V", proforma="V", invoice="V", receipt="V", masters="E", letter="I"),
              "funcs": [], "reports": ["order_book", "order_lines", "exceptions"]},
    "purchase": {"label": "Purchase", "hint": "Vendors, RFQs and vendor quotes, vendor POs; sees orders",
                 "perms": dict(quote="V", so="V", vq="I", po="I", vbill="V", invoice="V", masters="E", letter="I"),
                 "funcs": ["see_margins"], "reports": ["order_lines", "order_margin", "purchase_register", "payables", "no_project", "exceptions"]},
    "accounts": {"label": "Accounts", "hint": "Proformas, tax invoices, RA bills, credit notes, payments; vendor bills and payments to vendors",
                 "perms": dict(quote="V", so="V", vq="V", po="V", vbill="I", vpay="I", proforma="I", invoice="I", cn="I", receipt="I",
                               masters="E", settings_tally="I", letter="I"),
                 "funcs": ["cancel_issued", "see_margins", "all_reports", "settings_tally", "close_period"],
                 "reports": "all"},
    "manager": {"label": "Project Manager", "hint": "Runs projects: plan, material, vendor POs, goods received, challans and draft bills",
                "perms": dict(quote="V", so="E", vq="I", po="I", vbill="V", proforma="V", invoice="E", receipt="V", masters="E", letter="I"),
                "funcs": ["see_margins"], "reports": ["order_book", "order_lines", "order_margin", "order_profit", "purchase_register", "payables", "no_project", "exceptions"]},
    "site": {"label": "Site Engineer", "hint": "Plan, progress, daily site reports and goods receipts, inside Projects. Never sees prices",
             "perms": {}, "funcs": [], "reports": []},
    "design": {"label": "Design Engineer", "hint": "Designs, deliverables and BOQs, inside Design And Pricing. Never sees costs",
               "perms": {}, "funcs": [], "reports": []},
    "viewer": {"label": "Viewer", "hint": "Read-only: documents, dashboard, reports and exports",
               "perms": dict(_V), "funcs": ["see_margins", "all_reports"], "reports": "all"},
}
from types import MappingProxyType

_CUSTOM: MappingProxyType = MappingProxyType({})   # key -> role, from _System/settings (roles); read-only, replaced whole


def set_custom_roles(rows):
    """the team's own roles: the table is built first and then swapped in at once, so a check made at the same moment
    sees either the old roles or the new ones, never none; nothing outside this function can change it"""
    global _CUSTOM
    new = {}
    for r in rows or []:
        if r.get("key") and r["key"] not in BUILTIN:
            new[r["key"]] = MappingProxyType({
                "label": r.get("label") or r["key"], "hint": r.get("hint") or "",
                "perms": MappingProxyType({a: l for a, l in (r.get("perms") or {}).items() if a in AREAS and l in LEVEL}),
                "funcs": tuple(f for f in r.get("funcs") or [] if f in FUNC_KEYS),
                "reports": tuple(r.get("reports") or []), "custom": True})
    _CUSTOM = MappingProxyType(new)


def custom_roles():
    return _CUSTOM


def role_def(k):
    return BUILTIN.get(k) or _CUSTOM.get(k)


def all_roles():
    return [{"key": k, **v, "builtin": True} for k, v in BUILTIN.items()] + \
           [{"key": k, **v, "perms": dict(v["perms"]), "funcs": list(v["funcs"]), "reports": list(v["reports"]), "builtin": False}
            for k, v in _CUSTOM.items()]


ROLES = [(k, v["label"], v["hint"]) for k, v in BUILTIN.items()]     # (kept for older callers)


class _Labels(dict):
    def get(self, k, d=None):
        r = role_def(k)
        return r["label"] if r else d

    def __contains__(self, k):
        return role_def(k) is not None

    def __getitem__(self, k):
        return role_def(k)["label"] if role_def(k) else k

    def __iter__(self):
        return iter([*BUILTIN, *_CUSTOM])

    def __len__(self):
        return len(BUILTIN) + len(_CUSTOM)


ROLE_LABEL = _Labels()


WITHHELD = {"reopen"}      # an Apex Admin has every right of Compass's admin but this one, which is the Owner's (apex/access.py). The mark is "deputy" beside "admin"


def funcs_for(roles):
    out = set()
    for r in roles or []:
        rd = role_def(r)
        if rd:
            out |= set(rd["funcs"])
    return out - WITHHELD if "deputy" in (roles or []) else out


def has(roles, func):
    return func in funcs_for(roles)


def perms_for(roles):
    """Union of the roles' rights -> {area: level letter}."""
    out = {}
    for r in roles or []:
        rd = role_def(r) or {}
        for a, l in (rd.get("perms") or {}).items():
            if LEVEL.get(l, 0) > LEVEL[out.get(a, "")]:
                out[a] = l
    f = funcs_for(roles)
    if "cancel_issued" in f:
        out["cancel"] = "I"
    if "settings_tally" in f:
        out["settings_tally"] = "I"
    if "system" in f:
        out["settings"] = out["users"] = "I"
    return {a: l for a, l in out.items() if a not in modules.off_areas()}


def can(roles, area, level="V"):
    return LEVEL[perms_for(roles).get(area, "")] >= LEVEL[level]


def reports_for(roles, all_keys):
    all_keys = [k for k in all_keys if k not in modules.off_reports()]
    if has(roles, "all_reports"):
        return list(all_keys)
    allowed = set()
    for r in roles or []:
        rd = role_def(r) or {}
        rep = rd.get("reports")
        if rep == "all":
            return list(all_keys)
        allowed |= set(rep or [])
    return [k for k in all_keys if k in allowed]


# segregation of duties: preparing a document and approving the same kind of document in one person
SOD = [("quote", "approve_quote", "prepares and approves quotations"), ("so", "approve_so", "prepares and approves sales orders"),
       ("po", "approve_po", "prepares and approves vendor POs"), ("cn", "approve_cn", "prepares and approves credit notes"),
       ("vbill", "approve_vbill", "books and approves vendor bills"), ("vpay", "approve_pay", "records and approves payments to vendors")]


def sod_conflicts(roles):
    p, f = perms_for(roles), funcs_for(roles)
    return [txt for area, fn, txt in SOD if LEVEL[p.get(area, "")] >= LEVEL["E"] and fn in f]


# ------------------------------------------------------------------ PINs
ITER = 200_000


def hash_pin(pin, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", str(pin).encode(), bytes.fromhex(salt), ITER).hex()
    return {"salt": salt, "hash": h, "iter": ITER}


DUMMY_USER = {"pin": hash_pin("0000")}       # worked once at start: an unknown username costs the same as a wrong PIN


def check_pin(user, pin):
    p = user.get("pin") or {}
    if not p.get("salt") or not p.get("hash"):
        return False
    try:
        salt, n = bytes.fromhex(p["salt"]), int(p.get("iter") or ITER)
    except (TypeError, ValueError):                              # a damaged record lets nobody in
        return False
    if not salt or not 1000 <= n <= 5_000_000:
        return False
    h = hashlib.pbkdf2_hmac("sha256", str(pin).encode(), salt, n).hex()
    return hmac.compare_digest(h, str(p["hash"]))


def valid_pin(pin):
    pin = str(pin or "")
    if not re.fullmatch(r"\d{4,6}", pin):
        return "The PIN must be 4 to 6 digits."
    if len(set(pin)) == 1 or pin in "0123456789" or pin in "9876543210":
        return "Choose a PIN that is harder to guess (not 1111 or 1234)."
    return ""


def initials_of(name):
    parts = [p for p in re.split(r"\s+", (name or "").strip()) if p]
    if not parts:
        return "?"
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else (parts[0][1] if len(parts[0]) > 1 else ""))).upper()


USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,29}$")


def norm_username(x):
    return re.sub(r"\s+", "", str(x or "")).lower()


def username_for(name, taken):
    """First name plus the initial of the last name, lower case: "Nikhil Viswanath" -> nikhil.v (nikhil.v2 if taken)."""
    parts = [re.sub(r"[^a-z0-9]", "", p.lower()) for p in re.split(r"\s+", (name or "").strip())]
    parts = [p for p in parts if p]
    base = (parts[0] + ("." + parts[-1][0] if len(parts) > 1 else "")) if parts else "user"
    base = base[:28] or "user"
    cand, n = base, 2
    while cand in taken:
        cand, n = f"{base}{n}", n + 1
    return cand


def valid_username(x):
    if not USERNAME_RE.match(x or ""):
        return "A username is 2 to 30 characters: letters, digits, dot, dash or underscore (for example nikhil.v)."
    return ""


HERE = threading.local()
APPS = ("compass", "atlas")
APP_LABEL = {"compass": "Apex", "atlas": "Atlas"}


def apps_of(u):
    """v2.17 (C4): which apps the person signs in to. Users from before v2.17 have Apex only."""
    if u.get("apps") is None:
        return ["compass"]
    return [x for x in u["apps"] if x in APPS]                  # an empty list means none


def can_use_compass(u):
    return "compass" in apps_of(u)


def public(u):
    """What the screen may see about a user (never the PIN hash)."""
    return {"id": u["id"], "username": u.get("username", ""), "name": u.get("name", ""), "initials": u.get("initials") or initials_of(u.get("name")),
            "email": u.get("email", ""), "roles": list(u.get("roles") or []), "limit": u.get("limit") or 0,
            "active": u.get("active", True), "pcs": list(u.get("pcs") or []), "has_pin": bool((u.get("pin") or {}).get("hash")),
            "created_at": u.get("created_at", ""), "created_by": u.get("created_by", ""),
            "help_seen": u.get("help_seen") or "", "apps": apps_of(u),
            "role_label": u.get("apex_role") or " + ".join(ROLE_LABEL.get(r, r) for r in (u.get("roles") or [])) or ("Atlas only" if not can_use_compass(u) else "No role")}


class UserStore:
    """_System/users.json, written atomically like every other settings file."""

    def __init__(self, store):
        self.s = store
        self._read = threading.local()                          # .seen: the file as this thread last read it

    def path(self):
        return os.path.join(os.path.dirname(self.s.p("settings")), "users.json")     # _System/users.json

    def load(self):
        p = self.path()
        if not os.path.exists(p):
            self._read.seen = 0
            return []
        try:
            with open(p, encoding="utf-8") as f:
                self._read.seen = os.fstat(f.fileno()).st_mtime_ns
                d = json.load(f)
            return d.get("users", []) if isinstance(d, dict) else []
        except (OSError, ValueError):
            raise RuntimeError("The user list (_System/users.json) cannot be read. If the office network made a copy of it, "
                               "retain the latest one and remove the other.") from None

    def save(self, users):
        """Call with the lock "users" held. A list that changed since it was read is not overwritten, or a person switched off could come back."""
        from .storage import StorageError, atomic_write_json       # fsync, retries when the file is busy, temp file cleaned up
        now_ = os.stat(self.path()).st_mtime_ns if os.path.exists(self.path()) else 0
        seen = getattr(self._read, "seen", None)
        if seen is not None and now_ != seen:
            raise StorageError("The user list was changed at the same time. Try again.")
        self._read.seen = None
        atomic_write_json(self.path(), {"format": 1, "updated_at": datetime.now().isoformat(timespec="seconds"), "users": users})

    def ensure_usernames(self):
        """Users made before v2.11 get a username (first name + initial); saved once."""
        team = self.load()
        if not team or all(u.get("username") for u in team):
            return team
        with self.s.lock("users"):
            return self._ensure()

    def _ensure(self):
        team = self.load()
        taken = {u["username"] for u in team if u.get("username")}
        for u in team:
            if not u.get("username"):
                u["username"] = username_for(u.get("name"), taken)
                taken.add(u["username"])
        self.save(team)
        return team

    def by_username(self, username):
        n = norm_username(username)
        return next((u for u in self.load() if norm_username(u.get("username")) == n), None)

    def get(self, uid):
        return next((u for u in self.load() if u["id"] == uid), None)


# ------------------------------------------------------------------ audit log
def audit_dir(store):
    return os.path.join(os.path.dirname(store.p("settings")), "audit")


def _audit_name(uid):
    """the person's part of an audit file name: always a plain name inside the audit folder"""
    return re.sub(r"[^A-Za-z0-9_\-]", "_", str(uid))[:64] or "unknown"


_AUDIT = threading.Lock()


def audit(store, user, action, area="", ref="", detail=""):
    """Append one line to this person's file for this month. Never raises: the log must not stop the work."""
    try:
        d = audit_dir(store)
        os.makedirs(d, exist_ok=True)
        uid = str((user or {}).get("id") or "unknown")
        p = os.path.join(d, f"{_audit_name(uid)}~{hashlib.sha256(pc_id().encode()).hexdigest()[:6]}-{datetime.now():%Y-%m}.jsonl")      # one file for each PC, so that two PCs never write one
        line = {"t": datetime.now().isoformat(timespec="seconds"), "user": uid, "name": (user or {}).get("name", ""),
                "action": action, "area": area, "ref": str(ref or "")[:120], "detail": str(detail or "")[:300],
                "pc": pc_id()}
        with _AUDIT, open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError as _ex:
        logging.getLogger("compass." + __name__).debug("core/users.py audit: %s", _ex)


def read_audit(store, since="", until="", uid="", limit=2000):
    d = audit_dir(store)
    if not os.path.isdir(d):
        return []
    rows = []
    files = []
    for fn in os.listdir(d):
        if not fn.endswith(".jsonl"):
            continue
        if uid and fn[:-14].split("~")[0] != _audit_name(uid):              # user-2026-07.jsonl is not of user-2
            continue
        ym = fn[-13:-6]                                   # YYYY-MM
        if since and ym < since[:7]:
            continue
        if until and ym > until[:7]:
            continue
        files.append((ym, fn))
    files.sort(reverse=True)                              # newest month first; stop once a whole month is past the limit
    month = None
    for ym, fn in files:
        if ym != month:
            if len(rows) >= limit:
                break
            month = ym
        try:
            with open(os.path.join(d, fn), encoding="utf-8") as f:
                for ln in f:
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    t = r.get("t", "")
                    if (since and t[:10] < since) or (until and t[:10] > until):
                        continue
                    rows.append(r)
        except OSError as _e:
            __import__('core.storage', fromlist=['log_storage']).log_storage(f"core/users.py: {type(_e).__name__}: {_e}")
            continue
    rows.sort(key=lambda r: r.get("t", ""), reverse=True)
    return rows[:limit]


# ------------------------------------------------------------------ this PC
def pc_id():
    here = getattr(HERE, "pc", None)          # in Apex: the window that asked, set by host.py for each request
    if here:
        return here
    """Windows login + computer name: what "Remember me on this PC" is bound to."""
    import getpass
    import platform
    try:
        who = getpass.getuser()
    except Exception:   # noqa
        who = os.environ.get("USERNAME") or os.environ.get("USER") or "user"
    host = os.environ.get("COMPUTERNAME") or platform.node() or "pc"
    return f"{who}@{host}".lower()


class Throttle:
    """Slow down PIN guessing, per username: after 5 incorrect PINs wait 30 s; every further wrong PIN doubles the wait
    (60 s, 120 s ...) up to 1 hour. Kept on this PC (survives a restart of Apex); a right PIN clears it."""
    CAP = 3600

    def __init__(self, path=None):
        self.path = path
        self.lifted = {}
        self.guard = threading.RLock()                          # two guesses at once count as two
        self.fail = {}
        if path:
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                self.fail = {k: (int(v[0]), float(v[1]), float(v[2]) if len(v) > 2 else 0.0) for k, v in raw.items()
                             if isinstance(v, list) and len(v) in (2, 3)}
            except (OSError, ValueError, TypeError):
                self.fail = {}

    def _save(self):
        if not self.path:
            return
        try:
            from .storage import atomic_write_json
            atomic_write_json(self.path, {k: list(v) for k, v in self.fail.items()})
        except Exception as _ex:      # a PC that cannot keep the file still throttles in memory
            logging.getLogger("compass." + __name__).debug("core/users.py _save: %s", _ex)

    def wait_left(self, uid):
        n, until, _at = self.fail.get(uid, (0, 0, 0))
        return max(0, int(until - time.time() + 0.999))

    def bad(self, uid):
        with self.guard:
            n, until, _at = self.fail.get(uid, (0, 0, 0))
            n += 1
            if n >= 5:
                until = time.time() + min(self.CAP, 30 * 2 ** min(n - 5, 12))
            self.fail[uid] = (n, until, time.time())
            self._save()
            return n

    def clear_if_before(self, uid, when):
        """v5.2.3: an Admin unlocked this person (at `when`, seconds since 1970): incorrect PINs typed before that are
        forgotten on this PC too (the lockout is kept per PC, the unlock travels in the shared user list)"""
        with self.guard:
            if not when or self.lifted.get(uid) == when:
                return
            self.lifted[uid] = when                              # each unlock counts once, whatever the clocks of the two PCs say
            if uid in self.fail:
                self.good(uid)

    def good(self, uid):
        with self.guard:
            if self.fail.pop(uid, None) is not None:
                self._save()
