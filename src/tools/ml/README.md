# Learned stroke segmentation for UKai and Noto Sans TC

Run from the directory containing this README, or supply absolute script
paths from another working directory. Start with Python 3.11+ with `venv`
and internet access for the initial setup:

```sh
python3 setup_env.py
python3 ml.py --fetch
python3 ml.py --chars '木國龍龘'
```

`setup_env.py` installs wheels into a local `.venv`. On macOS it also
verifies and extracts the conda-forge LLVM OpenMP runtime and license inside
the environment. `ml.py` switches to this interpreter and sets the library
path for the process. Tested on Apple Silicon macOS; other platforms require
compatible wheels and may need their platform OpenMP runtime. No other
application, shared Python environment or dictionary exporter is used.
`geometry.py` is a local snapshot of selected project functions;
`vendor_geometry.py` is solely for maintainers refreshing that snapshot.

`--fetch` downloads missing UKai, Make Me a Hanzi, AnimCJK, CJKVI IDS, Unicode radical mappings and
license files under `ml/data/` and verifies SHA-256 hashes. See `inputs.py`
for the sources. Without this flag operation is offline. Existing files can
be anywhere: use `--data DIR` for the standard layout or override individual
files with `--font`, `--hanzi`, `--hans`, `--hant`, `--ja`, `--ids` and
`--equivalents` (Unicode `EquivalentUnifiedIdeograph.txt`).
The labeled graphics inputs are JSON lines with `character`, `strokes` and
`medians`. Both fonts share the trained model. `ukai.py` and `noto.py` define
the font filenames, notices and brush settings. Noto also pairs rectangular
counters with the surrounding edges to form three strokes in boxes like 回.

`--typeface` accepts `ukai` (default) or `noto-sans-tc`. `--font` with a
recognized font ID or standard filename selects the corresponding typeface
automatically. Use `--typeface` for a subset lacking both. The exporter reads the SVG
font's own ascent, advance and em size. Use the matching `--baseline`.
Noto Sans TC Regular is a local input: supply `noto-sans-tc-regular.svg`
and, for ZIP export, `NotoSansTC-OFL.txt` alongside it or in the data folder.

```sh
# Optional comparison with existing project outputs
python3 ml.py --baseline ../stroke-order/output/dictionary-ukai \
  --mincho ../stroke-order/output/dictionary-mincho --largest 10

# Check the default generated SVGs and render numbered review sheets
.venv/bin/python test_order.py
.venv/bin/python inspect_order.py 龘䶑蠿𣬚釅麤蠯趲𧅵韊讛鬱
```

On first run the script trains and saves `bridges.model` and `training.json`.
By default it uses every character in all supplied sources. `--train N`
replaces those files with a smaller sample: for three sources, N//2 Make Me a
Hanzi, N//4 AnimCJK ZhHans and the remainder AnimCJK ZhHant, sampled without
repeating code points (additional sources receive successively smaller shares).
`training.json` maps each character to its source index.
The fixed held-out set and the largest files are excluded when training.
Reusing a model with a different selection can include training characters:
check `trained` in the CSV. The test sets are small development samples.

Open `output/TYPEFACE/review.html` to compare individual strokes by color or highlight
one with the slider. Click a character to play its SVG. Each invocation
replaces the review page and `scores.csv` for the requested font and selection.
With a baseline, `--largest` ranks by existing SVG byte size. Without
one, the default selection includes the ten characters from the original
size ranking. `--chars` alone selects only the specified characters.
Unsupported cases are reported with a nonzero exit status.

## Review interface

Copy the URL to share the current character and tab on the same font export.
For example, `http://127.0.0.1:8000/#U+5341/cut?shown=600` opens 十 in
**Correct cutting** with 600 sidebar entries. Tabs are `draw`, `animate`,
`cut` and `order`. The fragment also preserves search, filters and sort.
Unsaved drawings and corrections stay in the editor and are not part of the link.

To train the LightGBM model for **Draw** → **Infer strokes**,
see [fix-diagrams](fix-diagrams/README.md). This uses hand drawings from UKai
reviews and synthetic traces from the local graphics files.

