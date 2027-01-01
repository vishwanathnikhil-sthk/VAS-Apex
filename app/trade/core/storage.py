"""
Cloud-sync-safe storage for Apex (formerly Apex / Apex / Apex).

Design (safe for OneDrive / Google Drive / LAN shares):
  * Every quotation is its OWN JSON file named by a random ID  -> two people never write the same file.
  * Every write is ATOMIC: write to a temp file in the same folder, flush+fsync, then os.replace().
    A half-written file can never be picked up by the sync client or by a colleague.
  * Writes/reads RETRY with back-off when Windows / the sync client briefly locks a file.
  * Quote numbers are allocated under a LOCK FILE (O_CREAT|O_EXCL), and the next number is always
    max(counter file, highest number actually present in the quotes folder) + 1, so the series
    self-heals even if a counter file was overwritten by a sync conflict.
  * Cloud "conflict copies" (e.g. 'abc (1).json', 'abc-LAPTOP.json') are detected: same quote ID
    inside -> the newest wins and you are warned. Duplicate quote numbers are flagged in the register.
  * Saving a quote checks its version: if a colleague changed it since you opened it, you are asked
    before overwriting. The previous 5 versions of every quote are kept in /backups.
"""
import hashlib
import json
import logging
import os
import re
import socket
import time
import uuid
import random
import getpass
import threading
import weakref
from contextlib import contextmanager
from datetime import datetime

from . import box as boxes

APP_DIR_NAME = "UNTQuotationDesk"


class StorageError(Exception):
    pass


# v5.2.1: every document id that becomes a file name is checked here, at the lowest layer, so no id can reach
# outside its folder (no "/", "\\", "..", drive letters or empty ids)
ID_RE = re.compile(r"^(?!.*\.\.)[A-Za-z0-9_\-.@]{1,64}$")


def valid_id(did):
    return isinstance(did, str) and bool(ID_RE.match(did)) and did not in (".", "..")


def check_id(did, what="document"):
    if not valid_id(did):
        raise StorageError(f"That {what} reference is not valid. Nothing was read or changed.")
    return did


class ConflictError(StorageError):
    def __init__(self, message, other=None):
        super().__init__(message)
        self.other = other or {}


def _copy(d):
    """a deep copy of a JSON-like document (dicts, lists, plain values): faster than copy.deepcopy"""
    if isinstance(d, dict):
        return {k: _copy(v) for k, v in d.items()}
    if isinstance(d, list):
        return [_copy(v) for v in d]
    return d


LOG = logging.getLogger("compass.storage")


def _log_setup():
    """storage notes go to storage.log in this PC's Apex settings folder (warnings always; debug notes when
    COMPASS_DEBUG is set). Set up once; a PC that cannot write the file still works, the notes go to stderr."""
    root = logging.getLogger("compass")          # every Apex module logs under "compass.*"
    if root.handlers:
        return
    root.setLevel(logging.DEBUG if os.environ.get("COMPASS_DEBUG") else logging.INFO)
    try:
        h = logging.FileHandler(os.path.join(local_config_dir(), "storage.log"), encoding="utf-8", delay=True)
    except OSError:
        h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s", "%Y-%m-%dT%H:%M:%S"))
    root.addHandler(h)
    root.propagate = False


def log_storage(msg, level=logging.WARNING):
    """a storage problem worth knowing about, that must not stop the work"""
    _log_setup()
    LOG.log(level, msg)


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def _sleep(attempt):
    time.sleep(min(1.5, 0.15 * (attempt + 1)) + random.random() * 0.1)   # noqa: S311 - jitter between retries, not security


# ----------------------------------------------------------------- low level file helpers
SCHEMA = 1   # v4.3 (C4 E12): the layout version stamped on every document file; see core/v43.py


def _newer_schema(d):
    try:
        return int(d.get("schema") or 1) > SCHEMA
    except (TypeError, ValueError):
        return False


def atomic_write_json(path, data, retries=12):
    box, rel = boxes.find(path)
    if box:
        return box.write(rel, data)
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f".~{os.path.basename(path)}.{uuid.uuid4().hex[:8]}.tmp")
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    last = None
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(retries):
            try:
                os.replace(tmp, path)
                return
            except PermissionError as e:   # file momentarily locked by sync client / antivirus / Excel
                last = e
                _sleep(attempt)
        raise StorageError(f"Could not save {os.path.basename(path)} - the file is locked "
                           f"(sync client or another program). Please try again. ({last})")
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError as _ex:
                LOG.debug("atomic_write_json: %s", _ex)


def read_json(path, default=None, retries=8):
    box, rel = boxes.find(path)
    if box:
        try:
            d = box.read(rel)
        except ValueError as e:
            if default is not None:
                return default
            raise StorageError(f"Could not read {os.path.basename(path)}: {e}") from e
        return default if d is None else d
    last = None
    for attempt in range(retries):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return default
        except (PermissionError, json.JSONDecodeError, UnicodeDecodeError) as e:
            last = e   # being written / synced right now - wait and retry
            _sleep(attempt)
    if default is not None:
        return default
    raise StorageError(f"Could not read {os.path.basename(path)}: {last}")


def remove_json(path):
    box, rel = boxes.find(path)
    if box:
        box.remove(rel)
    else:
        os.remove(path)


def json_time(path):
    """the time a JSON file was written, or OSError when there is none"""
    box, rel = boxes.find(path)
    if not box:
        return os.path.getmtime(path)
    r = box._one("SELECT mt FROM docs WHERE path = ?", rel)
    if r is None:
        raise FileNotFoundError(path)
    return r[0]


def scan_json(folder):
    """[(name, time, size)] of the JSON files in a folder, each name once"""
    box, rel = boxes.find(folder)
    if box:
        return box.scan(rel)
    out = []
    with os.scandir(folder) as it:
        for e in it:
            if e.name.lower().endswith(".json") and not e.name.startswith(".~"):
                try:
                    st = e.stat()
                except OSError as _e:
                    log_storage(f"{type(_e).__name__}: {_e}")
                    continue
                out.append((e.name, st.st_mtime_ns, st.st_size))
    return out


def age(d):
    """(version, time) of one copy of a document, also of one damaged by hand: copies are always put in order"""
    try:
        v = int(d.get("version") or 0)
    except (TypeError, ValueError):
        v = 0
    return v, str(d.get("updated_at") or "")


