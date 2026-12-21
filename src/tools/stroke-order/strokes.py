"""Split a filled glyph into ordered stroke outlines using registered templates."""

import argparse
import colorsys
import itertools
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
from ukai import (reviewed_body_groups, reviewed_body_medians, reviewed_cuts,
                  reviewed_perimeter)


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


def arc_costs(arcs, aligned, medians, scale, origin):
    """Score exposed contour arcs against the registered ink and pen path."""
    samples = []
    for start, edges in arcs:
        points = [np.array(start, float)]
        current = points[0]
        for edge in edges:
            if len(edge) == 2:
                a, control, end = current, np.array(edge[0], float), np.array(edge[1], float)
                points.extend((1-t)**2*a + 2*t*(1-t)*control + t*t*end
                              for t in np.linspace(0, 1, 9)[1:])
            elif len(edge) == 3:
                a, c1, c2, end = (current, np.array(edge[0], float),
                                  np.array(edge[1], float), np.array(edge[2], float))
                points.extend((1-t)**3*a + 3*t*(1-t)**2*c1 + 3*t*t*(1-t)*c2 + t**3*end
                              for t in np.linspace(0, 1, 13)[1:])
            else:
                points.append(np.array(edge[-1], float))
            current = points[-1]
        points = np.array(points) * scale + origin
        lengths = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
        along = lengths[-1] * np.linspace(.08, .92, 13)
        samples.append([np.interp(along, lengths, axis) for axis in points.T])
    x, y = np.rint(samples).astype(int).transpose(1, 0, 2).clip(0, SIZE-1)
    costs = []
    for mask, median in zip(aligned, medians, strict=True):
        line = np.ones_like(mask, np.uint8)
        points = np.rint(np.asarray(median) * scale + origin).astype(np.int32)
        cv2.polylines(line, [points], False, 0)
        pen = cv2.distanceTransform(line, cv2.DIST_L2, 3)
        outside = cv2.distanceTransform((~mask).astype(np.uint8), cv2.DIST_L2, 3)
        costs.append((pen[y, x] + 2 * outside[y, x]).mean(axis=1))
    return np.array(costs).T


def contour_marks(contour):
    """Find joins on a font contour, including rounded inward bends."""
    dense, marks, current = [], [], None

    def quad(a, c, b):
        dense.extend((1-t)**2*a + 2*t*(1-t)*c + t*t*b for t in np.linspace(0, 1, 9)[1:])

    def cubic(a, c1, c2, b):
        dense.extend((1-t)**3*a + 3*t*(1-t)**2*c1 + 3*t*t*(1-t)*c2 + t**3*b
                     for t in np.linspace(0, 1, 13)[1:])

    for verb, points in contour:
        if verb == pathops.PathVerb.MOVE:
            current = np.array(points[0], float)
        elif verb == pathops.PathVerb.LINE:
            current = np.array(points[0], float)
        elif verb == pathops.PathVerb.QUAD:
            a = current
            current = np.array(points[1], float)
            quad(a, np.array(points[0], float), current)
        elif verb == pathops.PathVerb.CUBIC:
            a = current
            current = np.array(points[2], float)
            cubic(a, np.array(points[0], float), np.array(points[1], float), current)
        else:
            continue
        dense.append(current.copy())
        marks.append((tuple(current), len(dense)-1))
    if len(dense) < 2:
        return []
    points = np.array(dense)
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    along = np.r_[0, np.cumsum(lengths)]
    total = along[-1]
    window, threshold = 6, 20
    if total < 2 * window:
        return [marks[0][0]]
    unique = marks[:-1] if len(marks) > 1 and marks[0][0] == marks[-1][0] else marks

    def at(distance):
        distance %= total
        return np.array([np.interp(distance, along, points[:, 0]),
                         np.interp(distance, along, points[:, 1])])

    angled, convex = [], []
    for point, index in unique:
        start = at(along[index] - window)
        end = at(along[index] + window)
        u, v = np.array(point) - start, end - np.array(point)
        if np.linalg.norm(u) and np.linalg.norm(v):
            turn = math.degrees(math.atan2(u[0]*v[1]-u[1]*v[0], u @ v))
            if turn < -threshold:
                angled.append((point, turn))
            elif turn > threshold:
                convex.append((point, turn))
    for point in inward_corners(contour):
        if all(math.dist(point, q[0]) > 6 for q in angled):
            angled.append((point, -90))
    angled.sort(key=lambda item: -abs(item[1]))
    kept = []
    for point, turn in angled:
        if all(math.dist(point, q[0]) > 6 for q in kept):
            kept.append((point, turn))
    # Sparse contours such as an unbroken box ring need their outward corners
    # too, so strokes meeting at a smooth corner can own their own side.
    if 2 <= len(kept) <= 4:
        convex.sort(key=lambda item: -abs(item[1]))
        for point, turn in convex:
            if all(math.dist(point, q[0]) > 6 for q in kept):
                kept.append((point, turn))
    position = {point: i for i, (point, _) in enumerate(unique)}
    kept.sort(key=lambda item: position.get(item[0], len(unique)))
    return [point for point, _ in kept] or [unique[0][0]]