```sh
python3 review/server.py --typeface noto-sans-tc --variant all --open
# then, after reviewing (from src/tools or ml; any Python works):
python3 ml/review/apply.py --typeface noto-sans-tc --variant all
python3 ml/ml.py --typeface noto-sans-tc --reviewed ml/reviewed/training/graphics-reviewed.txt ...
```

`apply.py` locates the `ml` package from its own path and re-executes in
`ml/.venv` when needed, so it does not require `PYTHONPATH` or an activated
environment.

`review/server.py` is a stdlib-only local server; the interface itself is
plain HTML, CSS and JavaScript in `review/` with no frameworks or build step.
It lists every character in the chosen export and supports:

- **Animate**: replay any reviewed cutting at 1×, 2× or 3× speed.
- Press **↓** or **→** for the next character and **↑** or **←** for the
  previous one in the filtered sidebar. Arrow navigation does not save edits.
- Press **Space** in Animate to save and advance in the filtered sidebar order.
  At the last character it saves and stays there. This shortcut saves review
  JSON only, and accepts a drawing preview as a good correction.
- **Save review** saves the review and, for stroke edits, fits the cuts and plays the resulting SVG
  in Animate. Reopening the character loads that result as long as the saved
  review still matches. Flagged reviews get a temporary preview only. Browser
  saves leave the batch training files alone.
- **Machine incorrect, corrected** has two states: **Good** (blue, including
  older corrections) and **Still needs improvement** (light blue). Each has
  a sidebar filter; select both to see all corrections. Both remain eligible
  for batch export. Use **Flag as wrong** to exclude an unfinished review.
- **Correct cutting**: check strokes in the list (or click them in the
  preview), then **Merge selected** joins them into one stroke or **Split
  selected** breaks one stroke into its parts, and **Split by drawing** lets
  you lasso an arbitrary portion of a single outline into a new stroke.
  **Move portion** transfers ink from the first checked stroke to the second.
  A crossing stroke keeps its own ink. Apply tries to join the original font
  curves at contour junctions, using the same straight or tangent-aligned
  bridges as generation. If a bridge would change the selection too much, it
  uses the smoothed lasso edge. Every operation is undoable and clearable.
- **Correct order**: trace strokes in writing order. Traces are numbered,
  matched to the stroke they cover, and record their drawing direction, so a
  trace drawn against a stroke's pen reverses that stroke. A numbered chip can
  be clicked to reverse it. Untraced strokes keep their place, and the
  complete sequence is saved with the review.
- **Undo** and **Clear changes** for each mode, with the last 60 cutting edits
  retained in memory.
- **Flag as wrong** marks a correction as incomplete, with an optional note.
  Flagged reviews stay saved and visible (⚑ in the list) but `apply.py` skips
  them unless `--include-flagged` is given.

Reviews are written directly to `reviewed/TYPEFACE/VARIANT/U+XXXX.json` and can
be deleted from the interface. `review/apply.py` skips reviews marked as
flagged unless `--include-flagged` is passed; it rebuilds each remaining one with
the corrected cutting and order, fits pen medians, and writes:

- `reviewed/applied/TYPEFACE/VARIANT/U+XXXX.svg` (or the original export with
  `--replace`),
- `reviewed/training/graphics-reviewed.txt`, a graphics.txt-compatible file
  of `character`, `strokes` and `medians`,
- `reviewed/training/manifest.csv` with per-character provenance and failures.

Use `--svg-only` to leave training files and the batch change history alone.
`--character U+XXXX` uses this mode by default unless you supply `--training`.
Run a full batch apply to refresh the training files before retraining.

Pass the training file with `--reviewed PATH` to use the corrected strokes as
guides and as an additional training source. Reviewed characters receive
sample weight 8 by default; `--review-weight N` changes that emphasis. Marked wrong joins are written to
`reviewed/training/rejected.jsonl`; pass that file with
`--rejected PATH` and the affected characters receive weighted negative bridge
labels during training. Flagged-only reviews contribute negatives but do not
replace their SVG. `reviewed/` is ignored by Git.

## Whole-font export

