"""Split a filled glyph into ordered stroke outlines using registered templates."""

import argparse
import colorsys
import json
import re
import sys
from functools import cache
from pathlib import Path
from xml.etree import ElementTree as ET

import cv2
import numpy as np
import pathops
from defusedxml.ElementTree import iterparse
from fontTools.pens.svgPathPen import SVGPathPen
from svgelements import Matrix

from animate import IDS, component_builder, decompositions
from dictionary_data import DEFAULTS
from graphics import REPOS, SOURCES as CHECKOUTS, outline


DATA = Path(__file__).resolve().parent / "data"
UKAI = REPOS / "fonts-arphic-ukai/svg/ar-pl-ukai-cn.svg"
if not UKAI.exists():
    UKAI = DATA / DEFAULTS["font"]
SOURCES = [p if p.exists() else DATA / DEFAULTS[key]
           for p, key in zip(CHECKOUTS, ("hanzi", "hans", "hant"), strict=True)]
IDS_FILES = (DATA / DEFAULTS["ids"], DATA / DEFAULTS["babelstone_ids"], IDS)
SIZE = 512
PAD = 16


class MissingGlyph(ValueError):
    """The requested font has no usable outline for the character."""


def union(paths):
    result = pathops.Path()
    for path in paths:
        result = pathops.op(result, path, pathops.PathOp.UNION)
    return result


def read_svg(filename, char):
    """Read a font glyph or a standalone SVG in its original viewBox."""
    events = iterparse(filename, events=("start", "end"))
    _, root = next(events)
    font = None
    for event, node in events:
        tag = node.tag.split("}")[-1]
        if event == "start" and tag == "font":
            font = node.attrib
            em = ascent = 1000
        if font is not None and event == "end":
            if tag == "font-face":
                em = float(node.get("units-per-em", "1000"))
                ascent = float(node.get("ascent", em))
            if tag == "glyph" and node.get("unicode") == char and node.get("d"):
                width = node.get("horiz-adv-x", font.get("horiz-adv-x", em))
                glyph = outline(node.get("d")).transform(1, 0, 0, -1, 0, ascent)
                return pathops.simplify(glyph), {"viewBox": f"0 0 {width} {em:g}"}
            node.clear()
    if font is not None:
        name = "UKai" if filename == UKAI else filename
        raise MissingGlyph(f"No outline for {char} (U+{ord(char):04X}) in {name}")

    paths = []

    def visit(node, parent, rule):
        tag = node.tag.split("}")[-1]
        if tag in ("metadata", "title", "desc", "defs"):
            return
        if tag not in ("svg", "g", "path") or any(
            k in node.attrib for k in ("clip-path", "mask", "style", "class")
        ) or node.get("fill") == "none" or node.get("stroke", "none") != "none":
            raise ValueError("Convert the SVG to plain filled paths first")
        matrix = Matrix(node.get("transform", "")) * parent
        rule = node.get("fill-rule", rule)
        if tag == "path":
            path = outline(node.get("d", "")).transform(
                matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f
            )
            if rule == "evenodd":
                path.fillType = pathops.FillType.EVEN_ODD
            paths.append(pathops.simplify(path))
        for child in node:
            visit(child, matrix, rule)

    visit(root, Matrix(), "nonzero")
    attrs = {k: root.get(k) for k in ("viewBox", "width", "height") if k in root.attrib}
    return union(paths), attrs


def stroke_data(files, char):
    for filename in files:
        if not filename.exists() and filename in SOURCES:
            continue
        with filename.open(encoding="utf-8") as stream:
            for line in stream:
                if char in line or "\\u" in line:
                    row = json.loads(line)
                    if row["character"] == char and row["strokes"]:
                        medians = row.get("medians") or []
                        yield filename, [(d, medians[i] if i < len(medians) else [])
                                         for i, d in enumerate(row["strokes"])]
                        break


def guess_template(files, char, ids):
    """Keep each component's brush paths paired with its outlines."""
    @cache
    def lookup(c):
        if c != char:  # The whole-character search already failed.
            for _, strokes in stroke_data(files, c):
                return strokes

    parts = {}
    for filename in ([ids] if ids else IDS_FILES):
        if ids or filename.is_file():
            parts.update(decompositions(filename))
            if char in parts:
                try:
                    strokes = component_builder(lookup, parts)(char)
                except (KeyError, ValueError, StopIteration, RecursionError):
                    continue
                return parts[char], strokes
    raise ValueError(f"No stroke template for {char}; supply --ids, --graphics or --guides")


