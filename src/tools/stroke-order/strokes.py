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

from animate import IDS, brush_radius, component_builder, decompositions
from dictionary_data import DEFAULTS
from graphics import SOURCES as CHECKOUTS, outline
from sans import native_strokes
from ukai import (CUTS, reviewed_body_groups, reviewed_body_medians,
                  reviewed_cuts, reviewed_perimeter)


DATA = Path(__file__).resolve().parent / "data"
NOTO = DATA / "noto-sans-tc-regular.svg"
TYPEFACES = ("ukai", "mincho", "noto-sans-tc")
UKAI = DATA / DEFAULTS["font"]
SOURCES = [p if p.exists() else DATA / DEFAULTS[key]
           for p, key in zip(CHECKOUTS, ("hanzi", "hans", "hant"), strict=True)]
IDS_FILES = tuple(dict.fromkeys((DATA / DEFAULTS["ids"], DATA / DEFAULTS["babelstone_ids"], IDS)))
SIZE = 512
PAD = 16
# A stroke holding under this fraction of its guide's expected ink is treated
# as a sliver; under half that no contour reconstruction is trusted at all.
SLIVER_RATIO = .2
SEVERE_SLIVER = .1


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


def demons_flow(ink, combined):
    """Smooth displacement field aligning composed component guides to ink."""
    I = cv2.GaussianBlur((ink > 0).astype(np.float32), (0, 0), 1)
    C = cv2.GaussianBlur((combined > 0).astype(np.float32), (0, 0), 1)
    levels, iterations = 5, 45
    pyramids_i, pyramids_c = [I], [C]
    for _ in range(levels - 1):
        pyramids_i.append(cv2.resize(
            pyramids_i[-1], (pyramids_i[-1].shape[1] // 2, pyramids_i[-1].shape[0] // 2),
            interpolation=cv2.INTER_AREA))
        pyramids_c.append(cv2.resize(
            pyramids_c[-1], (pyramids_c[-1].shape[1] // 2, pyramids_c[-1].shape[0] // 2),
            interpolation=cv2.INTER_AREA))
    flow = None
    for level in range(levels - 1, -1, -1):
        target, source = pyramids_i[level], pyramids_c[level]
        height, width = target.shape
        if flow is None:
            flow = np.zeros((height, width, 2), np.float32)
        else:
            flow = cv2.resize(flow, (width, height), interpolation=cv2.INTER_LINEAR)
            flow[..., 0] *= 2
            flow[..., 1] *= 2
        grid = np.indices((height, width), dtype=np.float32)[::-1].transpose(1, 2, 0)
        for _ in range(iterations):
            warped = cv2.remap(source, grid + flow, None, cv2.INTER_LINEAR)
            gx = cv2.Sobel(warped, cv2.CV_32F, 1, 0, ksize=3) / 8
            gy = cv2.Sobel(warped, cv2.CV_32F, 0, 1, ksize=3) / 8
            diff = target - warped
            denominator = gx * gx + gy * gy + 2 * diff * diff + .02
            ux, uy = diff * gx / denominator, diff * gy / denominator
            magnitude = np.hypot(ux, uy)
            limit = 2.0 if level else 1.5
            scale = np.minimum(1, limit / np.maximum(magnitude, 1e-6))
            flow[..., 0] += cv2.GaussianBlur(ux * scale, (0, 0), 6)
            flow[..., 1] += cv2.GaussianBlur(uy * scale, (0, 0), 6)
    return np.clip(flow, -64, 64)


def fit(strokes, target, *, registration="farneback", max_flow=32):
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
    if registration == "demons":
        flow = demons_flow(ink, combined)
    else:
        flow = np.clip(cv2.calcOpticalFlowFarneback(
            ink, combined, None, .5, 4, 35, 5, 7, 1.5, 0),
            -max_flow, max_flow)
    grid = np.indices(ink.shape, dtype=np.float32)[::-1].transpose(1, 2, 0)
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
    # neighbouring mask cut. Compare each replaced stroke with its fallback so
    # PathOps never has to subtract a union containing the candidate itself.
    for i, prior in enumerate(rough):
        if result[i] is prior:
            continue
        try:
            lost = pathops.op(prior, result[i], pathops.PathOp.DIFFERENCE)
            for j, other in enumerate(result):
                if j == i or not lost.area:
                    continue
                lost = pathops.op(lost, other, pathops.PathOp.DIFFERENCE)
            if lost.area:
                result[i] = pathops.op(result[i], lost, pathops.PathOp.UNION)
        except pathops.PathOpsError:
            pass
    return result


def commands(path):
    pen = SVGPathPen(None, ntos=lambda n: str(round(n, 5)))
    path.draw(pen)
    return pen.getCommands()


def single_contour(path):
    """Join a ring's counters to its outer contour through zero-width bridges.

    For a single connected stroke such as 〇, the glyph outline has an outer
    contour and a counter. Connecting each hole to the outer contour at one
    repeated vertex keeps the filled area (and even-odd/nonzero winding) while
    making the stroke a single contour, as required for all final strokes.
    """
    if len(list(path.contours)) <= 1:
        return path
    components = ink_regions(path)
    if len(components) != 1:
        return path
    contours = list(components[0].contours)
    if len(contours) <= 1:
        return path
    outer = max(contours, key=lambda contour: contour.area)
    holes = [contour for contour in contours if contour is not outer]

    def draw_contour(pen, contour):
        start, current = None, None
        for verb, points in contour:
            if verb == PathVerb.MOVE:
                start = current = points[0]
            elif verb == PathVerb.LINE:
                pen.lineTo(*points)
                current = points[-1]
            elif verb == PathVerb.QUAD:
                pen.qCurveTo(*points)
                current = points[-1]
            elif verb == PathVerb.CUBIC:
                pen.curveTo(*points)
                current = points[-1]
            elif verb == PathVerb.CLOSE and start is not None and current != start:
                pen.lineTo(start)
                current = start
        return start, current

    result = pathops.Path()
    pen = result.getPen()
    start = next(points[0] for verb, points in outer if verb == PathVerb.MOVE)
    pen.moveTo(start)
    _, current = draw_contour(pen, outer)
    if current is not None and current != start:
        pen.lineTo(start)
    for hole in holes:
        hole_start, hole_end = None, None
        for verb, points in hole:
            if verb == PathVerb.MOVE:
                hole_start = points[0]
                break
        if hole_start is None:
            continue
        pen.lineTo(hole_start)
        hole_start, hole_end = draw_contour(pen, hole)
        if hole_end is not None and hole_end != hole_start:
            pen.lineTo(hole_start)
        pen.lineTo(start)
    pen.closePath()
    return result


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


def match_boxes(bodies, glyph, guides, combined, groups, stroke_holes=None):
    """Match guide groups by relative extent, allowing components to merge."""
    def boxes(parts, whole):
        left, top, right, bottom = whole.bounds
        scale = [right-left, bottom-top] * 2
        return (np.array([p.bounds for p in parts]) - [left, top]*2) / scale

    target = boxes(bodies, glyph)
    source = boxes(guides, combined)
    target_centers = (target[:, :2] + target[:, 2:]) / 2
    source_centers = (source[:, :2] + source[:, 2:]) / 2
    body_holes = np.array([max(0, len(list(body.contours)) - 1) for body in bodies])
    stroke_holes = stroke_holes or [0] * len(guides)

    def merge_proposals(items, count, seen, budget):
        if len(items) == count:
            key = tuple(sorted(tuple(sorted(group)) for group in items))
            if key not in seen:
                seen.add(key)
                budget[0] -= 1
                yield [list(group) for group in items]
            return
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                budget = budget if budget[0] > 0 else [0]
                if budget[0] <= 0:
                    return
                merged = sorted(list(items[i]) + list(items[j]))
                remaining = [list(group) for position, group in enumerate(items)
                             if position not in (i, j)] + [merged]
                yield from merge_proposals(remaining, count, seen, budget)

    def proposals():
        if len(groups) == len(bodies):
            yield [list(group) for group in groups]
        elif len(groups) < len(bodies):
            # A terminal hook can be separate in UKai but joined in the guide.
            for group in groups:
                if len(group) > 1:
                    for i in group:
                        yield [g for g in groups if g is not group] + [
                            [j for j in group if j != i], [i]]
        elif len(groups) <= 10 and len(groups) - len(bodies) <= 3:
            # A fused font component can join two or more guide components
            # (e.g. 冖 and 土 in 亴); merge arbitrary pairs, not only dots.
            yield from merge_proposals(groups, len(bodies), set(), [500])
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
        if len(partition) != len(bodies):
            continue
        reference = np.array([source_centers[group].mean(axis=0)
                              for group in partition])
        distances = np.linalg.norm(reference[:, None] - target_centers, axis=2)
        holes = np.array([max([stroke_holes[i] for i in group], default=0)
                          for group in partition])
        costs = distances + .5 * np.abs(holes[:, None] - body_holes[None, :])
        # Match boxes one-to-one: similar small components (e.g. the dots of
        # 䜌 in 圝) would otherwise all choose the same nearest body.
        match = min_cost_assignment(costs)
        rows = np.arange(len(partition))
        if len(set(match)) != len(bodies):
            continue
        center_errors = distances[rows, match]
        total = costs[rows, match].sum()
        if center_errors.max() <= .35 and total < score:
            best = [(bodies[j], group) for j, group in zip(match, partition)]
            score = total
    if best and len(groups) > len(bodies):
        # A detached guide stroke (the dot of 广 in 䆲) can have a real
        # attachment in the font. Separate it before aligning the other guides.
        for pair in reversed(best):
            body, merged = pair
            if len(merged) == 1:
                continue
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
                    best[best.index(pair):best.index(pair) + 1] = [
                        (dot, [i]), (rest, [j for j in merged if j != i])]
                    return best
    return best


def matched_regions(glyph, template):
    """Pair isolated ink with matching guide groups before local registration."""
    bodies = [body for body in ink_regions(glyph) if body.area >= 4]
    if not 1 < len(bodies) <= len(template):
        return []
    guides = [outline(d).transform(1, 0, 0, -1, 0, 0) for d, _ in template]
    combined = union(guides)
    regions = ink_regions(combined)
    if not regions or abs(len(regions) - len(bodies)) > 3:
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
    if not all(groups):
        return []
    region_holes = [max(0, len(list(region.contours)) - 1) for region in regions]
    stroke_holes = [0] * len(guides)
    for j, group in enumerate(groups):
        for i in group:
            stroke_holes[i] = region_holes[j]
    return match_boxes(bodies, glyph, guides, combined, groups, stroke_holes)


def clip_to_glyph(pairs, glyph):
    """Restrict every stroke to the font's own ink.

    Arc ownership can hand a counter's arcs to the strokes inside it (焑's
    門), which would paint ink the glyph does not have. Clipping only ever
    keeps geometry from the glyph; a stroke that cannot stay one filled
    contour rejects the whole candidate.
    """
    result = []
    for data, median in pairs:
        path = outline(data)
        try:
            if pathops.op(path, glyph, pathops.PathOp.DIFFERENCE).area > .01:
                path = pathops.op(path, glyph, pathops.PathOp.INTERSECTION)
        except pathops.PathOpsError:
            return None
        path = single_contour(path)
        if path.area <= 0 or len(list(path.contours)) != 1:
            return None
        result.append((commands(path), median))
    return result


def needle_flaps(path, width=3.0, min_arc=25.0):
    """Count long, thin boundary flaps.

    A flap is a stretch of boundary whose two sides are closer than ``width``
    while the arc between them is long and encloses almost no area - the
    signature of an ownership wedge, not of a brush stroke (UKai strokes are
    much wider). Pairs sharing an arc are counted once.
    """
    points = np.asarray(path.points, float)
    n = len(points)
    if n < 6:
        return 0
    distances = np.linalg.norm(points[:, None] - points[None, :], axis=2)
    cross = points[:, 0] * np.roll(points[:, 1], -1) - np.roll(points[:, 0], -1) * points[:, 1]
    edges = np.linalg.norm(np.diff(np.vstack((points, points[:1])), axis=0), axis=1)
    starts = np.concatenate([[0], np.cumsum(edges)])
    spans = np.concatenate([[0], np.cumsum(cross)])
    i, j = np.triu_indices(n, 2)
    keep = ~((i == 0) & (j == n - 1))
    i, j = i[keep], j[keep]
    length = starts[j] - starts[i]
    area = np.abs(spans[j] - spans[i]
                  + points[j, 0] * points[i, 1] - points[j, 1] * points[i, 0]) / 2
    gap = distances[i, j]
    found = (gap <= width) & (length >= min_arc) & (area <= gap * length * .35)
    order = np.argsort(-area[found])
    accepted = 0
    used = []
    for index in order:
        a, b = int(i[found][index]), int(j[found][index])
        if any(a < end and start < b for start, end in used):
            continue
        used.append((a, b))
        accepted += 1
    return accepted


def template_defects(pairs, template, glyph):
    """Rank template fallback cuts: broken strokes, slivers, then coverage.

    Coverage is measured on rasters: PathOps areas are unreliable for
    compound paths with counters and single-contour bridges.
    """
    paths = [outline(data) for data, _ in pairs]
    invalid = sum(path.area <= 0 or len(list(path.contours)) != 1
                  for path in paths)
    target, scale, dx, dy, _ = raster_frame(glyph)
    ink = raster(target) > 0
    masks = [raster(path.transform(scale, 0, 0, scale, dx, dy)) > 0
             for path in paths]
    covered = np.logical_or.reduce(masks) if masks else np.zeros_like(ink)
    pixels = max(int(ink.sum()), 1)
    missing = int((ink & ~covered).sum()) / pixels
    extra = int((covered & ~ink).sum()) / pixels
    overlap = max(0, sum(int(mask.sum()) for mask in masks)
                  - int(covered.sum())) / pixels
    expected = expected_stroke_areas(template, glyph.area)
    # A candidate with fewer strokes than guides is ranked as a sliver.
    ratios = [path.area / want for path, want in zip(paths, expected)]
    ratios += [0.0] * (len(expected) - len(ratios))
    # Lost ink over 1% is worse than a flap; below that, prefer smooth cuts.
    flaps = sum(needle_flaps(path) for path in paths)
    # Strokes holding under half their expected ink are suspicious even above
    # the sliver threshold; prefer cuts with evenly distributed ownership.
    low = sum(max(0.0, .5 - ratio) ** 2 for ratio in ratios)
    return (invalid, sum(ratio < SLIVER_RATIO for ratio in ratios),
            int(missing > .01), sliver_defect(ratios), low, flaps, missing,
            3 * missing + extra, overlap)


def rebalance_template_cuts(pairs, template, glyph):
    """Give a sliver stroke back ink that a neighbouring stroke swallowed.

    Ownership errors in a fused body (嶴's 米) leave one stroke as a speck
    while its neighbour covers the guide's whole region. Ink is only moved
    between strokes, so the union of the cut never changes, and a move is
    accepted only when the sliver improves and no new sliver appears.
    """
    paths = [outline(data) for data, _ in pairs]
    medians = [list(median) for _, median in pairs]
    expected = expected_stroke_areas(template, glyph.area)
    ratios = [path.area / want for path, want in zip(paths, expected)]
    if all(ratio >= SLIVER_RATIO for ratio in ratios):
        return pairs
    target, scale, dx, dy, inverse = raster_frame(glyph)
    try:
        _, _, registration = fit(template, target, max_flow=48)
    except (ValueError, IndexError, pathops.PathOpsError):
        return pairs
    sx, sy, tx, ty, _ = registration
    unit, _, _, _, x, y = inverse
    guides = [outline(data).transform(sx * unit, 0, 0, -sy * unit,
                                     tx * unit + x, ty * unit + y)
              for data, _ in template]
    changed = False
    # Fix the worst sliver first; each move changes the ratios.
    for _ in range(8):
        order = sorted(range(len(ratios)), key=lambda i: ratios[i])
        best = None
        for i in order:
            if ratios[i] >= SLIVER_RATIO:
                break
            for j, donor in enumerate(paths):
                if j == i or ratios[j] <= 1:
                    continue
                try:
                    move = pathops.op(donor, guides[i], pathops.PathOp.INTERSECTION)
                except pathops.PathOpsError:
                    continue
                # Only the piece that joins the sliver can be a contiguous
                # stroke; a guide region may also overlap the donor elsewhere.
                for piece in sorted(split_path_components(move),
                                    key=lambda part: -part.area):
                    if piece.area < .25 * (expected[i] - paths[i].area):
                        break
                    try:
                        grown = pathops.op(paths[i], piece, pathops.PathOp.UNION)
                        left = pathops.op(donor, piece, pathops.PathOp.DIFFERENCE)
                    except pathops.PathOpsError:
                        continue
                    if (left.area <= 0 or len(list(grown.contours)) != 1
                            or len(list(left.contours)) != 1
                            or len(ink_regions(grown)) != 1):
                        # The stray ink is not adjacent to its guide region:
                        # try a swap, handing the stray back to the donor.
                        try:
                            swapped = pathops.op(left, paths[i],
                                                 pathops.PathOp.UNION)
                        except pathops.PathOpsError:
                            continue
                        if (len(list(piece.contours)) != 1
                                or len(list(swapped.contours)) != 1
                                or len(ink_regions(swapped)) != 1):
                            continue
                        grown, left = piece, swapped
                    trial = ratios.copy()
                    trial[i] = grown.area / expected[i]
                    trial[j] = left.area / expected[j]
                    if trial[j] < SLIVER_RATIO:
                        continue
                    gain = (sliver_defect(ratios) - sliver_defect(trial))
                    if gain <= 1e-6:
                        continue
                    if best is None or gain > best[0]:
                        best = (gain, i, j, grown, left)
                    break
        if best is None:
            break
        _, i, j, grown, left = best
        paths[i], paths[j] = grown, left
        ratios[i] = grown.area / expected[i]
        ratios[j] = left.area / expected[j]
        changed = True
    if not changed:
        return pairs
    result = []
    for path, median in zip(paths, medians, strict=True):
        median = fit_median(median, path, scale, dx, dy)
        median = ensure_median(median, path, scale, dx, dy)
        result.append((commands(path), median))
    return result


def template_cuts(glyph, template, char=None):
    """Choose the cleanest template fallback cut, preferring matched regions."""
    candidates = []
    def add(pairs):
        # The clipped and unclipped versions of a cut both compete: clipping
        # removes ink the glyph lacks, but can break a stroke that spans a
        # counter, and then the original is still better than nothing.
        variants = [pairs]
        clipped = clip_to_glyph(pairs, glyph)
        if clipped:
            variants.append(clipped)
        for variant in variants:
            candidates.append((template_defects(variant, template, glyph), variant))
        return any(defects[0] == 0 and defects[1] == 0 and defects[2] < .02
                   and defects[3] < .02 for defects, _ in candidates)

    for cut in (lambda: cut_regions(glyph, template),
                lambda: grouped_template_cuts(glyph, template, char)):
        try:
            pairs = cut()
        except (ValueError, IndexError, pathops.PathOpsError):
            pairs = None
        # An exact regional cut needs no alternative.
        if pairs and add(pairs):
            break
    best = min(candidates, key=lambda item: item[0]) if candidates else None
    if best is None or best[0][0] or best[0][1] or best[0][2] or best[0][4] or best[0][5]:
        # Isolated regions were unmatched, left slivers, lost ink or have
        # needle flaps: compare a single registered cut of the whole glyph too.
        try:
            pairs = cut_region(glyph, template, realign=True)
            _, scale, dx, dy, _ = raster_frame(glyph)
            cleaned = clean_template_pairs(pairs, scale, dx, dy)
        except (ValueError, IndexError, pathops.PathOpsError):
            cleaned = None
        if cleaned:
            add(cleaned)
    if not candidates:
        raise pathops.PathOpsError("No single-contour template cut")
    # Ties keep the earlier, more local candidate.
    chosen = min(candidates, key=lambda item: item[0])[1]
    try:
        ratio = min(guide_ratios(chosen, template, glyph.area))
    except (ValueError, IndexError):
        return chosen
    if ratio >= SLIVER_RATIO:
        return chosen
    try:
        repaired = rebalance_template_cuts(chosen, template, glyph)
        if template_defects(repaired, template, glyph) < template_defects(
                chosen, template, glyph):
            return repaired
    except (ValueError, IndexError, pathops.PathOpsError):
        pass
    return chosen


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
            local = template_cuts(glyph, template, char)
        except (ValueError, IndexError, pathops.PathOpsError):
            # A failed contour comparison cannot establish region ownership.
            local = None
        if local:
            return local, "template"
    pairs = cut_region(glyph, template, realign=not use_contours)
    _, scale, dx, dy, _ = raster_frame(glyph)
    cleaned = clean_template_pairs(pairs, scale, dx, dy)
    # Never ship detached fragments: they would render as separate islands.
    return (cleaned if cleaned is not None else
            [(commands(single_contour(outline(data))), median) for data, median in pairs],
            "template")


def split_path_components(path):
    """Return each connected filled piece, with its counters kept attached."""
    components = ink_regions(path)
    if components:
        return components
    return [path] if path.area > 0 else []


def merge_connected_strokes(paths, medians):
    """Reassign detached fragments to adjacent strokes until each is contiguous."""
    owners = []
    trimmed = False
    for path in paths:
        parts = split_path_components(path)
        # Cutting regions can leave sub-pixel intersections along a curve.
        # They are not meaningful stroke pieces in a template fallback.
        trimmed |= len(parts) > 1
        parts = [part for part in parts if part.area > .01]
        if not parts:
            return None
        owners.append(parts)
    if all(len(parts) == 1 for parts in owners):
        # Return the kept outlines, not paths still carrying removed debris.
        return [parts[0] for parts in owners] if trimmed else paths
    if not 2 <= len(paths) <= 64:
        return None

    def centroid(path):
        points = path.points
        if not points:
            left, bottom, right, top = path.bounds
            return (left + right) / 2, (bottom + top) / 2
        return (sum(point[0] for point in points) / len(points),
                sum(point[1] for point in points) / len(points))

    def distance(point, median):
        best = math.inf
        for a, b in zip(median, median[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            span = dx * dx + dy * dy
            along = 0 if not span else max(0, min(
                1, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / span))
            best = min(best, math.hypot(point[0] - a[0] - along * dx,
                                        point[1] - a[1] - along * dy))
        return best

    def consolidate(parts):
        # A reassigned fragment can bridge two pieces of its new stroke.
        changed = True
        while changed and len(parts) > 1:
            changed = False
            for i in range(len(parts)):
                for j in range(i + 1, len(parts)):
                    try:
                        merged = pathops.op(parts[i], parts[j],
                                            pathops.PathOp.UNION)
                    except pathops.PathOpsError:
                        continue
                    if merged.area and len(split_path_components(merged)) == 1:
                        parts[i] = merged
                        del parts[j]
                        changed = True
                        break
                if changed:
                    break

    limit = sum(len(parts) for parts in owners)
    for _ in range(limit):
        for parts in owners:
            consolidate(parts)
        movable = [i for i, parts in enumerate(owners) if len(parts) > 1]
        if not movable:
            return [parts[0] for parts in owners]
        source = max(movable, key=lambda i: len(owners[i]))
        piece = min(owners[source], key=lambda path: path.area)
        point = centroid(piece)
        candidates = []
        for target, parts in enumerate(owners):
            if target == source:
                continue
            for index, part in enumerate(parts):
                candidates.append((distance(point, medians[target]),
                                   target, index))
        candidates.sort()
        merged_any = False
        for _, target, index in candidates:
            part = owners[target][index]
            try:
                merged = pathops.op(part, piece, pathops.PathOp.UNION)
            except pathops.PathOpsError:
                continue
            if merged.area and len(split_path_components(merged)) == 1:
                # Overlapping cut bands can produce duplicate fragments. Keep
                # the target unchanged when it already covers the fragment.
                if merged.area > part.area + 1e-3:
                    owners[target][index] = merged
                owners[source].remove(piece)
                merged_any = True
                break
        if not merged_any:
            other = union([part for i, parts in enumerate(owners)
                           if i != source for part in parts])
            try:
                uncovered = pathops.op(piece, other,
                                       pathops.PathOp.DIFFERENCE).area
            except pathops.PathOpsError:
                uncovered = piece.area
            if piece.area <= 4 and uncovered <= max(.05 * piece.area, .01):
                owners[source].remove(piece)
                continue
            return None
    return None


def clean_template_pairs(pairs, scale, dx, dy):
    paths = [outline(data) for data, _ in pairs]
    medians = [median for _, median in pairs]
    connected = merge_connected_strokes(paths, medians)
    if connected is None:
        return None
    result = []
    for path, median in zip(connected, medians, strict=True):
        path = single_contour(path)
        if path.area <= 0 or len(list(path.contours)) != 1:
            return None
        median = fit_median(median, path, scale, dx, dy)
        median = ensure_median(median, path, scale, dx, dy)
        result.append((commands(path), median))
    return result


def grouped_template_cuts(glyph, template, char=None):
    """Cut each isolated ink region locally with its assigned guide strokes."""
    groups, _ = group_ink_bodies(glyph, template, char)
    if not groups:
        return None
    strokes = [None] * len(template)
    for body, indices in groups:
        _, scale, dx, dy, _ = raster_frame(body)
        local = cut_region(body, [template[i] for i in indices])
        local = clean_template_pairs(local, scale, dx, dy)
        if local is None:
            return None
        for i, pair in zip(indices, local, strict=True):
            strokes[i] = pair
    return strokes if all(strokes) else None


def cut_regions(glyph, template):
    groups = matched_regions(glyph, template)
    if not groups:
        return None
    strokes = [None] * len(template)
    for body, indices in groups:
        _, scale, dx, dy, _ = raster_frame(body)
        local = cut_region(body, [template[i] for i in indices])
        local = clean_template_pairs(local, scale, dx, dy)
        if local is None:
            return None
        for i, pair in zip(indices, local, strict=True):
            strokes[i] = pair
    return strokes


def cut_region(glyph, template, *, realign=True, registration="farneback",
               max_flow=32):
    target, scale, dx, dy, inverse = raster_frame(glyph)
    _, aligned, registration = fit(template, target, registration=registration,
                                   max_flow=max_flow)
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


def stroke_cost_fields(aligned, medians, scale, origin):
    """Per-pixel guide cost used to score exposed contour arcs."""
    fields = []
    for mask, median in zip(aligned, medians, strict=True):
        line = np.ones_like(mask, np.uint8)
        points = np.rint(np.asarray(median) * scale + origin).astype(np.int32)
        cv2.polylines(line, [points], False, 0)
        pen = cv2.distanceTransform(line, cv2.DIST_L2, 3)
        outside = cv2.distanceTransform((~mask).astype(np.uint8), cv2.DIST_L2, 3)
        fields.append(pen + 2 * outside)
    return fields


def arc_costs(arcs, aligned, medians, scale, origin, fields=None):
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
    if fields is None:
        fields = stroke_cost_fields(aligned, medians, scale, origin)
    costs = [field[y, x].mean(axis=1) for field in fields]
    return np.array(costs).T


def contour_marks(contour, dense_threshold=None):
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
    # too, so strokes meeting at a smooth corner can own their own side. This
    # includes contours with no inward joins at all (90° or less), whose single
    # fallback mark would leave the whole outline in one arc.
    sparse = len(kept) <= 4
    if sparse or dense_threshold is not None:
        convex.sort(key=lambda item: -abs(item[1]))
        for point, turn in convex:
            if not sparse and turn <= dense_threshold:
                continue
            if all(math.dist(point, q[0]) > 6 for q in kept):
                kept.append((point, turn))
    position = {point: i for i, (point, _) in enumerate(unique)}
    kept.sort(key=lambda item: position.get(item[0], len(unique)))
    return [point for point, _ in kept] or [unique[0][0]]


def rounded_convex_marks(contour):
    """Candidate native vertices at gently rounded outward joins."""
    dense, marks, current = [], [], None
    for verb, points in contour:
        if verb == PathVerb.MOVE:
            current = np.array(points[0], float)
        elif verb == PathVerb.LINE:
            current = np.array(points[0], float)
        elif verb == PathVerb.QUAD:
            a = current
            current = np.array(points[1], float)
            control = np.array(points[0], float)
            dense.extend((1-t)**2*a + 2*t*(1-t)*control + t*t*current
                         for t in np.linspace(0, 1, 9)[1:])
        elif verb == PathVerb.CUBIC:
            a = current
            current = np.array(points[2], float)
            c1, c2 = np.array(points[0], float), np.array(points[1], float)
            dense.extend((1-t)**3*a + 3*t*(1-t)**2*c1 + 3*t*t*(1-t)*c2 + t**3*current
                         for t in np.linspace(0, 1, 13)[1:])
        else:
            continue
        dense.append(current.copy())
        marks.append((tuple(current), len(dense) - 1))
    if len(dense) < 2:
        return []
    points = np.array(dense)
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    along = np.r_[0, np.cumsum(lengths)]
    total = along[-1]
    if total < 30:
        return []
    unique = marks[:-1] if len(marks) > 1 and marks[0][0] == marks[-1][0] else marks

    def at(distance):
        distance %= total
        return np.array([np.interp(distance, along, points[:, 0]),
                         np.interp(distance, along, points[:, 1])])

    def turn(point, index, window):
        start = at(along[index] - window)
        end = at(along[index] + window)
        u, v = np.array(point) - start, end - np.array(point)
        if not np.linalg.norm(u) or not np.linalg.norm(v):
            return None
        return math.degrees(math.atan2(u[0]*v[1] - u[1]*v[0], u @ v))

    result = []
    for position, (point, index) in enumerate(unique):
        narrow = turn(point, index, 6)
        if narrow is None:
            continue
        corner = narrow > 20
        if not corner:
            wide = turn(point, index, 15)
            corner = wide is not None and wide > 30
        if corner:
            result.append((point, unique[position - 1][0],
                           unique[(position + 1) % len(unique)][0]))
    return result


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


def _path_length(path):
    """Approximate boundary length of a pathops outline in glyph units."""
    total = 0.0
    current = start = None
    for verb, points in path:
        if verb == pathops.PathVerb.MOVE:
            current = start = np.asarray(points[0], float)
        elif verb == pathops.PathVerb.LINE:
            end = np.asarray(points[0], float)
            if current is not None:
                total += float(np.linalg.norm(end - current))
            current = end
        elif verb == pathops.PathVerb.QUAD:
            if current is None:
                current = start = np.asarray(points[0], float)
            control, end = np.asarray(points[0], float), np.asarray(points[1], float)
            t = np.linspace(0, 1, 9)[1:, None]
            curve = (1-t)**2*current + 2*t*(1-t)*control + t*t*end
            total += float(np.linalg.norm(np.diff(np.vstack((current, curve)), axis=0), axis=1).sum())
            current = end
        elif verb == pathops.PathVerb.CUBIC:
            if current is None:
                current = start = np.asarray(points[0], float)
            c1, c2, end = (np.asarray(points[0], float), np.asarray(points[1], float),
                           np.asarray(points[2], float))
            t = np.linspace(0, 1, 13)[1:, None]
            curve = ((1-t)**3*current + 3*t*(1-t)**2*c1
                     + 3*t*t*(1-t)*c2 + t**3*end)
            total += float(np.linalg.norm(np.diff(np.vstack((current, curve)), axis=0), axis=1).sum())
            current = end
        elif verb == pathops.PathVerb.CLOSE:
            if current is not None and start is not None:
                total += float(np.linalg.norm(start - current))
                current = start
    return total


def _contour_length(path, edges):
    """Polygonal length of a contour run, matching _path_length sampling."""
    current = np.asarray(path, float)
    total = 0.0
    for edge in edges:
        if len(edge) == 2:
            control, end = np.asarray(edge[0], float), np.asarray(edge[1], float)
            t = np.linspace(0, 1, 9)[1:, None]
            curve = (1-t)**2*current + 2*t*(1-t)*control + t*t*end
        elif len(edge) == 3:
            c1, c2, end = (np.asarray(edge[0], float), np.asarray(edge[1], float),
                           np.asarray(edge[2], float))
            t = np.linspace(0, 1, 13)[1:, None]
            curve = ((1-t)**3*current + 3*t*(1-t)**2*c1
                     + 3*t*t*(1-t)*c2 + t**3*end)
        else:
            end = np.asarray(edge[-1], float)
            curve = end[None]
        total += float(np.linalg.norm(np.diff(np.vstack((current, curve)), axis=0), axis=1).sum())
        current = end
    return total


def _cut_metric(paths, labels, arc_lengths):
    """Total internal cut length: path boundaries minus exposed font arcs."""
    owned = [0.0] * len(paths)
    for index, owner in enumerate(labels):
        owned[owner] += arc_lengths[index]
    return sum(_path_length(path) - owned[i] for i, path in enumerate(paths))


def contour_paths(body, template, aligned, medians, registration, scale, dx, dy, inverse,
                  endcaps=False, char=None, stroke_ids=None, dense_threshold=None):
    """Turn font contour arc_list into whole strokes, using guides only for labels."""
    extra_marks, forced_owners = reviewed_perimeter(char, body) if char else ([], {})
    arc_list, contour_ids = [], []
    origin = np.array([dx, dy])
    fields = None

    def preferred(point):
        pixel = np.clip(np.rint(np.asarray(point, float) * scale + origin).astype(int),
                        0, SIZE - 1)
        return int(np.argmin([field[pixel[1], pixel[0]] for field in fields]))

    for index, contour in enumerate(body.contours):
        marks = set(contour_marks(contour, dense_threshold)) | set(extra_marks)
        candidates = rounded_convex_marks(contour)
        if candidates and fields is None:
            fields = stroke_cost_fields(aligned, medians, scale, origin)
        # Split an exposed arc at a rounded corner when the two sides belong
        # to different strokes, so one stroke cannot wrap a convex turn and
        # take a wedge out of its neighbour (e.g. the 馬 box in 䮽).
        previous_owner = None
        for point, previous, following in candidates:
            if any(math.dist(point, mark) <= 6 for mark in marks):
                continue
            owner = preferred(point)
            # Compare with the previous rounded corner along this contour, not
            # only the adjacent native vertex: a long smooth arc can pass from
            # one stroke's guide field into another between two corners.
            if previous_owner is not None and owner != previous_owner:
                marks.add(point)
            previous_owner = owner
        parts = list(arcs(contour, marks))
        if not parts:
            return None
        for start, edges in parts:
            arc_list.append((start, edges))
            contour_ids.append(index)
    n = len(medians)
    if not n <= len(arc_list) <= n * 8:
        return None
    costs = arc_costs(arc_list, aligned, medians, scale, origin, fields)
    owners = costs.argmin(axis=1)
    arc_lengths = [_contour_length(start, edges) for start, edges in arc_list]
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
    contour_arcs = {}
    for index, contour_id in enumerate(contour_ids):
        contour_arcs.setdefault(contour_id, []).append(index)
    for indices in contour_arcs.values():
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
        trimmed = []
        slivers = []
        if len(chains) > 1:
            for index, (start, edges) in enumerate(chains):
                previous_end = chains[index - 1][1][-1][-1]
                new_start, new_edges = start, list(edges)
                if len(new_edges) > 1:
                    first_end = new_edges[0][-1]
                    bridge = (start[0] - previous_end[0], start[1] - previous_end[1])
                    first = (first_end[0] - start[0], first_end[1] - start[1])
                    if (math.hypot(*bridge) > 1e-6
                            and math.hypot(*first) <= 10
                            and math.hypot(*first) > 1e-6):
                        turn = math.degrees(math.atan2(
                            bridge[0]*first[1] - bridge[1]*first[0],
                            bridge[0]*first[0] + bridge[1]*first[1]))
                        if abs(turn) > 90:
                            # A short bevel that doubles back at a junction
                            # would form a needle; let a touching stroke absorb it.
                            sliver = pathops.Path()
                            sliver_pen = sliver.getPen()
                            sliver_pen.moveTo(previous_end)
                            sliver_pen.lineTo(start)
                            (sliver_pen.lineTo, sliver_pen.qCurveTo,
                             sliver_pen.curveTo)[len(new_edges[0]) - 1](*new_edges[0])
                            sliver_pen.lineTo(previous_end)
                            sliver_pen.closePath()
                            slivers.append(sliver)
                            new_start, new_edges = first_end, new_edges[1:]
                trimmed.append([new_start, new_edges])
            chains = trimmed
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
                elif hits and any(j != owner for j in hits):
                    # A cap that lands inside another stroke is a junction bump.
                    pen.lineTo(following)
                else:
                    pen.qCurveTo(control, following)
            else:
                pen.lineTo(following)
        pen.closePath()
        return path, slivers

    def path_centroid(piece):
        points = np.asarray(piece.points, dtype=float) if len(piece.points) else np.empty((0, 2))
        if points.size:
            return points.reshape(-1, 2).mean(axis=0)
        left, bottom, right, top = piece.bounds
        return np.array([(left + right) / 2, (bottom + top) / 2])

    stroke_cache = {}

    def build(labels, allow_missing=False):
        paths = []
        stroke_slivers = []
        for i, median in enumerate(medians):
            starts = [index for index, owner in enumerate(labels) if owner == i]
            if not starts:
                return None
            cache_key = (i, tuple(starts))
            if cache_key in stroke_cache:
                cached = stroke_cache[cache_key]
                if cached is None:
                    return None
                paths.append(cached[0])
                stroke_slivers.append(cached[1])
                continue
            # A stroke can own several separated runs of the same contour:
            # e.g. a horizontal crossing a vertical owns exposed pieces on both
            # sides of the vertical. Keep each run intact, preserve its cyclic
            # contour order, and interleave runs from different contours around
            # the stroke's boundary.
            runs_by_contour = []
            for contour_id, ordered in contour_arcs.items():
                owned = {index for index in starts
                         if contour_ids[index] == contour_id}
                if not owned:
                    continue
                flags = [index in owned for index in ordered]
                contour_runs = []
                if all(flags):
                    contour_runs.append(list(ordered))
                else:
                    for position, flag in enumerate(flags):
                        if flag and not flags[position - 1]:
                            run = [ordered[position]]
                            following = (position + 1) % len(ordered)
                            while flags[following]:
                                run.append(ordered[following])
                                following = (following + 1) % len(ordered)
                            contour_runs.append(run)
                runs_by_contour.append(contour_runs)

            def order_cost(order):
                return sum(math.dist(
                    arc_list[order[position][-1]][1][-1][-1],
                    arc_list[order[(position + 1) % len(order)][0]][0])
                    for position in range(len(order)))

            def interleave(sequences):
                total = sum(len(sequence) for sequence in sequences)
                indices = [0] * len(sequences)
                current = []

                def visit():
                    if len(current) == total:
                        yield list(current)
                        return
                    for position, sequence in enumerate(sequences):
                        if indices[position] < len(sequence):
                            current.append(sequence[indices[position]])
                            indices[position] += 1
                            yield from visit()
                            indices[position] -= 1
                            current.pop()

                yield from visit()

            total_runs = sum(len(runs) for runs in runs_by_contour)
            interleavings = (math.factorial(total_runs)
                             // math.prod(math.factorial(len(runs))
                                         for runs in runs_by_contour))
            rotation_choices = (math.prod(len(runs) for runs in runs_by_contour[1:])
                                if len(runs_by_contour) > 1 else 1)
            run_orders = []
            if interleavings * rotation_choices <= 2048:
                rotation_ranges = [[0]] + [range(len(runs))
                                           for runs in runs_by_contour[1:]]
                for rotations in itertools.product(*rotation_ranges):
                    sequences = []
                    for position, runs in enumerate(runs_by_contour):
                        rotation = rotations[position]
                        sequences.append(runs[rotation:] + runs[:rotation])
                    run_orders.extend(interleave(sequences))
            else:
                # Greedy endpoint interleaving keeps the search bounded for
                # unusually fragmented strokes.
                for rotations in itertools.product(
                        [0], *(range(len(runs)) for runs in runs_by_contour[1:])):
                    sequences = [runs[rotations[position]:] + runs[:rotations[position]]
                                 for position, runs in enumerate(runs_by_contour)]
                    indices = [0] * len(sequences)
                    order = []
                    while len(order) < total_runs:
                        end = (arc_list[order[-1][-1]][1][-1][-1]
                               if order else None)
                        options = [position for position, sequence in enumerate(sequences)
                                   if indices[position] < len(sequence)]
                        position = (options[0] if end is None else min(
                            options, key=lambda p: math.dist(
                                end, arc_list[sequences[p][indices[p]][0]][0])))
                        order.append(sequences[position][indices[position]])
                        indices[position] += 1
                    run_orders.append(order)
            run_orders.sort(key=order_cost)
            ordered_arrangements = [[index for run in order for index in run]
                                    for order in run_orders]
            chosen, chosen_slivers, best_score, chosen_hits = None, [], -1, 0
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
                    path, slivers = join_edges(chains, i)
                    if path.area <= 0 or path.clockwise:
                        continue
                    clipped = pathops.op(path, body, pathops.PathOp.INTERSECTION)
                    if not clipped.area or len(list(clipped.contours)) != 1:
                        continue
                    clip_loss = max(0.0, path.area - clipped.area)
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
                    score = (hits/len(median) + box_iou + min(fill, .6)
                             - 2 * clip_loss / max(body.area, 1))
                    if score > best_score:
                        chosen, chosen_slivers, best_score = candidate, slivers, score
                        chosen_hits = hits
                    if (hits == len(median) and box_iou > .5
                            and clip_loss <= .015 * max(path.area, 1)):
                        break
                except pathops.PathOpsError:
                    continue
            # A fill-only candidate with no guide point inside it is a
            # degenerately small arc fragment (e.g. a sliver at a tip), not a
            # reconstruction of this stroke.
            if chosen is None or chosen_hits == 0 or best_score < .35:
                stroke_cache[cache_key] = None
                return None
            stroke_cache[cache_key] = (chosen, chosen_slivers)
            paths.append(chosen)
            stroke_slivers.append(chosen_slivers)
        try:
            for source, pieces in enumerate(stroke_slivers):
                for piece in pieces:
                    if not piece.area:
                        continue
                    centroid = path_centroid(piece)
                    order = sorted(
                        (j for j in range(n) if j != source),
                        key=lambda j: min(math.dist(centroid, q) for q in medians[j]))
                    for target in order:
                        joined = pathops.op(paths[target], piece, pathops.PathOp.UNION)
                        if (joined.area and len(list(joined.contours)) == 1
                                and joined.area > paths[target].area + .8 * piece.area):
                            paths[target] = joined
                            break
                    else:
                        return None
            covered = union(paths)
            difference = pathops.op(body, covered, pathops.PathOp.XOR)
            if difference.area <= .05:
                return paths
            missing = pathops.op(body, covered, pathops.PathOp.DIFFERENCE)
            if not allow_missing or missing.area > min(.02 * body.area, 2000):
                return None
            # Rounded cap heuristics can leave small slivers at three-way
            # junctions. Return them to a touching stroke without altering the
            # exposed font contour.
            for piece in ink_regions(missing) or [missing]:
                centroid = path_centroid(piece)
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

    ranks = np.argsort(-votes, axis=1)
    margin = [votes[i, ranks[i, 0]] - votes[i, ranks[i, 1]] for i in range(len(arc_list))]
    candidates = sorted(range(len(arc_list)), key=lambda i: margin[i])[:8]

    total_points = sum(len(median) for median in medians)

    def score_candidate(candidate):
        hits = sum(path.contains(tuple(point))
                   for path, median in zip(candidate, medians, strict=True)
                   for point in median)
        overlap = sum(path.area for path in candidate) - union(candidate).area
        # Compare coverage and overlap on comparable [0, 1] scales. A raw hit
        # count must not let a small ownership swap absorb a huge neighbouring
        # region just to cover one extra median point (e.g. 㕭).
        coverage = hits / max(total_points, 1)
        overlap_ratio = overlap / max(body.area, 1)
        return (coverage - 2 * overlap_ratio,
                path_guide_score(candidate, medians), -overlap)

    def refine_ownership(labels, paths):
        # Near-tied guide fields can leave a short cut bridge crossing the
        # wrong side of a counter (e.g. 嗗's 月 arm). Shorten internal cuts and
        # keep the cut area close to the registered guide masks.
        if len(arc_list) > 96:
            return labels, paths
        expected_areas = [float(np.count_nonzero(mask)) / (scale * scale)
                          for mask in aligned]
        body_area = max(body.area, 1.0)

        def area_error(candidate):
            return sum((path.area - expected_areas[i]) ** 2
                       for i, path in enumerate(candidate)) / (body_area * body_area)

        metric = _cut_metric(paths, labels, arc_lengths)
        area_score = area_error(paths)
        for _ in range(8):
            best_move = None
            for index in range(len(arc_list)):
                current = labels[index]
                if costs[index, current] > float(costs[index].min()) + 1e-6:
                    continue
                order = np.argsort(costs[index])
                for owner in order[:4]:
                    if owner == current:
                        continue
                    increase = float(costs[index, owner] - costs[index, current])
                    if increase > max(18.0, .2 * float(costs[index, current]) + 4):
                        break
                    trial = labels.copy()
                    trial[index] = owner
                    trial_paths = build(trial)
                    if trial_paths is None:
                        continue
                    trial_metric = _cut_metric(trial_paths, trial, arc_lengths)
                    trial_area = area_error(trial_paths)
                    if trial_area >= area_score - 1e-9:
                        continue
                    delta = increase + (trial_metric - metric) * scale
                    if delta < -1e-6:
                        if score_candidate(trial_paths)[0] < score_candidate(paths)[0] - 1e-9:
                            continue
                        if best_move is None or delta < best_move[0]:
                            best_move = (delta, trial, trial_paths, trial_metric,
                                         trial_area)
            if best_move is None:
                break
            _, labels, paths, metric, area_score = best_move
        return labels, paths

    result = build(owners)
    if result is not None:
        refined, refined_result = refine_ownership(owners, result)
        if refined is owners:
            return result
        return refined_result
    filled = build(owners, allow_missing=True)

    def prefer(paths):
        if filled is None:
            return paths
        return filled if score_candidate(filled) > score_candidate(paths) else paths

    # Repair only the least certain arc_list, preferring the result closest to the
    # established template cut so uncertain guide regions cannot take over.
    if n > 12 or not arc_list:
        return filled
    try:
        old = vector_cuts(body, template, registration, aligned, inverse)
    except (ValueError, pathops.PathOpsError):
        # A guide region can miss this body's ink. Similarity to that raster
        # cut is unavailable, but arc ownership may still have a valid repair.
        old = None

    def similarity(paths):
        if old is None:
            return 0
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


def thin_mask(mask):
    """Zhang-Suen one-pixel skeleton for recovering collapsed brush paths."""
    img = mask.astype(np.uint8)
    while True:
        changed = False
        for step in (0, 1):
            center = img[1:-1, 1:-1]
            p2, p3 = img[:-2, 1:-1], img[:-2, 2:]
            p4, p5 = img[1:-1, 2:], img[2:, 2:]
            p6, p7 = img[2:, 1:-1], img[2:, :-2]
            p8, p9 = img[1:-1, :-2], img[:-2, :-2]
            count = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
            turns = (((p2 == 0) & (p3 == 1)).astype(np.uint8)
                     + ((p3 == 0) & (p4 == 1)) + ((p4 == 0) & (p5 == 1))
                     + ((p5 == 0) & (p6 == 1)) + ((p6 == 0) & (p7 == 1))
                     + ((p7 == 0) & (p8 == 1)) + ((p8 == 0) & (p9 == 1))
                     + ((p9 == 0) & (p2 == 1)))
            if step == 0:
                remove = ((center == 1) & (count >= 2) & (count <= 6) & (turns == 1)
                          & ((p2 * p4 * p6) == 0) & ((p4 * p6 * p8) == 0))
            else:
                remove = ((center == 1) & (count >= 2) & (count <= 6) & (turns == 1)
                          & ((p2 * p4 * p8) == 0) & ((p2 * p6 * p8) == 0))
            if remove.any():
                center[remove] = 0
                changed = True
        if not changed:
            return img.astype(bool)


def skeleton_median(median, mask, depth, path, scale, dx, dy):
    """Trace the stroke's medial path when its guide centerline collapsed."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 2:
        return None
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    # Pad with zero border so the crop's outermost ink pixels can thin too.
    skeleton = thin_mask(np.pad(mask[y0:y1, x0:x1], 1))[1:-1, 1:-1]
    sy, sx = np.nonzero(skeleton)
    if len(sx) < 2:
        return None
    points = np.column_stack((sx + x0, sy + y0))
    index = {tuple(point): i for i, point in enumerate(points)}
    neighbors = [[] for _ in points]
    for i, (x, y) in enumerate(points):
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                if not ox and not oy:
                    continue
                j = index.get((x + ox, y + oy))
                if j is not None:
                    neighbors[i].append(j)

    def farthest(start):
        distance = np.full(len(points), -1, np.int32)
        parent = np.full(len(points), -1, np.int32)
        distance[start] = 0
        queue = [start]
        for node in queue:
            for neighbor in neighbors[node]:
                if distance[neighbor] < 0:
                    distance[neighbor] = distance[node] + 1
                    parent[neighbor] = node
                    queue.append(neighbor)
        return int(np.argmax(distance)), distance, parent

    first, _, _ = farthest(0)
    last, distance, parent = farthest(first)
    if distance[last] <= 0:
        return None
    chain = []
    node = last
    while node != -1:
        chain.append(points[node])
        node = parent[node]
    chain.reverse()
    guide = np.asarray(median, float)
    if len(guide):
        start, end = guide[0] * scale + [dx, dy], guide[-1] * scale + [dx, dy]
        a, b = chain[0].astype(float), chain[-1].astype(float)
        direct = np.linalg.norm(a - start) + np.linalg.norm(b - end)
        swapped = np.linalg.norm(b - start) + np.linalg.norm(a - end)
        if swapped < direct:
            chain.reverse()
    epsilon = max(.8, min(2.5, .005 * max(x1 - x0, y1 - y0)))
    approx = cv2.approxPolyDP(np.array(chain, np.int32).reshape(-1, 1, 2),
                              epsilon, False)[:, 0, :]
    result = []
    for x, y in approx:
        # Keep the vertex on the stroke interior after rounding to SVG units.
        # Sharp brush tips can end on a rasterized boundary pixel, so widen
        # the search locally until the interior is reached.
        best = None
        for radius in (3, 6, 12, 24):
            for oy in range(-radius, radius + 1):
                for ox in range(-radius, radius + 1):
                    if best is not None and max(abs(ox), abs(oy)) <= radius - 1:
                        continue
                    px, py = int(x) + ox, int(y) + oy
                    if not (0 <= py < SIZE and 0 <= px < SIZE) or not mask[py, px]:
                        continue
                    gx, gy = (px - dx) / scale, (py - dy) / scale
                    if not path.contains((gx, gy)):
                        continue
                    score = depth[py, px] - .1 * math.hypot(ox, oy)
                    if best is None or score > best[0]:
                        best = score, [round(gx, 3), round(gy, 3)]
            if best is not None:
                break
        if best is None:
            return None
        if not result or best[1] != result[-1]:
            result.append(best[1])
    return result if len(result) > 1 else None


def fit_median(median, path, scale, dx, dy):
    """Keep a brush path centered in its finished stroke with bounded width."""
    mask = raster(path.transform(scale, 0, 0, scale, dx, dy)) > 0
    if not mask.any():
        return median
    depth = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    _, labels = cv2.distanceTransformWithLabels(
        (~mask).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(mask)
    lookup = np.zeros((labels.max() + 1, 2), np.float32)
    lookup[labels[ys, xs]] = np.column_stack((xs, ys))
    points = []
    for point in median:
        pixel = np.clip(np.rint(np.asarray(point) * scale + [dx, dy]).astype(int),
                        0, SIZE - 1)
        if mask[pixel[1], pixel[0]] and path.contains(
                (float(point[0]), float(point[1]))):
            points.append(point)
            continue
        if mask[pixel[1], pixel[0]]:
            x, y = int(pixel[0]), int(pixel[1])
        else:
            x, y = lookup[labels[pixel[1], pixel[0]]].astype(int)
        # Move an exterior point to the local thick interior of its own stroke.
        left, top = max(0, x - 8), max(0, y - 8)
        patch = depth[top:min(SIZE, y + 9), left:min(SIZE, x + 9)]
        rows, cols = np.nonzero(patch)
        result = None
        if len(rows):
            score = patch[rows, cols] - .2 * np.hypot(cols + left - x,
                                                      rows + top - y)
            for best in np.argsort(-score)[:32]:
                xx, yy = int(cols[best]) + left, int(rows[best]) + top
                gx, gy = (xx - dx) / scale, (yy - dy) / scale
                if path.contains((gx, gy)):
                    result = [gx, gy]
                    break
        if result is None:
            result = [float((x - dx) / scale), float((y - dy) / scale)]
        points.append(result)

    def reach_ratio(candidate):
        line = np.ones(mask.shape, np.uint8)
        pixels = np.rint(np.asarray(candidate, float) * scale + [dx, dy]).astype(np.int32)
        if len(pixels) < 2 or np.count_nonzero(pixels[1:] != pixels[:-1]) == 0:
            return math.inf
        cv2.polylines(line, [pixels], False, 0)
        distance = cv2.distanceTransform(line, cv2.DIST_L2, 3)
        return float(distance[mask].max()) / max(float(depth.max()), 1e-6)

    ratio = reach_ratio(points)
    if ratio > 2.8:
        skeleton = skeleton_median(points, mask, depth, path, scale, dx, dy)
        if skeleton is not None:
            new_ratio = reach_ratio(skeleton)
            if new_ratio < .85 * ratio:
                return skeleton
    return points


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


def group_ink_bodies(glyph, template, char=None, registration_method="farneback",
                     max_flow=32):
    """Assign ordered template strokes to disconnected font ink bodies."""
    bodies = ink_regions(glyph)
    global_fit = None
    if len(bodies) <= 1:
        groups = [(glyph, list(range(len(template))))]
    else:
        try:
            bodies = [body for body in bodies if body.area >= 4]
            target, scale, dx, dy, inverse = raster_frame(glyph)
            _, aligned, registration = fit(template, target,
                                           registration=registration_method,
                                           max_flow=max_flow)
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
                body_index = {id(body): j for j, body in enumerate(bodies)}
                errors = {}

                def body_error(j, ids):
                    ids = tuple(sorted(ids))
                    key = (j, ids)
                    if key not in errors:
                        local_strokes = [template[i] for i in ids]
                        bt, bk, bdx, bdy, _ = raster_frame(bodies[j])
                        score, _, breg = fit(local_strokes, bt,
                                             registration="farneback",
                                             max_flow=max_flow)
                        raw = brush_paths(local_strokes, breg, bk, bdx, bdy)
                        errors[key] = (1.0 - float(score)
                                       + float(ink_distance(raw, bt, bk, bdx, bdy)) / 50.0)
                    return errors[key]

                def group_error(candidate):
                    return sum(body_error(body_index[id(body)], ids)
                               for body, ids in candidate)

                initial_partition = {tuple(sorted(ids)) for _, ids in groups}
                matched_partition = {tuple(sorted(ids)) for _, ids in matched_groups}
                best_groups = (matched_groups
                               if group_error(matched_groups) < group_error(groups)
                               else groups)
                # Regional font forms can fuse strokes differently from the
                # template's own components. When the two grouping methods
                # disagree and local guide fits are poor, move individual
                # strokes between bodies if that improves both groups (e.g.
                # 㵟's 彳 vertical).
                assignment = [sorted(ids) for _, ids in best_groups]
                group_errors = [body_error(j, ids)
                                for j, ids in enumerate(assignment)]
                shortlist = [set(np.argsort(costs[i])[:6].tolist())
                             for i in range(len(template))]
                for j, ids in enumerate(assignment):
                    for i in ids:
                        shortlist[i].add(j)
                if (initial_partition != matched_partition
                        and max(group_errors, default=0) > .5):
                    while True:
                        best = None
                        for j in sorted(range(len(bodies)),
                                        key=lambda j: -group_errors[j]):
                            if group_errors[j] <= .25:
                                continue
                            if len(assignment[j]) > 1:
                                for i in assignment[j]:
                                    remaining = [x for x in assignment[j] if x != i]
                                    for k in range(len(bodies)):
                                        if k == j or k not in shortlist[i]:
                                            continue
                                        added = assignment[k] + [i]
                                        old_j = group_errors[j]
                                        old_k = group_errors[k]
                                        new_j = body_error(j, remaining)
                                        new_k = body_error(k, added)
                                        if (new_j >= old_j - 1e-6
                                                or new_k >= old_k - 1e-6):
                                            continue
                                        delta = new_j + new_k - old_j - old_k
                                        if best is None or delta < best[0] - 1e-6:
                                            best = (delta, j, k,
                                                    sorted(remaining), sorted(added))
                            for k in range(len(bodies)):
                                if k == j or len(assignment[k]) <= 1:
                                    continue
                                for i in assignment[k]:
                                    if j not in shortlist[i]:
                                        continue
                                    remaining = [x for x in assignment[k] if x != i]
                                    added = assignment[j] + [i]
                                    old_k = group_errors[k]
                                    old_j = group_errors[j]
                                    new_k = body_error(k, remaining)
                                    new_j = body_error(j, added)
                                    if (new_k >= old_k - 1e-6
                                            or new_j >= old_j - 1e-6):
                                        continue
                                    delta = new_k + new_j - old_k - old_j
                                    if best is None or delta < best[0] - 1e-6:
                                        best = (delta, k, j,
                                                sorted(remaining), sorted(added))
                        if best is None or best[0] >= -1e-6:
                            break
                        _, j, k, new_j, new_k = best
                        assignment[j], assignment[k] = new_j, new_k
                        group_errors[j] = body_error(j, assignment[j])
                        group_errors[k] = body_error(k, assignment[k])
                groups = [(bodies[j], assignment[j])
                          for j in range(len(bodies))]
        except (ValueError, IndexError):
            return None, None
    overrides = reviewed_body_groups(char) if char else None
    if overrides:
        updated = []
        for body, ids in groups:
            key = tuple(int(round(v)) for v in body.bounds)
            updated.append((body, overrides[key]) if key in overrides else (body, ids))
        if sorted(i for _, ids in updated for i in ids) != list(range(len(template))):
            return None, None
        groups = updated
    return groups, global_fit


def _contour_strokes(record, template, char=None, endcaps=False, *,
                     registration_method="farneback", dense_threshold=None,
                     stats=None):
    """Reconstruct UKai strokes from its original outline, falling back on ambiguity."""
    d, ascent, _ = record
    glyph = pathops.simplify(outline(d).transform(1, 0, 0, -1, 0, ascent))
    # Regional component layouts can shift a guide stroke more than 32px
    # inside a fused body, so contour reconstruction allows a wider flow.
    groups, global_fit = group_ink_bodies(
        glyph, template, char, registration_method, max_flow=48)
    if groups is None:
        return None
    pieces = [[] for _ in range(len(template))]
    try:
        for body, indices in groups:
            target, scale, dx, dy, inverse = raster_frame(body)
            if len(indices) == 1:
                stroke, median = cut_region(
                    body, [template[indices[0]]],
                    registration=registration_method, max_flow=48)[0]
                path = outline(stroke)
                median = fit_median(median, path, scale, dx, dy)
                median = ensure_median(median, path, scale, dx, dy)
                pieces[indices[0]].append((path, median, scale, dx, dy))
                continue
            local = [template[i] for i in indices]
            reviewed = reviewed_body_medians(char, body) if char else None
            if reviewed is not None:
                _, _, registration = fit(local, target,
                                         registration=registration_method,
                                         max_flow=48)
                medians = reviewed
                aligned = [np.ones((SIZE, SIZE), bool)] * len(local)
            else:
                _, aligned, registration = fit(local, target,
                                               registration=registration_method,
                                               max_flow=48)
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
                                  scale, dx, dy, inverse, endcaps, char, indices,
                                  dense_threshold)
            if reviewed is None:
                adjusted_masks = [mask.copy() for mask in aligned]
                adjusted = [list(points) for points in raw_medians]
                realign_guides(target, adjusted_masks, adjusted,
                                           scale, dx, dy)
                adjusted = [snap_median(median, body, scale, dx, dy)
                            for median in adjusted]
                alt = contour_paths(body, local, adjusted_masks, adjusted, registration,
                                    scale, dx, dy, inverse, endcaps, char, indices,
                                    dense_threshold)
                if alt is not None and (paths is None or
                                        path_guide_score(alt, adjusted)
                                        > path_guide_score(paths, medians)):
                    paths, medians = alt, adjusted
            if paths is None:
                return None
            for index, path, median in zip(indices, paths, medians, strict=True):
                median = fit_median(median, path, scale, dx, dy)
                median = ensure_median(median, path, scale, dx, dy)
                pieces[index].append((path, median, scale, dx, dy))
    except (pathops.PathOpsError, IndexError, ValueError):
        return None
    result = [None] * len(template)
    result_paths = []
    ratios, invalid, sum_area, hits, point_count = [], 0, 0.0, 0, 0
    # Expected ink per stroke: the guide's share of the template's total ink,
    # scaled to this glyph. A cut far below it is a sliver or a lost stroke.
    expected_areas = None
    if stats is not None:
        expected_areas = expected_stroke_areas(template, glyph.area)
    guide_ratios = []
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
        path = single_contour(path)
        result[index] = (commands(path), median)
        if stats is not None:
            result_paths.append(path)
            length = sum(math.dist(a, b) for a, b in zip(median, median[1:]))
            typical = max(path.area / (2 * max(length, 1)), 1)
            ratios.append(brush_radius(path, median, 1) / typical)
            if path.area <= 0 or len(list(path.contours)) != 1:
                invalid += 1
            sum_area += path.area
            guide_ratios.append(path.area / expected_areas[index])
            hits += sum(path.contains(tuple(q)) for q in median)
            point_count += len(median)
    if any(pair is None for pair in result):
        return None
    if stats is not None:
        covered_area = union(result_paths).area if result_paths else 0
        stats.update(ratios=ratios, invalid=invalid, sum_area=sum_area,
                     covered_area=covered_area, hits=hits,
                     point_count=point_count, glyph_area=glyph.area,
                     guide_ratios=guide_ratios)
    return result


def expected_stroke_areas(template, glyph_area):
    """Scale each guide's ink share to the glyph, for sliver detection."""
    areas = [outline(data).area for data, _ in template]
    norm = glyph_area / max(sum(areas), 1e-6)
    return [max(area * norm, 1e-6) for area in areas]


def guide_ratios(pairs, template, glyph_area):
    """Output ink divided by expected ink, per stroke."""
    expected = expected_stroke_areas(template, glyph_area)
    return [outline(data).area / want
            for (data, _), want in zip(pairs, expected, strict=True)]


def sliver_defect(ratios, limit=SLIVER_RATIO):
    """Total shortfall of strokes that hold far less ink than their guide."""
    return sum(max(0.0, limit - ratio) for ratio in ratios)


def matches_reviewed(char, record, result, threshold=.9):
    if not char or char not in CUTS:
        return True
    # These reviewed cuts are prescribed for 䆐/䶉/䴴; the other three are
    # checked against automatic perimeter results (see ukai.py).
    if char not in ("㕭", "乮", "乗"):
        return False
    glyph = pathops.simplify(outline(record[0]).transform(1, 0, 0, -1, 0, record[1]))
    manual = reviewed_cuts(char, glyph, arcs)
    if not manual:
        return True
    if len(manual) != len(result):
        return False
    for (data, _), (reference, _) in zip(result, manual, strict=True):
        path = outline(data)
        try:
            intersection = pathops.op(
                path, reference, pathops.PathOp.INTERSECTION).area
            combined = pathops.op(path, reference, pathops.PathOp.UNION).area
        except pathops.PathOpsError:
            return False
        if combined <= 1e-6 or intersection / combined < threshold:
            return False
    return True


def result_quality(stats):
    ratios = stats.get("ratios") or [0]
    glyph_area = max(stats.get("glyph_area", 0), 1)
    covered = stats.get("covered_area", 0)
    overlap = max(0.0, stats.get("sum_area", 0) - covered) / glyph_area
    missing = max(0.0, glyph_area - covered) / glyph_area
    max_ratio = max(ratios)
    invalid = stats.get("invalid", 0)
    points = max(stats.get("point_count", 0), 1)
    missed = 1 - stats.get("hits", 0) / points
    ratios = stats.get("guide_ratios") or [1]
    sliver = min(ratios)
    score = (invalid * 100 + max(0.0, overlap - .005) * 4 + missing * 6
             + max(0.0, max_ratio - 2.5) * .25 + missed * 2
             + sliver_defect(ratios) * 10)
    return score, overlap, max_ratio, invalid, missed, missing, sliver


def needs_reconstruction_retry(stats):
    _, overlap, max_ratio, invalid, _, missing, sliver = result_quality(stats)
    return (invalid > 0 or overlap > .06 or max_ratio > 6 or missing > .02
            or sliver < SLIVER_RATIO)


def contour_strokes(record, template, char=None, endcaps=False):
    """Reconstruct UKai strokes, retrying ambiguous joins with alternate cuts."""
    stats = {}
    result = _contour_strokes(record, template, char, endcaps, stats=stats)
    if result is None:
        # A missing automatic reconstruction may still be resolved by exposing
        # stronger outward corners or smooth guide registration; otherwise
        # retain the template fallback.
        attempts = ({"dense_threshold": 25},
                    {"registration_method": "demons"},
                    {"registration_method": "demons", "dense_threshold": 25})
        for keywords in attempts:
            retry = {}
            try:
                alternative = _contour_strokes(record, template, char, endcaps,
                                               stats=retry, **keywords)
            except (ValueError, IndexError, pathops.PathOpsError):
                continue
            if (alternative is None or needs_reconstruction_retry(retry)
                    or not matches_reviewed(char, record, alternative)):
                continue
            return alternative
        return None
    if not matches_reviewed(char, record, result):
        return None
    if needs_reconstruction_retry(stats):
        candidates = [(result, stats)]
        demon_result, demon_stats = None, {}
        try:
            demon_result = _contour_strokes(
                record, template, char, endcaps, registration_method="demons",
                stats=demon_stats)
        except (ValueError, IndexError, pathops.PathOpsError):
            pass
        if demon_result is not None and matches_reviewed(char, record, demon_result):
            candidates.append((demon_result, demon_stats))
            if not needs_reconstruction_retry(demon_stats):
                return demon_result
        dense_result, dense_stats = None, {}
        try:
            dense_result = _contour_strokes(
                record, template, char, endcaps, dense_threshold=25,
                stats=dense_stats)
        except (ValueError, IndexError, pathops.PathOpsError):
            pass
        if dense_result is not None and matches_reviewed(char, record, dense_result):
            candidates.append((dense_result, dense_stats))
            if not needs_reconstruction_retry(dense_stats):
                return dense_result
        if (dense_result is not None and demon_result is not None
                and result_quality(dense_stats)[0] < result_quality(stats)[0]
                and result_quality(demon_stats)[0] < result_quality(stats)[0]):
            combo_result, combo_stats = None, {}
            try:
                combo_result = _contour_strokes(
                    record, template, char, endcaps, dense_threshold=25,
                    registration_method="demons", stats=combo_stats)
            except (ValueError, IndexError, pathops.PathOpsError):
                pass
            if combo_result is not None and matches_reviewed(
                    char, record, combo_result):
                candidates.append((combo_result, combo_stats))
        chosen, chosen_stats = min(
            candidates, key=lambda item: result_quality(item[1])[0])
        _, overlap, _, invalid, _, missing, sliver = result_quality(chosen_stats)
        if invalid or overlap > .08 or missing > .02 or sliver < SEVERE_SLIVER:
            # Genuinely ambiguous fused layout: keep the template fallback
            # instead of a protruding assignment or a remaining sliver.
            return None
        return chosen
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
