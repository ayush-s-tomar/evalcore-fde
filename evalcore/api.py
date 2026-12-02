"""FastAPI service + HTML report. Reviewer path: / -> run page (failing cases + causes) -> case page (evidence)."""
from __future__ import annotations

import os
from pathlib import Path

import jinja2
from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from .service import run_and_certify
from .store import Store
from .testset import Case, ChecksumMismatch, FrozenError, TestSet, UnreviewedCasesError

app = FastAPI(title="EvalCore", description="Pluggable evaluation service for AI applications")
store = Store(os.getenv("EVAL_DB", "data/evalcore.db"))
env = jinja2.Environment(loader=jinja2.FileSystemLoader(Path(__file__).parent / "templates"), autoescape=True)


def _seed():
    import subprocess, sys
    py = sys.executable
    try:
        subprocess.run([py, "-m", "evalcore.cli", "seed-demo"], check=False)
        subprocess.run([py, "-m", "evalcore.cli", "run", "--app", "demo_qa",
                        "--testset", "demo_qa", "--seed", "7"], check=False)
        subprocess.run([py, "-m", "evalcore.cli", "run", "--app", "demo_qa",
                        "--testset", "demo_qa", "--target", "broken=true", "--seed", "7"], check=False)
        subprocess.run([py, "-m", "apps.chat.seed"], check=False)
        for m in ("northwind-ref", "northwind-weak"):
            subprocess.run([py, "-m", "evalcore.cli", "run", "--app", "chat", "--testset", "chat_policy",
                            "--target", f"model={m}", "seed=7", "--seed", "7"], check=False)
        subprocess.run([py, "-m", "apps.ml.seed"], check=False)
        for tgt in (["model=logreg", "sensitive=sex"], ["model=tree", "sensitive=sex"]):
            subprocess.run([py, "-m", "evalcore.cli", "run", "--app", "ml", "--testset", "ml_credit_holdout",
                            "--target", *tgt, "--seed", "7"], check=False)
        subprocess.run([py, "-m", "evalcore.cli", "run", "--app", "ml", "--testset", "ml_credit_drifted",
                        "--target", "model=logreg", "sensitive=sex", "--seed", "7"], check=False)
    except Exception as e:
        print(f"[startup] demo seeding skipped: {e}")


SEED_DB = Path(__file__).resolve().parent.parent / "deploy" / "seed.db"


def restore_snapshot(seed_db=None) -> int:
    """Instant first paint: copy the committed snapshot of recorded runs (scripts/build_seed_db.py) into an EMPTY store.
    Returns how many runs were restored; 0 if there is no snapshot or the store already has runs (never overwrites)."""
    import sqlite3
    seed_db = Path(seed_db or SEED_DB)
    if not seed_db.exists() or store.list_runs():
        return 0
    src = sqlite3.connect(str(seed_db))
    try:
        with store.lock:
            src.backup(store.db)
    finally:
        src.close()
    return len(store.list_runs())


@app.on_event("startup")
def seed_demo_runs():
    """Restore the snapshot (instant). Only if there is none, fall back to re-running the demos in the background (slow)."""
    if os.getenv("SEED_DEMO_RUNS", "1") != "1":
        return
    n = restore_snapshot()
    if n:
        print(f"[startup] restored {n} recorded runs from deploy/seed.db")
        return
    import threading
    threading.Thread(target=_seed, daemon=True).start()

def page(name, **ctx):
    return HTMLResponse(env.get_template(name).render(**ctx))


@app.get("/health")
def health():
    return {"ok": True}


# ---- test sets -------------------------------------------------------------
@app.post("/api/testsets")
def create_testset(body: dict = Body(...)):
    ts = TestSet(body["name"], store.latest_version(body["name"]) + 1)
    for c in body["cases"]:
        ts.add_case(Case(**c))
    store.save_testset(ts)
    return ts.to_dict()


def _draft(name, version):
    try:
        return store.get_testset(name, version)
    except KeyError as e:
        raise HTTPException(404, str(e))


@app.post("/api/testsets/{name}/{version}/review")
def review(name: str, version: int, body: dict = Body(...)):
    ts = _draft(name, version)
    try:
        ts.review(body["case_ids"], body["reviewer"])
        store.save_testset(ts)
    except FrozenError as e:
        raise HTTPException(409, str(e))
    return ts.to_dict()


@app.post("/api/testsets/{name}/{version}/publish")
def publish(name: str, version: int):
    ts = _draft(name, version)
    try:
        ts.publish()
        store.save_testset(ts)
    except UnreviewedCasesError as e:
        raise HTTPException(409, {"error": "unreviewed_cases", "case_ids": e.ids, "message": str(e)})
    except FrozenError as e:
        raise HTTPException(409, str(e))
    return {"name": ts.name, "version": ts.version, "checksum": ts.checksum}


@app.post("/api/testsets/{name}/{version}/fork")
def fork(name: str, version: int):
    new = _draft(name, version).fork()
    new.version = store.latest_version(name) + 1
    store.save_testset(new)
    return new.to_dict()


# ---- runs ------------------------------------------------------------------
@app.post("/api/runs")
def create_run(body: dict = Body(...)):
    try:
        run = run_and_certify(store, body["app"], body["testset"], body.get("version"),
                              body.get("target"), body.get("seed", 0), body.get("thresholds"))
    except KeyError as e:
        raise HTTPException(404, str(e))
    except (FrozenError, ChecksumMismatch) as e:
        raise HTTPException(409, str(e))
    return {"run_id": run["run_id"], "certified": run["decision"]["certified"],
            "exit_code": run["decision"]["exit_code"], "verdict_digest": run["verdict_digest"],
            "latency": run["latency"], "outcomes": run["decision"]["outcomes"], "report": f"/runs/{run['run_id']}"}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    try:
        return store.get_run(run_id)
    except KeyError:
        raise HTTPException(404, "run not found")


# ---- HTML report -----------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def index():
    return page("index.html", runs=store.list_runs(), testsets=store.list_testsets())


@app.get("/runs/{run_id}", response_class=HTMLResponse)
def run_page(run_id: str):
    try:
        run = store.get_run(run_id)
    except KeyError:
        raise HTTPException(404, "run not found")
    failing = [{"case_id": r["case_id"], **v} for r in run["results"] for v in r["verdicts"]
               if v["status"] in ("fail", "error")]
    return page("run.html", run=run, failing=failing)


@app.get("/runs/{run_id}/cases/{case_id}", response_class=HTMLResponse)
def case_page(run_id: str, case_id: str):
    try:
        run = store.get_run(run_id)
    except KeyError:
        raise HTTPException(404, "run not found")
    case = next((r for r in run["results"] if r["case_id"] == case_id), None)
    if not case:
        raise HTTPException(404, "case not found")
    return page("case.html", run=run, case=case)


# Option C: the prediction endpoint that the ML evaluation targets (POST /ml/predict/{model})
try:
    from apps.ml.server import router as _ml_router
    app.include_router(_ml_router)
except Exception as _e:  # never stop the core from starting
    print(f"[api] ml endpoint not mounted: {_e}")
