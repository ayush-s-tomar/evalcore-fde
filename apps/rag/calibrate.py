"""Pick the refusal threshold from a separate DEV set (never the test set), so we don't tune on what we score."""
from __future__ import annotations

import os

from .data import DEV_QUESTIONS
from .engine import RagBot, make_embedder


def main():
    emb = make_embedder("auto")
    bot = RagBot(emb, None, k=1, refusal="off")
    ans, unans = [], []
    for q, gold, _ in DEV_QUESTIONS:
        s = bot.answer(q)["top_score"]
        (ans if gold else unans).append((s, q))
    print(f"embedder: {emb.model_id}")
    print("ANSWERABLE   top scores:", sorted(round(s, 3) for s, _ in ans))
    print("UNANSWERABLE top scores:", sorted(round(s, 3) for s, _ in unans))
    cands = sorted({round(s, 3) for s, _ in ans + unans})
    best = max(cands, key=lambda t: sum(s >= t for s, _ in ans) + sum(s < t for s, _ in unans))
    lo, hi = max(s for s, _ in unans), min(s for s, _ in ans)
    thr = round((lo + hi) / 2, 3) if lo < hi else best
    print(("Cleanly separable" if lo < hi else "OVERLAP: no perfect threshold") + f". Suggested RAG_MIN_SCORE={thr}")
    print(f'PowerShell:  $env:RAG_MIN_SCORE="{thr}"      Render env var: RAG_MIN_SCORE={thr}')


if __name__ == "__main__":
    main()
