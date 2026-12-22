# Split a Chinese glyph into SVG strokes

## Dictionary export

Run from `src/tools/stroke-order` with Python 3.11+, Node.js and npm.
The examples use a local `.venv`; use `../.venv/bin/python` if the
environment is in `src/tools`:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python dictionary.py
```

The first run downloads missing inputs into `data/`, extracts the database
from the Jyut Dictionary 4.25.0623 portable release and installs KAGE 0.7.0
under `data/kage/`. Allow several GB for downloads, extracted files and SVGs.
Subsequent runs reuse these files. The database is opened read-only. Output is in
`output/dictionary-ukai/` and `output/dictionary-ukai.zip`, separate from the earlier CSV
export. The scan includes both headword forms, both example forms, definitions
and translations. It selects individual Han code points through Unicode 17,
including radicals, compatibility ideographs, CJK strokes and 〇. The count in
each filename comes from `charcount.csv`; `0` means absent from that list.
Canonically equivalent names can collide on macOS, so compatibility characters
that normalize to other code points get their own `compatibility/U+…/` folders.
Run `.venv/bin/python verify_dictionary.py` to compare the archive against the
database, font and reference coverage and check stroke geometry.

To render every character with GlyphWiki's KAGE Mincho outlines, run:

```sh
.venv/bin/python dictionary.py --typeface mincho
.venv/bin/python verify_dictionary.py output/dictionary-mincho.zip
```

This writes `output/dictionary-mincho/` and `output/dictionary-mincho.zip`.
Use `-o PATH` to override the destination and `-j N` / `--processes N` to
run stroke cutting and animation in parallel (the default uses the number of
available CPUs). The default `--typeface ukai`
cuts each animation's strokes from the corresponding AR PL UKai CN glyph
in `data/ar-pl-ukai-cn.svg` (override with `--font PATH`). Reference graphics,
fitted components and GlyphWiki skeletons guide stroke order and segmentation
only. Characters missing from the font are skipped and listed in `missing-ukai.csv`.
When disconnected regions in the font and guides match one-to-one, the
exporter aligns and cuts each region separately. For example, the three
strokes of 口 in 㗅 stay inside its own outline. The matcher can also handle
one stroke joined in only one of the two sources, such as the final hook in
㝃 or the dot of 广 in 䆲. Ambiguous layouts use whole-character alignment.

The UKai exporter first partitions the font outline into perimeter arcs at
its junctions and reconstructs each stroke from those original arcs, bridging
crossings inside the glyph. Valid reconstructions have
`data-method="perimeter"`. Pass `--endcaps` to give small terminal gaps a
rounded cubic cap that follows the contour tangents (matching Make Me a
Hanzi's bridge caps); by default they use the original straight/quadratic
bridges so caps cannot protrude into neighboring strokes. When an assignment
is ambiguous, the exporter retries with stronger outward contour corners and
smooth component-guide registration before falling back to the inferred
template cut. Each stroke is also compared with its guide's expected share of
the ink: a stroke holding under 20% of it (a sliver or a lost stroke) triggers
the same retries, and under 10% the reconstruction is rejected in favour of the
template cut. A stroke whose outline encloses a counter (such as 〇) is joined
through a zero-width bridge so it remains a single contour. Template fallback
ranks up to three cuts (matched ink regions, grouped ink bodies, and one
registered cut of the whole glyph) by broken strokes, slivers and rasterized
coverage, and only ever returns strokes that are each one filled contour; it
reassigns detached fragments to adjacent strokes and refits collapsed brush
paths. `ukai.py` also records reviewed junctions
and pen paths for 㕭, 䆐, 乮, 乗, 䶉 and 䴴, applied when automatic contour
assignment is uncertain or the font version lacks matching vertices; these
SVGs have `data-method="reviewed"`. The UKai animation sizes each brush from
the distance between its pen path and outline, including the end caps.
Mincho uses `--font` for the coverage comparison only.

### Kangxi radical guide prototype

`components.py` explores another guide source: for a Kangxi radical in
`U+2F00–2FD5` it cuts the corresponding UKai radical glyph using predefined
reference geometry (with a small guessed fallback), normalizes those cuts, and
applies the geometry to matching IDS components in a character template. The
final outlines still always come from the target UKai glyph; the radical cuts
only guide ownership/order. Try it with:

```sh
../.venv/bin/python components.py -c 林
```

The same templates can drive the dictionary export with `--component-guides`:

```sh
../.venv/bin/python dictionary.py --db ../../desktop/resources/db/dict.db \
  --component-guides -o output/dictionary-ukai-components
