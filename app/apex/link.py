"""The private link between the PCs of one office. No web address, no browser, nothing outside the office network.

The main PC keeps the records and listens on one port. Every other PC opens the same Apex window, and its Apex carries
the pages over this link. Each PC has a key of its own, given once with a join code. The link is TLS with that key
(TLS-PSK, with a fresh exchange for every connection), so a PC without a key gets nothing, not even the sign-in page,
and nobody on the network can read or change what passes.
"""
import contextlib
import hashlib
import hmac
import json
import logging
import re
import secrets
import selectors
import socket
import ssl
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime, timedelta

from . import TEST, db

LOG = logging.getLogger("apex.link")
PORT, FIND_PORT = (8361, 8362) if TEST else (8061, 8062)
CIPHERS = "ECDHE-PSK-CHACHA20-POLY1305"
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"          # none that look alike
CODE_MINUTES, WRONG_CODES = 30, 20
IDLE, HALF, LAST = 300, 20, 2                          # seconds: a link on which nothing moves, one whose window has closed its side and waits for an answer, and one whose answer has begun
HELLO, GRACE = 10, 1                                   # seconds for the whole first message, and for the answer on its way when a PC is removed
ASKS, ASKERS, ASKING = 40, 100, 20                       # answers a second to one address, addresses answered in a second, and PCs that wait for approval
ASK = b"APEX1?"


class LinkError(Exception):
    """Words for the person at the PC."""

    refused = False                                    # the other side is there and does not know this PC


def pc_key(secret, pc):
    """The key of a PC that has the OneDrive folder of the office. Both sides work it out, so it is never sent."""
    return hmac.new(bytes.fromhex(secret), pc.encode(), hashlib.sha256).hexdigest()


# ------------------------------------------------------------------ one line of JSON each way, before the pages
def _say(s, **d):
    s.sendall(json.dumps(d).encode() + b"\n")


def _hear(s, most=4000, seconds=HELLO):
    """One message. The time is for all of it, so nobody can hold a place by sending a letter now and then. Nothing follows it until it is answered."""
    out, end, was = b"", time.monotonic() + seconds, s.gettimeout()
    while b"\n" not in out:
        left = end - time.monotonic()
        if left <= 0:
            raise OSError("the other side is too slow")
        s.settimeout(left)
        b = s.recv(4096)
        if not b or len(out) + len(b) > most:
            raise OSError("the other side closed")
        out += b
    s.settimeout(was)
    if not out.endswith(b"\n"):
        raise ValueError("more than one message")
    d = json.loads(out)
    if not isinstance(d, dict):
        raise ValueError("not a message")
    return d


def _alive(s):
    """Notices within half a minute that the other PC has gone to sleep or lost its cable."""
    s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for name, v in (("TCP_KEEPIDLE", 10), ("TCP_KEEPINTVL", 5), ("TCP_KEEPCNT", 3)):
        if hasattr(socket, name):
            with contextlib.suppress(OSError):
                s.setsockopt(socket.IPPROTO_TCP, getattr(socket, name), v)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


