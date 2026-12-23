# Infer stroke cuts from hand drawings

Run from `src/tools/ml` after setting up `.venv` and exporting UKai.
Training uses the local `data/*/graphics*.txt` files and the paired UKai
reviews in `reviewed/ukai/all` and `reviewed/training/graphics-reviewed.txt`.
To refresh that last file after saving reviews, run
`python3 review/apply.py --typeface ukai --variant all` first. This regenerates
the shared batch training files; keep a copy if using them for another font.

```sh
python3 fix-diagrams/train.py
python3 fix-diagrams/evaluate.py
python3 review/server.py --typeface ukai --variant all --open
```

Characters open in **Animate** by default. Select **Draw** and trace each stroke once in writing
order and direction, then choose **Infer strokes**. Check the animated preview
and choose **Accept and save**, **Adjust cuts**, or **Edit drawing**. Undo
from the preview returns to the drawing and restores the prior cuts and order.
To reuse saved order traces, choose
**Correct order** → **Infer cuts**. Both modes use the original exported glyph and
the drawn lines, ignoring previous stroke matches and direction toggles. A
partial drawing asks the solver to fit the entire character to that many
strokes. You can edit, animate, save and apply the result like other
reviews. Apply uses the saved vector cuts even if the model changes later.

Training samples 1,500 additional distinct reference characters by default
(`--references 0` uses all distinct characters). Complete drawings receive
weight 8, other reviews 2 and references 1. For missing or incomplete drawings,
training perturbs the fitted medians. Features compare nearby trace directions,
distances, sides and positions along each trace at both ends of a candidate
bridge. The solver retries difficult matches with a penalty for joining long
arcs aligned with different drawings.

The local `traces.model` and `training.json` are ignored by Git. The batch
exporter's `bridges.model` is independent. Evaluation needs the original
`output/ukai/all` export. Up to 40 fully drawn characters (at most one quarter)
are withheld by code point across all sources. `--holdout 0` trains on all
available reviews and disables evaluation. The score matches masks one-to-one
by maximum intersection over union, ignoring order and direction. Accepted
machine cuts can occur in the reviews; inspect the cutting-edits subset too.
Noto can use the same predictor but has no dedicated training or evaluation here.
