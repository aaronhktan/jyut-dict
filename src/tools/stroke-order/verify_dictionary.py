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
from strokes import NOTO, outline


def verify(path, args):
    with ZipFile(path) as archive:
        def rows(name):
            with archive.open(f"{path.stem}/{name}.csv") as raw:
                return list(csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8")))

        manifest = rows("manifest")
        noto = f"{path.stem}/missing-noto-sans-tc.csv" in archive.namelist()
        ukai = any(r["source"] == "AR PL UKai CN" for r in manifest)
        if noto:
            args.font = args.font or args.data/NOTO.name
        prepare(args, ["db", "font"])
        chars = inventory(args.db)
        coverage = font_chars(args.font)
        missing = "missing-noto-sans-tc" if noto else "missing-ukai"
        assert {r["character"] for r in rows(missing)} == chars.keys() - coverage
        if noto or ukai:
            chars = {c: table for c, table in chars.items() if c in coverage}
        if noto:
            assert f"{path.stem}/NotoSansTC-OFL.txt" in archive.namelist()
        assert len(manifest) == len(chars)
        assert {r["character"] for r in manifest} == chars.keys()
        known = set()
        if noto:
            assert all(r["source"] == "Noto Sans TC Regular" for r in manifest)
        elif ukai:
            assert all(r["source"] == "AR PL UKai CN" for r in manifest)
            known.update(r["character"] for r in manifest if r["order_source"] == "ukai.py")
        elif any(r["source"] == "GlyphWiki Mincho (inferred)" for r in manifest):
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
            if ukai or noto:
                assert svg.get("data-typeface") == ("ukai" if ukai else "noto-sans-tc")
                assert svg.get("data-order-source") == row["order_source"]
            _, grey, black, brushes = svg.find("{*}g")
            assert len(grey) == len(black) == len(brushes) == int(row["strokes"]) > 0
            for i, (p, ink, brush) in enumerate(zip(grey, black, brushes), 1):
                assert ink.get("href") == f"#s{i}" and p.get("id") == f"s{i}"
                assert brush.get("clip-path") == f"url(#c{i})"
                shape = outline(p.get("d"))
                x,y,r,t = shape.bounds
                points = [tuple(map(float, q.split(","))) for q in brush.get("points").split()]
                if noto or ukai:
                    _, _, width, height = map(float, svg.get("viewBox").split())
                    assert shape.area and x >= 0 and r <= width and y >= 0 and t <= height, (c, i)
                else:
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
    parser.add_argument("archive", type=Path, nargs="?", default=Path("output/dictionary-ukai.zip"))
    args = parser.parse_args()
    verify(args.archive, args)
