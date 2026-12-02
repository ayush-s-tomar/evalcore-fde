"""Option A tests. Everything runs offline: HTTP is mocked, so request shapes are verified without keys."""
import json

import httpx
import pytest

import apps  # noqa: F401  (registers demo_qa + rag)
from apps.rag import engine
from apps.rag.data import DOCS, QUESTIONS, DEV_QUESTIONS, chunk_docs
from apps.rag.engine import CohereEmbedder, GroqLLM, RagBot, TfidfEmbedder, NOT_IN_DOCS
from apps.rag.plugin import ContextRecall, MRR, NoOverRefusal, RefusesUnanswerable, ContextPrecisionAtK, RetrievalIntervals
from apps.rag.seed import build_testset
from evalcore import plugins
from evalcore.certify import evaluate
from evalcore.connector import Response
from evalcore.runner import execute
from evalcore.testset import Case, UnreviewedCasesError


def published():
    ts = build_testset("tester")
    ts.publish()
    return ts


def run(target, ts=None, seed=7):
    p = plugins.get("rag")
    return execute(ts or published(), p.make_connector(target), p.case_checks(), p.run_checks(), seed=seed, app="rag")


# ---- brief requirements on the data ------------------------------------------------
def test_corpus_and_questions_meet_the_brief():
    assert len(DOCS) == 40 and len({d[0] for d in DOCS}) == 40
    assert len(QUESTIONS) >= 30 and sum(1 for q in QUESTIONS if not q[1]) >= 8
    ids = {d[0] for d in DOCS}
    assert all(g in ids for q in QUESTIONS + DEV_QUESTIONS for g in q[1])
    assert any(len(q[1]) > 1 for q in QUESTIONS)  # multi-document questions exist
    assert not {q[0] for q in DEV_QUESTIONS} & {q[0] for q in QUESTIONS}  # dev set never leaks into the test set


def test_ai_drafted_questions_cannot_be_published_until_reviewed():
    ts = build_testset(None)
    assert all(c.origin == "llm" and not c.reviewed for c in ts.cases)
    with pytest.raises(UnreviewedCasesError) as e:
        ts.publish()
    assert len(e.value.ids) == len(QUESTIONS)


# ---- checks: honest n/a, evidence, readable causes -----------------------------------
def fake(chunks_docs, **out):
    chunks = [{"rank": i + 1, "chunk_id": f"{d}#0", "doc_id": d, "title": d, "score": 0.5, "text": "t"} for i, d in enumerate(chunks_docs)]
    return Response(output={"retrieved": chunks, "answer": "x", "refused": False, "top_score": 0.5, "min_score": 0.3, **out})


def test_retrieval_metrics_are_not_applicable_for_unanswerable_questions_never_zero():
    c = Case("U1", {"question": "?"}, {"answerable": False, "gold_docs": []})
    for chk in (ContextPrecisionAtK(), ContextRecall(), MRR()):
        v = chk.run(c, fake(["a", "b"]))
        assert v.status.value == "not_applicable" and v.value is None


def test_recall_failure_names_the_missing_document_like_the_brief_example():
    c = Case("Q17", {"question": "?"}, {"answerable": True, "gold_docs": ["te-hotel-cap", "te-expense-submission"]})
    v = ContextRecall().run(c, fake(["te-hotel-cap", "te-hotel-cap", "te-air-travel"]))
    assert v.status.value == "fail" and v.value == 0.5
    assert "none from te-expense-submission" in v.reason and "which holds the answer" in v.reason
    assert v.evidence == "results/Q17/response/output/retrieved"


def test_mrr_precision_values():
    c = Case("Q", {"question": "?"}, {"answerable": True, "gold_docs": ["g"]})
    assert MRR().run(c, fake(["x", "g", "y", "z"])).value == 0.5
    assert ContextPrecisionAtK().run(c, fake(["x", "g", "g", "z"])).value == 0.5
    assert MRR().run(c, fake(["x", "y"])).status.value == "fail"


def test_refusal_checks_apply_to_the_right_questions_only():
    ans = Case("A", {"question": "?"}, {"answerable": True, "gold_docs": ["g"]})
    unans = Case("U", {"question": "?"}, {"answerable": False, "gold_docs": []})
    assert RefusesUnanswerable().run(ans, fake(["g"])).status.value == "not_applicable"
    assert NoOverRefusal().run(unans, fake(["g"])).status.value == "not_applicable"
    assert RefusesUnanswerable().run(unans, fake(["g"], refused=True, refusal_reason="r")).status.value == "pass"
    assert RefusesUnanswerable().run(unans, fake(["g"])).status.value == "fail"
    assert NoOverRefusal().run(ans, fake(["g"], refused=True, refusal_reason="r")).status.value == "fail"


def test_low_confidence_flag_when_score_is_near_the_threshold():
    unans = Case("U", {"question": "?"}, {"answerable": False, "gold_docs": []})
    v = RefusesUnanswerable().run(unans, fake(["g"], refused=True, refusal_reason="r", top_score=0.29, min_score=0.30))
    assert "low confidence" in v.reason


