# EvalCore: pluggable evaluation service for AI applications

EvalCore runs frozen test sets against AI or ML applications, scores each case with explicit verdicts, applies configurable certification thresholds, and produces a report. A new application is added as a connector plus checks and registration; the shared evaluation core stays unchanged.

**Live frontend:** https://evalcore-fde.onrender.com  |  **Backend/API docs:** https://evalcore-fde.onrender.com/docs  |  **Health:** https://evalcore-fde.onrender.com/health

## Demonstration results (seed 7)

| Track | Target | Verdict | Evidence summary |
|---|---|---|---|
| Core smoke test | `demo_qa` good | CERTIFIED (exit 0) | All checks pass. |
| Core smoke test | `demo_qa` broken | NOT CERTIFIED (exit 1) | Answer and refusal checks fail. |
| A · RAG | Cohere embeddings + Groq generation, `k=4`, refusal on | CERTIFIED (exit 0) | Passes narrowly: no-over-refusal is 0.90 against a 0.90 bar. This live-provider run is included in the deployed `deploy/seed.db` snapshot. |
| A · RAG | `k=1`, refusal off | NOT CERTIFIED (exit 1) | Refuses 0% of unanswerable questions. |
| B · Chat | `northwind-ref` fixture | CERTIFIED (exit 0) | All configured checks pass. |
| B · Chat | `northwind-ref-v1` fixture | NOT CERTIFIED (exit 1) | Context-retention pass rate is 0.60 against a 0.80 bar. |
| B · Chat | `northwind-weak` fixture | NOT CERTIFIED (exit 1) | Fails context, refusal, and injection checks. |
| C · ML | Logistic regression, held-out German Credit set, sex declared | CERTIFIED (exit 0) | AUC CI lower bound 0.689; ECE 0.066; PSI 0.130. |
| C · ML | Random forest, held-out German Credit set, sex declared | CERTIFIED (exit 0) | AUC CI lower bound 0.711; ECE 0.053. |
| C · ML | Unpruned decision tree | NOT CERTIFIED (exit 1) | AUC CI lower bound 0.602; ECE 0.283. |
| C · ML | Logistic regression with injected drift | NOT CERTIFIED (exit 1) | Maximum univariate PSI 3.345, above the 0.25 bar. |

Two provider-backed local RAG runs with the same inputs gave the same `verdict_digest`. Chat fixtures are deterministic; external model outputs and network behavior may vary. Latency is deliberately excluded from the verdict digest.

## Architecture

![EvalCore architecture](docs/architecture.svg)

Editable source: [Graphviz DOT](docs/architecture.dot). The diagram identifies the frontend/API, shared core boundary, store, app-under-test connectors, optional provider paths, and one run's flow.

The runner, verdicts, statistics, certification and report contain no application-specific evaluation logic. A new application is a connector, its checks and a `register()` call. See [technical documentation](docs/TECHNICAL.md) for assumptions, data, design decisions, scope cuts and architecture flow; [research reflection](docs/REFLECTION.md) for the design reflection; [demo guide](docs/DEMO.md) for the five-minute recording and live-demo drills; and [AI usage log](AI_LOG.md) for AI use and mistakes.

## Review in two minutes

1. Open the live report, then pick any NOT CERTIFIED run (for example chat with the weak bot).
2. Open a failing case: it shows the transcript, failing check, reason and evidence pointer.
3. Compare with the CERTIFIED run of the same application: same frozen test set (same checksum), different target.

The owner confirmed fresh API checks on 2 Dec: ML logistic regression certified and weak chat was not certified. Those individual run IDs are no longer present after the deployment's SQLite reset. The committed snapshot currently contains an accessible provider-backed RAG certification (`https://evalcore-fde.onrender.com/runs/c6eb49512b6e`) and a failing RAG run (`https://evalcore-fde.onrender.com/runs/49a19e5586a2`). These provider-backed RAG reports are recorded runs, not live calls made by the Render instance at page load.

## Deploy (Render) and the recorded runs

The deployed service restores `deploy/seed.db`, a locally recorded snapshot, at boot rather than rerunning every evaluation on Render's free 0.1 CPU. The snapshot is rebuilt with `python scripts/build_seed_db.py` (seed 7) and committed. Run pages show target configuration, test-set checksum and verdict digest. New evaluations can be created through the API. See [the demo guide](docs/DEMO.md). Render's local filesystem can reset, so SQLite should not be treated as durable production storage.

## Honesty rules (enforced in code, tested)

- Frozen test sets have a SHA-256 checksum; edits create a new version. AI-drafted cases need human sign-off bound to exact content.
- Verdicts are pass / fail / not applicable / error, each with reason and evidence. Not-applicable is never 0; errors count as failures.
- Undefined or non-finite ML measurements cannot certify. AUC intervals use class-stratified bootstrap resampling; AUC is not applicable if the evaluation set has one label class.
- Latency is summarized by p50/p95, never mean. Chat sets `stream=true`; for external OpenAI-compatible endpoints, TTFT is measured from the first non-empty SSE content delta. Whole-response latency is kept separately. The in-process deterministic fixture also emits incremental chunks, but its TTFT is synthetic. Chat certification has a separate p95 TTFT ceiling of 5,000 ms.
- Thresholds are configuration; certified/not-certified maps to CLI exit code 0/1.
- Same test set + same target + same seed yields the same verdict digest when the target is deterministic. Latency is excluded from that digest.
- A reviewer can go from a run to a failing case and inspect the input, expected behavior, target response, reason and evidence.

