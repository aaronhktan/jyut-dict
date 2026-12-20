import json
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pathops

from strokes import IDS_FILES, SOURCES, UKAI, main, outline, raster, read_svg, split, union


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

    def test_recursive_components(self):
        ids = self.folder / "ids.txt"
        ids.write_text("U+4E09\t三\t⿱一二\nU+4E8C\t二\t⿱一一\n", encoding="utf-8")
        self.graphics.write_text(json.dumps({
            "character": "一", "strokes": ["M0 0H100V10H0Z"],
        }))
        self.svg.write_text('<svg viewBox="0 0 100 100">'
                            '<path d="M0 0H100V10H0Z M0 50H100V60H0Z M0 90H100V100H0Z"/>'
                            '</svg>')
        result = split(self.svg, "三", [self.graphics], ids=ids)
        self.assertEqual(result.get("data-source"), "components")
        self.assertEqual(result.get("data-decomposition"), "⿱一二")
        self.assertEqual([outline(p.get("d")).bounds[1] for p in result], [0, 50, 90])

    def test_missing_font_glyph_stops_before_template_lookup(self):
        self.svg.write_text('<svg><defs><font/></defs></svg>')
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.argv", ["strokes.py", str(self.svg), "--graphics", "absent.txt"]), \
                redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as exit:
            main()
        self.assertEqual(exit.exception.code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("No outline for 十", err.getvalue())
        self.assertNotIn("usage:", err.getvalue())

    def test_font(self):
        self.svg.write_text(
            '<svg><defs><font horiz-adv-x="140"><font-face units-per-em="120" ascent="100"/>'
            '<glyph unicode="十" d="M20 34H60V-10H80V34H120V46H80V90H60V46H20Z"/>'
            '</font></defs></svg>', encoding="utf-8"
        )
        self.check_cross(split(self.svg, "十", [self.graphics]))

    @unittest.skipUnless(UKAI.exists() and SOURCES[0].exists(), "Needs local checkouts")
    @unittest.skipUnless(any(p.exists() for p in IDS_FILES), "Needs IDS data")
    def test_guessed_ukai(self):
        result = split(UKAI, "啱")
        self.assertEqual(result.get("data-decomposition"), "⿰口岩")
        self.assertEqual(len(result), 11)
        strokes = [outline(p.get("d")) for p in result]
        self.assertLess(union(strokes[:3]).bounds[2], 400)
        self.assertGreater(union(strokes[3:]).bounds[2], 800)
        glyph, _ = read_svg(UKAI, "啱")
        self.assertAlmostEqual(union(strokes).area / glyph.area, 1, places=5)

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
