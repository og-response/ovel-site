"""Write builder/mark.blood: the logo, the 404 and the tab icon as outlines of Inter ExtraBold.

Needs fontTools. Run it from the repository root: python fonts/mark.py
"""
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

TIGHT = -40  # font units between letters, on top of their own spacing

font = TTFont("fonts/Inter-ExtraBold-mark.ttf")
glyphs = font.getGlyphSet()
cmap = font.getBestCmap()


def draw(text, pen):
    """`text` at the origin, y down."""
    x = 0
    for ch in text:
        g = glyphs[cmap[ord(ch)]]
        g.draw(TransformPen(pen, (1, 0, 0, -1, x, 0)))
        x += g.width + TIGHT


def outline(text):
    """The box of the letters' ink and their path."""
    bounds = BoundsPen(glyphs)
    draw(text, bounds)
    path = SVGPathPen(glyphs, lambda v: str(round(v)))
    draw(text, path)
    x0, y0, x1, y1 = bounds.bounds
    return x0, y0, x1 - x0, y1 - y0, path.getCommands()


def rows(name, text):
    x, y, w, h, path = outline(text)
    return f'pub const {name}_BOX: str = "{x:.0f} {y:.0f} {w:.0f} {h:.0f}"\npub const {name}: str = "{path}"\n'


x, y, w, h, o = outline("O")
side = h / 0.62
icon = f'pub const ICON_BOX: str = "{x + w / 2 - side / 2:.0f} {y + h / 2 - side / 2:.0f} {side:.0f} {side:.0f}"\n'
with open("builder/mark.blood", "w", encoding="utf-8", newline="\n") as f:
    f.write(
        "/// Letters of Inter ExtraBold as SVG paths, by fonts/mark.py. Under the SIL\n"
        "/// Open Font License, see fonts/Inter-OFL.txt.\nnamespace ovel_site\n\n"
        + rows("LOGO", "OVEL") + "\n" + rows("LOST", "404") + "\n" + icon + rows("ICON_O", "O").split("\n", 1)[1])
