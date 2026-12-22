"""Draw numbered stroke maps for quick visual review of the generated SVGs."""
import argparse
import csv
import inputs

import cv2
from defusedxml.ElementTree import parse
import numpy as np

import geometry as st



def numbered(svg):
    canvas = np.full((512, 512, 3), 255, np.uint8)
    labels = []
    root = parse(svg).getroot()
    scale = 512/max(map(float, root.get("viewBox").split()[2:]))
    for i, path in enumerate(root.findall('.//{*}path[@class="outline"]')):
        m = st.raster(st.outline(path.get("d")).transform(scale, 0, 0, scale, 0, 0))
        canvas[m > 0] = np.random.default_rng(i).integers(45, 220, 3)
        y, x = np.nonzero(m)
        score = np.hypot(y-y.mean(), x-x.mean())
        for a, b in labels:
            score += 130*((abs(x-a) < 27) & (abs(y-b) < 20))
        k = np.argmin(score)
        labels.append((int(x[k]), int(y[k])))
    for i, (x, y) in enumerate(labels):
        for col, width in [(255, 4), (0, 1)]:
            cv2.putText(canvas, str(i+1), (x-9, y+4), 0, .58, (col,)*3, width, cv2.LINE_AA)
    return canvas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chars", nargs="?", help="characters in desired sheet order")
    parser.add_argument("--all", action="store_true", help="read the whole-font export")
    parser.add_argument("--typeface", choices=inputs.FACES, default=inputs.DEFAULT)
    parser.add_argument("--lowest", choices=["continuity", "reference_iou", "mincho_iou",
                                             "mincho_shape_iou", "glyph_iou"])
    parser.add_argument("--limit", type=int, default=12)
    args = parser.parse_args()
    folder = inputs.output(args.typeface)
    if args.all:
        folder = folder/"all"
    if args.lowest and not args.chars:
        with (folder/"scores.csv").open(encoding="utf8") as src:
            rows = [r for r in csv.DictReader(src) if r.get(args.lowest)]
        rows.sort(key=lambda r: float(r[args.lowest]))
        chars = "".join(r["character"] for r in rows[:args.limit])
    else:
        chars = args.chars
    if not chars:
        parser.error("supply characters or choose a populated score with --lowest")
    print(chars)
    images = [numbered(folder/(f"svg/U+{ord(c):04X}.svg" if args.all else f"{c}.svg"))
              for c in chars]
    images.extend([np.full_like(images[0], 255)]*(-len(images) % 3))
    sheet = np.vstack([np.hstack(images[i:i+3]) for i in range(0, len(images), 3)])
    name = "numbered-"+args.lowest if args.lowest else "numbered"
    if not cv2.imwrite(str(folder/(name+".png")), sheet):
        raise SystemExit("Could not write review image")


if __name__ == "__main__":
    main()