class _Answer:
    """Follows one answer of Apex as it passes, to know when all of it has come: by its length, or by its last chunk."""

    def __init__(self):
        self.head, self.left, self.chunks, self.rest, self.end = b"", None, None, b"", False      # chunks: None, or bytes of the present chunk still to come

    def take(self, data):
        if self.left is None and self.chunks is None:
            self.head += data
            head, end, data = self.head.partition(b"\r\n\r\n")
            if not end:
                self.head = self.head[-65536:]
                return
            low = head.lower()
            size = re.search(rb"\r\ncontent-length:[ \t]*(\d{1,15})", low)
            if re.match(rb"http/1\.\d (204|304)", low):
                self.left = 0
            elif re.search(rb"\r\ntransfer-encoding:[ \t]*chunked", low):
                self.chunks = 0
            else:
                self.left = int(size[1]) if size else 1 << 60      # with neither, it ends when the connection does
        if self.left is not None:
            self.left -= len(data)
        elif not self.end:
            self._chunks(self.rest + data)

    def _chunks(self, data):
        """Goes from chunk to chunk by the size each one gives, so nothing inside the answer can look like its end."""
        while True:
            if self.chunks:                                        # what is in the chunk, and the line end after it
                n = min(self.chunks, len(data))
                self.chunks, data = self.chunks - n, data[n:]
                if self.chunks:
                    self.rest = b""
                    return
            line, end, after = data.partition(b"\r\n")
            if not end:
                self.rest = data[-1024:]
                return
            try:
                size = int(line.split(b";")[0].strip() or b"x", 16)
            except ValueError:                                     # not as it should be: it ends when the connection does
                self.left = 1 << 60
                return
            if not size:                                           # the last one: its closing lines end with an empty one
                if after.startswith(b"\r\n") or b"\r\n\r\n" in after:
                    self.end = True
                else:
                    self.rest = data[-65536:]
                return
            self.chunks, data = size + 2, after

    def whole(self):
        return self.end or self.left is not None and self.left <= 0


class _Cut:
    """Tells the thread that carries a link to end it. Only that thread touches the link itself: a TLS connection closed from another one can fail or lose its cover."""

    def __init__(self):
        self.heard, self.bell = socket.socketpair()
        self.at, self.guard = None, threading.Lock()

    def now(self, grace=0):
        with self.guard:                                           # two may ask at once: the earlier end counts
            at = time.monotonic() + grace
            self.at = at if self.at is None else min(self.at, at)
        with contextlib.suppress(OSError):
            self.bell.send(b".")

    def close(self):
        for s in (self.heard, self.bell):
            with contextlib.suppress(OSError):
                s.close()


def _pump(near, far, first=b"", cut=None):
    """Carries bytes both ways. When the near side has finished sending, the answer still comes back. When the far side closes, or nothing
    moves for a while, it ends. Returns how much came back from the far side.
    One thread does both ways, because a TLS connection must not be read and written at the same moment. `cut` ends it from outside:
    nothing more is taken from the near side from that moment, and an answer on its way has the time given to go out."""
    out, got = {near: bytearray(), far: bytearray(first)}, 0
    other = {near: far, far: near}
    near.setblocking(False)
    far.setblocking(False)
    done, eof, asked, answer = None, set(), bool(first), _Answer()             # asked: the near side sent something and no answer has begun
    with selectors.DefaultSelector() as sel:
        for s in out:
            sel.register(s, selectors.EVENT_READ)
        if cut:
            sel.register(cut.heard, selectors.EVENT_READ)
        while True:
            if cut and cut.at is not None:
                if time.monotonic() >= cut.at:
                    return got
                eof.add(near)
                if cut.heard in sel.get_map():
                    sel.unregister(cut.heard)
            for s in out:
                want = (selectors.EVENT_READ if done is None and s not in eof and len(out[other[s]]) < 1 << 18 else 0) | (selectors.EVENT_WRITE if out[s] else 0)
                if s in sel.get_map():
                    sel.modify(s, want) if want else sel.unregister(s)
                elif want:
                    sel.register(s, want)
            if done is not None and not out[done]:
                return got
            takes = lambda s: done is None and s not in eof and len(out[other[s]]) < 1 << 18  # noqa: B023, E731
            held = [s for s in out if takes(s) and isinstance(s, ssl.SSLSocket) and s.pending()]      # already taken off the wire, so the wait would not see it. While its bytes cannot be taken on, it waits like the rest
            ready = {k.fileobj: ev for k, ev in sel.select(0 if held else max(0, cut.at - time.monotonic()) if cut and cut.at is not None else IDLE if not eof else HALF if asked else .1 if answer.whole() else LAST)}
            if not ready and not held:                           # the other PC hangs, or the window has gone
                return got
            for s in out:
                try:
                    if out[s] and ready.get(s, 0) & selectors.EVENT_WRITE:
                        del out[s][:s.send(out[s][:65536])]
                    if done is None and s not in eof and len(out[other[s]]) < 1 << 18 and (s in held or ready.get(s, 0) & selectors.EVENT_READ):
                        data = s.recv(65536)
                        if data:
                            out[other[s]] += data
                            if s is near:
                                asked, answer = True, _Answer()
                            else:
                                asked = False
                                answer.take(data)
                            got += len(data) if s is far else 0
                        elif s is near:
                            eof.add(s)
                        else:
                            done = near
                except (ssl.SSLWantReadError, ssl.SSLWantWriteError, BlockingIOError):
                    continue
                except OSError:
                    if s is near:
                        return got
                    done, out[far] = near, bytearray()


