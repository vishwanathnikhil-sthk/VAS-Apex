"""Ends with 0 when every library of a requirements file is installed in the wanted version. Used by the .bat files and BUILD-MAC.command, so that a build works without internet."""
import re
import sys
from importlib.metadata import PackageNotFoundError, version


def missing(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for ln in f:
            ln = ln.split("#")[0].strip()
            if ln.endswith('platform_system == "Windows"') and sys.platform != "win32":
                continue
            if ln.startswith("-r"):
                import os
                out += missing(os.path.join(os.path.dirname(path), ln[2:].strip()))
                continue
            m = re.match(r"([A-Za-z0-9._-]+)(?:\[[^\]]*\])?\s*(?:==\s*([A-Za-z0-9.+!_-]+))?", ln)
            if not m or not ln:
                continue
            try:
                if m[2] and version(m[1]) != m[2]:
                    out.append(m[1])
            except PackageNotFoundError:
                out.append(m[1])
    return out


if __name__ == "__main__":
    sys.exit(1 if missing(sys.argv[1]) else 0)