```

A character uses the radical template when no reference cut exists or the
reference is itself inferred (`components` / `GlyphWiki (inferred)`); an
accurate whole-character reference is kept. The template must also have the
same stroke count as the reference. Unihan stroke counts are not trusted for
this because they can be off by one from the glyph. Measured over the full
dictionary, this keeps every gross sliver out and reduces the number of
largest-file characters whose smallest stroke is under 20% of its guide's
expected ink (32 to 26), while a wholesale replacement is much worse (202
such characters, including 糴 and 盞 whose accurate references it discards).

### Noto Sans TC Regular

Place the SVG font in `data/noto-sans-tc-regular.svg` or pass `--font PATH`.
For the database checked into this repository:

```sh
../.venv/bin/python dictionary.py --typeface noto-sans-tc --db ../../desktop/resources/db/dict.db
../.venv/bin/python verify_dictionary.py output/dictionary-noto-sans-tc.zip \
  --db ../../desktop/resources/db/dict.db --offline
```

This writes animated SVGs in `output/dictionary-noto-sans-tc/` and a ZIP
alongside it. Characters without a Noto outline appear in
`missing-noto-sans-tc.csv` and are skipped. The exporter downloads the
font license to `data/NotoSansTC-OFL.txt` if missing and includes it in the ZIP.

`data-method="contours"` preserves the font's overlapping contours and
their original stroke ends. Joined frames such as 口 are split into overlapping
bars with flat ends. Ordered centerlines from the reference datasets or
GlyphWiki guide the grouping of pieces into strokes. `data-method="template"`
indicates a fallback to template cutting for a fused or incompatible outline.
The manifest records `order_source`; all Noto stroke assignments are inferred.
Inspect `count-review.csv` and regional variants before relying on the order.

### Export reports

* `manifest.csv` lists all files, their first database table, the outline
  `source` and the separate `order_source`.
* `missing-ukai.csv` lists exact code points without a nonempty `glyph` outline
  in `ar-pl-ukai-cn.svg`.
* `inferred.csv` lists characters whose strokes were inferred. Reviewed UKai
  cuts are excluded.
* `count-review.csv` flags discrepancies against Unihan `kTotalStrokes`.
  Regional variants can legitimately have different counts. Equal counts do
  not guarantee the order, segmentation or shape is correct.

In Mincho mode the exporter uses the same ordered centerlines as the default
export, including composed characters. It compares the position, direction
and shape of each guide with paths of up to four connected GlyphWiki segments.
Segments can be joined even when separate in construction order, as in the
last stroke of 佢. The animation uses only GlyphWiki polygons and centerlines.
`order_source` in the Mincho CSVs identifies the guide source. `skeleton`
means no guide was available or the bounded search found no close match using
every segment exactly once. Those characters use the skeleton rules below.
Matching is approximate, especially when regional forms differ.

For stroke guides the default exporter prefers intact graphics records. It also checks AnimCJK Korean
data. For uncovered characters it first tries normalized forms and fitted
components. For difficult layouts and unavailable parts, a small JavaScript
renderer embedded in `dictionary.py` renders GlyphWiki skeletons in a Mincho
style using the installed KAGE engine. The exporter estimates pen turns from
touching endpoints, using reference counts where available. When the five
stroke categories match the published sequence as a multiset, it orders them
accordingly, preserving relative order within each category. Other skeletons
retain construction order. Review inferred results before teaching from them.

### Input and output paths

Use `--data DIR` (`--cache DIR` is an alias) for the input directory and
`-o DIR` for the exact export directory. The ZIP is created alongside it.
Paths are relative to the working directory unless absolute. `--download-only`
prepares the data without exporting. `--offline` disables all downloads and
npm installation. A supplied file must already exist; it takes precedence
over the data directory and is never downloaded or overwritten.

The current desktop database can contain more characters than the portable
release. To use it and the same inputs for verification:

```sh
.venv/bin/python dictionary.py --db ../desktop/resources/db/dict.db --download-only
.venv/bin/python dictionary.py --db ../desktop/resources/db/dict.db --offline \
  --typeface mincho -o output/desktop-mincho
.venv/bin/python verify_dictionary.py --db ../desktop/resources/db/dict.db \
  --offline output/desktop-mincho.zip
