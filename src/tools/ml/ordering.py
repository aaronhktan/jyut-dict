"""Compose ordered pen guides and match the learned contours to them."""
import csv
import itertools

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist


def decompositions(path):
    with path.open(encoding="utf-8-sig") as stream:
        return {r[1]: r[2].split("[")[0].split("$")[0].lstrip("^")
                for r in csv.reader(stream, delimiter="\t") if len(r) >= 3}


def add_equivalents(ids, path):
    """Allow radicals to inherit the ordered guides of their Unicode equivalents."""
    with path.open(encoding="utf8") as src:
        for line in src:
            line = line.partition("#")[0].strip()
            if not line:
                continue
            codes, equivalent = line.split(";")
            ends = [int(x, 16) for x in codes.split("..")]
            for code in range(ends[0], ends[-1]+1):
                ids[chr(code)] = chr(int(equivalent, 16))
    ids.update({"⺾": "艹", "⺿": "艹", "艹": "艹", "⻁": "虎",
                "𣏵": "⿰木月"})


# Components without a standalone labeled counterpart. Coordinates are pen
# guides in a 10 x 10 box, not replacement outlines.
RADICAL_PENS = {
    "⺑": [[(3, 1), (1, 4)], [(5, 0), (9, 4)], [(3, 4), (3, 7), (1, 9)],
           [(3, 4), (6, 4), (6, 9), (9, 9), (9, 7)]],
    "⺸": [[(3, 0), (4, 3)], [(1, 2), (3, 2)], [(6, 0), (5, 3)], [(6, 1), (9, 1)],
           [(0, 4), (10, 4)], [(2, 6), (8, 6)], [(5, 4), (5, 10)]],
    "⻇": [[(4, 0), (1, 3)], [(4, 1), (7, 1), (5, 3)], [(2, 3), (2, 7), (0, 10)],
           [(2, 3), (8, 3), (8, 10), (7, 9)], [(5, 4), (3, 6)], [(5, 5), (7, 6)],
           [(5, 6), (3, 8)], [(5, 7), (7, 8)]],
    "⻕": [[(6, 0), (3, 2)], [(2, 2), (2, 10)]] +
          [p for y in (2, 5, 8) for p in ([(2, y), (8, y), (8, y+1)], [(2, y+1), (8, y+1)])],
    "⻡": [[(x, 0), (x-1, 2), (x, 4)] for x in (3, 5, 7)] +
          [[(0, 5), (10, 5)], [(5, 5), (4, 6)], [(3, 6), (3, 10)],
           [(3, 6), (7, 6), (7, 10)], [(3, 7), (6, 7)], [(3, 8), (6, 8)], [(3, 10), (7, 10)]],
}


def fit(pens, box):
    pts = np.concatenate(pens)
    lo = pts.min(0)
    span = np.ptp(pts, axis=0)
    # Center flat strokes instead of pulling a horizontal line to the top.
    return [(p-lo-span/2)/np.where(span > 0, span, 1)*(box[2:]-box[:2])
            +(box[2:]+box[:2])/2 for p in pens]


def layout(op, parts, first):
    """Relative writing regions in a unit square, y down."""
    def place(i, *box):
        return fit(parts[i], np.array(box))

    if op in "⿲⿳":
        return sum([place(i, i/3, 0, (i+1)/3, 1) if op == "⿲"
                    else place(i, 0, i/3, 1, (i+1)/3) for i in range(3)], [])
    a, b = parts
    split = np.clip(len(a)/(len(a)+len(b)), .27, .73)
    if op == "⿰":
        x = .15 + .7*split
        if first in "亻忄扌氵言纟讠阝":
            x = .28
        return place(0, 0, .05, x-.035, .95)+place(1, x+.035, 0, 1, 1)
    if op == "⿱":
        y = .14 if first in "艹宀冖亠" else .18+.64*split
        return place(0, .06, 0, .94, y-.03)+place(1, 0, y+.03, 1, 1)
    outer = place(0, 0, 0, 1, 1)
    if op == "⿺" and first == "走":
        # 走 wraps under its neighbour; only the final sweep spans the width.
        return place(0, 0, .03, .45, 1)[:-1]+outer[-1:]+place(1, .45, 0, 1, .82)
    if op == "⿺":
        inner = place(1, .32, 0, 1, .78)
        return inner+outer if first in "辶廴" else outer+inner
    if op == "⿸":
        if first == "庳":
            roof = place(0, 0, 0, 1, .64)
            roof[2] = outer[2]
            return roof+place(1, .16, .62, 1, 1)
        return outer+place(1, .16, .51, 1, 1)
    if op == "⿴" and first == "囗":
        return outer[:2]+place(1, .2, .2, .8, .8)+outer[2:]
    if op == "⿷" and first == "匚":
        return outer[:1]+place(1, .22, .19, 1, .8)+outer[1:]
    if op == "⿵":
        return outer+place(1, .23, .38, .77, .93)
    raise ValueError(f"unsupported enclosure {op}{first}")


