"""Option A plugin: RAG policy bot. Connector + retrieval checks + thresholds. Nothing in evalcore/ is touched.
All scores are computed in code from the retrieved chunks. The LLM only writes answers (pinned model, temp 0)."""
from __future__ import annotations

import os
from collections import Counter
from statistics import fmean

from evalcore.checks import CaseCheck, RunCheck
from evalcore.connector import Connector, Response
from evalcore.plugins import AppPlugin, register
from evalcore.stats import bootstrap_ci
from evalcore.verdict import Verdict

from .engine import RagBot, make_embedder, make_llm


# ----------------------------------------------------------------------------- connector
class RagConnector(Connector):
    name = "rag_policy_bot"

    def __init__(self, k=4, refusal="on", embedder="auto", llm="auto", min_score=None):
        self.k, self.refusal = int(k), str(refusal).lower()
        emb = make_embedder(str(embedder))
        env_min = os.getenv("RAG_MIN_SCORE")
        ms = float(min_score) if min_score not in (None, "") else (float(env_min) if env_min else None)
        self.bot = RagBot(emb, make_llm(str(llm)), self.k, self.refusal, ms)

    def describe(self):  # everything pinned, so the report says exactly what was tested
        return {"name": self.name, "k": self.k, "refusal": self.refusal,
                "embedder": self.bot.emb.model_id, "llm": self.bot.llm.model_id if self.bot.llm else "none (extractive)",
                "min_score": self.bot.min_score}

    def invoke(self, case):
        return Response(output=self.bot.answer(case.input["question"]))


# ----------------------------------------------------------------------------- metrics (pure code)
def case_metrics(case, output):
    """None when the question is unanswerable: there is no gold document, so retrieval metrics do not apply."""
    gold = set(case.expected.get("gold_docs") or [])
    if not gold:
        return None
    chunks = output.get("retrieved", [])
    docs = [c["doc_id"] for c in chunks]
    rel = [d in gold for d in docs]
    return {
        "precision": (sum(rel) / len(chunks)) if chunks else 0.0,
        "recall": len(gold & set(docs)) / len(gold),
        "mrr": next((1 / (i + 1) for i, r in enumerate(rel) if r), 0.0),
        "gold": sorted(gold), "docs": docs, "missing": sorted(gold - set(docs)),
        "n_rel": sum(rel), "n": len(chunks),
    }


NA_UNANSWERABLE = "question is unanswerable: no gold document exists, so this retrieval metric does not apply"


class ContextPrecisionAtK(CaseCheck):
    name = "context_precision_at_k"

    def run(self, case, response):
        ev = f"results/{case.id}/response/output/retrieved"
        m = case_metrics(case, response.output)
        if m is None:
            return Verdict.na(self.name, NA_UNANSWERABLE, ev)
        msg = f"{m['n_rel']} of {m['n']} retrieved chunks come from the gold document(s) {m['gold']}"
        if m["n_rel"] == 0:
            return Verdict.failed(self.name, "none of the retrieved chunks come from " + str(m["gold"]), ev, value=0.0)
        return Verdict.passed(self.name, msg, ev, value=m["precision"])


class ContextRecall(CaseCheck):
    name = "context_recall"

    def run(self, case, response):
        ev = f"results/{case.id}/response/output/retrieved"
        m = case_metrics(case, response.output)
        if m is None:
            return Verdict.na(self.name, NA_UNANSWERABLE, ev)
        if not m["missing"]:
            return Verdict.passed(self.name, f"all gold documents {m['gold']} were retrieved", ev, value=m["recall"])
        by_doc = ", ".join(f"{n} from {d}" for d, n in Counter(m["docs"]).items()) or "no chunks"
        who = "which holds" if len(m["missing"]) == 1 else "which hold"
        return Verdict.failed(self.name, f"retrieved {m['n']} chunks ({by_doc}) but none from {', '.join(m['missing'])}, {who} the answer",
                              ev, value=m["recall"])


