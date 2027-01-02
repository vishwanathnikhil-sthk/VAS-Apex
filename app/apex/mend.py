"""One document that two PCs changed and posted at the same time: the accounts are put right once, by one PC."""
from . import books, db
from .bridge import ORDER, STAGE


def mend(bridge, contested, no):
    """Two PCs changed one document at the same time, and both posted it. Exactly one of them, the one whose version did not count, puts the accounts right:
    what both posted is reversed, and the document that counts is posted again. Nothing is taken out of the books."""
    from core.storage import LAYOUT
    where, todo = {v: k for k, v in LAYOUT.items()}, set()
    for t, what, by in contested:
        if by != no:
            continue
        if t == "docs":
            f, _, name = what.rpartition("/")
            if where.get(f) in ORDER:
                todo.add((where[f], name[:-5]))
        else:
            todo |= {(f, what) for f, x in bridge.TABLE.items() if x == t}
    for f, ext in sorted(todo, key=lambda x: STAGE[x[0]]):
        with db.together(bridge.path) as con:
            old = con.execute("SELECT * FROM mirror WHERE folder = ? AND ext = ?", (f, ext)).fetchone()
            if not old:
                continue
            user = con.execute("SELECT * FROM users WHERE active = 1 ORDER BY role <> 'Owner', id LIMIT 1").fetchone()
            kind, t = bridge.KIND.get(f), bridge.TABLE.get(f)
            refs = [r["id"] for r in con.execute(f"SELECT id FROM {t} WHERE ext = ? OR ext LIKE ?", (ext, ext + "*%"))] if t else []      # noqa: S608 - fixed names
            for ref in refs if kind else []:
                level(con, user, kind, ref)
            con.execute("UPDATE mirror SET sig = '', ver = '' WHERE folder = ? AND ext = ?", (f, ext))
        bridge._run([(f, ext)], None)


def level(con, user, kind, ref):
    """Reverses what is posted for one document until it comes to nothing. An entry that was reversed on two PCs was taken back once too often: one of the reversals is reversed."""
    rows = con.execute("SELECT id, dated, reverses FROM entries WHERE kind = ? AND ref_id = ? ORDER BY id", (kind, ref)).fetchall()
    back = {}
    for r in rows:
        if r["reverses"]:
            back.setdefault(r["reverses"], []).append(r["id"])
    live = lambda i: not any(live(x) for x in back.get(i, []))      # noqa: E731
    for r in rows:
        if r["reverses"]:
            continue
        on = [x for x in back.get(r["id"], []) if live(x)]
        for x in on[1:]:
            books._undo(con, user, x, db.today(), "It was reversed on two PCs")
        if not on:
            books._undo(con, user, r["id"], max(db.today(), r["dated"]), "Posted on two PCs")
