"""Backups (F2, G1): one whole, checked file, taken while people work. Restoring keeps what it replaces.

A copy is the database with every sales, purchase and billing document inside it, so one file brings everything back.
Papers people attached and finished PDFs are large and do not change, so they are not in each copy. They go to the second place once."""
import contextlib
import logging
import os
import shutil
import sqlite3
import threading
import time
import zlib
from datetime import datetime
from pathlib import Path

from . import db
from .db import Problem

LOG = logging.getLogger("apex.backup")


class PapersHeld(OSError):
    """The records are back. Some of the papers beside them are not."""


def _copy(a, b):
    """A copy with its time. Written in full by Apex itself, so it is the same on every kind of drive."""
    shutil.copyfile(a, b)
    shutil.copystat(a, b)
    return Path(b)


SKIP = ("locks", "backups", "work")                   # inside business/_System: nothing to keep


def documents(data):
    """The records of the business folder: every document, setting, number counter and logo. Not PDFs and attachments."""
    root = Path(data) / "business"
    for f in sorted(root.rglob("*")) if root.is_dir() else []:
        rel = f.relative_to(root)
        if f.is_file() and not f.is_symlink() and not f.name.startswith(".") and not f.name.endswith((".tmp", ".lock")) and (f.suffix in (".json", ".jsonl") or "logos" in rel.parts) and not (rel.parts[0] == "_System" and len(rel.parts) > 1 and rel.parts[1] in SKIP):
            yield rel.as_posix(), f


def _put_in(copy, data):
    con = sqlite3.connect(copy)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS business_files (path TEXT PRIMARY KEY, data BLOB NOT NULL)")
        for name, f in documents(data):
            try:
                con.execute("INSERT OR REPLACE INTO business_files VALUES (?, ?)", (name, zlib.compress(f.read_bytes(), 6)))
            except FileNotFoundError:                # removed by someone while this ran
                continue
        con.execute("DELETE FROM sessions")                      # a copy lets nobody in: not with a sign-in, and not with a join code. The other PCs' keys stay, so they find the main PC again after a restore
        con.execute("UPDATE settings SET value = json_set(value, '$.code', '', '$.until', '') WHERE key = 'office'")
        con.commit()
        con.execute("VACUUM")                                    # what was taken out is not left in the empty pages
    finally:
        con.close()


MOST = 200 * 1024 * 1024                              # one document or logo is never near this; a damaged or made-up copy may say so
ALL = 4 * 1024 * 1024 * 1024                          # and all of them together


def _open_up(blob):
    d = zlib.decompressobj()
    try:
        out = d.decompress(blob, MOST)
    except zlib.error as e:
        raise OSError("A document in that backup is damaged, so nothing was changed.") from e
    if d.unconsumed_tail or not d.eof:
        raise OSError("A document in that backup is damaged, so nothing was changed.")
    return out


class _Documents:
    """Puts the documents of a copy in place, in one move. The folder is built completely beside the present one first, so a full disk or a damaged
    copy changes nothing. `undo` brings the present one back, `done` clears up. Attachments and PDFs stay."""

    def __init__(self, copy, data, keep):
        self.root = Path(data) / "business"
        stamp = f"{datetime.now():%Y%m%d-%H%M%S-%f}"
        self.new, self.old = self.root.with_name(f"business-{stamp}-new"), self.root.with_name(f"business-{stamp}-before-restore")
        self.keep, self.moved, self.swapped = keep, [], False
        con = sqlite3.connect(copy)
        try:
            self.has = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name = 'business_files'").fetchone())
            if self.has:
                self.new.mkdir(parents=True)
                size = 0
                for name, blob in con.execute("SELECT path, data FROM business_files"):
                    to = (self.new / name).resolve()
                    if to == self.new.resolve() or not to.is_relative_to(self.new.resolve()):
                        raise OSError("That file is not a sound Apex backup.")
                    to.parent.mkdir(parents=True, exist_ok=True)
                    whole = _open_up(blob)
                    size += len(whole)
                    if size > ALL:
                        raise OSError("The documents in that backup are far larger than they can be, so nothing was changed.")
                    to.write_bytes(whole)
                con.execute("DROP TABLE business_files")
                con.commit()
        except BaseException:
            shutil.rmtree(self.new, ignore_errors=True)
            raise
        finally:
            con.close()

    def swap(self):
        have = {f for _, f in documents(self.root.parent)}
        if self.has and self.root.is_dir():
            for f in sorted(self.root.rglob("*")):               # papers and PDFs are not in a copy: they move across
                rel = f.relative_to(self.root)
                if f.is_file() and f not in have and not f.name.endswith((".tmp", ".lock")) and not (self.new / rel).exists():
                    (self.new / rel).parent.mkdir(parents=True, exist_ok=True)
                    f.replace(self.new / rel)
                    self.moved.append(rel)
        if self.root.is_dir():                                   # a copy from before 0.4.0 has no documents: the present ones are only put aside
            self.root.replace(self.old)
        self.swapped = True
        if self.has:
            self.new.replace(self.root)

    def undo(self):
        if self.swapped and self.has and self.root.is_dir():
            self.root.replace(self.new)
        if self.old.is_dir():
            self.old.replace(self.root)
        for rel in self.moved:
            (self.new / rel).replace(self.root / rel)
        shutil.rmtree(self.new, ignore_errors=True)

    def done(self):
        if self.has and not self.keep:                           # they are inside the copy kept before this restore
            shutil.rmtree(self.old, ignore_errors=True)


