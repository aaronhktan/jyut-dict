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
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from defusedxml.ElementTree import iterparse

from animate import animation, components, fit, frequencies, load
from dictionary_data import add_inputs, prepare
from mincho import match_reference
from strokes import outline


# Render requested GlyphWiki skeletons into centerlines and polygons.
# KAGE installs under --engine; this helper is code, not downloaded data.
KAGE_RENDERER = r"""
const fs = require("node:fs");
const path = require("node:path");
const dir = path.resolve(process.argv[2]);
const { Kage, Polygons } = require(path.resolve(process.argv[3]));
const kage = new Kage();
for (const [key, value] of Object.entries(JSON.parse(fs.readFileSync(path.join(dir, "parts.json"))))) {
  kage.kBuhin.push(key, value);
}
function median(s) {
  const a = [s.x1,s.y1], b = [s.x2,s.y2], c = [s.x3,s.y3], d = [s.x4,s.y4];
  function curve(...pts) {
    return Array.from({length: 9}, (_, i) => {
      const t = i / 8;
      let p = pts;
      while (p.length > 1) {
        p = p.slice(1).map((q, j) => q.map((v, k) => v*t + p[j][k]*(1-t)));
      }
      return p[0];
    });
  }
  switch (s.a1_100) {
    case 1: return [a,b];
    case 2: return curve(a,b,c);
    case 3: case 4: return [a,b,c];
    case 6: return curve(a,b,c,d);
    case 7: return [a,...curve(b,c,d)];
    case 12: return [...curve(a,b,c),d];
    default: return [];
  }
}
function render(key) {
  const data = kage.kBuhin.search(key);
  const strokes = kage.getEachStrokes(data);
  const polygons = new Polygons();
  const groups = [];
  for (const [i, draw] of kage.kFont.getDrawers(strokes).entries()) {
    const s = strokes[i];
    const pos = polygons.array.length;
    if (s.a1_100 === 0 && !s.a2_opt) {
      const {x1, y1, x2, y2} = s;
      for (const group of groups) {
        const inside = group[0].some(p => p.array.every(pt =>
          x1 <= pt.x && pt.x <= x2 && y1 <= pt.y && pt.y <= y2));
        if (!inside) continue;
        group[1] = group[1].map(([x,y]) => {
          if (s.a2_100 === 98) return [x1+x2-x,y];
          if (s.a2_100 === 97) return [x,y1+y2-y];
          if (s.a2_100 === 99 && !s.a3_opt) {
            if (s.a3_100 === 1) return [x1+y2-y,y1+x-x1];
            if (s.a3_100 === 2) return [x1+x2-x,y1+y2-y];
            if (s.a3_100 === 3) return [x1+y-y1,y2+x1-x];
          }
          return [x,y];
        });
      }
    }
    draw(polygons);
    if (polygons.array.length > pos) {
      groups.push([polygons.array.slice(pos), median(s), s.a2_100, s.a3_100]);
    }
  }
  return groups.map(([shapes, points, start, end]) => [
    shapes.map(p => p.array.map(({x,y}) => [x,y])), points, start, end
  ]);
}
for (const [c, keys] of Object.entries(JSON.parse(fs.readFileSync(path.join(dir, "requests.json"))))) {
  const results = {};
  for (const key of keys) {
    const strokes = render(key);
    if (strokes.length) results[key] = strokes;
  }
  console.log(JSON.stringify([c, results]));
}
"""


def inventory(db):
    # Numeric ranges include Extension J even on Python builds using older UCDs.
    ranges = [(0x2E80, 0x2FDF), (0x31C0, 0x31EF), (0x3400, 0x4DBF),
              (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x20000, 0x2A6DF),
              (0x2A700, 0x2EE5F), (0x2F800, 0x2FA1F), (0x30000, 0x3347F)]
    origin = {}
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        # The portable release predates the examples table rename.
        modern = conn.execute("SELECT 1 FROM sqlite_master WHERE name='examples'").fetchone()
        examples = "examples" if modern else "chinese_sentences"
        translations = (("example_translations", "translation") if modern
                        else ("nonchinese_sentences", "sentence"))
        fields = [("entries", "traditional,simplified"), (examples, "traditional,simplified"),
                  ("definitions", "definition"), translations]
        for table, columns in fields:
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


