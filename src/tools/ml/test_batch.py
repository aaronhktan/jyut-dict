"""Whole-font integration check using a tiny font subset and no dictionary exports."""
import csv
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


class BatchTest(unittest.TestCase):
    def test_portable_export_and_resume(self):
        # Include two canonically equivalent characters, a radical, an
        # unlabeled character, a tiny-loop regression and a non-Han negative.
        keep = "木啲節節⺅㐁龘芭"
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            root = Path(folder)
            for name in ("ml.py", "inputs.py", "geometry.py", "ordering.py", "batch.py",
                         "ukai.py", "noto.py", "quality.py", "catalog.html", "bridges.model", "training.json"):
                shutil.copyfile(HERE/name, root/name)
            (root/".venv").symlink_to(HERE/".venv", target_is_directory=True)
            svg = ET.Element("svg")
            font = ET.SubElement(svg, "font", {"horiz-adv-x": "1024"})
            ET.SubElement(font, "font-face", {"units-per-em": "1024", "ascent": "900"})
            for _, node in ET.iterparse(HERE/"data/ar-pl-ukai-cn.svg"):
                if node.tag.split("}")[-1] == "glyph" and node.get("unicode") in list(keep+"A"):
                    ET.SubElement(font, "glyph", node.attrib)
                node.clear()
            path = root/"subset.svg"
            ET.ElementTree(svg).write(path, encoding="utf-8")
            cmd = [sys.executable, str(root/"ml.py"), "--all", "--jobs", "1",
                   "--data", str(HERE/"data"), "--font", str(path), "--archive"]
            subprocess.run(cmd, cwd=HERE, check=True)
            out = root/"output/ukai/all"
            (out/"svg/U+6728.svg").unlink()
            subprocess.run([*cmd, "--resume"], cwd=HERE, check=True)
            with ZipFile(out/"ukai.zip") as archive:
                self.assertIsNone(archive.testzip())
                self.assertIn("evaluation.md", archive.namelist())
                stats = json.loads(archive.read("summary.json"))
                self.assertEqual(stats["failed"], 0)
                rows = list(csv.DictReader(io.StringIO(archive.read("scores.csv").decode())))
                self.assertEqual({r["character"] for r in rows}, set(keep))
                for row in rows:
                    self.assertTrue(0 < float(row["glyph_iou"]) <= 100)
                    self.assertTrue(0 < float(row["continuity"]) <= 100)
                    svg = ET.fromstring(archive.read(row["filename"]))
                    self.assertEqual(svg.findtext("{*}title"), row["character"])
                    self.assertEqual(len(svg.findall(".//{*}polyline")), int(row["strokes"]))
                self.assertEqual(len({r["filename"] for r in rows}), len(keep))

            # A second font must not reuse the first journal, even with
            # --resume. Exercise the rectangular counter in a synthetic 口.
            journal = (out/"results.jsonl").read_bytes()
            svg = ET.Element("svg")
            font = ET.SubElement(svg, "font", {"horiz-adv-x": "1000"})
            ET.SubElement(font, "font-face", {"units-per-em": "1000", "ascent": "880"})
            ET.SubElement(font, "glyph", unicode="口",
                          d="M100 800H900V0H100ZM180 720V80H820V720Z")
            noto = root/"noto-sans-tc-regular.svg"
            ET.ElementTree(svg).write(noto, encoding="utf-8")
            subprocess.run([*cmd[:-2], str(noto), "--resume"], cwd=HERE, check=True)
            second = root/"output/noto-sans-tc/all"
            self.assertEqual(journal, (out/"results.jsonl").read_bytes())
            self.assertIn("Noto Sans TC Regular", (second/"review.html").read_text())
            glyph = ET.parse(second/"svg/U+53E3.svg").getroot()
            self.assertEqual(glyph.get("data-typeface"), "noto-sans-tc")
            self.assertEqual(glyph.get("viewBox"), "0 0 1000 1000")
            self.assertEqual(len(glyph.findall(".//{*}polyline")), 3)
            with (second/"scores.csv").open() as stream:
                row, = csv.DictReader(stream)
            self.assertEqual(row["raw_count"], "3")
            self.assertEqual(float(row["glyph_iou"]), 100)


if __name__ == "__main__":
    unittest.main()
