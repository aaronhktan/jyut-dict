"""Turn a lasso into a pair of complementary cuts on an existing outline."""
import cv2
import numpy as np
import pathops

import geometry as st
import ml


def polygon(points):
    # Simplify the closed loop, including its closing edge. Interpolating
    # every pointer sample with splines can introduce loops at snapped edges.
    vertices = cv2.approxPolyDP(np.asarray(points, np.float32), 2, True).reshape(-1, 2)
    if len(vertices) < 3:
        raise ValueError("Draw a larger region around part of the stroke.")
    path = pathops.Path()
    if len(vertices) <= 4:
        path.moveTo(*vertices[0])
        for point in vertices[1:]:
            path.lineTo(*point)
    else:
        # Round residual jitter on fallback seams with bounded quadratic
        # corners. Their controls stay within the adjacent line segments.
        for i, point in enumerate(vertices):
            before, after = vertices[i-1]-point, vertices[(i+1) % len(vertices)]-point
            a = point + before * min(.4, 10/max(1, np.linalg.norm(before)))
            b = point + after * min(.4, 10/max(1, np.linalg.norm(after)))
            (path.lineTo if i else path.moveTo)(*a)
            path.quadTo(*point, *b)
    path.close()
    return pathops.simplify(path)


def intersection(a, b):
    return pathops.op(a, b, pathops.PathOp.INTERSECTION)


def difference(a, b):
    return pathops.op(a, b, pathops.PathOp.DIFFERENCE)


def snapped(path, region, selected):
    """Try closing a run of original contour arcs at its natural junctions.

    The lasso chooses the branch; the exporter's tangent-aware bridge closes
    it. Test both sides against the hand selection so a small intentional
    move cannot be swallowed by a nearby, much larger branch.
    """
    if len(list(path.contours)) != 1 or len(path.points) > 256:
        return None
    graph = ml.Graph(path, all_vertices=True)
    n = len(graph.arcs)
    if n < 2:
        return None
    # Count slightly inside the contour. A magnetic lasso often tracks the
    # edge itself, making containment tests right on the edge unreliable.
    votes = []
    for points, length in zip(graph.points, graph.length):
        tangent = ml.unit(np.gradient(points, axis=0))
        normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
        if path.clockwise:
            normal *= -1
        inside = sum(region.contains(tuple(p)) for p in points + normal * 3)
        votes.append(length * (2 * inside / len(points) - 1))
    # Rank possible seams by boundary agreement and length. Only run vector
    # Boolean operations on the most plausible few.
    prefix = np.cumsum([0, *votes, *votes])
    starts = np.arange(n)[:, None]
    ends = starts + np.arange(1, n)
    marks = set(st.contour_marks(next(iter(path.contours)), dense_threshold=48))
    bonus = np.array([12 if tuple(p) in marks else 0 for p in graph.start])
    score = (prefix[ends] - prefix[starts] - .6 * graph.distance[(ends-1) % n, starts]
             + bonus[starts] + bonus[ends % n])
    limit = .23 * min(selected.area, path.area - selected.area)
    for k in np.argsort(-score, axis=None)[:12]:
        i, count = divmod(int(k), n-1)
        loop = [(i+j) % n for j in range(count+1)]
        a, b = graph.end[loop[-1]], graph.start[i]
        if not all(path.contains(tuple(a + (b-a)*t)) for t in (.1, .5, .9)):
            continue
        candidate = ml.draw(graph, loop, path)
        if abs(candidate.area - selected.area) >= limit:
            continue
        error = pathops.op(candidate, selected, pathops.PathOp.XOR).area
        if error >= limit or len(st.split_path_components(candidate)) != 1:
            continue
        rest = difference(path, candidate)
        if len(st.split_path_components(rest)) != 1:
            continue
        if abs(rest.area + candidate.area - path.area) > max(.1, path.area * .0001):
            continue
        return rest, candidate
    return None


def divide(path, region):
    """Cut only the selected stroke; keep every bit of its original ink."""
    selected = intersection(path, region)
    if not selected.area:
        return path, selected
    rest = difference(path, region)
    if not rest.area:
        return rest, path
    try:
        result = snapped(path, region, selected)
    except (ValueError, pathops.PathOpsError):
        result = None
    if result:
        return result
    # No reliable contour junction (e.g. a cut across a long straight bar).
    # Keep the simplified lasso. Return tiny detached slivers to the opposite
    # side instead of deleting ink or stretching the brush to reach them.
    for swap in (False, True):
        a, b = (selected, rest) if swap else (rest, selected)
        pieces = st.split_path_components(a)
        if len(pieces) <= 1:
            continue
        threshold = min(.02 * a.area, .02 * b.area, 80)
        for piece in pieces:
            if piece.area < threshold:
                merged = st.union([b, piece])
                if len(st.split_path_components(merged)) <= len(st.split_path_components(b)):
                    a, b = difference(a, piece), merged
        rest, selected = (b, a) if swap else (a, b)
    return rest, selected


