"""Apply saved reviews to SVGs and to LightGBM training data.

Reads ml/reviewed/TYPEFACE/VARIANT/*.json (written by review/server.py),
rebuilds animations from the corrected cutting and order, and emits a
graphics.txt-compatible file whose strokes and medians can be fed back into
training with ml.py --reviewed PATH.

    python3 review/apply.py --typeface noto-sans-tc
    python3 review/apply.py --typeface ukai --replace
"""
import argparse
import csv
import hashlib
import json
import math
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
from review import cuts


def saved_strokes(svg):
    root = ml.parse(svg).getroot()
    paths = [p.get("d") for p in root.findall(".//{*}path[@class='outline']")]
    pens = [[list(map(float, point.split(","))) for point in line.get("points").split()]
            for line in root.findall(".//{*}polyline")]
    return root.get("viewBox"), [{"id": f"s{i+1}", "d": d, "pen": pen}
                                for i, (d, pen) in enumerate(zip(paths, pens))]


def fitted(path, pen):
    _, scale, dx, dy, _ = ml.st.raster_frame(path)
    x, y, right, bottom = path.bounds
    prior = (ml.np.asarray(pen, float) if pen and len(pen) >= 2 else
             ml.np.array([[x + (right-x)*.2, y + (bottom-y)*.2],
                          [x + (right-x)*.8, y + (bottom-y)*.8]]))
    components = ml.st.split_path_components(path)
    if len(components) > 1:
        # A crossing can divide one stroke into disconnected pieces. Visit
        # each in guide order instead of widening one brush across the gap.
        def position(piece):
            x, y, r, b = piece.bounds
            centre = ml.np.array([(x+r)/2, (y+b)/2])
            return (centre-prior[0]) @ (prior[-1]-prior[0])

        significant = [p for p in components if p.area >= .005 * path.area]
        if significant:
            return [point for p in sorted(significant, key=position)
                    for point in fitted(p, prior.tolist())]
    # Follow the ink itself: a lasso cut can leave a wide, irregular outline
    # whose box diagonal is a poor pen and animates badly.
    mask = ml.st.raster(path.transform(scale, 0, 0, scale, dx, dy)) > 0
    depth = ml.cv2.distanceTransform(mask.astype(ml.np.uint8), ml.cv2.DIST_L2, 5)
    skeleton = ml.st.skeleton_median(prior, mask, depth, path, scale, dx, dy)
    median = ml.st.fit_median(ml.np.asarray(skeleton if skeleton is not None else prior, float),
                              path, scale, dx, dy)
    median = ml.st.ensure_median(median, path, scale, dx, dy)
    # A short skeleton (particularly on a broad cap) can need a huge brush.
    # Compare the fitted guide too, without extending vertices outside ink.
    guide = ml.st.fit_median(prior, path, scale, dx, dy)
    guide = ml.st.ensure_median(guide, path, scale, dx, dy)

    def cost(points):
        length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
        if length < .01:
            return math.inf
        return ml.st.brush_radius(path, points, 1) + .08 * length

    return ml.np.round(min((median, guide), key=cost), 3).tolist()


def reversed_pen(pen, guide):
    a, b = pen[0], pen[-1]
    return (math.dist(a, guide[-1]) + math.dist(b, guide[0]) <
            math.dist(a, guide[0]) + math.dist(b, guide[-1]))


def stroke_pair(stroke, path, pieces):
    pen = stroke.get("pen")
    d = ml.st.commands(path)
    if (len(pieces) == 1 and pen and len(pen) >= 2 and "-" not in stroke["id"]
            and stroke.get("d") == pieces[0][1].get("d")):
        # SVG parsing may expand a Z into an explicit closing line.
        if d == ml.st.commands(ml.outline(stroke["d"])):
            return stroke["d"], pen
    if len(pieces) == 1:
        return d, fitted(path, pen)
    # A skeleton search only visits one connected component. Follow the
    # ordered pieces of a merge, with the nearest end at each join.
    result = []
    for piece, part in pieces:
        guide = part.get("pen") or pen
        segment = fitted(piece, guide)
        if result and math.dist(result[-1], segment[-1]) < math.dist(result[-1], segment[0]):
            segment.reverse()
        if not result and len(pieces) > 1:
            # An old pen can still point into a branch that was moved away.
            # End the first part near the next one.
            x, y, r, b = pieces[1][0].bounds
            centre = ((x+r)/2, (y+b)/2)
            if math.dist(segment[0], centre) < math.dist(segment[-1], centre):
                segment.reverse()
        result.extend(segment)
    return d, result


