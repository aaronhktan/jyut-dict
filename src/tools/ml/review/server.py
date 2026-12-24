"""Local review server for one exported font variant.

Uses only the Python standard library. The browser interface is plain HTML,
CSS and JavaScript in this directory. Reviews are written as JSON under
ml/reviewed/TYPEFACE/VARIANT/.

    python3 review/server.py --typeface noto-sans-tc
    python3 review/server.py --typeface ukai --port 8001
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse
from xml.etree import ElementTree as ET
import webbrowser

HERE = Path(__file__).resolve().parent
ML = HERE.parent
CODE = re.compile(r"U\+[0-9A-F]{4,6}")


class State:
    typeface = "ukai"
    variant = "all"
    data = ML/"data"
    rows = {}

    @classmethod
    def folder(cls):
        return ML/"output"/cls.typeface/cls.variant

    @classmethod
    def reviewed(cls):
        return ML/"reviewed"/cls.typeface/cls.variant

    @classmethod
    def load(cls):
        path = cls.folder()/"scores.csv"
        if not path.is_file():
            raise SystemExit(f"Missing {path}; export this variant first.")
        import csv
        with path.open(encoding="utf8") as stream:
            cls.rows = {r["unicode"]: r for r in csv.DictReader(stream)}


def summary(row, reviewed, flagged=False, corrected=False, needs_improvement=False):
    keys = ("character", "unicode", "strokes", "continuity", "glyph_iou",
            "reference_iou", "mincho_iou", "mincho_shape_iou", "method", "order_source",
            "flags")
    return {k: row.get(k, "") for k in keys} | {"reviewed": reviewed, "flagged": flagged,
                                               "corrected": corrected,
                                               "needs_improvement": corrected and needs_improvement}


def character(code):
    row = State.rows.get(code)
    if row is None:
        raise KeyError(code)
    root = ET.parse(State.folder()/row["filename"]).getroot()
    paths = [p.get("d") for p in root.findall(".//{*}path[@class='outline']")]
    pens = [[list(map(float, point.split(","))) for point in line.get("points").split()]
            for line in root.findall(".//{*}polyline")]
    review_path = State.reviewed()/(code+".json")
    raw = review_path.read_bytes() if review_path.is_file() else None
    review = json.loads(raw) if raw else None
    applied = None
    if review and not review.get("flagged"):
        path = ML/"reviewed/applied"/State.typeface/State.variant/(code+".svg")
        if path.is_file():
            svg = path.read_text(encoding="utf8")
            if ET.fromstring(svg).get("data-review-sha256") == hashlib.sha256(raw).hexdigest():
                applied = {"svg": svg, "path": str(path.relative_to(ML))}
    return {"character": row["character"], "unicode": code, "viewBox": root.get("viewBox"),
            "scores": row, "order_source": root.get("data-order-source", ""),
            "method": root.get("data-method", ""),
            "strokes": [{"id": f"s{i+1}", "d": d, "pen": pen}
                        for i, (d, pen) in enumerate(zip(paths, pens))],
            "review": review, "applied": applied}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def end_headers(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/") and (path == "/" or path.endswith((".html", ".js", ".css"))):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format, *args):
        first = args[0] if args else ""
        if isinstance(first, str) and "/api/" in first:
            super().log_message(format, *args)

    def send_json(self, value, status=200):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def route(self):
        path = unquote(urlparse(self.path).path)
        if not path.startswith("/api/"):
            return None
        return path.removeprefix("/api/").strip("/").split("/")

    def do_HEAD(self):
        if self.route() is not None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        super().do_HEAD()

    def do_GET(self):
        parts = self.route()
        if parts is None:
            return super().do_GET()
        if parts == ["characters"]:
            status = {}
            if State.reviewed().is_dir():
                for path in State.reviewed().glob("*.json"):
                    try:
                        saved = json.loads(path.read_text(encoding="utf8"))
                        status[path.stem] = (bool(saved.get("flagged")),
                                             bool(saved.get("corrected")),
                                             bool(saved.get("needs_improvement")))
                    except (OSError, json.JSONDecodeError):
                        status[path.stem] = (False, False)
            rows = sorted(State.rows.values(), key=lambda r: r["character"])
            return self.send_json({"typeface": State.typeface, "variant": State.variant,
                                   "characters": [summary(r, r["unicode"] in status,
                                                          *status.get(r["unicode"], (False, False)))
                                                  for r in rows]})
        if len(parts) == 2 and parts[0] == "character" and CODE.fullmatch(parts[1]):
            try:
                return self.send_json(character(parts[1]))
            except KeyError:
                return self.send_json({"error": "Unknown character"}, 404)
        if parts == ["reviewed"]:
            folder = State.reviewed()
            return self.send_json(sorted(p.stem for p in folder.glob("*.json")) if folder.is_dir() else [])
        return self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        parts = self.route()
        if len(parts or []) == 2 and parts[0] == "apply" and CODE.fullmatch(parts[1]):
            return self.apply(parts[1])
        if not (len(parts or []) == 2 and parts[0] in ("review", "infer") and CODE.fullmatch(parts[1])):
            return self.send_json({"error": "Not found"}, 404)
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > 5_000_000:
            return self.send_json({"error": "Invalid body"}, 400)
        try:
            payload = json.loads(self.rfile.read(length))
        except json.JSONDecodeError:
            return self.send_json({"error": "Invalid JSON"}, 400)
        if not isinstance(payload, dict):
            return self.send_json({"error": "Expected an object"}, 400)
        row = State.rows.get(parts[1])
        if row is None:
            return self.send_json({"error": "Unknown character"}, 404)
        if parts[0] == "infer":
            return self.infer(parts[1], payload.get("pens"))
        payload.update(character=row["character"], unicode=parts[1],
                       typeface=State.typeface, variant=State.variant,
                       saved=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        folder = State.reviewed()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder/(parts[1]+".json")
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=1)+"\n", encoding="utf8")
        temporary.replace(path)
        return self.send_json({"saved": str(path.relative_to(ML)), "review": payload})

    def infer(self, code, pens):
        if not isinstance(pens, list) or not 1 <= len(pens) <= 100:
            return self.send_json({"error": "Draw one line per stroke first."}, 400)
        folder = ML/"fix-diagrams"
        python = ML/".venv/bin/python"
        if not python.is_file() or not (folder/"traces.model").is_file():
            return self.send_json({"error": "Set up ml/.venv and run fix-diagrams/train.py first."}, 503)
        request = dict(paths=[s["d"] for s in character(code)["strokes"]],
                       typeface=State.typeface, pens=pens)
        env = dict(os.environ)
        if sys.platform == "darwin":
            env["DYLD_LIBRARY_PATH"] = str(ML/".venv/lib")
        try:
            result = subprocess.run([str(python), "-B", str(folder/"predict.py")],
                                    input=json.dumps(request), capture_output=True,
                                    text=True, env=env, timeout=45)
        except subprocess.TimeoutExpired:
            return self.send_json({"error": "Stroke inference timed out."}, 504)
        if result.returncode:
            return self.send_json({"error": result.stderr.strip() or "Inference failed."}, 422)
        return self.send_json(json.loads(result.stdout))

    def apply(self, code):
        if code not in State.rows:
            return self.send_json({"error": "Unknown character"}, 404)
        review = State.reviewed()/(code+".json")
        if not review.is_file():
            return self.send_json({"error": f"No saved review for {code}; save it first."}, 400)
        raw = review.read_bytes()
        flagged = bool(json.loads(raw).get("flagged"))
        python = ML/".venv/bin/python"
        if not python.is_file():
            return self.send_json({"error": "Missing ml/.venv; run setup_env.py"}, 500)
        command = [str(python), "-B", str(ML/"review/apply.py"),
                   "--typeface", State.typeface, "--variant", State.variant,
                   "--data", str(State.data), "--character", code, "--svg-only"]
        environment = dict(os.environ)
        if sys.platform == "darwin":
            environment["DYLD_LIBRARY_PATH"] = str(ML/".venv/lib")
        # Never return a previous run's file on a skip/failure, or replace
        # the batch training set with a single example from the editor.
        output = ML/"reviewed/applied"/State.typeface/State.variant
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output) as folder:
            if flagged:
                command.append("--include-flagged")
            result = subprocess.run([*command, "--output", folder],
                                    capture_output=True, text=True, env=environment)
            path = Path(folder)/(code+".svg")
            if result.returncode or not path.is_file():
                return self.send_json({"error": (result.stderr or result.stdout).strip()
                                       or "Apply produced no SVG"}, 422)
            svg = path.read_text(encoding="utf8")
            if not review.is_file() or review.read_bytes() != raw or (
                    ET.fromstring(svg).get("data-review-sha256") != hashlib.sha256(raw).hexdigest()):
                return self.send_json({"error": "Review changed during Apply. Please apply again."}, 409)
            if not flagged:
                path = path.replace(output/path.name)
            return self.send_json({"svg": svg, "path": None if flagged else str(path.relative_to(ML))})

    def do_DELETE(self):
        parts = self.route()
        if not (len(parts or []) == 2 and parts[0] == "review" and CODE.fullmatch(parts[1])):
            return self.send_json({"error": "Not found"}, 404)
        path = State.reviewed()/(parts[1]+".json")
        if path.is_file():
            path.unlink()
        return self.send_json({"deleted": parts[1]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--typeface", choices=("ukai", "noto-sans-tc"), default="ukai")
    parser.add_argument("--variant", default="all",
                        help="export folder under output/TYPEFACE (default: all)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--data", type=Path, default=ML/"data",
                        help="folder holding the SVG font (default: ml/data)")
    args = parser.parse_args()
    State.typeface, State.variant, State.data = args.typeface, args.variant, args.data
    State.load()
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Reviewing {args.typeface} / {args.variant}: {url}")
    print("Press Ctrl+C to stop.")
    if args.open:
        webbrowser.open(url)
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
