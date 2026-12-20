"""Check the exported dictionary ZIP against the source database and font."""

import argparse
import csv
import io
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from dictionary import font_chars, inventory
from dictionary_data import add_inputs, prepare
from animate import load
from strokes import outline


def verify(path, args):
    prepare(args, ["db", "font"])
    chars = inventory(args.db)
    with ZipFile(path) as archive:
        def rows(name):
            with archive.open(f"{path.stem}/{name}.csv") as raw:
                return list(csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8")))

        manifest = rows("manifest")
        assert len(manifest) == len(chars)
        assert {r["character"] for r in manifest} == chars.keys()
        assert {r["character"] for r in rows("missing-ukai")} == chars.keys() - font_chars(args.font)
        known = set()
        if any(r["source"] == "GlyphWiki Mincho (inferred)" for r in manifest):
            assert all(r["source"] == "GlyphWiki Mincho (inferred)" for r in manifest)
        else:
            prepare(args, ["hanzi", "hans", "hant", "ja", "ko"])
            known.update(load([args.hanzi, args.hans, args.hant, args.ja])[0])
            with args.ko.open(encoding="utf-8") as stream:
                known.update(row["character"] for row in map(json.loads, stream))
        assert {r["character"] for r in rows("inferred")} == chars.keys() - known
        assert len([n for n in archive.namelist() if n.endswith(".svg")]) == len(chars)
        total = 0
        issues = []
        for row in manifest:
            c = row["character"]
            svg = ET.fromstring(archive.read(f"{path.stem}/{row['filename']}"))
            assert svg.findtext("{*}title") == c
            assert svg.get("data-source") == row["source"]
            _, grey, black, brushes = svg.find("{*}g")
            assert len(grey) == len(black) == len(brushes) == int(row["strokes"]) > 0
            for i, (p, ink, brush) in enumerate(zip(grey, black, brushes), 1):
                assert ink.get("href") == f"#s{i}" and p.get("id") == f"s{i}"
                assert brush.get("clip-path") == f"url(#c{i})"
                shape = outline(p.get("d"))
                x,y,r,t = shape.bounds
                points = [tuple(map(float, q.split(","))) for q in brush.get("points").split()]
                assert shape.area and x >= 0 and r <= 1024 and y >= -124 and t <= 900, (c, i)
                if not any(shape.contains(q) for q in points) and not any(
                    shape.contains(((u+w)/2, (v+z)/2))
                    for (u,v),(w,z) in zip(points, points[1:])
                ):
                    issues.append((c, i))
                total += 1
        print(len(chars), "files,", total, "strokes,", len(issues), "median warnings", issues[:30])
        if issues:
            raise ValueError("Review animation centerlines")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    add_inputs(parser)
    parser.add_argument("archive", type=Path, nargs="?", default=Path("output/dictionary.zip"))
    args = parser.parse_args()
    verify(args.archive, args)
