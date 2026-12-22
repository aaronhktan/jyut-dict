"""Prototype Kangxi-radical cut geometry for component templates.

The final outlines in this package always come from the target UKai glyph.
This module only builds alternative *guide templates* (stroke cut geometry and
centerlines): for each Kangxi radical in U+2F00..U+2FD5 it extracts the cut of
the corresponding UKai radical glyph, normalizes it, and applies that geometry
to character components found through the IDS decomposition table.

Predefined cuts use the stroke order/shape guides from the reference graphics
for the radical's canonical ideograph (``unicodedata.normalize("NFKC", ...)``).
When a reference cut is unavailable or degenerate, a small well-guessed
fallback uses connected ink regions and the glyph's principal axis so a
radical geometry is still produced.  The result can be passed to the normal
``contour_strokes`` / ``font_strokes`` cutters as a guide template.
"""

from __future__ import annotations

import argparse
import functools
import sys
import unicodedata
from pathlib import Path

import pathops

import strokes
from animate import DATA_DIR, IDS, components, decompositions, load
from dictionary_data import DEFAULTS

RADICAL_START = 0x2F00
RADICAL_END = 0x2FD5

#: Kangxi radical code point -> canonical unified ideograph (NFKC).
KANGXI_CANONICAL = {
    chr(code): unicodedata.normalize("NFKC", chr(code))
    for code in range(RADICAL_START, RADICAL_END + 1)
}
CANONICAL_RADICAL = {canonical: radical for radical, canonical in KANGXI_CANONICAL.items()}
RADICALS = tuple(KANGXI_CANONICAL)

#: Common component forms whose geometry follows a Kangxi radical.  Keys that
#: are themselves Kangxi canonical forms keep their own radical geometry.
RADICAL_VARIANTS = {
    "亻": "人", "𠆢": "人", "氵": "水", "氺": "水", "忄": "心",
    "扌": "手", "龵": "手", "讠": "言", "訁": "言", "钅": "金",
    "釒": "金", "饣": "食", "飠": "食", "纟": "糸", "糹": "糸",
    "阝": "阜", "⻏": "邑", "⻖": "阜", "礻": "示", "衤": "衣",
    "艹": "艸", "⺿": "艸", "⺮": "竹", "灬": "火", "牜": "牛",
    "犭": "犬", "王": "玉", "耂": "老", "攵": "攴", "⻊": "足",
    "⻗": "雨", "⺼": "肉", "𤣩": "玉",
}
# A variant must not override a canonical Kangxi radical form.
RADICAL_VARIANTS = {
    form: canonical for form, canonical in RADICAL_VARIANTS.items()
    if form not in CANONICAL_RADICAL and canonical in CANONICAL_RADICAL
}

_CUT_CACHE: dict[str, tuple[tuple[str, list[tuple[float, float]]], ...]] = {}
_TEMPLATE_CACHE: dict[str, tuple[tuple[str, list[tuple[float, float]]], ...]] = {}
_GRAPHICS_CACHE = None
_PARTS_CACHE = None


@functools.lru_cache(maxsize=4)
def _font_records(font_path: str):
    """Read UKai records once per font file."""
    from defusedxml.ElementTree import iterparse

    return {
        char: record
        for char, record in strokes.font_records(
            iterparse(Path(font_path), events=("start", "end"))
        )
        if char
    }


@functools.lru_cache(maxsize=1)
def _graphics():
    global _GRAPHICS_CACHE
    if _GRAPHICS_CACHE is None:
        _GRAPHICS_CACHE = load()
    return _GRAPHICS_CACHE


def _parts():
    global _PARTS_CACHE
    if _PARTS_CACHE is None:
        _, _PARTS_CACHE = components(_graphics()[0], IDS)
    return _PARTS_CACHE


def resolve_radical(value: str) -> str:
    """Return the Kangxi radical char for a radical, canonical char, or variant."""
    if value in KANGXI_CANONICAL:
        return value
    canonical = KANGXI_CANONICAL.get(value, value)
    if canonical in CANONICAL_RADICAL:
        return CANONICAL_RADICAL[canonical]
    variant = RADICAL_VARIANTS.get(value)
    if variant and variant in CANONICAL_RADICAL:
        return CANONICAL_RADICAL[variant]
    raise KeyError(f"No Kangxi radical for {value!r}")


def canonical_ideograph(radical: str) -> str:
    return KANGXI_CANONICAL[resolve_radical(radical)]


def _normalize_pairs(pairs):
    """Normalize guide strokes into a common 0..1000 box."""
    parsed = [(strokes.outline(data), list(points)) for data, points in pairs]
    if not parsed:
        raise ValueError("No radical strokes to normalize")
    union = strokes.union([path for path, _ in parsed])
    left, top, right, bottom = union.bounds
    width = max(right - left, 1e-6)
    height = max(bottom - top, 1e-6)
    sx, sy = 1000.0 / width, 1000.0 / height
    normalized = []
    for path, points in parsed:
        moved = path.transform(sx, 0, 0, sy, -left * sx, -top * sy)
        moved_median = [
            [round((x - left) * sx, 3), round((y - top) * sy, 3)]
            for x, y in points
        ]
        normalized.append((strokes.commands(moved), moved_median))
    return tuple(normalized)


