"""Puts the channel name on the 3D banner (2026-12-14). YouTube shows only the middle strip of a 2560x1440 banner on
computers (about 1546x423 around the centre), so the words sit there."""
import sys
from pathlib import Path

import skia

FONT = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "LilitaOne-Regular.ttf"


def words(c, text, size, y, fill, ink, outline):
    tf = skia.Typeface.MakeFromFile(str(FONT))
    font = skia.Font(tf, size)
    w = font.measureText(text)
    x = 1280 - w / 2
    blob = skia.TextBlob.MakeFromString(text, font)
    c.drawTextBlob(blob, x + 8, y + 10, skia.Paint(AntiAlias=True, Color=skia.Color(0, 0, 0, 90)))
    st = skia.Paint(AntiAlias=True, Color=ink, Style=skia.Paint.kStroke_Style, StrokeWidth=outline,
                    StrokeJoin=skia.Paint.kRound_Join)
    c.drawTextBlob(blob, x, y, st)
    c.drawTextBlob(blob, x, y, skia.Paint(AntiAlias=True, Color=fill))


def main(src, out):
    img = skia.Image.open(src)
    surf = skia.Surface(img.width(), img.height())
    c = surf.getCanvas()
    c.drawImage(img, 0, 0)
    ink = skia.Color(32, 26, 40)
    words(c, "WEIRD LITTLE STORIES", 150, 728, skia.ColorWHITE, ink, 26)
    words(c, "a new made-up story every day", 62, 835, skia.Color(255, 222, 70), ink, 14)
    surf.makeImageSnapshot().save(out, skia.kPNG)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