def stroke_data(unihan, order):
    with ZipFile(unihan) as archive:
        counts = {chr(int(key[2:], 16)): int(value.split()[0])
                  for line in archive.read("Unihan_IRGSources.txt").decode().splitlines()
                  if "\tkTotalStrokes\t" in line for key, _, value in [line.split("\t")]}
    with order.open(encoding="utf-8") as stream:
        orders = {r[1]: r[4] for r in csv.reader(stream, delimiter="\t") if len(r) >= 5}
    return counts, orders


def prepare_kage(directory, chars, dump, versions):
    # Follow nested component references, including pinned historical versions.
    # Scan the dumps in passes rather than loading a GB of unrelated records.
    candidates = {c: [f"u{ord(c):x}{suffix}" for suffix in ("-g", "-h", "-t", "")]
                  for c in chars}
    wanted = {name for names in candidates.values() for name in names}
    records = {}
    while wanted:
        keys = {name.replace("@", "\\@").encode() for name in wanted}
        for versioned, filename in [(False, dump), (True, versions)]:
            if not any(("@" in k) == versioned for k in wanted):
                continue
            with filename.open("rb") as stream:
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


def kage_shapes(args, chars):
    if not chars:
        return
    with TemporaryDirectory(dir=args.output) as directory:
        workspace = Path(directory)
        prepare_kage(workspace, chars, args.dump, args.versions)
        renderer = workspace/"render.cjs"
        renderer.write_text(KAGE_RENDERER, encoding="ascii")
        command = ["node", renderer, directory, args.engine]
        with subprocess.Popen(command, stdout=subprocess.PIPE, encoding="utf-8") as process:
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
    return render_groups(groups), key


def render_groups(groups):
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
    return strokes


def reference_data(args, chars):
    graphics, sources = load([args.hanzi, args.hans, args.hant, args.ja])
    ko = args.ko
    for row in map(json.loads, ko.read_text(encoding="utf-8").splitlines()):
        c = row["character"]
        if c in chars and c not in graphics:
            graphics[c] = list(zip(row["strokes"], row["medians"], strict=True))
            sources[c] = f"{ko.parent.name}/{ko.name}"
    compose, parts = components(graphics, args.ids, args.hant)
    with args.babelstone_ids.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.startswith("U+"):
                _, char, desc, *_ = line.strip().split("\t")
                parts.setdefault(char, desc.split("$")[0].lstrip("^"))

    def lookup(c, count, frequent):
        key = unicodedata.normalize("NFKC", c)
        if c in graphics or key in graphics:
            ref = c if c in graphics else key
            strokes = graphics[ref]
            if ref in "粂鑁":  # AnimCJK outlines extend beyond the viewBox.
                strokes = fit(strokes, 29, 29, 995, 995)
            return strokes, sources[ref], ref
        try:
            strokes = compose(key)
        except (KeyError, ValueError, StopIteration, RecursionError):
            return None
        # Reject a single bar or dot stretched to fill an entire component box.
        if (strokes and (count is None or len(strokes) == count or frequent)
                and all(outline(d).area < 110000 for d,_ in strokes)):
            return strokes, "components", parts.get(key, key)

    return graphics, lookup


