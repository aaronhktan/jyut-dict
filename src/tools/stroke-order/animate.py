"""Animate a single character or the Han rows of charcount.csv."""

import argparse
import csv
import json
import math
import re
import shutil
import sys
import unicodedata
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from fontTools.pens.svgPathPen import SVGPathPen

from graphics import SOURCES, outline

DATA_DIR = Path(__file__).resolve().parent / "data"

IDS = DATA_DIR / "cjkvi/ids.txt"
GRAPHICS = [*SOURCES, DATA_DIR / "animCJK/graphicsJa.txt"]


def frequencies(filename):
    with filename.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream)
        next(rows)
        return {c: int(n) for c, n in rows if c == "〇" or
                unicodedata.name(c, "").startswith(("CJK ", "KANGXI RADICAL "))}


def load(files=GRAPHICS):
    graphics, sources = {}, {}
    for file in files:
        with file.open(encoding="utf-8") as stream:
            for row in map(json.loads, stream):
                c = row["character"]
                if c not in graphics:
                    graphics[c] = list(zip(row["strokes"], row["medians"], strict=True))
                    sources[c] = f"{file.parent.name}/{file.name}"
    # Match 學, 黃 and 翟 in Make Me a Hanzi while retaining the original
    # outline/median pairs from the Japanese dataset.
    for c, order in {
        "黌": [*range(4, 8), *range(4), *range(8, 20), 21, 20, 22, 23, 24],
        "糴": [*range(18), 19, 20, 18, 21],
    }.items():
        assert sorted(order) == list(range(len(graphics[c])))
        graphics[c] = [graphics[c][i] for i in order]
        sources[c] += " (reordered)"
    return graphics, sources


def fit(strokes, left, top, right, bottom):
    """Fit an ordered part into a top-down box; graphics.txt uses y-up."""
    paths = [outline(d) for d, _ in strokes]
    xs, ys, xe, ye = zip(*(p.bounds for p in paths))
    sx = (right - left) / (max(xe) - min(xs))
    sy = (bottom - top) / (max(ye) - min(ys))
    tx, ty = left - min(xs) * sx, 900 - bottom - min(ys) * sy
    result = []
    for p, (_, points) in zip(paths, strokes):
        pen = SVGPathPen(None, ntos=lambda x: f"{x:.2f}".rstrip("0").rstrip("."))
        p.transform(sx, 0, 0, sy, tx, ty).draw(pen)
        result.append((pen.getCommands(), [(round(x*sx+tx), round(y*sy+ty)) for x, y in points]))
    return result


# Left-side forms have special proportions and sometimes different final strokes.
DONORS = {
    "口": ("唱", 3), "亻": ("他", 2), "木": ("椅", 4), "氵": ("溪", 3),
    "扌": ("提", 3), "火": ("燈", 4), "土": ("地", 3), "子": ("孩", 3),
    "女": ("媽", 3), "月": ("腦", 4), "忄": ("情", 3), "糹": ("緒", 6),
    "米": ("糧", 6), "日": ("時", 4), "言": ("語", 7), "石": ("確", 5),
    "車": ("輪", 7), "金": ("銀", 8), "禾": ("種", 5), "虫": ("蝴", 6),
    "𧾷": ("路", 7), "魚": ("鮮", 11), "馬": ("騎", 10), "犭": ("獨", 3),
    "彳": ("徑", 3), "目": ("睛", 5), "飠": ("飯", 8), "山": ("峰", 3),
    "礻": ("神", 4), "骨": ("體", 10), "身": ("躲", 7), "革": ("鞋", 9),
    "王": ("珠", 4), "牛": ("物", 4), "衤": ("被", 5), "阝": ("院", 2),
    "巾": ("帽", 3), "冫": ("冰", 2), "纟": ("线", 3), "钅": ("银", 5),
    "讠": ("话", 2), "饣": ("饭", 3), "马": ("骑", 3), "鱼": ("鲜", 8),
    "耳": ("聰", 6), "弓": ("張", 3), "舟": ("船", 6),
}


