"""Create the rag_policy test set. Questions were AI-drafted => origin 'llm' => unreviewed until a human signs off."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from evalcore.store import Store
from evalcore.testset import Case, TestSet, UnreviewedCasesError

from .data import DOCS, QUESTIONS

NAME = "rag_policy"


def build_testset(reviewer: str | None = None) -> TestSet:
    ts = TestSet(NAME)
    for i, (q, gold, ref) in enumerate(QUESTIONS, 1):
        ts.add_case(Case(f"Q{i:02d}", {"question": q},
                         {"answerable": bool(gold), "gold_docs": gold, "reference_answer": ref}, origin="llm"))
    if reviewer:
        ts.review([c.id for c in ts.cases], reviewer)
    return ts


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if "--print" in argv:
        print(f"{len(DOCS)} documents, {len(QUESTIONS)} questions ({sum(1 for q in QUESTIONS if not q[1])} unanswerable)\n")
        for i, (q, gold, ref) in enumerate(QUESTIONS, 1):
            print(f"Q{i:02d} {'ANSWERABLE' if gold else 'UNANSWERABLE'}\n   {q}\n   gold: {gold or '-'}   reference: {ref or '-'}")
        return 0
    store = Store(os.getenv("EVAL_DB", "data/evalcore.db"))
    if store.latest_version(NAME) >= 1 and store.get_testset(NAME, 1).status == "published":
        print(f"{NAME} already published; skipping")
        return 0
    reviewer = json.loads((Path(__file__).parent / "review.json").read_text()).get("reviewer")
    ts = build_testset(reviewer)
    try:
        ts.publish()
    except UnreviewedCasesError as e:
        store.save_testset(ts)  # saved as a DRAFT so the report shows it, but it cannot run
        print(f"[review gate] {NAME} saved as DRAFT: {len(e.ids)} AI-drafted cases are unreviewed.")
        print("Read them with `python -m apps.rag.seed --print`, then set \"reviewer\" in apps/rag/review.json.")
        return 0
    store.save_testset(ts)
    print(f"published {NAME}@v{ts.version} reviewer={reviewer} checksum={ts.checksum}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