def resolved_order(final, order, paths):
    """Rebuild the order from traces, mapping repeated traces to split pieces."""
    sequence = order.get("sequence") or []
    traces = order.get("traces") or []
    if not traces:
        return sequence, {}
    index = {s["id"]: i for i, s in enumerate(final)}
    assigned = [t.get("stroke") for t in traces]
    reserved = set(assigned)
    remapped = {}
    for name in dict.fromkeys(assigned):
        if name not in index or assigned.count(name) < 2:
            continue
        slots = [i for i, item in enumerate(assigned) if item == name]
        choices = [name] + [s for s in index if s.startswith(name+"-") and s not in reserved]
        if len(choices) == 1:
            continue
        # Older browsers matched the unmasked parent even when the first
        # trace was the new piece. Reserve any explicitly traced siblings.
        for i in slots:
            if not choices:
                break
            points = traces[i].get("points") or []
            chosen = max(choices, key=lambda s: sum(paths[s].contains(tuple(p)) for p in points))
            choices.remove(chosen)
            assigned[i] = chosen
            reserved.add(chosen)
            if len(points) >= 2:
                remapped[chosen] = points
    traced = list(dict.fromkeys(s for s in assigned if s in index))
    sequence = traced[:]
    for stroke in final:
        if stroke["id"] in traced:
            continue
        at = index[stroke["id"]]
        position = 0
        for k, other in enumerate(sequence):
            if index.get(other, 0) < at:
                position = k+1
        sequence.insert(position, stroke["id"])
    return sequence, remapped


def write_svg(svg, destination, digest):
    if digest:
        svg.set("data-review-sha256", digest)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".svg.tmp")
    ET.ElementTree(svg).write(temporary, encoding="utf-8")
    temporary.replace(destination)


