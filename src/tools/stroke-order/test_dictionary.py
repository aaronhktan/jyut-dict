import argparse
import csv
import io
import multiprocessing
import os
import shutil
import sqlite3
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import cv2
import numpy as np
import pathops

from animate import brush_radius, kind, reference_data, render_skeleton
from dictionary import build_parser, export, font_chars, inventory
from dictionary_data import DEFAULTS, GLYPHWIKI, add_inputs, prepare, store
from mincho import match_reference
from strokes import (_contour_strokes, contour_strokes, font_records, font_strokes,
                     guide_ratios, needle_flaps, outline, raster, raster_frame,
                     read_svg, union)
from verify_dictionary import verify


class DictionaryTests(unittest.TestCase):
    def test_processes_defaults_to_cpu_count(self):
        parser = build_parser()
        self.assertEqual(parser.parse_args([]).processes, os.cpu_count() or 1)
        self.assertEqual(parser.parse_args(["--processes", "3"]).processes, 3)
        self.assertEqual(parser.parse_args(["-j", "2"]).processes, 2)
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            parser.parse_args(["--processes", "0"])

    def test_component_guides_prefer_radical_templates(self):
        from dictionary import component_guides

        def lookup_for(source, n=1):
            def lookup(c, count, frequent):
                return [("M0 0H10V10H0Z", [(5, 5)])] * n, source, "u4e00"
            return lookup

        radical = ([("M0 0H20V20H0Z", [(10, 10)])], "kangxi-radicals:⼀")
        with patch("components.radical_template", return_value=radical):
            # An inferred reference is replaced by the radical geometry.
            template, source, _ = component_guides(lookup_for("components"))("一", 1, False)
            self.assertEqual(source, "kangxi-radicals:⼀")
            self.assertEqual(len(template), 1)
            # Unihan counts may be off by one; they do not reject the template.
            _, source, _ = component_guides(lookup_for("GlyphWiki (inferred)"))("一", 2, False)
            self.assertEqual(source, "kangxi-radicals:⼀")
            # A one-stroke variant difference is legitimate (UKai splits 艹).
            _, source, _ = component_guides(lookup_for("components", 2))("一", 1, False)
            self.assertEqual(source, "kangxi-radicals:⼀")
            # A larger stroke count mismatch is ignored.
            _, source, _ = component_guides(lookup_for("components", 3))("一", 1, False)
            self.assertEqual(source, "components")
        longer = ([("M0 0H20V20H0Z", [(10, 10)]), ("M0 0H5V5H0Z", [(2, 2)])],
                  "kangxi-radicals:⼀")
        with patch("components.radical_template", return_value=longer):
            _, source, _ = component_guides(lookup_for("components", 4))("一", 1, False)
            self.assertEqual(source, "components")
        # An accurate reference keeps its cut.
        with patch("components.radical_template", return_value=radical) as radical_fn:
            _, source, _ = component_guides(lookup_for("graphics"))("一", 1, False)
            self.assertEqual(source, "graphics")
        radical_fn.assert_not_called()
        # No reference at all: the radical template is the only structured guide.
        with patch("components.radical_template", return_value=radical):
            _, source, _ = component_guides(lambda *args: None)("一", 1, False)
            self.assertEqual(source, "kangxi-radicals:⼀")
        with patch("components.radical_template", side_effect=KeyError("no IDS")):
            _, source, _ = component_guides(lookup_for("components"))("一", 1, False)
            self.assertEqual(source, "components")
        parser = build_parser()
        self.assertTrue(parser.parse_args(["--component-guides"]).component_guides)
        self.assertFalse(parser.parse_args([]).component_guides)

    def test_parallel_export_matches_sequential(self):
        if "fork" not in multiprocessing.get_all_start_methods():
            self.skipTest("Patched lookups require fork inheritance")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            font = root/"font.svg"
            font.write_text(
                '<svg><font horiz-adv-x="900"><font-face ascent="800"/>'
                + "".join(f'<glyph unicode="{c}" d="M50 0H850V800H50Z"/>' for c in "一二三")
                + '</font></svg>', encoding="utf-8")

            def lookup(c, *_):
                if c in "一二":
                    return [("unused", [(50, 50), (150, 50)])], "graphics", c
                return None

            def contour(record, template, char=None, endcaps=False):
                return [("M20 20H180V80H20Z", [(20, 50), (180, 50)])]

            def font_strokes(record, template, *, use_contours=False, char=None):
                return [("M30 30H170V90H30Z", [(30, 60), (170, 60)])], "template"

            segment = [[[[20, 100], [180, 100], [180, 105]]], [[20, 100], [180, 100]], 0, 0]
            with (patch("dictionary.inventory",
                        return_value={"一": "entries", "二": "entries", "三": "entries"}),
                  patch("dictionary.frequencies", return_value={"一": 2, "二": 2, "三": 2}),
                  patch("dictionary.stroke_data", return_value=({"一": 1, "二": 1, "三": 1}, {})),
                  patch("dictionary.reference_data", return_value=({}, lookup)),
                  patch("dictionary.contour_strokes", side_effect=contour),
                  patch("dictionary.font_strokes", side_effect=font_strokes),
                  patch("dictionary.render_skeleton",
                        return_value=([("M30 30H170V90H30Z", [(30, 60), (170, 60)])], "u4e09")),
                  patch("dictionary.kage_shapes",
                        return_value=[("三", {"u4e09": [segment]})]),
                  patch("dictionary.shutil.copy", side_effect=lambda src, dest: dest.touch())):
                for processes, name in [(1, "seq"), (2, "par")]:
                    args = SimpleNamespace(
                        typeface="ukai", output=root/name/"result", processes=processes,
                        **{key: root/name for key in DEFAULTS})
                    args.font = font
                    export(args)
            sequential = root/"seq"/"result"
            parallel = root/"par"/"result"
            for path in sorted(sequential.rglob("*")):
                if path.is_file():
                    other = parallel/path.relative_to(sequential)
                    self.assertEqual(other.read_bytes(), path.read_bytes(), path.name)
            self.assertEqual(
                {p.relative_to(parallel) for p in parallel.rglob("*") if p.is_file()},
                {p.relative_to(sequential) for p in sequential.rglob("*") if p.is_file()})

    def test_cached_archives_and_custom_dump(self):
        parser = argparse.ArgumentParser()
        add_inputs(parser)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"kage").mkdir()
            custom = root/"current.txt"
            custom.write_text("custom")
            with ZipFile(root/"jyut-portable.zip", "w") as archive:
                archive.writestr("app/dict.db", b"dictionary")
            with tarfile.open(root/"kage/dump.tar.gz", "w:gz") as archive:
                for name in [*GLYPHWIKI.values(), "../unrelated"]:
                    member = tarfile.TarInfo(name)
                    member.size = 4
                    archive.addfile(member, io.BytesIO(b"data"))
            args = parser.parse_args(["--data", tmp, "--dump", str(custom)])
            with patch("dictionary_data.urlopen") as request:
                prepare(args, ["db", *GLYPHWIKI])
                request.assert_not_called()
            self.assertEqual(args.db.read_bytes(), b"dictionary")
            self.assertEqual(args.dump.read_text(), "custom")
            self.assertEqual(args.versions.read_bytes(), b"data")
            self.assertEqual(args.glyphwiki_license.read_bytes(), b"data")
            self.assertFalse((root/"unrelated").exists())

    def test_incomplete_download_is_not_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(OSError):
                store(io.BytesIO(b"short"), root/"order.tsv", expected=10)
            self.assertEqual(list(root.iterdir()), [])

    def test_release_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/"release.db"
            conn = sqlite3.connect(db)
            conn.executescript("""
                CREATE TABLE entries(traditional, simplified);
                CREATE TABLE definitions(definition);
                CREATE TABLE chinese_sentences(traditional, simplified);
                INSERT INTO chinese_sentences VALUES ('漢', '汉');
                CREATE TABLE nonchinese_sentences(sentence);
                INSERT INTO nonchinese_sentences VALUES ('字');
            """)
            conn.close()
            self.assertEqual(set(inventory(db)), set("漢汉字"))

    def test_input_overrides(self):
        parser = argparse.ArgumentParser()
        add_inputs(parser)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            custom = root/"custom.db"
            custom.touch()
            args = parser.parse_args(["--data", tmp, "--db", str(custom)])
            with patch("dictionary_data.download") as download:
                prepare(args, ["db", "csv"])
                download.assert_called_once()
                self.assertEqual(download.call_args.args[1], root/"charcount.csv")
            self.assertEqual(args.db, custom)
            for options in (["--offline"], ["--csv", str(root/"absent")]):
                with self.assertRaises(FileNotFoundError):
                    prepare(parser.parse_args(["--data", tmp, *options]), ["csv"])

    def test_kage_workspace_under_relative_output(self):
        import os
        import animate
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.getcwd()
            os.chdir(tmp)
            try:
                output = Path("output/dictionary-ukai")
                output.mkdir(parents=True)
                args = SimpleNamespace(output=output, dump=Path("dump"),
                                       versions=Path("versions"), engine=Path("engine"))
                recorded = {}

                def prepare_kage(workspace, chars, dump, versions):
                    recorded["workspace"] = workspace
                    (workspace/"parts.json").write_text("{}")

                class Process:
                    stdout = iter(())

                    def __enter__(self):
                        return self

                    def __exit__(self, *args):
                        return False

                    def wait(self):
                        return 0

                with patch("animate.prepare_kage", prepare_kage), patch(
                        "animate.subprocess.Popen", return_value=Process()) as popen:
                    self.assertEqual(list(animate.kage_shapes(args, ["一"])), [])
                workspace = recorded["workspace"]
                self.assertTrue(workspace.is_absolute())
                self.assertEqual(workspace.parent, output.resolve())
                self.assertEqual(popen.call_args.args[0][1], str(workspace/"render.cjs"))
                self.assertEqual(popen.call_args.args[0][2], str(workspace))
            finally:
                os.chdir(previous)

    def test_ukai_uses_font_ink_for_all_guide_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = SimpleNamespace(typeface="ukai", output=root/"result",
                                   **{key: root/name for key, name in DEFAULTS.items()})
            # A curved outline with a counter, deliberately unlike the guides.
            glyph = "M50 0Q450 1200 850 0ZM380 100H520V200H380Z"
            args.font.write_text('<svg><font horiz-adv-x="900"><font-face ascent="800"/>'
                                 + "".join(f'<glyph unicode="{c}" d="{glyph}"/>' for c in "一蟚蟙")
                                 + '</font></svg>', encoding="utf-8")
            def lookup(c, *_):
                if c != "蟙":
                    guide = [("M0 0H800V100H0Z", [(0, 50), (800, 50)])]
                    return guide, "components" if c == "蟚" else "graphics", c

            segment = [[[[20, 100], [180, 100], [180, 105]]], [[20, 100], [180, 100]], 0, 0]
            with (patch("dictionary.inventory", return_value=dict.fromkeys("一蟚蟙二", "entries")),
                  patch("dictionary.frequencies", return_value={}),
                  patch("dictionary.stroke_data", return_value=({}, {})),
                  patch("dictionary.reference_data", return_value=({}, lookup)),
                  patch("dictionary.kage_shapes", return_value=[("蟙", {"u87d9": [segment]})]),
                  patch("dictionary.shutil.copy", side_effect=lambda src, dest: dest.touch())):
                export(args)
            with ZipFile(root/"result.zip") as archive:
                self.assertIn("二,U+4E8C", archive.read("result/missing-ukai.csv").decode())
                rows = list(csv.DictReader(io.StringIO(archive.read("result/manifest.csv").decode())))
                self.assertEqual({r["character"]: r["order_source"] for r in rows},
                                 {"一": "graphics", "蟚": "components", "蟙": "GlyphWiki (inferred)"})
                for row in rows:
                    svg = ET.fromstring(archive.read("result/" + row["filename"]))
                    self.assertEqual(svg.get("data-typeface"), "ukai")
                    self.assertEqual(svg.get("data-source"), "AR PL UKai CN")
                    self.assertEqual(svg.get("data-order-source"), row["order_source"])
                    expected, attrs = read_svg(args.font, row["character"])
                    self.assertEqual(svg.get("viewBox"), attrs["viewBox"])
                    actual = union(outline(p.get("d")) for p in svg.find("{*}g")[1])
                    self.assertLess(pathops.op(expected, actual, pathops.PathOp.XOR).area, .01)

    @unittest.skipUnless(shutil.which("node") and all(
        (Path("data")/name).exists() for key, name in DEFAULTS.items() if key != "db"),
        "requires cached dictionary inputs and Node")
    def test_ukai_font_outlines_and_stroke_ownership(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = SimpleNamespace(typeface="ukai", output=root/"result", offline=True,
                                   data=Path("data"), **{k: Path("data")/v for k,v in DEFAULTS.items()})
            args.db = root/"test.db"
            conn = sqlite3.connect(args.db)
            conn.executescript("""
                CREATE TABLE entries(traditional, simplified);
                CREATE TABLE definitions(definition);
                CREATE TABLE examples(traditional, simplified);
                CREATE TABLE example_translations(translation);
                INSERT INTO entries VALUES ('蟚蟙藚䊆㗅㜮㶥㝃䆲圚㕭䆐乮乗䶉䴴㞠㽓亁兌嗗塔墈婈', NULL);
            """)
            conn.close()
            export(args)
            verify(root/"result.zip", args)
            self.check_reviewed_strokes(args)
            self.check_contour_segmentation(args)
            self.check_contour_ukai_regressions(args)
            self.check_template_fallback_connectivity(args)
            self.check_complex_characters(args)
            self.check_sliver_rejection(args)
            self.check_template_fallback_keeps_ink(args)
            # Template fallback strokes still use the measured brush radius,
            # so the clipped brush covers every part of the outline.
            svg = ET.parse(next(args.output.glob("㞠-*.svg"))).getroot()
            self.assertEqual(svg.get("data-method"), "template")
            _, grey, _, brushes = svg.find("{*}g")
            for i, (path, brush) in enumerate(zip(grey, brushes, strict=True), 1):
                stroke = outline(path.get("d"))
                self.assertEqual(len(list(stroke.contours)), 1, i)
                ink = raster(stroke.transform(.49, 0, 0, .49))
                line = np.ones_like(ink)
                points = np.array([q.split(",") for q in brush.get("points").split()], float)
                cv2.polylines(line, [np.rint(points * .49).astype(np.int32)], False, 0, 1)
                distance = cv2.distanceTransform(line, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
                self.assertLessEqual(
                    distance[ink > 0].max(),
                    .49 * float(brush.get("stroke-width")) / 2)
            # Repositioning the brush on 圚 rasterizes an all-off-curve loop.
            svg = ET.parse(next(args.output.glob("圚-*.svg"))).getroot()
            self.assertEqual(len(svg.find("{*}g")[1]), 15)
            for c, count in [("㗅", 12), ("㜮", 17), ("㶥", 7), ("㝃", 10), ("䆲", 16)]:
                with self.subTest(character=c):
                    svg = ET.parse(next(args.output.glob(f"{c}-*.svg"))).getroot()
                    strokes = [outline(p.get("d")) for p in svg.find("{*}g")[1]]
                    self.assertEqual(len(strokes), count)
                    for i, stroke in enumerate(strokes, 1):
                        self.assertEqual(len(list(stroke.contours)), 1, i)
                    glyph, _ = read_svg(args.font, c)
                    difference = pathops.op(glyph, union(strokes), pathops.PathOp.XOR)
                    self.assertLess(difference.area / glyph.area, .0001)
                    if c == "㗅":
                        # The full top-right turn belongs to 口, never 胡.
                        self.assertTrue(strokes[1].contains((269, 290)))
                        self.assertGreater(strokes[3].bounds[0], 280)
                    elif c == "㜮":
                        # The sloping stroke and the short bar meet near y=350.
                        self.assertLess(strokes[6].bounds[2], 693)
                        self.assertGreater(strokes[10].bounds[1], 300)
                    elif c == "㶥":
                        # Neither bar of 干 should take a tail from its stem.
                        self.assertLess(strokes[4].bounds[3], 240)
                        self.assertLess(strokes[5].bounds[3], 490)
                        self.assertLess(strokes[6].bounds[2], 670)
                    elif c == "㝃":
                        # The last hook is isolated. The lower bar of 免 shares
                        # ink with the falling stroke, but never with the hook.
                        self.assert_stroke_owners(strokes, [
                            (388, 216), (276, 834), (124, 624), (620, 94), (734, 188),
                            (466, 420), (802, 382), (650, 545), (616, 438), (946, 842),
                        ])
                        self.assertGreater(strokes[9].bounds[1], 575)
                        self.assertTrue(all(p.contains((615, 544)) for p in strokes[7:9]))
                    elif c == "䆲":
                        # Check the ends of all five roof strokes and the dot
                        # and bar of 广 immediately below them.
                        self.assert_stroke_owners(strokes, [
                            (564, 108), (206, 312), (713, 228), (281, 347), (752, 282),
                            (535, 355), (522, 377), (267, 390), (708, 516), (798, 574),
                            (648, 668), (522, 926), (388, 764), (322, 880), (748, 738),
                            (798, 898),
                        ])
                        self.assertLess(strokes[0].bounds[3], 125)
                        self.assertGreater(strokes[4].bounds[0], 560)
                        self.assertGreater(strokes[6].bounds[1], 320)
            # Boolean comparison itself fails on 䊆, so compare rendered ink.
            svg = ET.parse(next(args.output.glob("䊆-*.svg"))).getroot()
            glyph, _ = read_svg(args.font, "䊆")
            target, scale, dx, dy, _ = raster_frame(glyph)
            strokes = svg.find("{*}g")[1]
            self.assertEqual(len(strokes), 12)
            ink = np.maximum.reduce([raster(outline(p.get("d")).transform(scale, 0, 0, scale, dx, dy))
                                     for p in strokes])
            expected = raster(target)
            self.assertLess(np.count_nonzero(ink != expected), .01 * np.count_nonzero(expected))
            for c in "蟚蟙藚":
                svg = ET.parse(next(args.output.glob(f"{c}-*.svg"))).getroot()
                glyph, _ = read_svg(args.font, c)
                strokes = [outline(p.get("d")) for p in svg.find("{*}g")[1]]
                self.assertEqual(len(strokes), 18)
                difference = pathops.op(glyph, union(strokes), pathops.PathOp.XOR)
                self.assertLess(difference.area / glyph.area, .0001, c)

    def check_reviewed_strokes(self, args):
        # Probe the arms as well as the shared ink inside the crossings.
        examples = {
            "㕭": (7, {(571, 458): [5, 6], (589, 520): [6]}),
            "䆐": (30, {(630, 485): [10], (491, 506): [8], (432, 142): [1, 4]}),
            "乮": (6, {(230, 277): [2], (808, 156): [4]}),
            "乗": (9, {(361, 436): [3, 4], (510, 417): [3, 7], (375, 525): [4]}),
            "䶉": (23, {(842, 878): [13], (719, 632): [22], (927, 771): [13]}),
            "䴴": (16, {(349, 219): [1, 2], (445, 778): [11], (783, 333): [13]}),
        }
        for c, (count, probes) in examples.items():
            with self.subTest(character=c):
                svg = ET.parse(next(args.output.glob(f"{c}-*.svg"))).getroot()
                expected_method = "perimeter" if c in "㕭乮乗" else "reviewed"
                self.assertEqual(svg.get("data-method"), expected_method)
                _, grey, _, brushes = svg.find("{*}g")
                strokes = [outline(p.get("d")) for p in grey]
                self.assertEqual(len(strokes), count)
                glyph, _ = read_svg(args.font, c)
                self.assertLess(pathops.op(glyph, union(strokes), pathops.PathOp.XOR).area, .01)
                for point, expected in probes.items():
                    self.assertEqual([i for i, p in enumerate(strokes, 1) if p.contains(point)],
                                     expected, point)
                if c == "䆐":
                    # Straight cap chords plus returned residual ink must not
                    # leave the reviewed end strokes protruding into neighbors.
                    for index in (8, 9, 18, 28):
                        for other in range(len(strokes)):
                            if other == index:
                                continue
                            overlap = pathops.op(strokes[index], strokes[other],
                                                 pathops.PathOp.INTERSECTION).area
                            self.assertLess(overlap, .01, (index + 1, other + 1))
                for i, (stroke, brush) in enumerate(zip(strokes, brushes, strict=True), 1):
                    with self.subTest(stroke=i):
                        self.assertEqual(len(list(stroke.contours)), 1)
                        # At the end of the blue sweep every part of the cut
                        # should already be visible before the black copy appears.
                        ink = raster(stroke.transform(.49, 0, 0, .49))
                        line = np.ones_like(ink)
                        points = np.array([q.split(",") for q in brush.get("points").split()], float)
                        cv2.polylines(line, [np.rint(points * .49).astype(np.int32)], False, 0, 1)
                        distance = cv2.distanceTransform(line, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
                        self.assertLessEqual(distance[ink > 0].max(), .49 * float(brush.get("stroke-width")) / 2)

    def check_contour_segmentation(self, args):
        """Measure the contour-first path directly, without manual overrides."""
        from defusedxml.ElementTree import iterparse
        records = {c: record for c, record in font_records(
            iterparse(args.font, events=("start", "end"))) if c and c in "㕭乮乗㾀"}
        _, lookup = reference_data(args, dict.fromkeys("㕭乮乗㾀", "entries"))
        for c in "㕭乮乗":
            with self.subTest(character=c):
                template, _, _ = lookup(c, None, True)
                automatic = contour_strokes(records[c], template)
                self.assertIsNotNone(automatic)
                manual, method = font_strokes(records[c], template, char=c)
                self.assertEqual(method, "reviewed")
                glyph = outline(records[c][0]).transform(1, 0, 0, -1, 0, records[c][1])
                strokes = []
                for (auto_path, _), (manual_path, _) in zip(automatic, manual, strict=True):
                    p, q = outline(auto_path), outline(manual_path)
                    strokes.append(p)
                    self.assertEqual(len(list(p.contours)), 1)
                    intersection = pathops.op(p, q, pathops.PathOp.INTERSECTION).area
                    combined = pathops.op(p, q, pathops.PathOp.UNION).area
                    self.assertGreater(intersection / combined, .94)
                self.assertLess(pathops.op(glyph, union(strokes), pathops.PathOp.XOR).area
                                / glyph.area, .001)
        # 㾀 has two contours meeting at a repeated vertex. Arc identity must
        # not depend on coordinate keys.
        template, _, _ = lookup("㾀", None, True)
        automatic = contour_strokes(records["㾀"], template)
        self.assertIsNotNone(automatic)
        self.assertEqual(len(automatic), len(template))
        glyph = outline(records["㾀"][0]).transform(1, 0, 0, -1, 0, records["㾀"][1])
        strokes = [outline(d) for d, _ in automatic]
        self.assertLess(pathops.op(glyph, union(strokes), pathops.PathOp.XOR).area
                        / glyph.area, .001)

    def check_contour_ukai_regressions(self, args):
        """Contour-first cuts for fused/counter-heavy UKai glyphs."""
        from defusedxml.ElementTree import iterparse
        expected = {"鱹": 28, "鱫": 24, "鰴": 22, "𤨪": 15, "𦏵": 9,
                    "㪫": 18, "㷫": 15, "㺸": 10, "䁢": 16, "䠷": 13, "唃": 10,
                    "㕙": 15, "㭲": 11, "㠠": 19, "㝢": 12, "㞓": 9,
                    "㕓": 17, "㶑": 20, "㯴": 17, "䇏": 13, "䎚": 21,
                    "㗲": 15, "㩟": 17, "㵟": 16, "㻴": 15, "䋼": 15,
                    "䣳": 12, "䮽": 25, "櫺": 21, "案": 10,
                    "㕭": 7, "亪": 7, "恤": 9, "圝": 22,
                    "㽓": 15, "亁": 12, "兌": 7, "嗗": 12,
                    "塔": 12, "墈": 14, "婈": 11}
        records = {c: record for c, record in font_records(
            iterparse(args.font, events=("start", "end"))) if c and c in expected}
        _, lookup = reference_data(args, expected)
        for c, count in expected.items():
            with self.subTest(character=c):
                template, _, _ = lookup(c, None, True)
                automatic = contour_strokes(records[c], template, char=c)
                self.assertIsNotNone(automatic)
                self.assertEqual(len(automatic), count)
                glyph = pathops.simplify(outline(records[c][0]).transform(
                    1, 0, 0, -1, 0, records[c][1]))
                strokes = [outline(d) for d, _ in automatic]
                self.assertLess(pathops.op(glyph, union(strokes),
                                           pathops.PathOp.XOR).area / glyph.area, .0001)
                for i, (stroke, (_, median)) in enumerate(
                        zip(strokes, automatic, strict=True), 1):
                    self.assertEqual(len(list(stroke.contours)), 1, i)
                    points = [tuple(q) for q in median]
                    self.assertTrue(all(stroke.contains(q) for q in points), c)
                if c == "䠷":
                    # The small head of the bottom 撇 belongs to it, not 竖.
                    self.assertTrue(strokes[6].contains((408, 530)))
                    self.assertFalse(strokes[2].contains((408, 530)))
                elif c == "唃":
                    # The inner 土 of 角 follows horizontal, vertical, horizontal.
                    narrow9 = strokes[8].bounds
                    flat10 = strokes[9].bounds
                    self.assertGreater(narrow9[3] - narrow9[1], 200)
                    self.assertLess(narrow9[2] - narrow9[0], 120)
                    self.assertLess(flat10[3] - flat10[1], 120)
                    self.assertGreater(flat10[2] - flat10[0], 250)
                elif c in ("㝢", "㞓"):
                    # Default cuts must not add rounded caps into the adjoining
                    # stroke; --endcaps opts into those tangent-following caps.
                    intrusive = {"㝢": [(2, (273, 229))],
                                 "㞓": [(3, (417, 496)), (7, (482, 787))]}[c]
                    capped = contour_strokes(records[c], template, char=c, endcaps=True)
                    self.assertIsNotNone(capped)
                    for index, point in intrusive:
                        self.assertFalse(strokes[index].contains(point), point)
                        self.assertTrue(outline(capped[index][0]).contains(point), point)
                    for index, (path_data, _) in enumerate(capped, 1):
                        self.assertEqual(len(list(outline(path_data).contours)), 1, index)
                elif c == "㕙":
                    # Stroke 5 must not bleed into the crossing strokes 6/7.
                    for other in (5, 6):
                        overlap = pathops.op(strokes[4], strokes[other],
                                             pathops.PathOp.INTERSECTION).area
                        self.assertLess(overlap, .01, other + 1)
                elif c == "㠠":
                    # The tiny end bevel belongs to stroke 3, not a sliver on 2.
                    self.assertFalse(strokes[1].contains((326, 495)))
                    self.assertTrue(strokes[2].contains((326, 495)))
                elif c == "㪫":
                    # The 目 vertical, inner bars, and bottom bar stay clean.
                    self.assertLess(strokes[9].bounds[2], 280)
                    self.assertLess(strokes[11].bounds[3] - strokes[11].bounds[1], 60)
                elif c == "㕓":
                    # The corner lobe at the right end of 黑's first horizontal
                    # belongs to the vertical hook, not the horizontal.
                    self.assertFalse(strokes[6].contains((660, 355)))
                    self.assertTrue(strokes[3].contains((660, 355)))
                elif c == "㯴":
                    # Split the right half of 艹 into horizontal plus vertical.
                    self.assertGreater(strokes[4].bounds[0], 650)
                    self.assertLess(strokes[6].bounds[2] - strokes[6].bounds[0], 120)
                elif c == "䇏":
                    # The first vertical of 口 keeps its full left side.
                    self.assertGreater(strokes[7].bounds[3] - strokes[7].bounds[1], 120)
                elif c == "䎚":
                    # The right arm of the middle horizontal belongs to it.
                    self.assertTrue(strokes[15].contains((950, 550)))
                    self.assertFalse(strokes[14].contains((950, 550)))
                elif c in ("亪", "恤"):
                    # Sparse zero-inward contours and component-guide retries
                    # keep the brush close to the actual stroke width.
                    self.assertLess(max(
                        brush_radius(stroke, median, 1)
                        for stroke, (_, median) in zip(strokes, automatic, strict=True)), 100)
                elif c == "㗲":
                    # The first long horizontal keeps its ink through 畫's vertical.
                    self.assertTrue(strokes[4].contains((600, 270)))
                elif c == "㩟":
                    # 共's second horizontal keeps its crossing with the vertical.
                    self.assertTrue(strokes[7].contains((680, 410)))
                elif c == "㵟":
                    # 微's fused 彳 body and lower middle strokes stay separate.
                    self.assertGreater(strokes[5].area, 10000)
                    self.assertTrue(strokes[5].contains((330, 800)))
                    self.assertTrue(strokes[9].contains((500, 500)))
                elif c == "㻴":
                    # 王's vertical no longer adds a cap bump into the bottom bar.
                    self.assertLess(pathops.op(strokes[2], strokes[3],
                                               pathops.PathOp.INTERSECTION).area, .01)
                elif c == "䋼":
                    # The fused dot absorbs the lower-arm needle at 糹's turn.
                    self.assertFalse(strokes[1].contains((348, 550)))
                    self.assertTrue(strokes[2].contains((348, 550)))
                elif c == "䣳":
                    # 酉's outer verticals keep their own sides of the box.
                    self.assertTrue(strokes[1].contains((150, 500)))
                    self.assertFalse(strokes[2].contains((150, 500)))
                    self.assertTrue(strokes[2].contains((420, 700)))
                elif c == "䮽":
                    # 馬's left vertical no longer takes a wedge from the bottom bar.
                    self.assertLess(strokes[1].bounds[2], 230)
                    self.assertLess(strokes[5].bounds[0], 180)
                elif c == "櫺":
                    # 木's first horizontal owns both sides of its vertical.
                    self.assertTrue(strokes[0].contains((300, 350)))
                    self.assertFalse(strokes[2].contains((300, 350)))
                elif c == "㽓":
                    # The short horizontal no longer picks up an end spike.
                    self.assertGreater(strokes[6].bounds[1], 600)
                    self.assertLess(strokes[6].bounds[3], 710)
                elif c == "亁":
                    # The left radical's vertical ends at the 日 box; its bars
                    # are not folded into the vertical or neighbouring strokes.
                    self.assertLess(strokes[1].bounds[2] - strokes[1].bounds[0], 160)
                    self.assertLess(strokes[1].bounds[3], 380)
                    self.assertTrue(strokes[1].contains((357, 194)))
                    self.assertFalse(strokes[0].contains((357, 194)))
                    self.assertGreater(strokes[4].area, 3000)
                elif c == "兌":
                    # Strokes 3-6 keep their separate upper and crossing parts.
                    self.assertGreater(strokes[2].area, 8000)
                    self.assertGreater(strokes[2].bounds[2] - strokes[2].bounds[0], 100)
                    self.assertLess(strokes[3].bounds[3], 500)
                    self.assertTrue(strokes[2].contains((310, 420)))
                    self.assertFalse(strokes[3].contains((310, 420)))
                elif c == "嗗":
                    # Stroke 5 no longer takes the upper arm of stroke 6.
                    self.assertGreater(strokes[5].area, 7500)
                    self.assertTrue(strokes[5].contains((717, 210)))
                    self.assertFalse(strokes[4].contains((717, 210)))
                elif c == "圚":
                    # The outer 囗 vertical and the inner 貴 strokes stay in
                    # their own groups.
                    self.assertLess(strokes[0].bounds[2], 280)
                    self.assertTrue(strokes[1].contains((262, 160)))
                    self.assertFalse(strokes[0].contains((262, 160)))
                    self.assertGreater(strokes[8].area, 12000)
                elif c == "塔":
                    # Stroke 1 is the 土 top horizontal, not the vertical or a
                    # sliver at the right.
                    self.assertGreater(strokes[0].bounds[2] - strokes[0].bounds[0], 200)
                    self.assertLess(strokes[0].bounds[3] - strokes[0].bounds[1], 120)
                    self.assertTrue(strokes[0].contains((214, 392)))
                    self.assertFalse(strokes[1].contains((214, 392)))
                elif c == "墈":
                    # Stroke 9 no longer clips a wedge from the head of 11.
                    self.assertTrue(strokes[10].contains((568, 564)))
                    self.assertFalse(strokes[8].contains((568, 564)))
                elif c == "婈":
                    # The top horizontal of 夌 and its vertical stay separate.
                    self.assertGreater(strokes[3].area, 8000)
                    self.assertGreater(strokes[3].bounds[2] - strokes[3].bounds[0], 200)
                    self.assertTrue(strokes[3].contains((668, 235)))
                    self.assertFalse(strokes[4].contains((668, 235)))
        # A dense-convex retry must still reject a huge overlapping repair
        # candidate that only improves raw median-point hits.
        template, _, _ = lookup("㕭", None, True)
        dense = _contour_strokes(records["㕭"], template, char="㕭", dense_threshold=35)
        self.assertIsNotNone(dense)
        self.assertLess(max(brush_radius(d, m, 1) for d, m in dense), 100)

    def check_complex_characters(self, args):
        """Complex glyphs stay single-contoured without needle flaps."""
        from defusedxml.ElementTree import iterparse
        # Dense, many-component characters where ownership is hardest.
        expected = {"𧄧": 0, "龘": 0, "饢": 0, "鬱": 0, "麤": 1, "釅": 1}
        records = {c: record for c, record in font_records(
            iterparse(args.font, events=("start", "end"))) if c and c in expected}
        _, lookup = reference_data(args, {c: "entries" for c in expected})
        for c, limit in expected.items():
            with self.subTest(character=c):
                template, _, _ = lookup(c, None, True)
                pairs, _ = font_strokes(records[c], template, char=c)
                strokes = [outline(d) for d, _ in pairs]
                self.assertEqual(len(strokes), len(template))
                for i, stroke in enumerate(strokes, 1):
                    self.assertEqual(len(list(stroke.contours)), 1, i)
                self.assertLessEqual(sum(needle_flaps(s) for s in strokes), limit)
                self.assertInkCovered(strokes, pathops.simplify(outline(
                    records[c][0]).transform(1, 0, 0, -1, 0, records[c][1])))

    def check_template_fallback_connectivity(self, args):
        """Raster template cuts must reassign detached islands to a neighbour."""
        from defusedxml.ElementTree import iterparse
        chars = "亴㞠䵶"
        records = {c: record for c, record in font_records(
            iterparse(args.font, events=("start", "end"))) if c and c in chars}
        _, lookup = reference_data(args, {c: "entries" for c in chars})
        for c in chars:
            with self.subTest(character=c):
                template, _, _ = lookup(c, None, True)
                pairs, method = font_strokes(records[c], template, char=c)
                self.assertEqual(method, "template")
                strokes = [outline(d) for d, _ in pairs]
                self.assertEqual(len(strokes), len(template))
                for i, stroke in enumerate(strokes, 1):
                    self.assertEqual(len(list(stroke.contours)), 1, i)
                glyph = pathops.simplify(outline(records[c][0]).transform(
                    1, 0, 0, -1, 0, records[c][1]))
                self.assertLess(pathops.op(
                    glyph, union(strokes), pathops.PathOp.XOR).area / glyph.area, .0001)

    def check_sliver_rejection(self, args):
        """No accepted cut may leave a stroke holding a sliver of its guide."""
        from defusedxml.ElementTree import iterparse
        chars = "赧袬鄝鷚𦅛盭㦛辠钃羻巘藠嶴"
        records = {c: record for c, record in font_records(
            iterparse(args.font, events=("start", "end"))) if c and c in chars}
        _, lookup = reference_data(args, {c: "entries" for c in chars})
        for c in chars:
            with self.subTest(character=c):
                template, _, _ = lookup(c, None, True)
                glyph = pathops.simplify(outline(records[c][0]).transform(
                    1, 0, 0, -1, 0, records[c][1]))
                automatic = contour_strokes(records[c], template, char=c)
                pairs, method = font_strokes(records[c], template, char=c)
                strokes = [outline(d) for d, _ in pairs]
                self.assertEqual(len(strokes), len(template))
                for i, stroke in enumerate(strokes, 1):
                    self.assertEqual(len(list(stroke.contours)), 1, i)
                    self.assertGreater(stroke.area, 500, i)
                if c in "赧袬鄝鷚𦅛盭巘藠":
                    # The dense, demons or combined retry repairs the sliver.
                    self.assertIsNotNone(automatic, c)
                    self.assertGreaterEqual(
                        min(guide_ratios(automatic, template, glyph.area)), .19, c)
                else:
                    # The template cut is single-contour and keeps every guide.
                    self.assertGreater(min(guide_ratios(pairs, template, glyph.area)),
                                       .1 if c == "羻" else .25, c)
                self.assertInkCovered(strokes, glyph, miss=.01)

    def check_template_fallback_keeps_ink(self, args):
        """辠's matched regions lose a third of the glyph; the cut must not."""
        from defusedxml.ElementTree import iterparse
        chars = "辠"
        records = {c: record for c, record in font_records(
            iterparse(args.font, events=("start", "end"))) if c and c in chars}
        _, lookup = reference_data(args, {c: "entries" for c in chars})
        for c in chars:
            with self.subTest(character=c):
                template, _, _ = lookup(c, None, True)
                pairs, method = font_strokes(records[c], template, char=c)
                self.assertEqual(method, "template")
                glyph = pathops.simplify(outline(records[c][0]).transform(
                    1, 0, 0, -1, 0, records[c][1]))
                strokes = [outline(d) for d, _ in pairs]
                for i, stroke in enumerate(strokes, 1):
                    self.assertEqual(len(list(stroke.contours)), 1, i)
                self.assertInkCovered(strokes, glyph, miss=.01)

    def assertInkCovered(self, strokes, glyph, miss=.01, extra=.01):
        """Raster coverage: PathOps areas are unreliable for compound paths."""
        _, scale, dx, dy, _ = raster_frame(glyph)
        ink = raster(glyph.transform(scale, 0, 0, scale, dx, dy)) > 0
        covered = np.logical_or.reduce(
            [raster(stroke.transform(scale, 0, 0, scale, dx, dy)) > 0
             for stroke in strokes])
        kernel = np.ones((3, 3), np.uint8)
        interior = cv2.erode(cv2.erode(ink.astype(np.uint8), kernel), kernel) > 0
        outer = cv2.dilate(ink.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        self.assertLess(int((interior & ~covered).sum()) / max(int(interior.sum()), 1), miss)
        self.assertLess(int((covered & ~outer).sum()) / max(int(ink.sum()), 1), extra)

    def assert_stroke_owners(self, strokes, points):
        """Each probe is inside exactly one stroke, in writing order."""
        self.assertEqual(len(strokes), len(points))
        for i, point in enumerate(points, 1):
            with self.subTest(stroke=i, point=point):
                owners = [j for j, p in enumerate(strokes, 1) if p.contains(point)]
                self.assertEqual(owners, [i])

    def test_noto_export_preserves_font_and_reports_absent_glyphs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = SimpleNamespace(typeface="noto-sans-tc", data=root, output=root/"result",
                                   **{key: root/name for key, name in DEFAULTS.items()})
            args.font.write_text('<svg><font horiz-adv-x="1000"><font-face ascent="880"/>'
                                 '<glyph unicode="一" d="M50 400H950V320H50Z"/></font></svg>')
            def lookup(*args):
                return [("unused", [(50, 410), (950, 410)])], "graphics", "一"

            with (patch("dictionary.inventory", return_value={"一": "entries", "二": "entries"}),
                  patch("dictionary.frequencies", return_value={"一": 4}),
                  patch("dictionary.stroke_data", return_value=({"一": 1}, {})),
                  patch("dictionary.reference_data", return_value=({"一": []}, lookup)),
                  patch("dictionary.shutil.copy", side_effect=lambda src, dest: dest.touch())):
                export(args)
            with ZipFile(root/"result.zip") as archive:
                svg = ET.fromstring(archive.read("result/一-4.svg"))
                self.assertEqual(svg.get("data-typeface"), "noto-sans-tc")
                self.assertEqual(svg.get("data-method"), "contours")
                self.assertEqual(svg.get("data-order-source"), "graphics")
                self.assertIn("二,U+4E8C", archive.read("result/missing-noto-sans-tc.csv").decode())
                self.assertIn("result/NotoSansTC-OFL.txt", archive.namelist())

    def test_mincho_uses_skeleton_even_for_common_character(self):
        segment = [[[[20, 100], [180, 100], [180, 105]]], [[20, 100], [180, 100]], 0, 0]
        def lookup(*args):
            return [("unused", [(120, 388), (904, 388)])], "graphics", "一"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = SimpleNamespace(typeface="mincho", output=root/"result",
                                   **{key: root/name for key, name in DEFAULTS.items()})
            with (patch("dictionary.inventory", return_value={"一": "entries"}),
                  patch("dictionary.font_chars", return_value={"一"}),
                  patch("dictionary.frequencies", return_value={"一": 3}),
                  patch("dictionary.stroke_data", return_value=({"一": 1}, {"一": "1"})),
                  patch("dictionary.reference_data", return_value=({"一": []}, lookup)),
                  patch("dictionary.kage_shapes", return_value=[("一", {"u4e00": [segment]})]) as kage,
                  patch("dictionary.shutil.copy", side_effect=lambda src, dest: dest.touch())):
                export(args)
            kage.assert_called_once_with(args, ["一"])
            svg = ET.parse(args.output/"一-3.svg").getroot()
            self.assertEqual(svg.get("data-source"), "GlyphWiki Mincho (inferred)")
            with (args.output/"inferred.csv").open(encoding="utf-8") as stream:
                row = next(csv.DictReader(stream))
                self.assertEqual(row["reference"], "u4e00")
                self.assertEqual(row["order_source"], "graphics")

    def test_mincho_nonconsecutive_turn_in_佢(self):
        # GlyphWiki draws the outer vertical and bottom bar around the top bar.
        segments = [[(69, 17), (13, 118)], [(46, 74), (46, 186)],
                    [(91, 33), (91, 175)], [(91, 33), (182, 33)],
                    [(91, 175), (186, 175)], [(91, 74), (165, 74)],
                    [(165, 74), (165, 124)], [(91, 124), (165, 124)]]
        raw = [([i], m, 0, 0) for i, m in enumerate(segments)]
        guides = [[(280, 111), (179, 428), (58, 578)], [(229, 401), (237, 908)],
                  [(496, 234), (880, 209)], [(499, 420), (807, 424), (748, 521)],
                  [(486, 576), (807, 562)], [(428, 227), (442, 779), (962, 775)]]
        reference = [("", [(x, 900-y) for x, y in m]) for m in guides]
        _, groups = match_reference({"u4f62-g": raw}, reference)
        self.assertEqual([p for p, _ in groups], [[0], [1], [3], [5, 6], [7], [2, 4]])
        self.assertEqual("".join(kind(m) for _, m in groups), "321515")
        # An unused, disconnected segment must force fallback, never disappear.
        raw.append(([8], [(10, 180), (20, 190)], 0, 0))
        self.assertIsNone(match_reference({"u4f62-g": raw}, reference))

    def test_mincho_這_writes_言_before_辶(self):
        # u9019-g draws 辶 first, with two segments ending at (50, 154).
        segments = [[(23, 25), (56, 56)], [(14, 89), (50, 89)],
                    [(50, 89), (50, 154)], [(17, 179), (50, 154)],
                    [(32, 169), (178, 176)], [(107, 14), (128, 40)],
                    [(70, 49), (186, 49)], [(81, 72), (169, 72)],
                    [(79, 92), (172, 92)], [(90, 114), (90, 148)],
                    [(90, 114), (160, 114)], [(160, 114), (160, 148)],
                    [(90, 148), (156, 148)]]
        raw = [([i], m, 0, end) for i, (m, end) in enumerate(zip(
            segments, [8, 2, 32, 7, 0, 8, 0, 0, 0, 13, 2, 23, 2]))]
        guides = [[(600, 830), (680, 759)], [(435, 628), (862, 674)],
                  [(527, 527), (728, 560)], [(547, 433), (733, 460)],
                  [(484, 333), (563, 150)], [(530, 336), (761, 333), (703, 239)],
                  [(579, 178), (762, 207)], [(226, 775), (341, 680)],
                  [(101, 483), (294, 497), (255, 371), (302, 262), (274, 198)],
                  [(89, 153), (295, 176), (769, 31), (982, 68)]]
        _, groups = match_reference({"u9019-g": raw}, [("", m) for m in guides])
        self.assertEqual([p for p, _ in groups],
                         [[5], [6], [7], [8], [9], [10, 11], [12], [0], [1, 2, 3], [4]])
        self.assertEqual(groups[8][1][-1], (17, 179))

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/"test.db"
            conn = sqlite3.connect(db)
            conn.executescript("""
                CREATE TABLE entries(traditional, simplified);
                INSERT INTO entries VALUES ('漢字', '汉字');
                CREATE TABLE examples(traditional, simplified);
                INSERT INTO examples VALUES ('字〇', NULL);
                CREATE TABLE definitions(definition);
                INSERT INTO definitions VALUES ('hello, 𨋢 ⼀!');
                CREATE TABLE example_translations(translation);
                INSERT INTO example_translations VALUES ('㇐');
            """)
            conn.close()
            result = inventory(db)
            self.assertEqual(set(result), set("漢汉字〇𨋢⼀㇐"))
            self.assertEqual(result["字"], "entries")

    def test_exact_font_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            font = Path(tmp)/"font.svg"
            font.write_text('<svg xmlns="http://www.w3.org/2000/svg"><font>'
                            '<glyph unicode="一" d="M0 0H10V1Z"/>'
                            '<glyph unicode="⼀" d=""/></font></svg>', encoding="utf-8")
            self.assertEqual(font_chars(font), {"一"})

    def test_corner(self):
        segments = [
            [[[[20, 20], [180, 20], [180, 24]]], [[20, 20], [180, 20]], 0, 2],
            [[[[180, 20], [180, 180], [184, 180]]], [[180, 20], [180, 180]], 22, 0],
        ]
        strokes, _ = render_skeleton({"corner": segments}, 1, "5")
        self.assertEqual(len(strokes), 1)
        self.assertEqual(strokes[0][0].count("M"), 2)
        self.assertEqual(strokes[0][1][0], (120, 780))
