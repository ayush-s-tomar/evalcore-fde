"""The live site must never open empty: a committed snapshot is restored instantly into an empty store."""
import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from evalcore import api
from evalcore.store import Store

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "build_seed_db.py"


def load_builder():
    spec = importlib.util.spec_from_file_location("build_seed_db", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def snapshot(tmp_path):
    out = tmp_path / "seed.db"
    done = load_builder().build(out, ("demo",), log=lambda *_: None)
    return out, done


def test_snapshot_records_one_certified_and_one_not_certified_run(snapshot):
    out, done = snapshot
    assert [c for _, c in done] == [True, False]
    store = Store(str(out))
    assert len(store.list_runs()) == 2 and store.get_testset("demo_qa").status == "published"


def test_restore_fills_an_empty_store_and_the_dashboard_shows_the_runs(snapshot, tmp_path, monkeypatch):
    out, _ = snapshot
    monkeypatch.setattr(api, "store", Store(str(tmp_path / "live.db")))
    assert api.store.list_runs() == []
    assert api.restore_snapshot(out) == 2
    html = TestClient(api.app).get("/").text
    assert "No evaluation runs yet" not in html and "CERTIFIED" in html
    rid = api.store.list_runs()[0][0]
    assert TestClient(api.app).get(f"/runs/{rid}").status_code == 200


def test_restore_never_overwrites_existing_runs_and_handles_a_missing_snapshot(snapshot, tmp_path, monkeypatch):
    out, _ = snapshot
    monkeypatch.setattr(api, "store", Store(str(tmp_path / "live.db")))
    assert api.restore_snapshot(tmp_path / "does-not-exist.db") == 0
    assert api.restore_snapshot(out) == 2
    assert api.restore_snapshot(out) == 0  # store is no longer empty: left alone
    assert len(api.store.list_runs()) == 2


def test_startup_uses_the_snapshot_when_seeding_is_on(snapshot, tmp_path, monkeypatch):
    out, _ = snapshot
    monkeypatch.setattr(api, "store", Store(str(tmp_path / "live.db")))
    monkeypatch.setattr(api, "SEED_DB", out)
    monkeypatch.setenv("SEED_DEMO_RUNS", "1")
    started = []
    monkeypatch.setattr("threading.Thread", lambda *a, **k: started.append(1) or type("T", (), {"start": lambda s: None})())
    api.seed_demo_runs()
    assert len(api.store.list_runs()) == 2 and not started  # restored, and the slow fallback never started