def check(path):
    """True when the file opens, is not damaged, and is an Apex database."""
    try:
        alone = "" if Path(str(path) + "-wal").exists() else "&immutable=1"      # so a copy on a write-protected USB stick can be read too
        con = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro" + alone, uri=True)
        try:
            return (con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                    and con.execute("SELECT 1 FROM meta WHERE key = 'schema'").fetchone() is not None)
        finally:
            con.close()
    except (sqlite3.Error, OSError, ValueError):
        return False


def make(db_path, folder, why="manual"):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"apex-{datetime.now():%Y%m%d-%H%M%S-%f}-{why}.db"
    part = out.with_suffix(".part")
    try:
        _whole(db_path, part)
        _put_in(part, Path(db_path).parent)
        if not check(part):
            raise OSError("The backup copy did not pass its check.")
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)
    return out


def _whole(a, b):
    """The database as it stands, with what is still in its journal beside it."""
    with contextlib.closing(sqlite3.connect(a)) as src, contextlib.closing(sqlite3.connect(b)) as dst:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode = DELETE")


def listing(folder):
    folder = Path(folder)
    return sorted(folder.glob("apex-*.db"), reverse=True) if folder.is_dir() else []


def prune(folder, keep):
    """Keeps the newest `keep` daily copies, and as many made by hand. Copies taken before an upgrade or a restore are never pruned."""
    for why in ("daily", "manual"):
        for p in [p for p in listing(folder) if p.stem.rsplit("-", 1)[-1] == why][max(1, int(keep)):]:
            p.unlink(missing_ok=True)


def daily(db_path, folder, second="", keep=30):
    """Today's copy, once a day, with a second copy in another place when one is set (cloud folder or USB)."""
    day = f"apex-{datetime.now():%Y%m%d}-"
    made = next((p for p in listing(folder) if p.name.startswith(day) and p.stem.endswith("daily")), None)
    if not made:
        made = make(db_path, folder, "daily")
        prune(folder, keep)
    if second:
        target = Path(second) / made.name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_suffix(".part")
            try:
                _copy(made, part)
                if not check(part):
                    raise OSError("The second backup copy did not pass its check.")
                part.replace(target)
            finally:
                part.unlink(missing_ok=True)
            prune(second, keep)
    return made


def fit(folder, data):
    """Refuses a place that is wrong for the second copy."""
    if str(folder).startswith(("\\\\", "//")):                    # Windows would sign in to whatever PC the address names, by itself
        raise Problem("A folder on another PC is reached through a drive letter. In File Explorer, map the shared folder to a letter such as Z:, then enter that path here.")
    p = Path(folder)
    if not p.is_absolute() or not p.is_dir():
        raise Problem("That folder was not found on the PC that runs Apex. Create it first, then enter its full path.")
    real, own = p.resolve(), Path(data).resolve()
    if real == own or own in real.parents or real in own.parents and real == Path(real.anchor):
        raise Problem("Choose a folder of its own, outside Apex's own folder, best on another disk.")
    for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        if os.environ.get(k) and (Path(os.environ[k]).resolve() == real or Path(os.environ[k]).resolve() in real.parents):
            raise Problem("That folder belongs to Windows. Choose a folder of your own.")


MARK = "Apex second copy.txt"                          # says that the folders beside a backup were put there by Apex


def papers(folder):
    """Photos, attachments and PDFs: the files that are not in a copy of the database."""
    docs, root = {f for _, f in documents(folder)}, Path(folder).resolve()
    for f in [x for k in ("files", "business") for x in (Path(folder) / k).rglob("*")]:
        if not (f.is_symlink() or not f.is_file() or not f.resolve().is_relative_to(root) or f.suffix in (".part", ".tmp", ".lock") or f in docs or f.relative_to(folder).parts[:2] == ("business", "_System")):
            yield f


def _let_go(do, tries=5):
    """A PDF reader or a virus scanner can hold a file for a moment."""
    for n in range(tries):
        try:
            return do()
        except PermissionError:
            if n + 1 == tries:
                raise
            time.sleep(.1 * 2 ** n)


