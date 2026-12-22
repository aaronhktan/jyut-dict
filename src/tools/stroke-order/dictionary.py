"""Export all distinct Han characters in the dictionary as animated Mincho SVGs."""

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

from animate import (animation, frequencies, kage_shapes, reference_data,
                     render_groups, render_skeleton, stroke_data)
from dictionary_data import add_inputs, prepare
from mincho import match_reference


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


def _init_export_worker(context):
    global _EXPORT_WORKER_CONTEXT
    _EXPORT_WORKER_CONTEXT = context


def _export_character(task, context=None):
    """Animate and write one character SVG, returning its manifest row."""
    (c, strokes, source, reference, order_source,
     origin, unihan_count, frequency) = task
    if context is None:
        context = _EXPORT_WORKER_CONTEXT
    out = Path(context["output"])
    name = f"{c}-{frequency}.svg"
    code = f"U+{ord(c):04X}"
    if unicodedata.normalize("NFD", c) != c:
        name = f"compatibility/{code}/{name}"
    path = out/name
    path.parent.mkdir(parents=True, exist_ok=True)
    svg = animation(c, strokes, source)
    ET.ElementTree(svg).write(path, encoding="utf-8")
    row = (c, code, name, origin, len(strokes), unihan_count, source, reference,
           order_source == "skeleton", order_source)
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
    freq = frequencies(args.csv)
    counts, orders = stroke_data(args.unihan, args.order)
    _, lookup = reference_data(args, chars)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    rows = {}
    fallback = []
    row_order = []
    processes = max(1, int(getattr(args, "processes", 1)))
    workers = min(processes, max(1, len(chars)))
    context = {"output": str(out)}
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
        fallback = sorted(chars)
        print(f"0 ready, {len(fallback)} need skeletons", flush=True)
        if fallback and workers > 1:
            ensure_pool()
        for c, variants in kage_shapes(args, fallback):
            reference = lookup(c, counts.get(c), c in freq)
            match = match_reference(variants, reference[0]) if reference else None
            if match:
                key, groups = match
                task = (c, render_groups(groups), "GlyphWiki Mincho (inferred)", key,
                        reference[1], chars[c], counts.get(c, ""), freq.get(c, 0))
            else:
                strokes, key = render_skeleton(variants, counts.get(c), orders.get(c, ""))
                task = (c, strokes, "GlyphWiki Mincho (inferred)", key, "skeleton",
                        chars[c], counts.get(c, ""), freq.get(c, 0))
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
    header = ("character", "unicode", "filename", "first_table", "strokes",
              "unihan_strokes", "source", "reference", "inferred", "order_source")
    files = []
    reports = [("manifest", chars.keys()),
               ("inferred", {c for c, r in rows.items() if r[8]}),
               ("count-review", {c for c, r in rows.items() if r[5] and r[4] != r[5]})]
    for name, subset in reports:
        files.append(name + ".csv")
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
    with ZipFile(out.with_name(out.name + ".zip"), "w", ZIP_DEFLATED) as archive:
        for name in files + [r[2] for r in rows.values()]:
            archive.write(out/name, f"{out.name}/{name}")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    add_inputs(parser)
    parser.add_argument("--download-only", action="store_true", help="Prepare inputs and exit")
    parser.add_argument("-o", "--output", type=Path,
                        help="Export directory (default: output/dictionary-mincho)")
    parser.add_argument("-j", "--processes", type=_positive_int,
                        default=os.cpu_count() or 1,
                        help="Number of parallel worker processes (default: available CPUs)")
    return parser


if __name__ == "__main__":
    parser = build_parser()
    args = parser.parse_args()
    if args.output is None:
        args.output = Path("output/dictionary-mincho")
    try:
        prepare(args)
    except (OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    if not args.download_only:
        export(args)
