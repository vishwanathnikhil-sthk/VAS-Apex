"""Photos and documents kept with a task, a site day, a snag, a bill or an order. Each is stored once, under its own fingerprint, and never changed."""
import hashlib
import io
import os
import re
import secrets
from pathlib import Path

from .db import Problem, log, now, tx
from .sales import one

KINDS = {"task": "tasks", "site_day": "site_days", "snag": "snags", "change": "changes", "po": "pos", "vbill": "vbills", "project": "projects", "work": "work", "customer_order": "projects", "expense": "expenses", "money": "moneys", "opp": "opps", "design": "designs", "deliverable": "deliverables", "boq": "boqs", "offer": "offers", "handover": "papers", "test": "tests", "recovery": "recoveries"}
TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".dwg": "application/octet-stream", ".dxf": "application/octet-stream", ".txt": "text/plain", ".csv": "text/csv"}
MOST, WIDEST = 30, 1800


def private(path, words):
    """Writes a small file that only this person's account may read, from its first byte. On Windows it takes the rights of its folder, which is inside the person's own."""
    path = Path(path)
    part = path.with_name(f"{path.name}.{secrets.token_hex(4)}.part")
    try:
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            f.write(words)
            f.flush()
            os.fsync(f.fileno())
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def _photo(data):
    """Turned the right way up, made smaller, and without the place and phone details a camera adds."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        im = Image.open(io.BytesIO(data))
        if im.width * im.height > 60_000_000:
            raise Problem("That photo is too large. Use one under 60 megapixels.")
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((WIDEST, WIDEST))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=82)
        return out.getvalue()
    except Problem:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise Problem("That photo could not be opened. It may be damaged.") from None


def check(name, data):
    """(name, type, contents, fingerprint) of a file that Apex keeps, or the reason why it is refused."""
    name = re.sub(r"[^\w .()&+,-]", "_", Path(str(name).replace("\\", "/")).name)[-100:].strip() or "file"
    ext = Path(name).suffix.lower()
    if ext not in TYPES:
        raise Problem(f"{name}: Apex keeps PDF, photos, Excel, Word, drawings, text and CSV files.")
    if not data:
        raise Problem(f"{name} is empty.")
    if ext in (".jpg", ".jpeg", ".png"):
        data, name, ext = _photo(data), str(Path(name).with_suffix(".jpg")), ".jpg"
    elif ext == ".pdf" and b"%PDF-" not in data[:1024]:
        raise Problem(f"{name} is not a PDF.")
    return name, TYPES[ext], data, hashlib.sha256(data).hexdigest()


def add(con, user, folder, kind, rid, uploads):
    todo = [check(name, data) for name, data in uploads]
    if not todo:
        raise Problem("Choose a file first.")
    def room():
        one(con, KINDS[kind], rid, "record")
        if con.execute("SELECT COUNT(*) FROM files WHERE kind = ? AND ref_id = ?", (kind, rid)).fetchone()[0] + len(todo) > MOST:
            raise Problem(f"One record can hold {MOST} files.")
    room()                                                            # before anything is written to the disk
    for _n, _t, data, sha in todo:                                    # written first: a record never points to a missing file
        p = where(folder, sha)
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            part = p.with_name(f"{sha}.{secrets.token_hex(8)}.part")
            try:
                part.write_bytes(data)
                part.replace(p)
            finally:
                part.unlink(missing_ok=True)
    with tx(con):
        room()
        for name, typ, data, sha in todo:
            con.execute("INSERT INTO files (kind, ref_id, name, type, size, sha, at, user_id) VALUES (?,?,?,?,?,?,?,?)", (kind, rid, name, typ, len(data), sha, now(), user["id"]))
            log(con, user, kind, rid, "File added", name)
    return len(todo)


def where(folder, sha):
    return Path(folder) / "files" / sha[:2] / sha


def of(con, kind, *ids):
    if not ids:
        return {}
    out = {}
    for r in con.execute(f"SELECT f.*, u.name who FROM files f JOIN users u ON u.id = f.user_id WHERE f.kind = ? AND f.ref_id IN ({','.join('?' * len(ids))}) ORDER BY f.id", (kind, *ids)):  # noqa: S608 - only question marks are joined
        out.setdefault(r["ref_id"], []).append(dict(r))
    return out
