import sqlite3
import tempfile
import unittest
from pathlib import Path

from dictionary import font_chars, inventory, render_skeleton


class DictionaryTests(unittest.TestCase):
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
