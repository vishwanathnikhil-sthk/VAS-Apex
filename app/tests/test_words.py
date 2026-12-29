"""The wording is official: a casual phrase in a string that people see stops the release (1.0.5)."""
import ast
import re

import pytest
from conftest import ROOT

from apex import db, words
from apex.schema_v8 import NAMES, NOTES

CASUAL = re.compile(r"(?i)\b((?<!application )money (came|now|left|in\b|out\b|received|paid|the vendor)|came back|pay it back|paid back|pay back|brought back|bring (it )?back|who owes|owes? us|we owe|what .{0,12} owes?|settle now|cut (now|so far)|to cut|chase|"
                    r"something went wrong|did not work|nothing yet|nobody|someone else|somebody|needs you|things? (is|are|for you|on your desk)|left to (pay|receive|bill)|still to (pay|bill|cut|come)|held up|extra work|"
                    r"bought|not yet billed|take(n)? off|what it is for|what happened|what for|switch(ed)? (it )?off|put (it )?right|sent back|goes back|say (why|what|who)|worked out by itself|by themselves)\b")
# words that are right where they stand: a stored status, the name of a formula, a Windows or bank term
FINE = {"Held Up", "held up", "extra work", "Extra work", "bought", "Bought"}


def python_text(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module)) and n.body and isinstance(n.body[0], ast.Expr)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip and not re.match(r"\s*(SELECT|INSERT|UPDATE|DELETE|CREATE)\b", n.value)]


def page_text(path):
    t = re.sub(r"\{#.*?#\}|<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.S)
    return re.findall(r">([^<>{}]+)<|'([^'\n{}]+)'|\"([^\"\n{}]+)\"", t)


def script_text(path):
    t = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
    t = re.sub(r"(?m)^\s*//.*$|\s//\s[^\n'\"`]*$", "", t)
    return re.findall(r">([^<>{}`$(]+)<|'((?:[^'\\\n]|\\.)+)'|`([^`<>{}]+)`", t)


FILES = [f for d in ("apex", "apexwin", "trade/api", "trade/core") for f in sorted((ROOT / d).glob("*.py")) if "schema_v" not in f.name and f.name not in ("words.py", "practice.py")]
PAGES = [*sorted((ROOT / "apex" / "templates").glob("*.html")), *sorted((ROOT / "apexwin" / "templates").glob("*.html")), ROOT / "trade" / "ui" / "index.html"]
SCRIPTS = [*sorted((ROOT / "trade" / "ui").glob("*.js")), *sorted((ROOT / "apex" / "static").glob("*.js"))]


@pytest.mark.parametrize("path", [*FILES, *PAGES, *SCRIPTS], ids=lambda p: f"{p.parent.name}-{p.name}")
def test_no_casual_words(path):
    # names.js and apex.js also list the everyday words people may type in the search box
    found = [] if path.name in ("names.js", "apex.js") else python_text(path) if path.suffix == ".py" else page_text(path) if path.suffix == ".html" else script_text(path)
    said = [x if isinstance(x, str) else next((y for y in x if y), "") for x in found]
    bad = [(CASUAL.search(x)[0], x.strip()[:120]) for x in said if CASUAL.search(x) and x.strip() not in FINE and "(bought, [[" not in x]
    assert not bad


def test_stored_statuses_are_shown_in_official_words(w):
    assert words.official("Waiting For Approval") == "Pending Approval" and words.official("Held Up") == "On Hold"
    assert words.official("Sent") == "Submitted" and words.official("Sent", "Order to vendor") == "Issued"
    assert words.official("Status Held Up on site") == "Status On Hold on site" and words.official("Dropped the tiles") == "Dropped the tiles", "text that people typed is left alone"


def test_account_names_change_only_where_the_office_kept_them(w):
    now = {r[0]: (r[1], r[2]) for r in w.con.execute("SELECT code, name, note FROM accounts")}
    assert all(now[c][0] == n for c, (_o, n) in NAMES.items()) and all(now[c][1] == n for c, (_o, n) in NOTES.items())
    import sqlite3
    c = sqlite3.connect(":memory:")
    for n in range(1, 8):
        c.executescript(db.MIGRATIONS[n])
    c.execute("UPDATE accounts SET name = 'Site float' WHERE code = 2405")
    c.execute("UPDATE accounts SET name = 'Unbilled Revenue' WHERE code = 5122")
    c.executescript(db.MIGRATIONS[8])
    got = dict(c.execute("SELECT code, name FROM accounts"))
    assert got[2405] == "Site float" and got[2601] == "Work Done, Not Yet Billed" and got[1402] == "Unearned Revenue"
    assert not [v for v in now.values() if CASUAL.search(" | ".join(v))]