def copy_files(folder, second, held=None):
    """Photos and documents in the second place too. They never change, so only new ones are copied. held: takes the names of files that another program does not let go; without it, that is an error."""
    n = 0
    for f in papers(folder):
        to = Path(second) / f.relative_to(folder)
        if not (to.exists() and to.stat().st_size == f.stat().st_size and to.stat().st_mtime >= f.stat().st_mtime - 2):
            to.parent.mkdir(parents=True, exist_ok=True)
            part = to.with_name(to.name + ".part")
            try:
                _copy(f, part)
                _let_go(lambda part=part, to=to: part.replace(to))
            except PermissionError:
                if held is None:
                    raise
                LOG.exception("%s could not be put back", to)
                held.append(to.name)
                continue
            finally:
                part.unlink(missing_ok=True)
            n += 1
    return n


def mark_second(folder):
    p = Path(folder) / MARK
    if not p.exists():
        p.write_text("Apex keeps a second copy of its backups, photos, documents and PDFs in this folder. Keep them together.\n", encoding="utf-8")


def restore(copy, db_path, papers=False):
    """Put a backup back. Apex must be closed. The present data is kept beside it, never thrown away.
    The photos and papers beside it come back too when Apex put them there (MARK), or when the person said so (papers)."""
    copy, db_path = Path(copy), Path(db_path)
    if not check(copy):
        raise OSError("That file is not a sound Apex backup.")
    if db_path.exists() and copy.resolve() == db_path.resolve():
        raise OSError("That is the file in use now, not a backup.")
    db_path.parent.mkdir(parents=True, exist_ok=True)     # a new PC has no folder yet
    kept, sound = None, db_path.exists() and check(db_path)
    if db_path.exists():
        kept = make(db_path, db_path.parent / "backups", "before_restore") if sound else _copy(db_path, db_path.with_name(f"damaged-{datetime.now():%Y%m%d-%H%M%S-%f}.db"))
    part = db_path.with_suffix(".restoring")
    try:
        if Path(str(copy) + "-wal").exists():                    # a database copied by hand, with its journal beside it
            _whole(copy, part)
        else:
            _copy(copy, part)
        docs = _Documents(part, db_path.parent, keep=not sound)  # a damaged database has no whole copy, so its documents are kept as a folder
        try:
            docs.swap()
            for ext in ("-wal", "-shm"):
                Path(str(db_path) + ext).unlink(missing_ok=True)
            part.replace(db_path)
        except BaseException:
            docs.undo()
            raise
        docs.done()
    finally:
        part.unlink(missing_ok=True)
    if (papers or (copy.parent / MARK).is_file()) and copy.parent.resolve() != (db_path.parent / "backups").resolve() and any((copy.parent / k).is_dir() for k in ("files", "business")) and copy.parent.resolve() != db_path.parent.resolve():      # a restore from the second place brings the photos, papers and PDFs back
        copy_files(copy.parent, db_path.parent, held := [])
        if held:
            raise PapersHeld(f"The records are restored, but {len(held)} of the photos, papers and PDFs could not be put back, because another program has them open: {', '.join(held[:5])}. Close that program, or restart this PC, then restore the same backup again.")
    return kept


def _second(app, b):
    daily(app.config["DB"], app.config["DATA"] / "backups", b["folder"], b["keep"])
    if b["folder"]:
        copy_files(app.config["DATA"], b["folder"])
        mark_second(b["folder"])


def _in_onedrive(app, b):
    """The OneDrive folder that holds the records has one a day too."""
    to = app.config.get("TURN_BACKUPS")
    if to and not any(p.name.startswith(f"apex-{datetime.now():%Y%m%d}-") for p in listing(to)):
        daily(app.config["DB"], app.config["DATA"] / "backups", to, b["keep"])


def daily_backup(app, stop: threading.Event, every=1800):
    """Runs beside the server: one checked copy a day, and a second one in another place when that is set. Failures reach the error list."""
    while True:
        try:
            c = db.connect(app.config["DB"])
            try:
                b = db.get_setting(c, "backup")
                for part in (_second, _in_onedrive):                    # a USB disk that is not there must not stop the one in OneDrive, and the other way round
                    try:
                        part(app, b)
                    except (OSError, sqlite3.Error) as e:
                        LOG.exception("Daily backup failed")
                        if not c.execute("SELECT 1 FROM errors WHERE page = 'Daily backup' AND at >= ?", (db.today(),)).fetchone():
                            c.execute("INSERT INTO errors (at, who, page, detail) VALUES (?, 'Apex', 'Daily backup', ?)", (db.now(), str(e)))
            finally:
                c.close()
        except sqlite3.Error:
            LOG.exception("Daily backup could not open the data")
        if stop.wait(every):
            return
