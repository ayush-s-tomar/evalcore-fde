# EvalCore: pluggable evaluation service for AI applications

EvalCore runs frozen test sets against AI or ML applications, scores each case with explicit verdicts, applies configurable certification thresholds, and produces a report. A new application is added as a connector plus checks and registration; the evaluation core stays unchanged.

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
| ml | logistic regression, held-out set, sex declared | CERTIFIED (exit 0) | AUC CI lower bound 0.689; ECE 0.066; PSI 0.130 |
| ml | random forest, held-out set, sex declared | CERTIFIED (exit 0) | AUC CI lower bound 0.711; ECE 0.053 |
| ml | unpruned decision tree, held-out set | NOT CERTIFIED (exit 1) | AUC CI lower bound 0.602; ECE 0.283 |
| ml | logistic regression, injected drift | NOT CERTIFIED (exit 1) | maximum univariate PSI 3.345, above the 0.25 threshold |

Two live RAG runs gave the same `verdict_digest` (reproducible).

Results are reproducible local demonstrations with seed 7. Target, dataset, environment and sample size matter; these are not general production-performance claims. Chat targets are local deterministic fixtures, so their sub-millisecond latency is not representative of a real LLM API.

## Honesty rules (enforced in code, tested)

- Frozen test sets with SHA-256 checksum; an edit creates a new version.
- AI-drafted cases need a human sign-off bound to the exact content before publish. The chat reviewer uses explicitly associated policy documents rather than guessing evidence from short numbers.
- Verdicts: pass / fail / not_applicable / error, each with reason and evidence. n/a is never 0. An error counts as a fail.
- Undefined/non-finite ML measurements cannot certify a run. AUC intervals use class-stratified bootstrap resampling; AUC is not applicable if the evaluation set has only one label class.
- Latency is p50/p95, never the mean. No successful call shows "n/a", not 0.
- Thresholds live in config; certified or not maps to exit 0 or 1.
- Same test set + same target + same seed = same verdict digest.
- Report: failing case and its cause in two clicks.

## Layout

    evalcore/    CORE: testset, runner, verdicts, certify, stats, store, api, report
    apps/        demo_qa, rag, chat, ml (each app supplies its connector/checks)
    tests/       Offline tests for core and all application tracks
    thresholds/  per-check thresholds (JSON)
    scripts/     PowerShell run scripts for RAG, chat and ML

## Run locally

    python -m venv .venv
    # Linux/macOS: source .venv/bin/activate
    # Windows PowerShell: .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python -m evalcore.cli seed-demo
    python -m evalcore.cli run --app demo_qa --testset demo_qa --seed 7
    pytest -q
    python -m apps.chat.seed --review
    .\scripts\run_chat.ps1
    .\scripts\run_ml.ps1
    # Optional live RAG run; set COHERE_API_KEY and GROQ_API_KEY in a local .env first
    python -m apps.rag.preflight          # needs COHERE_API_KEY and GROQ_API_KEY in .env
    python -m apps.rag.seed --review      # human sign-off, then:
    .\scripts\run_rag.ps1
    uvicorn evalcore.api:app --port 8000

The committed German Credit CSV means ML evaluation does not need pandas or a runtime dataset download. The optional RAG live path needs provider credentials; chat and ML reference demos run offline.

The `.ps1` demo scripts below are for Windows PowerShell. On other systems, run the equivalent `python -m evalcore.cli run` command with the selected application, test set and target.

## Known limits

- RAG uses a small synthetic policy corpus; its perfect retrieval score and narrow threshold pass are demonstrations, not evidence of broad generalization.
- The chat reference bots are deterministic offline fixtures; the live Groq variant is optional.
- The ML benchmark is a demonstration on the public German Credit dataset. The holdout and drifted test sets use the same held-out rows, with controlled input changes for the drift example; this is not independent external validation.
- ML fairness measurements are descriptive checks, not legal determinations. Small groups can make checks not applicable. `personal_status` (which encodes sex and marital status) is excluded from model features and used only to derive a declared evaluation attribute.
- PSI is a univariate feature-distribution screen; it does not establish model performance degradation or detect every kind of drift.
- On the deployment, the Render free plan may reset its local database on restart; demo runs are re-seeded at startup. Do not treat this as durable production storage.
