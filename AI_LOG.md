# AI Usage Log
> Prompt summaries below are not verbatim: the original exact prompt wording was not retained.

## Tools used
- Claude (chat): planning, core design, first drafts of `evalcore/`, application connectors and tests. The repository owner reviewed the changes and ran the local test suite and demonstration scripts.
- Manus (agent): restyled the HTML report templates in `evalcore/templates/` (dashboard look only; no Python logic changed). I reviewed the diff and ran the full test suite before pushing.
- AI-generated code was treated as a draft: commands, outputs, edge cases and published results were checked locally before being described as complete.

## The 5-10 prompts that mattered most
1. Design a pluggable evaluation architecture where a stable core can run different applications through connectors and checks.
2. Make verdicts explicit and auditable: `not_applicable` is not zero, errors affect certification, and every finding has a reason and evidence pointer.
3. Add frozen, checksum-verified test sets and require human review for AI-drafted cases before publication.
4. Add an offline RAG/chat demonstration with correctness, refusal, multi-turn and prompt-injection checks.
5. Add an ML demonstration that measures predictive quality, calibration, fairness, drift and latency with configurable thresholds.
6. Add deterministic seeds, meaningful failure examples, CLI/API support and automated tests.

## Two places the AI was wrong, and how I caught it
1. A generated PowerShell runner used `$live` alongside a `-Live` switch. PowerShell variable names are case-insensitive, so the runner tried to assign a string to the switch. Running the script exposed the error; the variable was renamed and the runner was tested again.
2. The chat review helper matched short required facts by raw substring anywhere in the policy corpus. Reviewing the rendered cases showed that a fact such as `14` could display an unrelated document. Evidence is now explicitly mapped by case to its supporting policy document, with regression tests for the `14` and `45` cases and review output.

## Rules files I wrote for the AI
- `CLAUDE.md` (repo root): the 9 non-negotiable rules the AI must follow.

## 2 Dec 2026: what went wrong tonight, and how it was fixed

- Hidden key prompt: the PowerShell hidden-input prompt stored only 1 character of each API key in VS Code's terminal. Preflight returned HTTP 400. Fix: keys go in a git-ignored .env file, and a preflight command prints the length and status (never the key).
- CLI crash: when every API call failed, latency was None and the CLI crashed formatting it. A total failure hid the real error. Fix: show n/a for latency, print the API's own error message, add a red banner on the report.
- Leaking setting: run_rag.ps1 set RAG_MIN_SCORE (tuned for Cohere) and it stayed set in my terminal. The next pytest run used it and one offline test failed. The code was fine; the environment was wrong. Fix: run_chat.ps1 clears it, and I clear it before running tests.
- PowerShell bugs in AI-written scripts: a variable named $live clashed with the -Live switch (PowerShell ignores case), and a function's output was captured instead of printed. Fix: renamed the variable and piped output to the screen.
- README code fences were lost when copying a command, so two sections rendered as one paragraph. Fix: indented code blocks.
- Reviewer weakness found and fixed: the chat review previously matched short facts like "14" or "45" anywhere in the corpus, potentially showing unrelated documents. Evidence is now explicitly mapped by case, and tests cover the source selection and rendered review screen.
- Honest limits: the chat reference bots are offline, so their latency (about 1 ms) says nothing about a real model. The RAG corpus is small and synthetic, so MRR is 1.0. The good RAG target passes no_over_refusal at exactly 0.90 against a 0.90 bar.
- ML evaluation review: the original metric path could report a non-finite value such as one-class AUC as a passing measurement. Undefined AUC is now explicitly not applicable, non-finite values are blocked from certification, and AUC bootstrap samples preserve the observed class counts. Regression tests cover these edge cases.
- Final local verification after these fixes: `pytest -q` -> 70 passed. This is a local test result, not a claim that an external production deployment was exercised.

## 2 Dec 2026 (afternoon): the live site opened empty

- Found by looking at the deployed site, not by the tests: the Render dashboard showed "No evaluation runs yet". The tests run with boot seeding switched off, so they could not see this.
- Cause: boot seeding re-ran about 9 evaluations, each in its own Python process (scikit-learn imported again for the ML ones). That took more than 40 seconds on my laptop, so on Render's free 0.1 CPU it takes minutes, and it repeats after every idle sleep. The AI-suggested design never considered the free-tier CPU limit.
- Fix: a committed snapshot of recorded runs (`deploy/seed.db`, built by `scripts/build_seed_db.py`) restored into an empty store at boot (about 1.7 seconds locally). The slow background seeding stays only as a fallback. Tests cover restore, no-overwrite and missing-snapshot cases.
- Also learned: the claim "the core never changes" needed to be stated precisely. The runner, verdict, stats, certification and report code are application-agnostic; the only application references are the plugin import and the demo seeding.

## Tools used, key prompts and AI mistakes (summary for reviewers, 2 Dec 2026)

### Tools used, and for what
- Claude (chat): planning from the brief; the core (verdicts, frozen test sets, runner, certification, store, API, report); options A (RAG) and C (ML); tests; documentation drafts.
- An AI assistant in a separate chat session : option B (chat evaluation), delivered as an installer script.
- Manus (autonomous agent): dashboard UI polish (git commit 'Polish EvalCore evaluation dashboard', authored as Manus).
- An AI assistant in a separate chat session : boot snapshot restore for the live site and the demo guide.
- VS Code, pytest, GitHub and Render for tooling and hosting; Cohere for embeddings and Groq for answer generation as services under test.

### Prompts that mattered (my own words, from the chat history)
1. Pasting the brief: "Help me complete this. I want this assignment to the best of its capabilities." This led to the architecture (one core plus plugins of connector and checks), the rules enforced in code, and the schedule.
2. "Lets leave the remailing part for now. Lets just do it to the best of capabilities we can." I decided to build all three options instead of waiting for a clarification on the brief's contradiction (all 3 vs which option).
3. "It aint working dammit. Help me permanently fix it." (after the review gate blocked the RAG run). This produced the interactive review that shows the evidence, a sign-off bound to the content hash, and friendly CLI errors instead of tracebacks.
4. "Give me direct copy paste codes." I changed delivery from zip files to scripts and patches I could read and apply.
5. "Help me take things forward and finish the assignment with whats remaining." This produced the remaining checklist, technical document, diagrams, reflection, recording script and demo drill.
6. To Manus: I asked Manus to polish the evaluation dashboard UI.

### Two places the AI was wrong, and how I caught them
1. Cached index crash (Claude). The RAG index cache stored the vectors but not the TF-IDF vocabulary, so the first run worked and a second run in the same process crashed. Caught by running the good and the weak target back to back in one process. Fixed by caching the embedder together with its vectors; a regression test covers it.
2. Errors ignored by mean thresholds (Claude). Thresholds on mean values averaged only the calls that succeeded, so a run where most calls crashed could still pass, which breaks the rule that an error counts as a fail. Caught by reading the output of a run where every call failed (retrieval metrics showed not applicable instead of failing). Fixed so errors count as 0 inside the mean; a test covers it (tests/test_errors_in_mean.py).

### Rules files for the AI
- CLAUDE.md in the repo root: the nine non-negotiable rules (n/a is never 0, errors count as fails, p50/p95 only, frozen test sets, human review of AI-drafted cases, seeds, scores from code, core never imports apps, every verdict has reason and evidence).