# ------------------------------------------------------------------ on the main PC
def office(con, make=True):
    v = db.get_setting(con, "office")
    if make and not v.get("id"):
        v = {"id": secrets.token_hex(8), "code": "", "until": "", "by": None}
        with db.tx(con):
            db.put_quiet(con, "office", v)
    return v


def turn_mark(secret, office_id, turn):
    """Shows that a PC with the secret of the OneDrive folder said this. Anyone on the network can answer a call."""
    return hmac.new(bytes.fromhex(secret), f"turn {office_id} {int(turn[0])} {turn[1]}".encode(), hashlib.sha256).hexdigest()


def new_code(con, user):
    """A code that lets PCs join for half an hour."""
    code = "".join(secrets.choice(LETTERS) for _ in range(12))
    until = (datetime.now(UTC) + timedelta(minutes=CODE_MINUTES)).isoformat(timespec="seconds")
    v = {**office(con), "code": code, "until": until, "by": user["id"]}
    with db.tx(con):
        db.put_quiet(con, "office", v)
        db.log(con, user, "pc", 0, "Join code generated", f"For {CODE_MINUTES} minutes")
    return code


def no_code(con):
    """Someone lost the right to add PCs: a code that person may have seen does not work any more. Call inside tx()."""
    v = db.get_setting(con, "office")
    if v.get("code"):
        db.put_quiet(con, "office", {**v, "code": "", "until": ""})


def code_now(con):
    v = office(con)
    return v["code"] if v["code"] and v["until"] > datetime.now(UTC).isoformat(timespec="seconds") else ""


def show_code(code):
    return "-".join(code[i:i + 4] for i in range(0, len(code), 4))


def clean_code(typed):
    return "".join(c for c in str(typed or "").upper() if c.isalnum())


