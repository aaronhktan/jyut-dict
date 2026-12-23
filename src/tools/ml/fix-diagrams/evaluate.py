"""Score cuts on previously unseen UKai drawings, independent of stroke IDs."""
import json

if __name__ == "__main__":
    from runtime import activate
    activate()

from traces import HERE, ROOT, MODEL, infer, ml, np
from train import drawings
import ukai


def score(expected, actual):
    def masks(ds):
        return [ml.frame_mask(ml.outline(d), (.5, 0, 0)) for d in ds]

    a, b = masks(expected), masks(actual)
    iou = np.array([[(x & y).sum()/max(1, (x | y).sum()) for y in b] for x in a])
    return iou[ml.linear_sum_assignment(-iou)]


def main():
    model = ml.lgb.Booster(model_file=str(MODEL))
    log = json.loads((HERE/"training.json").read_text())
    held = set(log["held"])
    if not held or held.intersection(log["training"]):
        raise SystemExit("Need a nonempty, disjoint holdout. Run train.py first.")
    results, edited = [], []
    with (ROOT/"reviewed/training/graphics-reviewed.txt").open() as stream:
        for row in map(json.loads, stream):
            char = row["character"]
            if char not in held:
                continue
            svg = ROOT/f"output/ukai/all/svg/U+{ord(char):04X}.svg"
            paths = [ml.outline(d) for d, _ in ml.read_svg(svg)]
            try:
                result = infer(paths, drawings(row), model, ukai)
                values = score(row["strokes"], [s["d"] for s in result["strokes"]])
            except (ValueError, ml.pathops.PathOpsError) as exc:
                print(char, exc)
                continue
            print(char, "mean %.3f, worst %.3f" % (values.mean(), values.min()))
            results.append(values)
            review = ROOT/f"reviewed/ukai/all/U+{ord(char):04X}.json"
            if json.loads(review.read_text()).get("cut"):
                edited.append(values)
    print(f"{len(results)}/{len(held)} fitted; {sum(v.min() >= .8 for v in results)} "
          "with every stroke IoU >= 0.8")
    if results:
        print("Mean matched stroke IoU on fitted characters: %.3f" % np.concatenate(results).mean())
    if edited:
        print(f"Of {len(edited)} fitted characters with cutting edits, "
              f"{sum(v.min() >= .8 for v in edited)} had every stroke IoU >= 0.8")


if __name__ == "__main__":
    main()