def decompositions(ids):
    with ids.open(encoding="utf-8-sig") as stream:
        return {r[1]: r[2].split("[")[0].split("$")[0].lstrip("^")
                for r in csv.reader(stream, delimiter="\t") if len(r) >= 3}


def components(g, ids, hant=GRAPHICS[2]):
    parts = decompositions(ids)
    parts.update({
        "𮃹": "⿱穴爪", "𬛸": "⿱臼工", "漒": "⿰氵強",
        "蔃": "⿱艹強", "鏹": "⿰金強", "踭": "⿰𧾷爭", "睩": "⿰目彔",
        "懕": "⿱厭心", "茍": "⿱艹句",
    })
    g = dict(g)
    with hant.open(encoding="utf-8") as stream:
        grass = next(row for row in map(json.loads, stream) if row["character"] == "艹")
    g.update({
        "𡕰": g["傻"][2:], "艹": list(zip(grass["strokes"], grass["medians"], strict=True)),
        "𣅀": g["音"][:2] + fit(g["日"], 270, 350, 750, 900),
        "臯": fit(g["自"], 260, 60, 760, 500) + fit(g["皐"][5:], 90, 510, 934, 960),
        "鳯": g["鳳"][:2] + g["鳳"][3:],
        "冇": g["有"][:2] + fit(g["冂"], 350, 455, 810, 955),
        "驘": g["贏"][:10] + fit(g["馬"], 348, 513, 587, 954)
              + fit(g["贏"][-3:], 593, 483, 982, 950),
        "𡙁": g["爽"][:1] + fit(g["𠈌"][:4], 170, 296, 379, 659)
              + fit(g["𠈌"][4:], 575, 261, 794, 634) + g["爽"][-2:],
        "𠒇": fit(g["白"][:3], 198, 55, 784, 567) + fit(g["丷"], 351, 296, 644, 438)
              + fit(g["白"][-1:], 311, 476, 708, 542) + fit(g["兒"][-2:], 124, 509, 945, 932),
        "乸": fit(g["也"][:2], 49, 136, 505, 766) + g["也"][2:]
              + fit(g["母"], 509, 115, 974, 668),
        "攰": fit(g["支"][:3], 53, 82, 509, 948) + fit(g["支"][3:], 244, 573, 974, 961)
              + fit(g["力"], 520, 86, 921, 679),
        "磿": g["歷"][:12] + fit(g["石"], 326, 594, 850, 964),
        "尐": fit(g["小"], 130, 74, 816, 509) + fit(g["乀"], 107, 497, 948, 934),
        "𤈂": fit(g["一"], 125, 70, 900, 145) + fit(g["貴"][:5], 70, 95, 955, 725)
              + fit(g["灬"], 110, 760, 925, 945),
    })

    return component_builder(g.get, parts), parts