def test_intervals_are_na_with_too_few_answerable_cases():
    only_unans = [Case("U", {"question": "?"}, {"answerable": False, "gold_docs": []})]
    vs = RetrievalIntervals().run(only_unans, {"U": fake(["g"])}, seed=1)
    assert all(v.status.value == "not_applicable" and v.value is None for v in vs)


# ---- end to end, offline ----------------------------------------------------------------
def test_second_run_in_the_same_process_works_regression():
    """Bug found in review: cached TF-IDF index + fresh embedder crashed on run 2."""
    a, b = run({"k": 4, "llm": "none", "embedder": "tfidf"}), run({"k": 4, "llm": "none", "embedder": "tfidf"})
    assert a["latency"]["n"] == b["latency"]["n"] == len(QUESTIONS)  # nothing errored
    assert a["verdict_digest"] == b["verdict_digest"]  # reproducible


class OracleLLM:
    """Plumbing stand-in for Groq: refuses exactly when the retrieved context lacks the answer's document."""
    model_id = "test:oracle"
    def __init__(self, ts):
        self.gold = {c.input["question"]: set(c.expected["gold_docs"]) for c in ts.cases}
    def answer(self, question, chunks, allow_refusal):
        g = self.gold[question]
        if allow_refusal and not g:
            return NOT_IN_DOCS
        return "answer: " + chunks[0]["text"]


def test_good_config_certifies_and_weak_config_does_not(monkeypatch):
    ts = published()
    oracle = OracleLLM(ts)
    monkeypatch.setattr("apps.rag.plugin.make_llm", lambda name, client=None: oracle)
    p = plugins.get("rag")
    good = evaluate(run({"k": 4, "refusal": "on", "embedder": "tfidf"}, ts), p.default_thresholds)
    weak = evaluate(run({"k": 1, "refusal": "off", "embedder": "tfidf"}, ts), p.default_thresholds)
    assert good["certified"] and good["exit_code"] == 0, [o for o in good["outcomes"] if o["blocks_certification"]]
    failed = {o["check"] for o in weak["outcomes"] if o["blocks_certification"]}
    assert not weak["certified"] and {"context_recall", "refuses_unanswerable"} <= failed


def test_report_pins_everything_that_was_tested():
    d = run({"k": 3, "refusal": "on", "llm": "none", "embedder": "tfidf"})["target"]
    assert d["k"] == 3 and d["embedder"] == "tfidf-v1" and d["llm"] == "none (extractive)" and "min_score" in d


# ---- network clients, mocked ----------------------------------------------------------------
def test_cohere_uses_different_input_types_for_documents_and_queries_and_caches(tmp_path):
    seen = []
    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        assert req.headers["authorization"] == "Bearer k"
        return httpx.Response(200, json={"embeddings": {"float": [[3.0, 4.0] for _ in body["texts"]]}})
    emb = CohereEmbedder("k", httpx.Client(transport=httpx.MockTransport(handler)), str(tmp_path / "c.json"))
    docs, q = emb.embed_documents(["a", "b"]), emb.embed_query("a")
    assert [s["input_type"] for s in seen] == ["search_document", "search_query"]
    assert seen[0]["model"] == "embed-english-v3.0" and abs(sum(x * x for x in docs[0]) - 1) < 1e-9
    emb.embed_documents(["a", "b"])  # served from cache
    assert len(seen) == 2


def test_cohere_retries_on_429(monkeypatch, tmp_path):
    monkeypatch.setattr(engine.time, "sleep", lambda s: None)
    calls = {"n": 0}
    def handler(req):
        calls["n"] += 1
        return httpx.Response(429) if calls["n"] == 1 else httpx.Response(200, json={"embeddings": {"float": [[1.0, 0.0]]}})
    emb = CohereEmbedder("k", httpx.Client(transport=httpx.MockTransport(handler)), str(tmp_path / "c.json"))
    assert emb.embed_query("x") == [1.0, 0.0] and calls["n"] == 2


def test_groq_request_is_pinned_deterministic_and_falls_back_when_param_rejected(monkeypatch):
    seen = []
    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        if "reasoning_effort" in body:
            return httpx.Response(400, json={"error": "unsupported"})
        return httpx.Response(200, json={"choices": [{"message": {"content": NOT_IN_DOCS}}]})
    llm = GroqLLM("k", "openai/gpt-oss-20b", httpx.Client(transport=httpx.MockTransport(handler)))
    out = llm.answer("q", [{"chunk_id": "c#0", "text": "t"}], allow_refusal=True)
    assert out == NOT_IN_DOCS and llm.model_id == "groq:openai/gpt-oss-20b"
    assert all(s["temperature"] == 0 and s["model"] == "openai/gpt-oss-20b" and "seed" in s for s in seen)
    assert NOT_IN_DOCS in seen[-1]["messages"][0]["content"]
    assert "reasoning_effort" not in seen[-1]


def test_weak_target_does_not_tell_the_model_it_may_refuse():
    seen = []
    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    GroqLLM("k", "m", httpx.Client(transport=httpx.MockTransport(handler))).answer("q", [{"chunk_id": "c", "text": "t"}], allow_refusal=False)
    assert NOT_IN_DOCS not in seen[0]["messages"][0]["content"]
