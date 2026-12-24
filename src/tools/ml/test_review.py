"""End-to-end review tests in a temporary export. Run with Python + Playwright."""
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from review import server

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

HERE = Path(__file__).resolve().parent
CODE = "U+5341"
# A horizontal branch joined to the left stem. A separate stroke crosses
# the lasso: it must retain its exact outline and original pen.
STEM = "M150 100H250V400H850Q900 450 850 500H250V900H150Z"
CROSS = "M500 100H560V900H500Z"
PEN = "530,120 530,880"


@unittest.skipUnless(sync_playwright, "Install Playwright to run browser tests")
class ReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root/"review").mkdir()
        for name in ("ml.py", "geometry.py", "ordering.py", "inputs.py", "ukai.py", "noto.py",
                     "review/apply.py", "review/cuts.py"):
            shutil.copyfile(HERE/name, root/name)
        (root/".venv").symlink_to(HERE/".venv", target_is_directory=True)
        export = root/"output/ukai/all/svg"
        export.mkdir(parents=True)
        (export/f"{CODE}.svg").write_text(f"""
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
            <path class="outline" d="{STEM}"/><path class="outline" d="{CROSS}"/>
            <polyline points="200,120 200,880"/><polyline points="{PEN}"/></svg>""")
        self.training = root/"reviewed/training/graphics-reviewed.txt"
        self.training.parent.mkdir(parents=True)
        self.training.write_text("keep me")
        self.applied = root/f"reviewed/applied/ukai/all/{CODE}.svg"
        self.review = root/f"reviewed/ukai/all/{CODE}.json"
        (root/"ar-pl-ukai-cn.svg").write_text('<svg><font-face ascent="900"/></svg>')
        rows = {CODE: dict(unicode=CODE, character="十", strokes="2", filename=f"svg/{CODE}.svg")}
        for change in (patch.object(server, "ML", root),
                       patch.multiple(server.State, data=root, rows=rows, typeface="ukai", variant="all")):
            change.start()
            self.addCleanup(change.stop)
        http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        pw = sync_playwright().start()
        self.addCleanup(pw.stop)
        browser = pw.chromium.launch()
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport={"width": 1440, "height": 1100})
        self.page.set_default_timeout(10000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(f"http://127.0.0.1:{http.server_port}/")
        self.page.click("#list button")
        self.page.wait_for_selector("#stage svg")

    def lasso(self, move=False):
        page = self.page
        page.click('[data-mode="cut"]')
        boxes = page.locator(".stroke-list input")
        boxes.first.check()
        if move:
            boxes.nth(1).check()
        page.get_by_text("Move portion" if move else "Split by drawing").first.click()
        box = page.locator("#stage svg").bounding_box()
        for i, (x, y) in enumerate([(256, 360), (650, 330), (960, 370), (956, 590),
                                     (600, 560), (245, 550), (241, 495), (259, 450),
                                     (246, 418), (256, 360)]):
            page.mouse.move(box["x"] + x*box["width"]/1024, box["y"] + y*box["height"]/1024,
                            steps=6 if i else 1)
            if not i:
                page.mouse.down()
        page.mouse.up()

    def apply(self):
        with self.page.expect_response("**/api/apply/*") as response:
            self.page.click("#save")
        self.assertTrue(response.value.ok, response.value.text())
        self.page.wait_for_selector('#stage svg[data-review="true"]')
        self.assertEqual(self.page.locator("#stage svg").count(), 1)
        self.assertEqual(self.training.read_text(), "keep me")
        self.assertEqual(self.errors, [])

    def test_correction_quality(self):
        page = self.page
        self.review.parent.mkdir(parents=True, exist_ok=True)
        self.review.write_text(json.dumps({"corrected": True}))
        page.reload()
        page.wait_for_selector('#corrected[aria-pressed="true"]')
        self.assertEqual(page.locator("#apply").count(), 0)
        self.assertEqual(page.locator("#list .dot.corrected").count(), 1)
        page.click("#improve")
        page.wait_for_selector("#list .dot.improve")
        saved = json.loads(self.review.read_text())
        self.assertTrue(saved["corrected"] and saved["needs_improvement"])
        self.assertFalse(saved["flagged"])
        page.reload()
        page.wait_for_selector('#improve[aria-pressed="true"]')
        page.check("#corrected-only")
        self.assertEqual(page.locator("#list .char").count(), 0)
        page.check("#improve-only")
        self.assertEqual(page.locator("#list .dot.improve").count(), 1)
        page.click("#corrected")
        page.wait_for_selector("#list .dot.corrected")
        self.assertFalse(json.loads(self.review.read_text())["needs_improvement"])

    def test_arrow_navigation(self):
        page = self.page
        for char in "千卅":
            code = f"U+{ord(char):04X}"
            server.State.rows[code] = dict(server.State.rows[CODE], unicode=code, character=char)
        page.reload()
        page.wait_for_selector("#stage svg")
        page.fill("#search", "十卅")
        page.keyboard.press("ArrowRight")
        self.assertEqual(page.inner_text("#glyph"), "十")
        page.click('[data-mode="cut"]')
        for key, char in [("ArrowDown", "卅"), ("ArrowLeft", "十"),
                          ("ArrowRight", "卅"), ("ArrowUp", "十")]:
            page.keyboard.press(key)
            page.wait_for_function("char => state.current.character === char", arg=char)
        self.assertFalse(self.review.exists())
        self.assertEqual(self.errors, [])

    def test_space_save_next(self):
        page = self.page
        for char in "千卅":
            code = f"U+{ord(char):04X}"
            server.State.rows[code] = dict(server.State.rows[CODE], unicode=code, character=char)
        page.reload()
        page.wait_for_selector("#stage svg")
        page.fill("#search", "十卅")
        page.keyboard.press("Space")
        self.assertFalse(self.review.exists())
        page.click('[data-mode="cut"]')
        page.keyboard.press("Space")
        self.assertFalse(self.review.exists())
        page.click('[data-mode="animate"]')
        page.route("**/api/review/*", lambda route: route.fulfill(status=500, json={"error": "save failed"}), times=1)
        page.keyboard.press("Space")
        page.wait_for_selector("#status.error")
        self.assertEqual(page.inner_text("#glyph"), "十")
        page.keyboard.press("Space")
        page.wait_for_function('state.current.character === "卅"')
        self.assertTrue(self.review.exists())
        page.keyboard.press("Space")
        page.wait_for_function('state.current.review !== null')
        self.assertEqual(page.inner_text("#glyph"), "卅")
        self.assertEqual(self.errors, [])

    def test_review_fragment(self):
        page = self.page
        for n in range(610):
            code = f"U+{0x6000+n:04X}"
            server.State.rows[code] = dict(server.State.rows[CODE], unicode=code, character=chr(0x6000+n))
        page.reload()
        page.wait_for_selector("#stage svg")
        page.select_option("#sort", "strokes-desc")
        page.get_by_text("Show 300 more").click()
        page.click('[data-mode="cut"]')
        self.assertIn("#U+5341/cut?shown=600&sort=strokes-desc", page.url)
        page.reload()
        page.wait_for_selector("#stage svg.cut")
        self.assertEqual(page.locator("#list .char").count(), 600)
        self.assertEqual(page.input_value("#sort"), "strokes-desc")
        page.click('[data-mode="order"]')
        page.go_back()
        page.wait_for_selector("#stage svg.cut")
        page.fill("#search", "十")
        page.reload()
        page.wait_for_selector("#stage svg.cut")
        self.assertEqual(page.input_value("#search"), "十")
        self.assertEqual(page.locator("#list .char").count(), 1)
        self.assertEqual(self.errors, [])

    def draw_three(self):
        root = self.training.parents[2]
        (root/"fix-diagrams").mkdir()
        for name in ("predict.py", "traces.py", "traces.model"):
            shutil.copyfile(HERE/"fix-diagrams"/name, root/"fix-diagrams"/name)
        page = self.page
        box = page.locator("#stage svg").bounding_box()
        for start, end in [((200, 120), (200, 880)), ((530, 120), (530, 880)),
                           ((210, 450), (850, 450))]:
            for i, (x, y) in enumerate((start, end)):
                page.mouse.move(box["x"] + x*box["width"]/1024, box["y"] + y*box["height"]/1024,
                                steps=10 if i else 1)
                if not i:
                    page.mouse.down()
            page.mouse.up()

    @unittest.skipUnless((HERE/"fix-diagrams/traces.model").exists(), "Train the trace model first")
    def test_draw_and_accept(self):
        page = self.page
        self.assertEqual(page.get_attribute('[data-mode="animate"]', "aria-selected"), "true")
        page.click('[data-mode="draw"]')
        self.assertTrue(page.locator("#infer").is_disabled())
        self.draw_three()
        self.assertEqual(page.inner_text("#draw-count"), "3 drawn")
        self.assertEqual(page.evaluate("state.order.traces"), [])
        page.click("#clear")
        self.assertTrue(page.locator("#infer").is_disabled())
        page.click("#undo")
        page.click("#infer")
        page.wait_for_selector("#accept")
        self.assertEqual(page.locator("#stage .outline").count(), 3)
        self.assertFalse(self.review.exists())
        page.click("#undo")
        self.assertEqual(page.inner_text("#draw-count"), "3 drawn")
        self.assertEqual(page.evaluate("state.cut.strokes.length"), 2)
        page.click("#infer")
        page.click("#adjust")
        self.assertEqual(page.locator(".stroke-list input").count(), 3)
        page.click('[data-mode="animate"]')
        page.click("#accept")
        page.wait_for_function("state.current.review !== null")
        saved = json.loads(self.review.read_text())
        self.assertEqual(saved["order"]["sequence"], ["t1", "t2", "t3"])
        self.assertEqual(len(saved["cut"]["strokes"]), 3)
        self.assertTrue(saved["corrected"])
        self.assertFalse(saved["flagged"])
        self.assertEqual(page.get_attribute("#corrected", "aria-pressed"), "true")
        self.assertEqual(page.locator("#list .dot.corrected").count(), 1)
        self.assertEqual(self.errors, [])

    @unittest.skipUnless((HERE/"fix-diagrams/traces.model").exists(), "Train the trace model first")
    def test_infer_cuts(self):
        page = self.page
        page.click('[data-mode="order"]')
        self.draw_three()
        for attempt in range(2):
            with page.expect_response("**/api/infer/*") as response:
                page.get_by_text("Infer cuts from 3 traces").click()
            self.assertTrue(response.value.ok, response.value.text())
            page.wait_for_selector(".stroke-list input")
            self.assertEqual(page.locator(".stroke-list input").count(), 3)
            self.assertFalse(self.review.exists())
            if not attempt:
                page.click("#undo")
                self.assertEqual(page.locator(".stroke-list input").count(), 2)
                page.click('[data-mode="order"]')
        self.apply()
        saved = json.loads(self.review.read_text())
        self.assertEqual(saved["order"]["sequence"], ["t1", "t2", "t3"])
        self.assertEqual(len(saved["order"]["traces"]), 3)
        paths = ET.parse(self.applied).findall(".//{*}path[@class='outline']")
        self.assertEqual(len(paths), 3)
        self.assertIn("Q", paths[2].get("d"))

    @unittest.skipUnless((HERE/"fix-diagrams/traces.model").exists(), "Train the trace model first")
    def test_inferred_order_after_cut_edits(self):
        page = self.page
        page.click('[data-mode="draw"]')
        self.draw_three()
        page.click("#infer")
        page.click("#adjust")
        original = page.evaluate("state.order.traces.map(t => t.points)")
        boxes = page.locator(".stroke-list input")
        # The last stroke absorbs the first. The middle stroke must stay
        # ahead of the survivor; splitting recovers the original drawings.
        boxes.nth(2).check()
        boxes.first.check()
        page.get_by_text("Merge selected").click()
        self.assertEqual(page.evaluate("state.order.traces.map(t => t.stroke)"), ["t2", "t3"])
        self.apply()
        page.reload()
        page.click('[data-mode="cut"]')
        boxes.nth(1).check()
        page.get_by_text("Split selected").click()
        page.click('[data-mode="order"]')
        self.assertEqual(page.evaluate("state.order.traces.map(t => t.points)"), original)
        self.assertEqual(page.evaluate("tracePlan().sequence"), ["t3-2", "t2", "t3-1"])
        self.assertEqual(page.locator(".trace-chip").count(), 3)
        page.click('[data-mode="cut"]')
        page.click("#undo")
        self.assertEqual(page.evaluate("tracePlan().sequence"), ["t2", "t3"])
        boxes.nth(1).check()
        page.get_by_text("Split selected").click()
        self.apply()
        self.assertEqual(json.loads(self.review.read_text())["order"]["sequence"], ["t3-2", "t2", "t3-1"])

    @unittest.skipUnless((HERE/"fix-diagrams/traces.model").exists(), "Train the trace model first")
    def test_inferred_lasso_guides(self):
        page = self.page
        page.click('[data-mode="draw"]')
        self.draw_three()
        page.click("#infer")
        page.click("#adjust")
        original = page.evaluate("state.order.traces")
        for move in (False, True):
            boxes = page.locator(".stroke-list input")
            boxes.first.check()
            if move:
                boxes.nth(2).check()
            page.get_by_text("Move portion" if move else "Split by drawing").first.click()
            box = page.locator("#stage svg").bounding_box()
            for i, (x, y) in enumerate([(60, 50), (370, 50), (370, 350), (60, 350), (60, 50)]):
                page.mouse.move(box["x"] + x*box["width"]/1024, box["y"] + y*box["height"]/1024,
                                steps=8 if i else 1)
                if not i:
                    page.mouse.down()
            page.mouse.up()
            page.click('[data-mode="order"]')
            traces = page.evaluate("state.order.traces")
            expected = ["t1", "t2", "t3"] if move else ["t1", "t1-p1", "t2", "t3"]
            self.assertEqual([t["stroke"] for t in traces], expected)
            self.assertEqual(traces[-2]["points"], original[1]["points"])
            if not move:
                self.assertTrue(all(150 <= x <= 250 and 100 <= y <= 355 for x,y in traces[1]["points"]))
                self.assertTrue(all(y >= 340 for x,y in traces[0]["points"]))
            page.click('[data-mode="cut"]')
            page.click("#undo")
            self.assertEqual(page.evaluate("state.order.traces"), original)
        self.assertEqual(self.errors, [])

    def test_split_and_playback(self):
        page = self.page
        self.lasso()
        self.assertEqual(page.locator(".stroke-list input").count(), 3)
        page.click('[data-mode="order"]')
        self.assertEqual(page.evaluate('matchStroke([[350,450],[700,450]], $("#stage svg"))'), "s1-p1")
        page.click('[data-mode="animate"]')
        self.assertEqual(page.locator("#stage .outline").count(), 3)
        self.apply()
        root = ET.parse(self.applied)
        paths = root.findall(".//{*}path[@class='outline']")
        self.assertEqual(len(paths), 3)
        self.assertEqual(paths[-1].get("d"), CROSS)
        self.assertEqual(root.findall(".//{*}polyline")[-1].get("points"), PEN)
        self.assertIn("Q", paths[1].get("d"))
        self.assertLess(len(paths[1].get("d")), 100)
        self.assertEqual(page.locator("#stage .outline").evaluate_all("ps => ps.map(p => p.getAttribute('d'))"),
                         [p.get("d") for p in paths])
        self.assertTrue(page.evaluate('''() => {
          const p = document.querySelector("#stage #s2");
          return p.isPointInFill(new DOMPoint(640,450)) && !p.isPointInFill(new DOMPoint(640,370));
        }'''))
        timings = 'getComputedStyle(document.querySelector("#stage .brush"))'
        duration = page.evaluate(f"parseFloat({timings}.animationDuration)")
        self.assertGreater(duration, .1)
        for speed in (2, 3, 1):
            page.click(f'[data-speed="{speed}"]')
            page.click("#replay")
            self.assertAlmostEqual(page.evaluate(f"parseFloat({timings}.animationDuration)") * speed,
                                   duration, places=4)
            self.assertAlmostEqual(page.evaluate(f"parseFloat({timings}.animationDelay)") * speed,
                                   .18, places=4)
        page.reload()
        page.click("#list button")
        page.wait_for_selector('#stage svg[data-review="true"]')
        page.click('[data-mode="cut"]')
        page.click("#clear")
        page.click('[data-mode="animate"]')
        self.assertEqual(page.locator("#stage .outline").count(), 2)

    def test_move_and_flagged_preview(self):
        self.lasso(move=True)
        self.apply()
        old = self.applied.read_bytes()
        self.assertEqual(len(ET.fromstring(old).findall(".//{*}polyline")), 2)
        self.page.click("#flag")
        self.page.wait_for_function('state.current.review.flagged')
        self.page.click('[data-mode="cut"]')
        self.page.click("#clear")
        self.apply()
        self.assertTrue(json.loads(self.review.read_text())["flagged"])
        self.assertEqual(old, self.applied.read_bytes())
        self.assertIn("preview", self.page.inner_text("#hint").lower())

    def test_legacy_duplicate_trace_and_crossing(self):
        points = [[250, 360], [950, 360], [950, 550], [250, 550]]
        page = self.page
        original = page.evaluate("state.cut.original")
        self.review.parent.mkdir(parents=True, exist_ok=True)
        self.review.write_text(json.dumps({
            "cut": {"original": original, "strokes": [
                *[dict(s, clips=[points]) for s in original],
                {"id": "s1-p1", "d": "M250 360H950V550H250Z", "pen": [[250, 450], [950, 450]],
                 "parts": [{"kind": "region", "points": points}]}
            ]},
            "order": {"traces": [
                {"stroke": "s1", "points": [[800, 450], [400, 450]]},
                {"stroke": "s2", "points": [[530, 120], [530, 880]]},
                {"stroke": "s1", "points": [[190, 110], [190, 810]]},
            ]},
        }))
        page.reload()
        page.click("#list button")
        page.wait_for_selector("#stage svg")
        self.assertEqual(page.evaluate("tracePlan().sequence"), ["s1-p1", "s2", "s1"])
        self.apply()
        root = ET.parse(self.applied)
        paths = root.findall(".//{*}path[@class='outline']")
        self.assertEqual(paths[1].get("d"), CROSS)
        self.assertIn("Q", paths[0].get("d"))
        pen = root.find(".//{*}polyline").get("points").split()
        self.assertGreater(float(pen[0].split(",")[0]), float(pen[-1].split(",")[0]))


if __name__ == "__main__":
    unittest.main()
