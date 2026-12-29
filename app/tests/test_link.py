"""Layer 2d: the private link between PCs, on real sockets (Release Gate 8, F3). Nothing on the network opens without a key."""
import contextlib
import http.client
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import PW

from apex import db, link
from apex.link import Guest, Host, LinkError

HERE = ("127.0.0.1",)


def free(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def sorry(why, saving, sent):
    return f"<h1>{why}</h1>{'saving' if saving else 'reading'}{' sent' if sent else ''}"


class Office:
    """A main PC: Apex itself on this PC only, and the link in front of it."""

    def __init__(self, w):
        from waitress import create_server
        self.w, self.path = w, w.app.config["DB"]
        self.srv = create_server(w.app, host="127.0.0.1", port=0, threads=8)
        threading.Thread(target=self.srv.run, daemon=True).start()
        self.find = free(socket.SOCK_DGRAM)
        self.open()

    def open(self, port=0):
        self.host = Host(self.path, self.srv.effective_port, "MAIN-PC", "9.9.9", port=port, find_port=self.find, address="127.0.0.1")

    def code(self):
        with contextlib.closing(db.connect(self.path)) as c:
            return link.new_code(c, self.w.u("owner"))

    def join(self, name="PC-2"):
        return link.join("127.0.0.1", self.code(), name, self.host.port)

    def guest(self, main, **kw):
        g = Guest(main, 0, sorry, find_port=self.find, to=HERE, **kw)
        self.guests.append(g)
        return g


@pytest.fixture
def office(w):
    o = Office(w)
    o.guests = []
    yield o
    for g in o.guests:
        g.close()
    o.host.close()
    o.srv.close()


def get(g, url, method="GET", body=None, **headers):
    c = http.client.HTTPConnection("127.0.0.1", g.page_port, timeout=30)
    c.request(method, url, body, {"Accept": "text/html", **headers})
    r = c.getresponse()
    return r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders()), c


def test_join_and_read_a_page(office):
    m = office.join("Reception")
    assert m["name"] == "MAIN-PC" and len(m["key"]) == 64
    g = office.guest(m)
    st, text, _h, c = get(g, "/sign-in")
    assert st == 200 and "Sign in" in text
    for _ in range(20):                                                 # the same link carries page after page
        c.request("GET", "/health")
        assert b"apex" in c.getresponse().read()
    r = office.w.con.execute("SELECT * FROM pcs").fetchone()
    assert r["name"] == "Reception" and r["seen_at"]
    assert [x["action"] for x in db.history(office.w.con, "pc", r["id"])] == ["Joined"]


def test_work_through_the_link(office):
    """Signs in, saves, and gets a large file whole."""
    import re
    g = office.guest(office.join())
    c = http.client.HTTPConnection("127.0.0.1", g.page_port, timeout=30)
    c.request("POST", "/sign-in", f"username=owner&password={PW.replace(' ', '+')}&next=/", {"Content-Type": "application/x-www-form-urlencoded", "Origin": f"http://127.0.0.1:{g.page_port}"})
    r = c.getresponse()
    r.read()
    assert r.status == 302
    cookie = r.getheader("Set-Cookie").split(";")[0]
    c.request("GET", "/customers/new", headers={"Cookie": cookie})
    csrf = re.search(r'name="csrf" value="([^"]+)"', c.getresponse().read().decode())[1]
    c.request("POST", "/customers/new", f"csrf={csrf}&name=Over+The+Link&state_code=36", {"Content-Type": "application/x-www-form-urlencoded", "Cookie": cookie, "Origin": f"http://127.0.0.1:{g.page_port}"})
    r = c.getresponse()
    r.read()
    assert r.status == 302 and office.w.con.execute("SELECT COUNT(*) FROM customers WHERE name = 'Over The Link'").fetchone()[0] == 1
    big = "x" * 3_000_000
    c.request("POST", "/customers/new", f"csrf={csrf}&name={big}", {"Content-Type": "application/x-www-form-urlencoded", "Cookie": cookie})
    r = c.getresponse()
    r.read()
    assert r.status == 400


def test_a_wrong_code_a_used_up_code_and_guessing(office):
    good = office.code()
    for bad, words in (("ABCD", "12 letters"), ("ABCDEFGHJKMN", "not accepted")):
        with pytest.raises(LinkError, match=words):
            link.join("127.0.0.1", bad, "X", office.host.port)
    assert link.join("127.0.0.1", link.show_code(good).lower(), "Typed with dashes", office.host.port)["id"]
    with db.tx(office.w.con):
        db.put_quiet(office.w.con, "office", {**db.get_setting(office.w.con, "office"), "until": "2020-01-01T00:00:00+00:00"})
    with pytest.raises(LinkError, match="not accepted"):
        link.join("127.0.0.1", good, "Late", office.host.port)
    good = office.code()
    for _ in range(link.WRONG_CODES):
        with pytest.raises(LinkError):
            link.join("127.0.0.1", "ABCDEFGHJKMN", "X", office.host.port)
    time.sleep(.2)
    with pytest.raises(LinkError, match="not accepted"):
        link.join("127.0.0.1", good, "After the guessing", office.host.port)