class Host:
    """The main PC's side: hears new PCs, checks keys, and carries pages from Apex, which itself listens to this PC only."""

    def __init__(self, path, page_port, name, version, port=PORT, find_port=FIND_PORT, address="", turn=None):
        self.turn, self.heard = turn, {}                       # turn: [number, PC] when the records are in OneDrive. heard: when each PC last said that it is there
        self.path, self.page_port, self.name, self.version = path, page_port, name[:60], version
        self.names, self.told, self.asked = {}, 0, {}            # which PC each connection to the pages is of, and how many asked for this PC in the present second
        self.live, self.guard, self.wrong, self.seen, self.knocking = {}, threading.Lock(), {}, {}, threading.BoundedSemaphore(100)
        self.cuts, self.gone, self.inside = {}, set(), 0        # how to end each link, PCs removed since the start, and links past their first message
        self.on = True
        self.sock = socket.create_server((address, port), backlog=64)
        self.port = self.sock.getsockname()[1]
        self.find = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.find.bind((address, find_port))
        except OSError:                                         # PCs can still join by typing this PC's name
            LOG.warning("Port %s is in use, so other PCs cannot find this one automatically", find_port)
            self.find.close()
        with contextlib.closing(db.connect(path)) as con:
            v = office(con)
        self.office, self.proof = v["id"], turn_mark(v["secret"], v["id"], turn) if turn and v.get("secret") else ""
        for f in (self._accept, self._answer):
            threading.Thread(target=f, daemon=True).start()

    def _key(self, who):
        try:
            with contextlib.closing(db.connect(self.path)) as con:
                if who == "join":
                    return code_now(con).encode()
                if who == "office":                              # a PC that has the OneDrive folder
                    return bytes.fromhex(db.get_setting(con, "office").get("secret", "")) if self.turn else b""
                kind, _, n = (who or "").partition(":")
                r = con.execute("SELECT key FROM pcs WHERE id = ? AND removed_at IS NULL", (int(n),)).fetchone() if kind == "pc" and n.isascii() and n.isdigit() and len(n) < 10 else None
                return bytes.fromhex(r[0]) if r else b""
        except Exception:                                       # inside the TLS library an error would be lost
            LOG.exception("A key could not be read")
            return b""

    def _accept(self):
        while self.on:
            try:
                s, where = self.sock.accept()
            except OSError:
                return
            if not self.on:                                      # closed while waiting for a PC
                s.close()
                return
            with self.guard:
                full = self.inside >= 400
            if full or not self.knocking.acquire(blocking=False):      # strangers cannot use up this PC
                s.close()
                continue
            try:
                threading.Thread(target=self._one, args=(s, where[0]), daemon=True).start()
            except RuntimeError:                                 # no more threads for the moment
                self.knocking.release()
                s.close()

    def _one(self, raw, where):
        who, s, m = {"id": None, "code": b""}, None, None
        try:
            s = self._greet(raw, where, who)
            if s:
                try:
                    m = _hear(s)
                except (OSError, ValueError):
                    s.close()
                    s = None
            if s:
                with self.guard:                                 # counted before it leaves the queue, so the two limits have no gap between them
                    self.inside += 1
        finally:
            self.knocking.release()
        if s:
            try:
                self._serve(s, m, who, where)
            finally:
                with self.guard:
                    self.inside -= 1

    def _greet(self, raw, where, who):
        """The key is checked here. Nothing is said to a PC without one."""
        try:
            raw.settimeout(10)
            _alive(raw)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)        # one for each connection, so the name offered is known for sure
            ctx.maximum_version = ctx.minimum_version = ssl.TLSVersion.TLSv1_2          # keys without certificates need 1.2
            ctx.set_ciphers(CIPHERS)
            ctx.options |= ssl.OP_NO_RENEGOTIATION               # so that reading never waits for writing, nor writing for reading (_pump)

            def key(name):
                who["id"] = name
                k = b"" if name == "join" and self._barred(where) else self._key(name)
                who["code"] = k if name == "join" else b""
                return k or secrets.token_bytes(32)          # no key: refused as a wrong one is. Without any, the link closes so early that Windows can lose the refusal
            ctx.set_psk_server_callback(key)
            return ctx.wrap_socket(raw, server_side=True)
        except (OSError, ValueError):
            if who["id"] == "join":
                self._wrong_code(where)
            raw.close()
            return None

    def _serve(self, s, m, who, where):
        try:
            if who["id"] == "join":
                self._join(s, m, where, who["code"])
            elif who["id"] == "office":
                self._enter(s, m)
            elif m.get("do") == "pages":
                self._pages(s, who["id"])
            else:
                self.heard[int(who["id"].split(":")[1])] = -1e9 if m.get("do") == "bye" else time.monotonic()
                _say(s, ok=True, name=self.name, version=self.version)
        except (OSError, ValueError):
            pass
        except Exception:
            LOG.exception("A link from %s failed", where)
        finally:
            with contextlib.suppress(OSError):
                s.close()

    def _wrong_code(self, where):
        """Counted for each address, so one bad PC on the network cannot take the code away from the others."""
        if self._barred(where):                                  # its half hour runs already, and does not begin again with each try
            return
        try:
            with contextlib.closing(db.connect(self.path)) as con:
                if not code_now(con):
                    return
        except Exception:
            LOG.exception("The join code could not be read")
            return
        t = time.monotonic()
        with self.guard:
            for x in [x for x, (_, at) in self.wrong.items() if t - at > CODE_MINUTES * 60]:
                del self.wrong[x]
            if len(self.wrong) < 5000 or where in self.wrong:
                self.wrong[where] = (self.wrong.get(where, (0, 0))[0] + 1, t)
        LOG.warning("An incorrect join code was received from %s", where)

    def _barred(self, where):
        """After too many wrong codes, this address waits half an hour."""
        with self.guard:
            n, at = self.wrong.get(where, (0, 0))
        return n >= WRONG_CODES and time.monotonic() - at < CODE_MINUTES * 60

    def _join(self, s, m, where="", code=b""):
        name = "".join(c for c in str(m.get("name") or "PC") if c.isprintable())[:60].strip() or "PC"
        key = secrets.token_hex(32)
        with contextlib.closing(db.connect(self.path)) as con:
            with db.tx(con):                                     # looked at again now: the code may have ended, or the person who made it may be switched off, since this PC knocked
                by = con.execute("SELECT * FROM users WHERE id = ? AND active = 1 AND role IN ('Owner', 'Admin')", (office(con)["by"],)).fetchone()
                good = by and code and secrets.compare_digest(code, code_now(con).encode())
                n = not good or con.execute("INSERT INTO pcs (name, key, added_by, created_at) VALUES (?,?,?,?)", (name, key, by["id"], db.now())).lastrowid
                if good:
                    db.log(con, by, "pc", n, "Joined", name)
        if not good:
            return _say(s, ok=False)
        with self.guard:
            self.wrong.pop(where, None)
        _say(s, ok=True, id=n, key=key, office=self.office, name=self.name)

    def _enter(self, s, m):
        """A PC of the OneDrive folder. It is added by itself the first time. One that was removed stays out, and could come back under another name:
        so once a PC was removed, one that is not known waits until the Owner or an Admin lets it in."""
        name, pc = "".join(c for c in str(m.get("name") or "PC") if c.isprintable())[:60].strip() or "PC", str(m.get("pc") or "")
        with contextlib.closing(db.connect(self.path)) as con, db.tx(con):
            v = office(con, make=False)
            key = pc_key(v["secret"], pc)
            r = con.execute("SELECT id FROM pcs WHERE key = ? AND removed_at IS NULL", (key,)).fetchone()
            by = con.execute("SELECT * FROM users WHERE active = 1 AND role = 'Owner' ORDER BY id LIMIT 1").fetchone()
            ask = v.get("ask", {})
            why = "" if r else "removed" if key in v.get("out", {}).values() or not re.fullmatch(r"[0-9a-f]{16}", pc) else "empty" if not by else "ask" if v.get("out") else ""
            n = r["id"] if r else None
            if why == "ask" and key not in ask:
                if len(ask) >= ASKING:                           # those that wait keep their place, however many come after them
                    why = "full"
                else:
                    db.put_quiet(con, "office", {**v, "ask": {**ask, key: name}})
            if not r and not why:
                n = con.execute("INSERT INTO pcs (name, key, added_by, created_at) VALUES (?,?,?,?)", (name, key, by["id"], db.now())).lastrowid
                db.log(con, None, "pc", n, "Joined", f"{name}, through the OneDrive folder")
        _say(s, ok=not why, why=why, id=n, office=self.office, name=self.name)

    def in_use(self, seconds=90):
        """Another PC has Apex open."""
        with self.guard:
            live = bool(self.live)
        return live or any(time.monotonic() - t < seconds for t in list(self.heard.values()))

    def _pages(self, s, who):
        n = int(who.split(":")[1])
        self.heard[n] = time.monotonic()
        self._seen(n)
        with contextlib.closing(db.connect(self.path)) as con:      # it may have been removed since its key was checked. Not under the guard: the records can be busy, and the other PCs go on
            pc = con.execute("SELECT name FROM pcs WHERE id = ? AND removed_at IS NULL", (n,)).fetchone()
        cut = _Cut()
        try:
            up = socket.create_connection(("127.0.0.1", self.page_port), timeout=10)
        except OSError:
            cut.close()
            raise
        try:
            with self.guard:
                ok = pc and self.on and n not in self.gone      # one that is removed at this moment is in there
                if ok:
                    self.names[up.getsockname()[1]] = pc["name"]
                    self.live[s], self.cuts[s] = n, cut
            _say(s, ok=bool(ok))
            if ok:
                _pump(s, up, cut=cut)
        finally:
            with self.guard:
                self.names.pop(up.getsockname()[1], None)
                self.live.pop(s, None)
                self.cuts.pop(s, None)
            up.close()
            cut.close()

    def _seen(self, n):
        with self.guard:
            due = time.monotonic() - self.seen.get(n, -1e9) > 60
            if due:
                self.seen[n] = time.monotonic()
        if due:
            with contextlib.closing(db.connect(self.path)) as con:
                con.execute("UPDATE pcs SET seen_at = ? WHERE id = ?", (db.now(), n))

    def drop(self, n):
        """Cuts a removed PC off at once, not when it next connects. Nothing more is taken from it; the answer on its way, which may be this very page, still goes out."""
        with self.guard:
            self.gone.add(n)
            for s, x in self.live.items():
                if x == n:
                    self.cuts[s].now(GRACE)

    def name_at(self, port):
        """The name of the PC whose link carries this connection to the pages. Empty for a window on this PC."""
        with self.guard:
            return self.names.get(int(port or 0), "")

    def in_use_now(self):
        """The numbers of the PCs that have a page open or on its way."""
        with self.guard:
            return set(self.live.values())

    def _often(self, where):
        """This address, or all together, asked too often in this second. A PC that looks for this one asks a few times."""
        now = int(time.monotonic())
        if now != self.told:
            self.told, self.asked = now, {}
        n = self.asked.get(where, 0) + 1
        if n > ASKS or len(self.asked) >= ASKERS and where not in self.asked:
            return True
        self.asked[where] = n
        return False

    def _answer(self):
        while self.on:
            try:
                m, where = self.find.recvfrom(64)
                if m == ASK and not self._often(where[0]):
                    self.find.sendto(json.dumps({"apex": 1, "name": self.name, "office": self.office, "port": self.port, **({"turn": self.turn, "proof": self.proof} if self.turn else {})}).encode(), where)
            except ConnectionError:                              # Windows says so when a PC that asked has gone
                continue
            except OSError:
                return

    def close(self):
        self.on = False
        with self.guard:
            for cut in self.cuts.values():
                cut.now()
        for s in (self.sock, self.find):
            with contextlib.suppress(OSError):
                s.shutdown(socket.SHUT_RDWR)                     # wakes the thread that waits on it
        for s in (self.sock, self.find):
            with contextlib.suppress(OSError):
                s.close()


