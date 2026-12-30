"""What Apex asks of Windows: folders, start with Windows, a desktop icon, the network rule, staying awake. Nothing here needs an administrator,
except the network rule, for which Windows asks. A Mac has its own way for most of them. On anything else each part does nothing."""
import contextlib
import json
import logging
import os
import plistlib
import socket
import subprocess
import sys
from pathlib import Path

from apex import TEST, files

from . import NAME

LOG = logging.getLogger("apex.pc")
WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
RUN_KEY, RUN_NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", NAME
RULE = f"{NAME} office link"
SYSTEM = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"


def _own_folder():
    """Where this person's programs keep their data."""
    return Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "Library" / "Application Support" if MAC else Path.home())) / "VijethaArc"


def data_folder():
    if os.environ.get("APEX_DATA"):
        return Path(os.environ["APEX_DATA"])
    if TEST:
        return Path.home() / "Documents" / "Apex TEST Data"
    return _own_folder() / "Apex"


def practice_folder():
    return data_folder().with_name(f"{NAME} Practice")


def local_folder():
    """What belongs to this PC and not to the records: its settings, its window, its log."""
    p = Path(os.environ.get("APEX_LOCAL") or _own_folder() / f"{NAME} Window")
    p.mkdir(parents=True, exist_ok=True)
    return p


def pc_name():
    return (os.environ.get("COMPUTERNAME") or socket.gethostname() or "PC")[:60]


def load():
    """{"use": "main"} {"use": "join", "main": {...}} or {"use": "shared", "folder": ..., "pc": ...}, or nothing yet."""
    try:
        d = json.loads((local_folder() / "this-pc.json").read_text(encoding="utf-8"))
        if d.get("use") == "main" or (d.get("use") == "join" and len(bytes.fromhex(d["main"]["key"])) == 32 and int(d["main"]["id"]) and str(d["main"]["address"]).strip() and 0 < int(d["main"]["port"]) < 65536 and d["main"]["office"]):
            d.get("main", {}).setdefault("name", "the main PC") if d["use"] == "join" else None
            return d
        if d.get("use") == "shared" and Path(d["folder"]).is_absolute() and len(bytes.fromhex(d["pc"])) == 8:
            return d
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        LOG.exception("this-pc.json cannot be read, so Apex asks again")
    return {}


def keep(d):
    p = local_folder() / "this-pc.json"
    files.private(p, json.dumps(d, indent=1))                  # it holds this PC's key to the office


def program():
    """How to start this program again, as a list."""
    return [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, str(Path(__file__).resolve().parent.parent / "apex_window.py")]


def start_hidden(*args):
    """Another copy of this program that goes on when this one closes."""
    how = {"creationflags": 0x00000008 | 0x00000200 | 0x01000000} if WINDOWS else {"start_new_session": True}
    for flags in (how, {"creationflags": 0x00000008 | 0x00000200} if WINDOWS else how):      # a strict PC refuses to let it go on alone
        try:
            return subprocess.Popen([*program(), *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, cwd=str(local_folder()), **flags)      # noqa: S603 - this program itself
        except OSError:
            LOG.warning("A hidden start was refused, trying the plain way", exc_info=True)
    raise OSError("Windows did not let Apex start its record keeper.")


def with_windows(on):
    """The main PC's record keeper starts when the person signs in to Windows, or to the Mac."""
    if MAC:
        _with_mac(on)
    if not WINDOWS:
        return
    old = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Apex.bat"
    with contextlib.suppress(OSError):                          # START-WITH-WINDOWS of 0.2.0 would open the records a second time
        if "START-APEX" in old.read_text(encoding="utf-8", errors="replace"):
            old.unlink()
    import winreg
    with contextlib.suppress(OSError), winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline([*program(), "--serve"]))
        else:
            winreg.DeleteValue(k, RUN_NAME)


