"""Builds the Windows program. BUILD.bat runs it. On its own it makes dist/Apex-<version>-Windows.zip; with --work it leaves the program there. Run it with Python 3.13 or 3.14 for Windows that has requirements-window.txt installed.
The finished program tests itself before it is zipped, and nothing is zipped if a test fails."""
import argparse
import ast
import importlib.util
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from apex import __version__  # noqa: E402

WORK, SEP = ROOT / "dist" / "_build", ";" if sys.platform == "win32" else ":"
BATS = {"Apex Practice.bat": "--practice", "Apex Setup.bat": "--setup", "Close Apex On This PC.bat": "--quit"}


def tile():
    """The Apex logo on a white tile, so it shows on a dark taskbar as well as on a light desktop."""
    from PIL import Image, ImageDraw
    big = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, 1023, 1023), 200, fill="#FFFFFF")
    logo = Image.open(ROOT / "apex" / "static" / "apex-logo.png").resize((860, 860), Image.LANCZOS)
    big.alpha_composite(logo, (82, 66))
    return big


def icon(path):
    tile().save(path, sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)])


def details(path, name="Apex"):
    v = (*map(int, __version__.split(".")), 0)
    rows = {"CompanyName": "VijethaArc Synergies Private Limited", "FileDescription": name, "FileVersion": __version__, "InternalName": "Apex", "OriginalFilename": f"{name}.exe", "ProductName": "Apex", "ProductVersion": __version__}
    path.write_text(f"VSVersionInfo(ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)), kids=[StringFileInfo([StringTable('040904B0', "
                    f"[{', '.join(f'StringStruct({k!r}, {x!r})' for k, x in rows.items())}])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])", encoding="utf-8")


def trade_parts():
    """The modules from Compass find their fonts and pages beside themselves, so they go in as files, as they are here.
    PyInstaller does not read them then, so it is told what they use."""
    out = ["--exclude-module", "trade"]
    for f in sorted((ROOT / "trade").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            out += ["--add-data", f"{f}{SEP}{f.parent.relative_to(ROOT).as_posix()}"]
    used = set()
    for f in (ROOT / "trade").rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Import):
                used |= {a.name for a in n.names}
            elif isinstance(n, ast.ImportFrom) and not n.level:
                used |= {n.module} | {f"{n.module}.{a.name}" for a in n.names if importlib.util.find_spec(n.module.split(".")[0]) and _is_module(f"{n.module}.{a.name}")}
    own = {"api", "core", "trade", "edition", "version", "webview", "System"}
    for m in sorted(used):
        if m.split(".")[0] not in own:
            out += ["--hidden-import", m]
    return [*out, "--collect-all", "pypdfium2", "--collect-all", "pypdfium2_raw", "--collect-submodules", "openpyxl"]


def parts():
    """What goes into the program on every system."""
    return ["--add-data", f"{ROOT / 'apex' / 'static'}{SEP}apex/static", "--add-data", f"{ROOT / 'apex' / 'templates'}{SEP}apex/templates", "--add-data", f"{ROOT / 'apex' / 'rules' / 'accounts.json'}{SEP}apex/rules", "--add-data", f"{ROOT / 'apex' / 'pdf'}{SEP}apex/pdf", "--add-data", f"{ROOT / 'apexwin' / 'templates'}{SEP}apexwin/templates",
            "--collect-submodules", "apex", "--collect-submodules", "apexwin", "--collect-data", "reportlab", "--collect-submodules", "reportlab", "--collect-submodules", "waitress", "--exclude-module", "tkinter", "--exclude-module", "pytest", "--exclude-module", "numpy", *trade_parts()]


def _is_module(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, AttributeError, ValueError):
        return False


def main():
    global WORK
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="a copy with its own records, whose papers say TEST BUILD")
    ap.add_argument("--work", type=Path, help="a folder for what is made on the way")
    a = ap.parse_args()
    WORK, name = a.work or WORK, "Apex TEST" if a.test else "Apex"
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    icon(WORK / "apex.ico")
    details(WORK / "version.txt", name)
    args = ["--noconfirm", "--clean", "--windowed", "--onedir", "--name", name, "--icon", str(WORK / "apex.ico"), "--version-file", str(WORK / "version.txt"), "--distpath", str(WORK / "out"), "--workpath", str(WORK / "work"), "--specpath", str(WORK), *parts()]
    if sys.platform == "win32":
        args += ["--collect-all", "webview", "--collect-all", "pythonnet", "--collect-all", "clr_loader", "--hidden-import", "clr"]
    subprocess.run([sys.executable, "-m", "PyInstaller", *args, str(ROOT / "apex_window.py")], check=True, cwd=WORK, stdin=subprocess.DEVNULL)      # noqa: S603
    app = WORK / "out" / name
    exe = app / (f"{name}.exe" if sys.platform == "win32" else name)
    if a.test:
        (app / "TEST BUILD.txt").write_text("This copy keeps its own records in Documents\\Apex TEST Data. Its papers say TEST BUILD.\n", encoding="utf-8")
    report = WORK / "report.txt"
    code = subprocess.run([str(exe), "--check", str(report)], stdin=subprocess.DEVNULL, timeout=900).returncode      # noqa: S603
    print(report.read_text(encoding="utf-8") if report.exists() else "The program wrote no report.")
    if code:
        sys.exit("The finished program did not pass its own test, so nothing was zipped.")
    (app / "READ ME FIRST.txt").write_bytes((ROOT / "README.txt").read_bytes())
    for bat, arg in BATS.items():
        (app / bat).write_text(f'@start "" "%~dp0{exe.name}" {arg}\r\n', encoding="ascii", newline="")
    if a.work:                                                 # BUILD.bat takes it from here
        return
    out = ROOT / "dist" / f"{name.replace(' ', '-')}-{__version__}-Windows.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(app.rglob("*")):
            if f.is_file():
                z.write(f, Path(f"Apex {__version__}") / f.relative_to(app))
    print(out, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
