"""Configurable inputs shared by the dictionary exporter and verifier."""

import shutil
import subprocess
import tarfile
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen
from zipfile import ZipFile


RAW = "https://raw.githubusercontent.com/"
ANIM = RAW + "parsimonhi/animCJK/5bcfadee2ecdea8f87bea22fef6985017b116191/"
HANZI = RAW + "skishore/makemeahanzi/bddc96d41bef78427ed0e034e9f7e31d71fd1b92/"
ORDER = RAW + "takushun-wu/han-ideographs-stroke-order/main/"
RELEASE = ("https://github.com/aaronhktan/jyut-dict/releases/download/v4.25.0623-release/"
           "Jyut-Dictionary_4.25.0623_Windows_64bit_portable.zip")
FILES = {
    "csv": ("charcount.csv", "https://words.hk/faiman/analysis/charcount.csv"),
    "font": ("ar-pl-ukai-cn.svg", RAW + "SilentByte/fonts-arphic-ukai/13f9e1e12f3a46337deeff740b19745f7d572a7b/svg/ar-pl-ukai-cn.svg"),
    "ids": ("cjkvi/ids.txt", RAW + "cjkvi/cjkvi-ids/master/ids.txt"),
    "babelstone_ids": ("IDS.TXT", "https://www.babelstone.co.uk/CJK/IDS.TXT"),
    "unihan": ("Unihan.zip", "https://www.unicode.org/Public/17.0.0/ucd/Unihan.zip"),
    "order": ("order.tsv", ORDER + "order.tsv"),
    "hanzi": ("makemeahanzi/graphics.txt", HANZI + "graphics.txt"),
    "hans": ("animCJK/graphicsZhHans.txt", ANIM + "graphicsZhHans.txt"),
    "hant": ("animCJK/graphicsZhHant.txt", ANIM + "graphicsZhHant.txt"),
    "ja": ("animCJK/graphicsJa.txt", ANIM + "graphicsJa.txt"),
    "ko": ("animCJK/graphicsKo.txt", ANIM + "graphicsKo.txt"),
    "arphic_license": ("ARPHICPL.TXT", HANZI + "APL/english/ARPHICPL.TXT"),
    "anim_license": ("AnimCJK-COPYING.txt", ANIM + "licenses/COPYING.txt"),
    "unicode_license": ("Unicode-LICENSE.txt", RAW + "unicode-org/unihan-database/7882d33e4e8d49fa53dfef70f5778c54edcd3a9f/LICENSE"),
    "order_license": ("order-LICENSE.txt", ORDER + "LICENSE"),
}
GLYPHWIKI = {"dump": "dump_newest_only.txt", "versions": "dump_all_versions.txt",
             "glyphwiki_license": "LICENSE.txt"}
DEFAULTS = {key: name for key, (name, _) in FILES.items()}
DEFAULTS.update({key: "kage/" + name for key, name in GLYPHWIKI.items()})
DEFAULTS.update(db="dict.db", engine="kage/node_modules/@kurgm/kage-engine")


def add_inputs(parser):
    parser.add_argument("--data", "--cache", type=Path, default=Path("data"),
                        help="Directory for downloaded inputs (default: data)")
    parser.add_argument("--offline", action="store_true", help="Require all inputs locally")
    group = parser.add_argument_group("existing input paths (override individual downloads)")
    for key, name in DEFAULTS.items():
        group.add_argument("--" + key.replace("_", "-"), type=Path, metavar="PATH",
                           help=f"default: DATA/{name}")


def store(stream, path, expected=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = NamedTemporaryFile(dir=path.parent, delete=False)
    partial = Path(tmp.name)
    try:
        with tmp:
            shutil.copyfileobj(stream, tmp, 1024 * 1024)
        size = partial.stat().st_size
        if not size or (expected is not None and size != expected):
            raise OSError(f"Incomplete input: {path}")
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)


def download(url, path):
    if not path.is_file():
        print(f"Downloading {url} to {path}", flush=True)
        request = Request(url, headers={
            "User-Agent": "Jyut-Dictionary/1.0 (https://github.com/aaronhktan/jyut-dict)"})
        with urlopen(request, timeout=120) as response:
            store(response, path, response.length)
    return path


def prepare(args, keys=None):
    """Download only missing defaults. Never write to an explicit override."""
    missing = set()
    for key in keys or DEFAULTS:
        override = getattr(args, key)
        path = override or args.data / DEFAULTS[key]
        setattr(args, key, path)
        if path.is_file() or (key == "engine" and (path/"package.json").is_file()):
            continue
        if override or args.offline:
            raise FileNotFoundError(f"Missing --{key.replace('_', '-')}: {path}")
        missing.add(key)

    for key, (_, url) in FILES.items():
        if key in missing:
            download(url, getattr(args, key))
    if "db" in missing:
        with ZipFile(download(RELEASE, args.data/"jyut-portable.zip")) as archive:
            name, = [n for n in archive.namelist() if Path(n).name == "dict.db"]
            with archive.open(name) as stream:
                store(stream, args.db)
    kage = args.data/"kage"
    if missing.intersection(GLYPHWIKI):
        dump = download("https://glyphwiki.org/dump.tar.gz", kage/"dump.tar.gz")
        with tarfile.open(dump, "r|gz") as archive:
            for member in archive:
                for key, name in GLYPHWIKI.items():
                    if key in missing and member.name in (name, "./"+name) and member.isfile():
                        with archive.extractfile(member) as stream:
                            store(stream, getattr(args, key))
                        missing.remove(key)
        if missing.intersection(GLYPHWIKI):
            raise ValueError(f"Missing GlyphWiki inputs: {missing.intersection(GLYPHWIKI)}")
    if "engine" in missing:
        kage.mkdir(parents=True, exist_ok=True)
        subprocess.run(["npm", "install", "--prefix", kage, "--ignore-scripts",
                        "--no-audit", "--no-fund", "@kurgm/kage-engine@0.7.0"], check=True)
