"""Split a filled glyph into ordered stroke outlines using registered templates."""

import argparse
import colorsys
import json
import math
import re
import sys
from collections import Counter
from functools import cache
from pathlib import Path
from xml.etree import ElementTree as ET

import cv2
import numpy as np
import pathops
from pathops import PathVerb
from defusedxml.ElementTree import iterparse
from fontTools.pens.svgPathPen import SVGPathPen
from svgelements import Matrix

from animate import IDS, component_builder, decompositions
from dictionary_data import DEFAULTS
from graphics import SOURCES as CHECKOUTS, outline
from sans import native_strokes
from ukai import reviewed_cuts


DATA = Path(__file__).resolve().parent / "data"
NOTO = DATA / "noto-sans-tc-regular.svg"
TYPEFACES = ("ukai", "mincho", "noto-sans-tc")
UKAI = DATA / DEFAULTS["font"]
SOURCES = [p if p.exists() else DATA / DEFAULTS[key]
           for p, key in zip(CHECKOUTS, ("hanzi", "hans", "hant"), strict=True)]
IDS_FILES = tuple(dict.fromkeys((DATA / DEFAULTS["ids"], DATA / DEFAULTS["babelstone_ids"], IDS)))
SIZE = 512
PAD = 16


class MissingGlyph(ValueError):
    """The requested font has no usable outline for the character."""


def union(paths):
    result = pathops.Path()
    for path in paths:
        result = pathops.op(result, path, pathops.PathOp.UNION)
    return result


def font_records(events):
    """Stream raw outlines once, retaining overlaps for stroke recovery."""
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
            if tag == "glyph" and node.get("d", "").strip():
                width = node.get("horiz-adv-x", font.get("horiz-adv-x", em))
                yield node.get("unicode"), (node.get("d"), ascent, f"0 0 {width} {em:g}")
            if tag == "font":
                font = None
            node.clear()


def read_svg(filename, char):
    """Read a font glyph or a standalone SVG in its original viewBox."""
    events = iterparse(filename, events=("start", "end"))
    _, root = next(events)
    for c, (d, ascent, viewbox) in font_records(events):
        if c == char:
            glyph = outline(d).transform(1, 0, 0, -1, 0, ascent)
            return pathops.simplify(glyph), {"viewBox": viewbox}
    if any(n.tag.split("}")[-1] == "font" for n in root.iter()):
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
    # Native verbs expose each quadratic and its actual endpoints. The pen
    # API groups quadratics and uses None for a fully off-curve loop (圚).
    for verb, points in path:
        if verb == PathVerb.MOVE:
            contour = [points[0]]
            contours.append(contour)
        elif verb == PathVerb.LINE:
            contour.append(points[0])
        elif verb in (PathVerb.QUAD, PathVerb.CUBIC):
            controls = np.array([contour[-1], *points])
            t = np.linspace(0, 1, 17)[1:, None, None]
            while controls.shape[-2] > 1:
                controls = (1 - t) * controls[..., :-1, :] + t * controls[..., 1:, :]
            contour.extend(controls[:, 0])
    mask = np.zeros((SIZE, SIZE), np.uint8)
    polygons = [np.rint(c).astype(np.int32) for c in contours if len(c) >= 3]
    areas = [abs(cv2.contourArea(p)) for p in polygons]
    # Fill outer contours before subtracting their counters, including
    # islands nested inside counters.
    for index in np.argsort(areas)[::-1]:
        polygon = polygons[index]
        probe = tuple(float(v) for v in polygon[0])
        depth = sum(1 for other, area in zip(polygons, areas)
                    if area > areas[index] and cv2.pointPolygonTest(other, probe, False) >= 0)
        cv2.fillPoly(mask, [polygon], 255 if depth % 2 == 0 else 0)
    return mask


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
        ordered = np.sort(np.asarray(widths, dtype=float))
        middle = len(ordered) // 2
        centre = (ordered[middle] if len(ordered) % 2
                  else (ordered[middle-1] + ordered[middle]) / 2)
        thickness = max(1, round(2 * float(centre)))
        cv2.polylines(mask, [points], False, 255, thickness=thickness)
        masks.append(mask > 0)
    if not masks:
        raise ValueError("No stroke guides")
    return masks


