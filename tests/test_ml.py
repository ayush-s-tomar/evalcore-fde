"""Option C tests. They run on a synthetic stand-in with the German Credit schema, fully offline."""
import json

import httpx
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import apps  # noqa: F401
from apps.ml import metrics as M
from apps.ml import models, seed
from apps.ml.data import FEATURES
from apps.ml.plugin import MLConnector, MLMetrics
from apps.ml.server import router
from apps.ml.synthetic import make_csv
from evalcore import plugins
from evalcore.certify import evaluate
from evalcore.connector import Response
from evalcore.runner import execute
from evalcore.testset import Case


@pytest.fixture(autouse=True)
def synthetic(tmp_path, monkeypatch):
    path = tmp_path / "credit.csv"
    make_csv(path, 1000, seed=1)
    monkeypatch.setenv("ML_DATA_PATH", str(path))
    models.reset()
    yield
    models.reset()


def run(target, drift=False, seed_=7):
    p = plugins.get("ml")
    ts = seed.build(drift)
    run = execute(ts, p.make_connector(target), p.case_checks(), p.run_checks(), seed=seed_, app="ml")
    return run, evaluate(run, p.default_thresholds)


def blocked(decision):
    return {o["check"] for o in decision["outcomes"] if o["blocks_certification"]}


# ---- metrics ---------------------------------------------------------------------------------
def test_metric_values_on_tiny_known_examples():
    y, p = np.array([1, 1, 0, 0]), np.array([0.9, 0.4, 0.8, 0.1])
    assert M.accuracy(y, p) == 0.5 and M.f1(y, p) == 0.5
    assert M.auc(np.array([0, 1]), np.array([0.1, 0.9])) == 1.0
    assert M.ece(np.ones(10, int), np.ones(10)) == 0.0
    assert M.ece(np.array([1, 0] * 5), np.full(10, 0.9)) == pytest.approx(0.4)


def test_psi_is_zero_for_identical_and_large_for_shifted_data():
    ref = list(range(100))
    assert M.psi_numeric(ref, ref) < 0.01
    assert M.psi_numeric(ref, [x + 60 for x in ref]) > 0.25
    assert M.psi_categorical(["a"] * 50 + ["b"] * 50, ["a"] * 50 + ["b"] * 50) < 0.01
    assert M.psi_categorical(["a"] * 90 + ["b"] * 10, ["a"] * 10 + ["b"] * 90) > 0.25


def test_fairness_metrics_on_a_known_split():
    groups = np.array(["a"] * 40 + ["b"] * 40)
    pred = np.array([1] * 30 + [0] * 10 + [1] * 15 + [0] * 25)
    y = np.ones(80, int)
    assert M.selection_ratio(pred, y, groups) == pytest.approx((15 / 40) / (30 / 40))
    assert M.equal_opportunity_gap(pred, y, groups) == pytest.approx(0.75 - 0.375)


def test_bootstrap_is_reproducible_and_refuses_tiny_samples():
    y, p = np.array([1, 0] * 40), np.linspace(0, 1, 80)
    assert M.bootstrap(M.auc, [y, p], seed=3) == M.bootstrap(M.auc, [y, p], seed=3)
    assert M.bootstrap(M.auc, [y[:10], p[:10]], seed=3) is None


def test_auc_bootstrap_preserves_rare_class_and_one_class_auc_is_not_applicable():
    y = np.array([0] * 98 + [1] * 2)
    p = np.linspace(0.01, 0.99, len(y))
    ci = M.bootstrap(M.auc, [y, p], seed=3)
    assert ci is not None and all(np.isfinite(ci))
    assert M.bootstrap(M.auc, [np.ones(40, dtype=int), p[:40]], seed=3) is None
    assert np.isnan(M.auc(np.ones(40, dtype=int), p[:40]))


# ---- end to end -------------------------------------------------------------------------------
def test_good_model_is_certified_and_weak_models_are_not():
    _, good = run({"model": "logreg", "sensitive": "sex"})
    _, tree = run({"model": "tree", "sensitive": "sex"})
    assert good["certified"] and good["exit_code"] == 0, blocked(good)
    assert not tree["certified"] and {"ece", "auc"} <= blocked(tree)


def test_drift_is_caught_on_the_drifted_test_set():
    _, d = run({"model": "logreg", "sensitive": "sex"}, drift=True)
    assert not d["certified"] and "drift_psi" in blocked(d)


def test_no_declared_attribute_makes_fairness_not_applicable_and_does_not_block():
    r, d = run({"model": "logreg"})
    fair = [v for v in r["run_verdicts"] if v["check"].startswith("fairness")]
    assert len(fair) == 2 and all(v["status"] == "not_applicable" and v["value"] is None for v in fair)
    assert d["certified"] and not (blocked(d) & {"fairness_selection_ratio", "fairness_equal_opportunity_gap"})


def test_unknown_sensitive_attribute_is_an_error_and_blocks():
    r, d = run({"model": "logreg", "sensitive": "religion"})
    assert any(v["status"] == "error" for v in r["run_verdicts"]) and not d["certified"]


