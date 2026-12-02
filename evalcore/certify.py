"""Thresholds (config) -> certified / not certified -> exit code 0 / 1.

Honesty rules:
  * pass_rate counts errors as fails and EXCLUDES not_applicable (n/a is not 0).
  * a threshold whose metric can't be computed is not_applicable, with the reason.
  * a REQUIRED threshold (default) that is n/a blocks certification: we can't certify what we didn't measure.
"""
from __future__ import annotations

import math
from statistics import fmean


def summarize(run: dict) -> dict:
    per: dict[str, dict] = {}
    for r in run["results"]:
        for v in r["verdicts"]:
            s = per.setdefault(v["check"], {"pass": 0, "fail": 0, "error": 0, "not_applicable": 0, "values": []})
            s[v["status"]] += 1
            if v["value"] is not None:
                s["values"].append(v["value"])
    out = {}
    for name, s in per.items():
        applicable = s["pass"] + s["fail"] + s["error"]
        out[name] = {
            "kind": "case", "pass": s["pass"], "fail": s["fail"], "error": s["error"],
            "not_applicable": s["not_applicable"], "applicable": applicable,
            "pass_rate": (s["pass"] / applicable) if applicable else None,  # None, never 0
            "mean_value": (sum(s["values"]) / (len(s["values"]) + s["error"])) if (s["values"] or s["error"]) else None,  # errors count as 0 = fail
        }
    for v in run["run_verdicts"]:
        out[v["check"]] = {
            "kind": "run", "status": v["status"], "reason": v["reason"], "evidence": v["evidence"],
            "value": v["value"], "ci": v["ci"], "ci_low": v["ci"][0] if v["ci"] else None,
            "ci_high": v["ci"][1] if v["ci"] else None,
        }
    out["latency"] = {"kind": "latency", **run["latency"]}
    if run.get("ttft"):
        out["ttft"] = {"kind": "latency", **run["ttft"]}
    return out


def evaluate(run: dict, thresholds: dict) -> dict:
    summary = summarize(run)
    outcomes = []
    for t in thresholds["checks"]:
        name, metric, required = t["check"], t["metric"], t.get("required", True)
        s = summary.get(name)
        observed, status, reason = None, None, ""
        if s is None:
            status, reason = "not_applicable", f"check '{name}' produced no results"
        elif s["kind"] == "run" and s["status"] == "error":
            status, reason = "fail", f"run check errored: {s['reason']}"  # error = fail
        else:
            observed = s.get(metric)
            if observed is None:
                reason = (s.get("reason") if s["kind"] == "run" else None) or f"'{metric}' not computable (no applicable cases)"
                status = "not_applicable"
            elif isinstance(observed, (int, float)) and not math.isfinite(observed):
                status, reason = "fail", f"'{metric}' is non-finite ({observed!r}); refusing to certify it"
        if status is None:
            lo, hi = t.get("min"), t.get("max")
            ok = (lo is None or observed >= lo) and (hi is None or observed <= hi)
            status = "pass" if ok else "fail"
            want = " and ".join(x for x in (f">= {lo}" if lo is not None else "", f"<= {hi}" if hi is not None else "") if x)
            reason = f"{metric}={observed:.4g}, required {want}"
        blocks = status == "fail" or (status == "not_applicable" and required)
        outcomes.append({"check": name, "metric": metric, "observed": observed, "status": status,
                         "reason": reason, "required": required, "blocks_certification": blocks,
                         "min": t.get("min"), "max": t.get("max")})
    certified = not any(o["blocks_certification"] for o in outcomes)
    return {"certified": certified, "exit_code": 0 if certified else 1, "outcomes": outcomes}
