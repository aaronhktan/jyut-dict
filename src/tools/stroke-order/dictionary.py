"""Export all distinct Han characters in the dictionary, with provenance logs."""

import argparse
import csv
import itertools
import json
import math
import shutil
import sqlite3
import subprocess
import unicodedata
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from defusedxml.ElementTree import iterparse
import cv2
import numpy as np
import pathops

import strokes as segmentation
from animate import animation, components, fit, frequencies, load
from dictionary_data import DEFAULTS, add_inputs, download, prepare
from mincho import match_reference
from strokes import DATA, NOTO, TYPEFACES, MissingGlyph, font_records, font_strokes, outline
from ukai import reviewed_body_medians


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
    x, y = np.rint(samples).astype(int).transpose(1, 0, 2).clip(0, segmentation.SIZE-1)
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

    angled = []
    for point, index in unique:
        start = at(along[index] - window)
        end = at(along[index] + window)
        u, v = np.array(point) - start, end - np.array(point)
        if np.linalg.norm(u) and np.linalg.norm(v):
            turn = math.degrees(math.atan2(u[0]*v[1]-u[1]*v[0], u @ v))
            if turn < -threshold:
                angled.append((point, turn))
    for point in segmentation.inward_corners(contour):
        if all(math.dist(point, q[0]) > 6 for q in angled):
            angled.append((point, -90))
    angled.sort(key=lambda item: -abs(item[1]))
    kept = []
    for point, turn in angled:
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


def contour_paths(body, template, aligned, medians, registration, scale, dx, dy, inverse):
    """Turn font contour arcs into whole strokes, using guides only for labels."""
    arcs, contour_ids = [], []
    for index, contour in enumerate(body.contours):
        parts = list(segmentation.arcs(contour, set(contour_marks(contour))))
        if not parts:
            return None
        for start, edges in parts:
            arcs.append((start, edges))
            contour_ids.append(index)
    n = len(medians)
    if not n <= len(arcs) <= n * 8:
        return None
    costs = arc_costs(arcs, aligned, medians, scale, np.array([dx, dy]))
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
                                0, segmentation.SIZE - 1)
                hits = [j for j, mask in enumerate(aligned) if mask[pixel[1], pixel[0]]]
                median = medians[owner]
                t1 = median_fraction(median, end)
                t2 = median_fraction(median, following)
                terminal = (t1 <= .25 and t2 <= .25) or (t1 >= .75 and t2 >= .75)
                length = sum(math.dist(a, b) for a, b in zip(median, median[1:]))
                width = (float(np.count_nonzero(aligned[owner])) / (scale * scale)
                         / max(length, 1e-9)) if length else 0
                chord = math.dist(end, following)
                if terminal and chord <= 1.25 * max(width, 1e-9):
                    # A small terminal gap gets a rounded brush cap.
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
                math.dist(arcs[a][1][-1][-1], arcs[b][0])
                for a, b in zip(arr, arr[1:] + arr[:1])))
            chosen, best_score = None, -1
            for arrangement in ordered_arrangements:
                # Merge contiguous arcs before deciding between a straight bridge
                # and a rounded terminal cap.
                chains, chain_contours, last_end = [], [], None
                for index in arrangement:
                    start, edges = arcs[index]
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
            covered = segmentation.union(paths)
            difference = pathops.op(body, covered, pathops.PathOp.XOR)
            if difference.area <= .05:
                return paths
            missing = pathops.op(body, covered, pathops.PathOp.DIFFERENCE)
            if not allow_missing or missing.area > min(.01 * body.area, 2000):
                return None
            # Rounded cap heuristics can leave small slivers at three-way
            # junctions. Return them to a touching stroke without altering the
            # exposed font contour.
            for piece in segmentation.ink_regions(missing) or [missing]:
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
            difference = pathops.op(body, segmentation.union(paths), pathops.PathOp.XOR)
            if difference.area > .001 * body.area or difference.area > .05:
                return None
        except pathops.PathOpsError:
            return None
        return paths

    def score_candidate(candidate):
        hits = sum(path.contains(tuple(point))
                   for path, median in zip(candidate, medians, strict=True)
                   for point in median)
        overlap = sum(path.area for path in candidate) - segmentation.union(candidate).area
        return hits, -overlap, path_guide_score(candidate, medians)

    ranks = np.argsort(-votes, axis=1)
    margin = [votes[i, ranks[i, 0]] - votes[i, ranks[i, 1]] for i in range(len(arcs))]
    candidates = sorted(range(len(arcs)), key=lambda i: margin[i])[:8]

    result = build(owners)
    if result is not None:
        return result
    filled = build(owners, allow_missing=True)

    def prefer(paths):
        if filled is None:
            return paths
        return filled if score_candidate(filled) > score_candidate(paths) else paths

    # Repair only the least certain arcs, preferring the result closest to the
    # established template cut so uncertain guide regions cannot take over.
    if n > 12 or not arcs:
        return filled
    old = segmentation.vector_cuts(body, template, registration, aligned, inverse)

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
                key = (similarity(paths),
                       -(votes[i, owners[i]] - votes[i, owner]))
                if best is None or key > best[0]:
                    best = key, paths
    if best:
        return prefer(best[1])
    if n <= 12:
        # Two neighboring arcs often need to trade owners together around a
        # fused junction. Search only the least certain arcs and alternatives.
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
                            key = (similarity(paths), -loss)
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
    mask = segmentation.raster(path.transform(scale, 0, 0, scale, dx, dy)) > 0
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
                        0, segmentation.SIZE - 1)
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
        patch = depth[top:min(segmentation.SIZE, y+31), left:min(segmentation.SIZE, x+31)]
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
    mask = segmentation.raster(path.transform(scale, 0, 0, scale, dx, dy)) > 0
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
    ink = segmentation.raster(target) > 0
    distance = cv2.distanceTransform((~ink).astype(np.uint8), cv2.DIST_L2, 3)
    total, count = 0.0, 0
    for median in medians:
        pixels = np.rint(np.asarray(median) * scale + [dx, dy]).astype(int)
        pixels = np.clip(pixels, 0, segmentation.SIZE - 1)
        total += distance[pixels[:, 1], pixels[:, 0]].sum()
        count += len(pixels)
    return total / max(count, 1)


