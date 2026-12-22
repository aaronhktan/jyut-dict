"""Compare bridge and ordering models on held-out characters, including real cuts.

Trains LightGBM, optionally the GNN and the stroke-order pointer network on
the same character split, then runs the cutter on a sample of held-out glyphs.
Nothing in output/ is written; SVG diagnostics go to cache/gnn-eval/.
"""
import argparse
import random

import lightgbm as lgb
import numpy as np

import gnn
import ml
import sequence


def edge_metrics(labels, scores):
    return f"AUC {gnn.auc(labels, scores):.4f}, average precision {gnn.average_precision(labels, scores):.4f}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    ml.inputs.arguments(parser)
    parser.add_argument("--characters", type=int, default=2000, help="training examples to draw")
    parser.add_argument("--cuts", type=int, default=30, help="held-out characters to cut")
    parser.add_argument("--epochs", type=int, default=40, help="GNN epochs")
    parser.add_argument("--sequence", action="store_true", help="train and apply the order model")
    parser.add_argument("--sequence-epochs", type=int, default=60)
    parser.add_argument("--skip-gnn", action="store_true")
    args = parser.parse_args()
    face, font = ml.inputs.select(args)
    sources = [ml.inputs.resolve(args, k) for k in ("hanzi", "hans", "hant", "ja")]
    ids = ml.ordering.decompositions(ml.inputs.resolve(args, "ids"))
    if (args.data or ml.HERE/"data").joinpath(ml.inputs.FILES["equivalents"][0]).exists():
        ml.ordering.add_equivalents(ids, ml.inputs.resolve(args, "equivalents"))
    data = ml.read_data(sources)
    names = [p.name for p in sources]
    examples = list(ml.training_examples(data[:3], args.characters, set(ml.UNSEEN+ml.COMPLEX)))
    shuffled = examples[:]
    random.Random(7).shuffle(shuffled)
    split = max(1, int(.85*len(shuffled)))
    training, validation = shuffled[:split], shuffled[split:]
    print(f"{len(training)} training and {len(validation)} held-out characters", flush=True)

    x = np.concatenate([graph.x for _, _, graph, _ in training])
    y = np.concatenate([labels for _, _, _, labels in training])
    baseline = lgb.train(dict(objective="binary", num_threads=ml.THREADS, verbosity=-1,
                              num_leaves=31, learning_rate=.08, seed=42, force_col_wise=True),
                         lgb.Dataset(x, label=y), num_boost_round=100)
    gnn_model = None if args.skip_gnn else gnn.train(training, {}, epochs=args.epochs)
    order_model = None
    if args.sequence:
        order_model = sequence.train(
            [[median for _, median in data[k][c]] for c, k, _, _ in training],
            epochs=args.sequence_epochs)

    vx = np.concatenate([graph.x for _, _, graph, _ in validation])
    vy = np.concatenate([labels for _, _, _, labels in validation])
    print("LightGBM", edge_metrics(vy, baseline.predict(vx)))
    if gnn_model is not None:
        gnn_scores = []
        for _, _, graph, _ in validation:
            gnn_scores.append(gnn_model.predict_graph(graph))
        print("GNN     ", edge_metrics(vy, np.concatenate(gnn_scores)))

    records = {c: r for c, r in ml.st.font_records(
        ml.iterparse(font, events=("start", "end"))) if c in {v[0] for v in validation}}
    counts = {}
    for _, k, _, _ in validation:
        counts.update({c: len(strokes) for c, strokes in data[k].items()})
    chosen = [c for c in records if c in counts][:args.cuts]
    variants = [("lightgbm", baseline, None)]
    if gnn_model is not None:
        variants.append(("gnn", gnn_model, None))
    if order_model is not None:
        variants.append(("lightgbm+order", baseline, order_model))
    for name, model, order in variants:
        folder = ml.HERE/"cache/gnn-eval"/name
        folder.mkdir(parents=True, exist_ok=True)
        rows = [ml.evaluate(c, records[c], None, None, data, {}, model, "heldout", ids, names,
                            face, folder/f"U+{ord(c):04X}.svg", sequence=order) for c in chosen]
        fields = ("continuity", "contiguous_pct", "glyph_iou", "reference_iou")
        summary = ", ".join(f"{k} {np.mean([r[k] for r in rows if r.get(k) is not None]):.2f}"
                            for k in fields)
        exact = sum(r["strokes"] == counts[r["character"]] for r in rows)
        print(f"{name:9} cuts: {summary}, stroke count exact {exact}/{len(rows)}")


if __name__ == "__main__":
    main()
