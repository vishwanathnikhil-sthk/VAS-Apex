"""Serves the pages from before 0.4.0, which are kept for older records. Only the tests start it."""
import sys

from conftest import ROOT  # noqa: F401 - finds apex
from waitress import serve

from apex.web import create_app

app = create_app(sys.argv[1])
app.config["OLD_WAYS"] = True
serve(app, host="127.0.0.1", port=int(sys.argv[2]), threads=16)
