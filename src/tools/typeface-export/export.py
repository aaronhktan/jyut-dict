"""Export a font as an SVG font for stroke-order.

Run with the stroke-order Python environment (requires fonttools>=4.50):
    python3 export.py <font-file> -o <output.svg>
"""

import argparse
from collections import defaultdict
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont


DEFAULT_FONT = Path.home() / "Library/Fonts/NotoSansTC-VariableFont_wght.ttf"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "stroke-order/data/noto-sans-tc-regular.svg"
DEFAULT_WEIGHT = 400


def unicode_sequences(font):
    """Keep aliases and variation sequences, including default variants."""
    cmap = font.getBestCmap()
    sequences = defaultdict(list)
    for table in font["cmap"].tables:
        if table.format == 14:
            for selector, variants in table.uvsDict.items():
                for base, name in variants:
                    sequences[name or cmap[base]].append((base, selector))
    for code, name in cmap.items():
        sequences[name].append((code,))
    return sequences


def write_svg(font, out, font_family, weight, font_id):
    em = font["head"].unitsPerEm
    metrics = font["OS/2"]
    names = font["name"]
    sequences = unicode_sequences(font)
    glyphs = font.getGlyphSet()

    # The stroke-order reader uses a one-em box, excluding line spacing.
    out.write(f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg">
    <metadata>
        {escape(names.getDebugName(0))} {escape(names.getDebugName(13))}
    </metadata>
    <defs>
        <font id="{font_id}" horiz-adv-x="{em}" vert-adv-y="{em}">
            <font-face font-family="{font_family}" font-weight="{weight}" font-stretch="normal" units-per-em="{em}" ascent="{metrics.sTypoAscender}" descent="{metrics.sTypoDescender}"/>
''')
    for name in font.getGlyphOrder():
        glyph = glyphs[name]
        pen = SVGPathPen(glyphs)
        glyph.draw(pen)
        attrs = ""
        if glyph.width != em:
            attrs += f' horiz-adv-x="{glyph.width}"'
        if glyph.height is not None and glyph.height != em:
            attrs += f' vert-adv-y="{glyph.height}"'
        path = pen.getCommands()
        if path:
            attrs += f' d="{path}"'
        if name == ".notdef":
            out.write(f'            <missing-glyph{attrs}/>\n')
            continue
        for sequence in sequences.get(name, [()]):
            codes = "".join(f"&#x{code:X};" for code in sequence)
            mapping = f' unicode="{codes}"' if codes else ""
            out.write(f'            <glyph glyph-name={quoteattr(name)}{mapping}{attrs}/>\n')
    out.write("        </font>\n    </defs>\n</svg>\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font", nargs="?", type=Path, default=DEFAULT_FONT, help="Font file")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT, help="Destination SVG file")
    parser.add_argument("-w", "--weight", type=int, default=DEFAULT_WEIGHT, help="Weight class for variable fonts (default 400)")
    args = parser.parse_args()

    if not args.font.is_file():
        parser.error(f"Font not found: {args.font}")
    if args.output.resolve() == args.font.resolve():
        parser.error("Output must differ from the input font.")

    with TTFont(args.font) as font:
        if "fvar" in font:
            instantiateVariableFont(font, {"wght": args.weight}, inplace=True)
            for glyph in font["glyf"].values():
                if glyph.numberOfContours > 0:
                    glyph.coordinates.toInt()
        if font["OS/2"].usWeightClass != args.weight:
            parser.error(f"Expected weight class {args.weight}, got {font['OS/2'].usWeightClass}.")

        font_family = font["name"].getBestFamilyName()
        weight = args.weight
        font_id = font_family.replace(" ", "") + f"-{weight}"

        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8") as out:
            write_svg(font, out, font_family, weight, font_id)
        print(f"Exported {len(font.getGlyphOrder()):,} glyphs to {args.output}")


if __name__ == "__main__":
    main()
