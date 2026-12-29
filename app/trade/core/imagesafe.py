"""Pictures people upload (logos, signatures, site photos in letters): read safely, written whole.

open_image()   bytes or base64 -> a fully loaded Pillow image, or a clear refusal (StorageError) when the file is
               too large, is not a picture, or is a decompression bomb (a small file that would unpack to billions
               of pixels). Pillow's own bomb warning is turned into a refusal, and the file handle is always closed.
write_atomic() a file is written whole or not at all (temp file in the same folder, then replaced; the temp file is
               removed on any error)."""
import base64
import io
import os
import threading
import time
import uuid
import warnings

from .storage import StorageError

MAX_BYTES = 40 * 1024 * 1024        # the largest upload accepted
FORMATS = ("PNG", "JPEG", "WEBP", "BMP", "GIF", "TIFF", "MPO")
_ONE = threading.Lock()              # the warning filters belong to the whole program, so one picture at a time
MAX_PIXELS = 60_000_000             # 60 megapixels: any phone photo, never a decompression bomb


def decode_b64(b64, name="picture", max_bytes=MAX_BYTES):
    raw = str(b64 or "")
    if "," in raw[:200]:
        raw = raw.split(",", 1)[1]                     # a data URL: data:image/png;base64,....
    if len(raw) > max_bytes * 4 // 3 + 16:
        raise StorageError(f"'{_short(name)}' is larger than {max_bytes // (1024 * 1024)} MB. Use a smaller copy.")
    try:
        return base64.b64decode("".join(raw.split()), validate=True)      # some programs break the text into lines
    except (ValueError, TypeError):
        raise StorageError(f"'{_short(name)}' could not be read.") from None


def open_image(data, name="picture", max_bytes=MAX_BYTES, max_pixels=MAX_PIXELS, upright=False):
    """the picture in data (bytes, or base64 text), loaded; refused if it is not a picture or is too large"""
    from PIL import Image, ImageOps
    if isinstance(data, str):
        data = decode_b64(data, name, max_bytes)
    if len(data) > max_bytes:
        raise StorageError(f"'{_short(name)}' is larger than {max_bytes // (1024 * 1024)} MB. Use a smaller copy.")
    too_big = (f"'{_short(name)}' is too large a picture. Use a copy of at most "
               f"{max_pixels // 1_000_000} megapixels.")
    Image.init()                                    # every kind of picture this Pillow can read is known from here on
    try:
        with _ONE, warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=[f for f in FORMATS if f in Image.OPEN]) as src:
                if src.width * src.height > max_pixels:      # judged from the header: the pixels are never unpacked
                    raise StorageError(too_big)
                src.load()
                img = ImageOps.exif_transpose(src) if upright else src.copy()
    except StorageError:
        raise
    except (Image.DecompressionBombWarning, Image.DecompressionBombError):
        raise StorageError(too_big) from None
    except (OSError, ValueError, SyntaxError, EOFError):
        raise StorageError(f"'{_short(name)}' is not a picture Apex can use. Choose a PNG or JPG image.") from None
    return img


def image_bytes(img, fmt, **kw):
    b = io.BytesIO()
    img.save(b, fmt, **kw)
    return b.getvalue()


def write_atomic(path, data):
    """write the file whole or not at all"""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f".~{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for n in range(8):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:                              # open in a viewer or looked at by the virus guard for a moment
                if n == 7:
                    raise
                time.sleep(.05 * (n + 1))
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:                                          # the picture is written; a leftover is taken away at the next start
            pass


def _short(name):
    return str(name or "picture")[:60]
