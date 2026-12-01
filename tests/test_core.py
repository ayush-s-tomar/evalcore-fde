"""Each test pins one rule from the brief."""
import copy
import pytest

from evalcore.certify import evaluate
from evalcore.checks import CaseCheck
from evalcore.connector import Connector, Response
from evalcore.runner import execute
from evalcore.stats import bootstrap_ci, latency_summary, percentile
from evalcore.store import Store
from evalcore.testset import Case, ChecksumMismatch, FrozenError, TestSet, UnreviewedCasesError
from evalcore.verdict import Status, Verdict
import apps  # noqa: F401
from apps.demo_qa import DemoQAConnector, AnswerCorrect, RefusesUnanswerable, AccuracyWithCI, build_demo_testset
from evalcore import plugins


def published():
    ts = build_demo_testset()
    ts.review(["L01", "L02"], "tester")
    ts.publish()
    return ts


# ---- frozen, versioned test sets --------------------------------------------
def test_checksum_is_stable_and_published_set_is_frozen():
    a, b = published(), published()
    assert a.checksum == b.checksum and len(a.checksum) == 64
    with pytest.raises(FrozenError):
        a.add_case(Case("X1", {"question": "q"}))
    with pytest.raises(FrozenError):
        a.update_case("D01", expected={"answer": "lyon"})


def test_edit_creates_new_version_with_new_checksum():
    v1 = published()
    v2 = v1.fork()
    v2.update_case("D01", expected={"answer": "lyon"})
    v2.publish()
    assert v2.version == 2 and v2.checksum != v1.checksum and v2.parent_checksum == v1.checksum


def test_tampering_is_detected_before_a_run():
    ts = published()
    ts.cases[0].expected = {"answer": "hacked"}
    with pytest.raises(ChecksumMismatch):
        ts.verify()


def test_publish_refused_until_every_llm_case_reviewed():
    ts = build_demo_testset()
    with pytest.raises(UnreviewedCasesError) as e:
        ts.publish()
    assert e.value.ids == ["L01", "L02"]
    ts.review(["L01"], "me")
    with pytest.raises(UnreviewedCasesError):
        ts.publish()
    ts.review(["L02"], "me")
    assert ts.publish()


def test_editing_an_llm_case_resets_its_review():
    ts = build_demo_testset()
    ts.review(["L01", "L02"], "me")
    ts.update_case("L01", expected={"answer": "8"})
    with pytest.raises(UnreviewedCasesError):
        ts.publish()


def test_draft_cannot_run():
    with pytest.raises(FrozenError):
        execute(build_demo_testset(), DemoQAConnector(), [AnswerCorrect()])


def test_store_never_overwrites_a_published_set():
    st = Store(":memory:")
    ts = published()
    st.save_testset(ts)
    ts2 = copy.deepcopy(ts)
    with pytest.raises(FrozenError):
        st.save_testset(ts2)


# ---- honest verdicts ----------------------------------------------------------
def test_not_applicable_and_error_can_never_carry_a_value():
    with pytest.raises(ValueError):
        Verdict.na("c", "r", "e", value=0.0)
    with pytest.raises(ValueError):
        Verdict.error("c", "r", "e", value=0.0)
    with pytest.raises(ValueError):
        Verdict.passed("c", "", "e")  # reason required
    with pytest.raises(ValueError):
        Verdict.passed("c", "r", "")  # evidence required


def test_na_is_excluded_from_pass_rate_not_counted_as_zero():
    run = execute(published(), DemoQAConnector(), [AnswerCorrect(), RefusesUnanswerable()], seed=1, app="demo_qa")
    from evalcore.certify import summarize
    s = summarize(run)["answer_correct"]
    assert s["not_applicable"] == 4 and s["applicable"] == 10 and s["pass_rate"] == 1.0  # 4 unanswerable are n/a


def test_check_that_cannot_apply_makes_threshold_not_applicable_and_blocks_certification():
    run = execute(published(), DemoQAConnector(), [RefusesUnanswerable()], app="demo_qa")
    # strip the applicable cases so the check is n/a everywhere
    for r in run["results"]:
        for v in r["verdicts"]:
            v["status"], v["value"] = "not_applicable", None
    d = evaluate(run, {"checks": [{"check": "refuses_unanswerable", "metric": "pass_rate", "min": 0.9}]})
    o = d["outcomes"][0]
    assert o["status"] == "not_applicable" and o["observed"] is None and d["certified"] is False


def test_crashing_check_is_error_and_counts_as_fail():
    class Boom(CaseCheck):
        name = "boom"
        def run(self, case, response):
            raise RuntimeError("kaboom")
    run = execute(published(), DemoQAConnector(), [Boom()], app="t")
    vs = [v for r in run["results"] for v in r["verdicts"]]
    assert vs and all(v["status"] == "error" and v["value"] is None for v in vs)
    d = evaluate(run, {"checks": [{"check": "boom", "metric": "pass_rate", "min": 0.5}]})
    assert d["certified"] is False


def test_target_crash_is_recorded_as_error_for_every_check():
    class Down(Connector):
        def invoke(self, case):
            raise ConnectionError("target down")
    run = execute(published(), Down(), [AnswerCorrect()], app="t")
    assert all(r["verdicts"][0]["status"] == "error" for r in run["results"])
    assert run["latency"]["n"] == 0 and run["latency"]["p50_ms"] is None  # None, not 0


# ---- latency + stats -----------------------------------------------------------
def test_latency_is_percentiles_never_a_mean():
    s = latency_summary([10, 10, 10, 10, 1000])
    assert set(s) == {"n", "p50_ms", "p95_ms"}  # no mean key exists
    assert s["p50_ms"] == 10 and s["p95_ms"] > 500
    assert percentile([], 50) is None


def test_bootstrap_ci_seeded_and_na_for_tiny_samples():
    vals = [1.0] * 8 + [0.0] * 2
    assert bootstrap_ci(vals, seed=3) == bootstrap_ci(vals, seed=3)
    assert bootstrap_ci([1.0], seed=3) is None


# ---- certification + exit codes ------------------------------------------------
def _run(broken):
    p = plugins.get("demo_qa")
    return execute(published(), p.make_connector({"broken": broken}), p.case_checks(), p.run_checks(), seed=7, app="demo_qa")


def test_good_target_is_certified_exit_0_bad_target_is_not_exit_1():
    p = plugins.get("demo_qa")
    good = evaluate(_run(False), p.default_thresholds)
    bad = evaluate(_run(True), p.default_thresholds)
    assert good["certified"] and good["exit_code"] == 0
    assert not bad["certified"] and bad["exit_code"] == 1


def test_reproducible_same_testset_same_target_same_verdicts():
    assert _run(False)["verdict_digest"] == _run(False)["verdict_digest"]
    assert _run(True)["verdict_digest"] == _run(True)["verdict_digest"]
    assert _run(False)["verdict_digest"] != _run(True)["verdict_digest"]
