"""Create the two frozen ML test sets from the held-out 30% of German Credit (real rows: human origin, no review gate).
  ml_credit_holdout : the untouched held-out rows
  ml_credit_drifted : the same rows with INJECTED covariate drift (age + 12 years, credit_amount x 1.8) to prove the PSI check bites"""
from __future__ import annotations

import os
import sys

from evalcore.store import Store
from evalcore.testset import Case, TestSet

from . import models
from .data import FEATURES

HOLDOUT, DRIFTED = "ml_credit_holdout", "ml_credit_drifted"


def build(drift: bool) -> TestSet:
    s = models.state()
    ts = TestSet(DRIFTED if drift else HOLDOUT)
    for k, i in enumerate(sorted(s["test_idx"]), 1):
        feats = {c: s["rows"][i][c] for c in FEATURES}
        if drift:
            feats["age"] = feats["age"] + 12
            feats["credit_amount"] = round(feats["credit_amount"] * 1.8)
        ts.add_case(Case(f"R{k:03d}", feats, {"label": int(s["y"][i]), "attrs": s["attrs"][i]}, origin="human"))
    ts.publish()
    return ts


def main() -> int:
    store = Store(os.getenv("EVAL_DB", "data/evalcore.db"))
    try:
        for drift in (False, True):
            name = DRIFTED if drift else HOLDOUT
            if store.latest_version(name) >= 1 and store.get_testset(name, 1).status == "published":
                print(f"{name} already published; skipping")
                continue
            ts = build(drift)
            store.save_testset(ts)
            print(f"published {name}@v{ts.version}: {len(ts.cases)} cases, checksum={ts.checksum}")
    except FileNotFoundError as e:
        print(f"[cannot seed] {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
