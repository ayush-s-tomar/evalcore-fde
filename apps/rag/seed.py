"""Create the rag_policy test set. Questions were AI-drafted => origin 'llm' => unreviewed until a human signs off."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import date
from pathlib import Path

from evalcore.store import Store
from evalcore.testset import Case, TestSet, UnreviewedCasesError

from .data import DOCS, QUESTIONS

NAME = "rag_policy"
REVIEW_PATH = Path(__file__).parent / "review.json"


def questions_hash() -> str:
    """Fingerprint of the exact questions + gold docs. A sign-off is only valid for the content it was given for."""
    return hashlib.sha256(json.dumps(QUESTIONS, sort_keys=True).encode()).hexdigest()


def current_reviewer(path: Path | None = None) -> str | None:
    r = json.loads((path or REVIEW_PATH).read_text())
    if not r.get("reviewer"):
        return None
    if r.get("questions_sha256") != questions_hash():
        print("[review gate] the sign-off does not match the current questions (they changed, or it was edited by hand).")
        return None
    return r["reviewer"]


def review_interactive(input_fn=input, out=print, path: Path | None = None) -> bool:
    """Walk through every question WITH the evidence (the gold document text). Enter = correct, n = flag it."""
    docs = {d[0]: d for d in DOCS}
    name = input_fn("Your name (recorded as the reviewer): ").strip()
    if not name:
        out("A reviewer name is required.")
        return False
    out(f"\n{len(QUESTIONS)} questions. For each one: press Enter if it is correct, type n to flag it, q to quit.\n")
    flagged = []
    for i, (q, gold, ref) in enumerate(QUESTIONS, 1):
        out("-" * 78)
        out(f"[{i}/{len(QUESTIONS)}] Q{i:02d}  {'ANSWERABLE' if gold else 'UNANSWERABLE'}")
        out(f"  Question : {q}")
        if gold:
            out(f"  Reference: {ref}")
            for g in gold:
                out(f"  Gold doc : {g}: {docs[g][2]}")
            out("  Check    : does the gold document really contain the reference answer (all gold docs needed)?")
        else:
            out("  Check    : do the 40 documents really say nothing about this? (a refusal is the right behaviour)")
        ans = input_fn("  OK? [Enter=yes, n=flag, q=quit] ").strip().lower()
        if ans == "q":
            out("Stopped. Nothing was signed off.")
            return False
        if ans == "n":
            flagged.append(f"Q{i:02d}")
    if flagged:
        out(f"\nFlagged: {', '.join(flagged)}. Fix them in apps/rag/data.py, then run --review again. Nothing was signed off.")
        return False
    (path or REVIEW_PATH).write_text(json.dumps(
        {"reviewer": name, "reviewed_on": date.today().isoformat(), "questions_sha256": questions_hash()}, indent=2) + "\n")
    out(f"\nSigned off by {name}. Now run: .\\scripts\\run_rag.ps1")
    return True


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
    if "--review" in argv:
        return 0 if review_interactive() else 1
    if "--print" in argv:
        print(f"{len(DOCS)} documents, {len(QUESTIONS)} questions ({sum(1 for q in QUESTIONS if not q[1])} unanswerable)\n")
        for i, (q, gold, ref) in enumerate(QUESTIONS, 1):
            print(f"Q{i:02d} {'ANSWERABLE' if gold else 'UNANSWERABLE'}\n   {q}\n   gold: {gold or '-'}   reference: {ref or '-'}")
        return 0
    store = Store(os.getenv("EVAL_DB", "data/evalcore.db"))
    if store.latest_version(NAME) >= 1 and store.get_testset(NAME, 1).status == "published":
        print(f"{NAME} already published; skipping")
        return 0
    reviewer = current_reviewer()
    ts = build_testset(reviewer)
    try:
        ts.publish()
    except UnreviewedCasesError as e:
        store.save_testset(ts)  # saved as a DRAFT so the report shows it, but it cannot run
        print(f"[review gate] {NAME} saved as DRAFT: {len(e.ids)} AI-drafted cases are unreviewed.")
        print("Next step: python -m apps.rag.seed --review   (walks you through every question with its evidence)")
        return 0
    store.save_testset(ts)
    print(f"published {NAME}@v{ts.version} reviewer={reviewer} checksum={ts.checksum}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
