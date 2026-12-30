"""The Apex window on a Mac: the system's own web view in a standard Mac window, with the title bar, the menus and the save box that a Mac has.

pywebview does most of it. What is added here: a cookie store for each kind of window, files that are saved with the session of the page,
pages that cannot be reached, the Edit menu, and the few things that Windows has as separate files beside Apex.exe."""
import logging
import os
import secrets
import threading

import AppKit
import Foundation
import objc
import webview
import WebKit
from PyObjCTools import AppHelper
from webview.menu import Menu, MenuAction
from webview.platforms import cocoa

from . import pc

LOG = logging.getLogger("apex.window")
MIN_W, MIN_H = 800, 560
AWAY = (-1001, -1003, -1004, -1005, -1009)      # timed out, not found, not reached, cut off, no network
STOPPED = -999                                  # the person pressed Cancel, or the file was refused here
Base, Host = cocoa.BrowserView, cocoa.BrowserView.WebKitHost
_NOW = {"lost": lambda url: None, "saver": None, "name": "", "keep": True}      # what the one window of this process uses


def where(name):
    """The save box. The address of the chosen place, or None."""
    box = AppKit.NSSavePanel.savePanel()
    box.setNameFieldStringValue_(name)
    return box.URL() if box.runModal() == AppKit.NSModalResponseOK else None


def tell(text):
    """In the background, so the window does not stand still behind the message."""
    threading.Thread(target=pc.say, args=(text,), daemon=True).start()


_OLDER = {}                                     # for each download that replaces a file: (that file under another name, where it was)


def make_way(download, path):
    """The web view does not replace a file, so the older one gets another name until the new one is there."""
    if os.path.isdir(path):
        raise IsADirectoryError(path)
    older = f"{path}.{secrets.token_hex(4)}.older"
    os.replace(path, older)
    _OLDER[hash(download)] = older, path


def ended(download, saved):
    """The older file goes when the new one is there, and comes back when it is not."""
    older, path = _OLDER.pop(hash(download), (None, None))
    if older:
        try:
            if saved:
                os.remove(older)
            else:
                os.replace(older, path)
        except OSError:
            LOG.exception("The older file is still there, as %s", older)


class ApexSaver(Base.DownloadDelegate):
    """Asks where a file goes, then lets the web view fetch it, so it has the session of the page."""

    def download_decideDestinationUsingResponse_suggestedFilename_completionHandler_(self, download, response, name, handler):
        url = where(name)
        try:
            if url is not None and os.path.exists(url.path()):                # the person has said Replace
                make_way(download, str(url.path()))
        except OSError:
            LOG.exception("The older file could not be replaced")
            tell(f"{os.path.basename(url.path())} could not be replaced. It may be locked or in use. Save the file with another name.")
            url = None
        handler(url)                                                          # always, as the web view waits for it

    def downloadDidFinish_(self, download):
        ended(download, True)

    def download_didFailWithError_resumeData_(self, download, error, data):
        ended(download, False)
        LOG.error("A file could not be saved: %s", error)
        if error.code() != STOPPED:
            tell("The file could not be saved. Check that the folder can be written to and that the disk has space, then try again.")


class ApexDelegate(Base.BrowserDelegate):
    def webView_didFailProvisionalNavigation_withError_(self, view, nav, error):
        if error.code() in AWAY:
            url = error.userInfo().get("NSErrorFailingURLStringKey") or ""
            threading.Thread(target=_NOW["lost"], args=(str(url),), daemon=True).start()

    def webView_decidePolicyForNavigationResponse_decisionHandler_(self, view, nav, handler):
        r = nav.response()
        how = r.valueForHTTPHeaderField_("Content-Disposition") if isinstance(r, Foundation.NSHTTPURLResponse) else None
        save = not nav.canShowMIMEType() or str(how or "").lower().startswith("attachment")
        handler(WebKit.WKNavigationResponsePolicyDownload if save else WebKit.WKNavigationResponsePolicyAllow)

    def webView_navigationResponse_didBecomeDownload_(self, view, nav, download):
        download.setDelegate_(_NOW["saver"])

    def webView_navigationAction_didBecomeDownload_(self, view, nav, download):
        download.setDelegate_(_NOW["saver"])

    def webViewWebContentProcessDidTerminate_(self, view):
        LOG.warning("The page's own process ended, so the page is loaded again")
        view.reload()


