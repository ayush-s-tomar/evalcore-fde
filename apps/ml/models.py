"""Three classifiers trained on the same split, in pure numpy + scikit-learn (no pandas). Trained lazily and
deterministically (seed 7), so nothing pickled has to match between machines.
  logreg : logistic regression (the intended good model)
  forest : random forest (strong but usually less well calibrated)
  tree   : unpruned decision tree (deliberately overfit weak baseline)"""
from __future__ import annotations

import threading

import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

from .data import CAT, FEATURES, NUM, load_dataset

SEED = 7
MODEL_NAMES = ("logreg", "forest", "tree")


class Featurizer:
    def fit(self, rows):
        a = np.array([[r[c] for c in NUM] for r in rows], dtype=float)
        self.mu, self.sd = a.mean(0), a.std(0) + 1e-9
        self.vocab = {c: sorted({r[c] for r in rows}) for c in CAT}
        return self

    def transform(self, rows):
        num = (np.array([[r[c] for c in NUM] for r in rows], dtype=float) - self.mu) / self.sd
        cats = [np.array([[1.0 if r[c] == v else 0.0 for v in self.vocab[c]] for r in rows]) for c in CAT]
        return np.hstack([num] + cats)


_lock = threading.Lock()
_state = None


def reset():
    global _state
    _state = None


def state():
    global _state
    with _lock:
        if _state is None:
            rows, y, attrs = load_dataset()
            idx = np.arange(len(rows))
            tr, te = train_test_split(idx, test_size=0.3, stratify=y, random_state=SEED)
            fz = Featurizer().fit([rows[i] for i in tr])
            Xtr, ytr = fz.transform([rows[i] for i in tr]), np.array([y[i] for i in tr])
            clfs = {
                "logreg": LogisticRegression(max_iter=3000, C=0.5, random_state=SEED),
                "forest": RandomForestClassifier(n_estimators=200, max_depth=8, min_samples_leaf=3, random_state=SEED, n_jobs=1),
                "tree": DecisionTreeClassifier(random_state=SEED),
            }
            for c in clfs.values():
                c.fit(Xtr, ytr)
            _state = {"fz": fz, "clfs": clfs, "rows": rows, "y": y, "attrs": attrs,
                      "train_idx": tr.tolist(), "test_idx": te.tolist()}
        return _state


def predict_proba(name: str, rows: list[dict]) -> list[float]:
    if name not in MODEL_NAMES:
        raise KeyError(f"unknown model '{name}'. Available: {list(MODEL_NAMES)}")
    s = state()
    missing = [c for c in FEATURES if any(c not in r for r in rows)]
    if missing:
        raise ValueError(f"missing features: {missing}")
    return [float(p) for p in s["clfs"][name].predict_proba(s["fz"].transform(rows))[:, 1]]


def describe(name: str) -> dict:
    s = state()
    return {"model": name, "sklearn": sklearn.__version__, "train_rows": len(s["train_idx"]), "seed": SEED,
            "features": len(FEATURES), "excluded_feature": "personal_status (encodes sex)"}


def train_reference() -> dict:
    """Training-set feature columns, the reference for the drift (PSI) check."""
    s = state()
    return {c: [s["rows"][i][c] for i in s["train_idx"]] for c in FEATURES}
