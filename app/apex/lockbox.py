"""Locks the files that Apex puts in OneDrive, with Python's own tools. Without the office key they are noise, and a file that was altered is not opened.

Each file has a random number of its own. The key and that number give a stream (SHAKE-256) that is laid over the packed contents, and an HMAC over the result."""
import hashlib
import hmac
import re
import secrets
import zlib

LETTERS = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"               # without 0, O, 1 and I, which look alike
HEAD = b"APX2"


class Locked(OSError):
    """Not a whole file of this office: it is still arriving, damaged, or locked with another key."""


def new_key():
    return "-".join("".join(secrets.choice(LETTERS) for _ in range(5)) for _ in range(5))


def clean(typed):
    """The key as it is written down, or None. Small letters, spaces and missing dashes are all right."""
    k = re.sub(r"[^A-Z0-9]", "", str(typed or "").upper())
    return "-".join(k[i:i + 5] for i in range(0, 25, 5)) if len(k) == 25 and set(k) <= set(LETTERS) else None


class Box:
    def __init__(self, key):
        raw = key.replace("-", "").encode()
        self._over, self._mark = (hashlib.sha256(b"apex " + w + b" " + raw).digest() for w in (b"stream", b"mark"))
        self.check = hmac.new(self._mark, b"this is the key", "sha256").hexdigest()

    def _lay(self, no, data):
        n = len(data)
        stream = hashlib.shake_256(self._over + no).digest(n)
        return (int.from_bytes(data, "little") ^ int.from_bytes(stream, "little")).to_bytes(n, "little")

    def lock(self, data, level=6):
        no = secrets.token_bytes(16)
        body = HEAD + no + self._lay(no, zlib.compress(data, level))
        return body + hmac.new(self._mark, body, "sha256").digest()

    def open(self, blob):
        body, mark = blob[:-32], blob[-32:]
        if len(blob) < 52 or body[:4] != HEAD or not hmac.compare_digest(mark, hmac.new(self._mark, body, "sha256").digest()):
            raise Locked("This file cannot be opened yet.")
        return zlib.decompress(self._lay(body[4:20], body[20:]))
