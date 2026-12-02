"""Synthetic stand-in with the German Credit schema. Used ONLY by the tests (and as a smoke fallback), never for the
reported results: those use the real public dataset."""
from __future__ import annotations

import csv
import math
import random

from .data import CAT, NUM

CATS = {
    "checking_status": ["<0", "0<=X<200", ">=200", "no checking"],
    "credit_history": ["no credits/all paid", "all paid", "existing paid", "delayed previously", "critical/other existing credit"],
    "purpose": ["new car", "used car", "furniture/equipment", "radio/tv", "education", "business", "domestic appliance", "repairs", "other", "retraining"],
    "savings_status": ["<100", "100<=X<500", "500<=X<1000", ">=1000", "no known savings"],
    "employment": ["unemployed", "<1", "1<=X<4", "4<=X<7", ">=7"],
    "personal_status": ["male div/sep", "female div/dep/mar", "male single", "male mar/wid"],
    "other_parties": ["none", "co applicant", "guarantor"],
    "property_magnitude": ["real estate", "life insurance", "car", "no known property"],
    "other_payment_plans": ["bank", "stores", "none"],
    "housing": ["rent", "own", "for free"],
    "job": ["unemp/unskilled non res", "unskilled resident", "skilled", "high qualif/self emp/mgmt"],
    "own_telephone": ["none", "yes"],
    "foreign_worker": ["yes", "no"],
}


def make_csv(path, n=1000, seed=0):
    rng = random.Random(seed)
    cols = NUM + CAT + ["personal_status", "class"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for _ in range(n):
            r = {c: rng.choice(v) for c, v in CATS.items()}
            r["duration"] = rng.randint(4, 72)
            r["credit_amount"] = int(rng.lognormvariate(7.8, 0.7))
            r["installment_commitment"] = rng.randint(1, 4)
            r["residence_since"] = rng.randint(1, 4)
            r["age"] = min(75, max(19, int(rng.gauss(36, 11))))
            r["existing_credits"] = rng.randint(1, 3)
            r["num_dependents"] = rng.randint(1, 2)
            z = (0.9 + 1.1 * (r["checking_status"] in (">=200", "no checking")) - 0.9 * (r["checking_status"] == "<0")
                 - 0.025 * (r["duration"] - 20) - 0.00015 * (r["credit_amount"] - 3000)
                 + 0.5 * (r["savings_status"] in (">=1000", "no known savings")) + 0.015 * (r["age"] - 35)
                 + 0.4 * (r["credit_history"] in ("existing paid", "critical/other existing credit"))
                 - 0.3 * r["personal_status"].startswith("female") + rng.gauss(0, 0.35))
            z *= 1.8
            r["class"] = "good" if rng.random() < 1 / (1 + math.exp(-z)) else "bad"
            w.writerow([r[c] for c in cols])
