"""Apex, by VijethaArc Synergies. Start with run.py; the app factory is apex.web.create_app."""
import os
import sys
from pathlib import Path

__version__ = "1.2.10"

# BUILD-TEST.bat makes a copy that keeps its own records and marks its papers TEST BUILD. A file beside Apex.exe says which one this is.
TEST = os.environ.get("APEX_EDITION") == "test" or getattr(sys, "frozen", False) and (Path(sys.executable).parent / "TEST BUILD.txt").exists()
if TEST:
    os.environ["APEX_EDITION"] = os.environ["UNT_EDITION"] = "test"       # the second name is the one the modules from Compass read
