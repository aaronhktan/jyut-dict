"""Export all distinct Han characters in the dictionary, with provenance logs."""

import argparse
import csv
import multiprocessing
import os
import shutil
import sqlite3
import subprocess
import unicodedata
from contextlib import closing
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from defusedxml.ElementTree import iterparse
import cv2

from animate import (animation, frequencies, kage_shapes, reference_data,
                     render_groups, render_skeleton, stroke_data)
from dictionary_data import add_inputs, download, prepare
from mincho import match_reference
from strokes import (NOTO, TYPEFACES, contour_strokes, font_chars, font_records,
                     font_strokes)

# Character workers provide all parallelism; single-threaded OpenCV per process
# avoids oversubscription and fork deadlocks from OpenCV's worker pool.
cv2.setNumThreads(1)


def inventory(db):
    # Numeric ranges include Extension J even on Python builds using older UCDs.
    ranges = [(0x2E80, 0x2FDF), (0x31C0, 0x31EF), (0x3400, 0x4DBF),
              (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x20000, 0x2A6DF),
              (0x2A700, 0x2EE5F), (0x2F800, 0x2FA1F), (0x30000, 0x3347F)]
    origin = {}
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        # The portable release predates the examples table rename.
        modern = conn.execute("SELECT 1 FROM sqlite_master WHERE name='examples'").fetchone()
        examples = "examples" if modern else "chinese_sentences"
        translations = (("example_translations", "translation") if modern
                        else ("nonchinese_sentences", "sentence"))
        fields = [("entries", "traditional,simplified"), (examples, "traditional,simplified"),
                  ("definitions", "definition"), translations]
        for table, columns in fields:
            found = set()
            for row in conn.execute(f"SELECT {columns} FROM {table}"):
                for text in row:
                    found.update(text or "")
            for c in found:
                if c == "〇" or any(lo <= ord(c) <= hi for lo, hi in ranges):
                    origin.setdefault(c, table)
    return origin


_EXPORT_WORKER_CONTEXT = None


def component_guides(lookup):
    """Prefer Kangxi-radical component guide templates over reference cuts.

    The template only guides ownership and order: every final outline still
    comes from the UKai glyph. It replaces a reference only when that
    reference is missing or inferred, so an accurate whole-character cut is
    kept. Unihan's stroke count can differ from the glyph by one, so it is
    not used; against an inferred reference a one-stroke difference is also
    allowed, because glyph variants legitimately differ (UKai splits 艹 into
    two components). Any larger mismatch or failure keeps the reference cut.
    """
    from components import radical_template

    def wrapped(c, count, frequent):
        reference = lookup(c, count, frequent)
        if reference is not None and reference[1] not in ("components",
                                                          "GlyphWiki (inferred)"):
            return reference
        try:
            template, source = radical_template(c)
        except (KeyError, ValueError, IndexError, StopIteration, RecursionError):
            return reference
        if not template or (reference is not None
                            and abs(len(template) - len(reference[0])) > 1):
            return reference
        return template, source, reference[2] if reference else None

    return wrapped


def _init_export_worker(context):
    global _EXPORT_WORKER_CONTEXT
    _EXPORT_WORKER_CONTEXT = context