```sh
# Standalone, including automatic input downloads
python3 ml.py --fetch --all --archive

# With optional dictionary and Mincho comparisons (as used for scoring)
python3 ml.py --all --archive --jobs 15 --data ../stroke-order/data \
  --equivalents data/EquivalentUnifiedIdeograph.txt \
  --baseline ../stroke-order/output/dictionary-ukai \
  --mincho ../stroke-order/output/dictionary-mincho

# Noto Sans TC Regular, with the same trained model
python3 ml.py --typeface noto-sans-tc --all --archive --data ../stroke-order/data \
  --equivalents data/EquivalentUnifiedIdeograph.txt \
  --baseline ../stroke-order/output/dictionary-noto-sans-tc \
  --mincho ../stroke-order/output/dictionary-mincho

.venv/bin/python inspect_order.py --typeface noto-sans-tc --all 木回國龍
.venv/bin/python test_order.py --typeface noto-sans-tc --all
python3 quality.py --typeface noto-sans-tc
```

`--all` covers each single-code-point Han outline present in the SVG font:
unified and compatibility ideographs, CJK and Kangxi radicals, stroke symbols
and 〇. Latin, punctuation, kana, multi-character ligatures and characters
absent from the selected font are outside this set. `--jobs` limits the worker processes;
each loads its own reference data, so reduce this on low-memory machines.
For interrupted jobs, repeat the same command with `--resume`. Only resume
with unchanged inputs, model and settings. To regenerate after changing
those, omit `--resume`. The sample export is separate.

The full results are in `output/ukai/all/` or `output/noto-sans-tc/all/`.
`all/` is the resumable working export. After each run it is mirrored into
`ok/` and `flagged/` beside it, using hard links where the filesystem allows:

- `flagged/` contains characters with any review flag or an unresolved error.
  It is the first place to inspect and can be opened directly with
  `python3 review/server.py --typeface ukai --variant flagged`.
- `ok/` contains everything else, with the same layout.
- Both have their own `scores.csv`, `summary.json`, `evaluation.md`,
  `review.html`, `review.csv` and `failures.csv`. Use `--variant ok` or
  `--variant flagged` with `review/server.py` and `review/apply.py`.
- Hard links share the SVG data with `all/`; deleting a view does not break
  `--resume`, and the working export remains authoritative.

Each font has its own journal, so `--resume` only visits that font's files.
Local data, environment, trained model, caches and outputs are ignored by Git.

- `review.html` works offline. Search by character or Unicode, sort by score,
  filter flagged cases, replay the animation or open the individual SVG.
- `evaluation.md` compares score distributions by stroke count, the ten
  largest previous SVGs, and blind reconstruction on the labeled sources.
  Run `.venv/bin/python inspect_order.py --all --lowest continuity` for a
  numbered sheet of the twelve lowest-scoring glyphs, or use
  `.venv/bin/python inspect_order.py --all 趲韊龘` for a specific selection.
- `svg/U+XXXX.svg` uses the actual code point to avoid filename collisions
  from Unicode normalization. `scores.csv` maps characters to paths, records
  guide provenance, and includes any available comparison scores.
- `review.csv` lists checks for inferred sequences, high spatial assignment
  cost, disconnected pieces, low coverage, poor continuity, or particularly
  low reference agreement. Each flag is a suggestion for visual inspection.
- `summary.json` reports means and medians per character. For each measure,
  `paired` compares only characters with both scores; absent data stays blank.
  `failures.csv` records unresolved cases. `results.jsonl` is the local
  progress journal, with the most recent row per character taking precedence.
- `--archive` checks SVG titles, outline/brush counts, clip IDs, pen paths
  and timing, then builds `ukai.zip` or `noto-sans-tc.zip` with the animations, reports, viewer
  and available license notices. Extract the ZIP before opening the viewer.

The batch pass retries low-scoring labeled glyphs using reference overlap
in the pen assignment. It retains a retry only when the combination of
continuity, connectivity, coverage and labeled overlap improves without
material loss of coverage or connectivity. `lightgbm-refined` marks these
substitutions. The reference is used to select cuts, so this is a diagnostic
of agreement with the guide. Mincho scores never select between candidates.
`baseline-fallback` identifies strokes taken from the supplied baseline SVG
when reconstruction fails or has severe geometric defects. The `initial_*`
columns retain pre-repair measurements where applicable.