def raster(path):
    """Sample Béziers only for matching. Final clipping uses the original curves."""
    contours = []
    for verb, points in path.segments:
        if verb == "moveTo":
            contour = [points[0]]
        elif verb == "lineTo":
            contour.append(points[0])
        elif verb in ("qCurveTo", "curveTo"):
            controls = np.array([contour[-1], *points])
            t = np.linspace(0, 1, 17)[1:, None, None]
            while controls.shape[-2] > 1:
                controls = (1 - t) * controls[..., :-1, :] + t * controls[..., 1:, :]
            contour.extend(controls[:, 0])
        elif verb in ("closePath", "endPath"):
            contours.append(np.rint(contour).astype(np.int32))
    mask = np.zeros((SIZE, SIZE), np.uint8)
    return cv2.fillPoly(mask, contours, 255)


def fit(strokes, target):
    # Both graphics.txt formats use upward-positive font coordinates.
    template = [outline(d) for d, _ in strokes]
    left, bottom, right, top = union(template).bounds
    x, y, xmax, ymax = target.bounds
    sx, sy = (xmax - x) / (right - left), (ymax - y) / (top - bottom)
    masks = [raster(p.transform(sx, 0, 0, -sy, x - sx * left, y + sy * top))
             for p in template]
    ink = raster(target)
    combined = np.maximum.reduce(masks)
    # Backward flow maps each input pixel to its location in the template.
    flow = cv2.calcOpticalFlowFarneback(ink, combined, None, .5, 4, 35, 5, 7, 1.5, 0)
    grid = np.indices(ink.shape, dtype=np.float32)[::-1].transpose(1, 2, 0)
    flow = np.clip(flow, -32, 32)
    mapping = grid + flow
    aligned = [cv2.remap(m, mapping, None, cv2.INTER_LINEAR) >= 128 for m in masks]
    covered = np.logical_or.reduce(aligned)
    score = np.count_nonzero(covered & (ink > 0)) / np.count_nonzero(covered | (ink > 0))
    return score, aligned, (sx, sy, x - sx * left, y + sy * top, flow)


def brush_paths(strokes, registration, scale, dx, dy):
    """Invert the mask registration at each median point, then undo raster scaling."""
    sx, sy, tx, ty, flow = registration
    paths = []
    for _, median in strokes:
        if len(median) < 2:
            raise ValueError("Animation needs stroke medians; supply --guides or another --graphics")
        points = np.asarray(median, dtype=float) * [sx, -sy] + [tx, ty]
        pos = points.copy()
        # The registration maps glyph pixels back to the template. Refine the
        # opposite mapping using the residual at the current glyph position.
        for _ in range(4):
            offsets = cv2.remap(flow, pos[None].astype(np.float32), None, cv2.INTER_LINEAR)
            pos = points - offsets[0]
        paths.append(np.rint((pos - [dx, dy]) / scale).astype(int).tolist())
    return paths


def guide_masks(guides, target, scale, dx, dy):
    """Turn ordered polylines in the input viewBox into rough stroke masks."""
    radius = cv2.distanceTransform(raster(target), cv2.DIST_L2, 5)
    masks = []
    for guide in guides:
        points = np.asarray(guide, dtype=float)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 2:
            raise ValueError("Each guide needs at least two [x, y] points")
        points = np.rint(points * scale + [dx, dy]).astype(np.int32)
        mask = np.zeros((SIZE, SIZE), np.uint8)
        cv2.polylines(mask, [points], False, 255, thickness=1)
        widths = radius[(mask > 0) & (radius > 0)]
        if not len(widths):
            raise ValueError("Guide does not intersect the glyph")
        # Estimate the width away from crossings so both strokes can continue
        # through a junction without tapering to a single point.
        thickness = max(1, round(2 * float(np.median(widths))))
        cv2.polylines(mask, [points], False, 255, thickness=thickness)
        masks.append(mask > 0)
    if not masks:
        raise ValueError("No stroke guides")
    return masks