class FileLock:
    """Cross-machine lock using an exclusively-created lock file. Stale locks expire.
    v5.2.3: a stale lock is broken only by the one PC holding the side file '<lock>.break', and only if it is still
    stale when looked at again under it - a fresh lock another PC took meanwhile is never removed (_break_stale).
    Release removes the lock only when its token is read back and is ours."""

    def __init__(self, folder, name, timeout=20, stale_after=45):
        os.makedirs(folder, exist_ok=True)
        self.folder = folder
        self.path = os.path.join(folder, re.sub(r"[^A-Za-z0-9_.-]", "_", name) + ".lock")
        self.timeout = timeout
        self.stale_after = stale_after
        self.token = uuid.uuid4().hex

    def _try_create(self):
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        ok = False
        try:
            os.write(fd, json.dumps({"token": self.token, "user": getpass.getuser(), "host": socket.gethostname(),
                                     "time": time.time()}).encode("utf-8"))
            ok = True
        finally:
            os.close(fd)
            if not ok:                                   # a full disk: an empty lock file would keep everybody out for 45 seconds
                try:
                    os.remove(self.path)
                except OSError as _ex:
                    LOG.debug("lock not taken away: %s", _ex)
        FileLock.HELD[self.path] = self.token

    HELD: dict = {}                                  # locks held by this program itself: long work is not a crash

    # test seam: called after a stale lock is first seen, before it is broken (tests pause here to let another PC act)
    _on_stale_seen = None

    def _break_stale(self):
        """Remove a lock that has not been touched for stale_after seconds (its holder crashed or lost the network).
        Only one PC breaks at a time: it must first create the exclusive side file '<lock>.break'. With that held, the
        lock is looked at again, and removed only if it is STILL stale - a fresh lock that another PC took meanwhile
        is never touched. A '.break' file left by a PC that crashed while breaking expires after BREAK_STALE seconds."""
        try:
            st = os.stat(self.path)
        except OSError:
            return False                         # gone already: the caller simply tries to take it
        if time.time() - st.st_mtime <= self.stale_after or self.path in FileLock.HELD:
            return False
        if self._on_stale_seen:
            self._on_stale_seen()
        brk = self.path + ".break"
        try:
            fd = os.open(brk, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            self._expire_break(brk)
            return False                         # another PC is breaking it: wait and try again
        except OSError as e:
            log_storage(f"lock {os.path.basename(self.path)}: cannot create the break file: {e}")
            return False
        try:
            try:
                os.write(fd, self.token.encode("utf-8"))
            finally:
                os.close(fd)
            try:
                st2 = os.stat(self.path)         # looked at again, now that no other PC can break it
            except OSError:
                return False
            if time.time() - st2.st_mtime <= self.stale_after:
                return False                     # a fresh lock: someone else holds it now
            os.remove(self.path)
            log_storage(f"lock {os.path.basename(self.path)}: stale lock removed "
                        f"({int(time.time() - st2.st_mtime)} s old)")
            return True
        except OSError as e:
            log_storage(f"lock {os.path.basename(self.path)}: could not remove the stale lock: {e}")
            return False
        finally:
            try:
                with open(brk, encoding="utf-8") as f:
                    mine = f.read() == self.token        # it may have expired, and another PC may have made its own
                if mine:
                    os.remove(brk)
            except FileNotFoundError:
                pass
            except OSError as e:
                log_storage(f"lock {os.path.basename(self.path)}: could not remove the break file: {e}")

    BREAK_STALE = 15

    def _expire_break(self, brk):
        """a break file older than BREAK_STALE seconds belongs to a PC that crashed while breaking: remove it"""
        try:
            st = os.stat(brk)
            if time.time() - st.st_mtime > self.BREAK_STALE:
                aside = f"{brk}.{self.token[:8]}"
                os.replace(brk, aside)                   # one PC gets it; if it turns out to be a fresh one, it goes back
                if os.stat(aside).st_mtime != st.st_mtime:
                    with open(aside, "rb") as f:
                        words = f.read()
                    try:                                 # made only when there is none: a third PC may have made its own by now
                        fd = os.open(brk, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                        try:
                            os.write(fd, words)
                        finally:
                            os.close(fd)
                    finally:
                        os.remove(aside)
                    return
                os.remove(aside)
                log_storage(f"lock {os.path.basename(self.path)}: an abandoned break file was removed")
        except OSError as e:                     # removed by its owner or another PC meanwhile: nothing to do
            LOG.debug("lock %s: break file already gone (%s)", os.path.basename(self.path), e)

    def acquire(self):
        start = time.monotonic()
        attempt = 0
        while True:
            try:
                self._try_create()
                return self
            except FileExistsError:
                if self._break_stale():
                    continue
            except PermissionError as _ex:
                LOG.debug("acquire: %s", _ex)
            if time.monotonic() - start > self.timeout:
                holder = read_json(self.path, default={}, retries=1) or {}
                raise StorageError(
                    f"The shared data is busy (locked by {holder.get('user', '?')} on "
                    f"{holder.get('host', '?')}). Please try again in a few seconds.")
            _sleep(attempt)
            attempt += 1

    def release(self):
        try:
            for n in range(10):                          # Windows refuses for a moment while a virus guard looks at the file
                data = read_json(self.path, default={}, retries=3) or {}
                if data.get("token") != self.token:
                    return
                try:
                    os.remove(self.path)
                    return
                except FileNotFoundError:
                    return
                except OSError as _ex:
                    LOG.debug("release: %s", _ex)
                    time.sleep(.02 * (n + 1))
        finally:                                         # only now is it no longer ours
            FileLock.HELD.pop(self.path, None)

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *a):
        self.release()


# ----------------------------------------------------------------- local (per-PC) config
def local_config_dir():
    import sys
    if os.environ.get("APPDATA"):                                   # Windows
        base = os.environ["APPDATA"]
    elif sys.platform == "darwin":                                  # macOS
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.path.join(os.path.expanduser("~"), ".config")
    d = os.path.join(base, APP_DIR_NAME)
    os.makedirs(d, exist_ok=True)
    return d


TEST_EDITION = False


def set_edition(test):
    """The TEST build keeps its own settings and its own data folder, so testing can never touch the
    team's shared (OneDrive) folder."""
    global APP_DIR_NAME, TEST_EDITION
    TEST_EDITION = bool(test)
    APP_DIR_NAME = "UNTDocumentDesk-TEST" if test else "UNTQuotationDesk"


def default_data_folder():
    if TEST_EDITION:     # C:\Users\<you>\Documents - the local folder on drive C, not synced
        home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        return os.path.join(home, "Documents", "Apex TEST Data")
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    if not os.path.isdir(docs):
        docs = os.path.expanduser("~")
    return os.path.join(docs, "Apex Data")


class LocalConfig:
    def __init__(self):
        self.path = os.path.join(local_config_dir(), "local.json")
        self.data = read_json(self.path, default={}) or {}
        changed = False
        if not self.data.get("shared_folder"):
            self.data["shared_folder"] = default_data_folder()
            changed = True
        if not self.data.get("user_name"):
            self.data["user_name"] = getpass.getuser()
            changed = True
        if changed:
            self.save()

    def save(self):
        atomic_write_json(self.path, self.data)

    def get(self, k, d=None):
        return self.data.get(k, d)

    def set(self, **kw):
        self.data.update(kw)
        self.save()


# ----------------------------------------------------------------- shared folder layout (v2.1)
# Every category has ONE fixed place. The app's own record files sit in a "_data" sub-folder of
# their category; the files people open (PDFs, attachments, exports) sit next to it.
LAYOUT = {
    "quotes": "1 Quotations/_data",
    "quote_pdf": "1 Quotations/PDF",
    "orders": "2 Sales Orders/_data",
    "order_files": "2 Sales Orders/Attachments",
    "order_pdf": "2 Sales Orders/PDF",
    "vendor_quotes": "3 Purchase/Vendor Quotations/_data",
    "vq_files": "3 Purchase/Vendor Quotations/Documents",
    "purchase": "3 Purchase/Vendor POs/_data",
    "purchase_pdf": "3 Purchase/Vendor POs/PDF",
    "po_files": "3 Purchase/Vendor POs/Attachments",
    "vendor_bills": "3 Purchase/Vendor Bills/_data",
    "vbill_files": "3 Purchase/Vendor Bills/Documents",
    "vendor_payments": "3 Purchase/Vendor Payments/_data",
    "proforma": "4 Proforma Invoices/_data",
    "proforma_pdf": "4 Proforma Invoices/PDF",
    "invoices": "5 Tax Invoices and RA Bills/_data",
    "invoice_pdf": "5 Tax Invoices and RA Bills/PDF",
    "payments": "6 Payments and Receipts/_data",
    "receipt_pdf": "6 Payments and Receipts/PDF",
    "dcs": "2 Sales Orders/Delivery Challans/_data",          # v4.0
    "dc_pdf": "2 Sales Orders/Delivery Challans/PDF",
    "mirs": "2 Sales Orders/Material Inspection Requests/_data",      # 1.2.9
    "mir_pdf": "2 Sales Orders/Material Inspection Requests/PDF",
    "grns": "3 Purchase/Goods Received/_data",
    "grn_pdf": "3 Purchase/Goods Received/PDF",
    "statements": "8 Exports/Customer Statements",
    "v4": "_System/v4",                                        # templates, notes, saved views
    "masters/customers": "7 Masters/Customers",
    "masters/vendors": "7 Masters/Vendors",
    "masters/products": "7 Masters/Products",
    "exports": "8 Exports",
    "settings": "_System/settings",
    "counters": "_System/counters",
    "locks": "_System/locks",
    "backups": "_System/backups",
    "logos": "_System/logos",
    "logs": "_System/logs",                                    # v4.1: error logs from every PC
    "bank": "_System/bank",                                    # v4.3: bank statements for reconciliation
    "archive": "9 Archive",                                    # v4.2: read-only copies of closed financial years
    "conflicts": "_System/conflicts",                          # v4.2: sync conflict copies set aside
    "leads": "0 Leads and Tenders/Leads/_data",                # v4.4
    "tenders": "0 Leads and Tenders/Tenders/_data",
    "tender_files": "0 Leads and Tenders/Tenders/Documents",
    "guarantees": "0 Leads and Tenders/Bank Guarantees/_data",
    "projects": "2 Sales Orders/Project Cost/_data",
    "vendor_debit_notes": "3 Purchase/Debit Notes/_data",
    "dn_pdf": "3 Purchase/Debit Notes/PDF",
    "letters": "10 Letters/_data",                             # v5.2: letters on the letterhead
    "letter_pdf": "10 Letters/PDF",
    "letter_img": "10 Letters/Images",                         # photos used in letters (shared by copies)
}
# v1.x / v2.0 kept everything in flat folders at the top. They are moved into LAYOUT on start.
LEGACY = {"settings": "settings", "counters": "counters", "backups": "backups", "logos": "logos",
          "quotes": "quotes", "orders": "orders", "purchase": "purchase", "proforma": "proforma",
          "invoices": "invoices", "payments": "payments", "masters/customers": "masters/customers",
          "masters/vendors": "masters/vendors", "masters/products": "masters/products", "exports": "exports",
          # early v2.1 test folders
          "3 Vendor POs/_data": "purchase", "3 Vendor POs/PDF": "purchase_pdf"}
DOC_KEYS = {"quotes", "orders", "purchase", "vendor_quotes", "proforma", "invoices", "payments", "vendor_bills", "vendor_payments",
            "dcs", "mirs", "grns", "leads", "tenders", "guarantees", "projects", "vendor_debit_notes", "letters",
            "masters/customers", "masters/vendors", "masters/products"}
# A plain FILE called "settings" at the top stops an old app version (v1.x / v2.0) from starting on this
# folder: it would otherwise create the old flat folders again and number documents from empty counters.
STOPPER = "settings"
STOPPER_TEXT = ("This shared folder was reorganised by Apex v2.1.\r\n"
                "Older versions of the app cannot use it any more - install v2.1 or later.\r\n"
                "Do not delete this file.\r\n")

FOLDER_GUIDE = r"""COMPASS - SHARED DATA FOLDER
============================
Everything the app saves lives here. One place per category:

  1 Quotations\PDF\FY 2026-27\        quotation PDFs, one folder per financial year
  2 Sales Orders\PDF\FY 2026-27\      sales order PDFs
  2 Sales Orders\Attachments\<order>\  the customer's PO document and other files attached to an order
  2 Sales Orders\Delivery Challans\PDF\FY 2026-27\  delivery challan PDFs
  2 Sales Orders\Material Inspection Requests\PDF\FY 2026-27\  inspection request PDFs
  3 Purchase\Goods Received\PDF\FY 2026-27\  goods received notes (material received against our POs)
  3 Purchase\Vendor Quotations\Documents\<VQ no>\  the vendor's own quote files
  3 Purchase\Vendor POs\PDF\FY 2026-27\  our purchase order PDFs
  3 Purchase\Vendor POs\Attachments\<PO no>\  signed PO acceptance and other files
  3 Purchase\Vendor Bills\Documents\<bill ref>\  the vendor's tax invoice (scan or PDF)
  4 Proforma Invoices\PDF\FY 2026-27\  proforma invoice PDFs
  5 Tax Invoices and RA Bills\PDF\FY 2026-27\  tax invoice, RA bill and credit note PDFs
  6 Payments and Receipts\PDF\FY 2026-27\  payment receipts and GST receipt vouchers
  7 Masters\Customers | Vendors | Products   customers, vendors and the product catalogue
  8 Exports\                          CSV / Excel registers you export
  8 Exports\Customer Statements\      statements of account sent to customers
  9 Archive\FY 2025-26\               read-only copy of a closed financial year (documents and registers)
  _System\                            settings, number counters, logos, backups, error logs, bank statements

Each category also has a "_data" folder with one small file per document. The app manages those
files: do not rename, edit or move them, and do not move the folders above. Open, copy or e-mail
the PDFs and attachments freely.

The plain file called "settings" (no extension) stops old versions of the app from using this folder.
Keep it.
"""


def folder_name(text, maxlen=80):
    """A document number as a folder name: VA/SO/26-27/001 -> UNT-SO-26-27-001."""
    s = str(text or "").replace("/", "-").replace("\\", "-")
    s = re.sub(r'[<>:"|?*\x00-\x1f]', "", s).strip(" .")
    return s[:maxlen] or "unnamed"


def fy_folder(fy):
    """'26-27' -> 'FY 2026-27' (other names are kept as they are)."""
    m = re.match(r"^(\d\d)-(\d\d)$", str(fy or ""))
    return f"FY 20{m.group(1)}-{m.group(2)}" if m else (str(fy or "") or "misc")


# ----------------------------------------------------------------- shared store
_NUM_RE_CACHE: dict = {}


PEOPLE: dict = {}          # folder -> {name a user had before: the name now}. Filled from Apex's Users page (host.write_people)
NAMED_BY = ("owner", "created_by", "updated_by", "requested_by")
SIDES = (("customer", "masters/customers"), ("vendor", "masters/vendors"))


# 1.2.6: the documents read from the disk are kept once for each folder, for the windows of everybody. Nobody changes them:
# load_docs gives copies. They go when the last window of the folder is closed.
class _Docs(dict):
    __slots__ = ("__weakref__",)


_DOCS, _DOCS_GUARD = weakref.WeakValueDictionary(), threading.Lock()


def _docs_of(root):
    with _DOCS_GUARD:
        d = _DOCS.get(os.path.abspath(root))
        if d is None:
            d = _DOCS[os.path.abspath(root)] = _Docs()
        return d


_ONCE = threading.local()


@contextmanager
def read_once():
    """For a step that only reads: a list of documents it asks for again is the same list, not copied anew. A step that changes what it read must not use this."""
    _ONCE.kept = {}
    try:
        yield
    finally:
        _ONCE.kept = None


class SharedStore:
    def __init__(self, root, user="user"):
        self.root = root
        self.user = user
        self.host = socket.gethostname()
        self.migration_notes = []
        for rel in LAYOUT.values():
            os.makedirs(os.path.join(root, *rel.split("/")), exist_ok=True)
        self.migrate_legacy()
        self._write_guide()
        self._dcache = _docs_of(root)  # (folder, filename) -> (mtime, size, data)   for the generic collections
        self._seen = {}  # (folder, filename) -> (mtime, size) when this store last looked
        self._lcache = {}  # v4.2: (folder, ...) -> (folder time, when, docs, issues, fingerprint)
        self._names = {}
        self.gen = 0
        self.guard = None  # v4.1: callable(folder, action, new, disk) raising StorageError (period close, read-only)

    # paths: the first part may be a LAYOUT key ("quotes", "masters/customers", "quote_pdf"...)
    def p(self, *parts):
        if parts and parts[0] in LAYOUT:
            parts = tuple(LAYOUT[parts[0]].split("/")) + tuple(parts[1:])
        return os.path.join(self.root, *parts)

    def _write_guide(self):
        try:
            guide = os.path.join(self.root, "READ ME - Folder guide.txt")
            old = ""
            if os.path.exists(guide):
                with open(guide, encoding="utf-8", errors="replace") as f:
                    old = f.read()
            if old.replace("\r\n", "\n") != FOLDER_GUIDE:
                with open(guide, "w", encoding="utf-8", newline="\r\n") as f:
                    f.write(FOLDER_GUIDE)
            stop = os.path.join(self.root, STOPPER)
            if not os.path.exists(stop):
                with open(stop, "w", encoding="utf-8", newline="") as f:
                    f.write(STOPPER_TEXT)
        except OSError as _e:
            log_storage(f"{type(_e).__name__}: {_e}")

    # ---------------- moving an old flat folder (v1.x / v2.0) into the v2.1 layout
    def migrate_legacy(self):
        """Safe to run on every start: moves anything found in the old flat folders into LAYOUT.
        Never overwrites newer data - the losing copy goes to _System/backups/_migrated."""
        self._unretire("_retired_product_list", "masters/products")   # product master restored (v2.4)
        olds = [o for o in list(LEGACY) + ["pdf", "attachments"] if os.path.isdir(self._old(o))]
        if not olds:
            self._tidy_old_dirs()
            return 0
        moved = 0
        with self.lock("migrate-layout", timeout=60):
            for old, key in LEGACY.items():
                if os.path.isdir(self._old(old)):
                    kind = "setting" if key == "settings" else "counter" if key == "counters" else \
                        "doc" if key in DOC_KEYS else "plain"
                    moved += self._merge_tree(self._old(old), self.p(key), kind)
            pdf = self._old("pdf")                     # pdf/26-27/x.pdf -> 1 Quotations/PDF/FY 2026-27/x.pdf
            if os.path.isdir(pdf):
                for fy in os.listdir(pdf):
                    src = os.path.join(pdf, fy)
                    if os.path.isdir(src):
                        moved += self._merge_tree(src, self.p("quote_pdf", fy_folder(fy)), "plain")
                    elif not fy.startswith(".~"):
                        moved += self._merge_tree(pdf, self.p("quote_pdf", "misc"), "plain", only=fy)
            att = self._old("attachments")             # attachments/<order id>/ -> Attachments/<order no>/
            if os.path.isdir(att):
                for oid in os.listdir(att):
                    src = os.path.join(att, oid)
                    if not os.path.isdir(src):
                        continue
                    o = read_json(self.p("orders", f"{oid}.json"), default={}, retries=2) or {}
                    name = o.get("att_folder") or (folder_name(o["doc_no"]) if o.get("doc_no") else oid)
                    moved += self._merge_tree(src, self.p("order_files", name), "plain")
                    if o and not o.get("att_folder"):
                        o["att_folder"] = name
                        atomic_write_json(self.p("orders", f"{oid}.json"), o)
            self._fix_quote_pdf_paths()
            self._tidy_old_dirs()
        if moved:
            self.migration_notes.append(
                f"{moved} file(s) from the old folder layout were moved into the new folders "
                f"(1 Quotations, 2 Sales Orders, ... _System). If this keeps appearing, a colleague is still "
                f"running an older version of the app - update every PC to v2.1.")
        return moved

    def _unretire(self, park_name, key):
        """A feature came back: files parked by _retire return to their folder (newer data is never overwritten)."""
        park = self.p("backups", park_name)
        if os.path.isdir(park):
            self._merge_tree(park, self.p(key), "doc")
            for dirpath, _dirs, _files in os.walk(park, topdown=False):
                try:
                    os.rmdir(dirpath)
                except OSError as e:          # not empty (a file was kept back) - left for the next start
                    LOG.debug("could not remove %s: %s", dirpath, e)

    def _retire(self, rels, park_name):
        """Folders of features that were removed: files are parked in _System/backups, the folder goes."""
        for rel in rels:
            p = self._old(rel)
            if os.path.isdir(p):
                self._merge_tree(p, self.p("backups", park_name), "plain")
                try:
                    os.rmdir(p)
                except OSError as e:
                    LOG.debug("could not remove %s: %s", p, e)

    def _old(self, rel):
        return os.path.join(self.root, *rel.split("/"))

    def _merge_tree(self, src, dst, kind, only=None):
        moved = 0
        for dirpath, _dirs, files in os.walk(src, topdown=False):
            for fn in files:
                if only and fn != only:
                    continue
                s = os.path.join(dirpath, fn)
                if fn.startswith(".~") or fn.endswith(".lock"):
                    try:
                        os.remove(s)
                    except OSError as _e:
                        log_storage(f"{type(_e).__name__}: {_e}")
                    continue
                d = os.path.join(dst, os.path.relpath(s, src))
                os.makedirs(os.path.dirname(d), exist_ok=True)
                try:
                    if not os.path.exists(d):
                        os.replace(s, d)
                    else:
                        self._resolve(s, d, kind)
                    moved += 1
                except OSError as _e:
                    log_storage(f"{type(_e).__name__}: {_e}")  # locked by sync / another program: tried again next start
            if not only:
                try:
                    os.rmdir(dirpath)
                except OSError as _ex:
                    LOG.debug("_merge_tree: %s", _ex)
        return moved

    def _resolve(self, s, d, kind):
        """Both the old and the new place hold this file. Keep the right one, park the other."""
        keep_src = False
        if kind == "doc":
            a, b = read_json(s, default={}, retries=2) or {}, read_json(d, default={}, retries=2) or {}
            keep_src = age(a) > age(b)
        elif kind == "counter":
            a, b = read_json(s, default={}, retries=2) or {}, read_json(d, default={}, retries=2) or {}
            if int(a.get("last", 0)) > int(b.get("last", 0)):
                b["last"] = int(a["last"])
                atomic_write_json(d, b)
        # "setting" and "plain": the copy already in the new layout always wins
        park = self.p("backups", "_migrated", datetime.now().strftime("%Y%m%d-%H%M%S"))
        os.makedirs(park, exist_ok=True)
        loser = d if keep_src else s
        target = os.path.join(park, f"{uuid.uuid4().hex[:6]}-{os.path.basename(loser)}")
        if keep_src:
            os.replace(d, target)
            os.replace(s, d)
        else:
            os.replace(s, target)

    def _fix_quote_pdf_paths(self):
        folder = self.p("quotes")
        for fn in [x[0] for x in scan_json(folder)]:
            if not fn.endswith(".json") or fn.startswith(".~"):
                continue
            full = os.path.join(folder, fn)
            q = read_json(full, default={}, retries=2) or {}
            old = (q.get("pdf") or "").replace("\\", "/")
            m = re.match(r"^pdf/([^/]+)/(.+)$", old)
            if m:
                q["pdf"] = os.path.join(*LAYOUT["quote_pdf"].split("/"), fy_folder(m.group(1)), m.group(2))
                atomic_write_json(full, q)

    def _tidy_old_dirs(self):
        for rel in ["locks", "pdf", "attachments", "masters", "3 Vendor POs", *LEGACY]:
            p = self._old(rel)
            if not os.path.isdir(p):
                continue
            for fn in os.listdir(p):                 # old lock files left by a closed app
                if fn.endswith(".lock"):
                    try:
                        if time.time() - os.path.getmtime(os.path.join(p, fn)) > 60:
                            os.remove(os.path.join(p, fn))
                    except OSError as _e:
                        log_storage(f"{type(_e).__name__}: {_e}")
            for dirpath, _, _ in os.walk(p, topdown=False):
                try:
                    os.rmdir(dirpath)
                except OSError as _ex:
                    LOG.debug("_tidy_old_dirs: %s", _ex)

    def lock(self, name, timeout=20):
        box = boxes.BOXES.get(os.path.abspath(self.root))
        if box:
            return box.lock()
        return FileLock(self.p("locks"), name, timeout=timeout)

    # ---------------- settings
    def _setting_path(self, name):
        """the file of one setting: always inside the settings folder"""
        check_id(name, "setting")
        return self.p("settings", name + ".json")

    def read_setting(self, name, default):
        data = read_json(self._setting_path(name), default=None)
        return default if data is None else data

    def write_setting(self, name, data):
        with self.lock("settings-" + name):
            atomic_write_json(self._setting_path(name), data)

    # ---------------- quotes
    def _safe_path(self, folder, did):
        """the file of one document: the id is checked and the path must stay inside the folder"""
        check_id(did)
        base = os.path.realpath(self.p(folder))
        path = os.path.realpath(os.path.join(base, f"{did}.json"))
        if os.path.normcase(os.path.dirname(path)) != os.path.normcase(base):
            raise StorageError("That document reference is not valid. Nothing was read or changed.")
        return path

    def _drop_conflict_copies(self, folder, did):
        """remove sync conflict copies of this document (e.g. 'abc (1).json'): only files that really hold this id"""
        fp = self.p(folder)
        for fn, _, _ in scan_json(fp):
            if fn == f"{did}.json" or not fn.startswith(did) or not fn.endswith(".json"):
                continue
            full = os.path.join(fp, fn)
            other = read_json(full, default={}, retries=1) or {}
            if other.get("id") == did:
                try:
                    remove_json(full)
                except OSError as e:
                    log_storage(f"could not remove conflict copy {fn}: {e}")

    # v4.2 (C4 G6): a folder listed a moment ago and not changed since (same folder time) is not listed again: typing in
    # Search, or one screen asking for the same list twice, costs nothing. Older than LIST_REUSE_S, or after a save from
    # this PC, it is listed afresh. "gen" goes up whenever a listing finds a change, so derived results can be kept.
    LIST_REUSE_S = 4.0

    def _listing(self, key, folder, scan):
        """the kept listing of a folder, read again when the folder changed; bumps `gen` when a document changed"""
        box, rel = boxes.find(self.p(folder))
        try:
            dm = box.state(rel) if box else os.stat(self.p(folder)).st_mtime_ns
        except OSError:
            dm = None
        c = self._lcache.get(key)
        now = time.time()
        if not (c and c[0] == dm and now - c[1] < self.LIST_REUSE_S):
            docs, issues = scan()
            seen = lambda d: self._seen.get((folder, d.get("_file")), (0, 0))      # noqa: E731 - the file's own time and size: a status or PDF noted without a new version is a change too
            fp = tuple(sorted((str(d.get("id")), d.get("version", 0), str(d.get("updated_at", "")), str(d.get("status") or ""), d.get("_file", ""), *seen(d)) for d in docs))
            # the same folder is also listed under another label: when that one saw the same files, nothing has changed
            if fp != c[4] if c else not any(k[0] == folder and v[4] == fp for k, v in list(self._lcache.items())):
                self.gen += 1
            c = self._lcache[key] = (dm, now, docs, issues, fp)
        return c

    def _changed(self, folder):
        for k in [k for k in self._lcache if k[0] == folder]:
            del self._lcache[k]
        self.gen += 1

    # v5.2.2: quotations are kept by the same engine as every other document (one place for the version check, the
    # guard for closed periods and the read-only switch, backups, sync conflict copies and duplicate numbers).
    # They note their own status history (api/quotes.py), so the engine does not add one when they are saved.
    def load_all_quotes(self):
        return self.load_docs("quotes", "quote_no", "quotation")

    def get_quote(self, qid):
        return self.get_doc("quotes", qid)

    def save_quote(self, q, expected_version=None, force=False):
        return self.save_doc("quotes", q, expected_version, force, "quotation", status_history=False)

    def touch_quote(self, qid, **fields):
        """Update bookkeeping fields (e.g. PDF path) WITHOUT changing the version, so an open
        editor does not see a false 'changed by a colleague' conflict."""
        return self.touch_doc("quotes", qid, **fields)

    def delete_quote(self, qid):
        self.delete_doc("quotes", qid)

    def _backup(self, q, tag="v"):
        folder = self.p("backups", check_id(q["id"]))
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            atomic_write_json(os.path.join(folder, f"{stamp}-{tag}{q.get('version', 0)}.json"), q)
            files = sorted(f for f in os.listdir(folder) if f.endswith(".json"))
            for f in files[:-5]:
                os.remove(os.path.join(folder, f))
        except (OSError, StorageError) as _e:
            log_storage(f"{type(_e).__name__}: {_e}")

    # ---------------- numbering
    @staticmethod
    def _num_regex(prefix, fy):
        key = (prefix, fy)
        if key not in _NUM_RE_CACHE:
            _NUM_RE_CACHE[key] = re.compile("^" + re.escape(f"{prefix}/{fy}/") + r"(\d+)$")
        return _NUM_RE_CACHE[key]

    @staticmethod
    def _counter_key(raw):
        """The counter's file name. Two series whose names differ only in a sign, such as VA/A and VA-A, get files of their own."""
        key = re.sub(r"[^A-Za-z0-9]", "_", raw)
        return key if key == raw else f"{key}_{hashlib.sha256(raw.encode()).hexdigest()[:8]}"

    def _counted(self, raw, folder=None):
        """The last number a counter gave, or None when there is no counter yet. A damaged counter stops the numbering, so no number is given twice."""
        key, old = self._counter_key(raw), re.sub(r"[^A-Za-z0-9]", "_", raw)      # and the name this file had before
        for k in dict.fromkeys((key, old)):
            c = read_json(self.p("counters", k + ".json"), default=None)
            if c is None:
                continue
            try:
                return int(c["last"])
            except (KeyError, TypeError, ValueError):
                raise StorageError(f"The number counter {k}.json is damaged, so no number was assigned. Restore it from a backup, or contact support.") from None
        if any("Unreadable" in i for k, v in self._lcache.items() if folder in (None, k[0]) for i in v[3]):
            raise StorageError("A document cannot be read, and there is no counter for this series yet, so no number was assigned. Check the list for the damaged file first.")
        return None

    def allocate_number(self, prefix, fy, width=3):
        key = self._counter_key(f"{prefix}_{fy}")
        cpath = self.p("counters", key + ".json")
        with self.lock("counter-" + key, timeout=30):
            quotes = self.load_all_quotes()[0]                    # read first: only then is it known whether one of them is damaged
            last = self._counted(f"{prefix}_{fy}", "quotes") or 0
            rx = self._num_regex(prefix, fy)
            for q in quotes:
                m = rx.match(q.get("base_no") or "")
                if m:
                    last = max(last, int(m.group(1)))
            nxt = last + 1
            atomic_write_json(cpath, {"prefix": prefix, "fy": fy, "last": nxt,
                                      "updated_by": self.user, "host": self.host, "updated_at": now_iso()})
        return f"{prefix}/{fy}/{nxt:0{width}d}"


    # ================================================================= generic document collections
    # Every collection (sales orders, vendor POs, invoices, masters...) uses the same rules as quotations:
    # one JSON file per record, atomic writes, version check, last 5 versions in /backups, sync-copy detection.
    def load_docs(self, folder, num_key="doc_no", label="document"):
        key = (folder, num_key, label)
        c = self._listing(key, folder, lambda: self._scan_docs(*key))
        once = getattr(_ONCE, "kept", None)
        had = once.get((self, key)) if once is not None else None
        if had and had[0] is c:
            return list(had[1]), list(c[3])
        old = {} if folder.startswith("masters/") else self.renamed()
        docs = [self._named(folder, _copy(d), old) for d in c[2]]        # callers can never change the cached copies
        if once is not None:
            once[(self, key)] = (c, docs)
        return list(docs), list(c[3])

    # 1.0.9: a customer, vendor or user who is renamed. A paper that has gone out keeps the name printed on it. Lists,
    # ledgers and reports show the name of today, so the records before and after the change stay together.
    def renamed(self):
        """{"customer": {key of a name it had: its name now}, "vendor": {...}}"""
        out = {}
        for side, folder in SIDES:
            c = self._listing((folder, None, "record"), folder, lambda f=folder: self._scan_docs(f, None, "record"))
            kept = self._names.get(side)
            if not kept or kept[0] != c[4]:
                from core.masters import customer_key
                holds = {customer_key(r.get("name")): r["id"] for r in c[2]}      # a name that belongs to another record today is that record's
                kept = self._names[side] = (c[4], {k: r["name"] for r in c[2] for k in map(customer_key, [r["name"], *r["former"]] if r.get("former") else []) if k and holds.get(k, r["id"]) == r["id"]}
                                                 | {"id:" + r["id"]: r["name"] for r in c[2] if r.get("former")})      # a document that points at the record is that record's, whoever has the old name now
            out[side] = kept[1]
        return out

    def person_now(self, name):
        return PEOPLE.get(os.path.abspath(self.root), {}).get(name, name)

    def name_now(self, side, name, record=""):
        from core.masters import customer_key
        old = self.renamed()[side]
        return (old.get(f"id:{record}") or old.get(customer_key(name), name)) if name else name

    def _named(self, folder, d, old=None):
        if folder.startswith("masters/"):
            return d
        old = self.renamed() if old is None else old
        if old["customer"] or old["vendor"]:
            from core.masters import customer_key
            for side in ("customer", "vendor"):
                p = d.get(side)
                if old[side] and isinstance(p, dict) and p.get("name"):
                    p["name"] = old[side].get(f"id:{p.get('master_id')}") or old[side].get(customer_key(p["name"]), p["name"])
            if folder == "leads" and d.get("company"):
                d["company"] = old["customer"].get(customer_key(d["company"]), d["company"])
        people = PEOPLE.get(os.path.abspath(self.root))
        if people:
            for f in NAMED_BY:
                if d.get(f) in people:
                    d[f] = people[d[f]]
        return d

    def notice(self, folder, num_key=None, label="document"):
        """v5.2.5: notice any change in a folder (`gen` moves on) without copying its documents: for callers that ask
        only whether what they keep is still right, on every key typed"""
        key = next((k for k in list(self._lcache) if k[0] == folder), (folder, num_key, label))      # the listing somebody asked for already
        self._listing(key, folder, lambda: self._scan_docs(*key))

    def notice_all(self):
        """v5.2.5: notice a change by anyone, on any PC, to any document or setting. Called before anything kept between
        calls is shown (My desk, dashboard, reports, search): without it a colleague's save was not seen there."""
        for f in sorted(DOC_KEYS):
            self.notice(f)
        try:
            fp = tuple(sorted(x[:2] for x in scan_json(self.p("settings"))))
        except OSError:
            fp = ()
        if fp != getattr(self, "_settings_fp", fp):
            self.gen += 1
        self._settings_fp = fp

    def _scan_docs(self, folder, num_key="doc_no", label="document"):
        """Returns (docs, issues) for one collection folder (e.g. 'orders', 'masters/customers')."""
        path = self.p(folder)
        os.makedirs(path, exist_ok=True)
        by_id, issues, seen_files = {}, [], set()
        for fn, mt, size in scan_json(path):               # one pass: names with their sizes and times (v5.2.5)
            full = os.path.join(path, fn)
            seen_files.add(fn)
            ck = (folder, fn)
            self._seen[ck] = (mt, size)
            c = self._dcache.get(ck)
            if c and c[0] == mt and c[1] == size:
                d = c[2]
            else:
                d = read_json(full, default={}, retries=4)
                if not d or "id" not in d:
                    issues.append(f"Unreadable {label} file skipped: {folder}/{fn}")
                    continue
                if _newer_schema(d):
                    issues.append(f"{folder}/{fn} was saved by a newer Apex (data layout {d.get('schema')}); "
                                  "it is not shown here. Install the newer version.")
                    continue
                self._dcache[ck] = (mt, size, d)
            d = dict(d)
            d["_file"] = fn
            did = d["id"]
            if did in by_id:
                other = by_id[did]
                newer = d if age(d) > age(other) else other
                issues.append(f"Sync conflict copy found for {label} {d.get(num_key) or did}: '{fn}' and "
                              f"'{other['_file']}'. Using the newer one; open and re-save it to clean up.")
                newer["_conflict_copy"] = True
                by_id[did] = newer
            else:
                by_id[did] = d
                if fn != f"{did}.json":
                    d["_conflict_copy"] = True
        for kept in (self._dcache, self._seen):                   # list(): another window may add to it at this moment
            for ck in [k for k in list(kept) if k[0] == folder and k[1] not in seen_files]:
                kept.pop(ck, None)
        docs = list(by_id.values())
        if num_key:
            seen = {}
            for d in docs:
                key = d.get(num_key)
                if not key:
                    continue
                if key in seen:
                    d["_duplicate_no"] = True
                    seen[key]["_duplicate_no"] = True
                    issues.append(f"Duplicate {label} number {key} (by {seen[key].get('created_by', '?')} and "
                                  f"{d.get('created_by', '?')}). Renumber one of them.")
                else:
                    seen[key] = d
        return docs, issues

    def get_doc(self, folder, did):
        if not valid_id(did):
            return None
        d = read_json(self._safe_path(folder, did), default=None)
        if d is None:
            for x in self.load_docs(folder, None)[0]:
                if x["id"] == did:
                    return x
        return self._named(folder, d) if d and folder in ("leads", "tenders", "guarantees") else d      # records that are never sent out

    def _status_hist(self, disk, d, note=""):
        """who changed the status and when, kept on every document (v2.13; quotations keep theirs in main.py)"""
        old, new = (disk or {}).get("status") or "", d.get("status") or ""
        if not new or old == new:
            return
        hist = list(d.get("status_history") or (disk or {}).get("status_history") or [])
        if hist and hist[-1].get("status") == new and hist[-1].get("from", "") == old:
            return                                    # already noted by the caller
        e = {"status": new, "from": old, "by": self.user, "at": now_iso()}
        if note:
            e["note"] = note
        hist.append(e)
        d["status_history"] = hist[-50:]
        d["status_by"], d["status_at"] = e["by"], e["at"]

    def save_doc(self, folder, d, expected_version=None, force=False, label="document", status_history=True):
        given, d = d, dict(d)                                     # the caller's copy changes only when the file is written
        did = d.get("id") or uuid.uuid4().hex
        d["id"] = did
        path = self._safe_path(folder, did)
        with self.lock(f"{folder.replace('/', '-')}-{did}"):
            disk = read_json(path, default=None)
            if disk is None and not force and expected_version:
                raise ConflictError(f"This {label} was deleted by another user after you opened it. Copy the required details into a new one.", other={})
            if disk and not force and expected_version is not None and disk.get("version", 0) > expected_version:
                raise ConflictError(
                    f"This {label} was changed by {disk.get('updated_by', 'someone')} at "
                    f"{disk.get('updated_at', '?')} after you opened it.", other=disk)
            if self.guard:
                self.guard(folder, "save", d, disk)
            if disk:
                self._backup(disk)
            if (disk or {}).get("cancel_request"):                  # a request to cancel is made and answered by its own steps only
                d["cancel_request"] = disk["cancel_request"]
            else:
                d.pop("cancel_request", None)
            if disk:                                                # so are the print options of a saved document: a screen opened before they changed does not bring back the old ones
                d.pop("parts", None)
                if "parts" in disk:
                    d["parts"] = disk["parts"]
            for k, most in (("status_history", 50), ("approval_log", 30)):           # the record of who did what only grows: a changed or shortened one is not taken
                was, sent = (disk or {}).get(k) or [], d.get(k)
                sent = [x for x in sent if isinstance(x, dict)] if isinstance(sent, list) else []
                gone = next((n for n in (range(3) if len(was) >= most else (0,)) if sent[:len(was) - n] == was[n:]), None)      # a full one loses its oldest entry for each new one, and no step adds more than two
                if gone is None or gone and len(sent) < most or any(x.get("by") != self.user for x in sent[len(was) - gone:]):
                    sent = was
                if sent or k in d:
                    d[k] = sent
            if disk and (disk.get("status") or "") == (d.get("status") or ""):
                for k in ("status_by", "status_at"):
                    if k in disk:
                        d[k] = disk[k]
            if status_history:
                self._status_hist(disk, d)
            # who made a document, when, and in which layout is known here: what a screen sends for these is not used
            d["schema"] = max(SCHEMA, int((disk or {}).get("schema") or 1))
            for k in ("created_at", "created_by", "created_uid"):
                if disk and k in disk:
                    d[k] = disk[k]
            if not disk:
                d.update(created_at=now_iso(), created_by=self.user)
            d["version"] = (disk.get("version", 0) if disk else 0) + 1
            d["updated_at"] = now_iso()
            d["updated_by"] = self.user
            d.setdefault("created_at", d["updated_at"])
            d.setdefault("created_by", self.user)
            clean = {k: v for k, v in d.items() if not k.startswith("_") and k != "font_defaults"}
            atomic_write_json(path, clean)
            given.update(d)
            self._changed(folder)
            self._drop_conflict_copies(folder, did)
        return clean

    def touch_doc(self, folder, did, **fields):
        path = self._safe_path(folder, did)
        with self.lock(f"{folder.replace('/', '-')}-{did}"):
            disk = read_json(path, default=None)
            if not disk:
                return None
            if self.guard:
                self.guard(folder, "touch", fields, disk)
            before = dict(disk)
            disk.update(fields)
            if "status" in fields:          # a status set by touch (e.g. "Revised") is kept in the history like any other
                self._status_hist(before, disk, fields.get("cancel_reason") or fields.get("reason") or "")
            disk["touched"] = int(before.get("touched") or 0) + 1      # version stays, so an open screen can still save; the accounts see from this that something changed
            atomic_write_json(path, disk)
            self._changed(folder)
            return disk

    def delete_doc(self, folder, did):
        path = self._safe_path(folder, did)
        with self.lock(f"{folder.replace('/', '-')}-{did}"):
            disk = read_json(path, default=None)
            if disk and self.guard:
                self.guard(folder, "delete", None, disk)
            if disk:
                self._backup(disk, tag="deleted")
                remove_json(path)
                self._changed(folder)

    # ---------------- user-defined number series (core/series.py)
    def allocate_series(self, series, entity_id, doc_type, doc_date, existing_numbers):
        """existing_numbers: callable() -> iterable of document numbers already saved for this series.
        Returns the new number. Never reuses a number that exists in the folders, even if the counter
        file lost a sync race."""
        from core import series as S
        d = S._parse_date(doc_date)
        per_entity = "{ENT}" in (series.get("pattern") or "")
        raw = f"series_{series['id']}_{S.period_key(series, d)}_{entity_id if per_entity else 'ALL'}"
        key = self._counter_key(raw)
        cpath = self.p("counters", key + ".json")
        with self.lock("counter-" + key, timeout=30):
            rx, have = S.number_regex(series, entity_id, doc_type, d), list(existing_numbers())
            last = max(self._counted(raw) or 0, S._whole(series.get("start"), 1) - 1)
            for no in have:
                m = rx.match(no or "")
                if m:
                    last = max(last, int(m.group(1)))
            nxt = last + 1
            number = S.render(series, entity_id, doc_type, d, nxt)
            atomic_write_json(cpath, {"series": series["id"], "period": S.period_key(series, d), "entity": entity_id,
                                      "last": nxt, "last_number": number, "updated_by": self.user,
                                      "host": self.host, "updated_at": now_iso()})
        return number

    def series_last_used(self, series, entity_id, doc_type, doc_date, existing_numbers):
        from core import series as S
        d = S._parse_date(doc_date)
        rx = S.number_regex(series, entity_id, doc_type, d)
        used = []
        for no in existing_numbers():
            m = rx.match(no or "")
            if m:
                used.append(int(m.group(1)))
        return used