def _export_character(task, context=None):
    """Cut, animate and write one character SVG, returning its manifest row."""
    (c, record, strokes, source, reference, order_source,
     origin, unihan_count, frequency, in_font) = task
    if context is None:
        context = _EXPORT_WORKER_CONTEXT
    out = Path(context["output"])
    noto = context["noto"]
    mincho = context["mincho"]
    typeface = context["typeface"]
    endcaps = context["endcaps"]
    name = f"{c}-{frequency}.svg"
    code = f"U+{ord(c):04X}"
    if unicodedata.normalize("NFD", c) != c:
        name = f"compatibility/{code}/{name}"
    path = out/name
    path.parent.mkdir(parents=True, exist_ok=True)
    if not mincho:
        order_source = source
        contours = (None if noto or source == "GlyphWiki (inferred)"
                    else contour_strokes(record, strokes, char=c, endcaps=endcaps))
        if contours is not None:
            strokes, method = contours, "perimeter"
        else:
            strokes, method = font_strokes(record, strokes, use_contours=noto, char=c)
        if method == "reviewed":
            order_source, reference = "ukai.py", c
        source = "Noto Sans TC Regular" if noto else "AR PL UKai CN"
        svg = animation(c, strokes, order_source, y_down=True, viewbox=record[2],
                        typeface=typeface, exact_brush=typeface == "ukai")
        svg.set("data-source", source)
        svg.set("data-method", method)
        svg.set("data-order-source", order_source)
    else:
        svg = animation(c, strokes, source)
    ET.ElementTree(svg).write(path, encoding="utf-8")
    row = (c, code, name, origin, len(strokes), unihan_count, source, reference,
           in_font, order_source != "ukai.py", order_source)
    return c, row


def _pool_context():
    if "fork" in multiprocessing.get_all_start_methods():
        return multiprocessing.get_context("fork")
    return multiprocessing.get_context()


