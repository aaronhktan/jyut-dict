"""Resumable whole-font export. Workers never write the shared score tables."""
import csv
import json
from multiprocessing import get_context
import os
from pathlib import Path
import shutil
from xml.etree import ElementTree as ET
import time
import unicodedata
from collections import Counter
from statistics import mean, median
from zipfile import ZipFile, ZIP_DEFLATED

import ml


def configure(slug):
    global FACE, ROOT, JOURNAL
    FACE = ml.inputs.FACES[slug]
    ROOT = ml.inputs.output(slug)/"all"
    JOURNAL = ROOT/"results.jsonl"


def eligible(c):
    return c and len(c) == 1 and (c == "〇" or unicodedata.name(c, "").startswith(
        ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-", "CJK RADICAL ",
         "KANGXI RADICAL ", "CJK STROKE ")))


def init(sources, ids, slug, reviewed):
    global context
    configure(slug)
    ml.THREADS = 1
    data = ml.read_data(sources)
    if reviewed:
        data[0].update(ml.read_data([reviewed])[0])
    context = (data, json.loads(ml.LOG.read_text()),
               ml.lgb.Booster(model_file=str(ml.MODEL)), ids, [p.name for p in sources])


def worker(job):
    c, record, old, style = job
    data, log, model, ids, names = context
    row = dict(character=c, unicode=f"U+{ord(c):04X}", filename=f"svg/U+{ord(c):04X}.svg")
    try:
        row.update(ml.evaluate(c, record, old, style, data, log, model,
                               "seen" if c in log else "unseen", ids, names,
                               FACE, ROOT/row["filename"]))
        row["method"] = "lightgbm"
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"
    return row


def needs_refinement(row):
    """Retry dubious geometry and reference matches, never using Mincho as a target."""
    if row.get("error"):
        return True
    ref = row.get("reference_iou")
    return (row["contiguous_pct"] < 100 or low_coverage(row)
            or row["continuity"] < 78
            or (ref is not None and (ref < 55 or ref+6 < (row.get("old_reference_iou") or 0))))


def low_coverage(row):
    # Pixel rounding alone costs about 0.2 points on densely crossed strokes.
    return row["glyph_iou"] < (99.5 if row.get("coverage_method") == "raster" else 99.9)


def quality(row):
    return (row["continuity"] + .6*row["contiguous_pct"] + 3*row["glyph_iou"]
            + .4*(row.get("reference_iou") or 0))


def refine(job):
    c, record, old, style, row = job
    data, log, model, ids, names = context
    d, ascent, box = record
    glyph = ml.pathops.simplify(ml.outline(d).transform(1, 0, 0, -1, 0, ascent))
    key = c if any(c in src for src in data) else unicodedata.normalize("NFKC", c)
    index = log.get(key, next((i for i, src in enumerate(data) if key in src), None))
    reference = ml.normalized(ml.paths_of(data[index][key])) if index is not None else None
    target = ml.normalized(ml.paths_of(ml.read_svg(style))) if style else None
    filename = ROOT/row["filename"]
    problem = row.get("error", "")

    def save(pairs, method, origin, raw_count, flags):
        scores = ml.metrics(ml.paths_of(pairs, False), glyph, target, reference)
        if not problem and (quality(scores) <= quality(row)+.5
                            or scores["contiguous_pct"] < row["contiguous_pct"]
                            or scores["glyph_iou"] < row["glyph_iou"]-.05):
            return row
        svg = ml.st.animation(c, pairs, FACE, viewbox=box)
        svg.set("data-method", method)
        svg.set("data-order-source", origin)
        replacement = dict(row, method=method, order_source=origin, review_strokes=flags,
                           raw_count=raw_count, trained=c in log, initial_error=problem,
                           reference=names[index] if index is not None else "")
        replacement.pop("error", None)
        if problem and old:
            prior = ml.metrics(ml.paths_of(ml.read_svg(old), False), glyph, target, reference)
            replacement.update({"old_"+k: v for k, v in prior.items()})
        if not problem:
            replacement.update(initial_reference_iou=row.get("reference_iou"),
                               initial_continuity=row["continuity"])
        replacement.update({k: round(v, 3) if isinstance(v, float) else v for k, v in scores.items()})
        tmp = filename.with_suffix(".tmp")
        ET.ElementTree(svg).write(tmp, encoding="utf-8")
        if len(ml.read_svg(tmp)) != len(pairs):
            raise ValueError("invalid output stroke count")
        tmp.replace(filename)
        return replacement

    if reference:
        try:
            guide = ml.ordering.templates(key, [data[index]], ids, [names[index]])
            pairs, raw, origin, flags = ml.guided_cuts(glyph, guide, model, FACE, reference)
            improved = save(pairs, "lightgbm-refined", origin, raw, flags)
            if improved is not row:
                return improved
        except (KeyError, ValueError, ml.pathops.PathOpsError):
            pass
    # An existing segmentation is preferable to a missing character
    # or a stroke in separate pieces. Keep the provenance visible.
    if old and (problem or row["contiguous_pct"] < 100 or low_coverage(row)
                or row["continuity"] < 78):
        return save(ml.read_svg(old), "baseline-fallback", "existing "+FACE.name, row.get("raw_count"), "")
    return row


