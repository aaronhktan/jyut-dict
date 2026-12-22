"""Resolve explicit files or populate a private, checksummed data cache."""
import hashlib
from pathlib import Path
import urllib.request
from tempfile import NamedTemporaryFile
import noto
import ukai

HERE = Path(__file__).resolve().parent
FACES = {face.slug: face for face in (ukai, noto)}
DEFAULT = ukai.slug


def output(slug):
    return HERE/"output"/slug


def select(args):
    from defusedxml.ElementTree import iterparse

    inferred = next((f.slug for f in FACES.values() if args.font and args.font.name == f.filename), None)
    if args.font and args.font.is_file():
        with args.font.open("rb") as stream:
            identifier = next((node.get("id") for _, node in iterparse(stream, events=("start",))
                               if node.tag.split("}")[-1] == "font"), None)
        inferred = next((f.slug for f in FACES.values() if identifier == f.font_id), inferred)
    if inferred and args.typeface and inferred != args.typeface:
        raise SystemExit("--typeface conflicts with the supplied SVG font")
    face = FACES[args.typeface or inferred or DEFAULT]
    path = args.font or (args.data or HERE/"data")/face.filename
    if not path.is_file():
        if args.fetch and not args.font and face.download:
            path = fetch(*face.download)
        else:
            raise SystemExit(f"Missing {path}. Supply --font PATH or --data DIR.")
    return face, path


RAW = "https://raw.githubusercontent.com/"
ANIM = RAW+"parsimonhi/animCJK/5bcfadee2ecdea8f87bea22fef6985017b116191/"
HANZI = RAW+"skishore/makemeahanzi/bddc96d41bef78427ed0e034e9f7e31d71fd1b92/"
FILES = {
    "hanzi": ("makemeahanzi/graphics.txt", HANZI+"graphics.txt",
              "a28c478b5178e98f67f510b2d52fde08a69dc664654ef43498253b9b764d46ee"),
    "hans": ("animCJK/graphicsZhHans.txt", ANIM+"graphicsZhHans.txt",
             "bb8fb4e896b3148fd90d459febb8e86b0973925667e96de0d914b47989853656"),
    "hant": ("animCJK/graphicsZhHant.txt", ANIM+"graphicsZhHant.txt",
             "0ef2ff93d3b9724b6bb12d2d8c805bf075e911bd0c11e69b774339808e02c7c8"),
    "ja": ("animCJK/graphicsJa.txt", ANIM+"graphicsJa.txt",
           "60d53220b3b09935c912a8cf1b7d3ba256af0803b7b0abb3b1bb1ba5f1c3e795"),
    "ids": ("cjkvi/ids.txt", RAW+"cjkvi/cjkvi-ids/86b4d16159f0079437870408f0ca186e529015db/ids.txt",
            "bfc70a8c09f9f5616ebf0543bd6681e67314e9f7ae2307e5ae8c6f15bdc5c6a6"),
    "equivalents": ("EquivalentUnifiedIdeograph.txt",
                    "https://www.unicode.org/Public/17.0.0/ucd/EquivalentUnifiedIdeograph.txt",
                    "38619c05a17e771554000fe604afee92e10eb49e0616ecf0c87af3c1eb0f4320"),
}
NOTICES = (
    ("Unicode-LICENSE.txt", RAW+"unicode-org/unihan-database/"
     "7882d33e4e8d49fa53dfef70f5778c54edcd3a9f/LICENSE",
     "cbdf187491780d89a65ce1e61fd73017afda3b4b13552d8a09c415d29041a343"),
    ("ARPHICPL.TXT", HANZI+"APL/english/ARPHICPL.TXT",
     "3a5e90c0957524a89e48203febcd4492ca4393678abaa7e5b4d70f3ff32b386d"),
    ("AnimCJK-COPYING.txt", ANIM+"licenses/COPYING.txt",
     "19baa5148c9709776a95d78bf451a909086d7eb424b548c044c70fc1bf8330f2"),
)


def arguments(parser):
    parser.add_argument("--data", type=Path, help="read inputs from this directory")
    parser.add_argument("--fetch", action="store_true", help="download missing inputs to ml/data")
    for key, (name, _, _) in FILES.items():
        parser.add_argument("--"+key, type=Path, help=f"override {name}")
    parser.add_argument("--typeface", choices=FACES, help="infer from --font or default to "+DEFAULT)
    parser.add_argument("--font", type=Path, help="override the selected SVG font")
    parser.add_argument("--baseline", type=Path, help="optional existing SVG directory for this font")
    parser.add_argument("--mincho", type=Path, help="optional Mincho SVG directory")
    parser.add_argument("--reviewed", type=Path,
                        help="extra graphics.txt-style examples from review/apply.py")


def resolve(args, key):
    name, url, expected = FILES[key]
    path = getattr(args, key) or (args.data or HERE/"data")/name
    if path.is_file():
        return path
    if not args.fetch or getattr(args, key):
        raise SystemExit(f"Missing {path}. Supply --{key} PATH, --data DIR or --fetch.")
    return fetch(name, url, expected)


def fetch(name, url, expected):
    path = HERE/"data"/name
    if not path.exists():
        print(f"Downloading {name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"Unexpected checksum for {url}; please verify the input.")
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(path)
    return path
