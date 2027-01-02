"""The records in a OneDrive folder, with everyone working at once (2.0.0). apex/sync.py says what changed; this carries it.

A database must not be worked in while OneDrive copies it. So each PC has the whole database in its own folder, and puts only its changes here:
each in a small file that no other PC ever writes. The others read it and add the changes to their own copy.

In the folder, all of it locked with the office key except the first file:
  Apex Office.json       which office this is, and a mark by which the key is checked
  PCs/<pc>.apx           who the PCs are, each written by that PC only
  Changes/<pc>/<n>.apx   what that PC changed, in order. Older ones are put together, 1 to 500 in one file
  Files/..               photos, papers and PDFs, each under the fingerprint of its contents
  Snapshots/..           the whole records as one file, for a PC that joins
  Marks/<pc>.apx         bills that PC is issuing or paying at this moment
  Removed/<pc>.apx       PCs whose changes are not taken any more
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
from datetime import datetime
from pathlib import Path

from apex import TEST, __version__, backup, db, files, lockbox, mend, sync
from apex.db import Problem

LOG = logging.getLogger("apex.shared")
CARD, GUIDE = "Apex Office.json", "READ ME - Apex records.txt"
EVERY, BEAT, LOOK_FILES, HOLDS = 3, 300, 30, 900      # seconds between two rounds, two signs of life, two looks for new PDFs, and the longest time a mark holds others up
PACK, LEAVE, SNAPS = 500, 200, 2                      # packets put together in one file, the newest that stay single, and snapshots kept by each PC
PC = re.compile(r"[0-9a-f]{16}")
WORDS = """APEX - RECORDS OF THE OFFICE

The PCs exchange their changes in this folder. Do not rename, edit, move or delete anything in it.
Right-click this folder and choose "Always keep on this device" on every PC that opens Apex.
The files are locked. They open only in Apex, on a PC where the office key was entered.
"""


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


def _put(path, data):
    """Whole or not at all. OneDrive leaves .tmp files alone, so it never sends half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{secrets.token_hex(6)}.tmp")
    try:
        with open(part, "wb") as f:
            f.write(data)
            f.flush()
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
        if d["apex"] not in (1, 2) or not d["id"]:
            raise ValueError(CARD)
    except FileNotFoundError as e:
        raise Problem(f"There are no Apex records in {folder} on this PC. If another PC put them there, wait until OneDrive has brought them. Check that OneDrive is running and signed in.") from e
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Problem("The OneDrive folder of Apex cannot be read at the moment. Check that OneDrive is running, then try again.") from e
    if bool(d.get("test")) != TEST:
        raise Problem("That folder belongs to the TEST build of Apex." if d.get("test") else "That folder holds the real records. The TEST build does not open them.")
    if d["apex"] == 1:
        raise Problem("This folder was made by Apex 1.4, where one PC at a time had the records open. On the PC that used Apex last, choose Put The Records In OneDrive and select a new empty folder. The other PCs then join that folder.")
    return d


def old(folder):
    """A folder of Apex 1.4."""
    with contextlib.suppress(OSError, ValueError):
        return _read(Path(folder) / CARD).get("apex") == 1
    return False


def empty(folder, data):
    """The folder for the records, when they can be put in it."""
    folder = fit(folder, data)
    if any(f.name not in ("desktop.ini", "Icon\r") and not f.name.startswith(".") for f in folder.iterdir()):
        raise Problem("That folder is not empty. If it holds the Apex records already, choose Open The Records There. Otherwise choose a new folder.")
    return folder


def _remember(data, d):
    Path(data).mkdir(parents=True, exist_ok=True)
    files.private(Path(data) / "office.json", json.dumps(d))


