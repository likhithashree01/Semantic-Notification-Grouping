"""Build version 2 data without overwriting the version 1 benchmark.

python -m data.generate
python -m data.generate --check
python -m data.legacy  # reproduce the published version 1 baseline
"""

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.pipeline.build import build, current_release, publish
from data.pipeline.schema import DataError

ROOT = Path(__file__).resolve().parent


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "catalog")
    parser.add_argument("--output", type=Path, default=ROOT / "v2")
    parser.add_argument("--seed", type=int, default=518)
    parser.add_argument("--variants", type=int, default=3)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify the current release without writing anything",
    )
    args = parser.parse_args(argv)
    try:
        path = (
            current_release(args.output)
            if args.check
            else publish(build(args.catalog, args.seed, args.variants), args.output)
        )
    except (DataError, OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"Dataset error: {exc}\n")
    print(f"{'Verified' if args.check else 'Built'}: {path}")
    print("Synthetic challenge data; independent human label review remains required.")
    return path


if __name__ == "__main__":
    main()