def retry(job):
    try:
        return refine(job)
    except Exception as exc:
        return dict(job[-1], retry_error=f"{type(exc).__name__}: {exc}")


def results():
    rows = {}
    if JOURNAL.exists():
        with JOURNAL.open(encoding="utf8") as stream:
            for line in stream:
                if line.endswith("\n"):
                    row = json.loads(line)
                    rows[row["character"]] = row
    return rows


def table(path, rows):
    with path.open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=dict.fromkeys(k for r in rows for k in r))
        writer.writeheader()
        writer.writerows(rows)


def flags(row):
    issues = []
    if row["method"] == "baseline-fallback":
        issues.append("existing "+FACE.name+" fallback")
    if row["order_source"].startswith(("baseline:", "Mincho:", "spatial estimate", "inferred:")):
        issues.append("inferred order")
    if row.get("review_strokes"):
        issues.append("check strokes "+row["review_strokes"])
    if low_coverage(row):
        issues.append("check coverage")
    if row["contiguous_pct"] < 100:
        issues.append("disconnected")
    if row["continuity"] < 78:
        issues.append("low continuity")
    if row["reference_iou"] is not None and row["reference_iou"] < 35:
        issues.append("check reference alignment")
    return "; ".join(issues)


def summary(rows):
    stats = dict(characters=len(rows), strokes=sum(r["strokes"] for r in rows),
                 methods=Counter(r["method"] for r in rows),
                 review=sum(bool(r["flags"]) for r in rows),
                 fully_contiguous=sum(int(r["contiguous_pct"] == 100) for r in rows),
                 coverage_below_99_9=sum(int(r["glyph_iou"] < 99.9) for r in rows))
    for key in ("continuity", "glyph_iou", "blind_iou", "reference_iou", "mincho_iou",
                "mincho_shape_iou", "roughness_pct", "spur_pct"):
        values = [r[key] for r in rows if r.get(key) is not None]
        if values:
            stats[key] = dict(n=len(values), mean=round(mean(values), 3),
                              median=round(median(values), 3), minimum=min(values))
        paired = [r for r in rows if r.get(key) is not None and r.get("old_"+key) is not None]
        if paired:
            stats[key]["paired"] = dict(n=len(paired),
                current=round(mean(r[key] for r in paired), 3),
                baseline=round(mean(r["old_"+key] for r in paired), 3))
    return stats


def catalog(rows, folder):
    from quality import analysis
    valid = [r for r in rows if not r.get("error")]
    data = [[r.get(k, "") for k in ("character", "strokes", "continuity", "glyph_iou",
            "reference_iou", "mincho_iou", "mincho_shape_iou", "method", "order_source",
            "flags")] for r in valid]
    template = (ml.HERE/"catalog.html").read_text(encoding="utf8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (folder/"review.html").write_text(
        template.replace("TYPEFACE", FACE.name).replace("/*ROWS*/[]", payload), encoding="utf8")
    (folder/"evaluation.md").write_text(analysis(rows, FACE.name), encoding="utf8")


def split(rows):
    """Expose reviewable subsets without moving the resumable working files."""
    from quality import analysis
    groups = {"ok": [r for r in rows if not r.get("error") and not r.get("flags")],
              "flagged": [r for r in rows if r.get("error") or r.get("flags")]}
    base = ml.inputs.output(FACE.slug)
    for name, items in groups.items():
        folder = base/name
        svg = folder/"svg"
        svg.mkdir(parents=True, exist_ok=True)
        keep = set()
        for row in items:
            source = ROOT/row["filename"]
            if not source.is_file():
                continue
            target = svg/source.name
            keep.add(target.name)
            if target.exists():
                continue
            try:
                os.link(source, target)
            except OSError:
                shutil.copyfile(source, target)
        for stale in svg.glob("*.svg"):
            if stale.name not in keep:
                stale.unlink()
        table(folder/"scores.csv", items)
        table(folder/"failures.csv", [r for r in items if r.get("error")])
        table(folder/"review.csv", sorted((r for r in items if r.get("flags")),
                                         key=lambda r: (r["contiguous_pct"], r["continuity"])))
        stats = summary([r for r in items if not r.get("error")])
        stats.update(typeface=FACE.slug, split=name,
                     failed=sum(1 for r in items if r.get("error")))
        (folder/"summary.json").write_text(json.dumps(stats, indent=2)+"\n", encoding="utf8")
        catalog(items, folder)
    return {name: len(items) for name, items in groups.items()}


