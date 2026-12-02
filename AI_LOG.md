# AI Usage Log
> Fill the bracketed parts honestly before submitting. Reviewers read this closely.

## Tools used
- Claude (chat): planning, core design, first draft of `evalcore/` and tests. [add: Claude Code / Cursor / others and what for]

## The 5-10 prompts that mattered most
1. [paste the prompt that defined the architecture (core vs connector split)]
2. [paste the prompt for the Verdict rules (n/a is not 0, error = fail)]
3. [paste ...]

## Two places the AI was wrong, and how I caught it
1. [what the AI got wrong -> how you noticed (test, run, reading the code) -> fix]
2. [...]

## Rules files I wrote for the AI
- `CLAUDE.md` (repo root): the 9 non-negotiable rules the AI must follow.

## 2 Dec 2026: what went wrong tonight, and how it was fixed

- Hidden key prompt: the PowerShell hidden-input prompt stored only 1 character of each API key in VS Code's terminal. Preflight returned HTTP 400. Fix: keys go in a git-ignored .env file, and a preflight command prints the length and status (never the key).
- CLI crash: when every API call failed, latency was None and the CLI crashed formatting it. A total failure hid the real error. Fix: show n/a for latency, print the API's own error message, add a red banner on the report.
- Leaking setting: run_rag.ps1 set RAG_MIN_SCORE (tuned for Cohere) and it stayed set in my terminal. The next pytest run used it and one offline test failed. The code was fine; the environment was wrong. Fix: run_chat.ps1 clears it, and I clear it before running tests.
- PowerShell bugs in AI-written scripts: a variable named $live clashed with the -Live switch (PowerShell ignores case), and a function's output was captured instead of printed. Fix: renamed the variable and piped output to the screen.
- README code fences were lost when copying a command, so two sections rendered as one paragraph. Fix: indented code blocks.
- Reviewer weakness found: in the chat review, evidence for short facts like "14" or "45" showed unrelated documents because it matches the number anywhere. The test data is correct (each fact exists in the right document), but the reviewer display is misleading. Not fixed yet.
- Honest limits: the chat reference bots are offline, so their latency (about 1 ms) says nothing about a real model. The RAG corpus is small and synthetic, so MRR is 1.0. The good RAG target passes no_over_refusal at exactly 0.90 against a 0.90 bar.