```

Run `dictionary.py --help` for each default path. Overrides include:

* `--db`, `--csv`, `--font`: dictionary SQLite database, words.hk character
  frequencies and UKai SVG font.
* `--hanzi`, `--hans`, `--hant`, `--ja`, `--ko`: Make Me a Hanzi graphics
  and AnimCJK simplified Chinese, traditional Chinese, Japanese and Korean graphics.
* `--ids`, `--babelstone-ids`, `--unihan`, `--order`: CJKVI/CHISE and
  BabelStone decomposition files, Unihan ZIP and stroke category TSV.
* `--dump`, `--versions`, `--engine`: current and historical GlyphWiki text
  dumps and the local `@kurgm/kage-engine` package directory or JS entry file.
* `--arphic-license`, `--anim-license`, `--glyphwiki-license`,
  `--unicode-license`, `--order-license`: licenses distributed with the diagrams.

Keep the same inputs for reproducible results. Some upstream datasets change
over time. The verifier accepts the same input flags and reads only the files
needed for its checks.

## Animate a single character

```sh
.venv/bin/python animate.py -c 啱 -o output/animated/啱.svg
.venv/bin/python animate.py -c U+6728 -o output/animated/木.svg
.venv/bin/python animate.py -c 啱 --typeface noto-sans-tc -o output/animated/啱-noto.svg
.venv/bin/python animate.py -c 木 --typeface mincho -o output/animated/木-mincho.svg
```

Open the SVG in a browser and reload to replay. Omit `-o` to write SVG to
stdout. No frequency CSV is needed. This mode runs `strokes.py`'s segmentation
and uses its ordered outlines, including component guesses. The blue
brush follows the selected template's centerlines mapped onto the glyph.
Use `--ids`, `--graphics` or `--guides` as for single glyph segmentation
below. Custom graphics files need a `medians` entry for each stroke.

Both single-character tools default to UKai and accept `--font PATH` for
an SVG font. `--typeface noto-sans-tc` selects the Noto font and contour
matching. `--typeface mincho` uses GlyphWiki skeletons and requires the local
KAGE files, Node.js, `Unihan.zip` and `order.tsv` from the dictionary setup.
Mincho has its own outlines and guides; omit `--font` and `--guides`.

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

Run from `src/tools/stroke-order` with Python 3.11+:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python strokes.py -c 木 -o output/木.svg
.venv/bin/python strokes.py -c 鬱 --color -o output/鬱-color.svg
.venv/bin/python strokes.py -c 漢 --typeface noto-sans-tc --color -o output/漢-noto.svg
.venv/bin/python strokes.py -c 啱 --typeface mincho --color -o output/啱-mincho.svg
.venv/bin/python -m unittest -v
```

The default input is `fonts-arphic-ukai/svg/ar-pl-ukai-cn.svg`. The script
looks for that checkout, `makemeahanzi`, and `animCJK` beside this repository.
Missing files default to the corresponding downloads in `src/tools/stroke-order/data/`.
If UKai has no outline for the character, the script reports the character
and code point on stderr and exits with status 1 before writing any output.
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

Matching uses a 512 × 512 grid. If the fitted reference strokes reproduce the
input silhouette exactly, the script keeps their original vector outlines.
Otherwise it matches shared reference endpoints to contour vertices in the
input. It follows the input curves between junctions and fits the reference's
hidden edges and Bézier caps between the matching corners. For overlapping
KAGE polygons it finds the crossing points on the combined outline first.
Both strokes can retain ink at a crossing. At ambiguous joins and for manual
guides, it fits smooth quadratic curves to the boundaries between nearby
strokes. Skia PathOps clips these regions to the original font outline.

**Review the result.** A high template IoU indicates similar silhouettes.
It cannot verify stroke order, hidden edges at intersections, or the correct
assignment of every part. Differences in regional forms, font style, or
stroke count can cause misplaced cuts or disconnected pieces.

## Characters without a template

If no whole-character template matches, the script tries to build one from
ordered component strokes. It looks for `data/cjkvi/ids.txt`, then
`data/IDS.TXT`, then the animation tool's IDS checkout. Use `--ids PATH`
to select a specific decomposition file. These inputs are read locally.

```sh
.venv/bin/python strokes.py -c 啱 --color -o output/啱.svg
```

For 啱, `⿰口岩` places the three strokes of 口 before the eight of 岩.
The script logs the guess and records `data-source="components"` and
`data-decomposition="⿰口岩"` in the SVG. Layout and order are approximate.

For unsupported layouts, missing parts, or corrections, supply rough
centerlines as a JSON array in writing order. Each entry is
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