def apply_review(review, face, viewbox, strokes, ascent, destination, digest=None):
    cut = review.get("cut") or {}
    traces = [t for t in cut.get("traces") or [] if len(t.get("points") or []) >= 2]
    if traces and not cut.get("strokes") and ml.MODEL.is_file():
        # Replay human drawings as pen guides through the same contour graph,
        # learned bridge costs and count correction as the normal export.
        glyph = ml.st.union([ml.outline(s["d"]) for s in strokes])
        pens = [ml.np.asarray(t["points"], float) for t in traces]
        try:
            model = ml.lgb.Booster(model_file=str(ml.MODEL))
            pairs, _, origin, _ = ml.guided_cuts(
                glyph, {len(pens): (pens, "review traces", None)}, model, face)
            medians = [[[x, ascent-y] for x, y in ml.np.round(pen, 3).tolist()]
                       for _, pen in pairs]
            svg = ml.st.animation(review["character"], pairs, face, viewbox=viewbox)
            svg.set("data-method", "human-review-lightgbm")
            svg.set("data-order-source", origin)
            svg.set("data-review", "true")
            write_svg(svg, destination, digest)
            return pairs, medians, 0
        except (ValueError, KeyError, ml.pathops.PathOpsError):
            pass
    final = cut.get("strokes") or strokes
    by_id = {s["id"]: s for s in final}
    order_data = review.get("order") or {}
    geometry = dict(zip(by_id, cuts.resolve(final, cut.get("original") or strokes), strict=True))
    sequence, remapped = resolved_order(final, order_data, {k: v[0] for k, v in geometry.items()})
    reverse = set(order_data.get("reverse") or [])
    ordered = [by_id[i] for i in dict.fromkeys(sequence) if i in by_id]
    ordered += [s for s in final if s not in ordered]
    pairs, medians = [], []
    for stroke in ordered:
        name = stroke["id"]
        d, median = stroke_pair(stroke, *geometry[name])
        backwards = (reversed_pen(median, remapped[name]) if name in remapped else name in reverse)
        if backwards:
            median = median[::-1]
        pairs.append((d, median))
        medians.append([[x, ascent-y] for x, y in median])
    svg = ml.st.animation(review["character"], pairs, face, viewbox=viewbox)
    svg.set("data-method", "human-review")
    svg.set("data-order-source", "reviewed" if sequence else "generated")
    svg.set("data-review", "true")
    write_svg(svg, destination, digest)
    return pairs, medians, 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs.arguments(parser)
    parser.add_argument("--variant", default="all", help="export/review folder")
    parser.add_argument("--output", type=Path, help="applied SVG directory")
    parser.add_argument("--replace", action="store_true",
                        help="overwrite the generated output SVGs in place")
    parser.add_argument("--training", type=Path,
                        help="training file (default: reviewed/training/graphics-reviewed.txt for batch runs)")
    parser.add_argument("--limit", type=int, help="apply at most this many reviews")
    parser.add_argument("--character", help="apply only this character or U+ code")
    parser.add_argument("--svg-only", action="store_true",
                        help="generate SVGs without writing batch training files or state")
    parser.add_argument("--include-flagged", action="store_true",
                        help="also apply reviews marked incomplete or wrong")
    parser.add_argument("--changed-only", action="store_true",
                        help="skip reviews unchanged since the last apply")
    args = parser.parse_args()
    # Older review servers invoke --character without --svg-only. They must
    # not truncate the shared training files either.
    if args.character and not args.training:
        args.svg_only = True
    if not args.training:
        args.training = ML/"reviewed/training/graphics-reviewed.txt"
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
    if args.character:
        code = args.character if args.character.startswith("U+") else f"U+{ord(args.character):04X}"
        reviews = [path for path in reviews if path.stem == code]
    if args.limit:
        reviews = reviews[:args.limit]
    if not reviews:
        raise SystemExit(f"No reviews in {folder}")
    source = ML/"output"/face.slug/args.variant
    output = (args.output or (ML/"reviewed/applied"/face.slug/args.variant)).resolve()
    args.training = args.training.resolve()
    training = []
    manifest = []
    rejected = []
    skipped = 0
    unchanged = 0
    stamp_path = output/".applied.json"
    previous = json.loads(stamp_path.read_text(encoding="utf8")) if stamp_path.is_file() else {}
    current = {}
    for path in reviews:
        raw = path.read_bytes()
        review = json.loads(raw)
        code = review["unicode"]
        digest = hashlib.sha256(raw).hexdigest()
        seen = args.changed_only and previous.get(code) == digest
        skip = bool(review.get("flagged")) and not args.include_flagged
        if skip:
            skipped += 1
        svg = source/"svg"/(code+".svg")
        if not svg.is_file():
            print("Skipping", code, "missing", svg)
            continue
        viewbox, strokes = saved_strokes(svg)
        if review.get("flagged"):
            # A human rejected this cut. Record the marked joins as weak
            # negative evidence even when the SVG itself is not replaced.
            by_id = {s["id"]: s for s in strokes}
            joins = []
            for wrong in (review.get("cut") or {}).get("wrong") or []:
                pen = (by_id.get(wrong.get("stroke")) or {}).get("pen") or []
                at = wrong.get("index", -1)
                if 0 < at < len(pen):
                    joins.append([pen[at-1], pen[at]])
                if 0 <= at < len(pen)-1:
                    joins.append([pen[at], pen[at+1]])
            rejected.append({"character": review["character"], "unicode": code,
                             "joins": joins, "note": review.get("flag_note", "")})
        if skip:
            continue
        destination = (source/"svg" if args.replace else output)/(code+".svg")
        if seen and destination.is_file():
            unchanged += 1
            continue
        try:
            pairs, medians, failures = apply_review(
                review, face, viewbox, strokes, ascent, destination, digest)
        except (ValueError, ml.pathops.PathOpsError) as error:
            if args.character:
                raise SystemExit(f"{code}: {error}") from error
            print("Skipping", code, error)
            continue
        if not pairs:
            print("Skipping", code, "no usable strokes")
            continue
        if len(medians) == len(pairs) == len((review.get("cut") or {}).get("strokes") or strokes):
            training.append({"character": review["character"], "strokes": [d for d, _ in pairs],
                             "medians": medians, "flagged": bool(review.get("flagged"))})
        current[code] = digest
        manifest.append({"character": review["character"], "unicode": code,
                         "svg": str(destination.relative_to(ML)) if destination.is_relative_to(ML)
                         else str(destination), "strokes": len(pairs),
                         "median_failures": failures,
                         "cut": bool(review.get("cut")),
                         "order": bool((review.get("order") or {}).get("traces")),
                         "flagged": bool(review.get("flagged"))})
    if args.svg_only:
        if not manifest and not unchanged:
            raise SystemExit("No SVG produced. Check the review and source SVG.")
        return
    args.training.parent.mkdir(parents=True, exist_ok=True)
    with args.training.open("w", encoding="utf8") as stream:
        for row in training:
            stream.write(json.dumps(row, ensure_ascii=False)+"\n")
    with (args.training.parent/"rejected.jsonl").open("w", encoding="utf8") as stream:
        for row in rejected:
            stream.write(json.dumps(row, ensure_ascii=False)+"\n")
    with (args.training.parent/"manifest.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["character", "unicode", "svg", "strokes",
                                                   "median_failures", "cut", "order", "flagged"])
        writer.writeheader()
        writer.writerows(manifest)
    stamp_path.parent.mkdir(parents=True, exist_ok=True)
    stamp_path.write_text(json.dumps({**previous, **current}, indent=1)+"\n", encoding="utf8")
    print(f"Applied {len(manifest)} reviews to {output if not args.replace else source/'svg'}")
    print(f"Training examples: {len(training)} -> {args.training}")
    if skipped:
        print(f"Skipped {skipped} flagged review(s); use --include-flagged to apply them.")
    if unchanged:
        print(f"Skipped {unchanged} unchanged review(s); --changed-only state is in {stamp_path}.")


if __name__ == "__main__":
    main()