def _with_mac(on):
    p = Path.home() / "Library" / "LaunchAgents" / "com.vijethaarc.apex.plist"
    if on:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(plistlib.dumps({"Label": p.stem, "ProgramArguments": [*program(), "--serve"], "RunAtLoad": True, "ProcessType": "Interactive"}))
    else:
        p.unlink(missing_ok=True)


_AWAKE: dict = {}


def awake(on):
    """Asks Windows, or the Mac, not to sleep by itself while other PCs depend on this one. The screen may still go off."""
    if MAC:
        now = _AWAKE.get("by")
        if on and (now is None or now.poll() is not None):
            _AWAKE["by"] = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL)      # noqa: S603 - it ends with this process
        elif not on and now:
            _AWAKE.pop("by").terminate()
            try:
                now.wait(5)
            except subprocess.TimeoutExpired:
                now.kill()
    if WINDOWS:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))


def rules_open(rules):
    """True when Windows has both rules, switched on, inward, for the right ports, on office networks. They are read where Windows keeps them, in the
    same words in every language: v2.31|Action=Allow|Active=TRUE|Dir=In|Protocol=6|Profile=Domain|Profile=Private|LPort=8977|RA4=LocalSubnet|Name=...|"""
    from . import PORTS
    need = {("6", str(PORTS["link"])), ("17", str(PORTS["find"]))}
    ok = set()
    for text in rules:
        v: dict = {}
        for part in str(text).split("|"):
            k, _, x = part.partition("=")
            v.setdefault(k, set()).add(x)
        if v.get("Name") != {RULE} or v.get("Active") != {"TRUE"} or v.get("Dir") != {"In"}:
            continue
        if v.get("Action") != {"Allow"}:
            return False                                         # a block wins over an allow
        if v.get("Profile", {"Private"}) & {"Private", "Domain"}:      # no word about networks means all of them
            ok |= {(p, n) for p in v.get("Protocol", ()) for n in v.get("LPort", ())}
    return need <= ok


def office_open():
    """True when Windows lets other PCs of the office reach the link. When that cannot be read, the answer is no, and the PCs page offers to add the rules."""
    if not WINDOWS:
        return True
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy\FirewallRules") as k:
            return rules_open([winreg.EnumValue(k, i)[1] for i in range(winreg.QueryInfoKey(k)[1])])
    except OSError as e:
        LOG.warning("The network rule could not be read: %s", e)
        return False


def open_office():
    """Windows asks the person, then one rule each is added for the link and for finding this PC. Only PCs on the same network can use them, and only on a network that Windows calls private or a company's."""
    if not WINDOWS:
        return
    import ctypes
    from . import PORTS
    net = f'"{SYSTEM / "netsh.exe"}"'
    one = f'{net} advfirewall firewall add rule name="{RULE}" dir=in action=allow remoteip=localsubnet profile=private,domain'
    line = f'/c "{net} advfirewall firewall delete rule name="{RULE}" & {one} protocol=TCP localport={PORTS["link"]} & {one} protocol=UDP localport={PORTS["find"]}"'
    ctypes.windll.shell32.ShellExecuteW(None, "runas", str(SYSTEM / "cmd.exe"), line, None, 0)


def trust_own_files(folder):
    """Files unzipped from a download carry a mark that stops Windows loading some of them. The person chose to run Apex, so its own files lose it."""
    if WINDOWS:
        with contextlib.suppress(OSError):                      # a folder that cannot be listed must not keep Apex from opening
            for f in Path(folder).rglob("*"):
                if f.suffix.lower() in (".dll", ".pyd", ".exe"):
                    with contextlib.suppress(OSError):
                        os.remove(f"{f}:Zone.Identifier")


def not_installed():
    """True when Apex runs from the disk image, or from the read-only place where a Mac puts a new download. Both are gone later, so Apex could not start by itself."""
    return MAC and getattr(sys, "frozen", False) and bool(os.statvfs(sys.executable).f_flag & os.ST_RDONLY)


