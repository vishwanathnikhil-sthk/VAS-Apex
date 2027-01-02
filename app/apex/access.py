"""Who may do what (E5), sign-in and sessions (F3). Every page names one right; the server checks it, not the menu."""
import hashlib
import re
import secrets
import threading
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from werkzeug.security import check_password_hash, generate_password_hash

from .db import Problem, log, now, tx

ROLES = ["Owner", "Admin", "Sales", "Design Engineer", "Project Manager", "Site Engineer", "Accountant"]
ROLE_NOTES = {
    "Owner": "Approves documents, views all figures, sets limits and reopens closed periods",
    "Admin": "Administers users, settings and backups, and approves documents. Cannot set limits, reopen closed periods or change an Owner",
    "Sales": "Customers, enquiries, quotations and variation orders",
    "Design Engineer": "Designs, deliverables and BOQs. Costs and margins are not visible to this role",
    "Project Manager": "Runs projects: plan, material, orders to vendors, progress and draft bills",
    "Site Engineer": "Tasks, daily site reports, measurements, receipts and snags. Prices are not visible to this role",
    "Accountant": "Vendor bills, invoices, receipts, payments and the accounts",
}
_ALL = set(ROLES)
RIGHTS = {
    "home": _ALL,
    "opps.view": _ALL - {"Site Engineer", "Accountant"},
    "opps.edit": {"Owner", "Admin", "Sales"},
    "design.view": _ALL - {"Site Engineer", "Accountant"},
    "design.edit": _ALL - {"Site Engineer", "Accountant"},
    "design.approve": {"Owner", "Admin", "Project Manager", "Design Engineer"},
    "boq.freeze": {"Owner", "Admin", "Project Manager"},
    "rfq.view": {"Owner", "Admin", "Sales", "Project Manager"},
    "rfq.edit": {"Owner", "Admin", "Sales", "Project Manager"},
    "margin.view": {"Owner", "Admin", "Sales", "Project Manager"},
    "margin.decide": {"Owner", "Admin"},
    "request.view": _ALL - {"Design Engineer"},
    "request.add": _ALL - {"Design Engineer"},
    "request.approve": {"Owner", "Admin", "Project Manager"},
    "stores.view": _ALL - {"Sales", "Design Engineer"},
    "stores.edit": {"Owner", "Admin", "Project Manager", "Site Engineer"},
    "people.edit": {"Owner", "Admin", "Project Manager", "Site Engineer"},
    "rates.view": {"Owner", "Admin", "Accountant"},
    "recover.edit": {"Owner", "Admin", "Project Manager", "Accountant"},
    "ready.view": {"Owner", "Admin", "Project Manager", "Accountant"},
    "tally.edit": {"Owner", "Admin", "Accountant"},
    "checks.decide": {"Owner", "Admin", "Accountant"},
    "kpis.view": {"Owner", "Admin", "Project Manager", "Accountant", "Sales"},
    "process.edit": {"Owner", "Admin"},
    "team.view": {"Owner", "Admin", "Project Manager"},
    "customers.view": _ALL - {"Design Engineer", "Site Engineer"},
    "customers.edit": {"Owner", "Admin", "Sales", "Accountant"},
    "items.view": {"Owner", "Admin", "Sales", "Project Manager"},
    "items.edit": {"Owner", "Admin", "Sales"},
    "enquiries.view": {"Owner", "Admin", "Sales", "Project Manager"},
    "enquiries.edit": {"Owner", "Admin", "Sales"},
    "quotes.view": _ALL - {"Design Engineer", "Site Engineer"},
    "quotes.edit": {"Owner", "Admin", "Sales"},
    "quotes.approve": {"Owner", "Admin"},
    "quotes.reopen": {"Owner"},
    "cost.view": {"Owner", "Admin", "Sales", "Project Manager"},
    "money.view": _ALL - {"Design Engineer", "Site Engineer"},
    "projects.view": _ALL,
    "projects.edit": {"Owner", "Admin", "Project Manager"},
    "plan.view": _ALL,
    "plan.edit": {"Owner", "Admin", "Project Manager"},
    "site.edit": {"Owner", "Admin", "Project Manager", "Site Engineer"},
    "changes.view": _ALL - {"Design Engineer", "Site Engineer"},
    "changes.edit": {"Owner", "Admin", "Sales", "Project Manager"},
    "changes.approve": {"Owner", "Admin"},
    "buy.view": {"Owner", "Admin", "Project Manager", "Accountant"},
    "orders.view": {"Owner", "Admin", "Project Manager", "Accountant", "Site Engineer"},
    "buy.edit": {"Owner", "Admin", "Project Manager"},
    "buy.approve": {"Owner", "Admin"},
    "buy.receive": {"Owner", "Admin", "Project Manager", "Site Engineer"},
    "vendors.edit": {"Owner", "Admin", "Project Manager", "Accountant"},
    "vbills.edit": {"Owner", "Admin", "Accountant"},
    "bills.view": _ALL - {"Design Engineer", "Site Engineer"},
    "bills.draft": {"Owner", "Admin", "Project Manager", "Accountant"},
    "bills.edit": {"Owner", "Admin", "Accountant"},
    "pay.edit": {"Owner", "Admin", "Accountant"},
    "pay.approve": {"Owner", "Admin"},
    "expense.view": _ALL - {"Design Engineer", "Sales"},
    "expense.add": _ALL - {"Design Engineer", "Sales"},
    "expense.approve": {"Owner", "Admin", "Project Manager"},
    "books.view": {"Owner", "Admin", "Accountant"},
    "books.edit": {"Owner", "Admin", "Accountant"},
    "books.reopen": {"Owner"},
    "users.edit": {"Owner", "Admin"},
    "pcs.edit": {"Owner", "Admin"},
    "settings.edit": {"Owner", "Admin"},
    "system.view": {"Owner", "Admin"},
}
MAX_FAILS, LOCK_MINUTES, MIN_PASSWORD, SESSION_HOURS = 5, 15, 10, 12
_DUMMY = generate_password_hash("no such person")
WRONG = "That username and password do not match."