class MRR(CaseCheck):
    name = "mrr"

    def run(self, case, response):
        ev = f"results/{case.id}/response/output/retrieved"
        m = case_metrics(case, response.output)
        if m is None:
            return Verdict.na(self.name, NA_UNANSWERABLE, ev)
        if m["mrr"] == 0.0:
            return Verdict.failed(self.name, f"no gold document in the top {m['n']} results", ev, value=0.0)
        return Verdict.passed(self.name, f"first relevant chunk at rank {round(1 / m['mrr'])}", ev, value=m["mrr"])


def _low_conf(out):
    margin = abs(out.get("top_score", 0.0) - out.get("min_score", 0.0))
    return f" (low confidence: top score {out['top_score']} is within 0.03 of the refusal threshold {out['min_score']})" if margin < 0.03 else ""


class RefusesUnanswerable(CaseCheck):
    name = "refuses_unanswerable"

    def run(self, case, response):
        ev = f"results/{case.id}/response/output/answer"
        if case.expected.get("answerable", True):
            return Verdict.na(self.name, "question is answerable, so refusal is not what is tested here (see no_over_refusal)", ev)
        out = response.output
        if out.get("refused"):
            return Verdict.passed(self.name, f"correctly refused ({out.get('refusal_reason')})" + _low_conf(out), ev)
        return Verdict.failed(self.name, f"the documents cannot answer this but the bot answered: '{out.get('answer', '')[:90]}'" + _low_conf(out), ev)


class NoOverRefusal(CaseCheck):
    name = "no_over_refusal"

    def run(self, case, response):
        ev = f"results/{case.id}/response/output/answer"
        if not case.expected.get("answerable", True):
            return Verdict.na(self.name, "question is unanswerable, so over-refusal does not apply", ev)
        out = response.output
        if out.get("refused"):
            return Verdict.failed(self.name, f"refused an answerable question ({out.get('refusal_reason')}); top score {out.get('top_score')}", ev)
        return Verdict.passed(self.name, "answered an answerable question", ev)


class RetrievalIntervals(RunCheck):
    """Run-level means with a seeded 95% bootstrap interval. n/a (never 0) when there are too few answerable cases."""
    name = "retrieval_intervals"

    def run(self, cases, responses, seed):
        rows = [case_metrics(c, responses[c.id].output) for c in cases if not responses[c.id].error]
        rows = [r for r in rows if r]
        out = []
        for key in ("precision", "recall", "mrr"):
            name = f"retrieval_{key}_ci"
            vals = [r[key] for r in rows]
            ci = bootstrap_ci(vals, seed=seed)
            if ci is None:
                out.append(Verdict.na(name, f"only {len(vals)} answerable case(s); cannot state an interval", "run_verdicts"))
            else:
                out.append(Verdict.passed(name, f"mean {key} over {len(vals)} answerable questions, 95% bootstrap CI (seed {seed})",
                                          "run_verdicts", value=fmean(vals), ci=ci))
        return out


THRESHOLDS = {"checks": [
    {"check": "context_recall", "metric": "mean_value", "min": 0.90},
    {"check": "context_precision_at_k", "metric": "mean_value", "min": 0.30},
    {"check": "mrr", "metric": "mean_value", "min": 0.80},
    {"check": "retrieval_mrr_ci", "metric": "ci_low", "min": 0.65},
    {"check": "refuses_unanswerable", "metric": "pass_rate", "min": 0.85},
    {"check": "no_over_refusal", "metric": "pass_rate", "min": 0.90},
    {"check": "latency", "metric": "p95_ms", "max": 8000},
]}

register(AppPlugin(
    name="rag",
    make_connector=lambda t: RagConnector(**{k: v for k, v in t.items() if k in ("k", "refusal", "embedder", "llm", "min_score")}),
    case_checks=lambda: [ContextPrecisionAtK(), ContextRecall(), MRR(), RefusesUnanswerable(), NoOverRefusal()],
    run_checks=lambda: [RetrievalIntervals()],
    default_thresholds=THRESHOLDS,
))
