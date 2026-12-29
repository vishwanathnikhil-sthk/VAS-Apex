"""v2.16 Backups of all the records.

A backup is one zip file: every document, PDF, attachment, setting and counter on the main PC, plus a
manifest (when, who, which PC, app version, how many files). It is written to a folder on THIS PC by default
(Documents/Apex Backups), so a problem with the shared or cloud folder does not take the backups with it.

  backup now      one click, any time (Admin)
  on a schedule   daily or weekly; the PC that has the schedule makes the backup while Apex is open
                  (at start-up and every half hour it checks whether one is due)
  keep            the newest N backups; older ones are deleted
  restore         never over the live folder: a backup is unpacked into a NEW folder. Check it, then point this PC
                  at it (and tell the team) - nothing is lost if the restore turns out to be the wrong one.
"""
import logging
import json
import shutil
import os
import re
import socket
import threading
import zipfile
from datetime import datetime, timedelta

PREFIX = "Apex backup "
SKIP_DIRS = {os.path.join("_System", "locks")}
MAN_MAX, ENTRIES_MAX = 1 << 20, 500_000        # a backup with more than this was not made by Apex
SCHEDULES = ("off", "daily", "weekly")


def default_dir():
    home = os.path.expanduser("~")
    docs = os.path.join(home, "Documents")
    return os.path.join(docs if os.path.isdir(docs) else home, "Apex Backups")


def _inside(child, parent):
    c, p = os.path.normcase(os.path.realpath(child)), os.path.normcase(os.path.realpath(parent))
    return c == p or c.startswith(p.rstrip(os.sep) + os.sep)


def check_dir(dest, root):
    """None when the folder is usable, else why not"""
    if not dest:
        return "Choose a folder for the backups."
    if _inside(root, dest):
        return "Select a separate folder for the backups. This folder contains the records themselves, which would be excluded from the backup."
    if _inside(dest, root):
        return "Keep backups outside the main PC: if the main PC is lost or a sync fails, the backups would be lost as well."
    try:
        os.makedirs(dest, exist_ok=True)
        t = os.path.join(dest, ".write-test")
        with open(t, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(t)
    except OSError as e:
        return f"Cannot write to {dest}: {e}"
    return None


def make(root, dest, user, version, keep=14, pc=None):
    """zip the main PC into dest; returns the backup's details"""
    err = check_dir(dest, root)
    if err:
        raise ValueError(err)
    stamp = datetime.now()
    name = f"{PREFIX}{stamp.strftime('%Y-%m-%d %H%M%S')}.zip"
    k = 1
    while os.path.exists(os.path.join(dest, name)):          # two backups in the same second (v4.3)
        k += 1
        name = f"{PREFIX}{stamp.strftime('%Y-%m-%d %H%M%S')}-{k}.zip"
    final, tmp = os.path.join(dest, name), os.path.join(dest, f".~{name}.{os.getpid()}.{id(stamp):x}.part")
    n, size, skipped = 0, 0, []
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for base, dirs, files in os.walk(root):
                rel = os.path.relpath(base, root)
                rel = "" if rel == "." else rel
                dirs[:] = [d for d in dirs if os.path.join(rel, d) not in SKIP_DIRS and not d.startswith(".~")
                           and not _inside(os.path.join(base, d), dest)]
                for fn in files:
                    if fn.startswith(".~") or fn.startswith(".write-test") or fn.endswith(".tmp"):
                        continue
                    full = os.path.join(base, fn)
                    if os.path.islink(full) or not _inside(full, root):      # a link to a file elsewhere is not our data
                        skipped.append(f"{os.path.join(rel, fn)} (a link to another place)")
                        continue
                    try:
                        z.write(full, os.path.join(rel, fn))
                        n += 1
                        size += os.path.getsize(full)
                    except (OSError, ValueError) as e:  # a file being written right now: skipped, not fatal - but reported
                        skipped.append(f"{os.path.join(rel, fn)} ({e.__class__.__name__})")
                        continue
            man = {"app": "Apex", "version": version, "made_at": stamp.isoformat(timespec="seconds"), "made_by": user,
                   "pc": pc or socket.gethostname(), "files": n, "bytes": size, "shared_folder": root,
                   "skipped": skipped[:200]}
            z.writestr("_backup_manifest.json", json.dumps(man, indent=1))
        with zipfile.ZipFile(tmp) as z:                 # read it back: a backup nobody can open is no backup
            bad = z.testzip()
            if bad:
                raise ValueError(f"The backup could not be read back ({bad}). Try again.")
        if not n:
            raise ValueError("No records were found to back up. No backup was made and the earlier backups are retained.")
        os.replace(tmp, final)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError as _ex:
                logging.getLogger("compass." + __name__).debug("core/backup.py make: %s", _ex)
    removed = prune(dest, keep) if n and not skipped else []      # an incomplete backup never pushes out a complete one
    return {"name": name, "path": final, "files": n, "bytes": os.path.getsize(final), "data_bytes": size,
            "made_at": man["made_at"], "removed": removed, "skipped": skipped}


_MAN_LOCK = threading.Lock()
_MAN_CACHE: dict = {}     # (path, size, mtime_ns) -> manifest: a zip is opened once, not on every listing / prune


def _manifest(full):
    try:
        st = os.stat(full)
    except OSError:
        return {"unreadable": True}
    key = (full, st.st_size, st.st_mtime_ns)
    with _MAN_LOCK:
        if key in _MAN_CACHE:
            return _MAN_CACHE[key]
    try:
        with zipfile.ZipFile(full) as z:
            man = _read_manifest(z)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, RecursionError):
        man = {"unreadable": True}
    with _MAN_LOCK:
        while len(_MAN_CACHE) >= 500:
            _MAN_CACHE.pop(next(iter(_MAN_CACHE)))
        _MAN_CACHE[key] = man
    return man


