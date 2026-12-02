"""Build deploy/seed.db: a snapshot of recorded evaluation runs that the server restores at boot.

Why: Render's free instance has 0.1 CPU and sleeps after 15 idle minutes. Re-running every evaluation at boot took minutes,
so a reviewer could open an EMPTY dashboard. The snapshot makes the first page load show every run immediately.
The snapshot is just the output of the same CLI/runner you use locally (seed 7), recorded once, and every run page still
shows its target config, test-set checksum and verdict digest. New runs can still be created on the live site (POST /api/runs).

Usage (from the repo folder, venv active):
    python scripts/build_seed_db.py                 # demo_qa + chat + ml, plus the LIVE rag runs if COHERE/GROQ keys are in .env
    python scripts/build_seed_db.py --no-rag        # offline only
    python scripts/build_seed_db.py --only demo,chat
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "deploy" / "seed.db"

PLAN = {
    "demo": [("demo_qa", "demo_qa", {}), ("demo_qa", "demo_qa", {"broken": "true"})],
    "chat": [("chat", "chat_policy", {"model": m, "seed": "7"}) for m in ("northwind-ref", "northwind-ref-v1", "northwind-weak")],
    "ml": [("ml", "ml_credit_holdout", {"model": "logreg", "sensitive": "sex"}),
           ("ml", "ml_credit_holdout", {"model": "forest", "sensitive": "sex"}),
           ("ml", "ml_credit_holdout", {"model": "tree", "sensitive": "sex"}),
           ("ml", "ml_credit_drifted", {"model": "logreg", "sensitive": "sex"}),
           ("ml", "ml_credit_holdout", {"model": "logreg"})],
    "rag": [("rag", "rag_policy", {"k": "4", "refusal": "on"}), ("rag", "rag_policy", {"k": "1", "refusal": "off"})],
}


def build(out_path, groups=("demo", "chat", "ml", "rag"), log=print, seed=7):
    """Create a fresh snapshot at out_path. Returns [(label, certified)]. Needs a signed review for rag and chat."""
    from evalcore.cli import _load_dotenv, main as cli_main
    from evalcore.service import run_and_certify
    from evalcore.store import Store

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    for ext in ("", "-journal", "-wal", "-shm"):
        Path(str(out_path) + ext).unlink(missing_ok=True)
    saved = {k: os.environ.get(k) for k in ("EVAL_DB", "RAG_MIN_SCORE")}
    os.environ["EVAL_DB"] = str(out_path)
    store, done = Store(str(out_path)), []
    try:
        if "demo" in groups:
            cli_main(["--db", str(out_path), "seed-demo"])
        if "chat" in groups:
            from apps.chat.seed import main as seed_chat
            seed_chat([])
        if "ml" in groups:
            from apps.ml.seed import main as seed_ml
            seed_ml()
        if "rag" in groups:
            _load_dotenv()
            if os.getenv("COHERE_API_KEY") and os.getenv("GROQ_API_KEY"):
                os.environ["RAG_MIN_SCORE"] = os.getenv("RAG_MIN_SCORE") or "0.524"  # same value run_rag.ps1 uses for Cohere
                from apps.rag.seed import main as seed_rag
                seed_rag([])
            else:
                log("[skip] rag: COHERE_API_KEY / GROQ_API_KEY not found, so no LIVE rag runs in this snapshot")
                groups = tuple(g for g in groups if g != "rag")
        for g in ("demo", "chat", "ml", "rag"):
            if g not in groups:
                continue
            for app, testset, target in PLAN[g]:
                run = run_and_certify(store, app, testset, None, dict(target), seed)
                verdict = "CERTIFIED" if run["decision"]["certified"] else "NOT CERTIFIED"
                label = f"{app:8} {testset:18} {target}"
                log(f"[run] {label:90} {verdict}")
                done.append((label, run["decision"]["certified"]))
        store.db.commit()
        store.db.execute("VACUUM")
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return done


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    groups = ["demo", "chat", "ml", "rag"]
    if "--no-rag" in argv:
        groups.remove("rag")
    if "--only" in argv:
        groups = argv[argv.index("--only") + 1].split(",")
    done = build(OUT, tuple(groups))
    size = OUT.stat().st_size / 1024
    print(f"\nwrote {OUT.relative_to(ROOT)}  ({len(done)} runs, {size:.0f} KB)")
    print("Next: git add deploy/seed.db ; git commit ; git push   (Render redeploys and restores it at boot)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