def path_guide_score(paths, medians):
    total = 0.0
    for path, median in zip(paths, medians, strict=True):
        hits = sum(path.contains(tuple(q)) for q in median)
        l, bottom, r, top = path.bounds
        mx = [q[0] for q in median]
        my = [q[1] for q in median]
        ix = max(0, min(r, max(mx)) - max(l, min(mx)))
        iy = max(0, min(top, max(my)) - max(bottom, min(my)))
        union = ((r-l)*(top-bottom)
                 + (max(mx)-min(mx))*(max(my)-min(my)) - ix*iy)
        total += hits/len(median) + (ix*iy/union if union > 0 else 0)
    return total


def contour_paths(body, template, aligned, medians, registration, scale, dx, dy, inverse,
                  endcaps=False, char=None, stroke_ids=None):
    """Turn font contour arc_list into whole strokes, using guides only for labels."""
    extra_marks, forced_owners = reviewed_perimeter(char, body) if char else ([], {})
    arc_list, contour_ids = [], []
    for index, contour in enumerate(body.contours):
        parts = list(arcs(contour, set(contour_marks(contour)) | set(extra_marks)))
        if not parts:
            return None
        for start, edges in parts:
            arc_list.append((start, edges))
            contour_ids.append(index)
    n = len(medians)
    if not n <= len(arc_list) <= n * 8:
        return None
    costs = arc_costs(arc_list, aligned, medians, scale, np.array([dx, dy]))
    owners = costs.argmin(axis=1)
    # Every stroke must own exposed boundary ink. Give a missing stroke an arc
    # from a stroke with spares, preferring the least costly reassignment.
    counts = np.bincount(owners, minlength=n)
    while not counts.all():
        best = None
        for arc, current in enumerate(owners):
            if counts[current] <= 1:
                continue
            for owner in range(n):
                if counts[owner]:
                    continue
                loss = costs[arc, owner] - costs[arc, current]
                if best is None or loss < best[0]:
                    best = loss, arc, owner
        if best is None:
            return None
        _, arc, owner = best
        counts[owners[arc]] -= 1
        owners[arc] = owner
        counts[owner] += 1
    if forced_owners and stroke_ids is not None:
        for arc_index, (arc_start, arc_edges) in enumerate(arc_list):
            key = ((round(arc_start[0], 1), round(arc_start[1], 1)),
                   (round(arc_edges[-1][-1][0], 1), round(arc_edges[-1][-1][1], 1)))
            stroke = forced_owners.get(key)
            if stroke is not None and stroke - 1 in stroke_ids:
                owners[arc_index] = stroke_ids.index(stroke - 1)
    preferences = costs.max(axis=1, keepdims=True) - costs
    votes = preferences / np.maximum(preferences.sum(axis=1, keepdims=True), 1e-9)

    def median_fraction(median, point):
        lengths = np.r_[0, np.cumsum(np.linalg.norm(
            np.diff(np.asarray(median, float), axis=0), axis=1))]
        total = max(lengths[-1], 1e-9)
        best = (math.inf, 0.0)
        for k, (a, b) in enumerate(zip(median, median[1:])):
            a, b = np.asarray(a, float), np.asarray(b, float)
            edge = b - a
            span = edge @ edge
            u = 0 if span == 0 else max(0, min(1, ((np.asarray(point, float) - a) @ edge) / span))
            gap = float(np.linalg.norm(np.asarray(point, float) - (a + u * edge)))
            if gap < best[0]:
                best = (gap, (lengths[k] + u * (lengths[k + 1] - lengths[k])) / total)
        return best[1]

    def edge_tangent(origin, edge, incoming=False):
        """Unit tangent at one end of a contour edge."""
        start = np.asarray(origin, float)
        if incoming:
            end = np.asarray(edge[-1], float)
            control = edge[-2] if len(edge) > 1 else origin
            vector = end - np.asarray(control, float)
            if not np.linalg.norm(vector):
                vector = end - start
        else:
            vector = np.asarray(edge[0], float) - start
            if not np.linalg.norm(vector):
                vector = np.asarray(edge[-1], float) - start
        length = np.linalg.norm(vector)
        return vector / length if length > 1e-9 else None

    def tangent_cap(chains, end, following):
        """Cubic terminal cap following the stroke's contour tangents."""
        edges = chains[0][1]
        origin = edges[-2][-1] if len(edges) > 1 else chains[0][0]
        leaving = edge_tangent(origin, edges[-1], incoming=True)
        arriving = edge_tangent(chains[0][0], edges[0])
        if leaving is None or arriving is None:
            return None
        delta = np.asarray(following, float) - np.asarray(end, float)
        determinant = leaving[0] * arriving[1] - leaving[1] * arriving[0]
        if abs(determinant) < 1e-6:
            return None
        reach_end = (delta[0] * arriving[1] - arriving[0] * delta[1]) / determinant
        reach_start = (leaving[0] * delta[1] - leaving[1] * delta[0]) / determinant
        if reach_end <= 0 or reach_start <= 0:
            return None
        # Match Make Me a Hanzi's bridge caps: follow both tangents toward their
        # intersection, but limit each control arm to 30 units.
        reach_end, reach_start = min(reach_end, 30.0), min(reach_start, 30.0)
        first = np.asarray(end, float) + reach_end * leaving
        second = np.asarray(following, float) - reach_start * arriving
        return tuple(first), tuple(second)

    # Tiny bevel arc_list between two junction marks belong to the boundary they
    # continue smoothly; otherwise they form needles or slivers at stroke ends.
    counts = np.bincount(owners, minlength=n)
    by_contour = {}
    for index, contour_id in enumerate(contour_ids):
        by_contour.setdefault(contour_id, []).append(index)
    for indices in by_contour.values():
        if len(indices) < 3:
            continue
        for position, index in enumerate(indices):
            start, edges = arc_list[index]
            length, current = 0.0, np.asarray(start, float)
            for edge in edges:
                for point in edge:
                    following_point = np.asarray(point, float)
                    length += np.linalg.norm(following_point - current)
                    current = following_point
            if length >= 8:
                continue
            previous_index = indices[position - 1]
            next_index = indices[(position + 1) % len(indices)]
            previous_start, previous_edges = arc_list[previous_index]
            next_start, next_edges = arc_list[next_index]
            previous_origin = (previous_edges[-2][-1]
                               if len(previous_edges) > 1 else previous_start)
            current_origin = edges[-2][-1] if len(edges) > 1 else start
            previous_tangent = edge_tangent(previous_origin, previous_edges[-1],
                                            incoming=True)
            start_tangent = edge_tangent(start, edges[0])
            end_tangent = edge_tangent(current_origin, edges[-1], incoming=True)
            next_tangent = edge_tangent(next_start, next_edges[0])
            if any(tangent is None for tangent in
                   (previous_tangent, start_tangent, end_tangent, next_tangent)):
                continue
            previous_dot = float(previous_tangent @ start_tangent)
            next_dot = float(end_tangent @ next_tangent)
            target_owner = (owners[previous_index] if previous_dot >= next_dot
                            else owners[next_index])
            if target_owner != owners[index] and counts[owners[index]] > 1:
                counts[owners[index]] -= 1
                counts[target_owner] += 1
                owners[index] = target_owner

    def join_edges(chains, owner):
        """Close an ordered list of exposed chains with vector bridges or caps."""
        path = pathops.Path()
        pen = path.getPen()
        pen.moveTo(chains[0][0])
        for index, (start, edges) in enumerate(chains):
            following = chains[(index + 1) % len(chains)][0]
            for edge in edges:
                (pen.lineTo, pen.qCurveTo, pen.curveTo)[len(edge) - 1](*edge)
            end = edges[-1][-1]
            if end == following:
                continue
            if len(chains) == 1:
                x, y = end
                u, v = following
                control = ((x+u)/2 + .4*(v-y), (y+v)/2 - .4*(u-x))
                pixel = np.clip(np.rint(np.asarray(control) * scale + [dx, dy]).astype(int),
                                0, SIZE - 1)
                hits = [j for j, mask in enumerate(aligned) if mask[pixel[1], pixel[0]]]
                rounded = False
                if endcaps:
                    median = medians[owner]
                    t1 = median_fraction(median, end)
                    t2 = median_fraction(median, following)
                    terminal = (t1 <= .25 and t2 <= .25) or (t1 >= .75 and t2 >= .75)
                    length = sum(math.dist(a, b) for a, b in zip(median, median[1:]))
                    width = (float(np.count_nonzero(aligned[owner])) / (scale * scale)
                             / max(length, 1e-9)) if length else 0
                    chord = math.dist(end, following)
                    rounded = terminal and chord <= 1.25 * max(width, 1e-9)
                if rounded:
                    # A small terminal gap gets a rounded brush cap.
                    cap = tangent_cap(chains, end, following)
                    if cap is not None:
                        pen.curveTo(*cap, following)
                    else:
                        pen.qCurveTo(((x+u)/2 + (v-y), (y+v)/2 - (u-x)), following)
                elif hits and owner not in hits:
                    # A cap that only lands inside another stroke is a junction bump.
                    pen.lineTo(following)
                else:
                    pen.qCurveTo(control, following)
            else:
                pen.lineTo(following)
        pen.closePath()
        return path

    def build(labels, allow_missing=False):
        paths = []
        for i, median in enumerate(medians):
            starts = [index for index, owner in enumerate(labels) if owner == i]
            if not starts:
                return None
            by_contour = {}
            for index in starts:
                by_contour.setdefault(contour_ids[index], []).append(index)
            keys = list(by_contour)
            arrangements = []
            perms = list(itertools.permutations(keys)) if len(keys) <= 5 else [tuple(keys)]
            count = math.prod(len(by_contour[key]) for key in keys) * len(perms)
            if count > 512:
                arrangements.append(starts)
            else:
                def rotate(position, chosen, order_keys):
                    if position == len(order_keys):
                        arrangements.append([p for part in chosen for p in part])
                        return
                    runs = by_contour[order_keys[position]]
                    for r in range(len(runs)):
                        rotate(position + 1, chosen + [runs[r:] + runs[:r]], order_keys)

                for order_keys in perms:
                    rotate(0, [], order_keys)
            ordered_arrangements = sorted(arrangements, key=lambda arr: sum(
                math.dist(arc_list[a][1][-1][-1], arc_list[b][0])
                for a, b in zip(arr, arr[1:] + arr[:1])))
            chosen, best_score = None, -1
            for arrangement in ordered_arrangements:
                # Merge contiguous arc_list before deciding between a straight bridge
                # and a rounded terminal cap.
                chains, chain_contours, last_end = [], [], None
                for index in arrangement:
                    start, edges = arc_list[index]
                    if (chains and last_end == start
                            and chain_contours[-1] == contour_ids[index]):
                        chains[-1][1].extend(edges)
                    else:
                        chains.append([start, list(edges)])
                        chain_contours.append(contour_ids[index])
                    last_end = edges[-1][-1]
                if (len(chains) > 1 and last_end == chains[0][0]
                        and chain_contours[-1] == chain_contours[0]):
                    last = chains.pop()
                    chain_contours.pop()
                    chains[0][0] = last[0]
                    chains[0][1] = last[1] + chains[0][1]
                try:
                    path = join_edges(chains, i)
                    if path.area <= 0 or path.clockwise:
                        continue
                    clipped = pathops.op(path, body, pathops.PathOp.INTERSECTION)
                    if not clipped.area or len(list(clipped.contours)) != 1:
                        continue
                    candidate = clipped if abs(clipped.area - path.area) > .01 else path
                    if len(list(candidate.contours)) != 1:
                        continue
                    hits = sum(candidate.contains(tuple(q)) for q in median)
                    l, bottom, r, top = candidate.bounds
                    mx = [q[0] for q in median]
                    my = [q[1] for q in median]
                    ix = max(0, min(r, max(mx)) - max(l, min(mx)))
                    iy = max(0, min(top, max(my)) - max(bottom, min(my)))
                    union_area = ((r-l)*(top-bottom)
                                  + (max(mx)-min(mx))*(max(my)-min(my)) - ix*iy)
                    box_iou = ix*iy/union_area if union_area > 0 else 0
                    fill = candidate.area / max((r-l)*(top-bottom), 1e-6)
                    score = hits/len(median) + box_iou + min(fill, .6)
                    if score > best_score:
                        chosen, best_score = candidate, score
                    if hits == len(median) and box_iou > .5:
                        break
                except pathops.PathOpsError:
                    continue
            if chosen is None or best_score < .35:
                return None
            paths.append(chosen)
        try:
            covered = union(paths)
            difference = pathops.op(body, covered, pathops.PathOp.XOR)
            if difference.area <= .05:
                return paths
            missing = pathops.op(body, covered, pathops.PathOp.DIFFERENCE)
            if not allow_missing or missing.area > min(.01 * body.area, 2000):
                return None
            # Rounded cap heuristics can leave small slivers at three-way
            # junctions. Return them to a touching stroke without altering the
            # exposed font contour.
            for piece in ink_regions(missing) or [missing]:
                centroid = np.mean(piece.points, axis=0)
                order_by_distance = sorted(range(n), key=lambda i: min(
                    math.dist(centroid, q) for q in medians[i]))
                for owner in order_by_distance:
                    joined = pathops.op(paths[owner], piece, pathops.PathOp.UNION)
                    if joined.area and len(list(joined.contours)) == 1:
                        paths[owner] = joined
                        break
                else:
                    return None
            difference = pathops.op(body, union(paths), pathops.PathOp.XOR)
            if difference.area > .001 * body.area or difference.area > .05:
                return None
        except pathops.PathOpsError:
            return None
        return paths

    def score_candidate(candidate):
        hits = sum(path.contains(tuple(point))
                   for path, median in zip(candidate, medians, strict=True)
                   for point in median)
        overlap = sum(path.area for path in candidate) - union(candidate).area
        return hits, -overlap, path_guide_score(candidate, medians)

    ranks = np.argsort(-votes, axis=1)
    margin = [votes[i, ranks[i, 0]] - votes[i, ranks[i, 1]] for i in range(len(arc_list))]
    candidates = sorted(range(len(arc_list)), key=lambda i: margin[i])[:8]

    result = build(owners)
    if result is not None:
        return result
    filled = build(owners, allow_missing=True)

    def prefer(paths):
        if filled is None:
            return paths
        return filled if score_candidate(filled) > score_candidate(paths) else paths

    # Repair only the least certain arc_list, preferring the result closest to the
    # established template cut so uncertain guide regions cannot take over.
    if n > 12 or not arc_list:
        return filled
    old = vector_cuts(body, template, registration, aligned, inverse)

    def similarity(paths):
        total = 0
        for path, reference in zip(paths, old, strict=True):
            try:
                intersection = pathops.op(path, reference, pathops.PathOp.INTERSECTION).area
                combined = pathops.op(path, reference, pathops.PathOp.UNION).area
            except pathops.PathOpsError:
                return 0
            total += intersection / max(combined, 1e-6)
        return total

    best = None
    for i in candidates:
        for owner in ranks[i, 1:4]:
            if owner == owners[i]:
                continue
            trial = owners.copy()
            trial[i] = owner
            paths = build(trial)
            if paths is not None:
                key = (*score_candidate(paths), similarity(paths),
                       -(votes[i, owners[i]] - votes[i, owner]))
                if best is None or key > best[0]:
                    best = key, paths
    if best:
        return prefer(best[1])
    if n <= 12:
        # Two neighboring arc_list often need to trade owners together around a
        # fused junction. Search only the least certain arc_list and alternatives.
        fallback = None
        for position, i in enumerate(candidates[:8]):
            for j in candidates[position+1:8]:
                for oi in ranks[i, 1:5]:
                    if oi == owners[i]:
                        continue
                    for oj in ranks[j, 1:5]:
                        if oj == owners[j]:
                            continue
                        trial = owners.copy()
                        trial[i], trial[j] = oi, oj
                        loss = (votes[i, owners[i]] + votes[j, owners[j]]
                                - votes[i, oi] - votes[j, oj])
                        paths = build(trial)
                        if paths is not None:
                            key = (*score_candidate(paths), similarity(paths), -loss)
                            if best is None or key > best[0]:
                                best = key, paths
        if best:
            return prefer(best[1])
        # Only when no exact cut exists, admit trials with a tiny cap gap.
        for position, i in enumerate(candidates[:4]):
            for j in candidates[position+1:4]:
                for oi in ranks[i, 1:5]:
                    if oi == owners[i]:
                        continue
                    for oj in ranks[j, 1:5]:
                        if oj == owners[j]:
                            continue
                        trial = owners.copy()
                        trial[i], trial[j] = oi, oj
                        paths = build(trial)
                        if paths is None:
                            paths = build(trial, allow_missing=True)
                        if paths is None:
                            continue
                        loss = (votes[i, owners[i]] + votes[j, owners[j]]
                                - votes[i, oi] - votes[j, oj])
                        key = (*score_candidate(paths), similarity(paths), -loss)
                        if fallback is None or key > fallback[0]:
                            fallback = key, paths
        if fallback:
            return prefer(fallback[1])
    # If the ownership is already sound, close tiny cap gaps instead.
    return filled