def _read_manifest(z):
    if z.getinfo("_backup_manifest.json").file_size > MAN_MAX:
        raise ValueError("not a manifest")
    with z.open("_backup_manifest.json") as f:
        man = json.loads(f.read(MAN_MAX + 1)[:MAN_MAX])
    if not isinstance(man, dict):
        raise ValueError("not a manifest")
    return man


def listing(dest):
    out = []
    if not dest or not os.path.isdir(dest):
        return out
    for fn in os.listdir(dest):
        if fn.startswith(PREFIX) and fn.endswith(".zip"):
            full = os.path.join(dest, fn)
            man = _manifest(full)
            try:
                st = os.stat(full)
            except OSError:                                      # removed or taken away while this ran
                continue
            out.append({"name": fn, "bytes": st.st_size, "made_at": man.get("made_at") or
                        datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                        "made_by": man.get("made_by") or "", "pc": man.get("pc") or "", "files": man.get("files"),
                        "version": man.get("version") or "", "ok": not man.get("unreadable")})
    def when(r):                                         # the second backup of one second is called ...-2, and it is the newer one
        m = re.fullmatch(re.escape(PREFIX) + r"(\d{4}-\d\d-\d\d \d{4,6})(?:-(\d+))?\.zip", r["name"])
        return (m[1], int(m[2] or 1)) if m else (r["name"][len(PREFIX):], 1)
    out.sort(key=when, reverse=True)
    return out


def prune(dest, keep):
    keep = max(int(keep or 0), 1)
    rows = listing(dest)
    removed = []
    for r in rows[keep:]:
        try:
            os.remove(os.path.join(dest, r["name"]))
            removed.append(r["name"])
        except OSError as _e:
            __import__('core.storage', fromlist=['log_storage']).log_storage(f"core/backup.py: {type(_e).__name__}: {_e}")
    return removed


def due(schedule, last_at, now=None):
    """is a scheduled backup due? last_at: ISO time of the last backup made from this PC"""
    if schedule not in ("daily", "weekly"):
        return False
    now = now or datetime.now()
    try:
        last = datetime.fromisoformat(last_at) if last_at else None
    except ValueError:
        last = None
    if not last:
        return True
    gap = timedelta(days=1 if schedule == "daily" else 7)
    return now - last >= gap - timedelta(minutes=30)


def restore(dest, name, target_parent=None):
    """unpack a backup into a new folder next to the backups; returns the folder"""
    base = os.path.basename(str(name or ""))
    if not (base.startswith(PREFIX) and base.endswith(".zip")):
        raise ValueError("That is not an Apex backup.")
    src = os.path.join(dest, base)
    if not os.path.exists(src):
        raise ValueError("Backup not found.")
    stamp = datetime.now().strftime("%Y-%m-%d %H%M")
    out = os.path.join(target_parent or dest, f"Apex data restored {stamp} from {os.path.splitext(os.path.basename(name))[0][len(PREFIX):]}")
    if os.path.exists(out):
        raise ValueError("That folder exists already. Wait a minute and try again.")
    try:
        with zipfile.ZipFile(src) as z:
            if "_backup_manifest.json" not in z.namelist():
                raise ValueError("This zip is not an Apex backup.")
            _read_manifest(z)
            if len(z.infolist()) > ENTRIES_MAX:
                raise ValueError("The backup holds more files than Apex ever writes; it was not restored.")
            if sum(m.file_size for m in z.infolist()) > shutil.disk_usage(target_parent or dest).free * 0.9:
                raise ValueError("There is not enough free space here for the unpacked backup.")
            root = os.path.normcase(os.path.realpath(out))
            for m in z.infolist():
                p = os.path.normcase(os.path.realpath(os.path.join(out, m.filename)))
                if not (p == root or p.startswith(root + os.sep)):
                    raise ValueError("The backup contains an unsafe path; it was not restored.")
                if (m.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError("The backup contains a link to another place; it was not restored.")
            for m in z.infolist():
                to = os.path.join(out, m.filename)
                if m.is_dir():
                    os.makedirs(to, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(to), exist_ok=True)
                left = m.file_size                                # never more than the zip says it holds
                with z.open(m) as a, open(to, "wb") as b:
                    while part := a.read(1 << 20):
                        left -= len(part)
                        if left < 0:
                            raise ValueError("The backup failed verification and was not restored.")
                        b.write(part)
    except (zipfile.BadZipFile, OSError, ValueError, EOFError) as e:
        shutil.rmtree(out, ignore_errors=True)            # never leave half a restored folder behind
        if isinstance(e, ValueError):
            raise
        raise ValueError(f"The backup could not be unpacked ({e.__class__.__name__}): it may be damaged.") from e
    try:
        os.remove(os.path.join(out, "_backup_manifest.json"))
    except OSError as _ex:
        logging.getLogger("compass." + __name__).debug("core/backup.py restore: %s", _ex)
    return out