def segment(glyph, aligned, inverse):
    # Each stroke keeps its intersections. Assign unmatched ink to the nearest
    # stroke, extending the cutting regions outside the glyph to avoid tracing
    # the rasterized outer edge. A small overlap prevents antialiasing seams.
    distances = [cv2.distanceTransform((~m).astype(np.uint8), cv2.DIST_L2, 5)
                 for m in aligned]
    nearest = np.minimum.reduce(distances)
    for i, distance in enumerate(distances, 1):
        field = cv2.GaussianBlur(distance - nearest, (7, 7), 1.2)
        region = (field <= 2).astype(np.uint8)
        contours, _ = cv2.findContours(region, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        cutter = pathops.Path()
        cutter.fillType = pathops.FillType.EVEN_ODD
        for contour in contours:
            polygon = cv2.approxPolyDP(contour, .85, True)[:, 0]
            if len(polygon) >= 3:
                cutter.moveTo(*polygon[0])
                for point in polygon[1:]:
                    cutter.lineTo(*point)
                cutter.close()
        stroke = pathops.op(glyph, cutter.transform(*inverse), pathops.PathOp.INTERSECTION)
        if not stroke.area:
            raise ValueError(f"Empty stroke {i}; check the template")
        yield stroke


def split(filename, char, files=SOURCES, guides=None, ids=None, *, with_medians=False):
    """Return the segmented SVG and optionally its ordered brush paths in SVG coordinates."""
    glyph, attrs = read_svg(filename, char)
    x, y, right, bottom = glyph.bounds
    if not glyph.area:
        raise ValueError("No filled glyph in input")
    scale = (SIZE - 2 * PAD) / max(right - x, bottom - y)
    dx, dy = PAD - x * scale, PAD - y * scale
    target = glyph.transform(scale, 0, 0, scale, dx, dy)
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", **attrs)
    svg.set("data-character", char)
    if guides:
        svg.set("data-source", f"{guides.parent.name}/{guides.name}")
        medians = json.loads(guides.read_text(encoding="utf-8"))
        aligned = guide_masks(medians, target, scale, dx, dy)
    else:
        best = None
        files = tuple(files)
        for source, template in stroke_data(files, char):
            score, aligned, registration = fit(template, target)
            if best is None or score > best[0]:
                best = score, source, aligned, template, registration
        if best is None:
            desc, template = guess_template(files, char, ids)
            svg.set("data-decomposition", desc)
            svg.set("data-source", "components")
            score, aligned, registration = fit(template, target)
        else:
            score, source, aligned, template, registration = best
            svg.set("data-source", f"{source.parent.name}/{source.name}")
        svg.set("data-iou", f"{score:.4f}")
        if with_medians:
            medians = brush_paths(template, registration, scale, dx, dy)
    inverse = (1 / scale, 0, 0, 1 / scale, -dx / scale, -dy / scale)
    for i, stroke in enumerate(segment(glyph, aligned, inverse), 1):
        pen = SVGPathPen(None, ntos=lambda n: str(round(n, 5)))
        stroke.draw(pen)
        ET.SubElement(svg, "path", id=f"stroke-{i}", d=pen.getCommands())
    ET.indent(svg)
    return (svg, medians) if with_medians else svg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", default=UKAI)
    parser.add_argument("-c", "--character", help="One character; inferred for 木.svg or U+6728.svg")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--graphics", type=Path, action="append", help="Override template sources")
    mode.add_argument("--guides", type=Path, help="JSON array of ordered stroke polylines")
    parser.add_argument("--ids", type=Path, help="CJKVI or BabelStone IDS file for missing templates")
    parser.add_argument("--color", action="store_true", help="Give each stroke a distinct fill")
    parser.add_argument("-o", "--output", type=Path, help="Default: stdout")
    args = parser.parse_args()
    char = args.character or args.input.stem
    try:
        if re.fullmatch(r"U\+[0-9a-fA-F]{4,6}", char):
            char = chr(int(char[2:], 16))
        if len(char) != 1:
            parser.error("Specify the glyph with --character")
        svg = split(args.input, char, args.graphics or SOURCES, args.guides, args.ids)
        if args.color:
            for i, stroke in enumerate(svg):
                rgb = colorsys.hsv_to_rgb((i * .618) % 1, .8, .8)
                stroke.set("fill", "#" + "".join(f"{round(v * 255):02x}" for v in rgb))
        message = f"{char}: {len(svg)} strokes, {svg.get('data-source')}"
        if "data-decomposition" in svg.attrib:
            message += f" (guessed from {svg.get('data-decomposition')})"
        if "data-iou" in svg.attrib:
            message += f", template IoU {svg.get('data-iou')}"
        print(message, file=sys.stderr)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            ET.ElementTree(svg).write(args.output, encoding="utf-8")
        else:
            print(ET.tostring(svg, encoding="unicode"))
    except MissingGlyph as exc:
        parser.exit(1, f"{exc}\n")
    except (OSError, ValueError, ET.ParseError, pathops.PathOpsError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
