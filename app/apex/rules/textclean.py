"""Clean text that comes from Excel, Word and PDF datasheets before it reaches a quotation."""
import re
import unicodedata

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿­"), None)
_SPACES = dict.fromkeys(map(ord, "            "
                                 "  　\t\x0b\x0c"), " ")
_BULLETS = "▪●◦‣⁃∙■□►▶➢➔❖◆◇♦·"
_QUOTES = {"‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
           "“": '"', "”": '"', "„": '"', "″": '"'}
_DASHES = {"‐": "-", "‑": "-", "‒": "-", "−": "-"}


def clean_text(s, keep_newlines=True):
    """
    * Excel line-break codes (_x000D_, CR/LF), tabs and odd spaces -> normal spaces / newlines
    * invisible characters (zero-width, soft hyphen, BOM) removed
    * Wingdings / Symbol bullets from Word or datasheets (private-use characters) -> '•'
    * ligatures from PDF copy (ﬁ, ﬂ) expanded; curly quotes straightened
    * repeated spaces collapsed, lines trimmed, more than one blank line removed
    """
    if s is None:
        return ""
    s = str(s)
    s = re.sub(r"_x000[dD]_", "", s)
    s = re.sub(r"_x([0-9A-Fa-f]{4})_", _excel_escape, s)   # other Excel escapes
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace(" ", "\n").replace(" ", "\n")
    s = s.translate(_ZERO_WIDTH).translate(_SPACES)
    s = "".join(unicodedata.normalize("NFKC", c) if 0xFB00 <= ord(c) <= 0xFB06 else c for c in s)      # these alone: the rule would make m2 of a square metre sign
    out = []
    for ch in s:
        cp = ord(ch)
        if 0xE000 <= cp <= 0xF8FF or ch in _BULLETS:
            out.append("•")
        elif ch in _QUOTES:
            out.append(_QUOTES[ch])
        elif ch in _DASHES:
            out.append(_DASHES[ch])
        elif cp < 32 and ch != "\n":
            continue
        else:
            out.append(ch)
    s = "".join(out)
    lines = [re.sub(r" {2,}", " ", ln).strip() for ln in s.split("\n")]
    lines = [re.sub(r"^•(?=\S)", "• ", ln) for ln in lines]     # '•Text' -> '• Text'
    s = "\n".join(lines)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    if not keep_newlines:
        s = " ".join(s.split())
    return s


ITEM_TEXT_FIELDS = ("desc", "make", "model", "hsn", "unit")


def _excel_escape(m):
    cp = int(m.group(1), 16)
    # a lone UTF-16 surrogate (D800-DFFF) is not a real character: it breaks saving and PDFs, so drop it
    return "" if 0xD800 <= cp <= 0xDFFF else chr(cp)


_HSN_PREFIX = re.compile(r"^\s*(?:hsn|sac|hsn\s*/\s*sac|hsn\s*code|sac\s*code)\s*(?:no\.?|code)?\s*[:\-.#]?\s*", re.I)


def clean_item(it):
    changed = False
    for k in ITEM_TEXT_FIELDS:
        if k in it and isinstance(it[k], str):
            v = clean_text(it[k], keep_newlines=(k == "desc"))
            if k == "hsn":
                v = _HSN_PREFIX.sub("", v)                      # "HSN: 8525 80" -> "852580"
                v = v.replace(" ", "").replace(".", "")
            if v != it[k]:
                it[k] = v
                changed = True
    if isinstance(it.get("extras"), list):
        new = [clean_text(x, False) if isinstance(x, str) else x for x in it["extras"]]
        if new != it["extras"]:
            it["extras"] = new
            changed = True
    return changed
