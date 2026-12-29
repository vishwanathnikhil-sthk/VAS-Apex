"""Brand colour extraction from a logo + WCAG contrast helpers."""
import colorsys
import io


def hex_to_rgb(h):
    h = str(h or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"'{h[:20]}' is not a colour code like #1E0A67")
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        raise ValueError(f"'{h}' is not a colour code like #1E0A67") from None


def rgb_to_hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def _lum(rgb):
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = _lum(hex_to_rgb(a)), _lum(hex_to_rgb(b))
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def ensure_white_text(hex_color, min_ratio=4.5):
    """Darken a colour (keeping its hue) until white text on it passes WCAG AA."""
    r, g, b = [c / 255 for c in hex_to_rgb(hex_color)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    for _ in range(60):
        cur = rgb_to_hex([c * 255 for c in colorsys.hls_to_rgb(h, l, s)])
        if contrast(cur, "#FFFFFF") >= min_ratio:
            return cur
        l = max(0, l - 0.02)
    return rgb_to_hex([c * 255 for c in colorsys.hls_to_rgb(h, l, s)])


def tint(hex_color, amount=0.88):
    """Mix with white - used for light section-row backgrounds."""
    r, g, b = hex_to_rgb(hex_color)
    return rgb_to_hex([c + (255 - c) * amount for c in (r, g, b)])


def text_on(hex_color):
    return "#FFFFFF" if contrast(hex_color, "#FFFFFF") >= contrast(hex_color, "#111111") else "#111111"


def extract_palette(image_bytes):
    """Return {'primary','accent','candidates'} from a logo image."""
    from PIL import Image

    from . import imagesafe
    img = imagesafe.open_image(image_bytes, "logo").convert("RGBA")      # refuses a file that unpacks to billions of pixels
    img.thumbnail((160, 160))
    pixels = []
    flat = getattr(img, "get_flattened_data", None)       # Pillow 12+; getdata goes in Pillow 14
    for r, g, b, a in (flat() if flat else img.getdata()):
        if a < 128:
            continue
        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        if l > 0.93 or l < 0.06:      # skip near-white background and near-black text
            continue
        pixels.append((r, g, b))
    if len(pixels) < 20:
        return {"primary": "#1F3A93", "accent": "#E67E22", "candidates": [], "note":
                "Logo has no clear colours - the default colours are used."}
    pal = Image.new("RGB", (len(pixels), 1))
    pal.putdata(pixels)
    q = pal.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    palette = q.getpalette()[:24]
    counts = sorted(q.getcolors(), reverse=True)
    merged = []   # merge near-identical shades so one colour's area is not split up
    for count, idx in counts:
        rgb = tuple(palette[idx * 3: idx * 3 + 3])
        for m in merged:
            if sum((a - b) ** 2 for a, b in zip(m[1], rgb, strict=False)) < 40 ** 2:
                m[0] += count
                break
        else:
            merged.append([count, rgb])
    cands = []
    for count, rgb in merged:
        h, l, s = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
        c_ratio = contrast(rgb_to_hex(rgb), "#FFFFFF")
        # prefer frequent, saturated colours that already carry white text well
        score = count * (0.35 + s) * (0.15 + 0.85 * min(1.0, c_ratio / 4.5))
        if c_ratio >= 7.0 and l < 0.35:
            score *= 1.25      # a deep, high-contrast colour makes the best title bar (white text on it)
        cands.append({"hex": rgb_to_hex(rgb), "count": count, "hue": h, "sat": s, "score": score})
    cands.sort(key=lambda c: c["score"], reverse=True)
    primary = cands[0]
    accent = None
    for c in cands[1:]:
        dh = min(abs(c["hue"] - primary["hue"]), 1 - abs(c["hue"] - primary["hue"]))
        if dh > 0.08 and c["sat"] > 0.25:
            accent = c
            break
    if accent is None:
        accent = cands[1] if len(cands) > 1 else primary
    return {"primary": ensure_white_text(primary["hex"]), "accent": accent["hex"],
            "raw_primary": primary["hex"], "candidates": [c["hex"] for c in cands]}