Run `.venv/bin/python test_order.py --all` to check the full-export versions
of 趲, 韊 and 龘. Run `python3 test_batch.py` after the first `--fetch` and training run to
exercise a small isolated export, including a compatibility pair, archive
validation and resuming a missing SVG. The test creates a temporary copy
under `ml/` and symlinks the local environment.

## Method

The features, label construction and solver here are experimental.

1. Union known stroke paths and split the exposed outline at corners. Estimate
   the original successor of each arc by locating its midpoint on the sampled
   reference stroke boundaries and following their cyclic order. This can
   mislabel coincident edges, multi-contour strokes or missed junctions.
2. Train LightGBM to accept directed connections up to 175 font units apart,
   including continuing without cutting. Features include tangent alignment,
   corner angles, arc length, contour membership, neighbour rank and depth
   inside the ink along the proposed bridge.
3. Minimize total negative log probability under a one-to-one assignment of
   arc ends to starts. Trace cycles with original font curves and straight or
   tangent-matched cubic bridges. Clip to the font. Retain closely spaced
   corners when they enclose a long arc, as at the bottom of 趲.
4. Use ordered Make Me a Hanzi or AnimCJK medians. For an unlabeled character,
   recursively compose its IDS components. When counts differ, try regional
   variants and split or merge loops using both bridge probabilities and the
   agreement with the guides. Partition stacked and side-by-side components
   first, then match each part by position, extent, orientation and distance
   to the pen. Refit pen paths to each assigned stroke and animate.
5. `order_source` records the chosen components and source files. Chinese
   references take priority over Japanese ones at equal counts. This can
   mix regional conventions. Unsupported decompositions can use an explicitly
   supplied baseline's medians, marked `baseline:` in the CSV. Without that
   baseline, a supplied Mincho sequence may guide missing components; such
   cases are marked `Mincho:` and the Mincho score is not independent. If
   neither is available, batch mode can estimate the sequence from position
   and skeletons (`spatial estimate`). Treat those as unverified.
   `review_strokes` lists unusually high matching costs; an empty list does
   not establish correct order.

## Scores

All IoUs are intersection over union × 100. Surplus or missing strokes
score zero. `old_` columns use the same measures on the existing baseline cuts.

- `blind_iou`: on the original labeled dataset, union the strokes and
  re-cut without pens, stroke count or order. Match predicted to labeled
  masks by maximum total IoU. Blank where there are no source labels.
- `reference_iou`: ordered output strokes against that dataset. `mincho_iou`:
  ordered output strokes against Mincho. `mincho_shape_iou` allows optimal
  reordering. Each whole glyph is fitted to a common 480 × 480 box first.
  Font weights, regional variants and order differences affect these
  geometric proxies for aesthetics. Even one additional stroke can shift
  every later index. The same reference data can supply order, so the
  ordered reference score is a fit diagnostic, not an independent test.
- `test_order.py` checks hand-selected points on 趲 and 韊 (Noto: 回 and 國), component order
  in 龘, and matching on a synthetic crossing. These regression fixtures are
  independent of the cutter at runtime, but were selected during development.
- `raw_count`: visible cycle count before guide count correction. `glyph_iou`:
  area overlap of the final vector union with the original glyph.
  `coverage_method=raster` uses an independent 2048 × 2048 mask comparison
  when coincident curves make vector set operations unreliable.
- `continuity`: mean of `100 × largest_component_fraction ×
  exp(-2 × roughness - 3 × spur_fraction - 0.25 × extra_components)` on a
  512-pixel grid. Roughness is fractional perimeter lost under 2.5-pixel
  polygon simplification. Spur fraction is ink lost when opening with a
  disk of radius `clip(0.6 × area / perimeter, 2, 8)` pixels. These heuristics
  also penalize fine intentional brush tips. `contiguous_pct` is the share
  of strokes with exactly one connected region. One- or two-pixel fragments
  at sharp tips are checked against the vector path. A smooth but incorrectly
  assigned stroke can score well; inspect the review page alongside the CSV.