def contour_strokes(record, template, char=None):
    """Reconstruct UKai strokes from its original outline, falling back on ambiguity."""
    d, ascent, _ = record
    glyph = pathops.simplify(outline(d).transform(1, 0, 0, -1, 0, ascent))
    bodies = segmentation.ink_regions(glyph)
    global_fit = None
    if len(bodies) <= 1:
        groups = [(glyph, list(range(len(template))))]
    else:
        try:
            bodies = [body for body in bodies if body.area >= 4]
            target, scale, dx, dy, inverse = segmentation.raster_frame(glyph)
            _, aligned, registration = segmentation.fit(template, target)
            medians = segmentation.brush_paths(template, registration, scale, dx, dy)
            global_fit = (scale, dx, dy, aligned, medians)
            # Assign each guide stroke to the nearest isolated font region,
            # then fill any empty region by moving a stroke from an overfull one.
            masks, fields, median_pixels = [], [], []
            for body in bodies:
                mask = segmentation.raster(body.transform(scale, 0, 0, scale, dx, dy)) > 0
                masks.append(mask)
                fields.append(cv2.distanceTransform((~mask).astype(np.uint8),
                                                   cv2.DIST_L2, 3))
            for median in medians:
                pixels = np.rint(np.asarray(median) * scale + [dx, dy]).astype(int)
                median_pixels.append(np.clip(pixels, 0, segmentation.SIZE - 1))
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
                matched = segmentation.matched_regions(glyph, template)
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
                        bt, bk, bdx, bdy, _ = segmentation.raster_frame(body)
                        _, _, breg = segmentation.fit(local_strokes, bt)
                        raw = segmentation.brush_paths(local_strokes, breg, bk, bdx, bdy)
                        total += ink_distance(raw, bt, bk, bdx, bdy)
                    return total
                if group_error(matched_groups) < group_error(groups):
                    groups = matched_groups
        except (ValueError, IndexError):
            return None
    pieces = [[] for _ in range(len(template))]
    try:
        for body, indices in groups:
            target, scale, dx, dy, inverse = segmentation.raster_frame(body)
            if len(indices) == 1:
                stroke, median = segmentation.cut_region(body, [template[indices[0]]])[0]
                path = outline(stroke)
                median = snap_median(median, path, scale, dx, dy)
                median = ensure_median(median, path, scale, dx, dy)
                pieces[indices[0]].append((path, median, scale, dx, dy))
                continue
            local = [template[i] for i in indices]
            reviewed = reviewed_body_medians(char, body) if char else None
            if reviewed is not None:
                medians = reviewed
                aligned = [np.ones((segmentation.SIZE, segmentation.SIZE), bool)] * len(local)
            else:
                _, aligned, registration = segmentation.fit(local, target)
                raw_medians = segmentation.brush_paths(local, registration, scale, dx, dy)
                if global_fit is not None:
                    gscale, gdx, gdy, global_aligned, global_medians = global_fit
                    candidates = [global_medians[i] for i in indices]
                    if ink_distance(candidates, target, scale, dx, dy) + 4 < ink_distance(
                            raw_medians, target, scale, dx, dy):
                        ys, xs = np.indices((segmentation.SIZE, segmentation.SIZE),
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
                                  scale, dx, dy, inverse)
            if reviewed is None:
                adjusted_masks = [mask.copy() for mask in aligned]
                adjusted = [list(points) for points in raw_medians]
                segmentation.realign_guides(target, adjusted_masks, adjusted,
                                           scale, dx, dy)
                adjusted = [snap_median(median, body, scale, dx, dy)
                            for median in adjusted]
                alt = contour_paths(body, local, adjusted_masks, adjusted, registration,
                                    scale, dx, dy, inverse)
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
            path = segmentation.union([item[1] for item in parts])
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
        result[index] = (segmentation.commands(path), median)
    if any(pair is None for pair in result):
        return None
    return result


