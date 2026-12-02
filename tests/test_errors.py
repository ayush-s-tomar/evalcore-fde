"""Failures must be diagnosable: real API message, no crash on None latency, banner on the report."""
import httpx
import pytest

from apps.rag.engine import CohereEmbedder, GroqLLM, _clean_key
from evalcore import plugins
from evalcore.cli import main
from evalcore.connector import Connector
from evalcore.plugins import AppPlugin


def test_api_error_keeps_the_response_body_but_never_the_key(tmp_path):
    def handler(req):
        return httpx.Response(401, json={"message": "invalid api token"})
    emb = CohereEmbedder("SECRET-KEY-123", httpx.Client(transport=httpx.MockTransport(handler)), str(tmp_path / "c.json"))
    with pytest.raises(RuntimeError) as e:
        emb.embed_query("hi")
    assert "HTTP 401" in str(e.value) and "invalid api token" in str(e.value) and "SECRET-KEY-123" not in str(e.value)
    llm = GroqLLM("SECRET-KEY-123", "m", httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404, json={"error": "model not found"}))))
    with pytest.raises(RuntimeError, match="model not found"):
        llm.answer("q", [{"chunk_id": "c", "text": "t"}], allow_refusal=False)


def test_keys_are_cleaned():
    assert _clean_key('  "abc123"\r\n') == "abc123" and _clean_key(None) == ""


class _Crash(Connector):
    name = "crash"
    def invoke(self, case):
        raise RuntimeError("Cohere embed returned HTTP 401: invalid api token")


def test_run_where_every_call_fails_does_not_crash_cli_or_report(tmp_path, capsys):
    db = str(tmp_path / "t.db")
    assert main(["--db", db, "seed-demo"]) == 0
    plugins.register(AppPlugin("crash_app", lambda t: _Crash(), plugins.get("demo_qa").case_checks,
                               plugins.get("demo_qa").run_checks, plugins.get("demo_qa").default_thresholds))
    code = main(["--db", db, "run", "--app", "crash_app", "--testset", "demo_qa", "--seed", "7"])
    out = capsys.readouterr().out
    assert code == 1 and "latency p50=n/a" in out and "ALL calls failed" in out and "HTTP 401" in out
    from evalcore.api import env
    from evalcore.store import Store
    s = Store(db)
    run = s.get_run(s.list_runs()[0][0])
    html = env.get_template("run.html").render(run=run, failing=[])
    assert "target calls failed" in html and "n/a" in html
