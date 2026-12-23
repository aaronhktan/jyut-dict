"""One review request on stdin; no files are changed."""
import json
import sys

from traces import MODEL, infer, ml
import noto
import ukai


def main():
    request = json.load(sys.stdin)
    model = ml.lgb.Booster(model_file=str(MODEL))
    paths = [ml.outline(d) for d in request["paths"]]
    face = {"ukai": ukai, "noto-sans-tc": noto}[request["typeface"]]
    try:
        result = infer(paths, request["pens"], model, face)
    except (ValueError, TypeError, OverflowError, ml.pathops.PathOpsError) as exc:
        sys.exit(f"Could not fit the drawings: {exc}")
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