# ------------------------------------------------------------------ on the other PCs
def _everyone():
    """The broadcast address of each network card, because Windows sends the general one out of one card only."""
    if sys.platform == "darwin":                                 # a Mac can take half a minute to look up its own name, but its cards say the address
        try:
            got = subprocess.run(["/sbin/ifconfig"], capture_output=True, text=True, timeout=5).stdout      # noqa: S603 - the Mac's own list of its network cards
        except (OSError, subprocess.SubprocessError):
            LOG.exception("The network cards could not be listed")
            got = ""
        return ["255.255.255.255", *dict.fromkeys(re.findall(r"broadcast ([\d.]+)", got))]
    try:
        mine = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        mine = []
    return ["255.255.255.255", *{x.rsplit(".", 1)[0] + ".255" for x in mine if not x.startswith("127.")}]


def look_round(seconds=1.5, find_port=FIND_PORT, to=None):
    """Main PCs that answer on this network."""
    out = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(.25)
        end = time.monotonic() + seconds
        nxt = 0
        while (t := time.monotonic()) < end:
            if t >= nxt:
                nxt = t + .5
                for x in to or _everyone():
                    with contextlib.suppress(OSError):
                        s.sendto(ASK, (x, find_port))
            try:
                d, where = s.recvfrom(1000)
                m = json.loads(d)
                if m.get("apex") == 1:
                    at = {"name": str(m["name"])[:60], "office": str(m["office"])[:64], "address": where[0], "port": int(m["port"])}
                    if m.get("turn"):
                        at["turn"], at["proof"] = [int(m["turn"][0]), str(m["turn"][1])[:32]], str(m.get("proof") or "")[:64]
                    if 0 < at["port"] < 65536 and len(out) < 50:
                        out[at["office"], at["address"], at["port"]] = at
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
    return list(out.values())


