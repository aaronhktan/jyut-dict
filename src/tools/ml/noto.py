"""Noto Sans TC Regular inputs and animation settings."""
import math

slug = "noto-sans-tc"
font_id = "NotoSansTC-Regular"
name = "Noto Sans TC Regular"
filename = "noto-sans-tc-regular.svg"
download = None
license_file = "NotoSansTC-OFL.txt"
notice = f"{name}, Copyright 2014-2021 Adobe. SIL Open Font License 1.1 ({license_file})."


def brush(d, median, unit, measure):
    return 72 * unit, math.ceil(90 * unit)


def split_frames(graph, loops, cost):
    """Pair rectangular counters with their enclosing box (e.g. 或 in 國).

    Keep the top and right sides together for the horizontal turn. Attach
    the opposite inner edges so that each new path closes across the ink.
    """
    rectangles = []
    for loop in loops:
        if len(loop) != 4 or any(len(graph.arcs[i][1]) != 1 or
                                  len(graph.arcs[i][1][0]) != 1 for i in loop):
            continue
        if any(graph.next[i] != j for i, j in zip(loop, loop[1:]+loop[:1])):
            continue
        xs, ys = map(set, zip(*graph.start[loop]))
        if len(xs) != 2 or len(ys) != 2:
            continue
        l, r = sorted(xs)
        t, b = sorted(ys)
        edges = {tuple(graph.start[i]): i for i in loop}
        if len(edges) == 4:
            rectangles.append((l, t, r, b, edges))
    removed, parts = set(), []
    for l, t, r, b, edges in rectangles:
        left = edges[l, b]
        if left in removed or tuple(graph.end[left]) != (l, t):
            continue
        for x, y, u, v, inner in rectangles:
            widths = (x-l, y-t, r-u, b-v)
            if min(widths) <= 0 or max(widths) > min(120, 2*min(widths)):
                continue
            if inner[x, y] in removed or tuple(graph.end[inner[x, y]]) != (x, v):
                continue
            parts.extend([[left, inner[x, y]],
                          [edges[l, t], edges[r, t], inner[u, v], inner[u, y]],
                          [edges[r, b], inner[x, v]]])
            removed.update(edges.values())
            removed.update(inner.values())
            break
    # Keep the three sides together during count correction unless no
    # other split is available.
    for part in parts:
        for i, j in zip(part, part[1:]+part[:1]):
            cost[i, j] = -100
    return [loop for loop in loops if loop[0] not in removed]+parts
