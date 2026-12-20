"""Shared stroke graphics paths and SVG outline reader."""

from pathlib import Path

import pathops
from fontTools.svgLib.path import parse_path


DATA_DIR = Path(__file__).resolve().parent / "data"
SOURCES = [
    DATA_DIR / "makemeahanzi/graphics.txt",
    DATA_DIR / "animCJK/graphicsZhHans.txt",
    DATA_DIR / "animCJK/graphicsZhHant.txt",
]


def outline(d):
    path = pathops.Path()
    parse_path(d, path.getPen())
    return path
