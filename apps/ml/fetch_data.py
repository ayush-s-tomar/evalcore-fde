"""One-off download of the public German Credit dataset (OpenML 'credit-g' = UCI Statlog) into the repo.
Run locally once:  pip install pandas ; python -m apps.ml.fetch_data   then commit apps/ml/datasets/german_credit.csv"""
from __future__ import annotations

import sys

from .data import CAT, DEFAULT_PATH, NUM


def main() -> int:
    try:
        import pandas  # noqa: F401
        from sklearn.datasets import fetch_openml
    except ImportError:
        print("Needs pandas for this one-off download:  pip install pandas")
        return 1
    ds = fetch_openml("credit-g", version=1, as_frame=True)
    df = ds.frame
    need = set(NUM + CAT + ["personal_status", "class"])
    if need - set(df.columns):
        print(f"Unexpected columns. Missing: {sorted(need - set(df.columns))}. Found: {list(df.columns)}")
        return 1
    DEFAULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(DEFAULT_PATH, index=False)
    print(f"saved {len(df)} rows to {DEFAULT_PATH}")
    print(df["class"].value_counts().to_string())
    print("Next: git add apps/ml/datasets/german_credit.csv   (Render needs it)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
