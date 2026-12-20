import argparse
import csv
import io
import sqlite3
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from dictionary import export, font_chars, inventory, kind, render_skeleton
from dictionary_data import DEFAULTS, GLYPHWIKI, add_inputs, prepare, store
from mincho import match_reference


class DictionaryTests(unittest.TestCase):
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
