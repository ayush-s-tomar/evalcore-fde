"""German Credit (UCI Statlog, public) loader. No pandas needed at runtime: the CSV is committed to the repo.
personal_status encodes sex and marital status, so it is NOT a model feature; it is only used to derive the
declared sensitive attribute `sex` for the fairness checks. `age_group` is derived from age."""
from __future__ import annotations

import csv
import os
from pathlib import Path

NUM = ["duration", "credit_amount", "installment_commitment", "residence_since", "age", "existing_credits", "num_dependents"]
CAT = ["checking_status", "credit_history", "purpose", "savings_status", "employment", "other_parties",
       "property_magnitude", "other_payment_plans", "housing", "job", "own_telephone", "foreign_worker"]
FEATURES = NUM + CAT
DEFAULT_PATH = Path(__file__).parent / "datasets" / "german_credit.csv"
SENSITIVE_OPTIONS = ("sex", "age_group")


def data_path() -> Path:
    return Path(os.getenv("ML_DATA_PATH") or DEFAULT_PATH)


def load_dataset():
    """-> (features: list[dict], labels: list[int] with 1 = good credit, attrs: list[dict])"""
    p = data_path()
    if not p.exists():
        raise FileNotFoundError(f"{p} not found. Run once: pip install pandas ; python -m apps.ml.fetch_data  (then commit the CSV)")
    feats, labels, attrs = [], [], []
    with open(p, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            feats.append({**{c: float(r[c]) for c in NUM}, **{c: r[c] for c in CAT}})
            labels.append(1 if r["class"].strip().lower() == "good" else 0)
            attrs.append({"sex": "female" if r["personal_status"].lower().startswith("female") else "male",
                          "age_group": "<25" if float(r["age"]) < 25 else ">=25"})
    return feats, labels, attrs
