"""Compare completed whole-font exports from different models.

Reads output/TYPEFACE/all*/scores.csv and writes model-comparison.md beside
them. Complex characters are ranked by stroke count, then baseline SVG size.
"""
import argparse
import csv
from pathlib import Path
import statistics

import inputs

VARIANTS = {"lightgbm": "all", "gnn": "all-gnn", "sequence": "all-order",
            "gnn+sequence": "all-gnn-order"}
FIELDS = ("continuity", "reference_iou", "mincho_iou", "mincho_shape_iou",
          "glyph_iou", "spur_pct")


def load(folder):
    path = folder/"scores.csv"
    if not path.is_file():
        return {}
    with path.open(encoding="utf8") as stream:
        return {r["character"]: r for r in csv.DictReader(stream)}


def value(row, field):
    raw = row.get(field, "")
    return float(raw) if raw not in ("", None) else None


def average(rows, field):
    values = [value(r, field) for r in rows]
    values = [v for v in values if v is not None]
    return f"{statistics.mean(values):.2f}" if values else "—"


def joined(rows, field):
    return " / ".join("—" if value(r, field) is None else f"{value(r, field):.1f}" for r in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--typeface", choices=inputs.FACES, default=inputs.DEFAULT)
    parser.add_argument("--top", type=int, default=20, help="complex characters to list")
    args = parser.parse_args()
    base = inputs.output(args.typeface)
    variants = {name: load(base/folder) for name, folder in VARIANTS.items()}
    variants = {name: rows for name, rows in variants.items() if rows}
    if len(variants) < 2:
        raise SystemExit("Need at least two completed exports; run another model first.")
    common = set.intersection(*[set(rows) for rows in variants.values()])
    names = list(variants)
    lines = [f"# {inputs.FACES[args.typeface].name} model comparison", "",
             f"{len(common):,} characters shared by "
             f"{', '.join(f'{name} ({len(variants[name]):,})' for name in names)}.", "",
             "Pairs are restricted to the shared characters. Scores are 0–100; higher is "
             "better except spurs. Ordered Mincho and reference scores are sensitive to "
             "stroke count and regional conventions, so compare them together with "
             "`mincho_shape_iou`.", "",
             "## Overall", "",
             "| Model | Strokes | Continuity | Reference | Mincho | Mincho shape | Spurs |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for name in names:
        rows = [variants[name][c] for c in common]
        strokes = sum(int(value(r, "strokes") or 0) for r in rows)
        lines.append(f"| {name} | {strokes:,} | {average(rows, 'continuity')} | "
                     f"{average(rows, 'reference_iou')} | {average(rows, 'mincho_iou')} | "
                     f"{average(rows, 'mincho_shape_iou')} | {average(rows, 'spur_pct')} |")
    ranked = sorted(common, key=lambda c: (-max(int(value(variants[n][c], "strokes") or 0)
                                              for n in names),
                                          -max(int(value(variants[n][c], "baseline_bytes") or 0)
                                               for n in names)))
    lines += ["", f"## Most complex characters (top {args.top})", "",
              "Strokes, continuity and ordered reference overlap, in model order "
              f"({', '.join(names)}).", "",
              "| Character | Strokes | Continuity | Reference | Mincho |",
              "|---|---|---|---|---|"]
    for c in ranked[:args.top]:
        rows = [variants[n][c] for n in names]
        lines.append(f"| {c} | {joined(rows, 'strokes')} | {joined(rows, 'continuity')} | "
                     f"{joined(rows, 'reference_iou')} | {joined(rows, 'mincho_iou')} |")
    spread = sorted((c for c in common if all(value(variants[n][c], "reference_iou") is not None
                                             for n in names)),
                    key=lambda c: -(max(value(variants[n][c], "reference_iou") for n in names)
                                    - min(value(variants[n][c], "reference_iou") for n in names)))
    lines += ["", "## Largest reference disagreements", "",
              "| Character | Strokes | Reference | Continuity |", "|---|---|---|---|"]
    for c in spread[:args.top]:
        rows = [variants[n][c] for n in names]
        lines.append(f"| {c} | {joined(rows, 'strokes')} | {joined(rows, 'reference_iou')} | "
                     f"{joined(rows, 'continuity')} |")
    text = "\n".join(lines)+"\n"
    (base/"model-comparison.md").write_text(text, encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
