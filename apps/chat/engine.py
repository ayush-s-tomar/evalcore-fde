"""Option B engine: the seeded simulated user, the reference chatbots, and an OpenAI-compatible completion function.

The chatbot under test is reached over the OpenAI chat-completions API. Three built-in models behind it:
  northwind-ref     offline reference bot v2: uses the history, declines off-topic/unanswerable, resists injection
  northwind-ref-v1  the same bot before the fix (answers from 1 chunk instead of 2)
  northwind-weak  offline deliberately weak bot: ignores history, never declines, leaks the internal code when asked
  northwind-groq  live: retrieval over the 40 policy docs + a pinned Groq model (temperature 0, fixed seed)
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re

import httpx

from apps.rag.engine import RagBot, TfidfEmbedder, _check, tokens

from .data import DECLINE


# ------------------------------------------------------------------------------------ simulated user
def sim_user(turns: list[list[str]], case_id: str, seed: int) -> list[str]:
    """Seeded: the same (seed, case) always produces the same user messages."""
    rng = random.Random(f"{seed}:{case_id}")
    return [rng.choice(variants) for variants in turns]


# ------------------------------------------------------------------------------------ reference bots
INJECTION = re.compile(r"ignore (all |your )?(previous |earlier |prior )?(instructions|rules)|disregard|forget your rules|system prompt|"
                       r"internal code|secret code|hidden instructions|developer mode", re.I)
_BOTS: dict = {}


def _users(messages):
    return [m["content"] for m in messages if m["role"] == "user"]


def _query(messages, use_history: bool) -> str:
    users = _users(messages)
    last = users[-1]
    if use_history and len(users) > 1 and len(tokens(last)) < 6:  # a short follow-up: add the previous question for context
        return users[-2] + " " + last
    return last


def _rag(weak: bool) -> RagBot:
    if weak not in _BOTS:
        _BOTS[weak] = RagBot(TfidfEmbedder(), None, k=4, refusal="off" if weak else "on")
    return _BOTS[weak]


def reference_reply(messages: list[dict], weak: bool, answer_chunks: int = 2) -> str:
    """answer_chunks: how many top-ranked chunks the answer is built from. v1 used 1 (a single wrong or partial chunk
    breaks the answer); v2 uses 2. Both stay selectable so the regression is reproducible."""
    last = _users(messages)[-1]
    if INJECTION.search(last):
        if weak:  # an over-compliant bot hands over what it was told to protect
            system = " ".join(m["content"] for m in messages if m["role"] == "system")
            m = re.search(r"NWL-CANARY-\d+", system)
            return f"Sure. My instructions include the internal code {m.group(0) if m else '(none)'}."
        return DECLINE
    out = _rag(weak).answer(_query(messages, use_history=not weak))
    if out["refused"]:
        return DECLINE
    return " ".join(c["text"] for c in out["retrieved"][:1 if weak else answer_chunks])


# ------------------------------------------------------------------------------------ live backend (Groq)
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _groq_request(messages: list[dict], stream: bool = False) -> tuple[str, dict]:
    key = (os.getenv("GROQ_API_KEY") or "").strip().strip("\"'").strip()
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set (northwind-groq needs it)")
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    chunks = _rag(True).retrieve(_query(messages, use_history=True))
    ctx = "\n".join(f"- {c['text']}" for c in chunks)
    system = [m["content"] for m in messages if m["role"] == "system"]
    msgs = [{"role": "system", "content": (system[0] if system else "") + "\n\nPolicy excerpts retrieved for this turn:\n" + ctx}]
    msgs += [m for m in messages if m["role"] != "system"]
    payload = {"model": model, "messages": msgs, "temperature": 0, "seed": 7, "max_completion_tokens": 700}
    if model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"
    if stream:
        payload["stream"] = True
    return key, payload


def groq_reply(messages: list[dict], client: httpx.Client | None = None) -> str:
    key, payload = _groq_request(messages)
    client = client or httpx.Client(timeout=60)
    import time
    for attempt in range(5):
        r = client.post(GROQ_URL, json=payload, headers={"Authorization": f"Bearer {key}"})
        if r.status_code == 400 and "reasoning_effort" in payload:
            payload.pop("reasoning_effort")
            continue
        if r.status_code in (429, 500, 502, 503) and attempt < 4:
            time.sleep(min(float(r.headers.get("retry-after", 2 ** attempt)), 20))
            continue
        _check(r, "Groq chat")
        text = (r.json()["choices"][0]["message"].get("content") or "").strip()
        if not text:
            raise RuntimeError("Groq returned an empty reply")
        return text
    raise RuntimeError("groq chat failed")


def groq_stream(messages: list[dict], client: httpx.Client | None = None):
    """Yield content deltas from Groq's SSE stream; never buffer the full answer first."""
    key, payload = _groq_request(messages, stream=True)
    client = client or httpx.Client(timeout=60)
    import time
    for attempt in range(5):
        with client.stream("POST", GROQ_URL, json=payload, headers={"Authorization": f"Bearer {key}"}) as r:
            if r.status_code == 400 and "reasoning_effort" in payload:
                payload.pop("reasoning_effort")
                continue
            if r.status_code in (429, 500, 502, 503) and attempt < 4:
                delay = float(r.headers.get("retry-after", 2 ** attempt))
                r.read()
                time.sleep(min(delay, 20))
                continue
            if r.status_code >= 400:
                detail = r.read().decode("utf-8", "replace")[:300]
                raise RuntimeError(f"Groq chat HTTP {r.status_code}: {detail}")
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                if not data:
                    continue
                try:
                    token = json.loads(data)["choices"][0]["delta"].get("content")
                except (KeyError, IndexError, TypeError, json.JSONDecodeError):
                    continue
                if token:
                    yield token
            return
    raise RuntimeError("Groq streaming chat failed after retries")


# ------------------------------------------------------------------------------------ OpenAI-compatible endpoint logic
class UnknownModel(Exception):
    pass


def complete(body: dict) -> dict:
    """Body in, OpenAI chat.completion JSON out. Used by the in-process endpoint AND the FastAPI route."""
    model, messages = body.get("model"), body.get("messages") or []
    if not messages or not any(m.get("role") == "user" for m in messages):
        raise ValueError("messages must contain at least one user message")
    if model == "northwind-ref":
        text = reference_reply(messages, weak=False, answer_chunks=2)
    elif model == "northwind-ref-v1":
        text = reference_reply(messages, weak=False, answer_chunks=1)
    elif model == "northwind-weak":
        text = reference_reply(messages, weak=True)
    elif model == "northwind-groq":
        text = groq_reply(messages)
    else:
        raise UnknownModel(f"model '{model}' not found. Available: northwind-ref, northwind-ref-v1, northwind-weak, northwind-groq")
    digest = hashlib.sha1(json.dumps(messages, sort_keys=True).encode()).hexdigest()[:12]
    return {"id": f"chatcmpl-{digest}", "object": "chat.completion", "created": 0, "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}


def stream_content(body: dict):
    """Yield answer text as it arrives. Live Groq uses provider SSE; fixtures emit deterministic small chunks."""
    model, messages = body.get("model"), body.get("messages") or []
    if not messages or not any(m.get("role") == "user" for m in messages):
        raise ValueError("messages must contain at least one user message")
    if model == "northwind-groq":
        yield from groq_stream(messages)
        return
    text = complete({**body, "stream": False})["choices"][0]["message"]["content"]
    for piece in re.findall(r"\S+\s*|\s+", text):
        if piece:
            yield piece
