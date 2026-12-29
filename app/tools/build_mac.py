"""Builds the Mac program: dist/Apex-<version>-Mac-Apple-Silicon.dmg or dist/Apex-<version>-Mac-Intel.dmg, for the kind of Mac it runs on.
.github/workflows/build.yml runs it on both kinds. On a Mac of your own, BUILD-MAC.command runs it, and with --work everything stays in that folder.
The finished program tests itself before the disk image is made, and there is no image if a test fails."""
import argparse
import platform
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_windows import ROOT, WORK, __version__, parts, tile  # noqa: E402

KINDS = {"arm64": "Apple-Silicon", "x86_64": "Intel"}
OLDEST = "13.3"                        # the pages need the web view of this macOS, and pypdfium2 needs 13


def run(*args, **more):
    subprocess.run([str(a) for a in args], check=True, stdin=subprocess.DEVNULL, **more)      # noqa: S603


def main():
    global WORK
    if sys.platform != "darwin":
        sys.exit("The Mac program can only be built on a Mac. BUILD.bat builds the one for Windows.")
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, help="a folder for what is made, the disk image too")
    a = ap.parse_args()
    WORK, made = a.work or WORK, a.work or ROOT / "dist"
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    tile().save(WORK / "apex.png")
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir", "--name", "Apex", "--icon", WORK / "apex.png", "--osx-bundle-identifier", "com.vijethaarc.apex",
        "--distpath", WORK / "out", "--workpath", WORK / "work", "--specpath", WORK, *parts(), "--collect-data", "webview", "--hidden-import", "webview.platforms.cocoa", ROOT / "apex_window.py", cwd=WORK)
    app = WORK / "out" / "Apex.app"
    info = app / "Contents" / "Info.plist"
    info.write_bytes(plistlib.dumps({**plistlib.loads(info.read_bytes()), "CFBundleShortVersionString": __version__, "CFBundleVersion": __version__, "LSMinimumSystemVersion": OLDEST, "LSApplicationCategoryType": "public.app-category.business",
                                     "NSHumanReadableCopyright": "VijethaArc Synergies Private Limited", "NSLocalNetworkUsageDescription": "Apex uses the office network to link this Mac with the main PC and the other PCs."}))
    run("codesign", "--force", "--deep", "--sign", "-", app)              # Info.plist has changed. Without a certificate, this is only the seal that Apple silicon asks for
    run("codesign", "--verify", "--deep", "--strict", app)
    report = WORK / "report.txt"
    code = subprocess.run([str(app / "Contents" / "MacOS" / "Apex"), "--check", str(report)], stdin=subprocess.DEVNULL, timeout=900).returncode      # noqa: S603
    print(report.read_text(encoding="utf-8") if report.exists() else "The program wrote no report.")
    if code:
        sys.exit("The finished program did not pass its own test, so no disk image was made.")
    disk = WORK / "disk"
    disk.mkdir()
    shutil.move(app, disk / "Apex.app")
    (disk / "Applications").symlink_to("/Applications")
    shutil.copy(ROOT / "README-MAC.txt", disk / "READ ME FIRST.txt")
    out = made / f"Apex-{__version__}-Mac-{KINDS[platform.machine()]}.dmg"
    run("hdiutil", "create", "-volname", f"Apex {__version__}", "-srcfolder", disk, "-format", "UDZO", "-ov", out)
    print(out, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