def templates(c, data, ids, names, ancestors=()):
    """Keep one alternative per stroke count, preferring Chinese sources."""
    variants = {}
    for src, name in zip(data, names, strict=True):
        if c in src:
            pens = [np.array(median, float)*[1, -1] for _, median in src[c]]
            variants.setdefault(len(pens), (pens, f"{c}:{name}", None))
    if variants:
        return variants
    if c in RADICAL_PENS:
        pens = [np.asarray(p, float) for p in RADICAL_PENS[c]]
        return {len(pens): (pens, f"{c}:radical guide", None)}
    if c == "𨭤":
        left = templates("金", data, ids, names)[8][0]
        roof = templates("广", data, ids, names)[3][0]
        upper = templates("曲", data, ids, names)[6][0]
        lower = templates("舛", data, ids, names)[6][0]
        right = (fit(roof, np.array([0, 0, 10, 10])) +
                 fit(upper, np.array([3, 2, 9, 5])) + fit(lower, np.array([2, 6, 10, 10])))
        return {23: (left+right, "⿰金⿸广⿱曲舛", (0, [(8, None), (15, None)]))}
    # In 𢇍 the four 幺 and crossbar share their writing order with 㡭,
    # followed by two short boundary strokes instead of one bent stroke.
    if c == "𢇍" and "㡭" in data[0]:
        donor = templates("㡭", data, ids, names)[14][0]
        interior = fit(donor[:13], np.array([.08, 0, .92, .86]))
        sides = [np.array([[.04, .60], [.04, 1], [.96, 1]]),
                 np.array([[.96, .10], [.96, 1]])]
        return {15: (interior+sides, "𢇍:㡭+sides", None)}
    # The pinned IDS data predates this extension. The central dragon
    # shares its row with the left and right clouds.
    inferred = c == "𱁬" and c not in ids
    spec = "⿳雲⿲雲龍雲⿰龍龍" if inferred else ids.get(c)
    if c in ancestors or not spec or c == spec:
        raise ValueError(f"missing component {c}")
    tokens = iter(spec)

    def parse():
        token = next(tokens, None)
        if not token:
            raise ValueError(f"incomplete IDS for {c}")
        if token not in "⿰⿱⿲⿳⿴⿵⿶⿷⿸⿹⿺⿻":
            return token, templates(token, data, ids, names, ancestors+(c,))
        children = [parse() for _ in range(3 if token in "⿲⿳" else 2)]
        results = {}
        for items in itertools.product(*(v.values() for _, v in children)):
            pens, origins, trees = zip(*items)
            combined = layout(token, pens, children[0][0])
            tree = None
            if token in "⿰⿱⿲⿳":
                tree = (int(token in "⿱⿳"), [(len(p), t) for p, t in zip(pens, trees)])
            results.setdefault(len(combined), (combined, token+" ".join(origins), tree))
        return token, results

    _, result = parse()
    if next(tokens, None) is not None:
        raise ValueError(f"ambiguous IDS for {c}")
    if inferred:
        return {n: (pens, "inferred: "+source, tree) for n, (pens, source, tree) in result.items()}
    return result


def sample(p):
    dist = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return np.stack([np.interp(np.linspace(0, dist[-1], 24), dist, x) for x in p.T], 1)