def can(user, right):
    return bool(user) and user["role"] in RIGHTS[right]


def own_page(address):
    """The address when it is a page of Apex itself, else the first page. Nothing outside can be reached by a prepared link."""
    try:
        to = urlsplit(address)
        own = address.startswith("/") and not address.startswith("//") and "\\" not in address and address.isprintable() and not to.scheme and not to.netloc
    except ValueError:
        own = False
    return address if own else "/"


def check_password_rules(pw, username=""):
    if len(pw) < MIN_PASSWORD:
        raise Problem(f"Use at least {MIN_PASSWORD} characters. A combination of three or four words is recommended.")
    if len(pw) > 200:
        raise Problem("That password is too long. Use fewer than 200 characters.")
    if username and username.lower() in pw.lower():
        raise Problem("The password must not contain your username.")
    if len(set(pw)) < 5:
        raise Problem("The password is too repetitive. Use a wider mix of characters.")


def add_user(con, by, username, name, role, pw, must_change=True):
    username, name = username.strip(), name.strip()
    if not re.fullmatch(r"[._]*[A-Za-z0-9][A-Za-z0-9._]*", username) or len(username) > 40:
        raise Problem("Username: use letters, numbers, dots and underscores only.")
    if not name:
        raise Problem("Enter the person's name.")
    if role not in ROLES:
        raise Problem("Choose a role from the list.")
    check_password_rules(pw, username)
    if con.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        raise Problem(f"The username {username} is already taken.")
    uid = con.execute("INSERT INTO users (username, name, role, pw_hash, must_change, created_at) VALUES (?,?,?,?,?,?)",
                      (username, name[:80], role, generate_password_hash(pw), int(must_change), now())).lastrowid
    log(con, by, "user", uid, "Added", f"{name}, {role}")
    return uid


def set_password(con, by, user, pw, must_change):
    check_password_rules(pw, user["username"])
    con.execute("UPDATE users SET pw_hash = ?, must_change = ?, fails = 0, locked_until = '' WHERE id = ?",
                (generate_password_hash(pw), int(must_change), user["id"]))
    con.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
    log(con, by, "user", user["id"], "Password reset" if must_change else "Password changed")


