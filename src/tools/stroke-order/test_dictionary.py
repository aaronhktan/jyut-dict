import argparse
import csv
import io
import multiprocessing
import sqlite3
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from animate import kind, render_skeleton
from dictionary import build_parser, export, inventory
from dictionary_data import DEFAULTS, GLYPHWIKI, add_inputs, prepare, store
from mincho import match_reference


class DictionaryTests(unittest.TestCase):
    def test_processes_defaults_to_cpu_count(self):
        import os
        parser = build_parser()
        self.assertEqual(parser.parse_args([]).processes, os.cpu_count() or 1)
        self.assertEqual(parser.parse_args(["--processes", "3"]).processes, 3)
        self.assertEqual(parser.parse_args(["-j", "2"]).processes, 2)
        with self.assertRaises(SystemExit):
            parser.parse_args(["--processes", "0"])

    def test_parser_is_mincho_only(self):
        help_text = build_parser().format_help()
        for removed in ("--typeface", "--font", "--endcaps", "--component-guides"):
            self.assertNotIn(removed, help_text)

    def test_parallel_export_matches_sequential(self):
        if "fork" not in multiprocessing.get_all_start_methods():
            self.skipTest("Patched lookups require fork inheritance")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            segment = [[[[20, 100], [180, 100], [180, 105]]], [[20, 100], [180, 100]], 0, 0]

            def lookup(c, *_):
                if c in "一二":
                    return [("unused", [(50, 50), (150, 50)])], "graphics", c
                return None

            def skeleton(variants, count, order):
                return [("M30 30H170V90H30Z", [(30, 60), (170, 60)])], "u4e09"

            with (patch("dictionary.inventory",
                        return_value={"一": "entries", "二": "entries", "三": "entries"}),
                  patch("dictionary.frequencies", return_value={"一": 2, "二": 2, "三": 2}),
                  patch("dictionary.stroke_data", return_value=({}, {})),
                  patch("dictionary.reference_data", return_value=({}, lookup)),
                  patch("dictionary.match_reference", return_value=None),
                  patch("dictionary.render_skeleton", side_effect=skeleton),
                  patch("dictionary.kage_shapes",
                        return_value=[(c, {f"u{ord(c):04x}": [segment]}) for c in "一二三"]),
                  patch("dictionary.shutil.copy", side_effect=lambda src, dest: dest.touch())):
                for processes, name in [(1, "seq"), (2, "par")]:
                    args = SimpleNamespace(output=root/name/"result", processes=processes,
                                           **{key: root/name for key in DEFAULTS})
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
                output = Path("output/dictionary-mincho")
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

    def test_mincho_uses_skeleton_even_for_common_character(self):
        segment = [[[[20, 100], [180, 100], [180, 105]]], [[20, 100], [180, 100]], 0, 0]
        def lookup(*args):
            return [("unused", [(120, 388), (904, 388)])], "graphics", "一"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = SimpleNamespace(output=root/"result",
                                   **{key: root/name for key, name in DEFAULTS.items()})
            with (patch("dictionary.inventory", return_value={"一": "entries"}),
                  patch("dictionary.frequencies", return_value={"一": 3}),
                  patch("dictionary.stroke_data", return_value=({"一": 1}, {"一": "1"})),
                  patch("dictionary.reference_data", return_value=({"一": []}, lookup)),
                  patch("dictionary.kage_shapes", return_value=[("一", {"u4e00": [segment]})]) as kage,
                  patch("dictionary.shutil.copy", side_effect=lambda src, dest: dest.touch())):
                export(args)
            kage.assert_called_once_with(args, ["一"])
            svg = ET.parse(args.output/"一-3.svg").getroot()
            self.assertEqual(svg.get("data-source"), "GlyphWiki Mincho (inferred)")
            with (args.output/"manifest.csv").open(encoding="utf-8") as stream:
                row = next(csv.DictReader(stream))
                self.assertEqual(row["reference"], "u4e00")
                self.assertEqual(row["order_source"], "graphics")
                self.assertEqual(row["inferred"], "False")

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

    def test_corner(self):
        segments = [
            [[[[20, 20], [180, 20], [180, 24]]], [[20, 20], [180, 20]], 0, 2],
            [[[[180, 20], [180, 180], [184, 180]]], [[180, 20], [180, 180]], 22, 0],
        ]
        strokes, _ = render_skeleton({"corner": segments}, 1, "5")
        self.assertEqual(len(strokes), 1)
        self.assertEqual(strokes[0][0].count("M"), 2)
        self.assertEqual(strokes[0][1][0], (120, 780))


if __name__ == "__main__":
    unittest.main()