def report(rows):
    ordered = sorted(rows.values(), key=lambda r: r["character"])
    failures = [r for r in ordered if r.get("error")]
    valid = [r for r in ordered if not r.get("error")]
    for r in valid:
        r["flags"] = flags(r)
    table(ROOT/"scores.csv", ordered)
    table(ROOT/"failures.csv", failures)
    table(ROOT/"review.csv", sorted((r for r in valid if r["flags"]),
                                    key=lambda r: (r["contiguous_pct"], r["continuity"])))
    stats = summary(valid)
    stats["typeface"] = FACE.slug
    stats["failed"] = len(failures)
    (ROOT/"summary.json").write_text(json.dumps(stats, indent=2)+"\n", encoding="utf8")
    catalog(ordered, ROOT)
    counts = split(ordered)
    print(len(rows), "processed,", len(failures), "failed;",
          counts["ok"], "ok,", counts["flagged"], "flagged", flush=True)


def archive(rows, data_dir, font):
    """Validate identifiers and timing while assembling a portable download."""
    destination = ROOT/(FACE.slug+".zip")
    temp = destination.with_suffix(".tmp")
    with ZipFile(temp, "w", ZIP_DEFLATED, compresslevel=5) as out:
        for name in ("review.html", "review.csv", "scores.csv", "summary.json", "evaluation.md"):
            out.write(ROOT/name, name)
        for name in dict.fromkeys([FACE.license_file, *(n[0] for n in ml.inputs.NOTICES)]):
            path = next((p/name for p in (font.parent, data_dir, ml.HERE/"data") if (p/name).is_file()), None)
            if path:
                out.write(path, name)
            elif name == FACE.license_file:
                raise SystemExit(f"Missing {name}; place it beside {font} and resume.")
        license_file = data_dir/"kage"/"LICENSE.txt"
        if license_file.is_file():
            out.write(license_file, "GlyphWiki-LICENSE.txt")
        for c, r in sorted(rows.items()):
            path = ROOT/r["filename"]
            svg = ml.parse(path).getroot()
            brushes = svg.findall(".//{*}polyline")
            paths = svg.findall(".//{*}path[@class='outline']")
            clips = svg.findall(".//{*}clipPath")
            if (svg.get("data-typeface") != FACE.slug or svg.findtext("{*}title") != c or
                    not len(brushes) == len(paths) == len(clips) == r["strokes"]):
                raise ValueError(f"Malformed animation: {path}")
            last = -1
            for i, (brush, outline, clip) in enumerate(zip(brushes, paths, clips), 1):
                delay = int(brush.get("style").split("animation-delay:")[1].split("ms")[0])
                if (delay <= last or outline.get("id") != f"s{i}" or not outline.get("d")
                        or clip.get("id") != f"c{i}" or brush.get("clip-path") != f"url(#c{i})"
                        or len(set(brush.get("points").split())) < 2):
                    raise ValueError(f"Malformed stroke {i}: {path}")
                last = delay
            out.write(path, r["filename"])
    temp.replace(destination)


def run(args, font, sources, ids, baseline, mincho, face):
    configure(face.slug)
    (ROOT/"svg").mkdir(parents=True, exist_ok=True)
    records = {c: r for c, r in ml.st.font_records(
        ml.iterparse(font, events=("start", "end"))) if eligible(c)}
    if not records:
        raise SystemExit(f"No supported Han glyphs found in {font}")
    rows = results() if args.resume else {}
    rows = {c: r for c, r in rows.items() if c in records and not r.get("error")
            and not r.get("initial_error") and not r.get("retry_error")
            and (ROOT/r["filename"]).is_file()}
    jobs = [(c, record, baseline.get(c), mincho.get(c)) for c, record in records.items()
            if c not in rows]
    jobs.sort(key=lambda j: -len(j[1][0]))
    print(f"{len(records)} characters; {len(jobs)} to generate", flush=True)
    start = time.monotonic()
    snapshot = JOURNAL.with_suffix(".tmp")
    with snapshot.open("w", encoding="utf8") as journal:
        for row in rows.values():
            journal.write(json.dumps(row, ensure_ascii=False)+"\n")
    snapshot.replace(JOURNAL)
    with JOURNAL.open("a", encoding="utf8") as journal:
        if jobs or any(needs_refinement(r) and not r.get("checked") for r in rows.values()):
            reviewed = args.reviewed if args.reviewed else None
            with get_context("spawn").Pool(
                    args.jobs, init, (sources, ids, face.slug, reviewed)) as pool:
                for i, row in enumerate(pool.imap_unordered(worker, jobs, chunksize=4), 1):
                    rows[row["character"]] = row
                    journal.write(json.dumps(row, ensure_ascii=False)+"\n")
                    if i % 50 == 0:
                        journal.flush()
                    if i % 1000 == 0:
                        print(i, "generated in", round(time.monotonic()-start), "seconds", flush=True)
                retries = [(c, records[c], baseline.get(c), mincho.get(c), r)
                           for c, r in rows.items() if needs_refinement(r) and not r.get("checked")]
                print("Reviewing", len(retries), "outliers", flush=True)
                for row in pool.imap_unordered(retry, retries):
                    row["checked"] = True
                    rows[row["character"]] = row
                    journal.write(json.dumps(row, ensure_ascii=False)+"\n")
    report(rows)
    if any(r.get("error") for r in rows.values()):
        raise SystemExit("Some characters failed; see failures.csv")
    if args.archive:
        archive(rows, args.data or ml.HERE/"data", font)
