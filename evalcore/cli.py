"""CLI. `python -m evalcore.cli run ...` exits 0 when certified, 1 when not (CI-friendly)."""
from __future__ import annotations

import argparse
import json
import os
import sys

from .service import load_thresholds, run_and_certify
from .store import Store
from .testset import UnreviewedCasesError


def _kv(pairs):
    out = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        out[k] = v
    return out


def _load_dotenv(path=".env"):
    """Tiny .env reader (no dependency). Real environment variables win. .env is git-ignored."""
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def main(argv=None) -> int:
    _load_dotenv()
    ap = argparse.ArgumentParser(prog="evalcore")
    ap.add_argument("--db", default=os.getenv("EVAL_DB", "data/evalcore.db"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed-demo", help="create + review + publish the demo test set")
    r = sub.add_parser("run", help="run an app against a published test set and certify")
    r.add_argument("--app", required=True)
    r.add_argument("--testset", required=True, help="name or name@version")
    r.add_argument("--target", nargs="*", help="key=value target config, e.g. broken=true")
    r.add_argument("--thresholds", help="path to thresholds JSON (default: the app's)")
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--out", help="write the full run JSON here")
    a = ap.parse_args(argv)
    store = Store(a.db)

    if a.cmd == "seed-demo":
        import apps  # noqa: F401
        from apps.demo_qa import build_demo_testset
        ts = build_demo_testset()
        try:
            ts.publish()
        except UnreviewedCasesError as e:
            print(f"[expected] {e}")
            ts.review(e.ids, reviewer="ayush")
            ts.publish()
        if store.latest_version(ts.name) >= 1:
            print(f"{ts.name} already seeded; skipping")
            return 0
        store.save_testset(ts)
        print(f"published {ts.name}@v{ts.version} checksum={ts.checksum}")
        return 0

    name, _, ver = a.testset.partition("@")
    run = run_and_certify(store, a.app, name, int(ver) if ver else None, _kv(a.target), a.seed,
                          load_thresholds(a.thresholds) if a.thresholds else None)
    d = run["decision"]
    print(f"run {run['run_id']}  {a.app}  testset {name}@v{run['testset']['version']}  seed={a.seed}")
    lat = run["latency"]
    fmt = lambda x: "n/a" if x is None else f"{x:.2f}ms"  # None means 'no successful call', never 0
    print(f"latency p50={fmt(lat['p50_ms'])} p95={fmt(lat['p95_ms'])} (n={lat['n']})")
    errs = [r for r in run["results"] if r["response"].get("error")]
    if errs:
        print(f"TARGET ERRORS: {len(errs)} of {len(run['results'])} calls failed. First: {errs[0]['case_id']}: {errs[0]['response']['error'][:300]}")
        if len(errs) == len(run["results"]):
            print("ALL calls failed, so this result says nothing about quality. Fix the target (keys? network?) and run again.")
    for o in d["outcomes"]:
        mark = {"pass": "PASS", "fail": "FAIL", "not_applicable": "N/A "}[o["status"]]
        print(f"  [{mark}] {o['check']}.{o['metric']}: {o['reason']}")
    print("CERTIFIED" if d["certified"] else "NOT CERTIFIED", f"(exit {d['exit_code']})")
    if a.out:
        with open(a.out, "w") as f:
            json.dump(run, f, indent=2)
    return d["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
