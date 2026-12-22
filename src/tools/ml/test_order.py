"""Regression probes for both fonts, in half-size SVG coordinates."""
import argparse
import inputs
import sys
import unittest

from defusedxml.ElementTree import parse
import numpy as np

import geometry as st
import ordering

parser = argparse.ArgumentParser(add_help=False)
parser.add_argument("--typeface", choices=inputs.FACES, default=inputs.DEFAULT)
parser.add_argument("--all", action="store_true")
args, remaining = parser.parse_known_args() if __name__ == "__main__" else parser.parse_known_args([])
OUT = inputs.output(args.typeface)


def svg_path(char):
    return OUT/(f"all/svg/U+{ord(char):04X}.svg" if args.all else f"{char}.svg")

# A point away from crossings on each stroke, in component writing order.
# These are inspection fixtures only. The cutter never reads them.
PROBES = {
    "趲": [
        # 走
        (105, 161), (155, 99), (76, 243), (153, 309), (195, 292), (95, 320), (347, 451),
        # 先, 先
        (245, 105), (276, 120), (293, 79), (256, 164), (258, 210), (312, 201),
        (355, 111), (427, 94), (395, 60), (434, 136), (357, 184), (450, 209),
        # 貝
        (292, 285), (404, 289), (344, 268), (345, 296), (337, 327), (305, 371), (411, 382),
    ],
    "韊": [
        # 革, four-stroke grass, 門, 柬
        (67, 131), (100, 87), (176, 70), (138, 160), (74, 267),
        (193, 216), (106, 281), (71, 345), (131, 390),
        (293, 46), (259, 84), (378, 37), (440, 63),
        (233, 368), (307, 184), (273, 198), (270, 245),
        (381, 153), (458, 240), (417, 174), (421, 215),
        (310, 265), (284, 342), (390, 291), (315, 330), (375, 314),
        (316, 357), (340, 404), (287, 410), (390, 393),
    ],
}

NOTO_PROBES = {
    "回": [(60, 200), (440, 200), (170, 250), (328, 250), (250, 320), (250, 436)],
    "國": [(60, 200), (440, 200), (160, 155), (136, 250), (220, 250), (180, 290),
          (160, 350), (271, 110), (355, 217), (350, 110), (250, 440)],
}


def misses(svg, probes):
    paths = parse(svg).findall('.//{*}path[@class="outline"]')
    failed = []
    for i, (x, y) in enumerate(probes):
        if i < len(paths):
            mask = st.raster(st.outline(paths[i].get("d")).transform(.5, 0, 0, .5, 0, 0))
            if mask[y-3:y+4, x-3:x+4].any():
                continue
        failed.append(i+1)
    return failed


class OrderTest(unittest.TestCase):
    def test_probe_sequence(self):
        cases = NOTO_PROBES if args.typeface == "noto-sans-tc" else PROBES
        for char, probes in cases.items():
            with self.subTest(char=char):
                self.assertEqual(len(parse(svg_path(char)).findall(".//{*}polyline")), len(probes))
                self.assertEqual(misses(svg_path(char), probes), [])

    def test_repeated_components(self):
        # Each 龍 must finish before the next starts.
        paths = parse(svg_path("龘")).findall('.//{*}path[@class="outline"]')
        self.assertEqual(len(paths), 48)
        boxes = np.array([st.outline(p.get("d")).bounds for p in paths])
        centers = (boxes[:, :2]+boxes[:, 2:])/2
        self.assertLess(centers[:16, 1].max(), centers[16:, 1].min())
        self.assertLess(centers[16:32, 0].max(), centers[32:, 0].min())

    def test_order_invariant_to_input_permutation(self):
        horizontal = np.zeros((512, 512), bool)
        vertical = horizontal.copy()
        horizontal[245:266, 30:481] = True
        vertical[30:481, 245:266] = True
        guides = [np.array([[0., .5], [1., .5]]), np.array([[.5, 0.], [.5, 1.]])]
        order, pens, _ = ordering.match(guides, None, [vertical, horizontal], (1, 0, 0))
        self.assertEqual(order.tolist(), [1, 0])
        self.assertLess(pens[0][0][0], pens[0][-1][0])
        self.assertLess(pens[1][0][1], pens[1][-1][1])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *remaining])
