import unittest
from xml.etree import ElementTree as ET

from animate import GRAPHICS, IDS, animation, components, load, outline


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
