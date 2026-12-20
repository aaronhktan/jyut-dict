# Split a Chinese glyph into SVG strokes

## Dictionary export

Run `.venv/bin/python dictionary.py` from `src/tools` with the local checkouts
and data below. The database is opened read-only. Output is in
`output/dictionary/` and `output/dictionary.zip`, separate from the earlier CSV
export. The scan includes both headword forms, both example forms, definitions
and translations. It selects individual Han code points through Unicode 17,
including radicals, compatibility ideographs, CJK strokes and 〇. The count in
each filename comes from `charcount.csv`; `0` means absent from that list.
Canonically equivalent names can collide on macOS, so compatibility characters
that normalize to other code points get their own `compatibility/U+…/` folders.
Run `.venv/bin/python verify_dictionary.py` to compare the archive against the
database, font and reference coverage and check stroke geometry.

* `manifest.csv` lists all files, their first database table and their source.
* `missing-ukai.csv` lists exact code points without a nonempty `glyph` outline
  in `ar-pl-ukai-cn.svg`. Presence in UKai is checked independently of rendering.
* `inferred.csv` lists every character without an exact Make Me a Hanzi or
  AnimCJK graphics record, including those borrowing a normalized form.
* `count-review.csv` flags discrepancies against Unihan `kTotalStrokes`.
  Regional variants can legitimately have different counts. Equal counts do
  not guarantee the order, segmentation or shape is correct.

The exporter prefers intact graphics records. It also checks AnimCJK Korean
data. For uncovered characters it first tries normalized forms and fitted
components. For difficult layouts and unavailable parts, `kage.cjs` renders
GlyphWiki skeletons in a Mincho style. The exporter estimates pen turns from
touching endpoints, using reference counts where available. When the five
stroke categories match the published sequence as a multiset, it orders them
accordingly, preserving relative order within each category. Other skeletons
retain construction order. Review inferred results before teaching from them.

The data cache is under `output/` and can be recreated with Node.js, npm
and these commands (upstream changes may affect results):

```sh
mkdir -p output/kage
curl -fsSL https://glyphwiki.org/dump.tar.gz -o output/kage/dump.tar.gz
tar -xzf output/kage/dump.tar.gz -C output/kage dump_newest_only.txt dump_all_versions.txt LICENSE.txt
npm install --prefix output/kage --ignore-scripts @kurgm/kage-engine@0.7.0
curl -fsSL https://www.unicode.org/Public/17.0.0/ucd/Unihan.zip -o output/Unihan.zip
curl -fsSL https://www.babelstone.co.uk/CJK/IDS.TXT -o output/IDS.TXT
curl -fsSL https://raw.githubusercontent.com/takushun-wu/han-ideographs-stroke-order/main/order.tsv -o output/order.tsv
curl -fsSL https://raw.githubusercontent.com/takushun-wu/han-ideographs-stroke-order/main/LICENSE -o output/order-LICENSE.txt
```

Keep the sibling `unihan-database` checkout for its Unicode license. Sources
include CJKVI/CHISE and Andrew West's BabelStone IDS, the GlyphWiki Project,
Unicode 17 Unihan and takushun-wu's stroke categories. Distribute the included
licenses with the diagrams.

## Animated export from words.hk frequency data

After installing the requirements below, run:

```sh
.venv/bin/python animate.py ~/Downloads/charcount.csv -o output/animated
```

The first row is the source URL. Each subsequent Han ideograph, CJK or
Kangxi radical, and 〇 gets a `{character}-{frequency}.svg` file. The
frequency is the raw count. Each SVG plays once when opened in a browser;
reload to replay. The grey outlines become black as each blue brush finishes.
Open the files separately or embed as images so their local IDs stay scoped.

The exporter reads the sibling Make Me a Hanzi and AnimCJK checkouts, plus
the CJKVI/CHISE decomposition table at
`../jyut-dict-character-strokes/tools/stroke_order/ids.txt` relative to the
repository root. Override the latter with `--ids PATH`.

`manifest.csv` records the source, count and reference for each character.
The exporter prefers complete outline/median pairs in Make Me a Hanzi, then
AnimCJK's Chinese and Japanese datasets. It reorders the Japanese data for
黌 and 糴 to follow the corresponding Make Me a Hanzi components. Other
Japanese entries may follow Japanese conventions. Compatibility characters
use their NFKC reference but retain the original title and filename.
Entries marked `components` use fitted parts and approximate layouts. Review
these and regional variants before treating the set as a handwriting standard.
Keep the accompanying Arphic license and attribution with the SVGs.

## Single glyph segmentation

Run from `src/tools` with Python 3.11+:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python strokes.py -c 木 -o output/木.svg
.venv/bin/python strokes.py -c 鬱 --color -o output/鬱-color.svg
.venv/bin/python -m unittest -v
```

The default input is `fonts-arphic-ukai/svg/ar-pl-ukai-cn.svg`. The script
looks for that checkout, `makemeahanzi`, and `animCJK` beside this repository.
To use your own filled outline:

```sh
.venv/bin/python strokes.py glyph.svg -c 永 -o output/永.svg
.venv/bin/python strokes.py U+6C38.svg --color -o output/永-color.svg
```

Use one character per file. `永.svg` and `U+6C38.svg` identify the character
automatically. Other names need `-c`; the script does no OCR. Standalone
inputs should contain plain filled paths, optionally grouped and transformed.
Expand text, strokes, CSS, clips and `<use>` elements to outlines first.
The script treats all input paths as ink. Put holes in the same compound
path as the outer contour. SVG fonts need a `font-face` and `glyph` entries.

Output is a static SVG with one filled path per stroke in writing order,
identified by `stroke-1`, `stroke-2`, etc. Crossings can belong to both
strokes. Omit `-o` to write SVG to stdout. `--color` helps inspect the cuts.

## How it works

The script tries Make Me a Hanzi `graphics.txt` and AnimCJK
`graphicsZhHans.txt` and `graphicsZhHant.txt`. It fits each candidate to the
input bounds, then uses optical flow to align the reference strokes to the
rendered glyph. It selects the highest silhouette intersection over union
(`data-iou`), so the selected writing order can vary by character. To force a
particular convention, supply `--graphics /path/to/graphicsZhHant.txt` or
another graphics file. Repeat the flag to compare multiple files.

Matching uses a 512 × 512 grid. Each reference stroke keeps its overlapping
regions, and unmatched ink goes to the nearest stroke. The resulting polygons
cut the original vector outline with Skia PathOps. This preserves exterior
curves while internal cuts are approximate. No model training is required.

**Review the result.** A high template IoU indicates similar silhouettes.
It cannot verify stroke order, hidden edges at intersections, or the correct
assignment of every part. Differences in regional forms, font style, or
stroke count can cause misplaced cuts or disconnected pieces.

## Characters without a template

Supply rough centerlines as a JSON array in writing order. Each entry is
a polyline of `[x, y]` points in the input viewBox, with y increasing down.
For example, for a 十 spanning a 100 × 100 viewBox, save as `guides.json`:

```json
[
  [[5, 45], [95, 45]],
  [[50, 5], [50, 95]]
]
```

```sh
.venv/bin/python strokes.py 十.svg --guides guides.json --color -o output/check.svg
```

This bypasses template matching. The script estimates each stroke's width
from the ink along its guide. Add points along bends and hooks. For a font
glyph the y coordinate is `ascent - font_y`.

Before distributing results, review the licenses of the input font and the
stroke data used. The selected reference is recorded in `data-source`.
