"""Export all distinct Han characters in the dictionary, with provenance logs."""

import argparse
import csv
import json
import math
import shutil
import sqlite3
import subprocess
import unicodedata
from collections import Counter
from contextlib import closing
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from defusedxml.ElementTree import iterparse

from animate import IDS, REPOS, animation, components, fit, frequencies, load
from strokes import UKAI, outline


def inventory(db):
    # Numeric ranges include Extension J even on Python builds using older UCDs.
    ranges = [(0x2E80, 0x2FDF), (0x31C0, 0x31EF), (0x3400, 0x4DBF),
              (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x20000, 0x2A6DF),
              (0x2A700, 0x2EE5F), (0x2F800, 0x2FA1F), (0x30000, 0x3347F)]
    fields = {"entries": "traditional,simplified", "examples": "traditional,simplified",
              "definitions": "definition", "example_translations": "translation"}
    origin = {}
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        for table, columns in fields.items():
            found = set()
            for row in conn.execute(f"SELECT {columns} FROM {table}"):
                for text in row:
                    found.update(text or "")
            for c in found:
                if c == "〇" or any(lo <= ord(c) <= hi for lo, hi in ranges):
                    origin.setdefault(c, table)
    return origin


def font_chars(path):
    chars = set()
    for _, node in iterparse(path):
        if node.tag.split("}")[-1] == "glyph" and node.get("d", "").strip():
            chars.add(node.get("unicode"))
        node.clear()
    return chars


def stroke_data(cache):
    with ZipFile(cache/"Unihan.zip") as archive:
        counts = {chr(int(key[2:], 16)): int(value.split()[0])
                  for line in archive.read("Unihan_IRGSources.txt").decode().splitlines()
                  if "\tkTotalStrokes\t" in line for key, _, value in [line.split("\t")]}
    with (cache/"order.tsv").open(encoding="utf-8") as stream:
        orders = {r[1]: r[4] for r in csv.reader(stream, delimiter="\t") if len(r) >= 5}
    return counts, orders


def prepare_kage(directory, chars):
    # Follow nested component references, including pinned historical versions.
    # Scan the dumps in passes rather than loading a GB of unrelated records.
    candidates = {c: [f"u{ord(c):x}{suffix}" for suffix in ("-g", "-h", "-t", "")]
                  for c in chars}
    wanted = {name for names in candidates.values() for name in names}
    records = {}
    while wanted:
        keys = {name.replace("@", "\\@").encode() for name in wanted}
        for versioned, filename in [(False, "dump_newest_only.txt"), (True, "dump_all_versions.txt")]:
            if not any(("@" in k) == versioned for k in wanted):
                continue
            with (directory/filename).open("rb") as stream:
                for line in stream:
                    name, _, rest = line.partition(b"|")
                    name = name.strip()
                    if name in keys:
                        records[name.decode().replace("\\@", "@")] = rest.partition(b"|")[2].strip().decode()
        wanted = {part.split(":")[7] for key in wanted for part in records.get(key, "").split("$")
                  if part.startswith("99:")} - records.keys()
    requests = {c: [key for key in keys if key in records] for c, keys in candidates.items()}
    (directory/"parts.json").write_text(json.dumps(records))
    (directory/"requests.json").write_text(json.dumps(requests))


def kage_shapes(directory, chars):
    if not chars:
        return
    prepare_kage(directory, chars)
    with subprocess.Popen(["node", Path(__file__).with_name("kage.cjs"), directory],
                          stdout=subprocess.PIPE, encoding="utf-8") as process:
        for line in process.stdout:
            yield json.loads(line)
        if process.wait():
            raise RuntimeError("KAGE rendering failed")


def join_fragments(shapes, count):
    # KAGE often draws the horizontal and vertical legs of a turn separately.
    # Join adjacent, touching ends, prioritising the explicit corner markers.
    joins = []
    for i, (a, b) in enumerate(zip(shapes, shapes[1:])):
        _, p, _, end = a
        _, q, start, _ = b
        gap = math.dist(p[-1], q[0])
        right = p[-1][0] > p[0][0] + 3
        down = q[-1][1] > q[0][1] + 3
        if gap <= 7:
            priority = 0 if end == 2 and start == 22 else 1 if right and down else 2
            joins.append((priority, gap, i))
    needed = max(0, len(shapes)-count) if count else sum(p == 0 for p, _, _ in joins)
    merge = {i for _, _, i in sorted(joins)[:needed]}
    result = []
    for i, (polygons, points, _, _) in enumerate(shapes):
        if i-1 in merge:
            result[-1][0].extend(polygons)
            result[-1][1].extend(points)
        else:
            result.append((polygons, points))
    return result


def kind(points):
    dx = points[-1][0] - points[0][0]
    dy = points[-1][1] - points[0][1]
    if len(points) > 2 and any(abs((x-points[0][0])*dy-(y-points[0][1])*dx)
                               > .21*(dx*dx+dy*dy) for x,y in points[1:-1]):
        return "5"
    if dx > 0 and dy < dx*.25:
        return "1"
    if abs(dx) < dy*.16:
        return "2"
    return "3" if dx < 0 else "4"


