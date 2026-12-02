"""python -m apps.rag.preflight   One tiny real call to Cohere and Groq. Prints status + the API's own message. Never prints a key."""
import os
import sys

import httpx

from evalcore.cli import _load_dotenv

from .engine import _clean_key


def _main() -> int:
    _load_dotenv()
    ok = True
    for name in ("COHERE_API_KEY", "GROQ_API_KEY"):
        k = _clean_key(os.getenv(name))
        raw = os.getenv(name) or ""
        print(f"{name}: " + (f"set, {len(k)} characters" + (" (had stray spaces/quotes, cleaned)" if raw != k else "") if k else "NOT SET"))
        ok &= bool(k)
    if not ok:
        print("Put both keys in a file named .env (one NAME=value per line) or set them in this terminal.")
        return 1
    ck, gk = _clean_key(os.getenv("COHERE_API_KEY")), _clean_key(os.getenv("GROQ_API_KEY"))
    r = httpx.post("https://api.cohere.com/v2/embed", timeout=30, headers={"Authorization": f"Bearer {ck}"},
                   json={"model": "embed-english-v3.0", "texts": ["hello"], "input_type": "search_query", "embedding_types": ["float"]})
    print(f"Cohere embed : HTTP {r.status_code}" + ("  OK" if r.status_code == 200 else f"  {r.text[:200]}"))
    ok &= r.status_code == 200
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    r = httpx.get("https://api.groq.com/openai/v1/models", timeout=30, headers={"Authorization": f"Bearer {gk}"})
    print(f"Groq key     : HTTP {r.status_code}" + ("  OK" if r.status_code == 200 else f"  {r.text[:200]}"))
    ok &= r.status_code == 200
    if r.status_code == 200:
        ids = {m["id"] for m in r.json().get("data", [])}
        print(f"Groq model   : {model} " + ("is available" if model in ids else "is NOT available. Models with gpt-oss: " + ", ".join(sorted(i for i in ids if "gpt-oss" in i))))
        ok &= model in ids
    print("PREFLIGHT " + ("PASSED" if ok else "FAILED"))
    return 0 if ok else 1


def main() -> int:
    try:
        return _main()
    except httpx.HTTPError as e:
        print(f"Network problem (not a key problem): {type(e).__name__}: {e}")
        print("Check your internet connection / VPN / firewall, then run again.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