def own(data):
    """What this PC knows of its office: {office, pc, no, key, ready}, or nothing."""
    try:
        d = json.loads((Path(data) / "office.json").read_text(encoding="utf-8"))
        return d if PC.fullmatch(d["pc"]) and lockbox.clean(d["key"]) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def start(folder, data, name):
    """Puts the records of this PC, or new ones, in an empty folder. The record keeper is stopped before. Returns what this PC must remember."""
    folder, data = empty(folder, data), Path(data)
    key, me, no, office = lockbox.new_key(), secrets.token_hex(8), secrets.randbelow(512), secrets.token_hex(8)
    data.mkdir(parents=True, exist_ok=True)
    was = own(data)
    try:
        _put(folder / GUIDE, WORDS.encode())
        _remember(data, {"office": office, "pc": me, "no": no, "key": key, "ready": True})
        if (data / "apex.db").exists():                        # it may have been in another folder before
            db.upgrade(data / "apex.db", before=lambda p: backup.make(p, data / "backups", "before_upgrade"))
            sync.clean(data / "apex.db")
            with contextlib.closing(db.connect(data / "apex.db")) as con:
                con.execute("DELETE FROM here_state")
        s = Shared({"folder": str(folder), "pc": me}, data, name)
        s.box = lockbox.Box(key)
        s.take(first=True)
        try:
            s.round(files=True)
            s.snapshot()
        finally:
            s.engine.close()
        _put(folder / CARD, json.dumps({"apex": 2, "test": TEST, "id": office, "check": lockbox.Box(key).check}).encode())      # last: until it is there, no other PC joins
    except BaseException:
        for f in folder.iterdir():                             # or the next try would find records there that are not whole
            with contextlib.suppress(OSError):
                shutil.rmtree(f) if f.is_dir() else f.unlink()
        if was:
            _remember(data, was)
        else:
            (data / "office.json").unlink(missing_ok=True)
        raise
    return {"use": "shared", "folder": str(folder), "pc": me}


def _free_number(used):
    return random.choice([n for n in range(512) if n not in used])      # noqa: S311 - a number, not a secret


def join(folder, data, key, name="New PC"):
    """This PC works in the records of a folder that another PC filled. Its own records, if it has any, are kept as a backup."""
    folder = fit(folder, data)
    c, key, was = card(folder), lockbox.clean(key), own(data)
    if not key and was.get("office") == c["id"]:
        key = was["key"]
    if not key:
        raise Problem("Enter the office key: 25 letters and digits. The Owner or an Admin finds it under Settings, PCs, on a PC that has the records.")
    box = lockbox.Box(key)
    if not hmac.compare_digest(box.check, str(c["check"])):
        raise Problem("That is not the key of this office. Check each letter, and that this is the right folder.")
    if was.get("office") == c["id"] and not (folder / "Removed" / f"{was['pc']}.apx").exists():
        _remember(data, {**was, "key": key})
        return {"use": "shared", "folder": str(folder), "pc": was["pc"]}
    used = set()
    for f in [*(folder / "PCs").glob("*.apx"), *(folder / "Removed").glob("*.apx")]:
        with contextlib.suppress(OSError, ValueError, KeyError):
            used.add(json.loads(box.open(f.read_bytes()))["no"])
    me, no = secrets.token_hex(8), _free_number(used)
    _remember(data, {"office": c["id"], "pc": me, "no": no, "key": key, "ready": False})
    _put(folder / "PCs" / f"{me}.apx", box.lock(json.dumps({"pc": me, "no": no, "name": name, "version": __version__, "at": db.now(), "seen": {}}).encode()))      # at once, so that the next PC to join does not take this number
    return {"use": "shared", "folder": str(folder), "pc": me}