def _template_pairs(canonical: str):
    """Predefined reference guide geometry for the canonical ideograph."""
    reference, _ = _graphics()
    return reference.get(canonical)


def _guess_cut(record, template):
    """Well-guessed fallback when no reference cut can be applied."""
    # The reference guides themselves are already ordered stroke geometry; as
    # a guess they are preferable to a single blob.  If even those are absent,
    # use the outline's connected regions or its principal axis.
    if template:
        return [(data, points) for data, points in template]
    _, ascent, _ = record
    raw = pathops.simplify(
        strokes.outline(record[0]).transform(1, 0, 0, -1, 0, ascent)
    )
    regions = strokes.ink_regions(raw) or [raw]
    pairs = []
    for region in regions:
        left, top, right, bottom = region.bounds
        if right - left >= bottom - top:
            median = [[(left + right) / 2, (top + bottom) / 2],
                      [left + right, (top + bottom) / 2]]
        else:
            median = [[(left + right) / 2, (top + bottom) / 2],
                      [(left + right) / 2, bottom]]
        pairs.append((strokes.commands(region), median))
    return pairs


def radical_cut(radical: str, *, font=DATA_DIR / DEFAULTS["font"], cache=None):
    """Return normalized stroke cut geometry for a Kangxi radical.

    The geometry is taken from the radical's UKai glyph; only guides are
    returned (the normalized outlines are used as shape guides by the normal
    cutters, never as final character outlines).
    """
    key = resolve_radical(radical)
    target_cache = _CUT_CACHE if cache is None else cache
    if key in target_cache:
        return target_cache[key]
    canonical = KANGXI_CANONICAL[key]
    template = _template_pairs(canonical)
    # Predefined path: cut the UKai radical glyph using the ordered reference
    # geometry for its canonical ideograph.
    records = _font_records(str(Path(font)))
    record = records[key]
    try:
        pairs, _ = strokes.font_strokes(record, template, char=key)
        result = _normalize_pairs(pairs)
    except (ValueError, IndexError, pathops.PathOpsError):
        result = _normalize_pairs(_guess_cut(record, template))
    target_cache[key] = result
    return result


def radical_template(char: str):
    """Build a guide template for ``char`` from Kangxi-radical component cuts.

    Returns ``(template, source)`` where ``template`` is an ordered list of
    ``(path_data, median)`` guides in the composed layout coordinate space.
    The target glyph's outlines are not touched.
    """
    char = unicodedata.normalize("NFKC", char)
    if char in _TEMPLATE_CACHE:
        return _TEMPLATE_CACHE[char], "kangxi-radicals"
    graphics, _ = _graphics()
    parts = _parts()
    base = dict(graphics)
    replaced = []
    visited = set()
    frontier = [char]
    while frontier:
        token = frontier.pop()
        if token in visited:
            continue
        visited.add(token)
        if token in CANONICAL_RADICAL or token in RADICAL_VARIANTS:
            canonical = KANGXI_CANONICAL.get(token, RADICAL_VARIANTS.get(token))
            if canonical and canonical in CANONICAL_RADICAL:
                radical = CANONICAL_RADICAL[canonical]
                base[token] = list(radical_cut(radical))
                replaced.append(radical)
                continue
        decomposition = parts.get(token)
        if decomposition:
            frontier.extend(
                c for c in decomposition
                if not 0x2FF0 <= ord(c) <= 0x2FFB
            )
    # Force the requested character through decomposition so direct reference
    # graphics do not bypass the radical component geometry.
    base.pop(char, None)
    if char not in parts:
        raise KeyError(f"No IDS decomposition for {char!r}")
    compose, _ = components(base, IDS)
    template = compose(char)
    result = tuple(template)
    _TEMPLATE_CACHE[char] = result
    return result, "kangxi-radicals" + (
        ":" + ",".join(sorted(set(replaced))) if replaced else ""
    )


def split_character(char: str, *, font=DATA_DIR / DEFAULTS["font"],
                    endcaps=False):
    """Cut a UKai character using its radical-component guide template."""
    record = _font_records(str(Path(font)))[char]
    template, source = radical_template(char)
    automatic = strokes.contour_strokes(record, template, char=char,
                                        endcaps=endcaps)
    if automatic is not None:
        return automatic, "perimeter", source
    pairs, method = strokes.font_strokes(record, template, char=char)
    return pairs, method, source


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Prototype: cut a UKai character with Kangxi radical guides"
    )
    parser.add_argument("-c", "--character", required=True)
    parser.add_argument("--font", type=Path, default=DATA_DIR / DEFAULTS["font"])
    parser.add_argument("--endcaps", action="store_true")
    args = parser.parse_args(argv)
    if len(args.character) != 1:
        parser.error("--character requires one character")
    pairs, method, source = split_character(
        args.character, font=args.font, endcaps=args.endcaps
    )
    print(f"{args.character}: {len(pairs)} strokes ({method}, {source})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