class ApexView(Base.WebKitHost):
    """The plain web view. pywebview changes how it takes the mouse, the keys and the right button; the menus below make that unnecessary.
    Each method that pywebview has goes straight to the system's own."""

    def initWithFrame_(self, frame):
        conf = WebKit.WKWebViewConfiguration.alloc().init()
        store = WebKit.WKWebsiteDataStore
        conf.setWebsiteDataStore_(store.defaultDataStore() if _NOW["keep"] else store.nonPersistentDataStore())
        conf.setApplicationNameForUserAgent_(_NOW["name"])
        return self.initWithFrame_configuration_(frame, conf)

    def addSubview_(self, view):
        objc.super(Host, self).addSubview_(view)

    def performDragOperation_(self, sender):
        return objc.super(Host, self).performDragOperation_(sender)

    def mouseDown_(self, event):
        objc.super(Host, self).mouseDown_(event)

    def mouseDragged_(self, event):
        objc.super(Host, self).mouseDragged_(event)

    def keyDown_(self, event):
        objc.super(Host, self).keyDown_(event)

    def willOpenMenu_withEvent_(self, menu, event):
        objc.super(Host, self).willOpenMenu_withEvent_(menu, event)


class Window:
    def __init__(self, title, first_url, on_ready, on_lost, name="", keep=True, menu=()):
        """on_ready(own_bar) runs in the background once the window is up; on_lost(address) when a page cannot be reached.
        `name` tells the main PC which computer this is, `keep` is False for the practice copy, so it does not share a sign-in with the real one, `menu` is [(words, what to do)]."""
        self.title, self.first, self.on_ready, self.menu = title, first_url, on_ready, menu
        _NOW.update(lost=on_lost, name=f"ApexOnMac ({name})", keep=keep)

    def run(self):
        _NOW["saver"] = ApexSaver.alloc().init()
        Base.BrowserDelegate, Base.WebKitHost = ApexDelegate, ApexView
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
        self.win = webview.create_window(self.title, url=self.first, width=1400, height=880, min_size=(MIN_W, MIN_H), text_select=True, background_color="#191919")
        self.win.events.shown += lambda: threading.Thread(target=self._shown, daemon=True).start()
        webview.start(gui="cocoa", private_mode=False, menu=[Menu("Tools", [MenuAction(words, do) for words, do in self.menu])] if self.menu else [])

    def go(self, url):
        self.win.load_url(url)

    def ask(self, head, text):
        return self.win.create_confirmation_dialog(head, text)

    def close(self):
        self.win.destroy()

    def _shown(self):
        AppHelper.callAfter(self._fit)
        LOG.info("Window is up")
        try:
            self.on_ready(False)
        except Exception:
            LOG.exception("Apex could not go on")

    def _fit(self):
        """The whole screen without the menu bar and the Dock, and the menu that copy and paste need."""
        window = self.win.native
        screen = window.screen() or AppKit.NSScreen.mainScreen()              # a window out of sight, or a screen that is off, has none
        if screen:
            window.setFrame_display_(screen.visibleFrame(), True)
        edit = AppKit.NSMenu.alloc().initWithTitle_("Edit")
        for words, what, key in (("Undo", "undo:", "z"), ("Redo", "redo:", "Z"), ("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a"), ("Reload Page", "reload:", "r"), ("Close Window", "performClose:", "w")):
            edit.addItemWithTitle_action_keyEquivalent_(words, what, key)
        item = AppKit.NSMenuItem.alloc().init()
        item.setSubmenu_(edit)
        AppKit.NSApp.mainMenu().insertItem_atIndex_(item, 1)
