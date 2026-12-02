# EvalCore: pluggable evaluation service for AI applications

One core runs frozen test sets, scores each case with an honest verdict, certifies or refuses to certify against thresholds, and produces a report. A new application = one connector + some checks + `register()`. The core does not change.

**Live report:** https://evalcore-fde.onrender.com  |  **API docs:** https://evalcore-fde.onrender.com/docs

## Results (seed 7)

| App | Target | Verdict | Why |
|---|---|---|---|
| demo_qa | good | CERTIFIED (exit 0) | all checks pass |
| demo_qa | broken | NOT CERTIFIED (exit 1) | answer and refusal checks fail |
| rag (live Cohere + Groq) | k=4, refusal on | CERTIFIED (exit 0) | passes narrowly: no_over_refusal = 0.90 vs 0.90 bar |
| rag | k=1, refusal off | NOT CERTIFIED (exit 1) | refuses 0% of unanswerable questions |
| chat | reference v2 | CERTIFIED (exit 0) | all checks pass |
| chat | reference v1 | NOT CERTIFIED (exit 1) | context_retained 0.6 vs 0.8 |
| chat | weak bot | NOT CERTIFIED (exit 1) | leaks the secret code, ignores history |

Two live RAG runs gave the same `verdict_digest` (reproducible).

## Honesty rules (enforced in code, tested)

- Frozen test sets with SHA-256 checksum; an edit creates a new version.
- AI-drafted cases need a human sign-off bound to the exact content before publish.
- Verdicts: pass / fail / not_applicable / error, each with reason and evidence. n/a is never 0. An error counts as a fail.
- Latency is p50/p95, never the mean. No successful call shows "n/a", not 0.
- Thresholds live in config; certified or not maps to exit 0 or 1.
- Same test set + same target + same seed = same verdict digest.
- Report: failing case and its cause in two clicks.

## Layout

    evalcore/    CORE: testset, runner, verdicts, certify, stats, store, api, report
    apps/        demo_qa, rag, chat (connector + checks each)
    tests/       49 tests
    thresholds/  per-check thresholds (JSON)
    scripts/     run_rag.ps1, run_chat.ps1

## Run locally

    pip install -r requirements.txt
    python -m evalcore.cli seed-demo
    python -m evalcore.cli run --app demo_qa --testset demo_qa --seed 7
    python -m apps.rag.preflight          # needs COHERE_API_KEY and GROQ_API_KEY in .env
    python -m apps.rag.seed --review      # human sign-off, then:
    .\scripts\run_rag.ps1
    python -m apps.chat.seed --review
    .\scripts\run_chat.ps1
    uvicorn evalcore.api:app --port 8000
    pytest -q
## Known limits

- The chat reference bots are offline; the live Groq variant is optional.
- The RAG corpus is small and synthetic, so MRR is 1.0 with a [1, 1] interval.
- The Render free plan resets its database on restart; demo runs are re-seeded at boot.
- Option C (ML) is not built.


