import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from animate import GRAPHICS, IDS, animation, components, load, outline, single_character
from strokes import IDS_FILES, NOTO, SOURCES, UKAI, split


class BrushTests(unittest.TestCase):
    def test_ukai_brush_tracks_stroke_thickness(self):
        svg = animation("二", [
            ("M20 20H80V30H20Z", [(20, 25), (80, 25)]),
            ("M10 50H90V90H10Z", [(10, 70), (90, 70)]),
        ], "components", typeface="ukai", y_down=True)
        thin, thick = svg.findall(".//polyline")
        self.assertLess(float(thin.get("stroke-width")), float(thick.get("stroke-width")))
        self.assertGreaterEqual(float(thick.get("stroke-width")), 40)
        for brush in (thin, thick):
            offset = brush.get("style").split(";")[0].split(":")[1]
            self.assertEqual(brush.get("stroke-dasharray"), offset)


@unittest.skipUnless(UKAI.exists() and SOURCES[0].exists(), "Needs UKai and graphics")
class SingleCharacterTests(unittest.TestCase):
    def check_segmented_animation(self, char):
        static = split(UKAI, char)
        svg = single_character(char)
        for key, value in static.attrib.items():
            self.assertEqual(svg.get(key), value)
        self.assertIsNone(svg.find("g").get("transform"))
        paths = svg.findall(".//path[@class='outline']")
        self.assertEqual([p.get("d") for p in paths], [p.get("d") for p in static])
        for path, brush in zip(paths, svg.findall(".//polyline"), strict=True):
            shape = outline(path.get("d"))
            points = [tuple(map(float, point.split(","))) for point in brush.get("points").split()]
            self.assertTrue(any(shape.contains(point) for point in points))

    def test_direct(self):
        self.check_segmented_animation("木")

    @unittest.skipUnless(NOTO.exists(), "Needs Noto Sans TC")
    def test_noto_animation(self):
        svg = single_character("木", typeface="noto-sans-tc")
        self.assertEqual(svg.get("viewBox"), "0 0 1000 1000")
        self.assertEqual(svg.get("data-typeface"), "noto-sans-tc")
        self.assertEqual([p.get("d") for p in svg.findall(".//path[@class='outline']")],
                         [p.get("d") for p in split(NOTO, "木")])
        self.assertIn("0.9765625", svg.find("path").get("transform"))

    def test_mincho_coordinates(self):
        # KAGE's exported paths and medians use the same y-up frame as the
        # dictionary exporter. Single-character SVGs use y-down coordinates.
        strokes = [("M100 380H900V420H100Z", [(100, 400), (900, 400)])]
        with patch("dictionary.single_mincho", return_value=(strokes, "GlyphWiki Mincho (inferred)")):
            svg = single_character("一", typeface="mincho")
        self.assertEqual(svg.get("data-typeface"), "mincho")
        self.assertEqual(svg.find(".//polyline").get("points"), "100,500 900,500")
        path = outline(svg.find(".//path[@class='outline']").get("d"))
        self.assertEqual(path.bounds, (100, 480, 900, 520))

    @unittest.skipUnless(any(p.exists() for p in IDS_FILES), "Needs IDS data")
    def test_components(self):
        self.check_segmented_animation("啱")


@unittest.skipUnless(all(p.exists() for p in GRAPHICS), "Needs local graphics checkouts")
class AnimationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graphics, cls.sources = load()

    def test_complex_glyphs(self):
        for c, count in [("鸛", 28), ("黌", 25), ("糴", 22)]:
            with self.subTest(character=c):
                svg = animation(c, self.graphics[c], self.sources[c])
                svg = ET.fromstring(ET.tostring(svg))
                paths = svg.findall(".//{*}path[@class='outline']")
                brushes = svg.findall(".//{*}polyline")
                clips = svg.findall(".//{*}clipPath")
                self.assertEqual(len({p.get("d") for p in paths}), count)
                for path, brush, clip in zip(paths, brushes, clips, strict=True):
                    self.assertEqual(clip[0].get("href"), "#" + path.get("id"))
                    self.assertEqual(brush.get("clip-path"), f"url(#{clip.get('id')})")
                    shape = outline(path.get("d"))
                    points = [tuple(map(float, p.split(","))) for p in brush.get("points").split()]
                    self.assertTrue(any(shape.contains(point) for point in points))

    def test_completed_layer(self):
        svg = animation("十", self.graphics["十"], self.sources["十"])
        _, grey, black, brushes = svg.find("g")
        self.assertEqual(grey.get("fill"), "#ccc")
        self.assertEqual(black.get("fill"), "black")
        self.assertEqual(len(black), 2)
        for path, copy, brush in zip(grey, black, brushes, strict=True):
            self.assertEqual(copy.get("href"), "#" + path.get("id"))
            self.assertEqual(copy.get("class"), "completed")
            timing = dict(item.split(":") for item in brush.get("style").split(";"))
            end = sum(int(timing[key].removesuffix("ms")) for key in
                      ("animation-delay", "animation-duration"))
            self.assertEqual(copy.get("style"), f"animation-duration:{end}ms")

    @unittest.skipUnless(IDS.exists(), "Needs CJKVI decompositions")
    def test_composition(self):
        build, _ = components(self.graphics, IDS)
        for c, count in [("冇", 4), ("啲", 11), ("喺", 12), ("𨋢", 12)]:
            self.assertEqual(len(build(c)), count, c)
