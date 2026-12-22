import json
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pathops

from animate import brush_radius
from strokes import (IDS_FILES, NOTO, SOURCES, UKAI, contour_marks, fit_median,
                     font_strokes, main, merge_connected_strokes,
                     needle_flaps, needs_reconstruction_retry, outline, raster,
                     raster_frame, read_svg, result_quality, single_contour, split,
                     split_path_components, union)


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

    def test_raster_respects_counters(self):
        mask = raster(outline("M0 0H100V100H0ZM25 25H75V75H25Z"))
        self.assertEqual(mask[50, 50], 0)
        self.assertEqual(mask[10, 50], 255)
        island = raster(outline("M0 0H100V100H0ZM15 15H85V85H15ZM35 35H65V65H35Z"))
        self.assertEqual(island[25, 50], 0)
        self.assertEqual(island[50, 50], 255)

    def test_raster_implied_quadratic_loop(self):
        # A TrueType contour with only off-curve points has no explicit start.
        loop = pathops.Path()
        loop.getPen().qCurveTo((20, 20), (100, 20), (100, 100), (20, 100), None)
        expected = raster(loop)
        self.assertEqual(expected[60, 60], 255)
        self.assertEqual(expected[20, 20], 0)
        # The same loop following another contour must start at its own midpoint.
        compound = outline("M130 20H150V40H130Z")
        compound.addPath(loop)
        mask = raster(compound)
        np.testing.assert_array_equal(mask[:, :120], expected[:, :120])
        self.assertEqual(mask[30, 140], 255)

    def test_transformed_paths(self):
        result = split(self.svg, "十", [self.graphics])
        self.check_cross(result)
        # Neither stroke should flare into its neighbour at the crossing.
        horizontal, vertical = [outline(p.get("d")) for p in result]
        self.assertEqual(horizontal.bounds, (20, 54, 120, 66))
        self.assertEqual(vertical.bounds, (60, 10, 80, 110))

    def test_failed_refinement_keeps_font_cuts(self):
        # Force the clipping route by making the template narrower than the glyph.
        self.graphics.write_text(json.dumps({
            "character": "十",
            "strokes": ["M0 44H100V56H0Z", "M42 0H58V100H42Z"],
        }))
        with patch("strokes.refine_cuts", side_effect=pathops.PathOpsError) as refine:
            result = split(self.svg, "十", [self.graphics])
        refine.assert_called_once()
        self.check_cross(result)

    def test_reviewed_cuts_require_matching_font_vertices(self):
        record = ("M0 60H100V70H0Z", 100, "0 0 100 100")
        guides = [("M0 60H100V70H0Z", [(5, 65), (95, 65)])]
        pairs, method = font_strokes(record, guides, char="䶉")
        self.assertEqual(method, "template")
        self.assertEqual(outline(pairs[0][0]).bounds, (0, 30, 100, 40))

    def test_joined_guide_does_not_join_detached_font_stroke(self):
        # Like 㝃, the final stroke touches a bar only in the reference.
        record = ("M0 70H70V80H0Z M80 0H90V65H80Z", 100, "0 0 100 100")
        guides = [("M0 70H85V80H0Z", [(5, 75), (82, 75)]),
                  ("M80 0H90V75H80Z", [(85, 74), (85, 5)])]
        pairs, _ = font_strokes(record, guides)
        self.assertEqual([outline(d).bounds for d, _ in pairs],
                         [(0, 20, 70, 30), (80, 35, 90, 100)])

    def test_separate_guide_dot_meets_bar_at_font_corners(self):
        # Like the dot of 广 in 䆲, the dot sits on the bar in the font.
        record = ("M0 60H100V70H60V85H40V70H0Z M0 0H100V10H0Z", 100, "0 0 100 100")
        guides = [("M40 73H60V85H40Z", [(45, 83), (55, 75)]),
                  ("M0 60H100V70H0Z", [(5, 65), (95, 65)]),
                  ("M0 0H100V10H0Z", [(5, 5), (95, 5)])]
        pairs, _ = font_strokes(record, guides)
        self.assertEqual([outline(d).bounds for d, _ in pairs],
                         [(40, 15, 60, 30), (0, 30, 100, 40), (0, 90, 100, 100)])

    def test_polygon_cross_without_shared_vertices(self):
        # KAGE bodies overlap. Neither polygon has a vertex at the junction.
        self.graphics.write_text(json.dumps({
            "character": "十",
            "strokes": ["M0 44H100V56H0Z", "M42 0H58V100H42Z"],
        }))
        result = split(self.svg, "十", [self.graphics])
        self.check_cross(result)
        horizontal, vertical = [outline(p.get("d")) for p in result]
        self.assertEqual(horizontal.bounds, (20, 54, 120, 66))
        self.assertEqual(vertical.bounds, (60, 10, 80, 110))

    def test_round_cap_keeps_both_quadratics(self):
        # KAGE uses a pair of quadratics meeting at the tip of a round cap.
        self.svg.write_text('<svg viewBox="0 0 100 100">'
                            '<path d="M0 0H100V20H62V100H38V20H0Z"/></svg>')
        self.graphics.write_text(json.dumps({
            "character": "丁",
            "strokes": ["M0 80H40H60H100V100H0Z",
                        "M40 0H60V80Q59 90 50 90Q41 90 40 80Z"],
        }))
        result = split(self.svg, "丁", [self.graphics])
        bar, stem = [outline(p.get("d")) for p in result]
        np.testing.assert_allclose(stem.bounds, (38, 8, 62, 100), atol=1e-4)
        # FontTools can combine the two controls with an implied midpoint.
        self.assertEqual(sum(len(pts)-1 for v, pts in stem.segments if v == "qCurveTo"), 2)
        self.assertAlmostEqual(union([bar, stem]).area, 3920, places=3)

    def test_curved_cap_at_wider_junction(self):
        # The reference stem is 20 units wide; the glyph's is 24. The hidden
        # cubic should meet the actual corners and overlap the horizontal bar.
        self.svg.write_text('<svg viewBox="0 0 100 100">'
                            '<path d="M0 0H100V20H62V100H38V20H0Z"/></svg>')
        self.graphics.write_text(json.dumps({
            "character": "丁",
            "strokes": ["M0 80H40H60H100V100H0Z",
                        "M40 0H60V80C60 90 40 90 40 80Z"],
        }))
        result = split(self.svg, "丁", [self.graphics])
        bar, stem = [outline(p.get("d")) for p in result]
        self.assertEqual(bar.bounds, (0, 0, 100, 20))
        np.testing.assert_allclose(stem.bounds, (38, 11, 62, 100), atol=1e-4)
        self.assertTrue(stem.contains((50, 15)))
        self.assertFalse(stem.contains((39, 12)))
        self.assertEqual(sum(v == "curveTo" for v, _ in stem.segments), 1)
        self.assertAlmostEqual(union([bar, stem]).area, 3920, places=3)

    def test_guides(self):
        guides = self.folder / "guides.json"
        guides.write_text("[[[21,60],[119,60]],[[70,11],[70,109]]]")
        self.check_cross(split(self.svg, "十", guides=guides))

    def test_curved_guide_cut_has_smooth_joins(self):
        # On a solid square every curve is an internal cut. The outer edges
        # must stay straight and the cuts must cover the square together.
        self.svg.write_text('<svg viewBox="0 0 100 100"><path d="M0 0H100V100H0Z"/></svg>')
        guides = self.folder/"guides.json"
        guides.write_text("[[[20,0],[45,50],[20,100]],[[60,0],[85,50],[60,100]]]")
        result = split(self.svg, "十", guides=guides)
        paths = [outline(p.get("d")) for p in result]
        self.assertAlmostEqual(union(paths).area, 10000, places=2)
        for path in paths:
            curves = 0
            for verb, points in path.segments:
                if not points:
                    continue
                if verb == "moveTo":
                    start, previous = points[0], None
                    continue
                if verb == "qCurveTo":
                    curves += 1
                if previous is not None and all(0 < n < 100 for n in start):
                    tangent = np.subtract(points[0], start)
                    self.assertGreater(np.dot(tangent, previous),
                                       .99 * np.linalg.norm(tangent) * np.linalg.norm(previous))
                previous = np.subtract(points[-1], points[-2] if len(points) > 1 else start)
                start = points[-1]
            self.assertGreater(curves, 0)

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

    def test_sans_cross_keeps_native_ends(self):
        self.svg.write_text('<svg><font horiz-adv-x="100"><font-face units-per-em="100" '
                            'ascent="80"/><glyph unicode="十" '
                            'd="M46 78H54V-16H46Z M5 37H95V29H5Z"/></font></svg>')
        self.graphics.write_text(json.dumps({
            "character": "十", "strokes": ["M0 44H100V56H0Z", "M40 0H60V100H40Z"],
            "medians": [[[5, 50], [95, 50]], [[50, 95], [50, 5]]],
        }))
        svg, medians = split(self.svg, "十", [self.graphics], typeface="noto-sans-tc",
                             with_medians=True)
        self.assertEqual(svg.get("data-method"), "contours")
        self.assertEqual([outline(p.get("d")).bounds for p in svg],
                         [(5, 43, 95, 51), (46, 2, 54, 96)])
        self.assertLess(medians[0][0][0], medians[0][-1][0])
        self.assertLess(medians[1][0][1], medians[1][-1][1])

    @unittest.skipUnless(NOTO.exists() and SOURCES[0].exists(), "Needs local Noto and graphics")
    def test_noto_frames_holes_and_bevels(self):
        for char, count in [("口", 3), ("隹", 8), ("漢", 14), ("賓", 14)]:
            with self.subTest(char=char):
                result = split(NOTO, char)
                self.assertEqual(result.get("data-method"), "contours")
                self.assertEqual(len(result), count)
                actual = union(outline(p.get("d")) for p in result)
                expected, _ = read_svg(NOTO, char)
                self.assertLess(pathops.op(actual, expected, pathops.PathOp.XOR).area, .1)

    @unittest.skipUnless(UKAI.exists() and SOURCES[0].exists(), "Needs local checkouts")
    @unittest.skipUnless(any(p.exists() for p in IDS_FILES), "Needs IDS data")
    def test_guessed_ukai(self):
        result = split(UKAI, "啱")
        self.assertEqual(result.get("data-decomposition"), "⿰口岩")
        self.assertEqual(len(result), 11)
        strokes = [outline(p.get("d")) for p in result]
        for i in (0, 1, 2, 8, 9, 10):
            self.assertTrue(any(v == "curveTo" for v, _ in strokes[i].segments), i)
        self.assertLess(union(strokes[:3]).bounds[2], 400)
        self.assertGreater(union(strokes[3:]).bounds[2], 800)
        glyph, _ = read_svg(UKAI, "啱")
        self.assertAlmostEqual(union(strokes).area / glyph.area, 1, places=5)

    @unittest.skipUnless(UKAI.exists() and SOURCES[0].exists()
                         and any(p.exists() for p in IDS_FILES),
                         "Needs local checkouts and IDS data")
    def test_kangxi_radical_component_guides(self):
        import components
        self.assertEqual(len(components.KANGXI_CANONICAL), 214)
        self.assertEqual(len(set(components.KANGXI_CANONICAL.values())), 214)
        self.assertEqual(components.resolve_radical("氵"), "⽔")
        self.assertEqual(components.resolve_radical("土"), "⼟")
        cut = components.radical_cut("木")
        self.assertEqual(len(cut), 4)
        for data, median in cut:
            path = outline(data)
            self.assertEqual(len(list(path.contours)), 1)
            self.assertGreater(path.area, 0)
            self.assertTrue(all(-1 <= value <= 1001 for value in path.bounds))
        template, source = components.radical_template("林")
        self.assertEqual(len(template), 8)
        self.assertTrue(source.startswith("kangxi-radicals"))
        left = union([outline(data) for data, _ in template[:4]])
        right = union([outline(data) for data, _ in template[4:]])
        self.assertLess(left.bounds[2], right.bounds[0])
        pairs, method, source = components.split_character("林")
        self.assertEqual(len(pairs), 8)
        strokes = [outline(data) for data, _ in pairs]
        for stroke in strokes:
            self.assertEqual(len(list(stroke.contours)), 1)
        glyph, _ = read_svg(UKAI, "林")
        self.assertLess(pathops.op(glyph, union(strokes),
                                   pathops.PathOp.XOR).area / glyph.area, .0001)

    def test_sparse_contour_marks_include_outward_corners(self):
        # A simple box has no inward turns; previously its only mark was the
        # arbitrary start vertex, leaving one arc for multiple strokes.
        box = list(outline("M0 0H120V60H0Z").contours)[0]
        self.assertEqual(len(contour_marks(box)), 4)

    def test_dense_convex_threshold_adds_stronger_corners(self):
        comb = list(outline(
            "M0 0H100V60H85V30H70V60H55V30H40V60H25V30H10V60H0Z").contours)[0]
        default = contour_marks(comb)
        dense = contour_marks(comb, dense_threshold=25)
        self.assertGreater(len(dense), len(default))

    def test_collapsed_median_refit_keeps_width_bounded(self):
        bar = outline("M0 0H300V80H0Z")
        target, scale, dx, dy, _ = raster_frame(bar)
        median = fit_median([[150, 40], [150, 40]], bar, scale, dx, dy)
        self.assertTrue(all(bar.contains(tuple(point)) for point in median))
        self.assertGreater(max(p[0] for p in median) - min(p[0] for p in median), 180)
        self.assertLess(brush_radius(bar, median, 1), 75)

    def test_single_contour_joins_ring_counter(self):
        ring = outline("M0 0H100V100H0ZM25 25V75H75V25Z")
        self.assertEqual(len(list(ring.contours)), 2)
        joined = single_contour(ring)
        self.assertEqual(len(list(joined.contours)), 1)
        self.assertAlmostEqual(joined.area, ring.area, places=3)
        self.assertTrue(joined.contains((10, 50)))
        self.assertFalse(joined.contains((50, 50)))

    def test_merge_connected_strokes_reassigns_detached_fragment(self):
        left = outline("M0 0H50V100H0Z")
        island = outline("M70 70H100V100H70Z")
        first = pathops.op(left, island, pathops.PathOp.UNION)
        second = outline("M50 0H100V100H50Z")
        medians = [[(25, 50)], [(75, 50)]]
        result = merge_connected_strokes([first, second], medians)
        self.assertIsNotNone(result)
        for stroke, median in zip(result, medians, strict=True):
            pieces = split_path_components(stroke)
            self.assertEqual(len(pieces), 1)
            self.assertTrue(stroke.contains(tuple(median[0])))
        self.assertAlmostEqual(union(result).area, union([first, second]).area, places=3)

    def test_merge_connected_strokes_drops_covered_tiny_fragment(self):
        # A sub-stroke island left by overlapping cuts inside another stroke
        # must not become a separate sliver, and tiny covered pieces vanish.
        first = outline("M0 0H50V100H0Z M70 70H72V72H70Z")
        second = outline("M60 0H100V100H60Z")
        medians = [[(25, 50)], [(80, 50)]]
        result = merge_connected_strokes([first, second], medians)
        self.assertIsNotNone(result)
        self.assertEqual([stroke.bounds for stroke in result],
                         [(0, 0, 50, 100), (60, 0, 100, 100)])
        self.assertAlmostEqual(union(result).area, union([first, second]).area,
                               places=3)

    def test_merge_connected_strokes_consolidates_same_owner_fragments(self):
        # Overlapping fragments owned by the same stroke are one contour, not
        # a multi-contour path left behind by region cutting.
        first = outline("M0 0H50V100H0Z M20 0H70V100H20Z")
        second = outline("M80 0H100V100H80Z")
        medians = [[(35, 50)], [(90, 50)]]
        result = merge_connected_strokes([first, second], medians)
        self.assertIsNotNone(result)
        self.assertEqual(result[0].bounds, (0, 0, 70, 100))
        self.assertAlmostEqual(result[0].area, 7000, places=3)
        for stroke in result:
            self.assertEqual(len(list(stroke.contours)), 1)

    def test_merge_connected_strokes_trims_debris_contour(self):
        # A sub-pixel loop beside a complete stroke (钃) must not survive as a
        # second contour just because every other stroke is already whole.
        whole = outline("M0 0H50V100H0Z")
        debris = pathops.op(whole, outline("M60 60H60.05V60.05H60Z"),
                            pathops.PathOp.UNION)
        self.assertEqual(len(list(debris.contours)), 2)
        result = merge_connected_strokes([debris, outline("M80 0H100V100H80Z")],
                                         [[(25, 50)], [(90, 50)]])
        self.assertEqual([len(list(stroke.contours)) for stroke in result], [1, 1])
        self.assertAlmostEqual(result[0].area, 5000, places=3)

    def test_needle_flaps_detect_thin_protrusion(self):
        # A boundary that leaves and returns almost to the same point, far
        # along the arc, is a cut wedge - not a brush (UKai strokes are wide).
        spiky = outline("M0 0H10V30L12 60L10.1 31V100H0Z")
        self.assertEqual(needle_flaps(spiky), 1)
        self.assertEqual(needle_flaps(outline("M0 0H10V100H0Z")), 0)
        # A genuine curved tail is not a flap: its sides diverge at the base.
        hook = outline("M0 0H10V70Q10 95 30 95Q45 95 45 80V75H35V80Q35 85 30 85Q20 85 20 70V0Z")
        self.assertEqual(needle_flaps(hook), 0)

    def test_result_quality_rejects_sliver_strokes(self):
        # 赧's alternate registration once returned an 11-unit fragment for a
        # guide that expects thousands: that is a sliver, not a valid retry.
        good = dict(ratios=[1], invalid=0, sum_area=100, covered_area=100,
                    hits=5, point_count=5, glyph_area=100, guide_ratios=[1])
        sliver = dict(good, guide_ratios=[.5, .002])
        self.assertFalse(needs_reconstruction_retry(good))
        self.assertTrue(needs_reconstruction_retry(sliver))
        self.assertLess(result_quality(good)[0], result_quality(sliver)[0])
        self.assertLess(result_quality(sliver)[6], result_quality(good)[6])

    def test_template_cuts_prefers_candidate_without_slivers(self):
        # The matched-region cut of 㦛 leaves 13 strokes nearly empty; the
        # grouped cut is clean and must win even though its cuts overlap more.
        from strokes import template_cuts, guide_ratios
        glyph = outline("M0 0H100V20H0Z M0 20H40V100H0Z M60 20H100V100H60Z")
        template = [("M0 20H40V100H0Z", [(20, 60)]), ("M60 20H100V100H60Z", [(80, 60)]),
                    ("M0 0H100V20H0Z", [(50, 10)])]
        sliver = [("M0 20H40V100H0Z", [(20, 60)]), ("M60 20H100V100H60Z", [(80, 60)]),
                  ("M0 0H1V1H0Z", [(0, 0)])]
        with patch("strokes.cut_regions", return_value=sliver), \
                patch("strokes.grouped_template_cuts", return_value=template):
            chosen = template_cuts(glyph, template)
        self.assertEqual(min(guide_ratios(chosen, template, glyph.area)), 1)
        with patch("strokes.cut_regions", return_value=template):
            grouped = patch("strokes.grouped_template_cuts")
            with grouped as other:
                chosen = [outline(data) for data, _ in template_cuts(glyph, template)]
            other.assert_not_called()
        self.assertEqual([path.bounds for path in chosen],
                         [outline(data).bounds for data, _ in template])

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
                # Counters are rasterized from independently split curves; allow
                # a subpixel boundary difference around narrow counters.
                self.assertGreater(iou, .95)