def mark(token):
    """What the records hold of a sign-in. A copy of the records cannot be used to come in."""
    return hashlib.sha256(str(token or "").encode()).hexdigest()


_NOBODY_GUARD = threading.Lock()
_NOBODY: dict = {}                                     # usernames that do not exist: they are made to wait like the others, so the answer gives nothing away


def _nobody(name):
    """Counts a wrong try for a username that does not exist. True while it has to wait."""
    t = datetime.now()
    with _NOBODY_GUARD:
        n, until = _NOBODY.get(name, (0, t))
        if n >= MAX_FAILS and until > t:
            return True
        if len(_NOBODY) > 2000 and name not in _NOBODY:            # room for one more: the ones whose wait is over, else the oldest
            for x in [x for x, (_, end) in _NOBODY.items() if end <= t] or sorted(_NOBODY, key=lambda x: _NOBODY[x][1])[:200]:
                del _NOBODY[x]
        n = 1 if n >= MAX_FAILS else n + 1
        _NOBODY[name] = (n, t + timedelta(minutes=LOCK_MINUTES))
    return False


def sign_in(con, username, pw):
    """Returns a new session token. The message never says whether the username exists."""
    name, wait = username.strip()[:80], f"Too many unsuccessful attempts. Wait {LOCK_MINUTES} minutes, or ask an Admin to reset the password."
    pw = pw if len(pw) <= 200 else ""                       # nobody has a longer one, and working on it would only tire the PC
    u = con.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()
    if not u:
        if _nobody(name.lower()):
            raise Problem(wait)
        check_password_hash(_DUMMY, pw)
        raise Problem(WRONG)
    if u["locked_until"] > now():
        raise Problem(wait)
    ok = check_password_hash(u["pw_hash"], pw) and u["active"]
    with tx(con):
        u = con.execute("SELECT * FROM users WHERE id = ?", (u["id"],)).fetchone()      # tries made at the same moment are all counted
        if u["locked_until"] > now():
            raise Problem(wait)
        if not ok:
            fails = u["fails"] + 1
            lock = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).isoformat(timespec="seconds") if fails >= MAX_FAILS else ""
            con.execute("UPDATE users SET fails = ?, locked_until = ? WHERE id = ?", (0 if lock else fails, lock, u["id"]))
            log(con, None, "user", u["id"], "Locked after incorrect passwords" if lock else "Incorrect password")
        else:
            con.execute("UPDATE users SET fails = 0, locked_until = '', last_seen = ? WHERE id = ?", (now(), u["id"]))
            token = secrets.token_urlsafe(32)
            con.execute("INSERT INTO sessions VALUES (?,?,?,?,?)", (mark(token), u["id"], secrets.token_urlsafe(24), now(), now()))
            old = (datetime.now() - timedelta(hours=SESSION_HOURS)).isoformat(timespec="seconds")
            con.execute("DELETE FROM sessions WHERE created_at < ?", (old,))
            log(con, u, "user", u["id"], "Signed in")
    if not ok:
        raise Problem(WRONG)
    return token


def session_user(con, token, idle_minutes):
    """(user, session) for a live session, else (None, None). A user switched off is out at once (F3)."""
    if not token:
        return None, None
    token = mark(token)
    s = con.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
    if not s:
        return None, None
    t = datetime.now()
    if (t - datetime.fromisoformat(s["seen_at"]) > timedelta(minutes=idle_minutes)
            or t - datetime.fromisoformat(s["created_at"]) > timedelta(hours=SESSION_HOURS)):
        con.execute("DELETE FROM sessions WHERE token = ?", (token,))
        return None, None
    u = con.execute("SELECT * FROM users WHERE id = ? AND active = 1", (s["user_id"],)).fetchone()
    if not u:
        return None, None
    if (t - datetime.fromisoformat(s["seen_at"])).total_seconds() > 60:
        con.execute("UPDATE sessions SET seen_at = ? WHERE token = ?", (now(), token))
    return u, s
