"""Write app/inter.blood: the letters of Inter that the scenes use, as a table of numbers.

Needs fontTools. Run it from the repository root: python fonts/embed.py
"""
import io
from fontTools import subset
from fontTools.ttLib import TTFont

LETTERS = "20-7E,A0-FF,401,410-44F,451,2013,2014,2018,2019,201C,201D,2022,2026,2116,2190-2193"

options = subset.Options()
options.hinting = False
options.layout_features = ["kern"]
options.name_IDs = [0, 13, 14]
options.notdef_outline = True
options.drop_tables += ["GSUB", "GDEF", "STAT", "post", "OS/2", "gasp"]
font = TTFont("fonts/Inter-Regular.ttf", recalcTimestamp=False)
subsetter = subset.Subsetter(options)
subsetter.populate(unicodes=subset.parse_unicodes(LETTERS))
subsetter.subset(font)
out = io.BytesIO()
font.save(out)
data = out.getvalue()

padded = data + bytes(-len(data) % 8)
words = [f"0x{int.from_bytes(padded[i:i + 8], 'little'):016X}u64" for i in range(0, len(padded), 8)]
rows = "\n".join("    " + ", ".join(words[i:i + 6]) + "," for i in range(0, len(words), 6))
with open("app/inter.blood", "w", encoding="utf-8", newline="\n") as f:
    f.write(f"""/// Inter Regular, cut to the letters of the scenes by fonts/embed.py: a page
/// has no files to read a font from. Under the SIL Open Font License, see
/// fonts/Inter-OFL.txt.
namespace ovel_app

const INTER_LEN: u64 = {len(data)}u64

/// The bytes of the .ttf, eight to a number, the first in the lowest bits.
const INTER: [u64; {len(words)}] = [
{rows}
]

/// The .ttf file.
pub fn inter() -> Vec<u8> {{
    let out = Vec.with_capacity<u8>(INTER_LEN)
    for i in 0..INTER_LEN {{
        out.push(((INTER[i / 8u64] >> ((i % 8u64) * 8u64)) & 255u64).to_u8())
    }}
    out
}}
""")
print(len(data), "bytes")
