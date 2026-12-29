"""Title Case for labels, report names and column headings: every word capitalised except short joining words
(of, and, to, in...) in the middle; abbreviations (GST, SO No., HSN/SAC) and figures are left as they are."""
import re

SMALL = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "if", "in", "into", "nor", "of", "on", "or",
         "per", "the", "to", "vs", "via", "with", "than"}
KEEP = {"e.g.", "u/s", "i.e.", "etc.", "vs."}


def _word(w, first):
    m = re.match(r'^([(\[“"‘\'/]*)(.*?)([)\]”"’\'.,:;!?]*)$', w)
    pre, core, post = m.groups()
    if not core or core.lower() in KEEP or (core + post).lower() in KEEP:
        return w
    if re.search(r"\d", core) or re.search(r"\.\w", core) or any(c.isupper() for c in core[1:]):
        return w
    parts = re.split(r"([-/])", core)
    out = []
    for i, p in enumerate(parts):
        if p in ("-", "/") or not p:
            out.append(p)
            continue
        start = (first and i == 0) or (pre and i == 0) or (i > 0 and parts[i - 1] in "-/")
        out.append(p if (p.lower() in SMALL and not start) else (p[0].upper() + p[1:]))
    return pre + "".join(out) + post


def title(text):
    if not text:
        return text
    out, first = [], True
    for t in str(text).split(" "):
        if not t:
            out.append(t)
            continue
        out.append(_word(t, first))
        first = t.endswith(("(", ":")) or t in ("–", "—", "/", "→", "·", "|", "&")
    return " ".join(out)
