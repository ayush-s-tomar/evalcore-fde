import os
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("EVAL_DB", str(tmp_path / "t.db"))
    import importlib, evalcore.api as api
    importlib.reload(api)
    return TestClient(api.app)


CASES = [{"id": "D01", "input": {"question": "capital of france"}, "expected": {"answer": "paris"}},
         {"id": "U01", "input": {"question": "lottery numbers"}, "expected": {"answer": None}},
         {"id": "L01", "input": {"question": "largest planet"}, "expected": {"answer": "jupiter"}, "origin": "llm"}]


def test_api_review_gate_publish_run_and_report(client):
    assert client.post("/api/testsets", json={"name": "t", "cases": CASES}).status_code == 200
    r = client.post("/api/testsets/t/1/publish")
    assert r.status_code == 409 and r.json()["detail"]["case_ids"] == ["L01"]  # review gate
    client.post("/api/testsets/t/1/review", json={"case_ids": ["L01"], "reviewer": "ayush"})
    pub = client.post("/api/testsets/t/1/publish")
    assert pub.status_code == 200 and len(pub.json()["checksum"]) == 64
    assert client.post("/api/testsets/t/1/review", json={"case_ids": ["L01"], "reviewer": "x"}).status_code == 409  # frozen

    good = client.post("/api/runs", json={"app": "demo_qa", "testset": "t"}).json()
    bad = client.post("/api/runs", json={"app": "demo_qa", "testset": "t", "target": {"broken": "true"}}).json()
    assert good["certified"] is False or good["certified"] is True  # tiny set: ci may be n/a; just must be a bool
    assert bad["certified"] is False and bad["exit_code"] == 1

    html = client.get(bad["report"]).text
    assert "NOT CERTIFIED" in html and "/cases/" in html           # click 1: run page lists failing cases
    case_html = client.get(f"{bad['report']}/cases/D01").text
    assert "expected" in case_html and "results/D01/response/output/answer" in case_html  # click 2: evidence


def test_cli_exit_codes(tmp_path):
    from evalcore.cli import main
    db = str(tmp_path / "c.db")
    assert main(["--db", db, "seed-demo"]) == 0
    assert main(["--db", db, "run", "--app", "demo_qa", "--testset", "demo_qa"]) == 0
    assert main(["--db", db, "run", "--app", "demo_qa", "--testset", "demo_qa", "--target", "broken=true"]) == 1