def export(args):
    chars = inventory(args.db)
    font = font_chars(args.font)
    freq = frequencies(args.csv)
    counts, orders = stroke_data(args.unihan, args.order)
    mincho = args.typeface == "mincho"
    if not mincho:
        missing = [c for c in chars if c not in font]
        if missing:
            print(f"Ukai font missing {len(missing)} characters, skipping them", flush=True)
            # Log first few missing characters for reference
            sample = ", ".join(missing[:20])
            print(f"  Examples: {sample}{'...' if len(missing) > 20 else ''}", flush=True)
        chars = {c: origin for c, origin in chars.items() if c in font}
    graphics, lookup = reference_data(args, chars)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    rows = {}
    fallback = []

    def save(c, strokes, source, reference, order_source=""):
        name = f"{c}-{freq.get(c, 0)}.svg"
        code = f"U+{ord(c):04X}"
        if unicodedata.normalize("NFD", c) != c:
            name = f"compatibility/{code}/{name}"
        path = out/name
        path.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(animation(c, strokes, source)).write(path, encoding="utf-8")
        rows[c] = (c, code, name, chars[c], len(strokes), counts.get(c, ""), source, reference,
                   c in font, mincho or c not in graphics)
        if mincho:
            rows[c] += (order_source,)

    for c in sorted(chars):
        reference = None if mincho else lookup(c, counts.get(c), c in freq)
        if reference:
            save(c, *reference)
        else:
            fallback.append(c)
    print(f"{len(rows)} ready, {len(fallback)} need skeletons", flush=True)
    for c, variants in kage_shapes(args, fallback):
        reference = lookup(c, counts.get(c), c in freq) if mincho else None
        match = match_reference(variants, reference[0]) if reference else None
        if match:
            key, groups = match
            save(c, render_groups(groups), "GlyphWiki Mincho (inferred)", key, reference[1])
            continue
        strokes, key = render_skeleton(variants, counts.get(c), orders.get(c, ""))
        save(c, strokes, "GlyphWiki Mincho (inferred)" if mincho else "GlyphWiki (inferred)",
             key, "skeleton")
    if rows.keys() != chars.keys():
        raise RuntimeError(f"Missing results: {chars.keys()-rows.keys()}")
    header = ("character", "unicode", "filename", "first_table", "strokes", "unihan_strokes",
              "source", "reference", "in_ukai", "inferred")
    if mincho:
        header += ("order_source",)
    files = []
    for name, subset in [("manifest", chars.keys()), ("missing-ukai", chars.keys()-font),
                         ("inferred", chars.keys() if mincho else chars.keys()-graphics.keys()),
                         ("count-review", {c for c,r in rows.items() if r[5] and r[4] != r[5]})]:
        files.append(name+".csv")
        with (out/files[-1]).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows[c] for c in sorted(subset))
        print(name, len(subset))
    for src, name in [(args.arphic_license, "ARPHICPL.TXT"),
                      (args.anim_license, "AnimCJK-COPYING.txt"),
                      (args.glyphwiki_license, "GlyphWiki-LICENSE.txt"),
                      (args.unicode_license, "Unicode-LICENSE.txt"),
                      (args.order_license, "order-LICENSE.txt")]:
        shutil.copy(src, out/name)
        files.append(name)
    with ZipFile(out.with_name(out.name + ".zip"), "w", ZIP_DEFLATED) as archive:
        for name in files + [r[2] for r in rows.values()]:
            archive.write(out/name, f"{out.name}/{name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    add_inputs(parser)
    parser.add_argument("--download-only", action="store_true", help="Prepare inputs and exit")
    parser.add_argument("--typeface", choices=("ukai", "mincho"), default="ukai",
                        help="Use the existing mixed sources (ukai) or GlyphWiki Mincho throughout")
    parser.add_argument("-o", "--output", type=Path,
                        help="Export directory (default: output/dictionary-ukai or output/dictionary-mincho)")
    args = parser.parse_args()
    if args.output is None:
        args.output = Path("output/dictionary-mincho" if args.typeface == "mincho" else "output/dictionary-ukai")
    try:
        prepare(args)
    except (OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    if not args.download_only:
        export(args)
