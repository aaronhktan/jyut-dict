"""Shared stroke graphics paths and SVG outline reader."""

from pathlib import Path

import pathops
from fontTools.svgLib.path import parse_path


REPOS = Path(__file__).resolve().parents[3]
SOURCES = [
    REPOS / "makemeahanzi/graphics.txt",
    REPOS / "animCJK/graphicsZhHans.txt",
    REPOS / "animCJK/graphicsZhHant.txt",
]


def outline(d):
    path = pathops.Path()
    parse_path(d, path.getPen())
    return path