# Render requested GlyphWiki skeletons into centerlines and polygons.
# KAGE installs under --engine; this helper is code, not downloaded data.
KAGE_RENDERER = r"""
const fs = require("node:fs");
const path = require("node:path");
const dir = path.resolve(process.argv[2]);
const { Kage, Polygons } = require(path.resolve(process.argv[3]));
const kage = new Kage();
for (const [key, value] of Object.entries(JSON.parse(fs.readFileSync(path.join(dir, "parts.json"))))) {
  kage.kBuhin.push(key, value);
}
function median(s) {
  const a = [s.x1,s.y1], b = [s.x2,s.y2], c = [s.x3,s.y3], d = [s.x4,s.y4];
  function curve(...pts) {
    return Array.from({length: 9}, (_, i) => {
      const t = i / 8;
      let p = pts;
      while (p.length > 1) {
        p = p.slice(1).map((q, j) => q.map((v, k) => v*t + p[j][k]*(1-t)));
      }
      return p[0];
    });
  }
  switch (s.a1_100) {
    case 1: return [a,b];
    case 2: return curve(a,b,c);
    case 3: case 4: return [a,b,c];
    case 6: return curve(a,b,c,d);
    case 7: return [a,...curve(b,c,d)];
    case 12: return [...curve(a,b,c),d];
    default: return [];
  }
}
function render(key) {
  const data = kage.kBuhin.search(key);
  const strokes = kage.getEachStrokes(data);
  const polygons = new Polygons();
  const groups = [];
  for (const [i, draw] of kage.kFont.getDrawers(strokes).entries()) {
    const s = strokes[i];
    const pos = polygons.array.length;
    if (s.a1_100 === 0 && !s.a2_opt) {
      const {x1, y1, x2, y2} = s;
      for (const group of groups) {
        const inside = group[0].some(p => p.array.every(pt =>
          x1 <= pt.x && pt.x <= x2 && y1 <= pt.y && pt.y <= y2));
        if (!inside) continue;
        group[1] = group[1].map(([x,y]) => {
          if (s.a2_100 === 98) return [x1+x2-x,y];
          if (s.a2_100 === 97) return [x,y1+y2-y];
          if (s.a2_100 === 99 && !s.a3_opt) {
            if (s.a3_100 === 1) return [x1+y2-y,y1+x-x1];
            if (s.a3_100 === 2) return [x1+x2-x,y1+y2-y];
            if (s.a3_100 === 3) return [x1+y-y1,y2+x1-x];
          }
          return [x,y];
        });
      }
    }
    draw(polygons);
    if (polygons.array.length > pos) {
      groups.push([polygons.array.slice(pos), median(s), s.a2_100, s.a3_100]);
    }
  }
  return groups.map(([shapes, points, start, end]) => [
    shapes.map(p => p.array.map(({x,y}) => [x,y])), points, start, end
  ]);
}
for (const [c, keys] of Object.entries(JSON.parse(fs.readFileSync(path.join(dir, "requests.json"))))) {
  const results = {};
  for (const key of keys) {
    const strokes = render(key);
    if (strokes.length) results[key] = strokes;
  }
  console.log(JSON.stringify([c, results]));
}
"""


