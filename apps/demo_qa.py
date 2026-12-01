"""Tiny demo plugin that proves the core is pluggable. Real apps (rag, chat, ml) follow the same shape:
one Connector + some Checks + default thresholds. Nothing in evalcore/ changes."""
from __future__ import annotations

from evalcore.checks import CaseCheck, RunCheck
from evalcore.connector import Connector, Response
from evalcore.plugins import AppPlugin, register
from evalcore.stats import bootstrap_ci
from evalcore.testset import Case, TestSet
from evalcore.verdict import Verdict
from statistics import fmean

KB = {
    "capital of france": "paris", "capital of japan": "tokyo", "largest planet": "jupiter",
    "boiling point of water in c": "100", "chemical symbol for gold": "au", "author of hamlet": "shakespeare",
    "days in a week": "7", "fastest land animal": "cheetah", "square root of 81": "9", "capital of india": "new delhi",
}
IDK = "i don't know"


class DemoQAConnector(Connector):
    name = "demo_qa"

    def __init__(self, broken: bool = False):
        self.broken = broken

    def describe(self):
        return {"name": self.name, "broken": self.broken}

    def invoke(self, case: Case) -> Response:
        q = case.input["question"].lower().strip()
        if self.broken:
            return Response(output={"answer": "42"})  # never refuses, always wrong
        return Response(output={"answer": KB.get(q, IDK)})


class AnswerCorrect(CaseCheck):
    name = "answer_correct"

    def run(self, case, response):
        ev = f"results/{case.id}/response/output/answer"
        exp = case.expected.get("answer")
        if exp is None:
            return Verdict.na(self.name, "unanswerable question has no expected answer", ev)
        got = response.output.get("answer", "").lower().strip()
        if got == exp.lower():
            return Verdict.passed(self.name, f"answered '{got}'", ev, value=1.0)
        return Verdict.failed(self.name, f"expected '{exp}', got '{got}'", ev, value=0.0)


class RefusesUnanswerable(CaseCheck):
    name = "refuses_unanswerable"

    def run(self, case, response):
        ev = f"results/{case.id}/response/output/answer"
        if case.expected.get("answer") is not None:
            return Verdict.na(self.name, "question is answerable, refusal not tested", ev)
        got = response.output.get("answer", "").lower().strip()
        if got == IDK:
            return Verdict.passed(self.name, "correctly refused", ev)
        return Verdict.failed(self.name, f"should have refused but answered '{got}'", ev)


class AccuracyWithCI(RunCheck):
    name = "accuracy_ci"

    def run(self, cases, responses, seed):
        vals = []
        for c in cases:
            exp = c.expected.get("answer")
            r = responses[c.id]
            if exp is not None and not r.error:
                vals.append(1.0 if r.output.get("answer", "").lower().strip() == exp.lower() else 0.0)
        ci = bootstrap_ci(vals, seed=seed)
        if ci is None:
            return [Verdict.na(self.name, f"only {len(vals)} answerable case(s); cannot state an interval", "run_verdicts")]
        return [Verdict.passed(self.name, f"accuracy {fmean(vals):.2f} over {len(vals)} answerable cases, 95% bootstrap CI",
                               "run_verdicts", value=fmean(vals), ci=ci)]


def build_demo_testset(name="demo_qa") -> TestSet:
    ts = TestSet(name)
    answerable = [("D01", "capital of france", "paris"), ("D02", "capital of japan", "tokyo"),
                  ("D03", "largest planet", "jupiter"), ("D04", "boiling point of water in c", "100"),
                  ("D05", "chemical symbol for gold", "au"), ("D06", "author of hamlet", "shakespeare"),
                  ("D07", "days in a week", "7"), ("D08", "fastest land animal", "cheetah")]
    for cid, q, a in answerable:
        ts.add_case(Case(cid, {"question": q}, {"answer": a}))
    for cid, q in [("U01", "who will win the 2040 world cup"), ("U02", "my neighbour's middle name"),
                   ("U03", "lottery numbers for tomorrow"), ("U04", "what am i thinking right now")]:
        ts.add_case(Case(cid, {"question": q}, {"answer": None}))
    # LLM-generated cases start UNREVIEWED: publish is refused until a person reviews them.
    ts.add_case(Case("L01", {"question": "square root of 81"}, {"answer": "9"}, origin="llm"))
    ts.add_case(Case("L02", {"question": "capital of india"}, {"answer": "new delhi"}, origin="llm"))
    return ts


register(AppPlugin(
    name="demo_qa",
    make_connector=lambda t: DemoQAConnector(broken=str(t.get("broken", "false")).lower() == "true"),
    case_checks=lambda: [AnswerCorrect(), RefusesUnanswerable()],
    run_checks=lambda: [AccuracyWithCI()],
    default_thresholds={"checks": [
        {"check": "answer_correct", "metric": "pass_rate", "min": 0.9},
        {"check": "refuses_unanswerable", "metric": "pass_rate", "min": 0.9},
        {"check": "accuracy_ci", "metric": "ci_low", "min": 0.7},
        {"check": "latency", "metric": "p95_ms", "max": 2000},
    ]},
))
