import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pathops

from strokes import SOURCES, UKAI, outline, raster, read_svg, split, union


class StrokeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.svg = self.folder / "十.svg"
        self.svg.write_text(
            '<svg viewBox="0 0 140 120"><g transform="translate(20 10)">'
            '<path transform="scale(2)" d="M0 22H20V0H30V22H50V28H30V50H20V28H0Z"/>'
            '</g></svg>', encoding="utf-8"
        )
        self.graphics = self.folder / "graphics.txt"
        self.graphics.write_text(json.dumps({
            "character": "十",
            "strokes": ["M0 44H100V56H0Z", "M40 0H60V100H40Z"],
        }), encoding="utf-8")

    def check_cross(self, result):
        self.assertEqual(result.get("viewBox"), "0 0 140 120")
        self.assertEqual([p.get("id") for p in result], ["stroke-1", "stroke-2"])
        horizontal, vertical = [outline(p.get("d")) for p in result]
        self.assertEqual(horizontal.bounds[::2], (20, 120))
        self.assertEqual(vertical.bounds[1::2], (10, 110))
        for stroke in (horizontal, vertical):
            self.assertTrue(stroke.contains((70, 60)))
        self.assertAlmostEqual(union([horizontal, vertical]).area, 2960, places=2)

    def test_transformed_paths(self):
        self.check_cross(split(self.svg, "十", [self.graphics]))

    def test_guides(self):
        guides = self.folder / "guides.json"
        guides.write_text("[[[21,60],[119,60]],[[70,11],[70,109]]]")
        self.check_cross(split(self.svg, "十", guides=guides))

    def test_missing_template(self):
        with self.assertRaisesRegex(ValueError, "No stroke template"):
            split(self.svg, "木", [self.graphics])

    def test_font(self):
        self.svg.write_text(
            '<svg><defs><font horiz-adv-x="140"><font-face units-per-em="120" ascent="100"/>'
            '<glyph unicode="十" d="M20 34H60V-10H80V34H120V46H80V90H60V46H20Z"/>'
            '</font></defs></svg>', encoding="utf-8"
        )
        self.check_cross(split(self.svg, "十", [self.graphics]))

    @unittest.skipUnless(UKAI.exists() and SOURCES[0].exists(), "Needs local checkouts")
    def test_ukai(self):
        for char, count in [("木", 4), ("日", 4), ("漢", 14), ("鬱", 29)]:
            with self.subTest(char=char):
                result = split(UKAI, char)
                self.assertEqual(len(result), count)
                paths = [outline(p.get("d")) for p in result]
                actual = union(paths)
                expected, _ = read_svg(UKAI, char)
                common = pathops.op(actual, expected, pathops.PathOp.INTERSECTION)
                self.assertAlmostEqual(common.area / expected.area, 1, places=5)
                self.assertAlmostEqual(actual.area / expected.area, 1, places=5)
                ink = raster(expected.transform(.48, 0, 0, .48))
                rendered = np.maximum.reduce([raster(p.transform(.48, 0, 0, .48)) for p in paths])
                iou = np.count_nonzero(ink & rendered) / np.count_nonzero(ink | rendered)
                self.assertGreater(iou, .998)
