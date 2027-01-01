"""The Apex window: Microsoft Edge WebView2 inside a normal Windows window, with Apex's own title bar.

The title bar is done as in Compass 5: the window stays a normal Windows window, so moving, snapping, resizing and scaling
are done by Windows. Its title strip is taken away and the page says which part of it moves the window (app-region: drag).
Each step is checked. If one fails, the standard title bar stays and the page draws no buttons, so the window always opens and closes.
"""
import json
import logging
import threading
from urllib.parse import urlsplit

from . import pc

LOG = logging.getLogger("apex.window")
MIN_W, MIN_H = 800, 560
_KEEP = []


def order(source, body, own, main):
    """(what, arg) when a message may be followed, or None. It must come from a page of Apex itself, and say one of the few things that Apex's own buttons say.
    `own` is the set of addresses that this window opened. `main` is True on the main PC, the only one where the network rule is asked for."""
    s = urlsplit(str(source or ""))
    if s.scheme != "http" or s.hostname != "127.0.0.1" or f"http://{s.netloc}" not in own:
        return None
    m = json.loads(body)
    if not (isinstance(m, list) and len(m) == 3 and m[0] == "apex" and isinstance(m[1], str)):
        return None
    d = json.loads(m[1])
    if not (isinstance(d, list) and len(d) == 2 and isinstance(d[0], str)):
        return None
    what, arg = d
    if what == "pull":
        ok = isinstance(arg, list) and len(arg) == 3 and arg[0] in ("n", "nw", "ne") and all(type(x) in (int, float) and abs(x) < 100_000 for x in arg[1:])
    else:
        ok = what in ("min", "max", "close", "grab") or what == "allow" and main
    return (what, arg) if ok else None


