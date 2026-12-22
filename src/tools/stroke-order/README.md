# Stroke-order diagrams (Mincho)

Animate every Han character in the Jyut Dictionary by cutting GlyphWiki's
Mincho (KAGE) skeletons into ordered strokes.

The exporter takes the characters in the dictionary database, renders each one
with the KAGE engine, matches the resulting drawing segments against ordered
reference centerlines (Make Me a Hanzi / AnimCJK graphics), and writes one
animated SVG per character. Stroke order comes from the reference where it can
be matched and from GlyphWiki's own stroke-order data otherwise.

## Requirements

```sh
.venv/bin/pip install -r requirements.txt
```

Inputs live in `data/` and are downloaded on demand (or pass explicit paths):

| Input | Default | Used for |
|---|---|---|
| `--db` | `data/dict.db` | character inventory, from the portable release |
| `--csv` | `data/charcount.csv` | words.hk character frequencies (file names) |
| `--unihan` | `data/Unihan.zip` | stroke counts for the count-review report |
| `--order` | `data/order.tsv` | GlyphWiki stroke order |
| `--ids`, `--babelstone-ids` | `data/cjkvi/ids.txt`, `data/IDS.TXT` | component decomposition |
| `--hanzi`, `--hans`, `--hant`, `--ja`, `--ko` | `data/makemeahanzi/…`, `data/animCJK/…` | reference centerlines |
| `--dump`, `--versions`, `--engine` | `data/kage/…` | GlyphWiki dump and the local KAGE engine |

The KAGE engine is installed with `npm install @kurgm/kage-engine` under
`data/kage` when missing. License files for each input are bundled into the
export ZIP.

## Export

For the database checked into this repository:

```sh
.venv/bin/python dictionary.py --db ../desktop/resources/db/dict.db --download-only
.venv/bin/python dictionary.py --db ../desktop/resources/db/dict.db --offline
```

Without `--db` the portable release is downloaded and unpacked into
`data/dict.db`. `--offline` refuses to download anything. `-j` sets the number
of worker processes (default: available CPUs).

This writes `output/dictionary-mincho/` with one SVG per character and a ZIP
alongside it. Reports:

* `manifest.csv` - every character with its source, reference and order source.
* `inferred.csv` - characters whose stroke order came from GlyphWiki's
  skeleton instead of a matched reference.
* `count-review.csv` - characters whose stroke count differs from Unihan's.

Compatibility characters (those that are not NFC) are written under
`compatibility/U+XXXX/`.

## Verify

```sh
.venv/bin/python verify_dictionary.py --db ../desktop/resources/db/dict.db \
  output/dictionary-mincho.zip
```

This checks the archive against the database: every character is present, each
SVG has the manifest's stroke count with brush medians inside their outlines,
and the report CSVs agree with the manifest.

## How a character is cut

1. The KAGE engine renders the GlyphWiki Mincho glyph as drawing segments.
2. `mincho.match_reference` matches those segments to the ordered reference
   centerlines for the character (when a reference exists), keeping the
   reference's stroke order and grouping.
3. Unmatched glyphs fall back to `render_skeleton`, which joins the segments
   using GlyphWiki's stroke order.
4. `animate.animation` writes the timed SVG: the grey outline appears first,
   the brush follows the centerline, and the finished stroke stays black.

KAGE paths use a 1024-unit em with an ascent of 900, so coordinates are kept
in that frame (`y` may be negative for descenders). Reference graphics are
composed from IDS decompositions when a whole-character file is missing.

## Batch animation

`animate.py` can animate a character list directly from the reference
graphics, without KAGE:

```sh
.venv/bin/python animate.py ~/Downloads/charcount.csv -o output/animated
```

It writes one SVG per character plus a manifest, using component composition
for characters without a whole-character reference.