def test_nothing_opens_without_a_key(office):
    """A browser, a plain connection, a secure one without a key, and a made-up PC all get nothing."""
    p = office.host.port
    with socket.create_connection(("127.0.0.1", p), 5) as s:
        s.sendall(b"GET /sign-in HTTP/1.1\r\nHost: x\r\n\r\n")
        try:
            back = s.recv(4000)
        except OSError:
            back = b""
    assert b"HTTP" not in back and b"Apex" not in back
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    with pytest.raises(OSError), socket.create_connection(("127.0.0.1", p), 5) as s:
        ctx.wrap_socket(s)
    office.join()
    for who in ("pc:1", "pc:99", "pc:", "pc:-1", "pc:1 OR 1=1", "owner", "pc:²", ""):
        for key in (b"\0" * 32, b"x"):
            with pytest.raises((OSError, ValueError)):
                link._open("127.0.0.1", p, who, key)
    assert office.srv.effective_host == "127.0.0.1"


def test_a_removed_pc_is_cut_off_at_once(office):
    m = office.join()
    g = office.guest(m)
    st, _t, _h, c = get(g, "/health")
    assert st == 200
    office.w.con.execute("UPDATE pcs SET removed_at = ? WHERE id = ?", (db.now(), m["id"]))
    office.host.drop(m["id"])
    time.sleep(.2)
    with contextlib.suppress(http.client.HTTPException, OSError):
        c.request("GET", "/health")
        assert c.getresponse().status == 503
    st, text, _h, _c = get(g, "/sign-in")
    assert st == 503 and "no longer authorised" in text


def test_main_pc_off_then_back_at_another_address(office):
    m, kept = office.join(), []
    g = office.guest(m, remember=kept.append)
    office.host.close()
    for method, how in (("GET", "reading"), ("POST", "saving")):
        st, text, _h, _c = get(g, "/quotes/1", method)
        assert st == 503 and "MAIN-PC, cannot be reached" in text and how in text
    st, text, h, _c = get(g, "/quotes/1/save", "POST", "{}", **{"X-CSRF": "1"})
    assert st == 503 and h["Content-Type"] == "application/json" and "retained on this PC" in text
    office.open()                                                       # a new port stands in for a new address
    assert office.host.port != m["port"]
    assert get(g, "/health")[0] == 200 and kept[-1]["port"] == office.host.port


def test_a_large_save_while_the_main_pc_is_off(office):
    """The page that says "not saved" must arrive even when the window is still sending."""
    g = office.guest(office.join())
    office.host.close()
    st, text, _h, _c = get(g, "/files/project/1", "POST", b"x" * 9_000_000)
    assert st == 503 and "cannot be reached" in text


def test_strangers_cannot_use_up_the_main_pc(office):
    """A hundred and fifty connections that say nothing. They are dropped, and a joined PC still gets its pages."""
    m = office.join()
    base = threading.active_count()
    held = [socket.create_connection(("127.0.0.1", office.host.port), 5) for _ in range(150)]
    time.sleep(.5)
    assert threading.active_count() - base <= 101
    time.sleep(10)
    assert get(office.guest(m), "/health")[0] == 200
    for s in held:
        s.close()


def test_the_link_breaks_before_the_answer(office):
    """The main PC loses power while it works on a save: the person is told it may or may not be saved."""
    g = office.guest(office.join())
    with socket.create_server(("127.0.0.1", 0)) as dead:
        office.host.page_port = dead.getsockname()[1]
        threading.Thread(target=lambda: (lambda c: (c.recv(100), c.close()))(dead.accept()[0]), daemon=True).start()
        st, text, _h, _c = get(g, "/quotes/new", "POST", "a=b")
    assert st == 503 and "saving sent" in text


def test_finding_the_main_pc(office):
    assert [x["name"] for x in link.look_round(.6, office.find, HERE)] == ["MAIN-PC"]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(.4)
        s.sendto(b"hello", ("127.0.0.1", office.find))
        with pytest.raises(TimeoutError):
            s.recvfrom(100)


def test_a_dozen_pcs_at_once(office):
    ms = [office.join(f"PC-{n}") for n in range(12)]
    gs = [office.guest(m) for m in ms]

    def many(g):
        return sum(get(g, "/sign-in")[0] == 200 for _ in range(15))
    t = time.monotonic()
    with ThreadPoolExecutor(12) as ex:
        assert sum(ex.map(many, gs)) == 180
    assert time.monotonic() - t < 30
    time.sleep(.3)
    assert not office.host.live


def test_two_pcs_cannot_use_one_key_name(office):
    a, b = office.join("A"), office.join("B")
    with pytest.raises(OSError):
        link._open("127.0.0.1", office.host.port, f"pc:{a['id']}", bytes.fromhex(b["key"]))
