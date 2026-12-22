"""Apply saved reviews to SVGs and to LightGBM training data.

Reads ml/reviewed/TYPEFACE/VARIANT/*.json (written by review/server.py),
rebuilds animations from the corrected cutting and order, and emits a
graphics.txt-compatible file whose strokes and medians can be fed back into
training with ml.py --reviewed PATH.

    python3 review/apply.py --typeface noto-sans-tc
    python3 review/apply.py --typeface ukai --variant all-gnn --replace
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ML = Path(__file__).resolve().parent.parent
# Run from any directory, with either the project venv or a plain Python.
environment = ML/".venv"
python = environment/("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
if python.is_file() and Path(sys.prefix).resolve() != environment.resolve():
    settings = dict(os.environ)
    if sys.platform == "darwin":
        settings["DYLD_LIBRARY_PATH"] = str(environment/"lib")
    os.execve(python, [str(python), "-B", *sys.argv], settings)
sys.path.insert(0, str(ML))

import ml
import inputs


def saved_strokes(svg):
    root = ml.parse(svg).getroot()
    paths = [p.get("d") for p in root.findall(".//{*}path[@class='outline']")]
    pens = [[list(map(float, point.split(","))) for point in line.get("points").split()]
            for line in root.findall(".//{*}polyline")]
    return root.get("viewBox"), [{"id": f"s{i+1}", "d": d, "pen": pen}
                                for i, (d, pen) in enumerate(zip(paths, pens))]


def fitted(path, pen):
    _, scale, dx, dy, _ = ml.st.raster_frame(path)
    if pen and len(pen) >= 2:
        median = ml.st.fit_median(ml.np.asarray(pen, float), path, scale, dx, dy)
    else:
        x, y, right, bottom = path.bounds
        median = ml.np.array([[x + (right-x)*.2, y + (bottom-y)*.2],
                              [x + (right-x)*.8, y + (bottom-y)*.8]])
    return ml.st.ensure_median(median, path, scale, dx, dy)


def polygon(points):
    return ml.outline("M"+" L".join(f"{x} {y}" for x, y in points)+" Z")


def stroke_geometry(stroke, glyph):
    """Resolve stored parts. Drawn regions are intersected with the glyph."""
    parts = stroke.get("parts") or [{"kind": "path", "d": stroke["d"]}]
    path, regions = None, []
    for part in parts:
        if part.get("kind") == "region":
            region = ml.pathops.simplify(polygon(part["points"]))
            piece = ml.pathops.op(glyph, region, ml.pathops.PathOp.INTERSECTION)
            regions.append(region)
        else:
            piece = ml.pathops.simplify(ml.outline(part["d"]))
        path = piece if path is None else ml.pathops.op(
            path, piece, ml.pathops.PathOp.UNION)
    return path, regions


def apply_review(review, face, viewbox, strokes, ascent, destination):
    cut = review.get("cut") or {}
    final = cut.get("strokes") or strokes
    by_id = {s["id"]: s for s in final}
    sequence = (review.get("order") or {}).get("sequence") or []
    reverse = set((review.get("order") or {}).get("reverse") or [])
    ordered = [by_id[i] for i in sequence if i in by_id]
    ordered += [s for s in final if s not in ordered]
    glyph = ml.st.union([ml.outline(s["d"]) for s in strokes])
    built = [(*stroke_geometry(stroke, glyph), stroke) for stroke in ordered]
    # A drawn region belongs to its stroke; overlapping ink is removed from
    # the others so the corrected strokes never duplicate the same outline.
    regions = [(i, region) for i, (_, found, _) in enumerate(built) for region in found]
    # Overlapping drawn regions must not subtract each other: that would
    # leave a hole belonging to neither stroke. Later regions win the overlap.
    rank = {id(stroke): n for n, stroke in enumerate(final)}
    drawn = {i for i, (_, found, _) in enumerate(built) if found}
    pairs, medians, failures = [], [], 0
    for i, (path, _, stroke) in enumerate(built):
        for owner, region in regions:
            if owner == i:
                continue
            if i in drawn and rank[id(stroke)] > rank[id(built[owner][2])]:
                continue
            path = ml.pathops.op(path, region, ml.pathops.PathOp.DIFFERENCE)
        # Partial overlaps are trimmed in place, keeping the rest of the ink.
        for clip in stroke.get("clips") or []:
            path = ml.pathops.op(path, ml.pathops.simplify(polygon(clip)),
                                 ml.pathops.PathOp.DIFFERENCE)
        if not path.area:
            failures += 1
            continue
        pen = stroke.get("pen")
        if stroke.get("id") in reverse and pen:
            pen = list(reversed(pen))
        try:
            median = fitted(path, pen)
            pairs.append((ml.st.commands(path), ml.np.round(median, 3).tolist()))
            medians.append([[x, ascent-y] for x, y in ml.np.round(median, 3).tolist()])
        except (ValueError, ml.pathops.PathOpsError):
            failures += 1
    if not pairs:
        return None, None, len(ordered)
    svg = ml.st.animation(review["character"], pairs, face, viewbox=viewbox)
    svg.set("data-method", "human-review")
    svg.set("data-order-source", "reviewed" if sequence else "generated")
    svg.set("data-review", "true")
    destination.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(svg).write(destination, encoding="utf-8")
    return pairs, medians, failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs.arguments(parser)
    parser.add_argument("--variant", default="all", help="export/review folder")
    parser.add_argument("--output", type=Path, help="applied SVG directory")
    parser.add_argument("--replace", action="store_true",
                        help="overwrite the generated output SVGs in place")
    parser.add_argument("--training", type=Path,
                        default=ML/"reviewed/training/graphics-reviewed.txt")
    parser.add_argument("--limit", type=int, help="apply at most this many reviews")
    parser.add_argument("--include-flagged", action="store_true",
                        help="also apply reviews marked incomplete or wrong")
    args = parser.parse_args()
    face, font = inputs.select(args)
    ascent = None
    for _, node in ET.iterparse(font):
        if node.tag.split("}")[-1] == "font-face":
            ascent = float(node.get("ascent", node.get("units-per-em", "1000")))
            break
    if ascent is None:
        raise SystemExit(f"Could not read the ascent of {font}")
    folder = ML/"reviewed"/face.slug/args.variant
    reviews = sorted(folder.glob("U+*.json")) if folder.is_dir() else []
    if args.limit:
        reviews = reviews[:args.limit]
    if not reviews:
        raise SystemExit(f"No reviews in {folder}")
    source = ML/"output"/face.slug/args.variant
    output = (args.output or (ML/"reviewed/applied"/face.slug/args.variant)).resolve()
    args.training = args.training.resolve()
    training = []
    manifest = []
    skipped = 0
    for path in reviews:
        review = json.loads(path.read_text(encoding="utf8"))
        if review.get("flagged") and not args.include_flagged:
            skipped += 1
            continue
        code = review["unicode"]
        svg = source/"svg"/(code+".svg")
        if not svg.is_file():
            print("Skipping", code, "missing", svg)
            continue
        viewbox, strokes = saved_strokes(svg)
        destination = (source/"svg" if args.replace else output)/(code+".svg")
        pairs, medians, failures = apply_review(review, face, viewbox, strokes, ascent, destination)
        if not pairs:
            print("Skipping", code, "no usable strokes")
            continue
        if len(medians) == len(pairs) == len((review.get("cut") or {}).get("strokes") or strokes):
            training.append({"character": review["character"], "strokes": [d for d, _ in pairs],
                             "medians": medians})
        manifest.append({"character": review["character"], "unicode": code,
                         "svg": str(destination.relative_to(ML)) if destination.is_relative_to(ML)
                         else str(destination), "strokes": len(pairs),
                         "median_failures": failures,
                         "cut": bool(review.get("cut")),
                         "order": bool((review.get("order") or {}).get("traces")),
                         "flagged": bool(review.get("flagged"))})
    args.training.parent.mkdir(parents=True, exist_ok=True)
    with args.training.open("w", encoding="utf8") as stream:
        for row in training:
            stream.write(json.dumps(row, ensure_ascii=False)+"\n")
    with (args.training.parent/"manifest.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["character", "unicode", "svg", "strokes",
                                                   "median_failures", "cut", "order", "flagged"])
        writer.writeheader()
        writer.writerows(manifest)
    print(f"Applied {len(manifest)} reviews to {output if not args.replace else source/'svg'}")
    print(f"Training examples: {len(training)} -> {args.training}")
    if skipped:
        print(f"Skipped {skipped} flagged review(s); use --include-flagged to apply them.")


if __name__ == "__main__":
    main()
