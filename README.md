# EvalCore: pluggable evaluation service for AI applications

One **core** runs frozen test sets, scores with honest verdicts, certifies, and reports.
A new application = one **connector** + some **checks** + `register()`. The core does not change.

**Live frontend / report:** [add URL]   **Live API:** [add URL]/docs

## Layout
```
evalcore/   CORE: testset (freeze+checksum+review gate), runner, verdicts, certify, stats, store, api, report
apps/       OPTIONS: demo_qa (proves pluggability). Next: rag, chat, ml  (connector + checks each)
tests/      one test per rule in the brief
thresholds/ per-check thresholds (JSON)
```

## Run locally
```bash
pip install -r requirements.txt
export EVAL_DB=data/evalcore.db
python -m evalcore.cli seed-demo
python -m evalcore.cli run --app demo_qa --testset demo_qa --seed 7             # CERTIFIED, exit 0
python -m evalcore.cli run --app demo_qa --testset demo_qa --target broken=true --seed 7   # NOT CERTIFIED, exit 1
uvicorn evalcore.api:app --reload      # report UI at http://localhost:8000
pytest -q                              # 18 tests
```

## Honesty rules (enforced in code, tested)
| Rule | Where |
|---|---|
| Frozen test sets + SHA-256; edit = new version | `testset.py` |
| LLM-written cases need human review before publish | `TestSet.publish` |
| pass / fail / not_applicable / error, with reason + evidence | `verdict.py` |
| n/a is never 0; error counts as fail | `verdict.py`, `certify.py` |
| Latency p50/p95, never mean | `stats.py` |
| Thresholds in config -> certified / not certified -> exit 0/1 | `certify.py`, `cli.py` |
| Reproducible: same set + same target = same `verdict_digest` | `runner.py` |
| Report: failing case + cause in 2 clicks | `templates/` |

## Example runs
Good target: CERTIFIED (exit 0). Broken target: NOT CERTIFIED (exit 1). See the CLI output above.

## Roadmap
Option A (RAG), B (chat), C (ML) connectors and checks; Postgres store; judge-model pinning in the report.
