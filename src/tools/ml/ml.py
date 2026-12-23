"""Learn directed bridges between exposed font contour arcs."""
import argparse
import csv
from html import escape
import json
import math
import os
import random
import sys
import unicodedata
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    env = HERE/".venv"
    python = env/("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if python.is_file():
        settings = dict(os.environ)
        if "--all" in sys.argv:
            for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
                settings[key] = "1"
        if sys.platform == "darwin":
            settings["DYLD_LIBRARY_PATH"] = str(env/"lib")
        if Path(sys.prefix).resolve() != env.resolve() or settings != os.environ:
            os.execve(python, [str(python), "-E", *sys.argv], settings)
    else:
        raise SystemExit(f"Run {sys.executable} {HERE/'setup_env.py'} to create the private environment.")

import cv2
import lightgbm as lgb
import numpy as np
import pathops
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from defusedxml.ElementTree import iterparse, parse
import geometry as st
from geometry import outline
import inputs
import ordering

MODEL = HERE / "bridges.model"
LOG = HERE / "training.json"
SEEN = "木森明永國龍"
UNSEEN = "本林日水學鬱龘"
COMPLEX = "䶑蠿𣬚釅麤蠯趲𧅵韊讛"
THREADS = 4
cv2.setNumThreads(1)


def read_data(files):
    sources = []
    for file in files:
        with file.open(encoding="utf8") as stream:
            rows = {r["character"]: list(zip(r["strokes"], r["medians"]))
                    for r in map(json.loads, stream)
                    if len(r["strokes"]) == len(r["medians"]) and r["medians"]
                    and all(len(m) >= 2 for m in r["medians"])}
        sources.append(rows)
    return sources


def unit(v):
    return v / np.maximum(1e-8, np.linalg.norm(v, axis=-1, keepdims=True))


def dot(a, b):
    return (a * b).sum(axis=-1)


def cross(a, b):
    return a[:, 0]*b[:, 1] - a[:, 1]*b[:, 0]


def bezier(n):
    t = np.linspace(0, 1, 13)[1:]
    return np.stack([math.comb(n, k)*t**k*(1-t)**(n-k) for k in range(n+1)], 1)


BASIS = {n: bezier(n) for n in (1, 2, 3)}


def samples(start, edges, step=2):
    """Uniform arc-length samples, used only for features and supervision."""
    points = [[start]]
    for edge in edges:
        points.append(BASIS[len(edge)] @ np.asarray([start, *edge]))
        start = edge[-1]
    p = np.concatenate(points)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, d[-1], max(3, int(d[-1]/step)+1))
    return np.stack([np.interp(t, d, x) for x in p.T], 1), d[-1]


