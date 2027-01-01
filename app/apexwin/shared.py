"""The records in a OneDrive folder that every PC has, with no main PC.

A database must not be worked in while OneDrive copies it: two PCs would damage it, or one would lose its work. So the PCs take turns:
  * One PC at a time has the records open, in its own folder. The others on the office network join it over the link, as with a main PC.
  * What it saves is sent to the OneDrive folder every few minutes and when it closes: one whole, checked, packed file, and each PDF and paper.
  * When it closes, the next PC takes the latest file from there and goes on.
As in Compass, no two PCs ever write the same file, every file is put in place whole, and a file that is held for a moment is tried again.

In the folder:
  Apex Office.json     which office this is, and the secret that lets its PCs in
  Turns/<pc>.json      written by that PC only: its last turn, which files it sent, and from which file it went on
  Records/*.zip        the newest records
  files, business      photos, papers and PDFs, as on the PC
  Backups              one a day, which Restore a backup can read
  Set Aside            work of a PC whose turn was taken by another before it was sent. Nothing is ever merged or thrown away by itself
"""
import contextlib
import hashlib
import hmac
import json
import logging
import os
import random
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import zipfile
import zlib
from datetime import UTC, datetime
from pathlib import Path

from apex import TEST, __version__, backup, db, files, link
from apex.db import Problem

LOG = logging.getLogger("apex.shared")
CARD, GUIDE = "Apex Office.json", "READ ME - Apex records.txt"
EVERY, RARELY, BEAT, KEPT = 180, 900, 300, 10         # seconds between two sendings, the same for large records, between two signs of life, and files kept
PC, PACK = re.compile(r"[0-9a-f]{16}"), re.compile(r"apex-\d{6,}-\d{6,}-[0-9a-f]{16}\.zip")      # the key of a PC, and the name of a file in Records
ARRIVE = 180                                          # seconds to wait for a file that OneDrive is still bringing
QUIET = {"users": {"fails", "locked_until", "last_seen"}, "pcs": {"seen_at"}}      # who looked in is not work: it is not sent for its own sake
WORDS = """APEX - RECORDS OF THE OFFICE

Apex keeps its records in this folder. Do not rename, edit, move or delete anything in it. Open and copy the PDFs in "business" freely.
Right-click this folder and choose "Always keep on this device" on every PC that opens Apex.
Anyone who can open this folder can read all records of the company. Share it only with people who may.
"Set Aside" holds work that could not go into the records, with a list of what it is. Enter it again by hand, then the file can go.
"""


class Elsewhere(Problem):
    """Another PC has the records, or its last file is not here. A person may decide to go on all the same."""


class Damaged(OSError):
    """A file in Turns cannot be read."""

    @property
    def words(self):
        return (f"The file {self} in the folder Turns of OneDrive cannot be read. OneDrive may still be bringing it, so wait a moment and try again. "
                "If it stays like this, make sure that Apex is closed on every other PC before you go on here.")


# ------------------------------------------------------------------ files in a folder that a sync program works in
def _again(do, tries=8):
    """OneDrive, a virus scanner or a PDF reader can hold a file for a moment."""
    for n in range(tries):
        try:
            return do()
        except PermissionError:
            if n + 1 == tries:
                raise
            time.sleep(min(1.5, .1 * 2 ** n) + random.random() * .1)      # noqa: S311 - a pause, not a secret


