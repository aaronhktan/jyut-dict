"""Recover Noto Sans strokes before overlapping font contours are flattened."""

import cv2
import numpy as np
import pathops

from graphics import outline


def bars(path):
    """Cover an orthogonal frame with overlapping, square-ended bars."""
    points = []
    for contour in path.contours:
        vertices = list(contour.points)
        if any(x != u and y != v for (x, y), (u, v)
               in zip(vertices, vertices[1:] + vertices[:1])):
            return [path]
        if any(v in ("curveTo", "qCurveTo") for v, _ in contour.segments):
            return [path]
        points.extend(vertices)
    if len(points) <= 5:
        return [path]
    xs, ys = (sorted(set(axis)) for axis in zip(*points))
    if len(xs) * len(ys) > 256:
        return [path]
    # Each cell of this grid lies entirely inside or outside the outline.
    cells = np.array([[path.contains(((x+u)/2, (y+v)/2)) for x, u in zip(xs, xs[1:])]
                      for y, v in zip(ys, ys[1:])])
    boxes = []
    for top in range(len(ys)-1):
        run = cells[top].copy()
        for bottom in range(top+1, len(ys)):
            run &= cells[bottom-1]
            if not run.any():
                break
            for left, right in np.flatnonzero(np.diff(np.r_[False, run, False])).reshape(-1, 2):
                if top and cells[top-1, left:right].all():
                    continue
                if bottom < len(cells) and cells[bottom, left:right].all():
                    continue
                boxes.append(outline(f"M{xs[left]} {ys[top]}H{xs[right]}V{ys[bottom]}H{xs[left]}Z"))
    return boxes or [path]


def pieces(raw):
    # Noto's outer contours have the same winding, even where they overlap.
    # A counter (e.g. the hole in 漢) belongs to the smallest enclosing contour.
    contours = [p for p in raw.contours if p.area]
    winding = max(contours, key=lambda p: p.area).clockwise
    bodies = [p for p in contours if p.clockwise == winding]
    for hole in contours:
        if hole.clockwise == winding:
            continue
        parents = [i for i, p in enumerate(bodies) if all(p.contains(v) for v in hole.points)]
        if not parents:
            bodies.append(hole)
            continue
        i = min(parents, key=lambda i: bodies[i].area)
        bodies[i] = pathops.op(bodies[i], hole, pathops.PathOp.DIFFERENCE)
    return [part for body in bodies for part in bars(body)]


def assign(cost):
    """Give every guide a piece, then attach remaining pieces to their best guide."""
    # Award contested pieces first to guides with the largest cost of losing
    # them. Subtract the best score per piece to favour unambiguous matches.
    owners = cost.argmin(axis=0)
    remaining = cost - cost.min(axis=0) + cost * .25
    unassigned = list(range(len(cost)))
    while unassigned:
        scores = remaining[unassigned]
        if len(unassigned) == 1:
            row = 0
        else:
            first, second = np.partition(scores, 1, axis=1)[:, :2].T
            row = (second-first).argmax()
        piece = scores[row].argmin()
        owners[piece] = unassigned.pop(row)
        remaining[:, piece] = np.inf
    return owners


