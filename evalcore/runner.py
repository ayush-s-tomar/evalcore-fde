"""Runner: test set -> connector -> checks -> Run. Never crashes on a bad target or a bad check."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import time
import uuid
from datetime import datetime, timezone

from .checks import CaseCheck, RunCheck
from .connector import Connector, Response
from .stats import latency_summary
from .testset import TestSet
from .verdict import Verdict


def _digest(results, run_verdicts) -> str:
    """Hash of everything that must be reproducible. Latency is deliberately excluded (it is noise)."""
    rows = [(r["case_id"], v["check"], v["status"], v["reason"], v["value"])
            for r in results for v in r["verdicts"]]
    rows += [(None, v["check"], v["status"], v["reason"],
              None if v["value"] is None else round(v["value"], 9)) for v in run_verdicts]
    return hashlib.sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()


def execute(ts: TestSet, connector: Connector, case_checks: list[CaseCheck],
            run_checks: list[RunCheck] | None = None, seed: int = 0, app: str = "") -> dict:
    ts.verify()  # published + checksum intact, or we refuse to run
    run_checks = run_checks or []
    responses: dict[str, Response] = {}
    results = []

    for case in sorted(ts.cases, key=lambda c: c.id):  # fixed order => reproducible
        t0 = time.perf_counter()
        try:
            resp = connector.invoke(case)
        except Exception as e:  # target crashed: record it, keep going
            resp = Response(error=f"{type(e).__name__}: {e}")
        if resp.latency_ms is None:
            resp.latency_ms = (time.perf_counter() - t0) * 1000
        responses[case.id] = resp

        verdicts: list[Verdict] = []
        for chk in case_checks:
            ev = f"results/{case.id}/response"
            if resp.error:
                v = Verdict.error(chk.name, f"target call failed: {resp.error}", f"{ev}/error", case_id=case.id)
            else:
                try:
                    v = chk.run(case, resp)
                    if v.case_id is None:
                        v = dataclasses.replace(v, case_id=case.id)
                except Exception as e:  # a crashed check is an ERROR (counts as fail), never skipped
                    v = Verdict.error(chk.name, f"check crashed: {type(e).__name__}: {e}", ev, case_id=case.id)
            verdicts.append(v)
        results.append({
            "case_id": case.id, "input": case.input, "expected": case.expected, "origin": case.origin,
            "response": {"output": resp.output, "latency_ms": resp.latency_ms,
                         "ttft_ms": resp.ttft_ms, "error": resp.error},
            "verdicts": [v.to_dict() for v in verdicts],
        })

    run_verdicts = []
    for rc in run_checks:
        try:
            run_verdicts += [v.to_dict() for v in rc.run(ts.cases, responses, seed)]
        except Exception as e:
            run_verdicts.append(Verdict.error(rc.name, f"run check crashed: {type(e).__name__}: {e}",
                                              "run_verdicts").to_dict())

    ok = [r.latency_ms for r in responses.values() if not r.error]
    ttft = [r.ttft_ms for r in responses.values() if not r.error and r.ttft_ms is not None]
    return {
        "run_id": uuid.uuid4().hex[:12],
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "app": app, "seed": seed,
        "testset": {"name": ts.name, "version": ts.version, "checksum": ts.checksum},
        "target": connector.describe(),
        "latency": latency_summary(ok),                   # p50 / p95 only
        "ttft": latency_summary(ttft) if ttft else None,  # None, not 0, when not measured
        "results": results, "run_verdicts": run_verdicts,
        "verdict_digest": _digest(results, run_verdicts),
    }
