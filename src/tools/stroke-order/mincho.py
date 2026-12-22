"""Match ordered handwriting guides to whole GlyphWiki drawing segments."""

import math

import numpy as np


def chains(raw, count):
    """Enumerate short pen paths, irrespective of KAGE construction order."""
    following = [[j for j, (_, q, *_) in enumerate(raw) if math.dist(p[-1], q[0]) <= 7]
                 for _, p, *_ in raw]

    def extend(path, median):
        yield path, median
        if len(path) < min(4, len(raw) - count + 1):
            for j in following[path[-1]]:
                if j not in path:
                    yield from extend(path + (j,), median + raw[j][1])
            # In 辶 the descending leg and its short tail both end at the
            # corner. Offer the reversed tail only as a continuation.
            if raw[path[-1]][3] == 32:
                for j, (_, points, _, end) in enumerate(raw):
                    if end == 7 and j not in path and points[-1] == median[-1]:
                        yield path + (j,), median + points[::-1]

    for i in range(len(raw)):
        yield from extend((i,), raw[i][1])


def samples(points):
    """Compare centerlines at equal fractions of their length, including turns."""
    lengths = [0]
    for a, b in zip(points, points[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
    positions = [lengths[-1] * i / 6 for i in range(7)]
    x, y = zip(*points)
    return np.stack([np.interp(positions, lengths, x), np.interp(positions, lengths, y)], axis=1)


def assign(costs, masks, size):
    """Find a low-cost disjoint cover. Never accept a partial assignment."""
    choices = [sorted((cost, masks[j], j) for j, cost in enumerate(row) if cost <= 55)
               for row in costs.tolist()]
    if not all(choices):
        return None
    order = sorted(range(len(choices)), key=lambda i: len(choices[i]))
    # Lower bounds permit pruning once a complete match has been found.
    lower = [0.] * (len(order) + 1)
    for i in reversed(range(len(order))):
        lower[i] = lower[i+1] + choices[order[i]][0][0]
    selected = [None] * len(order)
    best = None
    budget = 1500  # Bound work on dense or incompatible regional variants.

    def search(i, remaining, score):
        nonlocal best, budget
        budget -= 1
        if i == len(order):
            if not remaining:
                best = score, selected.copy()
            return
        for cost, mask, j in choices[order[i]]:
            if budget <= 0 or (best and score + cost + lower[i+1] >= best[0]):
                break
            if remaining & mask != mask or (remaining ^ mask).bit_count() < len(order)-i-1:
                continue
            selected[order[i]] = j
            search(i+1, remaining ^ mask, score + cost)

    search(0, (1 << size) - 1, 0.)
    return best


def match_reference(variants, strokes):
    # Reference graphics are y-up in a 1024-unit box; KAGE is y-down in 200.
    guides = np.array([samples(points) for _, points in strokes])
    guides = (guides - [512, 388]) / [4.9, -4.9] + 100
    best = None
    for key, raw in variants.items():
        if len(raw) < len(strokes) or any(len(s[1]) < 2 for s in raw):
            continue
        paths, medians = zip(*chains(raw, len(strokes)))
        # Printed forms often fill a larger box than the handwriting. Fit only
        # for scoring; keep the original KAGE coordinates for the animation.
        ink = np.array([p for _, points, *_ in raw for p in points])
        lo, hi = guides.min(axis=(0, 1)), guides.max(axis=(0, 1))
        scale = np.clip(np.ptp(ink, axis=0) / np.maximum(hi-lo, 1), .75, 1.4)
        aligned = (guides - (lo+hi)/2) * scale + (ink.min(axis=0)+ink.max(axis=0))/2
        delta = aligned[:, None] - np.array([samples(m) for m in medians])
        # Penalize different directions and lengths as well as misplaced ink.
        rms = np.sqrt((delta**2).sum(axis=-1).mean(axis=-1))
        costs = rms + .3 * np.linalg.norm(delta[:, :, -1] - delta[:, :, 0], axis=-1)
        masks = [sum(1 << i for i in path) for path in paths]
        match = assign(costs, masks, len(raw))
        if match and match[0] <= 35 * len(strokes) and (not best or match[0] < best[0]):
            groups = [([poly for i in paths[j] for poly in raw[i][0]], medians[j])
                      for j in match[1]]
            best = match[0], key, groups
    if best:
        return best[1], best[2]
