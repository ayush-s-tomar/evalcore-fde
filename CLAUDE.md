# Rules for AI tools working on this repo (EvalCore)
1. `not_applicable` is NEVER 0. N/A and error verdicts cannot carry a value (enforced in `Verdict.__post_init__`).
2. A crashed check or failed target call is `error`, and an error counts as a FAIL.
3. Latency is reported as p50/p95 only. Never add a mean.
4. Published test sets are immutable; edits go through `fork()` (new version, new checksum).
5. LLM-generated cases start `reviewed=False`; `publish()` must refuse until a human reviews each one.
6. Anything random takes a seed. Temperature 0. Pin model names in `Connector.describe()`.
7. Scores come from code. If an LLM judges, pin the model version and print it in the report.
8. The core (`evalcore/`) never imports from `apps/`. A new app = one Connector + Checks + `register()`. If you need to edit the core to add an app, stop and ask.
9. Every verdict needs a reason and an evidence pointer.
