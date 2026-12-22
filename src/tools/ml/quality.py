"""Summarize a scored export without loading the font, model or SVG files."""
import argparse
import csv
from statistics import mean

import inputs


def avg(rows, field):
    values = [float(row[field]) for row in rows if row.get(field) not in (None, "")]
    return f"{mean(values):.2f}" if values else "—"


def comparison(rows):
    fields = ("continuity", "spur_pct", "mincho_iou", "mincho_shape_iou", "reference_iou")
    names = ("Continuity", "Thin protrusions (%) ↓", "Mincho, ordered",
             "Mincho, best shape match", "Labeled strokes, ordered")
    lines = ["| Measure | Pairs | Existing | Export |", "|---|---:|---:|---:|"]
    for name, key in zip(names, fields):
        paired = [r for r in rows if r.get(key) not in (None, "")
                  and r.get("old_"+key) not in (None, "")]
        if paired:
            lines.append(f"| {name} | {len(paired):,} | {avg(paired, 'old_'+key)} | {avg(paired, key)} |")
    return lines


def analysis(rows, name):
    valid = [r for r in rows if not r.get("error")]
    flagged = [r for r in valid if r.get("flags")]
    compared = [r for r in valid if r.get("old_strokes")]
    lines = [
        f"# {name} stroke export",
        "",
        f"{len(valid):,} of {len(rows):,} characters generated, "
        f"{sum(int(r['strokes']) for r in valid):,} strokes. "
        f"{len(flagged):,} characters flagged for inspection.",
        "",
        "[Browse animations](review.html) · [Scores](scores.csv) · [Review queue](review.csv)",
        "",
        "Each character contributes equally. Measures use a 0–100 scale. Higher is better "
        "except for the estimated share of thin protrusions. These are geometric proxies. "
        "A smooth stroke may still be assigned to the wrong step.",
        "",
        "## By stroke count",
        "",
        "| Strokes | Characters | Continuity | Glyph overlap | Mincho in order | Mincho any order | Flagged |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for label, low, high in [("1–5", 1, 5), ("6–10", 6, 10), ("11–15", 11, 15),
                              ("16–20", 16, 20), ("21–25", 21, 25), ("26+", 26, float("inf")),
                              ("All", 1, float("inf"))]:
        group = [r for r in valid if low <= int(r["strokes"]) <= high]
        if group:
            lines.append(f"| {label} | {len(group):,} | {avg(group,'continuity')} | "
                         f"{avg(group,'glyph_iou')} | {avg(group,'mincho_iou')} | "
                         f"{avg(group,'mincho_shape_iou')} | {sum(bool(r['flags']) for r in group):,} |")
    if compared:
        lines.extend(["", "## Matched comparisons", "", *comparison(compared), ""])
        different = [r for r in compared if r["strokes"] != r["old_strokes"]]
        lines += [
            f"{len(different):,} characters have a different stroke count from the existing {name} files. "
            "A single inserted stroke can shift the remaining ordered comparisons. The best shape "
            "match permits reordering. Weight, position, and regional conventions affect both scores.",
        ]
        largest = sorted((r for r in compared if r.get("baseline_bytes")),
                         key=lambda r: -int(r["baseline_bytes"]))[:10]
        if largest:
            lines += ["", f"### Largest existing {name} SVG files", "",
                      " ".join(f"[{r['character']}]({r['filename']})" for r in largest),
                      "", *comparison(largest)]
    lines += ["", "## Source reconstruction", "",
              "For labeled characters, the source strokes were merged and cut again without "
              "guides or a supplied count. Predicted strokes were paired to labels by maximum "
              "overlap. The score tests segmentation only. The ordered export score above uses "
              "the same labels as guides, including during refinement.", ""]
    for trained, label in [("True", "Training characters"), ("False", "Other labeled characters")]:
        group = [r for r in valid if r.get("blind_iou") is not None and r["blind_iou"] != ""
                 and str(r["trained"]) == trained]
        lines.append(f"- {label}: {len(group):,} characters, mean overlap {avg(group,'blind_iou')}.")
    lines += ["", "## Review first", "",
              "Ten lowest continuity scores. The full queue also checks order, coverage and fallback methods.",
              "", "| Character | Continuity | Strokes | Review flags |", "|---|---:|---:|---|"]
    for r in sorted(valid, key=lambda r: float(r["continuity"]))[:10]:
        lines.append(f"| [{r['character']}]({r['filename']}) | {float(r['continuity']):.2f} "
                     f"| {r['strokes']} | {r['flags']} |")
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--typeface", choices=inputs.FACES, default=inputs.DEFAULT)
    face = inputs.FACES[parser.parse_args().typeface]
    folder = inputs.output(face.slug)/"all"
    with (folder/"scores.csv").open(encoding="utf8") as src:
        (folder/"evaluation.md").write_text(analysis(list(csv.DictReader(src)), face.name), encoding="utf8")
