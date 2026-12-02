"""Option C plugin: classic ML. Connector (calls the prediction endpoint) + run-level checks + thresholds.
Nothing in evalcore/ is touched. Scores are computed in code; there is no LLM in this option."""
from __future__ import annotations

import math

import httpx
import numpy as np

from evalcore.checks import CaseCheck, RunCheck
from evalcore.connector import Connector, Response
from evalcore.plugins import AppPlugin, register
from evalcore.verdict import Verdict

from . import metrics as M
from . import models
from .data import CAT, NUM, SENSITIVE_OPTIONS

DI_BAR, EO_BAR = 0.80, 0.15   # bars used only to raise the low-confidence flag; the verdict itself comes from thresholds


class MLConnector(Connector):
    name = "ml_credit"

    def __init__(self, model="logreg", sensitive="", url="", client=None):
        self.model, self.sensitive, self.url = str(model), str(sensitive or ""), str(url or "").rstrip("/")
        self.client = client or (httpx.Client(timeout=30) if self.url else None)
        if self.model not in models.MODEL_NAMES:
            raise ValueError(f"unknown model '{self.model}'. Available: {list(models.MODEL_NAMES)}")

    def describe(self):
        d = {"name": self.name, "model": self.model, "sensitive_attribute": self.sensitive or "none declared",
             "endpoint": f"{self.url}/ml/predict/{self.model}" if self.url else "in-process (same code as /ml/predict)"}
        try:
            d.update({k: v for k, v in models.describe(self.model).items() if k != "model"})
        except FileNotFoundError:
            pass
        return d

    def _proba(self, features):
        if not self.url:
            return models.predict_proba(self.model, [features])[0]
        for attempt in range(3):
            r = self.client.post(f"{self.url}/ml/predict/{self.model}", json={"rows": [features]})
            if r.status_code >= 500 and attempt < 2:
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"endpoint {r.status_code}: {r.text[:200]}")
            return float(r.json()["proba"][0])

    def invoke(self, case):
        p = self._proba(case.input)
        return Response(output={"proba": p, "pred": int(p >= 0.5), "model": self.model, "sensitive": self.sensitive})


class PredictionValid(CaseCheck):
    name = "prediction_valid"

    def run(self, case, response):
        ev = f"results/{case.id}/response/output/proba"
        p = response.output.get("proba")
        if isinstance(p, float) and math.isfinite(p) and 0.0 <= p <= 1.0:
            return Verdict.passed(self.name, f"probability {p:.3f}", ev)
        return Verdict.failed(self.name, f"invalid probability: {p!r}", ev)


def _measured(name, reason, value, ci, evidence="run_verdicts"):
    value = float(value)
    bounds = tuple(float(x) for x in ci) if ci else None
    if not math.isfinite(value) or (bounds and not all(math.isfinite(x) for x in bounds)):
        return Verdict.error(name, f"non-finite metric result; refusing to report or certify it: {reason}", evidence)
    return Verdict.passed(name, reason, evidence, value=value, ci=bounds)