def inventory(db):
    # Numeric ranges include Extension J even on Python builds using older UCDs.
    ranges = [(0x2E80, 0x2FDF), (0x31C0, 0x31EF), (0x3400, 0x4DBF),
              (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x20000, 0x2A6DF),
              (0x2A700, 0x2EE5F), (0x2F800, 0x2FA1F), (0x30000, 0x3347F)]
    origin = {}
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        # The portable release predates the examples table rename.
        modern = conn.execute("SELECT 1 FROM sqlite_master WHERE name='examples'").fetchone()
        examples = "examples" if modern else "chinese_sentences"
        translations = (("example_translations", "translation") if modern
                        else ("nonchinese_sentences", "sentence"))
        fields = [("entries", "traditional,simplified"), (examples, "traditional,simplified"),
                  ("definitions", "definition"), translations]
        for table, columns in fields:
            found = set()
            for row in conn.execute(f"SELECT {columns} FROM {table}"):
                for text in row:
                    found.update(text or "")
            for c in found:
                if c == "〇" or any(lo <= ord(c) <= hi for lo, hi in ranges):
                    origin.setdefault(c, table)
    return origin


def font_chars(path):
    chars = set()
    for _, node in iterparse(path):
        if node.tag.split("}")[-1] == "glyph" and node.get("d", "").strip():
            chars.add(node.get("unicode"))
        node.clear()
    return chars


def stroke_data(unihan, order):
    with ZipFile(unihan) as archive:
        counts = {chr(int(key[2:], 16)): int(value.split()[0])
                  for line in archive.read("Unihan_IRGSources.txt").decode().splitlines()
                  if "\tkTotalStrokes\t" in line for key, _, value in [line.split("\t")]}
    with order.open(encoding="utf-8") as stream:
        orders = {r[1]: r[4] for r in csv.reader(stream, delimiter="\t") if len(r) >= 5}
    return counts, orders


def prepare_kage(directory, chars, dump, versions):
    # Follow nested component references, including pinned historical versions.
    # Scan the dumps in passes rather than loading a GB of unrelated records.
    candidates = {c: [f"u{ord(c):x}{suffix}" for suffix in ("-g", "-h", "-t", "")]
                  for c in chars}
    wanted = {name for names in candidates.values() for name in names}
    records = {}
    while wanted:
        keys = {name.replace("@", "\\@").encode() for name in wanted}
        for versioned, filename in [(False, dump), (True, versions)]:
            if not any(("@" in k) == versioned for k in wanted):
                continue
            with filename.open("rb") as stream:
                for line in stream:
                    name, _, rest = line.partition(b"|")
                    name = name.strip()
                    if name in keys:
                        records[name.decode().replace("\\@", "@")] = rest.partition(b"|")[2].strip().decode()
        wanted = {part.split(":")[7] for key in wanted for part in records.get(key, "").split("$")
                  if part.startswith("99:")} - records.keys()
    requests = {c: [key for key in keys if key in records] for c, keys in candidates.items()}
    (directory/"parts.json").write_text(json.dumps(records))
    (directory/"requests.json").write_text(json.dumps(requests))