def cutting_region(field):
    """Fit smooth closed cuts to a stroke's ownership region in the guide grid."""
    # Leave room for polygon simplification and rounding on both sides of
    # the zero contour. Adjacent strokes should overlap at a meeting point.
    region = (field <= 3.5).astype(np.uint8)
    contours, _ = cv2.findContours(region, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cutter = pathops.Path()
    cutter.fillType = pathops.FillType.EVEN_ODD
    for contour in contours:
        points = cv2.approxPolyDP(contour, 1.6, True)[:, 0].astype(float)
        if len(points) < 3:
            continue
        # A quadratic through consecutive edge midpoints has matching
        # tangents at both joins. Limit the setback on long edges so a tight
        # bend can't cut across the stroke. Keep the straight span between.
        edges = np.roll(points, -1, axis=0) - points
        lengths = np.linalg.norm(edges, axis=1, keepdims=True)
        offsets = edges * np.minimum(.5, 4 / np.maximum(lengths, 1))
        starts = points - np.roll(offsets, 1, axis=0)
        ends = points + offsets
        cutter.moveTo(*starts[0])
        for i, point in enumerate(points):
            cutter.quadTo(*point, *ends[i])
            if lengths[i, 0] > 8:
                cutter.lineTo(*starts[(i+1) % len(points)])
        cutter.close()
    return cutter


def segment(glyph, aligned, inverse):
    # Each stroke keeps its intersections. Assign unmatched ink to the nearest
    # stroke, extending the cutting regions outside the glyph to avoid tracing
    # the rasterized outer edge. A small overlap prevents antialiasing seams.
    # Smooth the individual fields before choosing the closest stroke, so
    # rounding a guide's cap cannot leave a gap between competing regions.
    distances = [cv2.GaussianBlur(cv2.distanceTransform((~m).astype(np.uint8),
                                                        cv2.DIST_L2, 5), (13, 13), 2.5)
                 for m in aligned]
    nearest = np.minimum.reduce(distances)
    for i, distance in enumerate(distances, 1):
        cutter = cutting_region(distance - nearest)
        stroke = pathops.op(glyph, cutter.transform(*inverse), pathops.PathOp.INTERSECTION)
        if not stroke.area:
            raise ValueError(f"Empty stroke {i}; check the template")
        yield stroke


def arcs(path, junctions):
    """Split a closed contour at shared vertices, keeping Bézier controls intact."""
    segments = iter(path)
    _, origin = next(segments)
    edges = [points for verb, points in segments if verb != PathVerb.CLOSE]
    # PathOps can leave the last straight edge implicit in closePath.
    if edges and edges[-1][-1] != origin[0]:
        edges.append(origin)
    cuts = [i for i, edge in enumerate(edges) if edge[-1] in junctions]
    for i, j in zip(cuts, cuts[1:] + cuts[:1]):
        yield edges[i][-1], edges[i+1:j+1] if i < j else edges[i+1:] + edges[:j+1]


def cap_edges(start, edges, a, b):
    """Transform a whole cap in one frame, including both halves of a round end."""
    origin = complex(*start)
    ratio = (complex(*b) - complex(*a)) / (complex(*edges[-1][-1]) - origin)
    def project(p):
        z = complex(*a) + (complex(*p) - origin) * ratio
        return z.real, z.imag
    return [[project(p) for p in edge] for edge in edges]


def polygon_joins(templates):
    """Expose crossings on KAGE polygon edges as shared template vertices."""
    # Unlike Make Me a Hanzi, KAGE draws overlapping bodies and caps without
    # marking where they meet. Split the straight edges at silhouette corners.
    bodies = [pathops.simplify(p) for p in templates]
    corners = np.array([pts[-1] for _, pts in union(bodies).segments if pts])
    if not len(corners):
        return templates
    result = []
    for body in bodies:
        path = pathops.Path()
        for contour in body.contours:
            points = [pts[-1] for _, pts in contour.segments if pts]
            path.moveTo(*points[0])
            for a, b in zip(points, points[1:] + points[:1]):
                direction = np.subtract(b, a)
                length = np.linalg.norm(direction)
                if length == 0:
                    continue
                unit = direction / length
                delta = corners - a
                along = delta @ unit
                near = np.abs(delta @ [-unit[1], unit[0]]) < .001
                inside = np.flatnonzero(near & (along > .001) & (along < length-.001))
                for i in inside[np.argsort(along[inside])]:
                    path.lineTo(*corners[i])
                path.lineTo(*b)
            path.close()
        result.append(path)
    return result


def vector_cuts(glyph, strokes, registration, aligned, inverse):
    """Join UKai contour arcs with the reference's hidden edges and brush caps."""
    sx, sy, tx, ty, _ = registration
    outlines = [outline(d) for d, _ in strokes]
    # Many Make Me a Hanzi strokes were cut from this very font. Check the
    # vector silhouette before doing any approximate cutting.
    unit, _, _, _, x, y = inverse
    direct = [p.transform(sx * unit, 0, 0, -sy * unit, tx * unit + x, ty * unit + y)
              for p in outlines]
    try:
        if not pathops.op(glyph, union(direct), pathops.PathOp.XOR).area:
            return direct
    except pathops.PathOpsError:
        # An inconclusive comparison cannot authorize using the template.
        pass

    rough = list(segment(glyph, aligned, inverse))
    try:
        return refine_cuts(glyph, rough, outlines, registration, inverse)
    except pathops.PathOpsError:
        # Coincident edges can defeat Boolean operations (e.g. 䊆). Keep the
        # complete set of font-clipped strokes rather than a partial refinement.
        return rough


def inward_corners(glyph):
    corners = []
    parts = list(arcs(glyph, set(glyph.points)))
    for (prev, entering), (point, leaving) in zip(parts[-1:] + parts[:-1], parts):
        before = entering[-1][-2] if len(entering[-1]) > 1 else prev
        u = complex(*point) - complex(*before)
        v = complex(*leaving[0][0]) - complex(*point)
        turn = u.conjugate() * v
        if turn.imag < 0 and math.atan2(turn.imag, turn.real) < -math.radians(40):
            corners.append(point)
    return corners


def single_junction(glyph, shared, inverse):
    """Match a single T join by its two inward corners, even if the bar moved."""
    if len(shared) != 2 or len(list(glyph.contours)) != 1:
        return {}
    corners = inward_corners(glyph)
    if len(corners) != 2:
        return {}
    unit, _, _, _, x, y = inverse
    mapped = (np.array(corners) - [x, y]) / unit
    direction = np.subtract(*shared)
    delta = mapped[0] - mapped[1]
    # Match the direction across the join, not just the nearest endpoint.
    if abs(direction @ delta) < .75 * np.linalg.norm(direction) * np.linalg.norm(delta):
        return {}
    if direction @ delta < 0:
        corners.reverse()
    return dict(zip(shared, corners))


def refine_cuts(glyph, rough, outlines, registration, inverse):
    sx, sy, tx, ty, flow = registration
    unit, _, _, _, x, y = inverse
    templates = [p.transform(sx, 0, 0, -sy, tx, ty) for p in outlines]
    if all(verb not in ("qCurveTo", "curveTo") for p in templates for verb, _ in p.segments):
        templates = polygon_joins(templates)
    # A shared endpoint marks where one exposed outline hands off to another.
    # Use registration only to identify corresponding vertices. Never displace
    # the font's curves or trace a raster boundary through the join.
    def vertices(path):
        return {p[-1] for _, p in path if p}

    counts = Counter(v for path in templates for v in vertices(path))
    shared = [v for v, n in counts.items() if n > 1]
    junction = single_junction(glyph, shared, inverse) if len(templates) == 2 else {}
    corners = sorted(vertices(glyph))
    pixels = (np.array(corners) - [x, y]) / unit
    offsets = cv2.remap(flow, pixels[None].astype(np.float32), None, cv2.INTER_LINEAR)
    mapped = pixels + offsets[0]
    anchors = junction.copy()
    for point in shared:
        distances = np.linalg.norm(mapped - point, axis=1)
        i = distances.argmin()
        if distances[i] <= 14 and point not in anchors:
            anchors[point] = corners[i]

    joins = set(anchors.values())
    outside = {(start, edges[-1][-1]): edges for contour in glyph.contours
               for start, edges in arcs(contour, joins)}
    result = []
    for template, fallback in zip(templates, rough, strict=True):
        if template.clockwise != glyph.clockwise:
            template.reverse()
        parts = list(arcs(template, anchors)) if len(list(template.contours)) == 1 else []
        if len(parts) < 2:
            result.append(fallback)
            continue
        path = pathops.Path()
        pen = path.getPen()
        pen.moveTo(anchors[parts[0][0]])
        for start, edges in parts:
            end = edges[-1][-1]
            a, b = anchors[start], anchors[end]
            exterior = outside.get((a, b))
            # At a cross the same two corners also bound an entire arm of
            # the other stroke. Do not follow that detour for a short cut.
            short = all(math.dist(start, p) <= 1.3 * math.dist(start, end)
                        for edge in edges for p in edge)
            if exterior and a != b and (not short or all(
                    math.dist(a, edge[-1]) <= 1.3 * math.dist(a, b) for edge in exterior)):
                edges = exterior
            elif (short or len(edges) == 1) and a != b:
                edges = cap_edges(start, edges, a, b)
            else:
                break
            for edge in edges:
                (pen.lineTo, pen.qCurveTo, pen.curveTo)[len(edge)-1](*edge)
        else:
            pen.closePath()
            candidate = path
            try:
                if pathops.op(path, glyph, pathops.PathOp.DIFFERENCE).area > .001:
                    candidate = pathops.op(glyph, path, pathops.PathOp.INTERSECTION)
                # Reject ambiguous matches (different topology or regional form).
                delta = pathops.op(candidate, fallback, pathops.PathOp.XOR)
                if candidate.area and delta.area < (.6 if junction else .22) * fallback.area:
                    result.append(candidate)
                    continue
            except pathops.PathOpsError:
                # Only this stroke is ambiguous. Keep the other matched caps.
                pass
        result.append(fallback)

    if all(cut is prior for cut, prior in zip(result, rough)):
        return rough

    # A partial match must never leave holes between a vector cut and a
    # neighbouring mask cut. Restore only the missing ink to its prior owner.
    missing = pathops.op(glyph, union(result), pathops.PathOp.DIFFERENCE)
    if missing.area:
        for i, prior in enumerate(rough):
            if result[i] is not prior:
                extra = pathops.op(missing, prior, pathops.PathOp.INTERSECTION)
                if extra.area:
                    result[i] = pathops.op(result[i], extra, pathops.PathOp.UNION)
    return result


def commands(path):
    pen = SVGPathPen(None, ntos=lambda n: str(round(n, 5)))
    path.draw(pen)
    return pen.getCommands()


def realign_guides(target, aligned, medians, scale, dx, dy):
    """Move misplaced guides onto nearby font ink, keeping their direction."""
    ink = raster(target)
    for mask, median in zip(aligned, medians, strict=True):
        # Regional variants can put a whole stroke outside the ink (蟙).
        if np.count_nonzero(ink[mask]) >= max(1, mask.sum() * .1):
            continue
        if not mask.any():
            # Registration can erase a thin stroke. Recover its search shape
            # from the centerline; the cut still intersects the font outline.
            points = np.rint(np.asarray(median) * scale + [dx, dy]).astype(np.int32)
            cv2.polylines(mask.view(np.uint8), [points.clip(0, SIZE-1)], False, 1, thickness=3)
        x, y, w, h = cv2.boundingRect(mask.view(np.uint8))
        # Prefer close placements when several strokes have a similar shape.
        pattern = mask[y:y+h, x:x+w].astype(np.uint8)
        scores = cv2.matchTemplate(ink, pattern, cv2.TM_CCORR)
        rows, cols = np.ogrid[:scores.shape[0], :scores.shape[1]]
        scores /= 1 + ((rows-y)**2 + (cols-x)**2) / 32**2
        _, _, _, (u, v) = cv2.minMaxLoc(scores)
        mask.fill(False)
        mask[v:v+h, u:u+w] = pattern
        for point in median:
            point[0] += round((u-x)/scale)
            point[1] += round((v-y)/scale)


def ink_regions(glyph):
    """Separate disconnected font outlines without filling their counters."""
    contours = list(glyph.contours)
    bodies = [p for p in contours if p.clockwise == glyph.clockwise]
    for hole in contours:
        if hole.clockwise == glyph.clockwise:
            continue
        enclosing = [p for p in bodies if p.contains(hole.points[0])]
        if not enclosing:
            return []
        min(enclosing, key=lambda p: p.area).addPath(hole)
    return bodies


def separate_dot(body, expected):
    """Recover a short stroke touching a bar between two inward corners."""
    if len(list(body.contours)) != 1:
        return None
    corners = inward_corners(body)
    if len(corners) < 2:
        return None
    width, height = expected[2:] - expected[:2]
    if min(width, height) <= 0:
        return None
    for start, edges in arcs(body, corners):
        end = edges[-1][-1]
        if math.dist(start, end) > max(width, height):
            continue
        # Close the exposed font arc directly across its attachment. Reject
        # cuts through empty space or an unrelated nearby stroke.
        dot = pathops.Path()
        pen = dot.getPen()
        pen.moveTo(start)
        for edge in edges:
            (pen.lineTo, pen.qCurveTo, pen.curveTo)[len(edge)-1](*edge)
        pen.closePath()
        if (not 0 < dot.area < .3 * body.area or
                np.linalg.norm(dot.bounds - expected) > .6 * max(width, height)):
            continue
        if pathops.op(dot, body, pathops.PathOp.DIFFERENCE).area > .01:
            continue
        rest = pathops.op(body, dot, pathops.PathOp.DIFFERENCE)
        if len(list(rest.contours)) == 1 and abs(rest.area + dot.area - body.area) < .1:
            return dot, rest


def match_boxes(bodies, glyph, guides, combined, groups):
    """Match guide groups by relative extent, allowing one stroke to detach."""
    def boxes(parts, whole):
        left, top, right, bottom = whole.bounds
        scale = [right-left, bottom-top] * 2
        return (np.array([p.bounds for p in parts]) - [left, top]*2) / scale

    target = boxes(bodies, glyph)
    source = boxes(guides, combined)

    def proposals():
        if len(groups) == len(bodies):
            yield groups
        elif len(groups) < len(bodies):
            # A terminal hook can be separate in UKai but joined in the guide.
            for group in groups:
                if len(group) > 1:
                    for i in group:
                        yield [g for g in groups if g is not group] + [
                            [j for j in group if j != i], [i]]
        else:
            # Conversely, a dot can touch a neighbouring bar in the font.
            for group in groups:
                if len(group) == 1:
                    for other in groups:
                        if other is not group:
                            yield [g for g in groups if g is not group and g is not other] + [
                                sorted(group + other)]

    best, score = [], math.inf
    for partition in proposals():
        reference = [np.r_[source[g, :2].min(axis=0), source[g, 2:].max(axis=0)]
                     for g in partition]
        distances = np.linalg.norm(np.array(reference)[:, None] - target, axis=2)
        match = distances.argmin(axis=1)
        errors = distances.min(axis=1)
        if len(set(match)) == len(bodies) and errors.max() <= .3 and errors.sum() < score:
            best = [(bodies[j], g) for j, g in zip(match, partition)]
            score = errors.sum()
    if best and len(groups) > len(bodies):
        # A detached guide stroke (the dot of 广 in 䆲) can have a real
        # attachment in the font. Separate it before aligning the other guides.
        body, merged = best[-1]
        left, top, right, bottom = body.bounds
        lo = source[merged, :2].min(axis=0)
        hi = source[merged, 2:].max(axis=0)
        # Try the smallest guide first so the detached piece is paired with
        # the short stroke rather than the first index in the merged group.
        for i in sorted(merged, key=lambda i: np.prod(source[i, 2:] - source[i, :2])):
            if [i] not in groups:
                continue
            relative = (source[i].reshape(2, 2) - lo) / (hi - lo)
            expected = (relative * [right-left, bottom-top] + [left, top]).ravel()
            split = separate_dot(body, expected)
            if split:
                dot, rest = split
                best[-1:] = [(dot, [i]), (rest, [j for j in merged if j != i])]
                break
    return best


def matched_regions(glyph, template):
    """Pair isolated ink with matching guide groups before local registration."""
    bodies = ink_regions(glyph)
    if not 1 < len(bodies) <= len(template):
        return []
    guides = [outline(d).transform(1, 0, 0, -1, 0, 0) for d, _ in template]
    combined = union(guides)
    regions = ink_regions(combined)
    if not regions or abs(len(regions) - len(bodies)) > 1:
        return []
    groups = [[] for _ in regions]
    for i, guide in enumerate(guides):
        left, top, right, bottom = guide.bounds
        owners = []
        for j, region in enumerate(regions):
            l, t, r, bottom_edge = region.bounds
            if l <= left+.01 and t <= top+.01 and r >= right-.01 and bottom_edge >= bottom-.01:
                owners.append(j)
        if len(owners) > 1:
            # A dot can be inside the bounds of a long sweep, as in 火.
            owners = [j for j in owners if pathops.op(
                regions[j], guide, pathops.PathOp.INTERSECTION).area > .95 * guide.area]
        if len(owners) != 1:
            return []
        groups[owners[0]].append(i)
    return match_boxes(bodies, glyph, guides, combined, groups) if all(groups) else []


def font_strokes(record, template, *, use_contours=False, char=None):
    """Cut the font glyph using ordered guides; only Noto has separable bars."""
    d, ascent, _ = record
    raw = outline(d).transform(1, 0, 0, -1, 0, ascent)
    native = native_strokes(raw, template) if use_contours else None
    if native:
        return [(commands(p), m) for p, m in native], "contours"
    # A fused outline or regional variant may have fewer pieces than guides.
    glyph = pathops.simplify(raw)
    if not use_contours:
        try:
            reviewed = reviewed_cuts(char, glyph, arcs)
            if reviewed:
                return [(commands(p), m) for p, m in reviewed], "reviewed"
            local = cut_regions(glyph, template)
        except pathops.PathOpsError:
            # A failed contour comparison cannot establish region ownership.
            local = None
        if local:
            return local, "template"
    return cut_region(glyph, template, realign=not use_contours), "template"


def cut_regions(glyph, template):
    groups = matched_regions(glyph, template)
    if not groups:
        return None
    strokes = [None] * len(template)
    for body, indices in groups:
        local = cut_region(body, [template[i] for i in indices])
        for i, pair in zip(indices, local, strict=True):
            strokes[i] = pair
    return strokes


def cut_region(glyph, template, *, realign=True):
    target, scale, dx, dy, inverse = raster_frame(glyph)
    _, aligned, registration = fit(template, target)
    medians = brush_paths(template, registration, scale, dx, dy)
    if realign:
        realign_guides(target, aligned, medians, scale, dx, dy)
    paths = [glyph] if len(template) == 1 else vector_cuts(glyph, template, registration, aligned, inverse)
    # A differently joined regional form can put a whole guide beside its
    # stroke. Translate that guide to the nearest interior, retaining direction.
    for i, (path, median) in enumerate(zip(paths, medians, strict=True)):
        hits = sum(path.contains(tuple(q)) for q in median)
        if hits and (not realign or hits * 2 >= len(median)):
            continue
        mask = raster(path.transform(scale, 0, 0, scale, dx, dy))
        radius = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
        rows, cols = np.nonzero(radius >= radius.max() * .6)
        inside = (np.column_stack((cols, rows)) - [dx, dy]) / scale
        delta = inside[:, None] - median
        distances = (delta**2).sum(axis=2)
        nearest = np.asarray(delta[distances.argmin(axis=0),
                                    np.arange(len(median))], dtype=float)
        ordered = np.sort(nearest, axis=0)
        middle = len(ordered) // 2
        shift = (ordered[middle] if len(ordered) % 2
                 else (ordered[middle-1] + ordered[middle]) / 2)
        if not any(path.contains(tuple(q)) for q in median + shift):
            shift = nearest[distances.min(axis=0).argmin()]
        medians[i] = (median + shift).round(3).tolist()
    return [(commands(p), m) for p, m in zip(paths, medians, strict=True)]


def typeface_split(typeface, char, files, ids, font, with_medians):
    if typeface == "noto-sans-tc":
        filename = font or NOTO
        with filename.open("rb") as stream:
            events = iterparse(stream, events=("start", "end"))
            record = next((record for c, record in font_records(events) if c == char), None)
        if not record:
            raise MissingGlyph(f"No outline for {char} (U+{ord(char):04X}) in {filename}")
    ref = next(stroke_data(files, char), None)
    desc = None
    if ref:
        source, template = ref
        source = f"{source.parent.name}/{source.name}"
    else:
        try:
            desc, template = guess_template(files, char, ids)
            source = "components"
        except ValueError:
            template, source = None, "skeleton"
    if typeface == "mincho":
        from dictionary import single_mincho
        pairs, source = single_mincho(char, template)
        pairs = [(commands(outline(d).transform(1, 0, 0, -1, 0, 900)),
                  [(x, 900-y) for x, y in m]) for d, m in pairs]
        viewbox, method = "0 0 1024 1024", "skeleton"
    else:
        if template is None:
            from dictionary import single_mincho
            template, source = single_mincho(char, None)
        pairs, method = font_strokes(record, template, use_contours=True)
        viewbox = record[2]
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox=viewbox,
                     attrib={"data-character": char, "data-source": source,
                             "data-typeface": typeface, "data-method": method})
    if desc:
        svg.set("data-decomposition", desc)
    for i, (d, _) in enumerate(pairs, 1):
        ET.SubElement(svg, "path", id=f"stroke-{i}", d=d)
    ET.indent(svg)
    return (svg, [m for _, m in pairs]) if with_medians else svg