def reattach_slivers(result, glyph):
    """Repair tiny islands left by older, glyph-wide region masks."""
    for i, (path, pieces) in enumerate(result):
        components = st.split_path_components(path)
        if len(components) < 2:
            continue
        for piece in components:
            if piece.area >= min(80, .005 * path.area):
                continue
            for j, (other, targets) in enumerate(result):
                if j == i:
                    continue
                merged = st.union([other, piece])
                if len(st.split_path_components(merged)) > len(st.split_path_components(other)):
                    continue
                if not other.area - .01 <= merged.area <= other.area + piece.area + .01:
                    continue
                path = difference(path, piece)
                result[i] = path, pieces
                result[j] = merged, targets
                break
    # Some early freehand reviews replaced entire outlines with regions.
    # Restore narrow strips between those regions and the font boundary.
    missing = difference(glyph, st.union(p for p, _ in result))
    for piece in st.split_path_components(missing):
        if not .01 < piece.area < .002 * glyph.area:
            continue
        for i, (path, parts) in enumerate(result):
            if not any(part["kind"] == "region" for _, part in parts):
                continue
            merged = st.union([path, piece])
            if (len(st.split_path_components(merged)) <= len(st.split_path_components(path))
                    and abs(merged.area - path.area - piece.area) < .01):
                result[i] = merged, parts
                break


def resolve(strokes, original):
    """Resolve part masks in edit order, independent of animation order."""
    regions = {}
    splits = {}

    def region(points):
        key = tuple(map(tuple, points))
        if key not in regions:
            regions[key] = polygon(points)
        return regions[key]

    # Early reviews recorded a split as a glyph-wide region and put the
    # same clip on every stroke. Recover its donor from the saved part IDs.
    # Keep genuinely freehand regions on the original glyph as a fallback.
    originals = {s["id"]: s["d"] for s in original}
    parts = [s.get("parts") or [{"kind": "path", "d": s["d"]}] for s in strokes]
    base = {p["d"] for group in parts for p in group if p["kind"] == "path"}
    legacy = {}
    priority = {tuple(map(tuple, p["points"])): i for i, group in enumerate(parts)
                for p in group if p["kind"] == "region"}
    transferred = set()
    for stroke, group in zip(strokes, parts):
        for part in group:
            if part["kind"] != "region":
                continue
            points = part["points"]
            key = tuple(map(tuple, points))
            if key in transferred:
                continue
            sources = [name.split("-p")[0] for name in [stroke["id"], *(stroke.get("sources") or [])]
                       if "-p" in name]
            for name in dict.fromkeys(sources):
                donor = originals.get(name)
                if donor not in base or any(p.get("d") == donor for p in group):
                    continue
                path = legacy.get(donor) or ml.outline(donor)
                rest, selected = divide(path, region(points))
                if selected.area and rest.area:
                    legacy[donor], legacy[key] = rest, selected
                    transferred.add(key)
                    break

    glyph = None
    result = []
    for i, (stroke, group) in enumerate(zip(strokes, parts)):
        pieces = []
        for part in group:
            path = legacy.get(part["d"] if part["kind"] == "path" else tuple(map(tuple, part["points"])))
            if path is None:
                if part["kind"] == "region":
                    if glyph is None:
                        glyph = st.union(ml.outline(d) for d in originals.values())
                    path = intersection(glyph, region(part["points"]))
                else:
                    path = ml.outline(part["d"])
            for clip in stroke.get("clips") or []:
                key = tuple(map(tuple, clip))
                if key in transferred or (part["kind"] == "region" and priority.get(key, i+1) <= i):
                    continue
                path = difference(path, region(clip))
            # Each side of a new split shares the very same computed seam,
            # even when subsequently merged, moved or split again.
            for cut in part.get("cuts", []):
                if not path.area:
                    break
                mask = region(cut["points"])
                key = (st.commands(path), id(mask))
                if key not in splits:
                    splits[key] = divide(path, mask)
                path = splits[key][int(cut["inside"])]
            if path.area:
                pieces.append((path, part))
        if not pieces:
            raise ValueError(f"{stroke['id']} has no ink. Undo the cut and select a smaller region.")
        path = pieces[0][0] if len(pieces) == 1 else st.union(p for p, _ in pieces)
        result.append((path, pieces))
    if glyph is not None:
        reattach_slivers(result, glyph)
    return result