def component_builder(lookup, parts):
    """Compose ordered outline/median pairs from IDS and a graphics lookup."""
    @lru_cache(maxsize=2048)
    def build(c):
        strokes = lookup(c)
        if strokes:
            return strokes
        if c in parts.get(c, ""):
            raise ValueError(f"Recursive decomposition: {c}")
        tokens = iter(parts[c])

        def parse(root=False):
            op = next(tokens)
            if not 0x2ff0 <= ord(op) <= 0x2ffb:
                return build(op)
            a = parts[c][1] if root else None
            first, second = parse(), parse()
            if op == "⿰":
                if root and parts[c][-1] in "刂阝":
                    return fit(first, 53, 100, 650, 918) + fit(second, 674, 74, 939, 952)
                if a in DONORS:
                    donor, n = DONORS[a]
                    if donor_strokes := lookup(donor):
                        first = donor_strokes[:n]
                split = 490 if a not in DONORS else 380
                if a and a in "亻忄氵扌口彳阝冫纟讠饣":
                    split = 315
                if len(second) <= 5:
                    split += 50
                small = {"口": (330, 660), "日": (235, 735), "石": (200, 790),
                         "山": (275, 737), "目": (160, 840), "土": (225, 770),
                         "月": (136, 911), "女": (150, 852)}
                top, base = small.get(a, (95, 925))
                inset = 120 if len(second) <= 5 else 0
                return fit(first, 48, top, split, base) + fit(second, split+18, 59+inset, 975, 955-inset)
            if op == "⿱":
                if a == "竹":
                    first = lookup("⺮") or first
                if a == "雨":
                    if snow := lookup("雪"):
                        first = snow[:8]
                if a == "穴":
                    # The compact roof has a hooked fifth stroke, unlike standalone 穴.
                    if cave := lookup("窮"):
                        first = cave[:5]
                split = {"艹": 262, "艹": 260, "宀": 285, "冖": 245, "亠": 250,
                         "竹": 310, "穴": 360, "雨": 383, "罒": 298, "山": 337,
                         "𦥯": 530}.get(a, 478)
                if len(second) < 5 and len(first) > 4:
                    split = max(split, 564)
                inset = 190 if a in ("日", "自", "口") else 76
                return fit(first, inset, 60, 1024-inset, split) + fit(second, 73, split+18, 951, 952)
            if op in ("⿲", "⿳"):
                items = [first, second, parse()]
                if op == "⿳":
                    cuts = [55, 310, 540, 975]
                    return sum((fit(s, 102, cuts[i], 922, cuts[i+1]-12) for i,s in enumerate(items)), [])
                return sum((fit(s, 50+315*i, 85, 350+315*i, 955) for i,s in enumerate(items)), [])
            if op == "⿴" and a == "囗":
                return first[:2] + fit(second, 337, 287, 685, 719) + first[2:]
            if op == "⿵" and a == "門":
                return first + fit(second, 344, 446, 670, 825)
            if op == "⿸":
                box = {"疒": (340, 326, 927, 952), "尸": (345, 420, 949, 956)}[a]
                return first + fit(second, *box)
            if op == "⿷" and a == "匚":
                return first[:1] + fit(second, 350, 235, 845, 769) + first[1:]
            if op == "⿺" and a == "辶":
                return fit(second, 330, 75, 880, 692) + first
            raise ValueError((c, op))

        result = parse(root=True)
        if next(tokens, None) is not None:
            raise ValueError(f"Invalid decomposition: {c}")
        return result

    return build


STYLE = """
@keyframes draw {from{visibility:visible;stroke-dashoffset:var(--offset)}
  90%,100%{visibility:visible;stroke-dashoffset:0}}
@keyframes pending {from,to{opacity:0}}
.completed{animation-name:pending}
.brush{fill:none;stroke:blue;stroke-linecap:round;stroke-linejoin:round;
  visibility:hidden;animation-name:draw;animation-timing-function:linear}
"""


def brush_radius(d, median, unit):
    """Size the clipped brush to the distance from the pen path to the ink."""
    segments = []
    for a, b in zip(median, median[1:]):
        start = complex(*a)
        delta = complex(*b) - start
        if delta:
            segments.append((start, delta))
    def distance(point, start, delta):
        t = min(1, max(0, ((point - start) / delta).real))
        return abs(point - start - t * delta)

    # Sample edges and curves so rounded caps clear the whole outline.
    from pathops import PathVerb
    points, current, first = [], complex(0, 0), None
    for verb, pts in outline(d):
        if verb == PathVerb.MOVE:
            current = complex(*pts[0])
            if first is None:
                first = current
            points.append(current)
        elif verb == PathVerb.LINE:
            end = complex(*pts[0])
            points.extend((1-t)*current + t*end for t in (0.25, 0.5, 0.75, 1))
            current = end
        elif verb == PathVerb.QUAD:
            start, control, end = current, complex(*pts[0]), complex(*pts[1])
            points.extend((1-t)**2*start + 2*t*(1-t)*control + t*t*end
                          for t in (0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875))
            points.append(end)
            current = end
        elif verb == PathVerb.CUBIC:
            start, c1, c2 = current, complex(*pts[0]), complex(*pts[1])
            end = complex(*pts[2])
            points.extend((1-t)**3*start + 3*t*(1-t)**2*c1
                          + 3*t*t*(1-t)*c2 + t**3*end
                          for t in (t/8 for t in range(1, 8)))
            points.append(end)
            current = end
    if first is not None and current != first:
        points.extend((1-t)*current + t*first for t in (0.25, 0.5, 0.75, 1))
    reach = max(min(distance(p, a, v) for a, v in segments) for p in points)
    return math.ceil(reach + 6 * unit)