def snap_median(median, path, scale, dx, dy):
    """Move guide points inside a stroke, preferring its thick interior."""
    mask = raster(path.transform(scale, 0, 0, scale, dx, dy)) > 0
    if not mask.any():
        return median
    _, labels = cv2.distanceTransformWithLabels(
        (~mask).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    depth = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    ys, xs = np.nonzero(mask)
    lookup = np.zeros((labels.max() + 1, 2), np.float32)
    lookup[labels[ys, xs]] = np.column_stack((xs, ys))
    moved = []
    for point in median:
        pixel = np.clip(np.rint(np.asarray(point) * scale + [dx, dy]).astype(int),
                        0, SIZE - 1)
        if mask[pixel[1], pixel[0]] and path.contains(
                (float(point[0]), float(point[1]))):
            moved.append(point)
            continue
        if mask[pixel[1], pixel[0]]:
            x, y = int(pixel[0]), int(pixel[1])
        else:
            x, y = lookup[labels[pixel[1], pixel[0]]].astype(int)
        # Move an exterior point into the thick interior of its own stroke.
        left, top = max(0, x-30), max(0, y-30)
        patch = depth[top:min(SIZE, y+31), left:min(SIZE, x+31)]
        rows, cols = np.nonzero(patch)
        result = None
        if len(rows):
            score = patch[rows, cols] - .15 * np.hypot(cols+left-x, rows+top-y)
            for best in np.argsort(-score)[:64]:
                xx, yy = int(cols[best]) + left, int(rows[best]) + top
                candidate = [int(round((xx - dx) / scale)), int(round((yy - dy) / scale))]
                if path.contains((candidate[0], candidate[1])):
                    result = candidate
                    break
        if result is None:
            result = [int(round((x - dx) / scale)), int(round((y - dy) / scale))]
        moved.append(result)
    return moved


def ensure_median(median, path, scale, dx, dy):
    """Keep the brush trajectory intersecting its stroke for the verifier."""
    points = [tuple(q) for q in median]
    length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
    if length >= .01 and (any(path.contains(q) for q in points) or any(
            path.contains(((a[0]+b[0])/2, (a[1]+b[1])/2))
            for a, b in zip(points, points[1:]))):
        return median
    mask = raster(path.transform(scale, 0, 0, scale, dx, dy)) > 0
    interior = cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    ys, xs = np.nonzero(interior)
    if len(xs) < 2:
        ys, xs = np.nonzero(mask)
    if len(xs) < 2:
        return median
    pixels = np.column_stack((xs, ys)).astype(float)
    centre = pixels.mean(axis=0)
    _, vectors = np.linalg.eigh(np.cov((pixels - centre).T))
    axis = vectors[:, -1]
    projection = (pixels - centre) @ axis
    first, last = pixels[projection.argmin()], pixels[projection.argmax()]
    direction = (np.asarray(points[-1], float) - np.asarray(points[0], float)) @ axis
    if direction < 0:
        first, last = last, first
    return [[int(round((p[0] - dx) / scale)), int(round((p[1] - dy) / scale))]
            for p in (first, last)]


def min_cost_assignment(costs):
    """Rectangular Hungarian matching of each stroke row to one slot column."""
    n, m = costs.shape
    u, v = np.zeros(n + 1), np.zeros(m + 1)
    p, way = np.zeros(m + 1, dtype=int), np.zeros(m + 1, dtype=int)
    for row in range(1, n + 1):
        p[0] = row
        column = 0
        minv = np.full(m + 1, np.inf)
        used = np.zeros(m + 1, bool)
        while True:
            used[column] = True
            i0 = p[column]
            delta, next_column = np.inf, 0
            for j in range(1, m + 1):
                if used[j]:
                    continue
                cur = costs[i0 - 1, j - 1] - u[i0] - v[j]
                if cur < minv[j]:
                    minv[j], way[j] = cur, column
                if minv[j] < delta:
                    delta, next_column = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            column = next_column
            if p[column] == 0:
                break
        while True:
            previous = way[column]
            p[column] = p[previous]
            column = previous
            if column == 0:
                break
    result = np.full(n, -1, int)
    for column in range(1, m + 1):
        if p[column]:
            result[p[column] - 1] = column - 1
    return result


def ink_distance(medians, target, scale, dx, dy):
    """Mean distance from guide points to the body's font ink."""
    ink = raster(target) > 0
    distance = cv2.distanceTransform((~ink).astype(np.uint8), cv2.DIST_L2, 3)
    total, count = 0.0, 0
    for median in medians:
        pixels = np.rint(np.asarray(median) * scale + [dx, dy]).astype(int)
        pixels = np.clip(pixels, 0, SIZE - 1)
        total += distance[pixels[:, 1], pixels[:, 0]].sum()
        count += len(pixels)
    return total / max(count, 1)


def contour_strokes(record, template, char=None, endcaps=False):
    """Reconstruct UKai strokes from its original outline, falling back on ambiguity."""
    d, ascent, _ = record
    glyph = pathops.simplify(outline(d).transform(1, 0, 0, -1, 0, ascent))
    bodies = ink_regions(glyph)
    global_fit = None
    if len(bodies) <= 1:
        groups = [(glyph, list(range(len(template))))]
    else:
        try:
            bodies = [body for body in bodies if body.area >= 4]
            target, scale, dx, dy, inverse = raster_frame(glyph)
            _, aligned, registration = fit(template, target)
            medians = brush_paths(template, registration, scale, dx, dy)
            global_fit = (scale, dx, dy, aligned, medians)
            # Assign each guide stroke to the nearest isolated font region,
            # then fill any empty region by moving a stroke from an overfull one.
            masks, fields, median_pixels = [], [], []
            for body in bodies:
                mask = raster(body.transform(scale, 0, 0, scale, dx, dy)) > 0
                masks.append(mask)
                fields.append(cv2.distanceTransform((~mask).astype(np.uint8),
                                                   cv2.DIST_L2, 3))
            for median in medians:
                pixels = np.rint(np.asarray(median) * scale + [dx, dy]).astype(int)
                median_pixels.append(np.clip(pixels, 0, SIZE - 1))
            costs = np.zeros((len(template), len(bodies)))
            for i, pixels in enumerate(median_pixels):
                for j, field in enumerate(fields):
                    costs[i, j] = field[pixels[:, 1], pixels[:, 0]].mean()
            largest = max(body.area for body in bodies)
            limits = [1 if body.area < .1 * largest else len(template) for body in bodies]
            if sum(limits) < len(template):
                limits = [len(template)] * len(bodies)
            slot_bodies, columns = [], []
            for j, limit in enumerate(limits):
                slot_bodies.append(j)
                columns.append(costs[:, j] - 1e6)  # every body needs a stroke
                for _ in range(limit - 1):
                    slot_bodies.append(j)
                    columns.append(costs[:, j])
            assignment = min_cost_assignment(np.column_stack(columns))
            groups = [[] for _ in bodies]
            for i, slot in enumerate(assignment):
                groups[slot_bodies[slot]].append(i)
            groups = [(body, ids) for body, ids in zip(bodies, groups) if ids]
            # Compare component-box grouping with the global-region assignment
            # by how well local guides land on each body's ink.
            try:
                matched = matched_regions(glyph, template)
            except (ValueError, IndexError, pathops.PathOpsError):
                matched = []
            matched_groups = None
            if (matched and len(matched) == len(bodies)
                    and sorted(i for _, ids in matched for i in ids)
                    == list(range(len(template)))):
                slots = {}
                for j, body in enumerate(bodies):
                    slots.setdefault(tuple(round(v, 2) for v in body.bounds), []).append(j)
                mapped = [None] * len(bodies)
                for body, ids in matched:
                    key = tuple(round(v, 2) for v in body.bounds)
                    if not slots.get(key):
                        mapped = None
                        break
                    j = slots[key].pop()
                    mapped[j] = (bodies[j], sorted(ids))
                if mapped and all(mapped):
                    matched_groups = mapped
            if matched_groups is not None:
                def group_error(candidate):
                    total = 0.0
                    for body, ids in candidate:
                        local_strokes = [template[i] for i in ids]
                        bt, bk, bdx, bdy, _ = raster_frame(body)
                        _, _, breg = fit(local_strokes, bt)
                        raw = brush_paths(local_strokes, breg, bk, bdx, bdy)
                        total += ink_distance(raw, bt, bk, bdx, bdy)
                    return total
                if group_error(matched_groups) < group_error(groups):
                    groups = matched_groups
        except (ValueError, IndexError):
            return None
    overrides = reviewed_body_groups(char) if char else None
    if overrides:
        updated = []
        for body, ids in groups:
            key = tuple(int(round(v)) for v in body.bounds)
            updated.append((body, overrides[key]) if key in overrides else (body, ids))
        if sorted(i for _, ids in updated for i in ids) != list(range(len(template))):
            return None
        groups = updated
    pieces = [[] for _ in range(len(template))]
    try:
        for body, indices in groups:
            target, scale, dx, dy, inverse = raster_frame(body)
            if len(indices) == 1:
                stroke, median = cut_region(body, [template[indices[0]]])[0]
                path = outline(stroke)
                median = snap_median(median, path, scale, dx, dy)
                median = ensure_median(median, path, scale, dx, dy)
                pieces[indices[0]].append((path, median, scale, dx, dy))
                continue
            local = [template[i] for i in indices]
            reviewed = reviewed_body_medians(char, body) if char else None
            if reviewed is not None:
                medians = reviewed
                aligned = [np.ones((SIZE, SIZE), bool)] * len(local)
            else:
                _, aligned, registration = fit(local, target)
                raw_medians = brush_paths(local, registration, scale, dx, dy)
                if global_fit is not None:
                    gscale, gdx, gdy, global_aligned, global_medians = global_fit
                    candidates = [global_medians[i] for i in indices]
                    if ink_distance(candidates, target, scale, dx, dy) + 4 < ink_distance(
                            raw_medians, target, scale, dx, dy):
                        ys, xs = np.indices((SIZE, SIZE),
                                            np.float32)
                        gx = (xs - dx) / scale * gscale + gdx
                        gy = (ys - dy) / scale * gscale + gdy
                        aligned = [cv2.remap(global_aligned[i].astype(np.uint8),
                                             gx, gy, cv2.INTER_NEAREST,
                                             borderValue=0) > 0 for i in indices]
                        raw_medians = candidates
                medians = [snap_median(median, body, scale, dx, dy)
                           for median in raw_medians]
            paths = contour_paths(body, local, aligned, medians, registration,
                                  scale, dx, dy, inverse, endcaps, char, indices)
            if reviewed is None:
                adjusted_masks = [mask.copy() for mask in aligned]
                adjusted = [list(points) for points in raw_medians]
                realign_guides(target, adjusted_masks, adjusted,
                                           scale, dx, dy)
                adjusted = [snap_median(median, body, scale, dx, dy)
                            for median in adjusted]
                alt = contour_paths(body, local, adjusted_masks, adjusted, registration,
                                    scale, dx, dy, inverse, endcaps, char, indices)
                if alt is not None and (paths is None or
                                        path_guide_score(alt, adjusted)
                                        > path_guide_score(paths, medians)):
                    paths, medians = alt, adjusted
            if paths is None:
                return None
            for index, path, median in zip(indices, paths, medians, strict=True):
                median = snap_median(median, path, scale, dx, dy)
                median = ensure_median(median, path, scale, dx, dy)
                pieces[index].append((path, median, scale, dx, dy))
    except (pathops.PathOpsError, IndexError, ValueError):
        return None
    result = [None] * len(template)
    for index, items in enumerate(pieces):
        if not items:
            return None
        if len(items) == 1:
            path, median, scale, dx, dy = items[0]
        else:
            parts = []
            for path, median, _, _, _ in items:
                points = [list(q) for q in median]
                axis = (np.asarray(global_fit[4][index][-1], float)
                        - np.asarray(global_fit[4][index][0], float))
                if np.dot(np.asarray(points[-1], float) - np.asarray(points[0], float),
                          axis) < 0:
                    points.reverse()
                order = np.mean(np.dot(np.asarray(points, float), axis))
                parts.append((order, path, points))
            parts.sort(key=lambda item: item[0])
            path = union([item[1] for item in parts])
            if len(list(path.contours)) != 1:
                return None
            median = []
            for item in parts:
                for point in item[2]:
                    if not median or point != median[-1]:
                        median.append(point)
            _, scale, dx, dy = items[0][1:]
            if not any(path.contains(tuple(q)) for q in median):
                median = ensure_median(median, path, scale, dx, dy)
        result[index] = (commands(path), median)
    if any(pair is None for pair in result):
        return None
    return result


def font_chars(path):
    chars = set()
    for _, node in iterparse(path):
        if node.tag.split("}")[-1] == "glyph" and node.get("d", "").strip():
            chars.add(node.get("unicode"))
        node.clear()
    return chars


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
        from animate import single_mincho
        pairs, source = single_mincho(char, template)
        pairs = [(commands(outline(d).transform(1, 0, 0, -1, 0, 900)),
                  [(x, 900-y) for x, y in m]) for d, m in pairs]
        viewbox, method = "0 0 1024 1024", "skeleton"
    else:
        if template is None:
            from animate import single_mincho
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
