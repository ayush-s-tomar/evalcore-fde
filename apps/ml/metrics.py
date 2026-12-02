"""All ML scores, computed in code with numpy. Bootstrap intervals are seeded, so they reproduce."""
from __future__ import annotations

import math

import numpy as np
from sklearn.metrics import roc_auc_score

MIN_GROUP = 30       # a group smaller than this is too small to compare: the fairness check says not applicable
MIN_POSITIVES = 10   # equal opportunity needs enough positives per group


def accuracy(y, p):
    return float(np.mean((p >= 0.5) == (y == 1)))


def f1(y, p):
    pred = p >= 0.5
    tp, fp, fn = np.sum(pred & (y == 1)), np.sum(pred & (y == 0)), np.sum(~pred & (y == 1))
    d = 2 * tp + fp + fn
    return float(2 * tp / d) if d else 0.0


def auc(y, p):
    return float(roc_auc_score(y, p)) if len(np.unique(y)) == 2 else float("nan")


def ece(y, p, bins=10):
    idx = np.clip(np.digitize(p, np.linspace(0, 1, bins + 1)[1:-1]), 0, bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(total)


def bootstrap(fn, arrays, seed, n_boot=500, min_n=30):
    """95% percentile interval, or None when the sample is too small to state one honestly."""
    n = len(arrays[0])
    if n < min_n:
        return None
    classes = np.unique(arrays[0]) if fn is auc else None
    if fn is auc and len(classes) != 2:
        return None
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        if fn is auc:
            # Preserve observed class counts: an ordinary bootstrap can omit
            # the minority class and silently discard undefined AUC samples.
            i = np.concatenate([
                rng.choice(np.flatnonzero(arrays[0] == cls), size=int(np.sum(arrays[0] == cls)), replace=True)
                for cls in classes
            ])
        else:
            i = rng.integers(0, n, n)
        v = fn(*[a[i] for a in arrays])
        if not math.isnan(v):
            vals.append(v)
    if len(vals) < 0.8 * n_boot:
        return None
    vals.sort()
    return (vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1])


def group_rates(pred, y, groups):
    out = {}
    for g in sorted(set(groups.tolist())):
        m = groups == g
        pos = m & (y == 1)
        out[g] = {"n": int(m.sum()), "n_pos": int(pos.sum()), "selection": float(pred[m].mean()),
                  "tpr": float(pred[pos].mean()) if pos.sum() else float("nan")}
    return out


def selection_ratio(pred, y, groups):
    r = [v["selection"] for v in group_rates(pred, y, groups).values() if v["n"] >= MIN_GROUP]
    if len(r) < 2 or max(r) == 0:
        return float("nan")
    return min(r) / max(r)


def equal_opportunity_gap(pred, y, groups):
    t = [v["tpr"] for v in group_rates(pred, y, groups).values() if v["n_pos"] >= MIN_POSITIVES]
    return (max(t) - min(t)) if len(t) >= 2 else float("nan")


def _prop(counts, eps=1e-4):
    tot = sum(counts) or 1
    return [max(c / tot, eps) for c in counts]


def psi_numeric(ref, new, bins=10):
    ref, new = np.asarray(ref, float), np.asarray(new, float)
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)[1:-1]))
    rc = np.bincount(np.searchsorted(edges, ref, side="right"), minlength=len(edges) + 1)
    nc = np.bincount(np.searchsorted(edges, new, side="right"), minlength=len(edges) + 1)
    return sum((a - b) * math.log(a / b) for a, b in zip(_prop(nc), _prop(rc)))


def psi_categorical(ref, new):
    cats = sorted(set(ref) | set(new))
    rc, nc = [list(ref).count(c) for c in cats], [list(new).count(c) for c in cats]
    return sum((a - b) * math.log(a / b) for a, b in zip(_prop(nc), _prop(rc)))