def kage_shapes(args, chars):
    if not chars:
        return
    with TemporaryDirectory(dir=args.output) as directory:
        workspace = Path(directory)
        prepare_kage(workspace, chars, args.dump, args.versions)
        renderer = workspace/"render.cjs"
        renderer.write_text(KAGE_RENDERER, encoding="ascii")
        command = ["node", renderer, directory, args.engine]
        with subprocess.Popen(command, stdout=subprocess.PIPE, encoding="utf-8") as process:
            for line in process.stdout:
                yield json.loads(line)
            if process.wait():
                raise RuntimeError("KAGE rendering failed")


def join_fragments(shapes, count):
    # KAGE often draws the horizontal and vertical legs of a turn separately.
    # Join adjacent, touching ends, prioritising the explicit corner markers.
    joins = []
    for i, (a, b) in enumerate(zip(shapes, shapes[1:])):
        _, p, _, end = a
        _, q, start, _ = b
        gap = math.dist(p[-1], q[0])
        right = p[-1][0] > p[0][0] + 3
        down = q[-1][1] > q[0][1] + 3
        if gap <= 7:
            priority = 0 if end == 2 and start == 22 else 1 if right and down else 2
            joins.append((priority, gap, i))
    needed = max(0, len(shapes)-count) if count else sum(p == 0 for p, _, _ in joins)
    merge = {i for _, _, i in sorted(joins)[:needed]}
    result = []
    for i, (polygons, points, _, _) in enumerate(shapes):
        if i-1 in merge:
            result[-1][0].extend(polygons)
            result[-1][1].extend(points)
        else:
            result.append((polygons, points))
    return result


def kind(points):
    dx = points[-1][0] - points[0][0]
    dy = points[-1][1] - points[0][1]
    if len(points) > 2 and any(abs((x-points[0][0])*dy-(y-points[0][1])*dx)
                               > .21*(dx*dx+dy*dy) for x,y in points[1:-1]):
        return "5"
    if dx > 0 and dy < dx*.25:
        return "1"
    if abs(dx) < dy*.16:
        return "2"
    return "3" if dx < 0 else "4"


def render_skeleton(variants, count, order):
    best = None
    for key, raw in variants.items():
        if not raw or any(len(s[1]) < 2 for s in raw):
            continue
        groups = join_fragments(raw, count)
        kinds = "".join(kind(m) for _, m in groups)
        score = (abs(len(groups)-(count or len(groups))), sum(a != b for a,b in zip(order, kinds)))
        if best is None or score < best[0]:
            best = score, key, groups, kinds
    if not best:
        raise ValueError("No usable skeleton")
    _, key, groups, kinds = best
    # Respect published stroke categories when they match exactly as a multiset.
    # Otherwise retain component order rather than forcing a different variant.
    if order and Counter(kinds) == Counter(order):
        available = list(zip(kinds, groups))
        groups = [available.pop(next(i for i,(k,_) in enumerate(available) if k == digit))[1]
                  for digit in order]
    return render_groups(groups), key


def render_groups(groups):
    extent = max(abs(v-100) for shapes,_ in groups for shape in shapes for pt in shape for v in pt)
    scale = min(4.9, 505/extent)

    def point(x,y):
        return round(512+(x-100)*scale), round(388-(y-100)*scale)

    strokes = []
    for shapes, median in groups:
        path = ""
        for shape in shapes:
            pts = [point(*p) for p in shape]
            # Give overlapping pieces the same winding.
            if sum(x*v-y*u for (x,y),(u,v) in zip(pts, pts[1:]+pts[:1])) < 0:
                pts.reverse()
            path += "M" + " ".join(f"{x},{y}" for x,y in pts) + "Z"
        strokes.append((path, [point(*p) for p in median]))
    return strokes


