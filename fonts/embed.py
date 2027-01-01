"""Write app/inter.blood, strong.blood, mono.blood and noto.blood: the letters of Inter,
JetBrains Mono and Noto Sans JP that the scenes use, as tables of numbers.

Needs fontTools. Run it from the repository root: python fonts/embed.py
"""
import io
from fontTools import subset
from fontTools.ttLib import TTFont

LETTERS = "20-7E,A0-FF,401,410-44F,451,2013,2014,2018,2019,201C,201D,2022,2026,2116,2190-2193"
CODE_LETTERS = "20-7E,A0-FF,401,410-44F,451,2013,2014,2026"


def embed(source, letters, name, about, page=False):
    """`letters` are code points in hex, or None for all that the file has.
    With `page` the pages take the file as their font too: a browser refuses
    one without the tables `post` and `OS/2`, which the scenes have no use for."""
    options = subset.Options()
    options.hinting = False
    options.layout_features = ["kern"]
    options.name_IDs = [0, 13, 14]
    options.notdef_outline = True
    options.drop_tables += ["GSUB", "GDEF", "STAT", "gasp"] + ([] if page else ["post", "OS/2"])
    font = TTFont(source, recalcTimestamp=False)
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=subset.parse_unicodes(letters) if letters else font.getBestCmap())
    subsetter.subset(font)
    out = io.BytesIO()
    font.save(out)
    data = out.getvalue()

    padded = data + bytes(-len(data) % 8)
    words = [f"0x{int.from_bytes(padded[i:i + 8], 'little'):016X}u64" for i in range(0, len(padded), 8)]
    rows = "\n".join("    " + ", ".join(words[i:i + 6]) + "," for i in range(0, len(words), 6))
    upper = name.upper()
    with open(f"app/{name}.blood", "w", encoding="utf-8", newline="\n") as f:
        f.write(f"""{about}
namespace ovel_app

const {upper}_LEN: u64 = {len(data)}u64

/// The bytes of the .ttf, eight to a number, the first in the lowest bits.
const {upper}: [u64; {len(words)}] = [
{rows}
]

/// The .ttf file.
pub fn {name}() -> Vec<u8> {{
    let out = Vec.with_capacity<u8>({upper}_LEN)
    for i in 0..{upper}_LEN {{
        out.push((({upper}[i / 8u64] >> ((i % 8u64) * 8u64)) & 255u64).to_u8())
    }}
    out
}}
""")
    print(name, len(data), "bytes")


embed("fonts/Inter-Regular.ttf", LETTERS, "inter", """/// Inter Regular, cut to the letters of the scenes by fonts/embed.py: a page
/// has no files to read a font from. Under the SIL Open Font License, see
/// fonts/Inter-OFL.txt.""", page=True)
embed("fonts/JetBrainsMonoNL-Regular.ttf", CODE_LETTERS, "mono", """/// JetBrains Mono NL Regular, cut to the letters of the scenes with code by
/// fonts/embed.py. Under the SIL Open Font License, see
/// fonts/JetBrainsMono-OFL.txt.""")
embed("fonts/NotoSansJP-Regular-scene.ttf", None, "noto", """/// Noto Sans JP Regular, cut to the characters of the text scene by
/// fonts/japanese.py and fonts/embed.py. Under the SIL Open Font License, see
/// fonts/NotoSansJP-OFL.txt.""")
embed("fonts/Inter-SemiBold.ttf", LETTERS, "strong", """/// Inter SemiBold, for the headings and buttons of the scenes, cut by
/// fonts/embed.py. Under the SIL Open Font License, see fonts/Inter-OFL.txt.""", page=True)
