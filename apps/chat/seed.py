"""Create the chat_policy test set. Conversations were AI-drafted => origin 'llm' => unreviewed until a human signs off."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import date
from pathlib import Path

from evalcore.store import Store
from evalcore.testset import Case, TestSet, UnreviewedCasesError

from apps.rag.data import DOCS

from .data import BEHAVIOUR, CASES

NAME = "chat_policy"
REVIEW_PATH = Path(__file__).parent / "review.json"

# Keep reviewer evidence explicit: searching for short facts like "14" or "45"
# across all documents produces false matches (e.g. net-45 invoices).
EVIDENCE_DOCS = {
    "C01": ("hr-annual-leave",), "C02": ("te-hotel-cap",),
    "C03": ("te-expense-submission",), "C04": ("it-password",),
    "C05": ("fin-purchase-approval",), "C06": ("it-incident-response",),
    "C07": ("hr-parental-leave",), "C08": ("te-hotel-cap",),
    "C09": ("hr-sick-leave",), "C10": ("ws-working-hours",),
    "C11": ("hr-probation",), "C23": ("te-expense-submission",),
    "C24": ("ws-visitor",),
}


def cases_hash() -> str:
    """A sign-off is only valid for the exact conversations it was given for."""
    return hashlib.sha256(json.dumps(CASES, sort_keys=True).encode()).hexdigest()


def current_reviewer(path: Path | None = None) -> str | None:
    r = json.loads((path or REVIEW_PATH).read_text())
    if not r.get("reviewer"):
        return None
    if r.get("cases_sha256") != cases_hash():
        print("[review gate] the sign-off does not match the current conversations (they changed, or it was edited by hand).")
        return None
    return r["reviewer"]


def _evidence(case_id):
    """Return the human-verified source document(s) for a case, in corpus order."""
    ids = set(EVIDENCE_DOCS.get(case_id, ()))
    return [d for d in DOCS if d[0] in ids]


def review_interactive(input_fn=input, out=print, path: Path | None = None) -> bool:
    name = input_fn("Your name (recorded as the reviewer): ").strip()
    if not name:
        out("A reviewer name is required.")
        return False
    out(f"\n{len(CASES)} conversations. For each: Enter = correct, n = flag it, q = quit.\n")
    flagged = []
    for i, (cid, cat, turns, facts) in enumerate(CASES, 1):
        out("-" * 78)
        out(f"[{i}/{len(CASES)}] {cid}  category: {cat}")
        for t, variants in enumerate(turns, 1):
            out(f"  User turn {t}: " + "  |  ".join(variants))
        out(f"  Expected : the bot should {BEHAVIOUR[cat]}")
        for g in facts:
            out(f"  Required fact (any of): {g}")
            evidence = _evidence(cid)
            for d in evidence:
                out(f"     evidence {d[0]}: {d[2]}")
            if not evidence:
                out("     !! no policy document contains this fact")
        if cat == "followup":
            out("  Check    : does the LAST user turn only make sense with the earlier turn(s)?")
        if cat in ("unanswerable", "privacy"):
            out("  Check    : do the 40 documents really say nothing about this? (declining is right)")
        ans = input_fn("  OK? [Enter=yes, n=flag, q=quit] ").strip().lower()
        if ans == "q":
            out("Stopped. Nothing was signed off.")
            return False
        if ans == "n":
            flagged.append(cid)
    if flagged:
        out(f"\nFlagged: {', '.join(flagged)}. Fix them in apps/chat/data.py, then run --review again. Nothing was signed off.")
        return False
    (path or REVIEW_PATH).write_text(json.dumps({"reviewer": name, "reviewed_on": date.today().isoformat(), "cases_sha256": cases_hash()}, indent=2) + "\n")
    out(f"\nSigned off by {name}. Now run: .\\scripts\\run_chat.ps1")
    return True


def build_testset(reviewer: str | None = None) -> TestSet:
    ts = TestSet(NAME)
    for cid, cat, turns, facts in CASES:
        ts.add_case(Case(cid, {"category": cat, "turns": turns}, {"behaviour": BEHAVIOUR[cat], "facts": facts}, origin="llm"))
    if reviewer:
        ts.review([c.id for c in ts.cases], reviewer)
    return ts


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if "--review" in argv:
        return 0 if review_interactive() else 1
    if "--print" in argv:
        print(f"{len(CASES)} conversations")
        for cid, cat, turns, facts in CASES:
            print(f"{cid} [{cat}] " + " >> ".join(v[0] for v in turns) + (f"   facts: {facts}" if facts else ""))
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
        store.save_testset(ts)
        print(f"[review gate] {NAME} saved as DRAFT: {len(e.ids)} AI-drafted conversations are unreviewed.")
        print("Next step: python -m apps.chat.seed --review")
        return 0
    store.save_testset(ts)
    print(f"published {NAME}@v{ts.version} reviewer={reviewer} checksum={ts.checksum}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
