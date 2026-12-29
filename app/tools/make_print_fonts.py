"""Makes the fonts of the printed documents (trade/fonts) from the fonts the program already carries. Only needed again when
those fonts change; needs fontTools. Inter: plain, semi-bold, bold, a slanted plain, and two with figures of one width.
Manrope: the headings. Both are under the SIL Open Font License (trade/fonts/Inter-OFL.txt, Manrope-OFL.txt)."""
from pathlib import Path

from fontTools.misc.transform import Transform
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
OUT, INTER, MANROPE = ROOT / "trade" / "fonts", ROOT / "apex" / "pdf", ROOT / "apex" / "static" / "fonts" / "manrope-latin-wght-normal.woff2"


def named(font, name):
    for i in (1, 3, 4, 6, 16):
        font["name"].setName(name, i, 3, 1, 1033)
    return font


def one_width(font):
    """every figure gets the width of the widest one and stands in the middle of it, so amounts line up under each other"""
    names = [font.getBestCmap()[ord(ch)] for ch in "0123456789"]
    wide = max(font["hmtx"][n][0] for n in names)
    for n in names:
        width, left = font["hmtx"][n]
        move = (wide - width) // 2
        font["glyf"][n].coordinates.translate((move, 0))
        font["glyf"][n].recalcBounds(font["glyf"])
        font["hmtx"][n] = (wide, left + move)
    return wide


def slanted(font, lean=0.17):
    glyphs, new = font.getGlyphSet(), {}
    for n in font.getGlyphOrder():
        pen = TTGlyphPen(None)
        rec = DecomposingRecordingPen(glyphs)
        glyphs[n].draw(rec)
        rec.replay(TransformPen(pen, Transform(1, 0, lean, 1, 0, 0)))
        new[n] = pen.glyph()
    for n, g in new.items():
        font["glyf"][n] = g
    return font


def main():
    for src, name in (("Regular", "Inter-Regular"), ("SemiBold", "Inter-SemiBold"), ("Bold", "Inter-Bold")):
        named(TTFont(INTER / f"Inter-{src}.ttf"), name).save(OUT / f"{name}.ttf")
    named(slanted(TTFont(INTER / "Inter-Regular.ttf")), "Inter-Slanted").save(OUT / "Inter-Slanted.ttf")
    for src in ("Regular", "SemiBold", "Bold"):
        f = TTFont(INTER / f"Inter-{src}.ttf")
        print(src, "width of a figure:", one_width(f))
        named(f, f"InterNum-{src}").save(OUT / f"Inter-Num-{src}.ttf")
    f = TTFont(MANROPE)
    f.flavor = None
    instantiateVariableFont(f, {"wght": 800}, inplace=True)
    named(f, "Manrope-ExtraBold").save(OUT / "Manrope-ExtraBold.ttf")


if __name__ == "__main__":
    main()