class Graph:
    def __init__(self, glyph, *, all_vertices=False):
        self.arcs, ids, following = [], [], []
        for k, contour in enumerate(glyph.contours):
            marks = set(contour.points if all_vertices else st.contour_marks(contour, dense_threshold=48))
            # Two tips can meet at a very narrow neck. Keep both sides when
            # the corners are close in space but far apart along the outline.
            vertices = contour.points
            for p in st.inward_corners(contour):
                if p in marks:
                    continue
                for q in tuple(marks):
                    if 0 < math.dist(p, q) <= 6:
                        a, b = sorted((vertices.index(p), vertices.index(q)))
                        if min(b-a, len(vertices)-(b-a)) >= 6:
                            marks.add(p)
                            break
            parts = list(st.arcs(contour, marks))
            first = len(self.arcs)
            self.arcs.extend(parts)
            ids.extend([k]*len(parts))
            following.extend(np.roll(np.arange(first, len(self.arcs)), -1))
        self.next = np.asarray(following, int)
        self.prev = np.argsort(self.next)
        self.points, lengths = zip(*(samples(*arc) for arc in self.arcs))
        self.length = np.asarray(lengths)
        self.start = np.array([p[0] for p in self.points])
        self.end = np.array([p[-1] for p in self.points])
        self.u = unit(np.array([p[-1]-p[max(0, len(p)-5)] for p in self.points]))
        self.v = unit(np.array([p[min(4, len(p)-1)]-p[0] for p in self.points]))
        self.distance = cdist(self.end, self.start)
        self.i, self.j = np.where(self.distance < 175)
        self.ids = np.asarray(ids)
        self.x = self.features(glyph)

    def features(self, glyph):
        i, j = self.i, self.j
        a, b = self.end[i], self.start[j]
        d = unit(b-a)
        u, v = self.u[i], self.v[j]
        left, right = self.v[self.next[i]], self.u[self.prev[j]]
        # Test interior support, including whether the chord crosses a counter.
        ink = st.raster(glyph.transform(.5, 0, 0, .5, 0, 0))
        depth = cv2.distanceTransform(ink, cv2.DIST_L2, 3)
        t = np.linspace(.1, .9, 9)[None, :, None]
        x, y = np.rint((a[:, None]*(1-t)+b[:, None]*t)/2).astype(int).clip(0, 511).T
        profile = depth[y, x].T
        dist = self.distance[i, j]
        return np.column_stack([
            dist, self.ids[i] == self.ids[j], i == j, self.next[i] == j,
            self.length[i], self.length[j], self.length[self.next[i]], self.length[self.prev[j]],
            dot(u, v), cross(u, v), dot(u, left), cross(u, left),
            dot(right, v), cross(right, v), dot(u, d), cross(u, d),
            dot(d, v), cross(d, v), dot(d, left), dot(d, right),
            dot(left, right), abs(d[:, 0]), profile.min(1), profile.max(1),
            profile.mean(1), (profile > 0).mean(1), profile.mean(1)/(1+dist),
            (self.distance[i] < dist[:, None]).sum(1)
        ]).astype(np.float32)

    def labels(self, paths):
        # Recover the cyclic order of exposed arcs along each *uncut* stroke.
        # A successor across hidden ink is a bridge; a neighbour is a no-cut.
        clouds, owners = [], []
        for k, path in enumerate(paths):
            for contour in pathops.simplify(path).contours:
                for arc in st.arcs(contour, {contour.points[0]}):
                    p, _ = samples(*arc, step=1)
                    clouds.append(p)
                    owners.extend([k]*len(p))
        tree = cKDTree(np.concatenate(clouds))
        _, indices = tree.query([p[len(p)//2] for p in self.points])
        owner = np.asarray(owners)[indices]
        successor = np.empty_like(owner)
        for k in np.unique(owner):
            group = np.flatnonzero(owner == k)
            order = group[np.argsort(indices[group])]
            successor[order] = np.roll(order, -1)
        return (successor[self.i] == self.j).astype(np.uint8)


def training_examples(data, count, excluded):
    """Yield (character, source index, graph, bridge labels) deterministically.

    count=None uses every character in every source. A number splits it
    across the sources in halves, keeping the original 1000/500/500 shape
    for three sources.
    """
    rng = random.Random(42)
    chosen = set()
    if count is None:
        sizes = [None]*len(data)
    else:
        sizes, left = [], count
        for k in range(len(data)-1):
            size = count//2**(k+1)
            sizes.append(size)
            left -= size
        sizes.append(left)
    for k, (source, size) in enumerate(zip(data, sizes)):
        candidates = sorted(set(source) - excluded - chosen)
        if size is None:
            selected = candidates
        else:
            rng.shuffle(candidates)
            preferred = [c for c in SEEN[k::3] if c in candidates]
            selected = (preferred + [c for c in candidates if c not in preferred])[:size]
        for c in selected:
            paths = [outline(d).transform(1, 0, 0, -1, 0, 900) for d, _ in source[c]]
            try:
                graph = Graph(st.union(paths))
            except (ValueError, pathops.PathOpsError) as exc:
                print("Skipping", c, exc)
                continue
            chosen.add(c)
            yield c, k, graph, graph.labels(paths)


def rejected_joins(path):
    """Human-rejected joins, as [point, next point] pairs per character."""
    rows = {}
    if path:
        if not path.is_file():
            raise SystemExit(f"Missing rejected joins: {path}. Run review/apply.py first; "
                             "it writes ml/reviewed/training/rejected.jsonl.")
        with path.open(encoding="utf8") as stream:
            for line in stream:
                row = json.loads(line)
                rows[row["character"]] = row.get("joins") or []
    return rows


def train(data, count, excluded, rejected=None, reviewed=None, review_weight=8):
    examples = list(training_examples(data, count, excluded))
    rows = []
    for c, _, graph, labels in examples:
        base = review_weight if c in (reviewed or set()) else 1
        weights = np.full(len(labels), base, np.float32)
        for a, b in (rejected or {}).get(c, []):
            # Map the marked pen vertex to the matching candidate arc pair.
            i = int(np.argmin(np.linalg.norm(graph.end-np.asarray(a, float), axis=1)))
            j = int(np.argmin(np.linalg.norm(graph.start-np.asarray(b, float), axis=1)))
            hit = np.flatnonzero((graph.i == i) & (graph.j == j))
            if len(hit):
                labels[hit] = 0
                weights[hit] = 3
        rows.append((graph.x, labels, weights))
    log = {c: k for c, k, _, _ in examples}
    if not rows:
        raise SystemExit("No usable training examples in the supplied graphics files.")
    x, y, w = (np.concatenate(seq) for seq in zip(*rows))
    print(f"{len(log)} characters, {len(y)} candidates, {y.sum()} accepted")
    model = lgb.train(dict(objective="binary", num_threads=THREADS, verbosity=-1,
                           num_leaves=31, learning_rate=.08, seed=42, force_col_wise=True),
                      lgb.Dataset(x, label=y, weight=w), num_boost_round=100)
    model.save_model(str(MODEL))
    LOG.write_text(json.dumps(log, ensure_ascii=False))
    return model, log


def cycles(cost):
    """A minimum-cost permutation gives every arc one predecessor and successor."""
    _, successor = linear_sum_assignment(cost)
    remaining = set(range(len(cost)))
    while remaining:
        i = min(remaining)
        loop = []
        while i in remaining:
            remaining.remove(i)
            loop.append(i)
            i = successor[i]
        yield loop


def draw(graph, loop, glyph):
    p = pathops.Path()
    p.moveTo(*graph.start[loop[0]])
    for i, j in zip(loop, loop[1:] + loop[:1]):
        for edge in graph.arcs[i][1]:
            (p.lineTo, p.quadTo, p.cubicTo)[len(edge)-1](*np.ravel(edge))
        if graph.next[i] == j:
            continue
        a, b = graph.end[i], graph.start[j]
        u, v = graph.u[i], graph.v[j]
        d = unit(b-a)
        if min(u@d, v@d) > .6:
            r = math.dist(a, b)/3
            p.cubicTo(*(a+r*u), *(b-r*v), *b)
        else:
            p.lineTo(*b)
    p.close()
    return pathops.op(p, glyph, pathops.PathOp.INTERSECTION)


def costs(graph, model):
    prob = model.predict(graph.x, num_threads=THREADS)
    cost = 10 + graph.distance/40
    cost[graph.i, graph.j] = -np.log(prob.clip(1e-6))
    return cost


def raw_cuts(glyph, model):
    graph = Graph(glyph)
    return [draw(graph, loop, glyph) for loop in cycles(costs(graph, model))]


def spatial_guides(glyph, model):
    """Last resort for a full export without a known sequence. Always flag it."""
    paths = [p for p in raw_cuts(glyph, model) if p.area >= 12]
    _, scale, dx, dy, _ = st.raster_frame(glyph)
    pens = []
    for p in paths:
        x, y, right, bottom = p.bounds
        # Prefer left to right on horizontals and top to bottom otherwise.
        prior = [[x, (y+bottom)/2], [right, (y+bottom)/2]] if right-x > bottom-y else [
            [(x+right)/2, y], [(x+right)/2, bottom]]
        mask = frame_mask(p, (scale, dx, dy))
        depth = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
        pen = st.skeleton_median(prior, mask, depth, p, scale, dx, dy) or prior
        pens.append(np.asarray(pen))
    pens.sort(key=lambda p: p[0, 1]+.45*p[0, 0])
    return {len(pens): (pens, "spatial estimate", None)}


def frame_mask(p, frame):
    scale, dx, dy = frame
    return st.raster(p.transform(scale, 0, 0, scale, dx, dy)) > 0


def fit_count(glyph, graph, cost, loops, pens, tree):
    """Swap successors, balancing bridge likelihood against the pen assignment."""
    count = len(pens)
    paths = [draw(graph, loop, glyph) for loop in loops]
    while len(loops) != count:
        split = len(loops) < count
        # Filtered microscopic loops no longer own any active edges. Exclude
        # their indices from both ends of every candidate swap.
        owner = np.full(len(cost), -1, int)
        nxt = np.arange(len(cost))
        for k, loop in enumerate(loops):
            owner[loop] = k
            nxt[loop] = np.roll(loop, -1)
        delta = cost[:, nxt] - cost[np.arange(len(cost)), nxt][:, None]
        active = owner >= 0
        allowed = active[:, None] & active & ((owner[:, None] == owner) == split)
        i, j = np.where(np.triu(allowed, 1))
        best = None
        for n in np.argsort(delta[i, j]+delta[j, i])[:100]:
            a, b = i[n], j[n]
            loss = delta[a, b]+delta[b, a]
            first, second = loops[owner[a]], loops[owner[b]]
            x, y = first.index(a)+1, second.index(b)+1
            if split:
                x, y = sorted([x, y])
                trial = [first[x:y], first[y:]+first[:x]]
            else:
                trial = [first[x:]+first[:x]+second[y:]+second[:y]]
            new = [draw(graph, loop, glyph) for loop in trial]
            if any(p.area < 150 or len(st.ink_regions(p)) != 1 for p in new):
                continue
            prior = sum(paths[k].area for k in {owner[a], owner[b]})
            loss += abs(sum(p.area for p in new)-prior)/500
            if abs(len(loops)-count) == 1:
                retained = [v for k, v in enumerate(loops) if k not in {owner[a], owner[b]}]
                clouds = [np.concatenate([graph.points[k] for k in v])*.5
                          for v in retained+trial]
                loss += ordering.mismatch(pens, tree, clouds)/8
            if not best or loss < best[0]:
                best = loss, {owner[a], owner[b]}, trial, new
        if not best:
            raise ValueError(f"cannot reconcile {len(loops)} loops with {count} pens")
        _, removed, trial, new = best
        loops = [v for k, v in enumerate(loops) if k not in removed]+trial
        paths = [v for k, v in enumerate(paths) if k not in removed]+new
    return paths


def guided_cuts(glyph, variants, model, face, reference=None, *, bridge_costs=costs):
    _, scale, dx, dy, _ = st.raster_frame(glyph)
    frame = scale, dx, dy
    graph = Graph(glyph)
    cost = bridge_costs(graph, model)
    loops = list(cycles(cost))
    if hasattr(face, "split_frames"):
        loops = face.split_frames(graph, loops, cost)
    # Both microscopic artifacts (啲) and long counters (國) can close
    # into a cycle with no visible ink after clipping.
    loops = [loop for loop in loops if draw(graph, loop, glyph).area >= 12]
    if not loops:
        raise ValueError("no visible stroke cycles")
    raw_count = len(loops)
    clouds = [np.concatenate([graph.points[k] for k in v])*.5 for v in loops]
    count = ordering.choose_count(variants, clouds)

    def attempt(n):
        guide, origin, parts = variants[n]
        cuts = fit_count(glyph, graph, cost, loops, guide, parts)
        masks = [frame_mask(p, frame) for p in cuts]
        overlap = None
        if reference is not None and n == len(reference):
            overlap = overlaps(reference, normalized(cuts))
        assignment, fitted, errors = ordering.match(guide, parts, masks, frame, overlap)
        return cuts, assignment, fitted, errors, origin

    try:
        best = attempt(count)
    except (ValueError, pathops.PathOpsError):
        if count == raw_count or raw_count not in variants:
            raise
        count = raw_count
        best = attempt(count)
    if best[3].max() > 85:
        # A merged stroke can masquerade as a shorter regional variant.
        for n in variants:
            if n == count or abs(n-raw_count) > 1:
                continue
            try:
                alt = attempt(n)
            except (ValueError, pathops.PathOpsError):
                continue
            if np.linalg.norm(alt[3]) < .9*np.linalg.norm(best[3]):
                best = alt
    candidates, order, pens, errors, source = best
    fields = []
    for pen in pens:
        line = np.ones((512, 512), np.uint8)
        points = np.rint(np.array(pen)*scale+[dx, dy]).astype(np.int32)
        cv2.polylines(line, [points], False, 0)
        fields.append(cv2.distanceTransform(line, cv2.DIST_L2, 5))
    paths = [candidates[j] for j in order]
    missing = pathops.op(glyph, st.union(paths), pathops.PathOp.DIFFERENCE)
    for piece in sorted(st.split_path_components(missing), key=lambda p: -p.area):
        if piece.area < .1:
            continue
        y, x = np.nonzero(frame_mask(piece, frame))
        if piece.area > glyph.area*.001:
            # Coincident Béziers occasionally cause PathOps to return a whole
            # counter as a residual (節). Only add independently missing ink.
            uncovered = frame_mask(glyph, frame)
            for path in paths:
                uncovered &= ~frame_mask(path, frame)
            if uncovered[y, x].sum() < .15*len(x):
                continue
        rank = np.argsort([field[y, x].mean() if len(x) else 0 for field in fields])
        for i in rank:
            merged = pathops.op(paths[i], piece, pathops.PathOp.UNION)
            if len(st.split_path_components(merged)) <= len(st.split_path_components(paths[i])):
                paths[i] = merged
                break
        else:
            paths[rank[0]].addPath(piece)
    paths = st.merge_connected_strokes(paths, pens) or paths
    pairs = []
    for p, pen in zip(paths, pens, strict=True):
        pen = st.fit_median(pen, p, *frame)
        pen = st.ensure_median(pen, p, *frame)
        points = np.round(pen, 3)
        distinct = np.r_[True, np.any(np.diff(points, axis=0) != 0, axis=1)]
        pairs.append((st.commands(p), points[distinct].tolist()))
    return pairs, raw_count, source, " ".join(str(i+1) for i in np.flatnonzero(errors > 85))


def read_svg(path):
    svg = parse(path)
    ds = [p.get("d") for p in svg.findall(".//{*}path[@class='outline']")]
    pens = [[list(map(float, point.split(","))) for point in line.get("points").split()]
            for line in svg.findall(".//{*}polyline")]
    return list(zip(ds, pens, strict=True))


def paths_of(pairs, upwards=True):
    paths = [pathops.simplify(outline(d)) for d, _ in pairs]
    return [p.transform(1, 0, 0, -1, 0, 900) for p in paths] if upwards else paths


def normalized(paths):
    boxes = np.array([p.bounds for p in paths])
    x, y = boxes[:, :2].min(0)
    w, h = np.maximum(1, boxes[:, 2:].max(0)-[x, y])
    return [st.raster(p.transform(480/w, 0, 0, 480/h, 16-x*480/w, 16-y*480/h)) > 0
            for p in paths]


def overlaps(a, b, ordered=False):
    scores = np.zeros((len(a), len(b)))
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            if not ordered or i == j:
                scores[i, j] = np.count_nonzero(x & y)/max(1, np.count_nonzero(x | y))
    return scores


def similarity(a, b, ordered=True):
    """Mean matched IoU; surplus/missing strokes contribute zero."""
    scores = overlaps(a, b, ordered)
    return 100*scores[linear_sum_assignment(-scores)].sum()/max(scores.shape)


def continuity(mask, path=None):
    m = mask.astype(np.uint8)
    x, y, w, h = cv2.boundingRect(m)
    if not w:
        return 0, 0, 0, 0
    m = np.pad(m[y:y+h, x:x+w], 9)
    n, _, stats, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return 0, 0, 0, 0
    area = m.sum()
    connected = stats[1:, -1].max()/area
    # Rasterizing a sharp tip can isolate one or two pixels. Confirm those
    # cases against the vector geometry before treating them as breaks.
    if n > 2 and area-stats[1:, -1].max() <= 2 and path is not None and len(st.ink_regions(path)) == 1:
        connected, n = 1., 2
    perimeter = smooth = 0
    for c in cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
        perimeter += cv2.arcLength(c, True)
        smooth += cv2.arcLength(cv2.approxPolyDP(c, 2.5, True), True)
    jagged = 1-smooth/max(1, perimeter)
    # Thin spurs are lost under opening with a disk smaller than the brush.
    r = int(np.clip(.6*area/max(1, perimeter), 2, 8))
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*r+1, 2*r+1))
    spur = 1-cv2.morphologyEx(m, cv2.MORPH_OPEN, disk).sum()/area
    score = 100*connected*math.exp(-2*jagged-3*spur-.25*(n-2))
    return score, int(n == 2), jagged, spur


def ink_iou(paths, glyph):
    """Check both directions: boolean operations on nearly coincident curves
    can return a spurious counter or drop a component. Retry the union in a
    different order when area identities disagree."""
    best = None
    for ordered in (paths, paths[::-1], sorted(paths, key=lambda p: -p.area)):
        union = st.union(ordered)
        shared = pathops.op(glyph, union, pathops.PathOp.INTERSECTION).area
        combined = glyph.area+union.area-shared
        score = 100*shared/combined
        if 99.99 <= score <= 100.001:
            return min(100., score), "vector"
        missing = pathops.op(glyph, union, pathops.PathOp.DIFFERENCE).area
        extra = pathops.op(union, glyph, pathops.PathOp.DIFFERENCE).area
        error = abs(shared+missing-glyph.area)+abs(shared+extra-union.area)
        if best is None or error < best[0]:
            best = error, score
    if best[1] >= 99.9 and best[1] <= 100.01:
        return min(100., best[1]), "vector"
    # Verify suspect Boolean results independently. Fill the contours at
    # 2048 px; use even-odd filling to preserve holes and their boundary.
    def render(path):
        canvas = np.zeros((2048, 2048), np.uint8)
        contours = []
        for contour in path.contours:
            for arc in st.arcs(contour, {contour.points[0]}):
                points, _ = samples(*arc, step=.5)
                contours.append(np.rint(points*2).astype(np.int32))
        if contours:
            cv2.fillPoly(canvas, contours, 1)
        return canvas
    actual = np.zeros((2048, 2048), np.uint8)
    for path in paths:
        actual |= render(path)
    expected = render(glyph)
    return 100*np.count_nonzero(actual & expected)/max(1, np.count_nonzero(actual | expected)), "raster"


def metrics(paths, glyph, mincho, reference):
    frame = (.5, 0, 0)
    masks = [frame_mask(p, frame) for p in paths]
    score, single, jagged, spur = np.mean([continuity(m, p) for m, p in zip(masks, paths)], axis=0)
    norm = normalized(paths)
    iou, mode = ink_iou(paths, glyph)
    return dict(strokes=len(paths), continuity=score, contiguous_pct=100*single,
                roughness_pct=100*jagged, spur_pct=100*spur,
                glyph_iou=iou, coverage_method=mode,
                mincho_iou=similarity(norm, mincho) if mincho else None,
                mincho_shape_iou=similarity(norm, mincho, ordered=False) if mincho else None,
                reference_iou=similarity(norm, reference) if reference else None)


def source_index(key, data, log):
    """Validate the cached training index against the loaded sources."""
    index = log.get(key)
    if index is not None and 0 <= index < len(data) and key in data[index]:
        return index
    return next((i for i, src in enumerate(data) if key in src), None)


def evaluate(c, record, baseline, mincho, data, log, model, group, ids, names,
             face, destination=None, blind=True):
    d, ascent, box = record
    glyph = pathops.simplify(outline(d).transform(1, 0, 0, -1, 0, ascent))
    target = normalized(paths_of(read_svg(mincho))) if mincho else None
    key = c if any(c in src for src in data) else unicodedata.normalize("NFKC", c)
    index = source_index(key, data, log)
    reference = raw = None
    source = ""
    if index is not None:
        guides, source = data[index][key], names[index]
        true = paths_of(guides)
        reference = normalized(true)
        # Blind re-cut: no template, order, medians or reference stroke count.
        if blind:
            combined = st.union(true)
            guessed = raw_cuts(combined, model)
            raw = similarity([frame_mask(p, (.5, 0, 0)) for p in guessed],
                             [frame_mask(p, (.5, 0, 0)) for p in true], ordered=False)
    old = read_svg(baseline) if baseline else None
    try:
        variants = ordering.templates(key, data, ids, names)
    except ValueError as exc:
        if old:
            variants = {len(old): ([np.array(pen) for _, pen in old], f"baseline: {exc}", None)}
        elif mincho:
            guides = read_svg(mincho)
            variants = {len(guides): ([np.array(pen)*[1, -1] for _, pen in guides],
                                       f"Mincho: {exc}", None)}
        elif destination is not None:
            variants = spatial_guides(glyph, model)
        else:
            raise
    try:
        pairs, raw_count, origin, flagged = guided_cuts(glyph, variants, model, face)
    except ValueError:
        if old or destination is None:
            raise
        pairs, raw_count, origin, flagged = guided_cuts(glyph, spatial_guides(glyph, model),
                                                       model, face)
    svg = st.animation(c, pairs, face, viewbox=box)
    svg.set("data-order-source", origin)
    svg.set("data-method", "lightgbm")
    row = dict(character=c, group=group, trained=c in log, reference=source,
               baseline_bytes=baseline.stat().st_size if baseline else None,
               blind_iou=raw, raw_count=raw_count, order_source=origin, review_strokes=flagged)
    for prefix, cuts in [("", pairs), ("old_", old)]:
        if not cuts:
            continue
        values = metrics(paths_of(cuts, False), glyph, target, reference)
        row.update({prefix+k: v for k, v in values.items()})
    destination = destination or inputs.output(face.slug)/f"{c}.svg"
    ET.ElementTree(svg).write(destination, encoding="utf-8")
    assert len(read_svg(destination)) == len(pairs)
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()}