def reference_data(args, chars):
    graphics, sources = load([args.hanzi, args.hans, args.hant, args.ja])
    typeface = getattr(args, "typeface", "ukai")
    if typeface == "ukai" and "角" in graphics and len(graphics["角"]) >= 7:
        # UKai follows the traditional 角 form whose inner vertical ends at
        # the bottom bar: the final 土 uses horizontal, vertical, horizontal.
        graphics = dict(graphics)
        strokes = list(graphics["角"])
        strokes[-2], strokes[-1] = strokes[-1], strokes[-2]
        graphics["角"] = strokes
    ko = args.ko
    for row in map(json.loads, ko.read_text(encoding="utf-8").splitlines()):
        c = row["character"]
        if c in chars and c not in graphics:
            graphics[c] = list(zip(row["strokes"], row["medians"], strict=True))
            sources[c] = f"{ko.parent.name}/{ko.name}"
    compose, parts = components(graphics, args.ids, args.hant)
    with args.babelstone_ids.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.startswith("U+"):
                _, char, desc, *_ = line.strip().split("\t")
                parts.setdefault(char, desc.split("$")[0].lstrip("^"))

    def lookup(c, count, frequent):
        key = unicodedata.normalize("NFKC", c)
        if c in graphics or key in graphics:
            ref = c if c in graphics else key
            strokes = graphics[ref]
            if ref in "粂鑁":  # AnimCJK outlines extend beyond the viewBox.
                strokes = fit(strokes, 29, 29, 995, 995)
            return strokes, sources[ref], ref
        try:
            strokes = compose(key)
        except (KeyError, ValueError, StopIteration, RecursionError):
            return None
        # Reject a single bar or dot stretched to fill an entire component box.
        if (strokes and (count is None or len(strokes) == count or frequent)
                and all(outline(d).area < 110000 for d,_ in strokes)):
            return strokes, "components", parts.get(key, key)

    return graphics, lookup


def single_mincho(char, template):
    """Use the dictionary's local KAGE engine and stroke ordering for one glyph."""
    args = argparse.Namespace(**{key: DATA/name for key, name in DEFAULTS.items()})
    counts, orders = stroke_data(args.unihan, args.order)
    with TemporaryDirectory() as directory:
        args.output = Path(directory)
        for _, variants in list(kage_shapes(args, [char])):
            match = match_reference(variants, template) if template else None
            if match:
                return render_groups(match[1]), "GlyphWiki Mincho (inferred)"
            if variants:
                pairs, _ = render_skeleton(variants, counts.get(char), orders.get(char, ""))
                return pairs, "GlyphWiki Mincho (inferred)"
    raise MissingGlyph(f"No GlyphWiki Mincho skeleton for {char} (U+{ord(char):04X})")


