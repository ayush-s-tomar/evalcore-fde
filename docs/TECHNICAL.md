# EvalCore: technical documentation

## 1. Problem framing and assumptions
Goal: a deployed service that certifies an AI application before release, with evidence a reviewer can check, and that accepts a new kind of application by adding a connector and checks, not a new service.

Assumptions:
- "Certified" means every blocking threshold in the config is met. Thresholds are policy, set per check in JSON, and a run is only as meaningful as those bars.
- A check that cannot apply says not applicable (never 0); a crashed check or failed target call is an error and counts as a fail.
- All data is public or synthetic. Everything is seeded (seed 7) so results reproduce.
- Hosting is a free Render instance: 0.1 CPU, sleeps when idle, local disk resets on restart.

## 2. Which option, and why
All three: A (RAG), B (conversational chatbot), C (classic ML). The brief says both "evaluate all 3 applications" and "which option you chose", so building all three covers either reading. They also prove the point of the design: three very different targets run on one unchanged core.

## 3. Data used (public or synthetic only)
| Option | Data | Notes |
|---|---|---|
| A RAG | 40 synthetic company-policy documents; 38 questions (30 answerable, 4 of them needing two documents; 8 unanswerable); 10 separate dev questions used only to calibrate the refusal threshold | The brief says documents are "provided" but none were attached, so I generated the corpus. Questions were AI-drafted, then reviewed by a human via a sign-off tied to the exact content |
| B chat | 24 conversations in 6 categories (policy Q&A, follow-ups, off-topic, unanswerable, privacy, prompt injection) with a seeded simulated user | Scored in code from the transcript; no LLM judge |
| C ML | German Credit (UCI Statlog, via OpenML credit-g): 1000 rows, 700 good / 300 bad; stratified 70/30 split, seed 7; 300 held-out test rows | The drifted test set is the same rows with injected drift (age + 12, credit_amount x 1.8) |

## 4. Flow of one evaluation run
Test set (frozen, checksum verified) -> connector (calls the target) -> checks (per case and per run) -> verdicts (pass / fail / not applicable / error, each with reason and evidence pointer) -> thresholds -> certified or not (CLI exit code 0 or 1; 2 = could not run) -> report (run page lists failing cases with their cause; a case page shows the evidence).

```mermaid
sequenceDiagram
    participant U as Reviewer or CLI
    participant API as Core API / runner
    participant S as Store
    participant P as App plugin (connector + checks)
    participant T as Target under test
    U->>API: run app, test set, target config, seed
    API->>S: load test set
    API->>API: verify published and checksum intact
    loop every case
        API->>P: invoke(case)
        P->>T: call the target
        T-->>P: response or error
        API->>P: checks(case, response)
        P-->>API: verdicts
    end
    API->>P: run-level checks (CIs, calibration, fairness, drift)
    API->>API: thresholds, certified or not
    API->>S: save run
    API-->>U: verdict, exit code, report link
```

## 5. Architecture: where the core ends and each option begins
![EvalCore architecture](architecture.svg)

Editable source: [Graphviz DOT](architecture.dot). The shared runner accepts the selected connector and checks; application-specific behavior stays on the plugin side of the boundary. The chat plugin can target a fixture or an OpenAI-compatible SSE endpoint, while Groq and Cohere are optional provider paths.

## 6. Key design decisions and trade-offs
| Decision | Why | Trade-off |
|---|---|---|
| Core/plugin split via a registry | Adding an app must not touch the core | Plugin authors follow a small contract (connector, checks, thresholds) |
| Verdict type enforces its own rules: n/a and error cannot carry a number; reason and evidence are required | Makes "n/a is not 0" impossible to violate by accident | Slightly more ceremony per check |
| Errors count as fails everywhere, including inside mean-value thresholds | A run where calls crashed must never look healthy | Noisy targets fail loudly |
| Frozen test sets with SHA-256; edits fork a new version; AI-drafted cases need a human sign-off bound to the content hash | Reproducibility and a real human review gate | Review takes time; any edit to a question invalidates the sign-off |
| Scores computed in code; the LLM only writes answers (RAG, pinned model, temperature 0), never judges | No judge to be wrong or to pin | Less nuanced than a rubric-based judge |
| Seeded bootstrap intervals; low-confidence flag when an interval crosses a bar | Uncertainty is stated, not hidden | Small samples give wide intervals (300 ML rows, small groups) |
| Fairness only for a declared attribute; not applicable otherwise or when groups are too small | The brief's rule, and avoids guessing | A run with no declaration says nothing about fairness |
| Verdict digest excludes latency | Latency is noise; verdicts must reproduce | Latency is reported (p50/p95) but not part of the reproducibility check |
| Snapshot of recorded runs restored at boot | Free tier is slow and resets; the reviewer must never see an empty dashboard | Live-site runs are recordings; new runs can still be created through the API |
| Document-level relevance for retrieval metrics | Simple, auditable gold labels | Coarser than chunk-level labels |

## 7. What I cut to fit 72 hours, and why
- Authentication and multi-user support: not needed for a prototype review.
- Durable database (Postgres): SQLite plus a boot snapshot was enough.
- Background execution queue: runs execute synchronously, which is fine at this size.
- An LLM judge for answer quality: avoided on purpose (see the reflection).
- Chunk-level gold labels, a larger corpus, multiple sensitive attributes and intersectional fairness.
- Automated CI that fails a pipeline on a not-certified exit code (the exit code is ready for it).
- Post-change live-provider validation remains incomplete: the recorded live Groq chat run described in the README predates the SSE/TTFT implementation, and a fresh Render provider call needs the owner to configure a key.

## 8. Known weaknesses
See "Known limits" in the README. In short: the corpus and chat fixtures are small and synthetic; the ML drift test uses injected drift on the same held-out rows; the chat v2 reference bot was fixed after v1 failed on this frozen set, so its certification is a regression check.

## 9. Chat latency and TTFT

The chat connector sets `stream=true`; for external OpenAI-compatible targets it parses SSE and measures TTFT at the first non-empty content delta. Per-turn TTFT is stored separately from full-turn latency. Conversation-level values use the slowest turn, and run summaries report p50/p95 for both. In-process fixtures emit deterministic chunks, so their TTFT verifies the reporting path only and is not representative of a real model. Chat certification has separate p95 limits: 5,000 ms for TTFT and 10,000 ms for full response latency. The code is tested against mocked SSE streams; the previously recorded live Groq run predates these changes, so a real-provider TTFT has yet to be captured.
