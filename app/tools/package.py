"""Makes the zip of the source, for a reviewer or developer. The office gets the one from build_windows.py. Run it only after every test has passed."""
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from apex import __version__  # noqa: E402

TOP = ("BUILD.bat", "BUILD-TEST.bat", "RUN-PRACTICE.bat", "sign-EXAMPLE.bat", "HOW TO BUILD.txt", "BUILD-MAC.command")      # at the top of the zip, the rest in the folder app, as in Compass
PACK = ROOT / "pack" if (ROOT / "pack").is_dir() else ROOT.parent                                      # in an unzipped source they are above app already
LEAVE = {"pack", ".git", ".venv", "venv", ".DS_Store", "__pycache__", ".pytest_cache", ".ruff_cache", "dist"}


def main(folder=ROOT / "dist"):
    if gone := [n for n in TOP if not (PACK / n).is_file()]:
        sys.exit(f"Not found in {PACK}: {', '.join(gone)}. No zip was made, because it could not be built from.")
    out = folder / f"Apex-v{__version__}-Source.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in TOP:
            words, to = (PACK / n).read_text(encoding="utf-8").replace("\r\n", "\n"), zipfile.ZipInfo(f"Apex-v{__version__}-Source/{n}", time.localtime()[:6])
            mac = n.endswith(".command")                       # a Mac wants its own line ends, and the mark that it may be run
            to.external_attr, to.compress_type, to.create_system = (0o100755 if mac else 0o100644) << 16, zipfile.ZIP_DEFLATED, 3
            z.writestr(to, words if mac else words.replace("\n", "\r\n"))
        for f in sorted(ROOT.rglob("*")):
            if f.is_file() and not LEAVE & set(f.relative_to(ROOT).parts) and not f.name.lower().startswith((".env", "sign.")) and not f.name.lower().endswith((".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".key", ".pem", ".pfx", ".p12", ".cer", ".crt", ".pyc", ".log", ".part")):
                z.write(f, Path(f"Apex-v{__version__}-Source") / "app" / f.relative_to(ROOT))
    print(out)


if __name__ == "__main__":
    main()