class Shared:
    """The records in one OneDrive folder, seen from this PC."""

    def __init__(self, conf, data, name):
        self.folder, self.me, self.name, self.data = Path(conf["folder"]), conf["pc"], name, Path(data)
        self.db, self.engine, self.box, self.after = self.data / "apex.db", None, None, lambda got: None
        self.problem, self.last, self.others, self.lag = "", "", {}, {}
        self.guard, self.wake = threading.RLock(), threading.Event()
        self._beat = self._files = self._day = -1e9

    # ---------------- opening
    def take(self, first=False):
        """Makes the records on this PC ready. A PC that joins gets the latest snapshot first."""
        o = own(self.data)
        if o.get("pc") != self.me:
            raise Problem("This PC does not have the key of the OneDrive folder. Open Apex Setup, choose Open The Records There, and enter the office key.")
        if not first:
            c = card(self.folder)
            self.box = lockbox.Box(o["key"])
            if c["id"] != o["office"] or c["check"] != self.box.check:
                raise Problem("The OneDrive folder belongs to another office, or its key was changed. Open Apex Setup and join it again.")
            if (self.folder / "Removed" / f"{self.me}.apx").exists():
                raise Problem("This PC was removed from the office. The Owner or an Admin can give you the office key to join again.")
            if not o["ready"]:
                self._first_copy()
                _remember(self.data, {**o, "ready": True})
        db.upgrade(self.db, before=lambda p: backup.make(p, self.data / "backups", "before_upgrade"))
        self.engine = sync.Engine(self.db, self.me, o["no"], self.name)
        self._say_here()

    def _first_copy(self):
        end = time.monotonic() + 180
        while True:
            for f in sorted((self.folder / "Snapshots").glob("*.apx"), reverse=True):
                part = self.data / "coming.db"
                try:
                    part.write_bytes(self.box.open(_again(f.read_bytes)))
                    if not backup.check(part):
                        continue
                    sync.clean(part)
                    if self.db.exists():
                        backup.make(self.db, self.data / "backups", "before_join") if backup.check(self.db) else self.db.replace(self.db.with_name("damaged.db"))
                        if (self.data / "business").is_dir():  # documents of the records this PC had before. They are in the backup
                            (self.data / "business").replace(self.data / f"business-{datetime.now():%Y%m%d-%H%M%S}-before-join")
                    for ext in ("-wal", "-shm"):
                        Path(f"{self.db}{ext}").unlink(missing_ok=True)
                    part.replace(self.db)
                    return
                except lockbox.Locked:                         # OneDrive is still bringing it
                    LOG.info("%s is not whole yet", f.name)
                finally:
                    for ext in ("", "-wal", "-shm", "-journal"):
                        Path(f"{part}{ext}").unlink(missing_ok=True)
            if time.monotonic() > end:
                raise Problem("OneDrive has not brought the records to this PC yet. Wait until it says that the files are up to date, then open Apex again.")
            time.sleep(2)

    def settle(self, app=None):
        """After Apex itself is ready: other PCs' changes show at once in the lists that are kept."""
        if app:
            def after(got):
                from apex import bill
                bill.MOVED[0] += 1
                if "users" in got["tables"]:
                    app.config["TRADE"].write_people()
                if got["contested"]:
                    mend.mend(app.config["BRIDGE"], got["contested"], self.engine.no)
            self.after = after
            app.config.update(SHARED=self, TURN=self.status)

    # ---------------- carrying
    def _lock(self, d):
        return self.box.lock(json.dumps(d, ensure_ascii=False).encode())

    def _load(self, f):
        return json.loads(self.box.open(f.read_bytes()))

    def _say_here(self):
        _put(self.folder / "PCs" / f"{self.me}.apx", self._lock({"pc": self.me, "no": self.engine.no, "name": self.name, "version": __version__, "at": datetime.now().isoformat(timespec="seconds"), "seen": self.engine.seen()}))
        self._beat = time.monotonic()

    def _own_number(self):
        """Two PCs that joined before they saw each other can have taken the same number. Then one of them, the same one everywhere, takes another before it goes on."""
        others = self._others()
        if any(x.get("no") == self.engine.no and k < self.me for k, x in others.items()):
            no = _free_number({x.get("no") for x in others.values()} | {self.engine.no})
            LOG.info("number %s is also used by another PC, so this PC takes %s", self.engine.no, no)
            _remember(self.data, {**own(self.data), "no": no})
            self.engine.renumber(no)
            self._say_here()

    def round(self, files=False):
        """Hands over what changed here, and takes in what the others changed. Returns how many packets came."""
        with self.guard:
            if (self.folder / "Removed" / f"{self.me}.apx").exists():
                raise Problem("This PC was removed from the office. What is entered here is not sent to the others.")
            if files or time.monotonic() - self._files > LOOK_FILES:
                self._give_files()
            self._own_number()
            self.engine.pack()
            for n, data in self.engine.waiting():
                _put(self.folder / "Changes" / self.me / f"{n:08d}.apx", self.box.lock(data))
                self.engine.handed(n)
            n = self._take_all()
            self._fetch()
            if time.monotonic() - self._beat > BEAT:
                self._say_here()
                self._others()
            self.last = datetime.now().isoformat(timespec="seconds")
            return n

    def _there(self):
        """{PC: {number: file}} of what the others put here"""
        out = {}
        base = self.folder / "Changes"
        for d in base.iterdir() if base.is_dir() else []:
            if d.name == self.me or not PC.fullmatch(d.name) or not d.is_dir():
                continue
            seen, here = self.engine_seen.get(d.name, 0), {}
            for f in d.glob("*.apx"):
                a, _, b = f.stem.partition("-")
                if a.isdecimal() and (not b or b.isdecimal()) and int(b or a) > seen:
                    here |= {k: f for k in range(max(int(a), seen + 1), int(b or a) + 1)}
            out[d.name] = here
        return out

    def _take_all(self):
        n, self.engine_seen = 0, self.engine.seen()
        there, more, packs = self._there(), True, {}
        limit = {}
        for f in (self.folder / "Removed").glob("*.apx"):
            with contextlib.suppress(OSError, ValueError):
                limit[f.stem] = self._load(f)["upto"]
        self.lag = {}
        while more:
            more = False
            for who, here in sorted(there.items()):
                while True:
                    k = self.engine_seen.get(who, 0) + 1
                    if k not in here or k > limit.get(who, k):
                        break
                    f = here[k]
                    try:
                        if f not in packs:
                            got = self._load(f)
                            packs = {f: {x["n"]: x for x in (got if isinstance(got, list) else [got])}}
                        d = packs[f][k]
                    except (OSError, ValueError, KeyError):
                        self.lag[who] = "is still arriving"
                        break
                    if d["pc"] != who or not self.engine.ready(d, self.engine_seen):
                        self.lag[who] = "waits for changes of another PC"
                        break
                    came = self.engine.take(d)
                    if came is None:
                        break
                    self._want(came["files"])
                    self.engine_seen = self.engine.seen()
                    self.after(came)
                    self.lag.pop(who, None)
                    n, more = n + 1, True
        return n

    def _others(self):
        out = {}
        for f in (self.folder / "PCs").glob("*.apx"):
            with contextlib.suppress(OSError, ValueError):
                out[f.stem] = self._load(f)
        self.others = {k: v for k, v in out.items() if k != self.me and not (self.folder / "Removed" / f"{k}.apx").exists()}
        return self.others

    # ---------------- photos, papers and PDFs
    def _papers(self):
        root = self.data
        for top in ("files", "business"):
            for d, dirs, names in os.walk(root / top):
                rel = Path(d).relative_to(root)
                if rel.parts[:2] == ("business", "_System"):
                    dirs[:] = [x for x in dirs if x in ("logos", "audit")] if len(rel.parts) == 2 else dirs
                for fn in names:
                    if len(rel.parts) == 2 and rel.parts[1] == "_System" or fn.endswith((".json", ".tmp", ".part", ".lock")) or fn.startswith((".", "~")) or fn in ("settings", "READ ME - Folder guide.txt"):
                        continue
                    yield Path(d) / fn

    def _give_files(self):
        self._files = time.monotonic()
        con = db.connect(self.db)
        try:
            known = {r["path"]: r for r in con.execute("SELECT * FROM here_files")}
            new = {}
            for p in self._papers():
                rel = p.relative_to(self.data).as_posix()
                try:
                    st = p.stat()
                    k = known.get(rel)
                    if k and (k["size"], k["mt"]) == (st.st_size, st.st_mtime_ns):
                        continue
                    data = p.read_bytes()
                except OSError:                                # open in another program: with the next look
                    continue
                sha = hashlib.sha256(data).hexdigest()
                if not k or k["sha"] != sha:
                    to = self._file(sha)
                    if not to.exists():
                        _put(to, self.box.lock(data, 1))
                    new[rel] = [sha, len(data)]
                con.execute("INSERT INTO here_files VALUES (?,?,?,?) ON CONFLICT(path) DO UPDATE SET sha = excluded.sha, size = excluded.size, mt = excluded.mt", (rel, sha, st.st_size, st.st_mtime_ns))
        finally:
            con.close()
        if new:
            self.engine.pack(new)

    def _file(self, sha):
        return self.folder / "Files" / sha[:2] / f"{sha}.apx"

    def _want(self, new):
        if not new:
            return
        con = db.connect(self.db)
        try:
            with db.tx(con):
                self.engine._state(con, "want", {**(self.engine._state(con, "want") or {}), **new})
        finally:
            con.close()

    def _fetch(self):
        con = db.connect(self.db)
        try:
            want = self.engine._state(con, "want") or {}
            left, root = dict(want), self.data.resolve()
            for rel, (sha, _size) in want.items():
                p = (self.data / rel).resolve()
                if not (p.is_relative_to(root / "files") or p.is_relative_to(root / "business")) or p.suffix == ".json":
                    left.pop(rel)                              # never outside the folders of Apex
                    continue
                try:
                    data = self.box.open(self._file(sha).read_bytes())
                    p.parent.mkdir(parents=True, exist_ok=True)
                    _put(p, data)
                except OSError:
                    continue                                   # not here yet, or the old one is open in a PDF reader
                st = p.stat()
                con.execute("INSERT INTO here_files VALUES (?,?,?,?) ON CONFLICT(path) DO UPDATE SET sha = excluded.sha, size = excluded.size, mt = excluded.mt", (rel, sha, st.st_size, st.st_mtime_ns))
                left.pop(rel)
            if left != want:
                with db.tx(con):
                    self.engine._state(con, "want", left)
            self.papers = len(left)
        finally:
            con.close()

    # ---------------- one at a time, for bills and payments
    def reserve(self, keys):
        """Before a bill is issued or a payment recorded: takes in the latest changes, and waits when another PC is doing the same this minute."""
        if not running(self.folder):
            raise Problem("OneDrive is not running on this PC. Start it first: bills and payments need the latest changes of the other PCs. Drafts can be saved without it.")
        with self.guard:
            try:
                self.round()
            except OSError as e:
                raise Problem("The OneDrive folder cannot be read at the moment, so this was not issued. Save it as a draft, and try again in a minute.") from e
            now, seen = time.time(), self.engine.seen()
            for f in (self.folder / "Marks").glob("*.apx"):
                if f.stem == self.me:
                    continue
                try:
                    d = self._load(f)
                except (OSError, ValueError):
                    raise Problem("Another PC is issuing a bill or a payment at this moment. Try again in a minute.") from None
                for k in keys:
                    m = d["marks"].get(k)
                    if m and seen.get(f.stem, 0) < m["n"] and now - m["at"] < HOLDS:
                        raise Problem(f"{d['name']} did the same step a moment ago, and its change has not arrived here. Try again in a minute, so that no number is given twice and nothing is paid twice.")
            mine = self.folder / "Marks" / f"{self.me}.apx"
            try:
                had = self._load(mine)["marks"]
            except (OSError, ValueError, KeyError):
                had = {}
            n = seen.get(self.me, 0) + 1
            _put(mine, self._lock({"name": self.name, "marks": {**{k: m for k, m in had.items() if now - m["at"] < HOLDS}, **{k: {"n": n, "at": now} for k in keys}}}))

    def remove(self, who):
        """The changes of this PC are not taken any more, from the last one that is here on."""
        o = self._others().get(who) or {"no": -1, "name": who}
        _put(self.folder / "Removed" / f"{who}.apx", self._lock({"no": o["no"], "name": o["name"], "upto": self.engine.seen().get(who, 0), "by": self.name, "at": db.now()}))
        self._others()

    # ---------------- housekeeping
    def snapshot(self):
        """The whole records as one locked file, so that a PC can join quickly."""
        with self.guard:
            self.engine.pack()
            part = self.data / "going.db"
            try:
                backup._whole(self.db, part)
                with contextlib.closing(sqlite3.connect(part)) as con:
                    for t in ("sessions", "errors"):
                        con.execute(f"DELETE FROM {t}")      # noqa: S608 - fixed names
                    con.execute("UPDATE settings SET value = json_set(value, '$.code', '', '$.until', '') WHERE key = 'office'")
                    con.commit()
                    con.execute("VACUUM")
                _put(self.folder / "Snapshots" / f"{datetime.now():%Y%m%d%H%M%S}-{self.me}.apx", self.box.lock(part.read_bytes(), 3))
            finally:
                part.unlink(missing_ok=True)
            for f in sorted((self.folder / "Snapshots").glob(f"*-{self.me}.apx"), reverse=True)[SNAPS:]:
                with contextlib.suppress(OSError):
                    f.unlink()

    def _together(self):
        """Many small files are slow for OneDrive, so this PC puts its older ones together. First the large one is there, then the small ones go."""
        box = self.folder / "Changes" / self.me
        one = sorted(f for f in box.glob("*.apx") if f.stem.isdecimal()) if box.is_dir() else []
        while len(one) >= PACK + LEAVE:
            part, one = one[:PACK], one[PACK:]
            _put(box / f"{part[0].stem}-{part[-1].stem}.apx", self._lock([self._load(f) for f in part]))
            for f in part:
                with contextlib.suppress(OSError):
                    f.unlink()

    def _daily(self):
        if time.monotonic() - self._day < 3600:
            return
        self._day = time.monotonic()
        today = f"{datetime.now():%Y%m%d}"
        if not any(f.name.startswith(today) for f in (self.folder / "Snapshots").glob("*.apx")):
            self.snapshot()
            self._together()

    def work(self, over, *_):
        """Goes on beside Apex until it closes."""
        time.sleep(random.random())                           # noqa: S311 - not all PCs in the same moment
        while True:
            try:
                n = self.round()
                self._daily()
                self.problem = "" if running(self.folder) else "OneDrive is not running on this PC. What you enter is saved here, and reaches the others when OneDrive runs again."
                if n:
                    LOG.info("%s changes came", n)
            except Problem as e:
                self.problem = str(e)
            except (OSError, sqlite3.Error, ValueError):
                LOG.exception("The exchange with OneDrive failed")
                self.problem = "The OneDrive folder cannot be used at the moment. What you enter is saved on this PC, and is sent as soon as the folder can be used."
            if over.wait(0 if self.wake.is_set() else EVERY):
                return
            self.wake.clear()

    def close(self):
        """The last changes go out before this PC is closed. Returns words when they could not."""
        try:
            if self.engine:
                self.round(files=True)
                self._say_here()
                with contextlib.suppress(OSError):
                    (self.folder / "Marks" / f"{self.me}.apx").unlink(missing_ok=True)
            return ""
        except (OSError, Problem, sqlite3.Error, ValueError):
            LOG.exception("The last changes could not be sent")
            return "Apex is closed. Its last changes could not be put in the OneDrive folder. They are saved on this PC, and are sent when Apex is opened here again."
        finally:
            if self.engine:
                self.engine.close()

    def status(self):
        """For the PCs page and the line at the top of Apex."""
        if not self.others:
            with contextlib.suppress(OSError):
                self._others()
        names = {k: v["name"] for k, v in self.others.items()}
        return {"pc": self.me, "name": self.name, "folder": str(self.folder), "problem": self.problem, "saved": self.last, "key": own(self.data).get("key", ""), "papers": getattr(self, "papers", 0),
                "late": [f"{names.get(k, 'A PC')} {w}" for k, w in self.lag.items()], "others": [{"pc": k, "name": v["name"], "version": v["version"], "at": v["at"]} for k, v in sorted(self.others.items(), key=lambda x: x[1]["name"])]}


def leave(data):
    """This PC works alone again, with all it has. The folder stays as it is for the others."""
    path = Path(data) / "apex.db"
    if path.exists():
        with contextlib.closing(db.connect(path)) as con:
            if db.version_of(con) >= 15:
                sync.unwatch(con)
                con.execute("DELETE FROM here_changes")
    o = own(data)
    if o:
        _remember(data, {**o, "ready": False})
