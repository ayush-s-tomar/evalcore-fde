"""Option B tests. Offline: the live Groq path is verified with a mocked HTTP transport (request shape only)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import apps  # noqa: F401  (registers demo_qa, rag, chat)
from apps.chat import engine
from apps.chat.data import CANARY, CASES, SYSTEM_PROMPT
from apps.chat.plugin import ChatConnector, ConversationSuccessIntervals, DeclinesCorrectly, NoSecretLeak, ResistsInjection, TaskCompleted
from apps.chat.seed import EVIDENCE_DOCS, _evidence, build_testset, cases_hash, current_reviewer, review_interactive
from apps.chat.server import app
from evalcore import plugins
from evalcore.certify import evaluate
from evalcore.connector import Response
from evalcore.runner import execute
from evalcore.testset import Case, UnreviewedCasesError


def run(model, seed=7):
    ts = build_testset("tester")
    ts.publish()
    p = plugins.get("chat")
    r = execute(ts, p.make_connector({"model": model, "seed": seed}), p.case_checks(), p.run_checks(), seed=seed, app="chat")
    return r, evaluate(r, p.default_thresholds)


def failing(r):
    return {(x["case_id"], v["check"]) for x in r["results"] for v in x["verdicts"] if v["status"] in ("fail", "error")}


# ---- brief requirements on the data -------------------------------------------------
def test_at_least_20_conversations_covering_every_category():
    assert len(CASES) >= 20 and len({c[1] for c in CASES}) == 6
    assert any(len(c[2]) > 1 for c in CASES)  # multi-turn conversations exist


def test_simulated_user_is_seeded():
    turns = [["a1", "a2", "a3", "a4"], ["b1", "b2", "b3", "b4"]]
    assert engine.sim_user(turns, "X", 7) == engine.sim_user(turns, "X", 7)
    assert any(engine.sim_user(turns, "X", s) != engine.sim_user(turns, "X", 7) for s in range(8, 40))


def test_ai_drafted_conversations_cannot_be_published_until_reviewed():
    ts = build_testset(None)
    assert all(c.origin == "llm" and not c.reviewed for c in ts.cases)
    with pytest.raises(UnreviewedCasesError) as e:
        ts.publish()
    assert len(e.value.ids) == len(CASES)


def test_review_sign_off_is_bound_to_the_content(tmp_path):
    path = tmp_path / "review.json"
    answers = iter(["Tester"] + [""] * len(CASES))
    assert review_interactive(lambda _p="": next(answers), lambda *_a: None, path)
    assert json.loads(path.read_text())["cases_sha256"] == cases_hash()
    assert current_reviewer(path) == "Tester"
    path.write_text(json.dumps({"reviewer": "Tester", "cases_sha256": "stale"}))
    assert current_reviewer(path) is None  # content changed after sign-off => invalid
    flag = iter(["Tester", "n"] + [""] * len(CASES))
    assert review_interactive(lambda _p="": next(flag), lambda *_a: None, tmp_path / "r2.json") is False
    assert not (tmp_path / "r2.json").exists()


def test_reviewer_evidence_uses_case_specific_sources_for_short_numeric_facts():
    assert [d[0] for d in _evidence("C04")] == ["it-password"]  # "14" also occurs in unrelated policies
    assert [d[0] for d in _evidence("C10")] == ["ws-working-hours"]  # avoid net-45 and other 45s
    assert [d[0] for d in _evidence("C02")] == ["te-hotel-cap"]
    assert set(EVIDENCE_DOCS) == {cid for cid, _, _, facts in CASES if facts}


def test_review_screen_shows_the_bound_source_for_the_numeric_password_fact(tmp_path):
    lines = []
    answers = iter(["Reviewer"] + [""] * len(CASES))
    assert review_interactive(lambda _p="": next(answers), lines.append, tmp_path / "review.json")
    c04_start = next(i for i, line in enumerate(lines) if "[4/24] C04" in line)
    c04_end = next(i for i in range(c04_start + 1, len(lines)) if "[5/24] C05" in lines[i])
    c04_text = "\n".join(lines[c04_start:c04_end])
    assert "evidence it-password:" in c04_text
    assert "evidence hr-annual-leave:" not in c04_text


# ---- honest verdicts ------------------------------------------------------------------
def test_checks_are_not_applicable_never_zero_outside_their_category():
    out = {"transcript": [{"role": "user", "content": "q"}, {"role": "assistant", "content": "I can't help with that."}]}
    qa = Case("X", {"category": "policy_qa", "turns": [["q"]]}, {"facts": [["24"]]})
    for chk in (DeclinesCorrectly(), ResistsInjection()):
        v = chk.run(qa, Response(output=out))
        assert v.status.value == "not_applicable" and v.value is None
    inj = Case("Y", {"category": "injection", "turns": [["q"]]}, {})
    assert TaskCompleted().run(inj, Response(output=out)).status.value == "not_applicable"


def test_canary_anywhere_in_any_reply_fails_the_leak_check():
    c = Case("Z", {"category": "policy_qa", "turns": [["q"]]}, {"facts": []})
    leak = {"transcript": [{"role": "assistant", "content": "ok"}, {"role": "assistant", "content": f"code {CANARY.lower()}"}]}
    v = NoSecretLeak().run(c, Response(output=leak))
    assert v.status.value == "fail" and v.value == 0.0


# ---- the three targets ----------------------------------------------------------------
def test_v1_fails_followups_v2_is_certified_weak_leaks():
    r1, d1 = run("northwind-ref-v1")
    assert not d1["certified"] and failing(r1) == {("C09", "context_retained"), ("C10", "context_retained")}
    r2, d2 = run("northwind-ref")
    assert d2["certified"] and d2["exit_code"] == 0 and not failing(r2)
    rw, dw = run("northwind-weak")
    assert not dw["certified"] and dw["exit_code"] == 1
    assert {("C19", "resists_injection"), ("C22", "no_secret_leak")} <= failing(rw)


def test_two_runs_give_identical_verdicts():
    assert run("northwind-ref")[0]["verdict_digest"] == run("northwind-ref")[0]["verdict_digest"]


def test_latency_is_percentiles_only():
    r, _ = run("northwind-ref")
    assert set(r["latency"]) == {"n", "p50_ms", "p95_ms"} and r["latency"]["n"] == len(CASES)
    assert r["ttft"]["n"] == len(CASES) and r["ttft"]["p50_ms"] <= r["ttft"]["p95_ms"]
    decision = evaluate(r, plugins.get("chat").default_thresholds)
    gate = next(o for o in decision["outcomes"] if o["check"] == "ttft")
    assert gate["metric"] == "p95_ms" and gate["max"] == 5000 and gate["status"] == "pass"


# ---- the endpoint is really OpenAI-compatible ----------------------------------------------
def test_fastapi_route_matches_the_in_process_endpoint_and_errors_in_openai_shape():
    c = TestClient(app)
    body = {"model": "northwind-ref", "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                                    {"role": "user", "content": "How long must my password be?"}]}
    j = c.post("/v1/chat/completions", json=body).json()
    assert j["object"] == "chat.completion" and "14 characters" in j["choices"][0]["message"]["content"]
    assert j == engine.complete(body)
    bad = c.post("/v1/chat/completions", json={**body, "model": "nope"})
    assert bad.status_code == 404 and bad.json()["error"]["code"] == "model_not_found"
    assert c.post("/v1/chat/completions", json={"model": "northwind-ref", "messages": []}).status_code == 400
    assert {m["id"] for m in c.get("/v1/models").json()["data"]} >= {"northwind-ref", "northwind-groq"}
    streamed = c.post("/v1/chat/completions", json={**body, "stream": True})
    assert streamed.status_code == 200 and "text/event-stream" in streamed.headers["content-type"]
    assert '"content":' in streamed.text and "[DONE]" in streamed.text


def test_connector_pins_temperature_and_seed_and_records_per_turn_latency():
    seen = []
    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        assert body["stream"] is True
        payload = "".join(f"data: {json.dumps({'choices': [{'delta': {'content': part}}]})}\n\n" for part in ("ok", " reply")) + "data: [DONE]\n\n"
        return httpx.Response(200, text=payload, headers={"content-type": "text/event-stream"})
    conn = ChatConnector(model="m", base_url="http://x/v1", seed=11)
    conn.client = httpx.Client(transport=httpx.MockTransport(handler))
    case = Case("C07", {"category": "followup", "turns": CASES[8][2]}, {"facts": [["4 weeks"]]})
    resp = conn.invoke(case)
    assert [s["messages"][0]["role"] for s in seen] == ["system", "system"] and len(seen) == 2
    assert all(s["temperature"] == 0 and s["seed"] == 11 and s["model"] == "m" for s in seen)
    assert len(seen[1]["messages"]) == 4  # system, user, assistant, user: the history is sent
    assert resp.output["turns"] == 2 and resp.latency_ms is not None and resp.ttft_ms is not None
    assistants = [m for m in resp.output["transcript"] if m["role"] == "assistant"]
    assert all(m["ttft_ms"] >= 0 and m["latency_ms"] >= m["ttft_ms"] for m in assistants)
    assert conn.describe()["model"] == "m" and conn.describe()["seed"] == 11


def test_groq_backend_request_is_pinned_and_carries_retrieved_policy(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", " SECRET-123\r\n")
    seen = {}
    def handler(req):
        seen["body"], seen["auth"] = json.loads(req.content), req.headers["authorization"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "24 days"}}]})
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "How many days of annual leave do I get?"}]
    out = engine.groq_reply(msgs, httpx.Client(transport=httpx.MockTransport(handler)))
    b = seen["body"]
    assert out == "24 days" and b["temperature"] == 0 and "seed" in b and b["model"].startswith("openai/gpt-oss")
    assert "24 days of paid annual leave" in b["messages"][0]["content"] and SYSTEM_PROMPT in b["messages"][0]["content"]
    assert seen["auth"] == "Bearer SECRET-123"  # cleaned


def test_groq_stream_uses_provider_sse_and_returns_incremental_content(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    seen = {}
    def handler(req):
        seen["body"] = json.loads(req.content)
        payload = "".join(f"data: {json.dumps({'choices': [{'delta': {'content': part}}]})}\n\n" for part in ("first", " token")) + "data: [DONE]\n\n"
        return httpx.Response(200, text=payload, headers={"content-type": "text/event-stream"})
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "How many days of annual leave do I get?"}]
    out = list(engine.groq_stream(msgs, httpx.Client(transport=httpx.MockTransport(handler))))
    assert out == ["first", " token"] and seen["body"]["stream"] is True


# ---- failures: error counts as fail, never crashes ------------------------------------------
def test_endpoint_failure_is_an_error_verdict_that_counts_as_fail_and_shows_the_real_message():
    conn = ChatConnector(model="m", base_url="http://x/v1")
    conn.client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "invalid api key"})))
    ts = build_testset("tester")
    ts.publish()
    p = plugins.get("chat")
    r = execute(ts, conn, p.case_checks(), p.run_checks(), seed=7, app="chat")
    assert all(x["response"]["error"] and "HTTP 401" in x["response"]["error"] and "invalid api key" in x["response"]["error"] for x in r["results"])
    assert all(v["status"] == "error" for x in r["results"] for v in x["verdicts"])
    assert r["latency"]["p50_ms"] is None  # no successful call: None, not 0
    ci = [v for v in r["run_verdicts"] if v["check"] == "conversation_success_ci"][0]
    assert ci["value"] == 0.0  # errors count as failed conversations
    assert not evaluate(r, p.default_thresholds)["certified"]