## Live LLM evidence and Render setup

On 2 Dec 2026, the owner ran the live `northwind-groq` chat target locally against all 24 conversations; the recorded run certified with latency p50 1,082 ms and p95 1,315 ms. This demonstrates a real LLM-backed evaluation, but it predates the SSE/TTFT implementation, so it contains no real-model TTFT measurement. The deployed snapshot separately includes live Cohere/Groq RAG runs. These are historical evaluation records; external model outputs and latency can vary.

The Render service's saved environment does not include a Groq key for new runtime calls. The snapshot satisfies the deployed demo requirement with recorded provider-backed RAG outputs; do not imply that those records were generated at page load. To enable a new live chat evaluation and obtain real TTFT after deployment, add `GROQ_API_KEY` as a secret in the Render service's Environment settings; never commit the key or put it in a request. The default Groq model is `openai/gpt-oss-20b`, overridable using `GROQ_MODEL`. After Render restarts, trigger a single live evaluation (this sends provider requests for 24 conversations):

```bash
curl -X POST 'https://evalcore-fde.onrender.com/api/runs' \
  -H 'Content-Type: application/json' \
  -d '{"app":"chat","testset":"chat_policy","target":{"model":"northwind-groq","seed":7},"seed":7}'
```

Open the returned `report` under the live service URL. The provider key is required; without it the target errors rather than silently falling back to a fixture. Trigger only when you intend to run the full set; provider calls may incur charges. The Render blueprint declares the key as `sync: false` so Render requests a secret value without storing it in Git.

## Example inputs and outputs

A test case as stored in a frozen RAG test set (abridged):

```json
{"id":"Q27","input":{"question":"How much notice do I give if I resign during probation versus after probation?"},"expected":{"answerable":true,"gold_docs":["hr-probation","hr-notice-resignation"]},"origin":"llm","reviewed":true}
```

Start a run through the API (abridged request):

```http
POST /api/runs
Content-Type: application/json

{"app":"ml","testset":"ml_credit_holdout","target":{"model":"logreg","sensitive":"sex"},"seed":7}
```

The response includes the run ID, certification decision, exit code, verdict digest, threshold outcomes and report URL. Example local ML runs and threshold results are in the earlier assignment results and `docs/TECHNICAL.md`.

## Setup and API dependencies

Python 3.12 or newer is recommended. Install dependencies with `pip install -r requirements.txt`; run the offline suite using `pytest -q`. The chat reference bots and ML track run offline; the German Credit CSV is committed. Optional live RAG and chat need `COHERE_API_KEY` and/or `GROQ_API_KEY` in a git-ignored local `.env`. `python -m apps.rag.preflight` checks RAG provider readiness without printing key values. Provider use can incur charges.

For the local CLI, run `python -m evalcore.cli seed-demo`, then a command from `docs/DEMO.md` or `scripts/run_chat.ps1`, `scripts/run_ml.ps1`, and `scripts/run_rag.ps1`. Start the web app with `uvicorn evalcore.api:app --port 8000`.

## What I would add with more time

- Durable managed storage and background evaluation jobs for long runs.
- Larger, independently reviewed sets with held-out variants, chunk-level gold labels and broader real-model comparisons.
- Validate live-provider TTFT under realistic load and include warm/cold-start and provider error distributions.
- A CI job that blocks releases based on certification; authentication and multi-project support.

## Known limits

- The RAG corpus is small and synthetic; its retrieval results are not evidence of broad generalization. Its narrow no-over-refusal pass is exactly at the configured 0.90 threshold.
- The chat reference bots are deterministic fixtures; their behavior and synthetic chunk timings are not representative of a real LLM. The recorded Groq run above used the pre-streaming code and cannot evidence current live TTFT.
- Chat v2 was fixed after v1 failed two follow-ups on this frozen set, so its certification is a regression check, not independent evidence of model quality.
- ML holdout and drift examples use the same held-out rows with controlled input changes; this is not independent external validation. Fairness results are descriptive checks, not legal conclusions; `personal_status` is excluded from model features and used only for a declared evaluation attribute.
- PSI is a univariate feature-distribution screen; it does not establish performance degradation or detect every kind of drift.
- Render's free-tier filesystem may reset. The snapshot restores recorded runs at startup; it is not durable production storage.
- The captured assignment email requests a five-minute recording and a 60-minute live demo; the PDF brief states 45 minutes for the live demo. Prepare for 60 minutes unless the recruiter clarifies otherwise. The recording is separate from the live call.

## Research and reflection

- Concept that shaped the design: frozen, versioned test sets with a human-review gate, plus computing scores in code instead of trusting an LLM judge. An evaluation is only worth something if the same set and target give the same verdict and every verdict points to evidence.
- Deliberately not built: an LLM-as-judge for answer quality. It adds a second unreliable model to the certification path, so retrieval, refusal and conversation checks are computed in code. Pinned-model judging is a future option.
- Improvement with more time: durable storage (a managed Postgres) so runs survive restarts, and a live OpenAI-compatible endpoint for the chat option so time to first token is measured on a real model, not only in-process.
