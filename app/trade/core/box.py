"""Documents, settings and counters in Apex's database instead of one file each (2.0.0).

The modules from Compass name every document by the path of its file. Those paths stay, and storage.read_json and storage.atomic_write_json
look here first: when the folder has a box, the JSON files in it are rows of the table docs. Photos, PDFs and logs are still files."""
import json
import os
import time
from contextlib import contextmanager

BOXES: dict = {}                       # {folder: Box}
FILES = ("_System/people/", "_System/work/", "_System/backups/", "_System/locks/", "_System/audit/", "_System/logs/", "_System/users.json")      # they belong to this PC


class Box:
    def __init__(self, root, connect, together):
        """connect() gives a connection to the database; together() is a transaction that takes in all that this thread saves."""
        self.root, self.connect, self.together = os.path.abspath(root), connect, together
        BOXES[self.root] = self

    def take_in(self):
        """The files that an older Apex kept. Each is taken in once, and put aside after that."""
        todo = []
        for d, _, files in os.walk(self.root):
            for fn in files:
                p = os.path.join(d, fn)
                if fn.endswith(".json") and not fn.startswith(".~") and rel_of(self, p):
                    todo.append((rel_of(self, p), p))
        if not todo:
            return 0
        with self.together() as con:
            for rel, p in todo:
                try:
                    with open(p, encoding="utf-8") as f:
                        json.loads(words := f.read())
                except (OSError, ValueError):
                    continue                                       # a damaged file stays where it is, and is not lost
                if not con.execute("SELECT 1 FROM docs WHERE path = ?", (rel,)).fetchone():
                    self._put(con, rel, words, os.stat(p).st_mtime_ns)
        for rel, p in todo:
            if self.has(rel):
                to = os.path.join(self.root, "_System", "backups", "_before 2.0", *rel.split("/"))
                os.makedirs(os.path.dirname(to), exist_ok=True)
                os.replace(p, to)
        return len(todo)

    def has(self, rel):
        return self._one("SELECT 1 FROM docs WHERE path = ?", rel) is not None

    def _one(self, sql, *a):
        con = self.connect()
        try:
            return con.execute(sql, a).fetchone()
        finally:
            con.close()

    def read(self, rel):
        r = self._one("SELECT data FROM docs WHERE path = ?", rel)
        return None if r is None else json.loads(r[0])

    @staticmethod
    def _put(con, rel, words, mt=None):
        last = con.execute("SELECT MAX(mt) FROM docs WHERE folder = ?", (rel.rpartition("/")[0],)).fetchone()[0] or 0
        con.execute("INSERT INTO docs (path, folder, data, mt) VALUES (?,?,?,?) ON CONFLICT(path) DO UPDATE SET data = excluded.data, mt = excluded.mt", (rel, rel.rpartition("/")[0], words, mt or max(time.time_ns(), last + 1)))

    def write(self, rel, data):
        with self.together() as con:
            self._put(con, rel, json.dumps(data, ensure_ascii=False, indent=1))

    def remove(self, rel):
        with self.together() as con:
            con.execute("DELETE FROM docs WHERE path = ?", (rel,))

    def scan(self, folder):
        """[(name, time, size)] of the documents in one folder."""
        con = self.connect()
        try:
            return [(r[0].rpartition("/")[2], r[1], r[2]) for r in con.execute("SELECT path, mt, LENGTH(data) FROM docs WHERE folder = ?", (folder,))]
        finally:
            con.close()

    def state(self, folder):
        """Something else after every change in the folder."""
        return tuple(self._one("SELECT COUNT(*), MAX(mt) FROM docs WHERE folder = ?", folder))

    @contextmanager
    def lock(self):
        """One at a time: the database lets one transaction save at once, and what is read inside it is what the one before saved."""
        with self.together():
            yield


def rel_of(box, path):
    rel = os.path.relpath(path, box.root).replace(os.sep, "/")
    return "" if rel.startswith("..") or any(rel.startswith(x) for x in FILES) else rel


def find(path):
    """(the box that holds this file or folder, its name there), or (None, "")"""
    if not BOXES:
        return None, ""
    p = os.path.abspath(path)
    for root, box in BOXES.items():
        if p.startswith(root + os.sep):
            rel = rel_of(box, p)
            return (box, rel) if rel else (None, "")
    return None, ""