def animation(c, strokes, source, *, y_down=False, viewbox="0 0 1024 1024", typeface=None,
              exact_brush=False):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg",
                     viewBox=viewbox, attrib={"data-source": source})
    if typeface:
        svg.set("data-typeface", typeface)
    if typeface == "noto-sans-tc":
        svg.append(ET.Comment(" Noto Sans TC Regular, Copyright 2014-2021 Adobe. "
                              "SIL Open Font License 1.1 (NotoSansTC-OFL.txt). "))
    elif typeface == "ukai":
        svg.append(ET.Comment(f" {date.today()}: AR PL UKai CN outlines segmented for animation. "
                              "Arphic Public License (ARPHICPL.TXT). "))
    if source.startswith("GlyphWiki"):
        svg.append(ET.Comment(f" {date.today()}: GlyphWiki skeleton used for stroke animation. "
                              "Copyright 2009 GlyphWiki Project. See GlyphWiki-LICENSE.txt. "))
    elif typeface not in ("noto-sans-tc", "ukai"):
        svg.append(ET.Comment(f" {date.today()}: converted Make Me a Hanzi / AnimCJK graphics "
                              "to timed SVG strokes, including component composition where needed. "
                              "Arphic Public License (ARPHICPL.TXT). "))
    ET.SubElement(svg, "title").text = c
    ET.SubElement(svg, "style").text = STYLE
    x, y, w, h = map(float, viewbox.split())
    unit = max(w, h)/1024
    ET.SubElement(svg, "path", d="M0 0L1024 1024M0 1024L1024 0M512 0V1024M0 512H1024",
                  transform=f"translate({x:g} {y:g}) scale({w/1024} {h/1024})",
                  fill="none", stroke="lightgray", **{"stroke-dasharray": "4 4", "stroke-width": "4"})
    group = ET.SubElement(svg, "g")
    if not y_down:
        group.set("transform", "translate(0 900) scale(1 -1)")
    defs = ET.SubElement(group, "defs")
    # Keep pending outlines behind every completed stroke, even at crossings.
    grey = ET.SubElement(group, "g", fill="#ccc")
    ink = ET.SubElement(group, "g", fill="black")
    brushes = ET.SubElement(group, "g")
    start = 180
    for i, (d, median) in enumerate(strokes, 1):
        length = sum(math.dist(a, b) for a, b in zip(median, median[1:]))
        if not d or not length:
            raise ValueError((c, i))
        duration = round(225 + length * .82 / unit)
        radius = 72 * unit
        if typeface == "ukai":
            measured = brush_radius(d, median, unit)
            # A remote fragment in an inferred cut should not inflate the brush.
            radius = measured if exact_brush or source == "ukai.py" else min(measured, radius)
        offset = math.ceil(length + radius + 8 * unit)
        dash = offset if typeface == "ukai" else offset + math.ceil(90 * unit)
        ET.SubElement(grey, "path", id=f"s{i}", d=d, **{"class": "outline"})
        # Hide the black copy only until the brush finishes. Its resting state
        # is visible even after the browser discards the finished animation.
        ET.SubElement(ink, "use", href=f"#s{i}", **{"class": "completed",
                      "style": f"animation-duration:{start+duration}ms"})
        clip = ET.SubElement(defs, "clipPath", id=f"c{i}")
        ET.SubElement(clip, "use", href=f"#s{i}")
        ET.SubElement(brushes, "polyline", points=" ".join(f"{x},{y}" for x,y in median),
                      **{"class": "brush", "clip-path": f"url(#c{i})", "stroke-width": f"{2*radius:g}",
                         "stroke-dasharray": str(dash),
                         "style": f"--offset:{offset};animation-duration:{duration}ms;animation-delay:{start}ms"})
        start += duration + 150
    ET.indent(svg)
    return svg


