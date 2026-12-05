"""Evaluate a frozen v1 operating point on v2 without tuning or claiming independence.

python -m engine.benchmark_v2 --method tfidf
Ambiguous notifications stay in the grouping stream, but are masked only at scoring.
"""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from data.pipeline.build import current_release, sha

from . import features as F
from . import grouping as G
from . import metrics as M


def scorable_view(day, predictions):
    mask = day.scorable
    view = SimpleNamespace(
        n=int(mask.sum()),
        gold=day.gold[mask],
        apps=[app for app, keep in zip(day.apps, mask) if keep],
    )
    return view, np.asarray(predictions)[mask]


def summarize(days, predictions):
    views = [scorable_view(d, p) for d, p in zip(days, predictions)]
    scores = M.score([v for v, _ in views], [p for _, p in views])
    scores["observed_records"] = sum(d.n for d in days)
    scores["ambiguous_excluded"] = sum(int((~d.scorable).sum()) for d in days)
    scores["display_cards_including_ambiguous"] = sum(len(set(p)) for p in predictions)
    return scores


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=F.DATA / "v2")
    parser.add_argument(
        "--method", choices=["tfidf", "minilm", "mpnet"], default="tfidf"
    )
    parser.add_argument(
        "--output", type=Path, default=F.ROOT / "results" / "v2-benchmark.json"
    )
    args = parser.parse_args(argv)
    release = current_release(args.data_dir)
    raw = F.load_days(release)
    days, _ = F.build(raw)
    for day, matrix in zip(days, F.embed_all(raw, args.method)):
        day.set_embedding(matrix)
    config_file = F.ROOT / "results/config.json"
    cfg = json.loads(config_file.read_text())
    params = G.Params(**cfg["tuned"][args.method])
    output = {
        "dataset_manifest_sha256": sha((release / "manifest.json").read_bytes()),
        "configuration_sha256": sha(config_file.read_bytes()),
        "method": args.method,
        "parameters": params.as_dict(),
        "protocol": "Frozen v1 parameters. Synthetic development challenge, not an independent human-authored final test. No v2 tuning.",
        "scoring": "Ambiguous records participate in grouping, then are excluded from primary metrics. Card counts including ambiguity are reported separately.",
        "splits": {},
        "slices": {},
        "suites": {},
    }
    for split in ("train", "validation", "test"):
        subset = [d for d in days if d.meta["split"] == split]
        output["splits"][split] = {}
        predictions = {
            "flat": [G.flat(d) for d in subset],
            "by_app": [G.by_app(d) for d in subset],
            args.method: [G.online(d, params) for d in subset],
        }
        for method, pred in predictions.items():
            output["splits"][split][method] = summarize(subset, pred)
        for suite in ("isolated", "mixed"):
            indexes = [i for i, d in enumerate(subset) if d.meta["suite"] == suite]
            output["suites"][f"{split}/{suite}"] = {
                method: summarize(
                    [subset[i] for i in indexes], [pred[i] for i in indexes]
                )
                for method, pred in predictions.items()
            }
        for tag in sorted({tag for d in subset for tag in d.meta["tags"]}):
            indexes = [i for i, d in enumerate(subset) if tag in d.meta["tags"]]
            output["slices"][f"{split}/{tag}"] = summarize(
                [subset[i] for i in indexes],
                [predictions[args.method][i] for i in indexes],
            )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    print(f"Wrote {args.output}; no parameter tuning performed.")


if __name__ == "__main__":
    main()