class MLMetrics(RunCheck):
    """AUC, F1, accuracy (95% bootstrap CI), calibration (ECE), fairness (declared attribute only) and drift (PSI)."""
    name = "ml_metrics"
    ALL = ["auc", "f1", "accuracy", "ece", "fairness_selection_ratio", "fairness_equal_opportunity_gap", "drift_psi"]

    def run(self, cases, responses, seed):
        if not cases:
            return [Verdict.error(n, "cannot compute ML metrics for an empty test set", "run_verdicts") for n in self.ALL]
        bad = [c.id for c in cases if responses[c.id].error]
        if bad:
            return [Verdict.error(n, f"{len(bad)} of {len(cases)} predictions failed (first: {bad[0]}), so this metric was not computed",
                                  f"results/{bad[0]}/response/error") for n in self.ALL]
        cases = sorted(cases, key=lambda c: c.id)
        y = np.array([c.expected["label"] for c in cases])
        p = np.array([responses[c.id].output["proba"] for c in cases])
        if not np.all(np.isfinite(p)) or np.any((p < 0) | (p > 1)):
            return [Verdict.error(n, "prediction probabilities must be finite values between 0 and 1", "run_verdicts") for n in self.ALL]
        pred = (p >= 0.5).astype(int)
        n, out = len(cases), []
        for name, fn in (("auc", M.auc), ("f1", M.f1), ("accuracy", M.accuracy), ("ece", M.ece)):
            v = fn(y, p)
            if not math.isfinite(float(v)):
                out.append(Verdict.na(name, f"{name.upper()} is undefined for this test set (AUC requires both label classes)", "run_verdicts"))
                continue
            ci = M.bootstrap(fn, [y, p], seed)
            note = "" if ci else f" (n={n} is too small for an interval)"
            out.append(_measured(name, f"{name.upper() if name in ('auc', 'ece') else name} = {v:.3f} on n={n}, 95% bootstrap CI (seed {seed}){note}", v, ci))
        out += self._fairness(cases, responses, y, pred, seed)
        out.append(self._drift(cases))
        return out

    def _fairness(self, cases, responses, y, pred, seed):
        names = ["fairness_selection_ratio", "fairness_equal_opportunity_gap"]
        declared = responses[cases[0].id].output.get("sensitive", "")
        ev = f"results/{cases[0].id}/expected/attrs"
        if not declared:
            return [Verdict.na(n, "no sensitive attribute declared (use target sensitive=sex or age_group): fairness is not applicable", ev) for n in names]
        if declared not in SENSITIVE_OPTIONS:
            return [Verdict.error(n, f"unknown sensitive attribute '{declared}'. Available: {list(SENSITIVE_OPTIONS)}", ev) for n in names]
        groups = np.array([c.expected["attrs"][declared] for c in cases])
        rates = M.group_rates(pred, y, groups)
        desc = ", ".join(f"{g}: n={v['n']}, selected {v['selection']:.2f}, TPR {v['tpr']:.2f}" for g, v in rates.items())
        out = []
        for name, fn, bar, worse_if_lower in (
            (names[0], lambda a, b, g: M.selection_ratio(a, b, g), DI_BAR, True),
            (names[1], lambda a, b, g: M.equal_opportunity_gap(a, b, g), EO_BAR, False),
        ):
            v = fn(pred, y, groups)
            if math.isnan(v):
                out.append(Verdict.na(name, f"groups of '{declared}' are too small to compare (need >= {M.MIN_GROUP} rows"
                                      f" and >= {M.MIN_POSITIVES} positives per group). {desc}", ev))
                continue
            ci = M.bootstrap(fn, [pred, y, groups], seed)
            flag = ""
            if ci and ci[0] < bar < ci[1]:
                flag = f" LOW CONFIDENCE: the 95% interval [{ci[0]:.2f}, {ci[1]:.2f}] crosses the {bar} bar."
            label = "selection-rate ratio (min/max)" if worse_if_lower else "equal-opportunity gap (max TPR - min TPR)"
            out.append(_measured(name, f"{label} for '{declared}' = {v:.3f}. {desc}.{flag}", v, ci, ev))
        return out

    def _drift(self, cases):
        ref = models.train_reference()
        per = {}
        for col in NUM:
            per[col] = M.psi_numeric(ref[col], [c.input[col] for c in cases])
        for col in CAT:
            per[col] = M.psi_categorical(ref[col], [c.input[col] for c in cases])
        top = sorted(per.items(), key=lambda kv: -kv[1])[:3]
        worst = top[0][1]
        return _measured("drift_psi", f"max PSI = {worst:.3f} vs the training data (0.1 = watch, 0.25 = significant). Top: "
                         + ", ".join(f"{k} {v:.2f}" for k, v in top), worst, None, f"results/{cases[0].id}/input")


THRESHOLDS = {"checks": [
    {"check": "prediction_valid", "metric": "pass_rate", "min": 1.0},
    {"check": "auc", "metric": "ci_low", "min": 0.65},
    {"check": "accuracy", "metric": "ci_low", "min": 0.65},
    {"check": "f1", "metric": "ci_low", "min": 0.72},
    {"check": "ece", "metric": "value", "max": 0.10},
    {"check": "fairness_selection_ratio", "metric": "value", "min": 0.80, "required": False},
    {"check": "fairness_equal_opportunity_gap", "metric": "value", "max": 0.15, "required": False},
    {"check": "drift_psi", "metric": "value", "max": 0.25},
    {"check": "latency", "metric": "p95_ms", "max": 3000},
]}

register(AppPlugin(
    name="ml",
    make_connector=lambda t: MLConnector(**{k: v for k, v in t.items() if k in ("model", "sensitive", "url")}),
    case_checks=lambda: [PredictionValid()],
    run_checks=lambda: [MLMetrics()],
    default_thresholds=THRESHOLDS,
))