def _positive_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def export(args):
    chars = inventory(args.db)
    noto = args.typeface == "noto-sans-tc"
    mincho = args.typeface == "mincho"
    if not mincho:
        records = {c: rec for c, rec in font_records(iterparse(args.font, events=("start", "end")))
                   if c in chars}
        font = records.keys()
    else:
        font = font_chars(args.font)
    freq = frequencies(args.csv)
    counts, orders = stroke_data(args.unihan, args.order)
    if not mincho:
        missing = [c for c in chars if c not in font]
        if missing:
            print(f"{args.typeface} font missing {len(missing)} characters, skipping them", flush=True)
            # Log first few missing characters for reference
            sample = ", ".join(missing[:20])
            print(f"  Examples: {sample}{'...' if len(missing) > 20 else ''}", flush=True)
        chars = {c: origin for c, origin in chars.items() if c in font}
    _, lookup = reference_data(args, chars)
    if getattr(args, "component_guides", False):
        lookup = component_guides(lookup)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    rows = {}
    fallback = []
    row_order = []
    processes = max(1, int(getattr(args, "processes", 1)))
    workers = min(processes, max(1, len(chars)))
    context = {
        "output": str(out),
        "noto": noto,
        "mincho": mincho,
        "typeface": args.typeface,
        "endcaps": getattr(args, "endcaps", False),
    }
    pool = None
    pending = []

    def ensure_pool():
        nonlocal pool
        if pool is None and workers > 1:
            pool = _pool_context().Pool(
                processes=workers, initializer=_init_export_worker, initargs=(context,))
        return pool

    def drain(limit=None):
        while pending and (limit is None or len(pending) > limit):
            process, c = pending.pop(0)
            result_c, row = process.get()
            rows[result_c] = row

    def submit(task):
        c = task[0]
        row_order.append(c)
        if workers > 1:
            pending.append((ensure_pool().apply_async(_export_character, (task,)), c))
            if len(pending) >= workers * 2:
                drain(workers * 2 - 1)
        else:
            result_c, row = _export_character(task, context)
            rows[result_c] = row

    completed = False
    try:
        for c in sorted(chars):
            reference = None if mincho else lookup(c, counts.get(c), c in freq)
            if reference:
                strokes, source, reference_id = reference
                submit((c, None if mincho else records[c], strokes, source, reference_id,
                        "", chars[c], counts.get(c, ""), freq.get(c, 0), c in font))
            else:
                fallback.append(c)
        drain()
        print(f"{len(rows)} ready, {len(fallback)} need skeletons", flush=True)
        if fallback and workers > 1:
            ensure_pool()
        for c, variants in kage_shapes(args, fallback):
            reference = lookup(c, counts.get(c), c in freq) if mincho else None
            match = match_reference(variants, reference[0]) if reference else None
            if match:
                key, groups = match
                task = (c, records[c] if not mincho else None,
                        render_groups(groups), "GlyphWiki Mincho (inferred)", key,
                        reference[1], chars[c], counts.get(c, ""), freq.get(c, 0), c in font)
            else:
                strokes, key = render_skeleton(variants, counts.get(c), orders.get(c, ""))
                task = (c, records[c] if not mincho else None, strokes,
                        "GlyphWiki Mincho (inferred)" if mincho else "GlyphWiki (inferred)",
                        key, "skeleton", chars[c], counts.get(c, ""), freq.get(c, 0), c in font)
            submit(task)
        drain()
        rows = {c: rows[c] for c in row_order}
        completed = True
    finally:
        if pool is not None:
            if completed:
                pool.close()
            else:
                pool.terminate()
            pool.join()
    if rows.keys() != chars.keys():
        raise RuntimeError(f"Missing results: {chars.keys()-rows.keys()}")
    header = ("character", "unicode", "filename", "first_table", "strokes", "unihan_strokes",
              "source", "reference", "in_noto_sans_tc" if noto else "in_ukai", "inferred",
              "order_source")
    files = []
    if not mincho:
        files.append(f"missing-{args.typeface}.csv")
        with (out/files[-1]).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("character", "unicode"))
            writer.writerows((c, f"U+{ord(c):04X}") for c in sorted(missing))
    reports = [("manifest", chars.keys()), ("inferred", {c for c, r in rows.items() if r[9]}),
               ("count-review", {c for c,r in rows.items() if r[5] and r[4] != r[5]})]
    if mincho:
        reports.append(("missing-ukai", chars.keys()-font))
    for name, subset in reports:
        files.append(name+".csv")
        with (out/files[-1]).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows[c] for c in sorted(subset))
        print(name, len(subset))
    for src, name in [(args.arphic_license, "ARPHICPL.TXT"),
                      (args.anim_license, "AnimCJK-COPYING.txt"),
                      (args.glyphwiki_license, "GlyphWiki-LICENSE.txt"),
                      (args.unicode_license, "Unicode-LICENSE.txt"),
                      (args.order_license, "order-LICENSE.txt")]:
        shutil.copy(src, out/name)
        files.append(name)
    if noto:
        files.append("NotoSansTC-OFL.txt")
        shutil.copy(args.data/files[-1], out/files[-1])
    with ZipFile(out.with_name(out.name + ".zip"), "w", ZIP_DEFLATED) as archive:
        for name in files + [r[2] for r in rows.values()]:
            archive.write(out/name, f"{out.name}/{name}")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    add_inputs(parser)
    parser.add_argument("--download-only", action="store_true", help="Prepare inputs and exit")
    parser.add_argument("--typeface", choices=TYPEFACES, default="ukai")
    parser.add_argument("--endcaps", action="store_true",
                        help="Use rounded terminal caps in contour-first UKai cuts")
    parser.add_argument("--component-guides", action="store_true",
                        help="Cut with Kangxi-radical component templates where "
                             "they have the character's stroke count")
    parser.add_argument("-o", "--output", type=Path,
                        help="Export directory (default: output/dictionary-TYPEFACE)")
    parser.add_argument("-j", "--processes", type=_positive_int,
                        default=os.cpu_count() or 1,
                        help="Number of parallel worker processes (default: available CPUs)")
    return parser


if __name__ == "__main__":
    parser = build_parser()
    args = parser.parse_args()
    if args.output is None:
        args.output = Path(f"output/dictionary-{args.typeface}")
    try:
        if args.typeface == "noto-sans-tc":
            args.font = args.font or args.data/NOTO.name
            license_path = args.data/"NotoSansTC-OFL.txt"
            if args.offline and not license_path.exists():
                raise FileNotFoundError(license_path)
            download("https://raw.githubusercontent.com/google/fonts/main/ofl/notosanstc/OFL.txt",
                     license_path)
        prepare(args)
    except (OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    if not args.download_only:
        export(args)
