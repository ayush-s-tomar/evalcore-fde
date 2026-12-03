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

## Architecture

```mermaid
flowchart LR
    subgraph APPS["apps/ - one connector + checks per application"]
        direction TB
        DEMO["demo_qa"]
        RAG["rag: Cohere + Groq"]
        CHAT["chat: OpenAI-compatible endpoint"]
        ML["ml: scikit-learn models"]
    end
    subgraph CORE["evalcore/ - shared, application-agnostic"]
        TS["Frozen test set<br/>SHA-256 + review gate"] --> RUN["Runner<br/>seeded, errors caught"]
        RUN --> VER["Verdicts<br/>pass / fail / n-a / error"]
        VER --> AGG["Aggregate<br/>rates, p50/p95, bootstrap CIs"]
        AGG --> CERT["Certify against<br/>thresholds JSON"]
        CERT --> CLI["CLI exit code 0 / 1"]
        CERT --> UI["Report UI + API"]
        RUN --> DB[("SQLite store")]
    end
    APPS -->|"invoke(case) + checks"| RUN
```

The runner, verdicts, statistics, certification and report contain no application-specific code. The only places that mention applications are the plugin registry import, the demo seeding and the optional /ml prediction-endpoint mount in evalcore/api.py. A new application is a connector, its checks and a `register()` call.

## Review in two minutes

1. Open the live report, then pick any NOT CERTIFIED run (for example chat with the weak bot).
2. Open a failing case: it shows the transcript, the failing check, the reason and the evidence pointer.
3. Compare with the CERTIFIED run of the same application: same frozen test set (same checksum), different target.

## Deploy (Render) and the recorded runs

Start command: `uvicorn evalcore.api:app --host 0.0.0.0 --port $PORT`. Render's free instance has 0.1 CPU and sleeps when idle, so re-running every evaluation at boot took minutes and could leave the dashboard empty. The server therefore restores `deploy/seed.db`, a snapshot of runs recorded locally with `python scripts/build_seed_db.py` (seed 7), in about a second. Each run page still shows its target config, test-set checksum and verdict digest. New runs can be created on the live site through the API. To refresh the snapshot, run the script and commit `deploy/seed.db`. Live demo guide: [docs/DEMO.md](docs/DEMO.md).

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
- On the deployment, the Render free plan may reset its local database on restart; the recorded runs are restored at startup from deploy/seed.db. Do not treat this as durable production storage.
- The live site's runs are restored from `deploy/seed.db`, a snapshot recorded locally (the rag rows are present only if the snapshot was built with live Cohere and Groq keys). They are recordings, not computed on the server at boot.
- The chat reference bot v2 was fixed after v1 failed two follow-up cases on this frozen test set, so its CERTIFIED result is a regression check, not an independent measurement of quality.
- Option B live check (2 Dec 2026): the chat connector was also run against a live bot (retrieval plus Groq, target northwind-groq, seed 7): CERTIFIED on 24 conversations, latency p50 1082 ms and p95 1315 ms. Live model output is not guaranteed identical between calls, so treat this as a recorded run.
- Time to first token (listed for the chat option in the brief) is not measured yet. The core can carry and report it (p50/p95), but the chat connector does not stream: the offline fixtures do not stream and the live Groq variant is called without streaming. It is therefore reported as not measured, never as 0.

## Documentation
- Technical documentation, architecture and flow diagrams, design decisions, what was cut: docs/TECHNICAL.md
- Research and reflection: docs/REFLECTION.md
- AI usage log: AI_LOG.md
- Live demo guide: docs/DEMO.md

## Example inputs and outputs

A test case as stored in a frozen test set (RAG, abridged):

    {"id": "Q27", "input": {"question": "How much notice do I give if I resign during probation versus after probation?"},
     "expected": {"answerable": true, "gold_docs": ["hr-probation", "hr-notice-resignation"]},
     "origin": "llm", "reviewed": true}

Start a run through the API (abridged request; the response carries run_id, certified, exit_code, verdict_digest, latency p50/p95, the per-threshold outcomes and a report link):

    POST /api/runs
    {"app": "ml", "testset": "ml_credit_holdout", "target": {"model": "logreg", "sensitive": "sex"}, "seed": 7}

Example of a CERTIFIED run (exit code 0):

    python -m evalcore.cli run --app ml --testset ml_credit_holdout --target model=logreg sensitive=sex --seed 7
    latency p50=0.23ms p95=0.27ms (n=300)
      [PASS] prediction_valid.pass_rate: pass_rate=1, required >= 1.0
      [PASS] auc.ci_low: ci_low=0.6864, required >= 0.65
      [PASS] accuracy.ci_low: ci_low=0.6767, required >= 0.65
      [PASS] f1.ci_low: ci_low=0.7739, required >= 0.72
      [PASS] ece.value: value=0.06587, required <= 0.1
      [PASS] fairness_selection_ratio.value: value=0.8963, required >= 0.8
      [PASS] fairness_equal_opportunity_gap.value: value=0.02667, required <= 0.15
      [PASS] drift_psi.value: value=0.1297, required <= 0.25
      [PASS] latency.p95_ms: p95_ms=0.2702, required <= 3000
    CERTIFIED (exit 0)

Example of a NOT CERTIFIED run (exit code 1), an unpruned decision tree on the same frozen test set:

    python -m evalcore.cli run --app ml --testset ml_credit_holdout --target model=tree sensitive=sex --seed 7
    latency p50=0.18ms p95=0.20ms (n=300)
      [PASS] prediction_valid.pass_rate: pass_rate=1, required >= 1.0
      [FAIL] auc.ci_low: ci_low=0.5979, required >= 0.65
      [PASS] accuracy.ci_low: ci_low=0.6667, required >= 0.65
      [PASS] f1.ci_low: ci_low=0.7571, required >= 0.72
      [FAIL] ece.value: value=0.2833, required <= 0.1
      [PASS] fairness_selection_ratio.value: value=0.9646, required >= 0.8
      [PASS] fairness_equal_opportunity_gap.value: value=0.07667, required <= 0.15
      [PASS] drift_psi.value: value=0.1297, required <= 0.25
      [PASS] latency.p95_ms: p95_ms=0.2026, required <= 3000
    NOT CERTIFIED (exit 1)

## Setup and API dependencies

- Python 3.12 or newer, then pip install -r requirements.txt. Tests: pytest -q (offline, no keys needed).
- Chat reference bots and the ML option run fully offline. The ML option uses scikit-learn and numpy and a committed copy of the public German Credit CSV.
- Only the optional live RAG and live chat runs need API keys, set in a local .env file that is git-ignored: COHERE_API_KEY (embeddings, a free trial key is enough) and GROQ_API_KEY (answer generation, model openai/gpt-oss-20b, temperature 0).
- python -m apps.rag.preflight checks both keys before a live run, and prints their lengths and HTTP status, never the keys.

## What I would add with more time

- Durable storage (Postgres) and background runs, so a reviewer can start and watch a full evaluation on the live site instead of seeing recorded runs.
- A larger corpus with chunk-level gold labels, and a real model comparison for options A and B instead of offline reference bots.
- Streaming endpoints so time to first token is measured on a real stream.
- A CI job that uses the certified / not-certified exit code to block a release automatically.
- Authentication and multiple projects.
