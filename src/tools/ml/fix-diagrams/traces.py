"""Trace-conditioned bridge features shared by training and review."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MODEL = HERE / "traces.model"
sys.path.insert(0, str(ROOT))
import ml
import numpy as np


def resample(points):
    p = np.asarray(points, float)
    if (p.ndim != 2 or p.shape[1] != 2 or not 2 <= len(p) <= 4096
            or not np.isfinite(p).all() or np.abs(p).max() > 4096):
        raise ValueError("Each stroke needs a finite polyline in glyph coordinates.")
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    if not 1 <= s[-1] <= 8192:
        raise ValueError("Redraw the empty or unusually long stroke.")
    t = np.linspace(0, s[-1], max(3, int(s[-1]/4)+1))
    return np.column_stack([np.interp(t, s, axis) for axis in p.T]), t


def features(graph, pens):
    # Trace indices are local to a drawing. Only comparisons enter the model,
    # so duplicate or incorrect stroke IDs in older reviews don't affect it.
    lines, lengths = zip(*(resample(p) for p in pens))
    points = np.concatenate(lines)
    owner = np.repeat(np.arange(len(lines)), list(map(len, lines)))
    tangent = ml.unit(np.concatenate([np.gradient(p, axis=0) for p in lines]))
    along = np.concatenate(lengths)
    tip = np.minimum(along, np.concatenate([s[-1]-s for s in lengths]))
    tree = ml.cKDTree(points)
    i, j = graph.i, graph.j
    columns = []
    # Look back into both exposed arcs, away from ambiguous intersections.
    for offset in (0, 12):
        a = np.array([p[max(len(p)//2, len(p)-1-offset)] for p in graph.points])
        b = np.array([p[min(len(p)//2, offset)] for p in graph.points])
        da, left = tree.query(a)
        db, right = tree.query(b)
        l, r = left[i], right[j]
        side_a = ml.cross(tangent[l], a[i]-points[l])
        side_b = ml.cross(tangent[r], b[j]-points[r])
        same = owner[l] == owner[r]
        columns.extend([da[i], db[j], same, tip[l], tip[r],
                        np.where(same, abs(along[l]-along[r]), -1),
                        abs(ml.dot(graph.u[i], tangent[l])),
                        abs(ml.dot(graph.v[j], tangent[r])),
                        ml.dot(tangent[l], tangent[r]), side_a*side_b,
                        abs(side_a-side_b)])
    return np.column_stack([graph.x, *columns]).astype(np.float32)


def constrain(graph, cost, guides):
    """Discourage switching traces halfway along clearly aligned boundaries."""
    lines = np.concatenate(guides)
    owners = np.repeat(np.arange(len(guides)), list(map(len, guides)))
    tangent = ml.unit(np.concatenate([np.gradient(g, axis=0) for g in guides]))
    mid = np.array([len(p)//2 for p in graph.points])
    centers = [p[k] for p, k in zip(graph.points, mid)]
    direction = ml.unit(np.array([p[k+1]-p[k-1] for p, k in zip(graph.points, mid)]))
    dist, idx = ml.cKDTree(lines).query(centers)
    confident = ((graph.length > 55) & (dist < 65)
                 & (abs(ml.dot(direction, tangent[idx])) > .85))
    different = owners[idx, None] != owners[idx]
    return cost + 15*(different & confident[:, None] & confident)


def fit_error(pairs, guides):
    """Symmetric distance between a drawing and its assigned ink."""
    errors = []
    for (d, _), guide in zip(pairs, guides, strict=True):
        mask = ml.frame_mask(ml.outline(d), (.5, 0, 0))
        pixels = np.column_stack(np.nonzero(mask)[::-1])*2
        if not len(pixels):
            return np.inf
        outside = ml.cKDTree(pixels).query(guide)[0].mean()
        extent = ml.cKDTree(guide).query(pixels[::8])[0].mean()
        errors.append(outside + extent)
    return max(errors) + sum(errors)


def infer(paths, pens, model, face):
    if not 1 <= len(pens) <= 100:
        raise ValueError("Draw between 1 and 100 strokes.")
    guides = [resample(p)[0] for p in pens]
    glyph = ml.st.union(paths)
    def solve(strict):
        def costs(graph, booster):
            graph.x = features(graph, guides)
            cost = ml.costs(graph, booster)
            return constrain(graph, cost, guides) if strict else cost

        return ml.guided_cuts(glyph, {len(guides): (guides, "hand traces", None)},
                              model, face, bridge_costs=costs)

    try:
        pairs, _, _, warning = solve(False)
    except (ValueError, ml.pathops.PathOpsError):
        pairs, _, _, warning = solve(True)
    else:
        if warning:
            try:
                other, _, _, flags = solve(True)
                if fit_error(other, guides) < fit_error(pairs, guides):
                    pairs, warning = other, flags
            except (ValueError, ml.pathops.PathOpsError):
                pass
    strokes = []
    for i, ((d, pen), guide) in enumerate(zip(pairs, guides, strict=True)):
        if not d or len(pen) < 2:
            raise ValueError(f"Could not fit stroke {i+1}.")
        if np.linalg.norm(np.array(pen)[[0, -1]]-guide[[0, -1]]) > np.linalg.norm(
                np.array(pen)[[0, -1]]-guide[[-1, 0]]):
            pen.reverse()
        simplified = ml.cv2.approxPolyDP(np.asarray(pen, np.float32), 1, False).reshape(-1, 2)
        if len(simplified) >= 2:
            pen = np.round(simplified.astype(float), 3).tolist()
        strokes.append(dict(id=f"t{i+1}", d=d, pen=pen))
    return {"strokes": strokes, "warning": warning}