def say(text, head="Apex"):
    LOG.info("Shown: %s", text)
    if WINDOWS:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, head, 0x40)
    elif MAC:
        subprocess.run(["/usr/bin/osascript", "-e", "on run a", "-e", 'display dialog (item 1 of a) with title (item 2 of a) buttons {"OK"} default button 1', "-e", "end run", text, head], stdout=subprocess.DEVNULL)      # noqa: S603 - the Mac's own message box; the words are not part of the script
    else:
        print(text)


_HELD = []


def only_one(name):
    """False when this window is already open. Then that one is brought to the front."""
    if MAC:                                                     # a second double-click on a Mac shows the open window by itself
        import fcntl
        f = open(local_folder() / (name.replace(" ", "") + ".lock"), "w")      # noqa: SIM115 - held until the process ends
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        _HELD.append(f)
    if not WINDOWS:
        return True
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = wintypes.HANDLE
    h = k.CreateMutexW(None, False, "VijethaArc." + name.replace(" ", ""))
    if not h or ctypes.get_last_error() != 183:                 # nothing given: Windows could not say, and a second window does no harm
        if h:
            _HELD.append(h)
        return True
    u = ctypes.windll.user32
    u.FindWindowW.restype = wintypes.HWND
    w = u.FindWindowW(None, name)
    if w:
        w = wintypes.HWND(w)
        if u.IsIconic(w):
            u.ShowWindow(w, 9)
        u.SetForegroundWindow(w)
    return False


def desktop_icon(name="Apex", args=""):
    """An icon on the desktop that opens this copy of Apex. Made again when the folder has moved."""
    if not WINDOWS or not getattr(sys, "frozen", False):
        return False
    import ctypes
    from ctypes import POINTER, byref, c_void_p, c_wchar_p, wintypes
    ole, hr = ctypes.windll.ole32, ctypes.HRESULT

    class GUID(ctypes.Structure):
        _fields_ = (("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8))

    def guid(t):
        x = GUID()
        ole.CLSIDFromString(c_wchar_p(t), byref(x))
        return x

    def call(p, n, types, *a):
        table = ctypes.cast(ctypes.cast(p, POINTER(c_void_p))[0], POINTER(c_void_p))
        return ctypes.WINFUNCTYPE(hr, c_void_p, *types)(table[n])(p, *a)
    buf = ctypes.create_unicode_buffer(520)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)            # the desktop, wherever OneDrive has put it
    if not buf.value:
        return False
    begun = ole.CoInitialize(None) in (0, 1)                                    # anything else: this thread was set up in another way, which is not ours to end
    link, file = c_void_p(), c_void_p()
    try:
        if ole.CoCreateInstance(byref(guid("{00021401-0000-0000-C000-000000000046}")), None, 1, byref(guid("{000214F9-0000-0000-C000-000000000046}")), byref(link)):
            return False
        exe = sys.executable
        call(link, 20, [c_wchar_p], exe)                                        # SetPath
        call(link, 9, [c_wchar_p], str(Path(exe).parent))                       # SetWorkingDirectory
        call(link, 7, [c_wchar_p], "Apex for VijethaArc Synergies")             # SetDescription
        call(link, 11, [c_wchar_p], args)                                       # SetArguments
        call(link, 17, [c_wchar_p, ctypes.c_int], exe, 0)                       # SetIconLocation
        call(link, 0, [c_void_p, c_void_p], byref(guid("{0000010B-0000-0000-C000-000000000046}")), byref(file))
        if not file:
            return False
        call(file, 6, [c_wchar_p, wintypes.BOOL], str(Path(buf.value) / f"{name}.lnk"), True)
        return True
    except OSError:
        LOG.warning("The desktop icon could not be made", exc_info=True)
        return False
    finally:
        for p in (file, link):
            if p:
                call(p, 2, [])
        if begun:
            ole.CoUninitialize()
