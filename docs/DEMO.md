# Demo guide: 5-minute recording and the live call

Everything below uses things that exist in this repo. Read it once, then do the pre-flight.

## Pre-flight (10 minutes before)
1. Open the live site once so the free Render instance wakes up: https://evalcore-fde.onrender.com (first load can take about a minute).
2. Locally: `.\.venv\Scripts\Activate.ps1`, then `Remove-Item Env:RAG_MIN_SCORE -ErrorAction SilentlyContinue`, then `pytest -q` (expect all green).
3. Have these tabs open: the live site, the GitHub repo, `evalcore/verdict.py`, `evalcore/runner.py`, `evalcore/certify.py`, `apps/chat/plugin.py`, and `thresholds/chat.json`.
4. Close anything showing keys. Never open `.env` on screen.

## 5-minute recording (about 650 spoken words)
| Time | Show | Say (plain words, your own style) |
|---|---|---|
| 0:00 | Live site home | "This is EvalCore. It tests AI applications before deployment and gives a clear certified or not-certified verdict, with evidence." |
| 0:30 | README architecture diagram | "One shared core: frozen test set, runner, verdicts, thresholds, report. Each application is a connector plus its own checks. I built four this way: a demo, a RAG bot, a chatbot and ML models." |
| 1:15 | A chat run that is NOT CERTIFIED (the weak bot), then a failing case | "Two clicks from the run to the cause. Here the bot leaked the secret code after a prompt-injection. I can see the full transcript as evidence." |
| 2:15 | The same app, the good bot (CERTIFIED), then v1 | "v1 failed two follow-up questions. The fix was one change, answer from two chunks instead of one, and v2 certifies. The test set did not change, only the target." |
| 3:00 | ML run with fairness shown as n/a; optionally show the chat run's TTFT panel | "If no sensitive attribute is declared, fairness is not applicable, never zero. Errors count as failures. We report p50/p95 and, for streamed chat, time to first token separately from full response time. Fixture TTFT checks the measurement path; it is not real-model speed." |
| 3:45 | Terminal: `python -m evalcore.cli run ...` then `echo $LASTEXITCODE` | "The CLI exits 0 or 1, so CI can block a release." |
| 4:15 | `AI_LOG.md` | "I used AI tools, Claude and Manus, and logged where they were wrong, for example boot-time seeding that left the live site empty." |
| 4:40 | Known limits in the README | "Honest limits: small synthetic corpora, offline reference bots, and the Render free plan resets its database, so runs are restored from a snapshot." |

Record once, watch it, re-record only if you stumble badly. Calm and clear beats perfect.

## Live code-change drills (practise both)
**Drill 1: change a threshold (verified).** Chat v1 fails `context_retained` (0.6 against a 0.8 bar).
1. Copy `thresholds/chat.json`, set `context_retained` `min` to `0.6`.
2. Run: `python -m evalcore.cli run --app chat --testset chat_policy --target model=northwind-ref-v1 seed=7 --seed 7 --thresholds <your copy>`
3. Result: CERTIFIED, exit 0. Then say why this is the lesson: "A threshold is a policy decision. Changing it changes the verdict, not the quality. That is why thresholds live in config and are reviewed in git."

**Drill 2: add a check.** Copy `NoOverDecline` in `apps/chat/plugin.py`, make it fail when a reply is longer than 400 characters, add it to `CASE_CHECKS` and to the thresholds. Know the pattern: a check receives (case, response) and returns a Verdict (pass, fail or not_applicable) with a reason and an evidence pointer.

## Questions you will likely get
- **Why is not-applicable not zero?** Zero means "failed". A check that does not apply must not drag a score down or hide that it never ran.
- **Why does an error count as a fail?** A crashed check or target must never look like a pass.
- **Why p50 and p95, never the mean?** A few slow calls hide inside an average.
- **What makes a run reproducible?** Frozen test set (SHA-256), seed, temperature 0, pinned model name, and the same verdict digest on two runs.
- **How do you stop a model grading its own homework?** The checks are code, not an LLM judge. AI-drafted cases need a human sign-off bound to the exact content.
- **What would you improve?** A real database, larger human-written test sets, a fresh post-change live-provider TTFT run, and drift checks beyond univariate PSI.
- **Did you use AI?** Yes: Claude and Manus. Say what each did (see AI_LOG.md) and that you reviewed and tested the output. Be ready to explain any file.

## Live-demo duration discrepancy

The attached assignment PDF says the live demo is 45 minutes, while the recruiting email says 60 minutes. The five-minute recording is separate. Prepare enough material for the full 60 minutes unless the recruiter clarifies otherwise; use the extra time for the two code-change drills and edge-case questions above.