def _put(path, a=None, words=None):
    """Whole or not at all. OneDrive leaves .tmp files alone, so it never sends half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{secrets.token_hex(6)}.tmp")
    try:
        if a is None:
            part.write_text(words, encoding="utf-8")
        else:
            shutil.copyfile(a, part)
            s = os.stat(a)
            os.utime(part, ns=(s.st_atime_ns, s.st_mtime_ns))      # the time only: a file that is write-protected could not be replaced later
        with open(part, "rb+") as f:
            os.fsync(f.fileno())
        _again(lambda: part.replace(path))
    finally:
        with contextlib.suppress(OSError):
            part.unlink(missing_ok=True)


def _read(path):
    """A small file of this folder. One that is being written this moment is read again."""
    for n in range(5):
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except FileNotFoundError:
            raise
        except (OSError, ValueError):
            pass
        if n < 4:
            time.sleep(.2)
    raise OSError(f"{Path(path).name} cannot be read yet")


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


# ------------------------------------------------------------------ OneDrive on this PC
def roots():
    """The OneDrive folders of this person."""
    out = [Path(os.environ[k]) for k in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer") if os.environ.get(k)]
    if sys.platform == "darwin":
        out += sorted((Path.home() / "Library" / "CloudStorage").glob("OneDrive*"))
    return [p for p in dict.fromkeys(out) if p.is_dir()]


def found():
    """Folders in OneDrive that already hold Apex records, also when they are shared by someone else and added as a shortcut."""
    out = []
    for r in roots():
        for pattern in ("*", "*/*", "*/*/*"):
            with contextlib.suppress(OSError):
                out += [str(p.parent) for p in r.glob(f"{pattern}/{CARD}")]
    return list(dict.fromkeys(out))


def suggest():
    r = roots()
    return str(r[0] / ("Apex TEST Records" if TEST else "Apex Records")) if r else ""


def running(folder):
    """False only when the folder is in OneDrive and OneDrive is not running on this PC: what it shows may then be old."""
    p = Path(folder).resolve()
    if not any(p.is_relative_to(r.resolve()) for r in roots()):
        return True
    ask = [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tasklist.exe"), "/FI", "IMAGENAME eq OneDrive.exe", "/NH"] if os.name == "nt" else ["/usr/bin/pgrep", "-x", "OneDrive"]
    try:
        r = subprocess.run(ask, stdin=subprocess.DEVNULL, capture_output=True, timeout=15, creationflags=0x08000000 if os.name == "nt" else 0)      # noqa: S603 - the system's own list of programs
    except (OSError, subprocess.SubprocessError):
        LOG.exception("The running programs could not be listed")
        return True
    return b"onedrive" in r.stdout.lower() if os.name == "nt" else r.returncode == 0


# ------------------------------------------------------------------ what two copies of the records do not have in common
def _pair(a, b):
    con = sqlite3.connect(":memory:")
    try:
        for name, p in (("a", a), ("b", b)):
            con.execute(f"ATTACH DATABASE ? AS {name}", (str(p),))
    except BaseException:
        con.close()
        raise
    return con


def _tables(con, side):
    return {r[0] for r in con.execute(f"SELECT name FROM {side}.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")} - {"sessions", "errors"}      # noqa: S608 - a or b


def differ(a, b):
    """True when one of these copies has work that the other has not."""
    with contextlib.closing(_pair(a, b)) as con:
        names = _tables(con, "a")
        if names != _tables(con, "b"):
            return True
        for t in names:
            cols = {s: [r[1] for r in con.execute(f'PRAGMA {s}.table_info("{t}")')] for s in "ab"}
            if cols["a"] != cols["b"]:
                return True
            which = ", ".join(f'"{c}"' for c in cols["a"] if c not in QUIET.get(t, ()))
            only = " WHERE path <> '_System/users.json'" if t == "business_files" else ""      # written again from the table of users at every start
            for x, y in ("ab", "ba"):
                if con.execute(f'SELECT 1 FROM (SELECT {which} FROM {x}."{t}"{only} EXCEPT SELECT {which} FROM {y}."{t}") LIMIT 1').fetchone():      # noqa: S608 - names from the database itself
                    return True
    return False


def only_in(a, *others):
    """In words, for the person who must enter it again: what is in copy `a` and in none of the others."""
    def documents(p):
        with contextlib.closing(sqlite3.connect(p)) as con:
            if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'business_files'").fetchone():
                return {}
            return {path: opened(data) for path, data in con.execute("SELECT path, data FROM business_files") if not path.startswith("_System/")}

    def opened(blob):
        try:
            return backup._open_up(blob)
        except OSError:                                        # it stays as it is, and is listed by its path
            return blob

    def history(p):
        with contextlib.closing(sqlite3.connect(p)) as con:
            return set(con.execute("SELECT at, who, kind, action, detail FROM history"))
    known = [(history(p), documents(p)) for p in others]
    out = ["  ".join(str(x) for x in r if x) for r in sorted(history(a), key=str) if not any(r in h for h, _ in known)]
    for path, data in sorted(documents(a).items()):
        if any(d.get(path) == data for _, d in known):
            continue
        try:
            d = json.loads(data)
            out.append(f"Document {d.get('doc_no') or d.get('name') or d.get('title') or 'draft'}, saved {d.get('updated_at') or 'at an unknown time'}  ({path})")
        except (ValueError, AttributeError):
            out.append(f"Document {path}")
    return out


# ------------------------------------------------------------------ the folder
def fit(folder, data):
    """The folder as a path, or the reason why it cannot be used."""
    p = Path(str(folder or "").strip().strip('"'))
    if not str(folder or "").strip() or "\0" in str(p):
        raise Problem("Choose the folder in OneDrive.")
    try:
        if p.is_absolute() and not p.exists() and p.parent.is_dir() and not str(p).startswith(("\\\\", "//")):
            p.mkdir()
        backup.fit(p, data)
    except OSError as e:
        raise Problem("That folder cannot be used. Check its path, and that OneDrive is running.") from e
    return p


def card(folder):
    """Which office this folder belongs to."""
    try:
        d = _read(Path(folder) / CARD)
        if d["apex"] != 1 or len(bytes.fromhex(d["secret"])) != 32 or not d["id"]:
            raise ValueError(CARD)
    except FileNotFoundError as e:
        raise Problem(f"There are no Apex records in {folder} on this PC. If another PC put them there, wait until OneDrive has brought them. Check that OneDrive is running and signed in.") from e
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Problem("The OneDrive folder of Apex cannot be read at the moment. Check that OneDrive is running, then try again.") from e
    if bool(d.get("test")) != TEST:
        raise Problem("That folder belongs to the TEST build of Apex." if d.get("test") else "That folder holds the real records. The TEST build does not open them.")
    if d.get("ended"):
        raise Problem(f"The records are no longer kept in this folder. {d['ended']}")
    return d


def _mark_of(secret):
    """Tells one folder of an office from the next: when the records went back to a main PC and later into OneDrive again, the office is the same."""
    return hashlib.sha256(secret.encode()).hexdigest()[:16]


def ended(folder):
    """The records left this folder for a main PC."""
    try:
        return bool(_read(Path(folder) / CARD).get("ended"))
    except OSError:
        return False


def empty(folder, data):
    """The folder for the records, when they can be put in it."""
    folder = fit(folder, data)
    if any(f.name not in ("desktop.ini", "Icon\r") and not f.name.startswith(".") for f in folder.iterdir()):
        raise Problem("That folder is not empty. If it holds the Apex records already, choose Open The Records There. Otherwise choose a new folder.")
    return folder


def start(folder, data, name):
    """Puts the records of this PC, or new ones, in an empty folder. They are sent when Apex opens them. Returns what this PC must remember.
    The record keeper is stopped before. When a step fails, the folder is as empty as it was."""
    folder = empty(folder, data)
    path, office = Path(data) / "apex.db", secrets.token_hex(8)
    if path.exists():
        with contextlib.closing(db.connect(path)) as con:
            if db.version_of(con):
                office = link.office(con, make=False).get("id") or office      # so the PCs that joined this one still find it
    secret = secrets.token_hex(32)
    me = {"apex": 1, "office": office, "folder": _mark_of(secret), "pc": secrets.token_hex(8), "name": name, "version": __version__, "epoch": 0, "n": 0, "line": [], "files": [], "papers": [], "open": False, "at": _now()}
    Path(data).mkdir(parents=True, exist_ok=True)
    turn = folder / "Turns" / f"{me['pc']}.json"
    try:
        _put(folder / GUIDE, words=WORDS)                     # the folder first: when it cannot be written, this PC still knows all about the one it used before
        _put(turn, words=json.dumps(me))
        _put(folder / CARD, words=json.dumps({"apex": 1, "test": TEST, "id": office, "secret": secret}))
        for old in ("sent.db", "began.db", "seen.json"):      # from a folder used before
            (Path(data) / old).unlink(missing_ok=True)
        files.private(Path(data) / "turn.json", json.dumps(me))
        files.private(Path(data) / "who.json", json.dumps({"office": office, "pc": me["pc"]}))
    except OSError:
        for f in (folder / CARD, turn, folder / GUIDE):       # or the next try would find records there that never came
            with contextlib.suppress(OSError):
                f.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            turn.parent.rmdir()
        raise
    return {"use": "shared", "folder": str(folder), "pc": me["pc"]}


def join(folder, data):
    """Uses the records of a folder that another PC filled. A PC that was here before keeps its name in it."""
    folder = fit(folder, data)
    office, who = card(folder)["id"], Path(data) / "who.json"
    try:
        d = json.loads(who.read_text(encoding="utf-8"))
        me = d["pc"] if d["office"] == office and len(bytes.fromhex(d["pc"])) == 8 else secrets.token_hex(8)
    except (OSError, ValueError, KeyError, TypeError):
        me = secrets.token_hex(8)
    Path(data).mkdir(parents=True, exist_ok=True)
    files.private(who, json.dumps({"office": office, "pc": me}))
    return {"use": "shared", "folder": str(folder), "pc": me}


HELD = "The records are in OneDrive, but a photo or PDF could not be put there. It may be open in another program. It is saved on this PC: close that program, then open Apex on this PC again to send it."


def _own(data):
    """What this PC wrote down about its last turn, or nothing."""
    try:
        t = json.loads((Path(data) / "turn.json").read_text(encoding="utf-8"))
        return t if len(t["pc"]) == 16 and all(isinstance(t[k], list) for k in ("files", "line", "papers")) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError):
        LOG.exception("turn.json cannot be read")
        return {}


def _now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def when(at):
    """A time in the folder, as this PC's clock shows it."""
    try:
        return f"{datetime.fromisoformat(at).astimezone():%d-%b-%Y, %H:%M}"
    except (TypeError, ValueError):
        return "an unknown time"


