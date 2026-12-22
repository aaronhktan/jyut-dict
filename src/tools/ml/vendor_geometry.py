"""Maintainer utility: snapshot only the project's geometry primitives used by ML."""
import ast
from pathlib import Path
import sys

PARTS = {
    "graphics": "outline",
    "strokes": """SIZE PAD union font_records raster arcs inward_corners contour_marks
        commands ink_regions split_path_components merge_connected_strokes thin_mask
        skeleton_median fit_median ensure_median raster_frame""",
    "animate": "STYLE brush_radius",
}
HEADER = '''"""Local snapshot of project helpers. See vendor_geometry.py for provenance."""
import math
from xml.etree import ElementTree as ET

import cv2
import numpy as np
import pathops
from pathops import PathVerb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.svgLib.path import parse_path
'''


def snapshot(root):
    code = [HEADER]
    for module, names in PARTS.items():
        text = (root/f"{module}.py").read_text(encoding="utf8")
        lines = text.splitlines()
        wanted = set(names.split())
        code.append(f"# From {module}.py")
        for node in ast.parse(text).body:
            if isinstance(node, ast.FunctionDef):
                name = node.name
            elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                name = node.targets[0].id
            else:
                continue
            if name in wanted:
                wanted.remove(name)
                code.append("\n".join(lines[node.lineno-1:node.end_lineno]))
        if wanted:
            raise ValueError(f"Missing helpers: {wanted}")
    target = Path(__file__).with_name("geometry.py")
    # Preserve the local renderer and its font profile API.
    existing = target.read_text(encoding="utf8")
    code.append(existing[existing.index("def animation("):].rstrip())
    target.write_text("\n\n".join(code)+"\n", encoding="utf8")


if __name__ == "__main__":
    snapshot(Path(sys.argv[1]))