def single_character(char, graphics=None, guides=None, ids=None, *, font=None, typeface=None):
    """Animate the exact cuts and writing order selected by strokes.py."""
    from strokes import SOURCES, split

    segmented, medians = split(font, char, graphics or SOURCES, guides, ids,
                               with_medians=True, typeface=typeface)
    pairs = zip((p.get("d") for p in segmented), medians, strict=True)
    svg = animation(char, pairs, segmented.get("data-order-source", segmented.get("data-source")), y_down=True,
                    viewbox=segmented.get("viewBox", "0 0 1024 1024"),
                    typeface=segmented.get("data-typeface"),
                    exact_brush=segmented.get("data-method") in ("reviewed", "perimeter"))
    svg.attrib.update(segmented.attrib)
    return svg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, nargs="?")
    parser.add_argument("-c", "--character", help="Animate one glyph, e.g. 啱 or U+5571")
    parser.add_argument("--typeface", choices=("ukai", "mincho", "noto-sans-tc"))
    parser.add_argument("--font", type=Path, help="SVG font path for -c")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--graphics", type=Path, action="append", help="Template source for -c")
    mode.add_argument("--guides", type=Path, help="Ordered stroke polylines for -c")
    parser.add_argument("--ids", type=Path)
    parser.add_argument("-o", "--output", type=Path,
                        help="SVG file for -c (default stdout), or batch directory (default output/animated)")
    args = parser.parse_args()
    if args.character is not None:
        from strokes import MissingGlyph
        from pathops import PathOpsError

        if args.csv:
            parser.error("Use either --character or a CSV file")
        char = args.character
        try:
            if re.fullmatch(r"U\+[0-9a-fA-F]{4,6}", char):
                char = chr(int(char[2:], 16))
            if len(char) != 1:
                parser.error("--character requires one character or a U+ code point")
            svg = single_character(char, args.graphics, args.guides, args.ids,
                                   font=args.font, typeface=args.typeface)
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                ET.ElementTree(svg).write(args.output, encoding="utf-8")
            else:
                print(ET.tostring(svg, encoding="unicode"))
        except MissingGlyph as exc:
            parser.exit(1, f"{exc}\n")
        except (OSError, ValueError, ET.ParseError, PathOpsError) as exc:
            parser.error(str(exc))
        message = f"{char}: {len(svg.findall('.//polyline'))} strokes, {svg.get('data-source')}"
        if "data-decomposition" in svg.attrib:
            message += f" (guessed from {svg.get('data-decomposition')})"
        print(message, file=sys.stderr)
        return

    if args.graphics or args.guides or args.font or args.typeface:
        parser.error("--graphics, --guides, --font and --typeface require --character")
    args.csv = args.csv or Path.home()/"Downloads/charcount.csv"
    args.output = args.output or Path("output/animated")
    graphics, sources = load()
    compose, parts = components(graphics, args.ids or IDS)
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = []
    for c, freq in frequencies(args.csv).items():
        key = unicodedata.normalize("NFKC", c)
        source = sources.get(key, "components")
        strokes = graphics[key] if key in graphics else compose(key)
        filename = f"{c}-{freq}.svg"
        svg = animation(c, strokes, source)
        ET.ElementTree(svg).write(args.output/filename, encoding="utf-8")
        manifest.append((filename, c, freq, len(strokes), source, parts.get(key, "") if source == "components" else key))
    with (args.output/"manifest.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("filename", "character", "frequency", "strokes", "source", "reference"))
        writer.writerows(manifest)
    shutil.copy(DATA_DIR / "ARPHICPL.TXT", args.output)
    shutil.copy(DATA_DIR / "AnimCJK-COPYING.txt", args.output / "AnimCJK-COPYING.txt")
    print(len(manifest), Counter(r[4] for r in manifest))


if __name__ == "__main__":
    main()