def files(directory):
    if not directory:
        return {}
    if not directory.is_dir():
        raise SystemExit(f"Missing SVG directory: {directory}")
    if (directory/"manifest.csv").exists():
        with (directory/"manifest.csv").open(encoding="utf-8-sig") as src:
            return {r["character"]: directory/r["filename"] for r in csv.DictReader(src)}
    return {p.name[0]: p for p in directory.glob("*.svg")
            if len(p.stem) == 1 or p.name[1] == "-"}


def review(rows, baseline, mincho, face):
    """Show individual cuts without waiting for each animation to finish."""
    folder = inputs.output(face.slug)
    html = ['''<!doctype html><meta charset="utf-8"><title>TYPEFACE stroke review</title>
<style>body{font:16px system-ui;max-width:1000px;margin:auto;padding:16px}
section{border-top:1px solid #aaa;margin-top:20px}svg{width:32%;vertical-align:top}
header{position:sticky;top:0;background:white;padding:10px}input{width:50%}
span{display:inline-block;width:32%;text-align:center}</style>
<header><span>Existing TYPEFACE</span><span>LightGBM</span><span>Mincho</span>
<p>Highlight stroke <input type="range" value="0" min="0" oninput="show(this.value)">
<b>all</b></p></header>'''.replace("TYPEFACE", face.name)]
    for row in rows:
        c = row["character"]
        html.append(f'<section><h2><a href="{c}.svg">{c}</a> · {row["group"]}</h2>')
        html.append(f'<p>{row["strokes"]} strokes · {escape(row["order_source"])}</p>')
        if row["review_strokes"]:
            html.append(f'<p>Check stroke positions: {row["review_strokes"]}</p>')
        for path, up in [(baseline.get(c), False), (folder/f"{c}.svg", False), (mincho.get(c), True)]:
            if not path:
                html.append("<span>Not supplied</span>")
                continue
            transform = 'translate(0 900) scale(1 -1)' if up else ''
            box = "0 0 1024 1024" if up else parse(path).getroot().get("viewBox")
            html.append(f'<svg viewBox="{escape(box)}"><g transform="{transform}">')
            for i, (d, _) in enumerate(read_svg(path)):
                html.append(f'<path fill="hsl({i*137%360} 65% 38%)" d="{escape(d)}">'
                            f'<title>Stroke {i+1}</title></path>')
            html.append("</g></svg>")
        html.append("</section>")
    html.append('''<script>
const groups = [...document.querySelectorAll("g")];
document.querySelector("input").max = Math.max(...groups.map(g=>g.children.length));
function show(n) {
  document.querySelector("b").textContent = +n || "all";
  groups.forEach(g=>[...g.children].forEach((p,i)=>{
    p.style.opacity = +n && i+1 != n ? .08 : 1;
  }));
}
</script>''')
    (folder/"review.html").write_text("\n".join(html), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=int, metavar="N",
                        help="train on N examples instead of the whole dataset")
    parser.add_argument("--retrain", action="store_true",
                        help="retrain on the whole dataset, including --reviewed/--rejected")
    parser.add_argument("--largest", type=int, help="largest existing SVGs (requires --baseline)")
    parser.add_argument("--chars", help="only these characters unless --largest is also given")
    parser.add_argument("--all", action="store_true", help="export all Han glyphs in the font")
    parser.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 12))
    parser.add_argument("--resume", action="store_true", help="reuse successful batch results")
    parser.add_argument("--archive", action="store_true", help="verify and ZIP the full export")
    parser.add_argument("--rejected", type=Path, help="wrong-join feedback from review/apply.py")
    parser.add_argument("--review-weight", type=float, default=8,
                        help="sample weight for --reviewed characters (default: 8)")
    inputs.arguments(parser)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if args.all and (args.chars or args.largest is not None):
        parser.error("--all cannot be combined with --chars or --largest")
    if args.retrain and args.train is not None:
        parser.error("use either --retrain or --train N")
    if args.resume and (args.train or args.retrain):
        parser.error("start a new export after retraining")
    if not args.all and (args.resume or args.archive):
        parser.error("--resume and --archive require --all")
    face, font = inputs.select(args)
    folder = inputs.output(face.slug)
    baseline, mincho = files(args.baseline), files(args.mincho)
    if baseline and parse(next(iter(baseline.values()))).getroot().get("data-typeface") not in (None, face.slug):
        parser.error("the baseline SVGs must use the selected typeface")
    if args.train is not None and args.train < 4:
        parser.error("--train requires at least four examples")
    if args.largest is not None and args.largest < 0:
        parser.error("--largest must be nonnegative")
    if args.largest and not baseline:
        parser.error("--largest requires a populated --baseline directory")
    limit = args.largest if args.largest is not None else (0 if args.chars else 10)
    largest = (sorted(baseline, key=lambda c: (-baseline[c].stat().st_size, c)) if baseline else COMPLEX)[:limit]
    chars = dict.fromkeys([*(args.chars or SEEN+UNSEEN), *largest])
    if args.fetch:
        for notice in inputs.NOTICES:
            inputs.fetch(*notice)
    sources = [inputs.resolve(args, k) for k in ("hanzi", "hans", "hant", "ja")]
    ids = ordering.decompositions(inputs.resolve(args, "ids"))
    if args.equivalents or args.fetch or (args.data or HERE/"data").joinpath(
            inputs.FILES["equivalents"][0]).exists():
        ordering.add_equivalents(ids, inputs.resolve(args, "equivalents"))
    if args.review_weight < 1:
        parser.error("--review-weight must be at least 1")
    rejected = rejected_joins(args.rejected)
    reviewed_data = {}
    if args.reviewed:
        if not args.reviewed.is_file():
            parser.error(f"Missing reviewed examples: {args.reviewed}")
        reviewed_data = read_data([args.reviewed])[0]
    if args.all:
        import batch
        if args.retrain or args.train or not MODEL.exists():
            training_data = read_data(sources)
            training_data[0].update(reviewed_data)
            train(training_data, None if args.retrain else args.train,
                  set(UNSEEN+COMPLEX), rejected, set(reviewed_data), args.review_weight)
        batch.run(args, font, sources, ids, baseline, mincho, face)
        return
    data = read_data(sources)
    # Reviewed strokes take precedence for matching characters and join the
    # first training source.
    data[0].update(reviewed_data)
    if args.retrain or args.train or not MODEL.exists():
        model, log = train(data, None if args.retrain else args.train,
                           set(largest) | set(UNSEEN+COMPLEX), rejected,
                           set(reviewed_data), args.review_weight)
    else:
        model = lgb.Booster(model_file=str(MODEL))
        log = json.loads(LOG.read_text())
    records = {c: record for c, record in st.font_records(
        iterparse(font, events=("start", "end"))) if c in chars}
    folder.mkdir(parents=True, exist_ok=True)
    rows, failures = [], []
    for c in chars:
        if c not in records and not args.chars and not args.largest:
            print(f"Skipping default example {c}: absent from {face.name}")
            continue
        group = "largest" if c in largest else "seen" if c in log else "unseen"
        try:
            row = evaluate(c, records[c], baseline.get(c), mincho.get(c), data, log,
                           model, group, ids, [p.name for p in sources], face)
        except (KeyError, ValueError, ET.ParseError, pathops.PathOpsError) as exc:
            failures.append(f"{c}: {exc}")
            print(failures[-1])
            continue
        rows.append(row)
        print(c, group, f"{row['raw_count']}/{row['strokes']} raw",
              "continuity", row["continuity"], "Mincho", row["mincho_iou"],
              "glyph", row["glyph_iou"])
    if rows:
        with (folder/"scores.csv").open("w", newline="", encoding="utf8") as stream:
            writer = csv.DictWriter(stream, fieldnames=dict.fromkeys(k for row in rows for k in row))
            writer.writeheader()
            writer.writerows(rows)
        review(rows, baseline, mincho, face)
    if failures:
        raise SystemExit(f"{len(failures)} failed: {failures}")


if __name__ == "__main__":
    main()
