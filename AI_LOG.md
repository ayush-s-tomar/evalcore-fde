# AI Usage Log

How to read this: text in quotation marks is copied from my own chat history; other prompts are summaries. Everything an AI produced was run, tested and checked locally before I called it done.

## Tools used, and for what
- Claude (several separate chat sessions): planning from the brief; the core (verdicts, frozen test sets, runner, certification, store, API, report); the three options (A: RAG, B: chat, C: ML) with their checks and tests; the PowerShell run scripts; the snapshot restore that stops the live site opening empty; documentation drafts.
- Manus (autonomous agent): I gave it the repository state and asked it to finish the remaining work. It produced three patch files, which I applied with git am and tested with pytest: (1) the review-evidence fix and the ML certification hardening (commit cfdb4fb, which carries my name as author) and (2) the dashboard UI polish (commit 18d146d, authored as Manus) and (3) streamed time-to-first-token for the chat option plus README and documentation updates (commit 3f8b0ee, co-authored with Manus). I left the Manus commit visible in the history instead of hiding it.
- Tooling and services: VS Code, pytest, GitHub and Render. Cohere (embeddings) and Groq (gpt-oss-20b, answer generation) are services under test, not tools that wrote code.

## Prompts that mattered
1. "Help me complete this. I want this assignment to the best of its capabilities." (pasting the brief). Result: the architecture (one core plus plugins of connector and checks), the rules enforced in code, and the schedule.
2. "Lets leave the remailing part for now. Lets just do to the best of capabilities we can." I decided to build all three options instead of waiting for an answer to the brief's contradiction (all 3 applications vs which option).
3. "I want to do all things together tonight. Dont want to make things leave for tomorrow." Result: the chat and ML options, the README results table and the deployment fixes the same night.
4. "I am using manus and hence it is showing manus agent too. Will it look bad impression? Should I remove that or what should I be doing". Result: I kept the Manus commit visible, did not rewrite history, and documented it here.
5. "Everything perfect with the file? Help me understand what the assignment was about". Result: I checked the brief against what was built and added honest limits to the README (chat v2 was fixed after v1 failed on the frozen set; TTFT was not measured at that point).
6. To Manus: "I have to complete an assignment with some progress I have made take things from here and complete it", then "Do whatever is best for my assignment".

## Places the AI was wrong, and how I caught them
1. Hidden key prompt (Claude). A PowerShell script read the API keys with a hidden prompt; in VS Code's terminal it stored 1 character per key, so Cohere and Groq rejected every call. Caught by a preflight command that prints each key's length and the HTTP status, never the key. Fix: keys live in a git-ignored .env file and preflight runs first.
2. CLI crash hid the real error (AI-written code). When every call failed, latency was None and the CLI crashed formatting it, so the cause was never shown. Fix: n/a for missing latency, the API's own error message is printed, and the report shows a banner when calls fail. Tests cover it.
3. PowerShell bugs in AI-written scripts (Claude). A variable named $live clashed with the -Live switch (PowerShell ignores case), and a function's output was captured instead of printed. Caught by running the script. Fixed by renaming and piping to the screen.
4. Reviewer evidence was misleading (Claude). The chat review matched short facts anywhere in the corpus, so the fact "45" showed the mileage and invoice documents. Caught by reading the review screen as the reviewer. Fixed in the Manus patch: evidence is mapped by case to its policy document, with tests.
5. Errors were ignored by mean thresholds (AI-written core). Mean-value thresholds averaged only successful calls, so a probe with one pass and two errors gave mean_value = 1.0. Caught by running that probe by hand. Fix: errors count as 0 inside the mean (tests/test_errors_in_mean.py).
6. ML metrics could pass when undefined (AI-written ML option). A one-class AUC or other non-finite value could count as a passing measurement. Caught in the Manus review. Fix: undefined AUC is not applicable, non-finite values cannot certify a run, and bootstrap samples keep the observed class counts, with regression tests.
7. Boot seeding left the live site empty (Claude). The server re-ran about 9 evaluations at startup, each in its own process. That took more than 40 seconds on my laptop, so minutes on Render's free 0.1 CPU, and it repeats after every idle sleep. I only saw it by opening the deployed site; the tests run with seeding off. Fix: a committed snapshot of recorded runs (deploy/seed.db) is restored at boot in about a second, with tests for restore, no-overwrite and missing-snapshot cases.
8. A script setting leaked into my terminal. run_rag.ps1 set RAG_MIN_SCORE (tuned for Cohere) and it stayed set, so the next pytest run failed one offline test. The code was fine; the environment was wrong. Fix: tests ignore these variables (tests/conftest.py) and the chat runner clears it.

## Rules files I wrote for the AI
- CLAUDE.md in the repo root: the non-negotiable rules (n/a is never 0, errors count as fails, p50/p95 only, frozen test sets, human review of AI-drafted cases, seeded runs, scores computed in code, every verdict has a reason and evidence pointer). One rule says the core never imports apps. Stated precisely: the only places in evalcore/ that mention applications are the plugin registry import, the demo seeding and the optional /ml mount in api.py; no core logic is app-specific.

## What I decided and checked myself
- I read and signed off every AI-drafted RAG question (38) and chat conversation (24) with its evidence before the core would publish them.
- I chose to build all three options and to keep the AI-assisted history visible.
- I ran the live Cohere and Groq checks, rebuilt the recorded-run snapshot including the live RAG runs, and created fresh runs on the deployed service to confirm it computes (ml logreg certified, chat weak not certified).
- Verification: pytest -q gives 76 passed after the streamed-TTFT patch (commit 3f8b0ee). This is a local result.

## Honest limits
- The chat reference bots are offline fixtures, so their latency (about 1 ms) says nothing about a real model. The live Groq chat run is a recording.
- The RAG corpus is small and synthetic, so MRR is 1.0, and the good RAG target passes no_over_refusal at exactly 0.90 against a 0.90 bar.
- Chat v2 was fixed after v1 failed on this frozen set, so its certification is a regression check, not an independent measurement.
- The owner's recorded live Groq run was done before the later SSE implementation. It validates live-model evaluation but does not supply a current live TTFT measurement. Fixture TTFT is synthetic and is not evidence of real-provider speed.

## 3 Dec 2026: streaming TTFT and final assignment audit

- Manus AI resumed from the owner's newer `main` commit `a58bdaf`, preserving the live-run evidence, snapshot deployment, technical documentation, reflection and demo guide. It added OpenAI-compatible SSE handling in the chat connector/endpoint, TTFT timing from the first non-empty content delta, separate full-response latency, run/case report display and a distinct p95 TTFT certification gate. It also updated technical documentation, the architecture diagram and the safe Render secret setup.
- Prompt summary: reconcile the user's progress since the previous session, integrate TTFT without overwriting newer work, test streaming/metrics, and close the documentation and submission-preparation gaps.
- No provider key was available to this environment; no live provider call was made after the streaming change. A deployed post-change Groq run and its real TTFT remain pending Render secret configuration and a deliberate run.
- Full local verification after integration: `pytest -q` -> 76 passed, 4 FastAPI deprecation warnings. This is a local suite result. The external health endpoint responded during this pass, but no Groq-backed request was sent from this environment.
