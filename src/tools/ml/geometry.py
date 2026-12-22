"""Local snapshot of project helpers. See vendor_geometry.py for provenance."""
import math
from xml.etree import ElementTree as ET

import cv2
import numpy as np
import pathops
from pathops import PathVerb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.svgLib.path import parse_path


# From graphics.py

def outline(d):
    path = pathops.Path()
    parse_path(d, path.getPen())
    return path

# From strokes.py

SIZE = 512

PAD = 16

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

def commands(path):
    pen = SVGPathPen(None, ntos=lambda n: str(round(n, 5)))
    path.draw(pen)
    return pen.getCommands()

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

def raster_frame(glyph):
    x, y, right, bottom = glyph.bounds
    if not glyph.area:
        raise ValueError("No filled glyph in input")
    scale = (SIZE - 2 * PAD) / max(right - x, bottom - y)
    dx, dy = PAD - x * scale, PAD - y * scale
    target = glyph.transform(scale, 0, 0, scale, dx, dy)
    inverse = (1 / scale, 0, 0, 1 / scale, -dx / scale, -dy / scale)
    return target, scale, dx, dy, inverse

# From animate.py

STYLE = """
@keyframes draw {from{visibility:visible;stroke-dashoffset:var(--offset)}
  90%,100%{visibility:visible;stroke-dashoffset:0}}
@keyframes pending {from,to{opacity:0}}
.completed{animation-name:pending}
.brush{fill:none;stroke:blue;stroke-linecap:round;stroke-linejoin:round;
  visibility:hidden;animation-name:draw;animation-timing-function:linear}
"""

def brush_radius(d, median, unit):
    """Size the clipped brush to the distance from the pen path to the ink."""
    segments = []
    for a, b in zip(median, median[1:]):
        start = complex(*a)
        delta = complex(*b) - start
        if delta:
            segments.append((start, delta))
    def distance(point, start, delta):
        t = min(1, max(0, ((point - start) / delta).real))
        return abs(point - start - t * delta)

    # Sample edges and curves so rounded caps clear the whole outline.
    from pathops import PathVerb
    points, current, first = [], complex(0, 0), None
    for verb, pts in (outline(d) if isinstance(d, str) else d):
        if verb == PathVerb.MOVE:
            current = complex(*pts[0])
            if first is None:
                first = current
            points.append(current)
        elif verb == PathVerb.LINE:
            end = complex(*pts[0])
            points.extend((1-t)*current + t*end for t in (0.25, 0.5, 0.75, 1))
            current = end
        elif verb == PathVerb.QUAD:
            start, control, end = current, complex(*pts[0]), complex(*pts[1])
            points.extend((1-t)**2*start + 2*t*(1-t)*control + t*t*end
                          for t in (0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875))
            points.append(end)
            current = end
        elif verb == PathVerb.CUBIC:
            start, c1, c2 = current, complex(*pts[0]), complex(*pts[1])
            end = complex(*pts[2])
            points.extend((1-t)**3*start + 3*t*(1-t)**2*c1
                          + 3*t*t*(1-t)*c2 + t**3*end
                          for t in (t/8 for t in range(1, 8)))
            points.append(end)
            current = end
    if first is not None and current != first:
        points.extend((1-t)*current + t*first for t in (0.25, 0.5, 0.75, 1))
    reach = max(min(distance(p, a, v) for a, v in segments) for p in points)
    return math.ceil(reach + 6 * unit)

def animation(c, strokes, face, *, viewbox):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg",
                     viewBox=viewbox, attrib={"data-source": face.name, "data-typeface": face.slug})
    svg.append(ET.Comment(f" {face.notice} "))
    ET.SubElement(svg, "title").text = c
    ET.SubElement(svg, "style").text = STYLE
    x, y, w, h = map(float, viewbox.split())
    unit = max(w, h)/1024
    ET.SubElement(svg, "path", d="M0 0L1024 1024M0 1024L1024 0M512 0V1024M0 512H1024",
                  transform=f"translate({x:g} {y:g}) scale({w/1024} {h/1024})",
                  fill="none", stroke="lightgray", **{"stroke-dasharray": "4 4", "stroke-width": "4"})
    group = ET.SubElement(svg, "g")
    defs = ET.SubElement(group, "defs")
    # Keep pending outlines behind every completed stroke, even at crossings.
    grey = ET.SubElement(group, "g", fill="#ccc")
    ink = ET.SubElement(group, "g", fill="black")
    brushes = ET.SubElement(group, "g")
    start = 180
    for i, (d, median) in enumerate(strokes, 1):
        length = sum(math.dist(a, b) for a, b in zip(median, median[1:]))
        if not d or not length:
            raise ValueError((c, i))
        duration = round(225 + length * .82 / unit)
        radius, padding = face.brush(d, median, unit, brush_radius)
        offset = math.ceil(length + radius + 8 * unit)
        dash = offset + padding
        ET.SubElement(grey, "path", id=f"s{i}", d=d, **{"class": "outline"})
        # Hide the black copy only until the brush finishes. Its resting state
        # is visible even after the browser discards the finished animation.
        ET.SubElement(ink, "use", href=f"#s{i}", **{"class": "completed",
                      "style": f"animation-duration:{start+duration}ms"})
        clip = ET.SubElement(defs, "clipPath", id=f"c{i}")
        ET.SubElement(clip, "use", href=f"#s{i}")
        ET.SubElement(brushes, "polyline", points=" ".join(f"{x},{y}" for x,y in median),
                      **{"class": "brush", "clip-path": f"url(#c{i})", "stroke-width": f"{2*radius:g}",
                         "stroke-dasharray": str(dash),
                         "style": f"--offset:{offset};animation-duration:{duration}ms;animation-delay:{start}ms"})
        start += duration + 150
    ET.indent(svg)
    return svg
