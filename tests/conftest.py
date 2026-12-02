"""Keep the tests independent of the developer's shell: a leftover RAG_MIN_SCORE, API key or SEED_DEMO_RUNS in the
terminal must never change a test result (it already broke one run once)."""
import pytest


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("RAG_MIN_SCORE", "COHERE_API_KEY", "GROQ_API_KEY", "ML_DATA_PATH"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SEED_DEMO_RUNS", "0")
