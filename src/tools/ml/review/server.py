"""Local review server for one exported font variant.

Uses only the Python standard library. The browser interface is plain HTML,
CSS and JavaScript in this directory. Reviews are written as JSON under
ml/reviewed/TYPEFACE/VARIANT/.

    python3 review/server.py --typeface noto-sans-tc
    python3 review/server.py --typeface ukai --variant all-gnn --port 8001
"""
import argparse
import json
import re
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


def summary(row, reviewed, flagged=False):
    keys = ("character", "unicode", "strokes", "continuity", "glyph_iou",
            "reference_iou", "mincho_iou", "mincho_shape_iou", "method", "order_source",
            "flags")
    return {k: row.get(k, "") for k in keys} | {"reviewed": reviewed, "flagged": flagged}


def character(code):
    row = State.rows.get(code)
    if row is None:
        raise KeyError(code)
    root = ET.parse(State.folder()/row["filename"]).getroot()
    paths = [p.get("d") for p in root.findall(".//{*}path[@class='outline']")]
    pens = [[list(map(float, point.split(","))) for point in line.get("points").split()]
            for line in root.findall(".//{*}polyline")]
    review_path = State.reviewed()/(code+".json")
    review = json.loads(review_path.read_text(encoding="utf8")) if review_path.is_file() else None
    return {"character": row["character"], "unicode": code, "viewBox": root.get("viewBox"),
            "scores": row, "order_source": root.get("data-order-source", ""),
            "method": root.get("data-method", ""),
            "strokes": [{"id": f"s{i+1}", "d": d, "pen": pen}
                        for i, (d, pen) in enumerate(zip(paths, pens))],
            "review": review}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def log_message(self, format, *args):
        if "/api/" in (args[0] if args else ""):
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

    def do_GET(self):
        parts = self.route()
        if parts is None:
            return super().do_GET()
        if parts == ["characters"]:
            flagged = {}
            if State.reviewed().is_dir():
                for path in State.reviewed().glob("*.json"):
                    try:
                        flagged[path.stem] = bool(json.loads(path.read_text(encoding="utf8")).get("flagged"))
                    except (OSError, json.JSONDecodeError):
                        flagged[path.stem] = False
            rows = sorted(State.rows.values(), key=lambda r: r["character"])
            return self.send_json({"typeface": State.typeface, "variant": State.variant,
                                   "characters": [summary(r, r["unicode"] in flagged,
                                                          flagged.get(r["unicode"], False))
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
        if not (len(parts or []) == 2 and parts[0] == "review" and CODE.fullmatch(parts[1])):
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
                        help="export folder: all, all-gnn, all-order, ...")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    State.typeface, State.variant = args.typeface, args.variant
    State.load()
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Reviewing {args.typeface} / {args.variant}: {url}")
    print("Press Ctrl+C to stop.")
    if args.open:
        webbrowser.open(url)
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