class Window:
    def __init__(self, title, first_url, on_ready, on_lost, store, own=lambda: set(), main=lambda: False):
        """on_ready(own_bar) runs in the background once the window is up; on_lost(address) when a page cannot be reached."""
        self.title, self.first, self.on_ready, self.on_lost, self.store = title, first_url, on_ready, on_lost, store
        self.own, self.main = own, main                                    # the addresses of Apex's own pages, and whether this is the main PC
        self.region, self.browser, self.up, self.grabbed, self.broken = False, None, threading.Event(), None, ""

    def run(self):
        import webview
        from webview.platforms import edgechromium, winforms
        if not winforms.is_chromium:                                       # pywebview would quietly use Internet Explorer, which cannot show Apex
            raise RuntimeError("WebView2 is not on this PC")
        self._patch(edgechromium.EdgeChrome)
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
        self.win = webview.create_window(self.title, url=self.first, width=1400, height=880, min_size=(MIN_W, MIN_H), maximized=True, text_select=True, background_color="#191919")
        self.win.events.shown += lambda: threading.Thread(target=self._shown, daemon=True).start()
        webview.start(gui="edgechromium", private_mode=False, storage_path=str(self.store))
        if self.broken:
            raise RuntimeError("WebView2 did not start. " + self.broken)

    def go(self, url):
        if self.browser:                                                   # also when it is the address on screen already
            self._on_screen(lambda: self.browser.CoreWebView2.Navigate(url))
        else:
            self.win.load_url(url)

    def _patch(self, edge):
        """Three small additions to pywebview: title bar regions, messages from the page's own buttons, and pages that cannot be reached."""
        ready, note, done = edge.on_webview_ready, edge.on_script_notify, edge.on_navigation_completed

        def on_ready(this, sender, args):
            try:
                if not args.IsSuccess:
                    self.broken = str(args.InitializationException)[:500]
                else:
                    self.browser, s = sender, sender.CoreWebView2.Settings      # first: an older WebView2 has all but the next line
                    s.IsNonClientRegionSupportEnabled = True
                    self.region = bool(s.IsNonClientRegionSupportEnabled)
            except Exception:                                                # an older WebView2: the standard title bar stays
                LOG.warning("No title bar support", exc_info=True)
            result = ready(this, sender, args)
            if self.browser:
                self.browser.CoreWebView2.Settings.AreBrowserAcceleratorKeysEnabled = True          # find on page, print, reload: pywebview turns them off
            self.up.set()
            return result

        def on_note(this, sender, args):
            try:
                body = args.get_WebMessageAsJson()
                m = json.loads(body)
                if isinstance(m, list) and m[:1] == ["apex"]:
                    if d := order(args.Source, body, self.own(), self.main()):
                        self._told(*d)
                    else:
                        LOG.warning("A message that is not from Apex's own buttons was left alone")
                    return None
            except Exception:
                LOG.exception("A message from the page failed")
                return None
            return note(this, sender, args)

        def on_done(this, sender, args):
            try:
                if not args.IsSuccess and int(args.WebErrorStatus) in (6, 7, 10, 11, 12, 13):          # not reached, timed out, reset, no connection
                    threading.Thread(target=self.on_lost, args=(str(sender.Source),), daemon=True).start()
            except Exception:
                LOG.exception("The page state could not be read")
            return done(this, sender, args)
        edge.on_webview_ready, edge.on_script_notify, edge.on_navigation_completed = on_ready, on_note, on_done

    def _shown(self):
        if not self.up.wait(60):
            self.broken = "It gave no answer in a minute."
        if self.broken:                                                    # an empty window is of no use to anyone
            LOG.error("WebView2 did not start: %s", self.broken)
            self._on_screen(self.win.native.Close)
            return
        own = self.region and self._own_bar()
        LOG.info("Window is up. Own title bar: %s", own)
        try:
            self.on_ready(own)
        except Exception:
            LOG.exception("Apex could not go on")

    def agent(self, words):
        """Adds words to what the window calls itself, so Apex knows to draw the title bar buttons."""
        def f():
            s = self.browser.CoreWebView2.Settings
            s.UserAgent = str(s.UserAgent).split(" ApexWindow/")[0] + words
        self._on_screen(f)

    def _on_screen(self, f):
        from System import Action
        form = self.win.native

        def safe():                                              # the window may be closing at this very moment
            if not form.IsDisposed and not form.Disposing:
                try:
                    f()
                except Exception:
                    LOG.info("The window could not do that", exc_info=True)
        try:
            if form is None or form.IsDisposed or form.Disposing or not form.IsHandleCreated:
                return
            if form.InvokeRequired:
                form.Invoke(Action(safe))
            else:
                safe()
        except Exception:                                        # closed between the look and the call: there is nothing left to show it on
            LOG.info("The window had closed", exc_info=True)

    def _told(self, what, arg):
        if what == "min":
            self.win.minimize()
        elif what == "max":
            from System.Windows.Forms import FormWindowState as State
            form = self.win.native
            form.WindowState = State.Normal if form.WindowState == State.Maximized else State.Maximized
        elif what == "close":
            self.win.native.Close()
        elif what == "allow":
            threading.Thread(target=self._allow, daemon=True).start()
        elif what == "grab":
            self.grabbed = None if str(self.win.native.WindowState) == "Maximized" else self._rect()          # a full-size window is not pulled
        elif what == "pull" and self.grabbed:
            self._pull(*arg)

    def _allow(self):
        import time
        pc.open_office()
        for _ in range(60):                                                # until the person has answered Windows
            time.sleep(1)
            if pc.office_open():
                time.sleep(5)                                              # the record keeper asks Windows every few seconds
                self._on_screen(lambda: self.browser.CoreWebView2.Reload())
                return

    # ---------------- the title strip
    def _user32(self):
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL("user32")
        for name, args, back in (("CallWindowProcW", [ctypes.c_void_p, wintypes.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t], ctypes.c_ssize_t),
                                 ("SetWindowLongPtrW", [wintypes.HWND, ctypes.c_int, ctypes.c_void_p], ctypes.c_void_p), ("GetDpiForWindow", [wintypes.HWND], ctypes.c_uint),
                                 ("GetSystemMetricsForDpi", [ctypes.c_int, ctypes.c_uint], ctypes.c_int), ("IsZoomed", [wintypes.HWND], wintypes.BOOL),
                                 ("SetWindowPos", [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint], wintypes.BOOL),
                                 ("GetWindowRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL)):
            f = getattr(u, name)
            f.argtypes, f.restype = args, back
        return u

    def _own_bar(self):
        try:
            import ctypes
            from ctypes import wintypes
            u, form, old = self._user32(), self.win.native, {}
            kind = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)

            def proc(hwnd, msg, wp, lp):
                try:
                    if msg == 0x0083 and wp:                               # WM_NCCALCSIZE: the page fills the window from its very top
                        r = ctypes.cast(lp, ctypes.POINTER(wintypes.RECT)).contents
                        dpi = u.GetDpiForWindow(hwnd) or 96
                        pad = u.GetSystemMetricsForDpi(92, dpi)
                        fx, fy = u.GetSystemMetricsForDpi(32, dpi) + pad, u.GetSystemMetricsForDpi(33, dpi) + pad
                        r.left, r.right, r.bottom = r.left + fx, r.right - fx, r.bottom - fy
                        if u.IsZoomed(hwnd):                               # full size: Windows puts the frame off the screen
                            r.top += fy
                        return 0
                    if msg == 0x0082:                                      # WM_NCDESTROY
                        u.SetWindowLongPtrW(hwnd, -4, old["proc"])
                except Exception:                                          # an error must never reach Windows
                    LOG.exception("Title bar")
                return u.CallWindowProcW(old["proc"], hwnd, msg, wp, lp)
            cb = kind(proc)
            _KEEP.append(cb)

            def install():
                hwnd = wintypes.HWND(form.Handle.ToInt64())
                old["proc"] = self._first_proc(u, hwnd)
                if not u.SetWindowLongPtrW(hwnd, -4, ctypes.cast(cb, ctypes.c_void_p)):
                    raise OSError("SetWindowLongPtrW failed")
                u.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
                old["done"] = True
            self._on_screen(install)
            return "done" in old                                  # what goes wrong on the screen's own thread is only noted there
        except Exception:
            LOG.warning("The standard title bar stays", exc_info=True)
            return False

    @staticmethod
    def _first_proc(u, hwnd):
        """Read before it is replaced, because Windows may send a message in between."""
        import ctypes
        from ctypes import wintypes
        u.GetWindowLongPtrW.argtypes, u.GetWindowLongPtrW.restype = [wintypes.HWND, ctypes.c_int], ctypes.c_void_p
        p = u.GetWindowLongPtrW(hwnd, -4)
        if not p:
            raise OSError("GetWindowLongPtrW failed")
        return p

    def _rect(self):
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        self._user32().GetWindowRect(wintypes.HWND(self.win.native.Handle.ToInt64()), ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def _pull(self, edge, dx, dy):
        """The top edge is the page's now, so the page asks for it to be moved. Windows does the other three."""
        from ctypes import wintypes
        u, hwnd = self._user32(), wintypes.HWND(self.win.native.Handle.ToInt64())
        k = (u.GetDpiForWindow(hwnd) or 96) / 96
        left, top, right, bottom = self.grabbed
        top = min(top + int(dy * k), bottom - int(MIN_H * k))
        if "w" in edge:
            left = min(left + int(dx * k), right - int(MIN_W * k))
        if "e" in edge:
            right = max(right + int(dx * k), left + int(MIN_W * k))
        u.SetWindowPos(hwnd, None, left, top, right - left, bottom - top, 0x0004 | 0x0010)
