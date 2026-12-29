"""Makes the zip of the source, for a reviewer or developer. The office gets the one from build_windows.py. Run it only after every test has passed."""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from apex import __version__  # noqa: E402

TOP = ("BUILD.bat", "BUILD-TEST.bat", "RUN-PRACTICE.bat", "sign-EXAMPLE.bat", "HOW TO BUILD.txt")      # at the top of the zip, the rest in the folder app, as in Compass
PACK = ROOT / "pack" if (ROOT / "pack").is_dir() else ROOT.parent                                      # in an unzipped source they are above app already
LEAVE = {"pack", ".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "dist"}


def main(folder=ROOT / "dist"):
    if gone := [n for n in TOP if not (PACK / n).is_file()]:
        sys.exit(f"Not found in {PACK}: {', '.join(gone)}. No zip was made, because it could not be built from.")
    out = folder / f"Apex-v{__version__}-Source.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in TOP:
            z.writestr(f"Apex-v{__version__}-Source/{n}", (PACK / n).read_text(encoding="utf-8").replace("\r\n", "\n").replace("\n", "\r\n"))
        for f in sorted(ROOT.rglob("*")):
            if f.is_file() and not LEAVE & set(f.relative_to(ROOT).parts) and not f.name.startswith(".env") and not f.name.endswith((".db", ".db-wal", ".db-shm", ".key", ".pem", ".pfx", ".pyc", ".log", ".part")):
                z.write(f, Path(f"Apex-v{__version__}-Source") / "app" / f.relative_to(ROOT))
    print(out)


if __name__ == "__main__":
    main()