def raster_frame(glyph):
    x, y, right, bottom = glyph.bounds
    if not glyph.area:
        raise ValueError("No filled glyph in input")
    scale = (SIZE - 2 * PAD) / max(right - x, bottom - y)
    dx, dy = PAD - x * scale, PAD - y * scale
    target = glyph.transform(scale, 0, 0, scale, dx, dy)
    inverse = (1 / scale, 0, 0, 1 / scale, -dx / scale, -dy / scale)
    return target, scale, dx, dy, inverse


def split(filename, char, files=SOURCES, guides=None, ids=None, *, with_medians=False,
          typeface=None):
    """Return the segmented SVG and optionally its ordered brush paths in SVG coordinates."""
    if filename is not None:
        filename = Path(filename)
    if typeface is None and filename and filename.name == NOTO.name:
        typeface = "noto-sans-tc"
    if typeface == "mincho" and (guides or filename):
        raise ValueError("Mincho uses GlyphWiki skeletons; omit the SVG font and --guides")
    if typeface in ("mincho", "noto-sans-tc") and not guides:
        return typeface_split(typeface, char, files, ids, filename, with_medians)
    glyph, attrs = read_svg(filename or (NOTO if typeface == "noto-sans-tc" else UKAI), char)
    if typeface:
        attrs["data-typeface"] = typeface
    target, scale, dx, dy, inverse = raster_frame(glyph)
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", **attrs)
    svg.set("data-character", char)
    if not guides and files is SOURCES and ids is None:
        reviewed = reviewed_cuts(char, glyph, arcs)
        if reviewed:
            svg.set("data-typeface", "ukai")
            svg.set("data-method", "reviewed")
            svg.set("data-source", "AR PL UKai CN")
            svg.set("data-order-source", "ukai.py")
            for i, (path, _) in enumerate(reviewed, 1):
                ET.SubElement(svg, "path", id=f"stroke-{i}", d=commands(path))
            ET.indent(svg)
            return (svg, [m for _, m in reviewed]) if with_medians else svg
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
    if guides:
        paths = segment(glyph, aligned, inverse)
    else:
        paths = vector_cuts(glyph, template, registration, aligned, inverse)
    for i, stroke in enumerate(paths, 1):
        ET.SubElement(svg, "path", id=f"stroke-{i}", d=commands(stroke))
    ET.indent(svg)
    return (svg, medians) if with_medians else svg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?")
    parser.add_argument("--font", type=Path, help="SVG font path")
    parser.add_argument("--typeface", choices=TYPEFACES)
    parser.add_argument("-c", "--character", help="One character; inferred for 木.svg or U+6728.svg")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--graphics", type=Path, action="append", help="Override template sources")
    mode.add_argument("--guides", type=Path, help="JSON array of ordered stroke polylines")
    parser.add_argument("--ids", type=Path, help="CJKVI or BabelStone IDS file for missing templates")
    parser.add_argument("--color", action="store_true", help="Give each stroke a distinct fill")
    parser.add_argument("-o", "--output", type=Path, help="Default: stdout")
    args = parser.parse_args()
    if args.input and args.font:
        parser.error("Choose either an input SVG or --font")
    char = args.character or (args.input.stem if args.input else "")
    try:
        if re.fullmatch(r"U\+[0-9a-fA-F]{4,6}", char):
            char = chr(int(char[2:], 16))
        if len(char) != 1:
            parser.error("Specify the glyph with --character")
        svg = split(args.input or args.font, char, args.graphics or SOURCES, args.guides,
                    args.ids, typeface=args.typeface)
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
