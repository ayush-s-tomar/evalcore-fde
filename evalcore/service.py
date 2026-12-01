"""One function the API and the CLI both call: run an app against a published test set and decide."""
from __future__ import annotations

import json
from pathlib import Path

from . import plugins
from .certify import evaluate, summarize
from .runner import execute
from .store import Store


def run_and_certify(store: Store, app: str, testset: str, version: int | None = None,
                    target: dict | None = None, seed: int = 0, thresholds: dict | None = None) -> dict:
    import apps  # noqa: F401  (registers plugins)
    plugin = plugins.get(app)
    ts = store.get_testset(testset, version)
    connector = plugin.make_connector(target or {})
    run = execute(ts, connector, plugin.case_checks(), plugin.run_checks(), seed=seed, app=app)
    th = thresholds or plugin.default_thresholds
    run["thresholds"] = th
    run["decision"] = evaluate(run, th)
    run["summary"] = summarize(run)
    store.save_run(run)
    return run


def load_thresholds(path: str) -> dict:
    return json.loads(Path(path).read_text())