def render_skeleton(variants, count, order):
    best = None
    for key, raw in variants.items():
        if not raw or any(len(s[1]) < 2 for s in raw):
            continue
        groups = join_fragments(raw, count)
        kinds = "".join(kind(m) for _, m in groups)
        score = (abs(len(groups)-(count or len(groups))), sum(a != b for a,b in zip(order, kinds)))
        if best is None or score < best[0]:
            best = score, key, groups, kinds
    if not best:
        raise ValueError("No usable skeleton")
    _, key, groups, kinds = best
    # Respect published stroke categories when they match exactly as a multiset.
    # Otherwise retain component order rather than forcing a different variant.
    if order and Counter(kinds) == Counter(order):
        available = list(zip(kinds, groups))
        groups = [available.pop(next(i for i,(k,_) in enumerate(available) if k == digit))[1]
                  for digit in order]
    extent = max(abs(v-100) for shapes,_ in groups for shape in shapes for pt in shape for v in pt)
    scale = min(4.9, 505/extent)

    def point(x,y):
        return round(512+(x-100)*scale), round(388-(y-100)*scale)

    strokes = []
    for shapes, median in groups:
        path = ""
        for shape in shapes:
            pts = [point(*p) for p in shape]
            # Give overlapping pieces the same winding.
            if sum(x*v-y*u for (x,y),(u,v) in zip(pts, pts[1:]+pts[:1])) < 0:
                pts.reverse()
            path += "M" + " ".join(f"{x},{y}" for x,y in pts) + "Z"
        strokes.append((path, [point(*p) for p in median]))
    return strokes, key


def export(args):
    chars = inventory(args.db)
    font = font_chars(args.font)
    freq = frequencies(args.csv)
    counts, orders = stroke_data(args.cache)
    graphics, sources = load()
    ko = REPOS/"animCJK/graphicsKo.txt"
    for row in map(json.loads, ko.read_text(encoding="utf-8").splitlines()):
        c = row["character"]
        if c in chars and c not in graphics:
            graphics[c] = list(zip(row["strokes"], row["medians"], strict=True))
            sources[c] = "animCJK/graphicsKo.txt"
    compose, parts = components(graphics, args.ids)
    with (args.cache/"IDS.TXT").open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.startswith("U+"):
                _, char, desc, *_ = line.strip().split("\t")
                parts.setdefault(char, desc.split("$")[0].lstrip("^"))
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    rows = {}
    fallback = []

    def save(c, strokes, source, reference):
        name = f"{c}-{freq.get(c, 0)}.svg"
        code = f"U+{ord(c):04X}"
        if unicodedata.normalize("NFD", c) != c:
            name = f"compatibility/{code}/{name}"
        path = out/name
        path.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(animation(c, strokes, source)).write(path, encoding="utf-8")
        rows[c] = (c, code, name, chars[c], len(strokes), counts.get(c, ""), source, reference,
                   c in font, c not in graphics)

    for c in sorted(chars):
        key = unicodedata.normalize("NFKC", c)
        if c in graphics or key in graphics:
            ref = c if c in graphics else key
            strokes = graphics[ref]
            if ref in "粂鑁":  # AnimCJK outlines extend beyond the viewBox.
                strokes = fit(strokes, 29, 29, 995, 995)
            save(c, strokes, sources[ref], ref)
            continue
        try:
            strokes = compose(key)
        except (KeyError, ValueError, StopIteration, RecursionError):
            strokes = None
        # Reject a single bar or dot stretched to fill an entire component box.
        if (strokes and (len(strokes) == counts.get(c, len(strokes)) or c in freq)
                and all(outline(d).area < 110000 for d,_ in strokes)):
            save(c, strokes, "components", parts.get(key, key))
        else:
            fallback.append(c)
    print(f"{len(rows)} ready, {len(fallback)} need skeletons", flush=True)
    for c, variants in kage_shapes(args.cache/"kage", fallback):
        strokes, key = render_skeleton(variants, counts.get(c), orders.get(c, ""))
        save(c, strokes, "GlyphWiki (inferred)", key)
    if rows.keys() != chars.keys():
        raise RuntimeError(f"Missing results: {chars.keys()-rows.keys()}")
    header = ("character", "unicode", "filename", "first_table", "strokes", "unihan_strokes",
              "source", "reference", "in_ukai", "inferred")
    files = []
    for name, subset in [("manifest", chars.keys()), ("missing-ukai", chars.keys()-font),
                         ("inferred", chars.keys()-graphics.keys()),
                         ("count-review", {c for c,r in rows.items() if r[5] and r[4] != r[5]})]:
        files.append(name+".csv")
        with (out/files[-1]).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows[c] for c in sorted(subset))
        print(name, len(subset))
    for src, name in [(REPOS/"makemeahanzi/APL/english/ARPHICPL.TXT", "ARPHICPL.TXT"),
                      (REPOS/"animCJK/licenses/COPYING.txt", "AnimCJK-COPYING.txt"),
                      (args.cache/"kage/LICENSE.txt", "GlyphWiki-LICENSE.txt"),
                      (REPOS/"unihan-database/LICENSE", "Unicode-LICENSE.txt"),
                      (args.cache/"order-LICENSE.txt", "order-LICENSE.txt")]:
        shutil.copy(src, out/name)
        files.append(name)
    with ZipFile(out.with_suffix(".zip"), "w", ZIP_DEFLATED) as archive:
        for name in files + [r[2] for r in rows.values()]:
            archive.write(out/name, f"{out.name}/{name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("../desktop/resources/db/dict.db"))
    parser.add_argument("--font", type=Path, default=UKAI)
    parser.add_argument("--ids", type=Path, default=IDS)
    parser.add_argument("--csv", type=Path, default=Path.home()/"Downloads/charcount.csv")
    parser.add_argument("--cache", type=Path, default=Path("output"))
    parser.add_argument("-o", "--output", type=Path, default=Path("output/dictionary"))
    export(parser.parse_args())