def export(args):
    chars = inventory(args.db)
    noto = args.typeface == "noto-sans-tc"
    mincho = args.typeface == "mincho"
    if not mincho:
        records = {c: rec for c, rec in font_records(iterparse(args.font, events=("start", "end")))
                   if c in chars}
        font = records.keys()
    else:
        font = font_chars(args.font)
    freq = frequencies(args.csv)
    counts, orders = stroke_data(args.unihan, args.order)
    if not mincho:
        missing = [c for c in chars if c not in font]
        if missing:
            print(f"{args.typeface} font missing {len(missing)} characters, skipping them", flush=True)
            # Log first few missing characters for reference
            sample = ", ".join(missing[:20])
            print(f"  Examples: {sample}{'...' if len(missing) > 20 else ''}", flush=True)
        chars = {c: origin for c, origin in chars.items() if c in font}
    _, lookup = reference_data(args, chars)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    rows = {}
    fallback = []

    def save(c, strokes, source, reference, order_source=""):
        name = f"{c}-{freq.get(c, 0)}.svg"
        code = f"U+{ord(c):04X}"
        if unicodedata.normalize("NFD", c) != c:
            name = f"compatibility/{code}/{name}"
        path = out/name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not mincho:
            order_source = source
            contours = (None if noto or source == "GlyphWiki (inferred)"
                        else contour_strokes(records[c], strokes, char=c))
            if contours is not None:
                strokes, method = contours, "perimeter"
            else:
                strokes, method = font_strokes(records[c], strokes, use_contours=noto, char=c)
            if method == "reviewed":
                order_source, reference = "ukai.py", c
            source = "Noto Sans TC Regular" if noto else "AR PL UKai CN"
            svg = animation(c, strokes, order_source, y_down=True, viewbox=records[c][2],
                            typeface=args.typeface,
                            exact_brush=method in ("reviewed", "perimeter"))
            svg.set("data-source", source)
            svg.set("data-method", method)
            svg.set("data-order-source", order_source)
        else:
            svg = animation(c, strokes, source)
        ET.ElementTree(svg).write(path, encoding="utf-8")
        rows[c] = (c, code, name, chars[c], len(strokes), counts.get(c, ""), source, reference,
                   c in font, order_source != "ukai.py", order_source)

    for c in sorted(chars):
        reference = None if mincho else lookup(c, counts.get(c), c in freq)
        if reference:
            save(c, *reference)
        else:
            fallback.append(c)
    print(f"{len(rows)} ready, {len(fallback)} need skeletons", flush=True)
    for c, variants in kage_shapes(args, fallback):
        reference = lookup(c, counts.get(c), c in freq) if mincho else None
        match = match_reference(variants, reference[0]) if reference else None
        if match:
            key, groups = match
            save(c, render_groups(groups), "GlyphWiki Mincho (inferred)", key, reference[1])
            continue
        strokes, key = render_skeleton(variants, counts.get(c), orders.get(c, ""))
        save(c, strokes, "GlyphWiki Mincho (inferred)" if mincho else "GlyphWiki (inferred)",
             key, "skeleton")
    if rows.keys() != chars.keys():
        raise RuntimeError(f"Missing results: {chars.keys()-rows.keys()}")
    header = ("character", "unicode", "filename", "first_table", "strokes", "unihan_strokes",
              "source", "reference", "in_noto_sans_tc" if noto else "in_ukai", "inferred",
              "order_source")
    files = []
    if not mincho:
        files.append(f"missing-{args.typeface}.csv")
        with (out/files[-1]).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("character", "unicode"))
            writer.writerows((c, f"U+{ord(c):04X}") for c in sorted(missing))
    reports = [("manifest", chars.keys()), ("inferred", {c for c, r in rows.items() if r[9]}),
               ("count-review", {c for c,r in rows.items() if r[5] and r[4] != r[5]})]
    if mincho:
        reports.append(("missing-ukai", chars.keys()-font))
    for name, subset in reports:
        files.append(name+".csv")
        with (out/files[-1]).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows[c] for c in sorted(subset))
        print(name, len(subset))
    for src, name in [(args.arphic_license, "ARPHICPL.TXT"),
                      (args.anim_license, "AnimCJK-COPYING.txt"),
                      (args.glyphwiki_license, "GlyphWiki-LICENSE.txt"),
                      (args.unicode_license, "Unicode-LICENSE.txt"),
                      (args.order_license, "order-LICENSE.txt")]:
        shutil.copy(src, out/name)
        files.append(name)
    if noto:
        files.append("NotoSansTC-OFL.txt")
        shutil.copy(args.data/files[-1], out/files[-1])
    with ZipFile(out.with_name(out.name + ".zip"), "w", ZIP_DEFLATED) as archive:
        for name in files + [r[2] for r in rows.values()]:
            archive.write(out/name, f"{out.name}/{name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    add_inputs(parser)
    parser.add_argument("--download-only", action="store_true", help="Prepare inputs and exit")
    parser.add_argument("--typeface", choices=TYPEFACES, default="ukai")
    parser.add_argument("-o", "--output", type=Path,
                        help="Export directory (default: output/dictionary-TYPEFACE)")
    args = parser.parse_args()
    if args.output is None:
        args.output = Path(f"output/dictionary-{args.typeface}")
    try:
        if args.typeface == "noto-sans-tc":
            args.font = args.font or args.data/NOTO.name
            license_path = args.data/"NotoSansTC-OFL.txt"
            if args.offline and not license_path.exists():
                raise FileNotFoundError(license_path)
            download("https://raw.githubusercontent.com/google/fonts/main/ofl/notosanstc/OFL.txt",
                     license_path)
        prepare(args)
    except (OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    if not args.download_only:
        export(args)
