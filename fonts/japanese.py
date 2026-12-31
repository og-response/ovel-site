"""Write fonts/NotoSansJP-Regular-scene.ttf: Noto Sans JP at its regular weight,
cut to the characters of TEXT. The whole font is 9.6 MB, so it is not kept here.

Needs fontTools and NotoSansJP[wght].ttf from Google Fonts:
https://github.com/google/fonts/tree/main/ofl/notosansjp
Run it from the repository root: python fonts/japanese.py PATH_TO_THE_FONT
Then write the numbers with python fonts/embed.py
"""
import sys
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

TEXT = "にない文字は、で描きます。"

options = subset.Options()
options.hinting = False
options.layout_features = []
options.name_IDs = [0, 1, 2, 4, 6, 13, 14]
options.notdef_outline = True
options.drop_tables += ["GSUB", "GPOS", "GDEF", "BASE", "gasp", "vhea", "vmtx"]
font = TTFont(sys.argv[1], recalcTimestamp=False)
subsetter = subset.Subsetter(options)
subsetter.populate(text=TEXT)
subsetter.subset(font)
instancer.instantiateVariableFont(font, {"wght": 400}, inplace=True)
del font["STAT"]
# The file is named after its thinnest weight.
for record in font["name"].names:
    names = {1: "Noto Sans JP", 2: "Regular", 4: "Noto Sans JP Regular", 6: "NotoSansJP-Regular"}
    if record.nameID in names:
        record.string = names[record.nameID]
font.save("fonts/NotoSansJP-Regular-scene.ttf")
print(font["maxp"].numGlyphs, "glyphs")
