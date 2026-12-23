"""Retroactively smooth saved lasso polygons in ml/reviewed.

Applies the same Chaikin corner cutting as the browser to region parts and
polygon clips. Files are backed up before writing and marked with
``resmoothed`` so the operation is idempotent.

    python3 review/resmooth.py --dry-run
    python3 review/resmooth.py
"""
import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

ML = Path(__file__).resolve().parent.parent


def chaikin(points, rounds=2):
    points = [[float(p[0]), float(p[1])] for p in points]
    for _ in range(rounds):
        if len(points) < 4:
            break
        out = [points[0]]
        for a, b in zip(points, points[1:]):
            out.append([.75*a[0]+.25*b[0], .75*a[1]+.25*b[1]])
            out.append([.25*a[0]+.75*b[0], .25*a[1]+.75*b[1]])
        out.append(points[-1])
        points = out
    clean = []
    for point in points:
        if not clean or ((point[0]-clean[-1][0])**2+(point[1]-clean[-1][1])**2)**.5 >= 2:
            clean.append(point)
    return clean if len(clean) >= 3 else points


def resmooth(review, rounds):
    if review.get("resmoothed", 0) >= rounds:
        return 0
    count = 0
    for stroke in (review.get("cut") or {}).get("strokes") or []:
        for part in stroke.get("parts") or []:
            if part.get("kind") == "region" and len(part.get("points") or []) >= 3:
                part["points"] = chaikin(part["points"], rounds)
                count += 1
        clips = []
        for clip in stroke.get("clips") or []:
            if isinstance(clip, list) and clip and isinstance(clip[0], list):
                clips.append(chaikin(clip, rounds))
                count += 1
            else:
                clips.append(clip)
        if clips:
            stroke["clips"] = clips
    if count:
        review["resmoothed"] = rounds
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ML/"reviewed")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    files = sorted(args.root.glob("*/*/U+*.json"))
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    changed = polygons = 0
    for path in files:
        review = json.loads(path.read_text(encoding="utf8"))
        count = resmooth(review, args.rounds)
        if not count:
            continue
        changed += 1
        polygons += count
        if args.dry_run:
            continue
        backup = args.root/".resmoothed-backup"/stamp/path.relative_to(args.root)
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, backup)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(review, ensure_ascii=False, indent=1)+"\n", encoding="utf8")
        temporary.replace(path)
    print(f"{changed} files, {polygons} polygons"
          + (" (dry run)" if args.dry_run else f"; backup in {args.root/'.resmoothed-backup'/stamp}"))


if __name__ == "__main__":
    main()