def _rank(epoch, pc):
    """The smallest counts: the latest turn, and of two at the same moment the PC with the smaller key. Every PC finds the same one."""
    return -int(epoch), str(pc)


def _head(t):
    """The file that holds what this turn has: the one it sent last, or the one it began with."""
    f = t["files"][0] if t["files"] else {"epoch": 0, "n": 0, "pc": t["pc"]}
    return [f["epoch"], f["n"], f["pc"]]


class Shared:
    """The records in one OneDrive folder, seen from this PC."""

    def __init__(self, conf, data, name, force=False):
        self.folder, self.me, self.name, self.force = Path(conf["folder"]), conf["pc"], name, force
        self.data = Path(data)
        self.db, self.sent, self.began = self.data / "apex.db", self.data / "sent.db", self.data / "began.db"      # began: the records that this PC last took from another
        self.mine, self.lost, self.problem, self.closed, self.unsent = None, False, "", False, False
        self.await_, self.gate, self.card = {}, threading.RLock(), {}
        self.unsent_papers, self.damaged = False, set()        # a paper could not be sent; files in Turns that cannot be read

    # ---------------- who has the turn
    def _turns(self, all_=False):
        """{PC: its turn}. A file that cannot be read may be the latest turn, so nobody takes the turn past it unless a person decides so. It does not stop the PC that has the turn. all_: also not that one."""
        out = {}
        for f in sorted((self.folder / "Turns").glob("*.json")):
            try:
                t = self._turn_of(f)
            except OSError as e:
                t = self._local() if f.stem == self.me else None      # what this PC says there is written on this PC too
                if not t:
                    if all_ or not (self.force or self.mine):
                        raise Damaged(f.name) from e
                    if f not in self.damaged:
                        self.damaged.add(f)
                        LOG.warning("%s cannot be read, and is left out", f.name, exc_info=True)
                    continue
            self.damaged.discard(f)
            if t.get("office") != self.card["id"]:              # copied here from another folder
                continue
            if t["pc"] not in out or self._later(t) > self._later(out[t["pc"]]):      # OneDrive may have made a second copy
                out[t["pc"]] = t
        return out

    @staticmethod
    def _later(t):
        """The order of two copies of what one PC wrote. A turn is opened first and closed after that, so the closed one is later when both have the same second."""
        return t["epoch"], t["n"], t.get("at", ""), not t["open"]

    @staticmethod
    def _turn_of(f):
        t = _read(f)
        try:
            if t["apex"] != 1:
                raise Problem("This folder was used by a newer version of Apex. Please use the newer version.")
            if not PC.fullmatch(t["pc"]) or not all(PACK.fullmatch(x["name"]) for x in t["files"]):      # they become the names of files
                raise ValueError("a name that Apex does not give")
            return {**t, "epoch": int(t["epoch"]), "n": int(t["n"]), "pc": str(t["pc"]), "open": bool(t["open"]), "name": str(t["name"]), "line": [[int(e), int(n), str(p)] for e, n, p in t["line"]],
                    "files": [{**x, "sha": str(x["sha"]), "size": int(x["size"]), "at": str(x["at"]), "epoch": int(x["epoch"]), "n": int(x["n"]), "pc": str(x["pc"])} for x in t["files"]]}
        except (KeyError, TypeError, ValueError) as e:
            raise OSError(f"{f.name} is damaged") from e

    def _current(self):
        """The turn that counts, as far as it is known here."""
        turns = self._turns()
        if not turns:
            raise Elsewhere("OneDrive has not brought the records to this PC yet. Wait until it says that the files are up to date, then try again.")
        return min(turns.values(), key=lambda t: _rank(t["epoch"], t["pc"]))

    def proves(self, x):
        """An answer on the network is of a PC with the secret of this folder, and its turn is as that PC said it. Anyone can answer."""
        return x["office"] == self.card["id"] and bool(x.get("turn")) and hmac.compare_digest(str(x.get("proof") or "").encode(), link.turn_mark(self.card["secret"], x["office"], x["turn"]).encode())

    def saw(self, turn):
        """A turn of another PC that answered on this network. Its files may reach this PC only later, so older ones are not taken for the latest."""
        old = self._seen()
        if not old or _rank(*turn) < _rank(*old):
            files.private(self.data / "seen.json", json.dumps({"office": self.card["id"], "folder": self._mark(), "turn": turn}))

    def _mark(self):
        return _mark_of(self.card["secret"])

    def _seen(self):
        try:
            d = json.loads((self.data / "seen.json").read_text(encoding="utf-8"))
            return [int(d["turn"][0]), str(d["turn"][1])] if d["office"] == self.card["id"] and d.get("folder", self._mark()) == self._mark() else None
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            return None

    def _late(self, now):
        """OneDrive has not brought a turn yet that this PC knows of."""
        seen = self._seen()
        return bool(seen) and _rank(*seen) < _rank(now["epoch"], now["pc"])

    def _local(self):
        t = _own(self.data)
        if t and t.get("folder", self._mark()) != self._mark() and not t["open"]:      # all it had is in the folder used before
            return None
        new = t and not t["files"]                             # an office without records: they are made when it opens
        return t if t and t.get("office") == self.card["id"] and (new or self.db.exists()) else None

    @staticmethod
    def _ahead(mine, now):
        """The records on this PC are the present ones, or go on from them."""
        return bool(mine) and ((mine["pc"], mine["epoch"]) == (now["pc"], now["epoch"]) or mine["epoch"] > now["epoch"] and _knows(mine["line"], _head(now)))

    def look(self):
        """state: free, mine, held (another PC has them) or coming (its last file is not here yet). Nothing is changed."""
        self.card = card(self.folder)
        try:
            now, mine = self._current(), self._local()
        except Damaged as e:
            raise Elsewhere(e.words) from e
        except OSError as e:
            raise Problem(f"The OneDrive folder of Apex cannot be read at the moment. Check that OneDrive is running, then try again. ({e})") from e
        out = {"who": now["name"], "at": when(now.get("at")), "saved": when(now["files"][0]["at"]) if now["files"] else ""}
        if self._late(now):
            return {"state": "coming", **out, "late": True}
        if self._ahead(mine, now):
            return {"state": "mine", **out}
        if now["open"]:
            return {"state": "held", **out}
        return {"state": "free" if now["files"] and self._here(now["files"][0]) else "coming", **out}

    def _here(self, f):
        try:
            return (self.folder / "Records" / f["name"]).stat().st_size == f["size"]
        except OSError:
            return False

    def why(self, look):
        if look["state"] == "held":
            return f"The records are open on {look['who']}, which cannot be reached from this PC."
        if look.get("late"):
            return "The latest records have not arrived from OneDrive on this PC yet."
        return f"The latest records, saved on {look['who']} at {look['saved'] or look['at']}, have not arrived from OneDrive on this PC yet."

    # ---------------- taking the turn. The record keeper holds the lock of the data folder while it does
    def take(self):
        """Makes the records on this PC the present ones and says so in the folder."""
        self.card = card(self.folder)
        if not running(self.folder):
            raise Problem("OneDrive is not running on this PC, so the records in it may be old. Start OneDrive, wait until it says that the files are up to date, then open Apex again.")
        try:
            shutil.rmtree(self.data / "sending", ignore_errors=True)      # left by one that was cut off
            now, mine = self._current(), self._local()
            late, seen = self._late(now), self._seen()
            if late and not self.force:
                raise Elsewhere(self.why({"late": True, "state": "coming"}))
            if self._ahead(mine, now):
                self.unsent = mine["open"]                     # it ended without sending all it had
                line, papers, new = [*mine["line"], _head(mine)], mine["papers"], {"files": mine["files"]}
            else:
                if now["open"] and not self.force:
                    raise Elsewhere(self.why({"state": "held", "who": now["name"]}))
                got, f, papers = self._bring(now)
                try:
                    self._replace(got, now, mine, papers)
                finally:
                    got.unlink(missing_ok=True)
                before = [x for x in now["line"] if (x[0], x[1]) < (f["epoch"], f["n"])]      # an older file than the last one does not have what was sent after it
                line, new = [*before, [f["epoch"], f["n"], f["pc"]]], {"files": [f, *[x for x in now["files"] if x["n"] < f["n"] or x["epoch"] < f["epoch"]]]}
            top = max(now["epoch"], mine["epoch"] if mine else 0, seen[0] if seen else 0, self._past_damaged())
            self.mine = {"apex": 1, "office": self.card["id"], "folder": self._mark(), "pc": self.me, "name": self.name, "version": __version__, "epoch": top + 1, "n": 0, "line": _short(line), **new, "papers": papers, "open": True, "at": _now()}
            self.await_ = {x[0]: x for x in papers if not _same(self.data / x[0], x)}
            self._say()
            self._put_damaged_aside()
        except (Problem, sqlite3.Error):
            raise
        except Damaged as e:
            raise Elsewhere(e.words) from e
        except OSError as e:
            LOG.exception("The turn could not be taken")
            raise Problem("The OneDrive folder of Apex cannot be used at the moment. Check that OneDrive is running and that the disk has space, then try again.") from e
        LOG.info("This PC has the records, turn %s", self.mine["epoch"])

    def _past_damaged(self):
        """The person decided to go on past a turn that cannot be read. The new one is later than any that sent a file."""
        if not self.damaged:
            return 0
        return max((int(p.name.split("-")[1]) for p in (self.folder / "Records").glob("apex-*-*-*.zip") if p.name.split("-")[1].isdecimal()), default=0)

    def _put_damaged_aside(self):
        """So that the other PCs are not asked again. Only when the turn of this PC is in the folder: until then they must not go past it either."""
        for f in self.damaged:
            with contextlib.suppress(OSError):
                f.replace(f.with_name(f"{f.name}.damaged"))

    def settle(self, path):
        """The office of the folder, in the records themselves, so that the link lets the PCs of the folder in."""
        with contextlib.closing(db.connect(path)) as con:
            v = db.get_setting(con, "office")
            if (v.get("id"), v.get("secret")) != (self.card["id"], self.card["secret"]):
                with db.tx(con):
                    db.put_quiet(con, "office", {**v, "id": self.card["id"], "secret": self.card["secret"]})

    def _say(self):
        """First here, then in the folder. Only this PC writes that file."""
        words = json.dumps(self.mine)
        files.private(self.data / "turn.json", words)
        _put(self.folder / "Turns" / f"{self.me}.json", words=words)

    def _bring(self, now):
        """The newest file of that turn, checked, as a database on this PC. An older one only when a person decided so."""
        if not now["files"]:
            raise Elsewhere(self.why({"state": "coming", "who": now["name"], "saved": "", "at": when(now.get("at"))}))
        end = time.monotonic() + (20 if self.force else ARRIVE)
        while True:
            for f in now["files"] if self.force and time.monotonic() >= end else now["files"][:1]:      # an older one only when a person decided so
                if self._here(f):
                    got = self._unpack(f)
                    if got:
                        return got[0], f, got[1]
            if time.monotonic() >= end:
                raise Elsewhere(self.why({"state": "coming", "who": now["name"], "saved": when(now["files"][0]["at"])}))
            time.sleep(2)

    def _unpack(self, f):
        box = self.data / "coming"
        box.mkdir(parents=True, exist_ok=True)
        pack, out = box / "coming.zip", box / "coming.db"
        try:
            _again(lambda: shutil.copyfile(self.folder / "Records" / f["name"], pack))
            if _sha(pack) != f["sha"]:
                return None                                    # OneDrive is still writing it
            with zipfile.ZipFile(pack) as z:
                if z.getinfo("apex.db").file_size > backup.ALL or z.getinfo("papers.json").file_size > backup.MOST:
                    raise zipfile.BadZipFile("larger than any records")      # nothing longer than this is read either
                papers = json.loads(z.read("papers.json"))
                with z.open("apex.db") as a, open(out, "wb") as b:
                    shutil.copyfileobj(a, b)
        except (OSError, KeyError, ValueError, zipfile.BadZipFile, zlib.error):
            LOG.exception("%s could not be read", f["name"])
            out.unlink(missing_ok=True)
            return None
        finally:
            pack.unlink(missing_ok=True)
        if not backup.check(out):
            out.unlink(missing_ok=True)
            return None
        with contextlib.closing(sqlite3.connect(out)) as con:
            v = int(con.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()[0])
            office = con.execute("SELECT value FROM settings WHERE key = 'office'").fetchone()
        if v > db.SCHEMA_VERSION or link.pc_key(self.card["secret"], self.me) in (json.loads(office[0]) if office else {}).get("out", {}).values():
            out.unlink()
            raise Problem(f"These records were saved by a newer version of Apex (layout {v}). Install the newer version on this PC." if v > db.SCHEMA_VERSION else "This PC was removed from Apex. Ask the Owner or an Admin.")
        return out, [[str(p[0]), int(p[1]), float(p[2])] for p in papers if _inside(p[0])]

    def _replace(self, got, now, mine, papers):
        """The records of this PC give way to those from the folder. What they have and the others have not is set aside first."""
        aside = self._set_aside(got, now, mine) if mine and backup.check(self.db) else False
        kept = backup.restore(got, self.db)
        if kept and mine and not aside and kept.name.endswith("-before_restore.db"):
            kept.unlink()                                      # all of it is in the folder already
        shutil.copyfile(got, self.sent)
        shutil.copyfile(got, self.began)
        belong = {x[0]: x for x in papers}
        for rel, _size, at in self._papers():                  # what is not in the records, or was made here and not sent, makes way too
            if rel not in belong or at > belong[rel][2] + 2:
                to = self.data / "backups" / f"papers {datetime.now():%Y%m%d-%H%M%S}" / rel
                try:
                    to.parent.mkdir(parents=True, exist_ok=True)
                    (self.data / rel).replace(to)
                except OSError:                                # open in a PDF reader: one paper too many must not keep the records closed
                    LOG.warning("%s stays where it is", rel, exc_info=True)

    def _set_aside(self, other, now, mine):
        """What this PC saved and the present records do not have goes to Set Aside, with a list. True when there was any. `other`: those records, when they are here.
        now["line"] is None while that turn is only heard of: whether it knows what was sent is seen when this PC next takes the records."""
        head = _head(mine)
        forked = now["line"] is not None and head[2] == mine["pc"] and head[1] > 0 and not _knows(now["line"], head)      # also what it sent is not in them
        if mine.get("aside") or not forked and not mine["open"] and not self.sent.exists():
            return False
        copy = backup.make(self.db, self.data / "sending", "aside")
        try:
            if not forked and self.sent.exists() and not differ(copy, self.sent):      # also asked after a proper end: a very slow request may have saved something after the last sending
                return False
            base = self.began if forked else self.sent
            words = only_in(copy, *[p for p in (base, other) if p and p.exists()])
            name = f"{datetime.now():%Y-%m-%d %H%M%S} {''.join(c for c in self.name if c.isalnum() or c in ' -_')[:40]} {secrets.token_hex(2)}"      # never the name of an earlier one
            _put(self.folder / "Set Aside" / f"{name}.db", copy)
            had = {x[0]: x for x in (now.get("papers", []) if forked else mine["papers"])}      # what a forked turn sent is not in the records either
            for rel, size, at in self._papers():
                if rel not in had or size != had[rel][1] or at > had[rel][2] + 2:
                    _put(self.folder / "Set Aside" / f"{name} files" / rel, self.data / rel)
            _put(self.folder / "Set Aside" / f"{name}.txt", words="Saved on " + self.name + ", but not in the records, because another PC went on without it.\nCheck each line in Apex, and enter what is missing again.\n\n" + ("\n".join(words) or "No entry in the history.") + "\n")
        finally:
            copy.unlink(missing_ok=True)
        files.private(self.data / "set-aside.txt", f"Some work saved on this PC is not in the records, because {now['name']} went on without it. Nothing is lost: it is listed in the OneDrive folder, "
                                                   f"under Set Aside, in {name}.txt. Check it, and enter what is missing again.")
        LOG.warning("%s entries were set aside", len(words))
        return True

    # ---------------- during the turn
    def _papers(self):
        """[[path, size, time]] of the photos, papers and PDFs on this PC."""
        out = []
        for f in backup.papers(self.data):
            with contextlib.suppress(FileNotFoundError):
                s = f.stat()
                out.append([f.relative_to(self.data).as_posix(), s.st_size, round(s.st_mtime, 1)])
        return sorted(out)

    def _exchange(self, papers):
        """Sends what is new here and fetches what other PCs added before. Returns the list that belongs to the records now."""
        have, self.unsent_papers = {x[0]: x for x in papers}, False
        for rel, x in list(self.await_.items()):
            there = self.folder / rel
            if rel in have and have[rel][2] > x[2] + 2:       # made again here since
                del self.await_[rel]
            elif _same(there, x):
                try:
                    _put(self.data / rel, there)
                    os.utime(self.data / rel, (x[2], x[2]))      # OneDrive keeps whole seconds only
                    have[rel] = x
                    del self.await_[rel]
                except OSError:
                    LOG.warning("%s could not be fetched yet", rel, exc_info=True)
        for rel, x in have.items():
            if rel not in self.await_ and not _same(self.folder / rel, x):
                try:
                    _put(self.folder / rel, self.data / rel)
                except OSError:                                # open in a PDF reader: with the next round
                    self.unsent_papers = True
                    LOG.warning("%s could not be sent yet", rel, exc_info=True)
        return sorted({**have, **self.await_}.values())

    def send(self):
        """One whole file with the records as they are now. False when nothing is new."""
        with self.gate:
            if self.closed:
                return False
            t = time.monotonic()
            papers = self._exchange(self._papers())
            copy = backup.make(self.db, self.data / "sending", "turn")
            pack = copy.with_suffix(".zip")
            try:
                if self.mine["files"] and papers == self.mine["papers"] and self.sent.exists() and not differ(copy, self.sent):
                    return False
                with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED) as z:
                    z.write(copy, "apex.db")
                    z.writestr("papers.json", json.dumps(papers))
                n = self.mine["n"] + 1
                f = {"name": f"apex-{self.mine['epoch']:06d}-{n:06d}-{self.me}.zip", "sha": _sha(pack), "size": pack.stat().st_size, "at": _now(), "epoch": self.mine["epoch"], "n": n, "pc": self.me}
                _put(self.folder / "Records" / f["name"], pack)
                old, self.mine = self.mine, {**self.mine, "n": n, "files": [f, *self.mine["files"][:4]], "papers": papers, "at": _now()}
                try:
                    self._say()
                except OSError:
                    self.mine = old
                    raise
                copy.replace(self.sent)
            finally:
                copy.unlink(missing_ok=True)
                pack.unlink(missing_ok=True)
            self._tidy()
            LOG.info("Sent %s, %s KB, in %.1f s", f["name"], f["size"] // 1024, time.monotonic() - t)
            return True

    def _tidy(self):
        """The newest files stay, and every file that some PC still names."""
        try:
            named = {f["name"] for t in self._turns(all_=True).values() for f in t["files"]}
        except (OSError, Problem):                             # the records are sent already. While a turn cannot be read, nothing is removed
            LOG.warning("Old files stay for now", exc_info=True)
            return
        for p in sorted((self.folder / "Records").glob("apex-*.zip"), reverse=True)[KEPT:]:
            if p.name not in named:
                with contextlib.suppress(OSError):
                    p.unlink()

    def status(self):
        """For the pages."""
        return {"folder": str(self.folder), "pc": self.me, "saved": when(self.mine["files"][0]["at"]) if self.mine and self.mine["files"] else "", "problem": self.problem, "waiting": len(self.await_)}

    def beaten(self, around=()):
        """Another PC has the turn, in the folder or on this network: this one must stop. around: answers that proved themselves (proves)."""
        def later(t):
            if t[1] == self.me or _rank(*t) >= _rank(self.mine["epoch"], self.me):
                return False
            self.saw(t)
            return True
        if any(later(x["turn"]) for x in around if x.get("turn")):      # first, because it counts also while the folder cannot be read
            return True
        now = self._current()
        return later([now["epoch"], now["pc"]])

    def work(self, over, wake, in_use, around):
        """Runs beside the server until `over`: sends, looks whether another PC took the turn, and ends when nobody uses Apex any more."""
        con, seen, sent_at, beat, idle, begun = db.connect(self.db), None, -1e9, time.monotonic(), 0, time.monotonic()
        net = -1e9
        try:
            while not over.is_set():
                t = time.monotonic()
                try:
                    near = ()
                    if t - net > (5 if t - begun < 60 else 60):
                        net, near = t, around()
                    if self.beaten(near):
                        self.lost = True
                        LOG.warning("Another PC has the records now")
                        over.set()
                        return
                    if t - sent_at >= (30 if self.problem else self.every()):
                        sent_at, mark = t, (con.execute("PRAGMA data_version").fetchone()[0], *_mark(self.data))
                        if mark != seen or self.await_ or self.unsent_papers or self.problem:
                            if self.send():
                                beat = t
                            seen, self.problem = mark, ""
                    if t - beat > BEAT:
                        beat = t
                        with self.gate:
                            if self.closed:
                                return
                            self.mine = {**self.mine, "at": _now()}
                            self._say()
                except Exception as e:                         # whatever it is: this must go on, or nothing would be sent any more
                    if not self.problem:
                        LOG.exception("The OneDrive folder could not be used. The work goes on, on this PC")
                    self.problem = str(e) if isinstance(e, Problem) else "The OneDrive folder cannot be reached, or is full. Check OneDrive on this PC."
                idle = 0 if in_use() else idle + 1
                if idle >= 3:
                    LOG.info("No PC uses Apex now, so the turn ends")
                    over.set()
                    return
                wake.wait(5)
                if wake.is_set():
                    wake.clear()
                    idle = 0 if in_use() else 3
        finally:
            con.close()

    def every(self):
        """Seconds between two sendings. Large records are sent less often: a minute for each megabyte, up to a quarter of an hour."""
        return max(EVERY, min(RARELY, self.mine["files"][0]["size"] * 60 / 1e6 if self.mine["files"] else 0))

    def close(self, clean=True):
        """After the server has finished: the last sending, and the turn is free. Returns words when that did not work. clean=False: the records could not be opened."""
        with self.gate:
            if self.closed or not self.mine:
                return ""
            try:
                if self.lost:
                    self._give_way()
                elif clean:
                    self.send()
                if clean or not self.unsent:
                    self.mine = {**self.mine, "open": False, "at": _now()}
                self._say()
                return HELD if clean and self.unsent_papers and not self.lost else ""
            except Exception:                                  # whatever it is, the person must hear of it
                LOG.exception("The turn could not be ended")
                with contextlib.suppress(OSError):
                    files.private(self.data / "turn.json", json.dumps({**self.mine, "open": True}))
                return "The latest work is saved on this PC, but it could not be put in OneDrive. Check that OneDrive is running, then open Apex on this PC again, before any other PC."
            finally:
                self.closed = True

    def _give_way(self):
        """Another PC has the turn. What was not sent goes to Set Aside."""
        now = self._current()
        if now["pc"] == self.me:                               # it was heard on the network, and OneDrive has not brought its turn yet
            if self._set_aside(None, {"name": "another PC", "line": None}, self.mine):
                backup.make(self.db, self.data / "sending", "aside").replace(self.sent)      # so it is not listed a second time
            return
        got = self._unpack(now["files"][0]) if now["files"] and self._here(now["files"][0]) else None
        try:
            self._set_aside(got and got[0], now, self.mine)
        finally:
            if got:
                got[0].unlink(missing_ok=True)
        self.mine = {**self.mine, "aside": True}

    def end(self, words):
        """The office goes back to one main PC, so no PC opens this folder any more."""
        _put(self.folder / CARD, words=json.dumps({**card(self.folder), "ended": words}))


def _knows(line, head):
    """That file, or a later one of the same turn, went into these records."""
    return any(x[0] == head[0] and x[2] == head[2] and x[1] >= head[1] for x in line)


def _short(line):
    """The last file of each turn, for some two thousand turns."""
    last = {}
    for e, n, p in line:
        last[e, p] = max(n, last.get((e, p), 0))
    return [[e, n, p] for (e, p), n in sorted(last.items())][-2000:]


def _same(path, x):
    """The file is there as the list says: the size, and not older."""
    try:
        s = Path(path).stat()
        return s.st_size == x[1] and s.st_mtime >= x[2] - 2
    except OSError:
        return False


def _inside(rel):
    p = Path(str(rel))
    if p.parts[:2] == ("business", "_System") or p.suffix in (".part", ".tmp", ".lock"):      # never among the papers (backup.papers), so nobody's Apex wrote it there
        return False
    return not p.is_absolute() and ".." not in p.parts and "\\" not in str(rel) and ":" not in str(rel) and "\0" not in str(rel) and len(p.parts) > 1 and p.parts[0] in ("files", "business")


def _mark(data):
    """Changes when a document is saved."""
    n = newest = 0
    for _name, f in backup.documents(data):
        with contextlib.suppress(OSError):
            n, newest = n + 1, max(newest, f.stat().st_mtime_ns)
    return n, newest