def native_strokes(raw, reference):
    """Match intact font parts to ordered guides. Return None for fused outlines."""
    parts = pieces(raw)
    if len(parts) < len(reference):
        # A bevel where the vertical meets the top bar (隹) prevents a
        # rectangular cover. Clip the original bevel into both legs.
        for part in parts.copy():
            l, t, r, b = part.bounds
            for u, v in part.points:
                if not (l < u < l+.4*(r-l) and t < v < t+.4*(b-t)):
                    continue
                if not ((u, b) in part.points and (r, v) in part.points):
                    continue
                boxes = [outline(f"M{l} {t}H{u}V{b}H{l}Z"), outline(f"M{l} {t}H{r}V{v}H{l}Z")]
                legs = [pathops.op(part, box, pathops.PathOp.INTERSECTION) for box in boxes]
                if abs(pathops.op(*legs, pathops.PathOp.UNION).area - part.area) < .01:
                    parts.remove(part)
                    parts.extend(legs)
                    break
            if len(parts) >= len(reference):
                break
    if len(parts) < len(reference) or any(len(m) < 2 for _, m in reference):
        return None
    guides = [np.asarray(m, float) * [1, -1] for _, m in reference]
    points = np.concatenate(guides)
    lo, hi = points.min(axis=0), points.max(axis=0)
    x, y, r, b = raw.bounds
    size = np.array([r-x, b-y])
    scale = size / np.maximum(hi-lo, 1)
    guides = [(g-(lo+hi)/2) * scale * .94 + np.array([x+r, y+b])/2 for g in guides]
    # Score each leg separately so a compound stroke can own several pieces.
    unit = 120 / max(size)
    def grid(p):
        return np.rint((p - [x, y]) * unit + 4).astype(np.int32)

    masks = []
    for part in parts:
        mask = np.zeros((129, 129), np.uint8)
        cv2.fillPoly(mask, [grid(np.asarray(c.points)) for c in part.contours], 1)
        masks.append(mask)
    pixels = [np.nonzero(m) for m in masks]
    bounds = np.asarray([p.bounds for p in parts])
    spans = bounds[:, 2:] - bounds[:, :2]
    axes = spans.argmax(axis=1)
    elongated = spans.max(axis=1) > 1.8 * spans.min(axis=1)
    cost = []
    for guide in guides:
        line = np.ones_like(masks[0])
        cv2.polylines(line, [grid(guide)], False, 0, 1)
        distance = cv2.distanceTransform(line, cv2.DIST_L2, 3)
        # Prevent a vertical bar from being stolen by a crossing horizontal
        # stroke. A turn can match either of its long legs.
        delta = np.abs(np.diff(guide, axis=0))
        length = np.linalg.norm(delta, axis=1)
        directions = delta / np.maximum(1, length[:, None])
        directions[length < .25 * length.max()] = 0
        mismatch = 1 - directions.max(axis=0)[axes]
        cost.append([np.mean(distance[p]) for p in pixels] + 18 * elongated * mismatch)
    owners = assign(np.asarray(cost))
    result = []
    for i, guide in enumerate(guides):
        indices = np.flatnonzero(owners == i)
        path = parts[indices[0]]
        for j in indices[1:]:
            path = pathops.op(path, parts[j], pathops.PathOp.UNION)
        # Centre the brush on the assigned ink, retaining the order and
        # direction of the imported guide even for a multi-piece turn.
        mask = np.maximum.reduce([masks[j] for j in indices])
        radius = cv2.distanceTransform(mask, cv2.DIST_L2, 3)
        yy, xx = np.nonzero(radius >= .60 * radius.max())
        samples = np.column_stack((xx, yy))
        penalty = 2 * radius[yy, xx] ** 2
        left, top, right, bottom = path.bounds
        extent = np.array([right-left, bottom-top])
        if abs(path.area - extent.prod()) < .01:
            centre = np.array([left+right, top+bottom])/2
            delta = np.zeros(2)
            axis = extent.argmax()
            delta[axis] = extent[axis] * .48
            if guide[-1, axis] < guide[0, axis]:
                delta *= -1
            result.append((path, np.round([centre-delta, centre, centre+delta], 2).tolist()))
            continue
        guide = (guide-guide.min(axis=0)) / np.maximum(np.ptp(guide, axis=0), 1)
        guide = guide * extent + [left, top]
        trace = []
        for a, z in zip(guide, guide[1:]):
            count = max(1, round(np.linalg.norm(z-a) * unit / 6))
            trace.extend(np.linspace(a, z, count, endpoint=False))
        trace.append(guide[-1])
        median = []
        distance = ((grid(np.array(trace))[:, None] - samples)**2).sum(axis=2)
        for j in (distance - penalty).argmin(axis=1):
            q = tuple(np.rint((samples[j]-4)/unit + [x, y]).astype(int))
            if not median or median[-1] != q:
                median.append(q)
        if len(median) < 2 or not any(path.contains(tuple(map(float, p))) for p in median):
            return None
        result.append((path, median))
    return result
