"""Train a separate LightGBM bridge classifier for hand-drawn guides."""
import argparse
import json
import random

if __name__ == "__main__":
    from runtime import activate
    activate()

from traces import HERE, ROOT, MODEL, features, ml, np, resample


def drawings(row):
    review = ROOT / f"reviewed/ukai/all/U+{ord(row['character']):04X}.json"
    if not review.exists():
        return None
    saved = json.loads(review.read_text())
    if saved.get("flagged"):
        return None
    return [t["points"] for t in (saved.get("order") or {}).get("traces", [])]


def examples(limit, holdout):
    rng = random.Random(42)
    reviewed = ROOT / "reviewed/training/graphics-reviewed.txt"
    rows = []
    if reviewed.exists():
        with reviewed.open() as stream:
            for row in map(json.loads, stream):
                pens = drawings(row)
                if pens is not None and not row.get("flagged"):
                    rows.append((row, pens if len(pens) == len(row["strokes"]) else []))
    real = sorted(row["character"] for row, pens in rows if pens)
    rng.shuffle(real)
    held = set(real[:min(holdout, len(real)//4)])
    seen = {row["character"] for row, _ in rows}
    selected = [(row, pens, True) for row, pens in rows if row["character"] not in held]
    refs = []
    for path in sorted((ROOT/"data").glob("*/graphics*.txt")):
        with path.open() as stream:
            refs.extend(line for line in stream if line.strip())
    rng.shuffle(refs)
    used = 0
    for line in refs:
        if limit and used >= limit:
            break
        row = json.loads(line)
        if row["character"] in seen:
            continue
        seen.add(row["character"])
        used += 1
        selected.append((row, [], False))
    return selected, held


def jitter(median, rng):
    p, t = resample(np.asarray(median)*[1, -1]+[0, 900])
    # Smooth drift plus independent endpoint errors, in font units.
    knots = np.linspace(0, t[-1], 3)
    return p + np.column_stack([np.interp(t, knots, rng.normal(0, 10, 3)) for _ in range(2)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--references", type=int, default=1500, help="unique extra characters (0: all)")
    parser.add_argument("--holdout", type=int, default=40)
    args = parser.parse_args()
    rng = np.random.default_rng(42)
    batches, log = [], {}
    selected, held = examples(args.references, args.holdout)
    for row, pens, reviewed in selected:
        char = row["character"]
        try:
            paths = [ml.outline(d) for d in row["strokes"]]
            # Apply writes outlines in SVG coordinates, medians in font coordinates.
            if not reviewed:
                paths = [p.transform(1, 0, 0, -1, 0, 900) for p in paths]
            graph = ml.Graph(ml.st.union(paths))
            guides = pens or [jitter(m, rng) for m in row["medians"]]
            if len(guides) != len(paths):
                continue
            x = features(graph, guides)
            y = graph.labels(paths)
        except (ValueError, ml.pathops.PathOpsError) as exc:
            print("Skipping", char, exc)
            continue
        weight = 8 if pens else 2 if reviewed else 1
        batches.append((x, y, np.full(len(y), weight, np.float32)))
        log[char] = "drawn" if pens else "reviewed" if reviewed else "reference"
    if not batches:
        raise SystemExit("No training data; see fix-diagrams/README.md")
    x, y, w = (np.concatenate(a) for a in zip(*batches))
    del batches
    print(len(log), "characters,", len(y), "bridges,", len(held), "held out")
    model = ml.lgb.train(dict(objective="binary", num_threads=4, verbosity=-1,
                              learning_rate=.08, seed=42, force_col_wise=True),
                         ml.lgb.Dataset(x, label=y, weight=w), num_boost_round=100)
    model.save_model(str(MODEL))
    (HERE/"training.json").write_text(json.dumps(dict(training=log, held=sorted(held)), ensure_ascii=False))


if __name__ == "__main__":
    main()