def _open(address, port, who, key, seconds=6):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE         # there are no certificates: the shared key proves both sides
    ctx.maximum_version = ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.set_ciphers(CIPHERS)
    ctx.options |= ssl.OP_NO_RENEGOTIATION
    ctx.set_psk_client_callback(lambda _hint: (who, key))
    raw = socket.create_connection((address, port), timeout=seconds)
    try:
        _alive(raw)
        return ctx.wrap_socket(raw)
    except (OSError, ValueError):
        raw.close()
        raise


def join(address, code, name, port=PORT):
    """Joins the office. Returns what this PC must remember."""
    code = clean_code(code)
    if len(code) != 12:
        raise LinkError("A join code has 12 letters and numbers. Check it on the main PC.")
    try:
        s = _open(address, port, "join", code.encode())
    except ssl.SSLError as e:
        raise LinkError("The join code was not accepted. Codes last 30 minutes, so create a new one on the main PC.") from e
    except (OSError, ValueError, OverflowError) as e:            # a name that cannot be a PC gives ValueError
        raise LinkError(f"{address[:60]} could not be reached. Check that it is on, that Apex runs on it, and that both PCs are on the same network.") from e
    with contextlib.closing(s):
        try:
            _say(s, do="join", name=name)
            m = _hear(s)
            if not m.get("ok"):
                raise LinkError("The join code has expired. Create a new one on the main PC.")
            return {"id": int(m["id"]), "key": str(m["key"]), "office": str(m["office"]), "name": str(m["name"]), "address": address, "port": port}
        except (OSError, ValueError, KeyError) as e:
            raise LinkError("The main PC did not finish. Try again.") from e