def describe(points):
    """Center, extent and direction tensor (invariant to pen reversal)."""
    center = points.mean(0)
    cov = np.cov(points.T)
    return np.r_[center, np.ptp(points, axis=0)*.33,
                 33*cov.ravel()/max(1, np.trace(cov))]


def regions(tree, clouds):
    """Partition a stacked/side-by-side IDS before matching within each part."""
    order = np.arange(len(clouds))
    if not tree:
        yield order, order
        return
    axis, parts = tree
    centers = np.array([p.mean(0) for p in clouds])
    ranked = np.argsort(centers[:, axis])
    start = 0
    for n, subtree in parts:
        group = ranked[start:start+n]
        for rows, cols in regions(subtree, [clouds[i] for i in group]):
            yield rows+start, group[cols]
        start += n


def placement(pens, tree, clouds):
    guides = list(pens)
    blocked = np.ones((len(pens), len(pens)), bool)
    for rows, cols in regions(tree, clouds):
        pixels = np.concatenate([clouds[i] for i in cols])
        lo, hi = pixels.min(0), pixels.max(0)
        inset = np.minimum(7, (hi-lo)*.12)
        fitted = fit([pens[i] for i in rows], np.r_[lo+inset, hi-inset])
        for i, pen in zip(rows, fitted):
            guides[i] = pen
        blocked[np.ix_(rows, cols)] = False
    features = cdist([describe(sample(g)) for g in guides], [describe(p) for p in clouds])
    features[blocked] = np.inf
    return guides, features


def mismatch(pens, tree, clouds):
    """Approximate assignment error on exposed arcs during split selection."""
    _, costs = placement(pens, tree, clouds)
    return costs[linear_sum_assignment(costs)].sum()


def choose_count(variants, clouds):
    """Prefer variants that put component boundaries in gaps between ink."""
    def score(n):
        _, _, tree = variants[n]
        score = 12*abs(n-len(clouds))
        if tree:
            axis, parts = tree
            ordered = sorted(clouds, key=lambda p: p[:, axis].mean())
            for pos in np.cumsum([k for k, _ in parts])[:-1]:
                if 0 < pos < len(ordered):
                    end = max(p[:, axis].max() for p in ordered[:pos])
                    start = min(p[:, axis].min() for p in ordered[pos:])
                    score += np.clip(end-start, -12, 60)
        return score
    return min(variants, key=score)


def match(pens, tree, masks, frame, overlap=None):
    """Global one-to-one match, followed by local pen registration."""
    scale, dx, dy = frame
    clouds = [np.column_stack(np.nonzero(mask)[::-1]) for mask in masks]
    if any(len(p) < 2 for p in clouds):
        raise ValueError("empty learned stroke")
    guides, features = placement(pens, tree, clouds)
    distances = np.zeros_like(features)
    for i, g in enumerate(guides):
        line = np.ones(masks[0].shape, np.uint8)
        cv2.polylines(line, [np.rint(g).astype(np.int32)], False, 0)
        field = cv2.distanceTransform(line, cv2.DIST_L2, 5)
        for j, p in enumerate(clouds):
            distances[i, j] = field[p[:, 1], p[:, 0]].mean()
    for j, mask in enumerate(masks):
        outside = cv2.distanceTransform((~mask).astype(np.uint8), cv2.DIST_L2, 5)
        for i, g in enumerate(guides):
            x, y = np.rint(sample(g)).astype(int).clip(0, 511).T
            distances[i, j] += outside[y, x].mean()
    cost = features+.65*distances
    if overlap is not None:
        # Reward consistent stroke boundaries as well as the pen path. Keep
        # the original geometric error for the review flag.
        adjusted = cost-100*overlap
    else:
        adjusted = cost
    _, order = linear_sum_assignment(adjusted)
    fitted = []
    for g, j in zip(guides, order):
        pts = clouds[j]
        lo, hi = np.percentile(pts, [4, 96], axis=0)
        factor = np.clip((hi-lo)/np.maximum(np.ptp(g, axis=0), 1), .55, 1.6)
        centered = (g-(g.max(0)+g.min(0))/2)*factor+(hi+lo)/2
        fitted.append(((centered-[dx, dy])/scale).tolist())
    return order, fitted, cost[np.arange(len(order)), order]