def test_groups_too_small_to_compare_are_not_applicable():
    s = models.state()
    cases, resp = [], {}
    for k in range(40):
        feats = {c: s["rows"][k][c] for c in FEATURES}
        cases.append(Case(f"X{k:02d}", feats, {"label": s["y"][k], "attrs": {"sex": "male" if k < 35 else "female", "age_group": ">=25"}}))
        resp[f"X{k:02d}"] = Response(output={"proba": 0.7, "pred": 1, "sensitive": "sex"})
    vs = {v.check: v for v in MLMetrics().run(cases, resp, seed=1)}
    assert vs["fairness_selection_ratio"].status.value == "not_applicable" and "too small" in vs["fairness_selection_ratio"].reason


def test_one_class_auc_and_empty_test_set_never_pass_or_crash():
    s = models.state()
    cases, resp = [], {}
    for k in range(40):
        cid = f"S{k:02d}"
        feats = {c: s["rows"][k][c] for c in FEATURES}
        cases.append(Case(cid, feats, {"label": 1, "attrs": s["attrs"][k]}))
        resp[cid] = Response(output={"proba": 0.8, "sensitive": ""})
    verdicts = {v.check: v for v in MLMetrics().run(cases, resp, seed=1)}
    assert verdicts["auc"].status.value == "not_applicable" and verdicts["auc"].value is None
    decision = evaluate({"results": [], "run_verdicts": [verdicts["auc"].to_dict()],
                         "latency": {"n": 0, "p50_ms": None, "p95_ms": None}},
                        {"checks": [{"check": "auc", "metric": "ci_low", "min": 0.5}]})
    assert not decision["certified"]
    assert all(v.status.value == "error" for v in MLMetrics().run([], {}, seed=1))


def test_nan_metric_cannot_satisfy_a_certification_threshold():
    run_ = {"results": [], "run_verdicts": [{"check": "auc", "status": "pass", "reason": "bad", "evidence": "run_verdicts",
                                                "value": float("nan"), "ci": [float("nan"), 1.0]}],
            "latency": {"n": 0, "p50_ms": None, "p95_ms": None}}
    result = evaluate(run_, {"checks": [{"check": "auc", "metric": "ci_low", "min": 0.5}]})
    assert not result["certified"] and result["outcomes"][0]["status"] == "fail"


def test_fairness_verdicts_carry_intervals_and_group_numbers():
    r, _ = run({"model": "logreg", "sensitive": "sex"})
    v = next(x for x in r["run_verdicts"] if x["check"] == "fairness_selection_ratio")
    assert v["ci"] and "female" in v["reason"] and "male" in v["reason"] and "n=" in v["reason"]


def test_reproducible_digest_and_seeded_intervals():
    a, _ = run({"model": "forest", "sensitive": "sex"})
    models.reset()
    b, _ = run({"model": "forest", "sensitive": "sex"})
    assert a["verdict_digest"] == b["verdict_digest"]


def test_dead_endpoint_means_errors_not_numbers():
    dead = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(500, text="boom")))
    p = plugins.get("ml")
    run_ = execute(seed.build(False), MLConnector("logreg", "sex", "http://dead", client=dead), p.case_checks(), p.run_checks(), seed=7, app="ml")
    d = evaluate(run_, p.default_thresholds)
    assert run_["latency"]["p50_ms"] is None and all(v["status"] == "error" and v["value"] is None for v in run_["run_verdicts"])
    assert not d["certified"]


def test_connector_over_http_matches_in_process():
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    feats = {c: models.state()["rows"][0][c] for c in FEATURES}
    over_http = MLConnector("logreg", "", "http://testserver", client=client)._proba(feats)
    assert over_http == pytest.approx(MLConnector("logreg")._proba(feats))


def test_endpoint_contract():
    app = FastAPI()
    app.include_router(router)
    c = TestClient(app)
    rows = [{k: models.state()["rows"][i][k] for k in FEATURES} for i in range(3)]
    ok = c.post("/ml/predict/logreg", json={"rows": rows}).json()
    assert len(ok["proba"]) == 3 and all(0 <= p <= 1 for p in ok["proba"])
    assert c.post("/ml/predict/nope", json={"rows": rows}).status_code == 404
    assert c.post("/ml/predict/logreg", json={"rows": [{"age": 30}]}).status_code == 422
    assert {m["model"] for m in c.get("/ml/models").json()} == set(models.MODEL_NAMES)


def test_unknown_model_is_a_clear_error():
    with pytest.raises(ValueError):
        MLConnector("gpt-7")


def test_seed_publishes_two_frozen_sets_idempotently(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("EVAL_DB", str(tmp_path / "t.db"))
    assert seed.main() == 0 and seed.main() == 0
    out = capsys.readouterr().out
    assert out.count("published ml_credit") == 2 and out.count("already published") == 2
    a, b = seed.build(False), seed.build(True)
    assert a.checksum != b.checksum and len(a.cases) == 300
