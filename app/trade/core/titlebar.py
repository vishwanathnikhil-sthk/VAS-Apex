"""Apex's own title bar on Windows (v5.1.3), done the way Electron apps such as the Claude desktop app do it.

The window stays a normal Windows window (so moving, snapping, resizing, maximising to the work area and display
scaling are all handled by Windows). Two things change:

1. The title bar strip is removed: the window procedure answers WM_NCCALCSIZE so the page fills the window from its
   very top, while the invisible left, right and bottom resize borders stay where Windows puts them. When maximised
   the top is inset by the frame so nothing is cut off. (The same technique as Windows Terminal.)
2. The page says which parts of it are the title bar, with the CSS `app-region: drag` (WebView2's non-client region
   support, on since WebView2 SDK 1.0.2420; pywebview 5 ships 1.0.2957). Windows then moves the window, snaps it,
   restores it when dragged from maximised, and maximises it on a double-click, all natively.

Every step is checked. If the WebView2 runtime is too old, or anything fails, nothing is changed and the standard
title bar stays, so the window can never open broken. Apex draws minimise, maximise and close itself.
"""
import sys

STATE = {"region": False, "frame": False, "error": ""}
_KEEP: list = []    # the window procedure must stay alive as long as the window
_OLD: dict = {}     # the window's own procedure, put back when the window closes
MIN_W, MIN_H = 1100, 700          # the smallest window, in page pixels (shared with main.py's min_size)
_U32: dict = {}


def _user32():
    """user32 with argument and result types set once, before any call (64-bit handles are never cut short)"""
    if _U32:
        return _U32["u"]
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    LRESULT = ctypes.c_ssize_t
    u.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    u.CallWindowProcW.restype = LRESULT
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    u.SetWindowLongPtrW.restype = ctypes.c_void_p
    u.GetDpiForWindow.argtypes = [wintypes.HWND]
    u.GetDpiForWindow.restype = ctypes.c_uint
    u.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, ctypes.c_uint]
    u.GetSystemMetricsForDpi.restype = ctypes.c_int
    u.IsZoomed.argtypes = [wintypes.HWND]
    u.IsZoomed.restype = wintypes.BOOL
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    u.SetWindowPos.restype = wintypes.BOOL
    u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u.GetWindowRect.restype = wintypes.BOOL
    _U32["u"] = u
    return u


def want(local):
    """Apex's own title bar, unless the person chose the standard one (name menu)"""
    return sys.platform.startswith("win") and local.get("title_bar") != "standard"


def patch_webview():
    """Before the window is made: switch on WebView2's non-client regions in the moment the browser is ready,
    before the page loads (the setting applies to the next navigation)."""
    try:
        from webview.platforms import edgechromium as ec
    except Exception as e:      # noqa - not Windows / no WebView2: standard title bar
        STATE["error"] = f"webview: {e}"
        return False
    orig = ec.EdgeChrome.on_webview_ready
    if getattr(orig, "_compass", False):
        return True

    def on_ready(self, sender, args):
        try:
            if args.IsSuccess:
                sender.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
                STATE["region"] = bool(sender.CoreWebView2.Settings.IsNonClientRegionSupportEnabled)
        except Exception as e:      # noqa - an older WebView2 runtime: keep the standard title bar
            STATE["region"] = False
            STATE["error"] = f"region: {e}"
        return orig(self, sender, args)
    on_ready._compass = True
    ec.EdgeChrome.on_webview_ready = on_ready
    return True


def remove_caption(win):
    """When the window is shown: take the title bar strip away. With WebView2's title-bar support (pywebview 5.4+)
    Windows moves the window; with an older one Apex moves it from the page (mode "js")."""
    try:
        import ctypes
        from ctypes import wintypes
        from System import Action
        form = win.native
        user32 = _user32()
        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)
        old = {"proc": None}

        def frame(hwnd):
            dpi = user32.GetDpiForWindow(hwnd) or 96
            pad = user32.GetSystemMetricsForDpi(92, dpi)                       # SM_CXPADDEDBORDER
            return (user32.GetSystemMetricsForDpi(32, dpi) + pad,              # SM_CXFRAME
                    user32.GetSystemMetricsForDpi(33, dpi) + pad)              # SM_CYFRAME

        def proc(hwnd, msg, wp, lp):
            try:
                if msg == 0x0083 and wp:            # WM_NCCALCSIZE: the first RECT of NCCALCSIZE_PARAMS is the new client area
                    r = ctypes.cast(lp, ctypes.POINTER(wintypes.RECT)).contents
                    fx, fy = frame(hwnd)
                    r.left += fx
                    r.right -= fx
                    r.bottom -= fy
                    if user32.IsZoomed(hwnd):       # maximised: Windows puts the frame off-screen; keep the page on it
                        r.top += fy
                    return 0
                if msg == 0x0082 and old["proc"]:   # WM_NCDESTROY: give the window its own procedure back
                    user32.SetWindowLongPtrW(hwnd, -4, old["proc"])
            except Exception as e:      # noqa - never let a Python error reach Windows; noted for the name menu
                STATE["error"] = f"proc: {e}"
            return user32.CallWindowProcW(old["proc"], hwnd, msg, wp, lp)

        cb = WNDPROC(proc)
        _KEEP.append(cb)

        def install():
            hwnd = wintypes.HWND(form.Handle.ToInt64())
            old["proc"] = user32.SetWindowLongPtrW(hwnd, -4, ctypes.cast(cb, ctypes.c_void_p))     # GWLP_WNDPROC
            if not old["proc"]:
                raise OSError("SetWindowLongPtrW failed")
            _OLD["proc"] = old["proc"]
            # SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED: recompute the frame now
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
        if form.InvokeRequired:
            form.Invoke(Action(install))
        else:
            install()
        STATE["frame"] = True
        return True
    except Exception as e:      # noqa - the standard title bar stays
        STATE["frame"] = False
        STATE["error"] = f"frame: {e}"
        return False


def own_bar():
    return STATE["frame"]


def mode():
    """"region": Windows moves the window (WebView2 title-bar support); "js": the page asks Apex to move it"""
    return "region" if STATE["region"] else "js"


def resize_from(win, start, dx, dy, edge):
    """Top edge and top corners (Windows keeps the other edges): grow or shrink from the rectangle the drag
    started with. dx, dy are page pixels; the window works in screen pixels."""
    from ctypes import wintypes
    user32 = _user32()
    form = win.native
    hwnd = wintypes.HWND(form.Handle.ToInt64())
    dpi = user32.GetDpiForWindow(hwnd) or 96
    sf = dpi / 96.0
    left, top, right, bottom = start
    min_w, min_h = int(MIN_W * sf), int(MIN_H * sf)
    if "n" in edge:
        top = min(top + int(dy * sf), bottom - min_h)
    if "w" in edge:
        left = min(left + int(dx * sf), right - min_w)
    if "e" in edge:
        right = max(right + int(dx * sf), left + min_w)
    user32.SetWindowPos(hwnd, None, left, top, right - left, bottom - top, 0x0004 | 0x0010)


def window_rect(win):
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    _user32().GetWindowRect(wintypes.HWND(win.native.Handle.ToInt64()), ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)