def enter(address, port, secret, pc, name):
    """This PC has the OneDrive folder of the office, so the PC that has the records open lets it in. Returns what `Guest` needs."""
    try:
        s = _open(address, port, "office", bytes.fromhex(secret))
        with contextlib.closing(s):
            _say(s, do="enter", pc=pc, name=name)
            m = _hear(s)
            if not m.get("ok"):
                e = LinkError({"empty": f"First create the Owner in Apex on {str(m.get('name'))[:60]}.", "ask": "This PC is not approved yet. Ask the Owner or an Admin to approve it in Apex, under PCs. It then opens by itself.",
                                 "full": "Too many PCs are waiting for approval. Ask the Owner or an Admin to clear the list in Apex, under PCs."}.get(
                    m.get("why"), "This PC was removed from Apex. Ask the Owner or an Admin."))
                e.refused = True
                raise e
            return {"id": int(m["id"]), "key": pc_key(secret, pc), "office": str(m["office"]), "name": str(m["name"]), "address": address, "port": port}
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise LinkError("The PC that has the records open did not answer. Try again.") from e


class Guest:
    """The other PC's side: the Apex window here talks to this, and this carries every page over the link."""

    def __init__(self, main, page_port, cannot, remember=None, find_port=FIND_PORT, to=None):
        self.main, self.cannot, self.remember, self.find_port, self.to = dict(main), cannot, remember, find_port, to
        self.room = threading.BoundedSemaphore(200)
        self.guard, self.search = threading.Lock(), threading.Lock()     # the second is held while the network is searched, so pages that find the main PC go on meanwhile
        self.sock = socket.create_server(("127.0.0.1", page_port), backlog=64)
        self.page_port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def reach(self):
        """An open link, or LinkError. If the main PC has a new address, finds it again by itself."""
        with self.guard:
            m = self.main
        who, key = f"pc:{m['id']}", bytes.fromhex(m["key"])
        try:
            return _open(m["address"], m["port"], who, key)
        except ssl.SSLError as e:
            refused = None if isinstance(e, ssl.SSLEOFError) else e       # hung up on, which is not the same as turned away
        except OSError:
            refused = None
        with self.search:
            if (self.main["address"], self.main["port"]) == (m["address"], m["port"]):
                for x in look_round(1.2, self.find_port, self.to):
                    if x["office"] != m["office"] or (x["address"], x["port"]) == (m["address"], m["port"]):
                        continue
                    try:                                         # anyone can answer the call; only the main PC has the key, so it is believed after that
                        s = _open(x["address"], x["port"], who, key)
                    except (OSError, ValueError, OverflowError):
                        continue
                    with self.guard:
                        self.main = {**self.main, "address": x["address"], "port": x["port"]}
                    if self.remember:
                        self.remember(self.main)
                    return s
            new = self.main
        if (new["address"], new["port"]) != (m["address"], m["port"]):
            try:
                return _open(new["address"], new["port"], who, key)
            except ssl.SSLError as e:
                refused = None if isinstance(e, ssl.SSLEOFError) else e
            except OSError:
                pass
        if refused:
            no = LinkError("This PC is no longer authorised. Ask the Owner or an Admin for a new join code.")
            no.refused = True
            raise no from refused
        raise LinkError(f"The main PC, {m['name']}, cannot be reached. It may be off, asleep, or on another network.")

    def here(self, leaving=False):
        """Tells the main PC that Apex is open on this one, or that it closes: then it is not searched for, as the window has gone and nobody waits for it."""
        m = self.main
        s = _open(m["address"], m["port"], f"pc:{m['id']}", bytes.fromhex(m["key"]), 2) if leaving else self.reach()
        with contextlib.closing(s):
            _say(s, do="bye" if leaving else "here")
            return bool(_hear(s).get("ok"))

    def _accept(self):
        while True:
            try:
                s, _ = self.sock.accept()
            except OSError:
                return
            if not self.room.acquire(blocking=False):
                s.close()
                continue
            try:
                threading.Thread(target=self._one, args=(s,), daemon=True).start()
            except RuntimeError:                                 # no more threads for the moment
                self.room.release()
                s.close()

    def _one(self, s):
        try:
            self._carry(s)
        finally:
            self.room.release()

    def _carry(self, s):
        try:
            s.settimeout(120)
            first = s.recv(65536)
            if not first:
                return
            try:
                up = self.reach()
                up.settimeout(15)
                _say(up, do="pages")
                if not _hear(up).get("ok"):
                    raise OSError("refused")
            except LinkError as e:
                return self._sorry(s, first, str(e))
            except (OSError, ValueError):
                return self._sorry(s, first, "The main PC answered, but Apex on it is not ready. Try again in a minute.")
            with contextlib.closing(up):
                if not _pump(s, up, first):
                    s.settimeout(20)
                    self._sorry(s, first, "The link to the main PC was lost before it answered.", sent=True)
        except OSError:
            pass
        finally:
            with contextlib.suppress(OSError):
                s.close()

    def _sorry(self, s, first, why, sent=False):
        """Says so in the window itself. A save in the background gets the same words as data."""
        head = first.split(b"\r\n\r\n", 1)[0].lower()
        if b"x-csrf" in head:
            kind, body = "application/json", json.dumps({"error": why + " Your entries are retained on this PC."})
        elif b"text/html" in head:
            kind, body = "text/html; charset=utf-8", self.cannot(why, saving=head.startswith(b"post"), sent=sent)
        else:
            kind, body = "text/plain; charset=utf-8", why
        b = body.encode()
        s.sendall(f"HTTP/1.1 503 Apex\r\nContent-Type: {kind}\r\nContent-Length: {len(b)}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n".encode() + b)
        with contextlib.suppress(OSError):                       # the rest of a large save is read and dropped, or the window would show an error page of its own
            s.shutdown(socket.SHUT_WR)
            s.settimeout(3)
            while s.recv(65536):
                pass

    def close(self):
        with contextlib.suppress(OSError):
            self.sock.close()
