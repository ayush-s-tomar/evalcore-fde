"""RAG engine: chunk index + embedder + (optional) LLM. Everything that touches the network is injectable
(httpx client), so tests run offline. Pinned model ids are exposed via model_id and end up in the report."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from collections import Counter
from pathlib import Path

import httpx

from .data import chunk_docs


def _check(r, who):
    """Like raise_for_status, but keeps the API's own message (never the key) so failures can be diagnosed."""
    if r.status_code >= 400:
        body = (r.text or "")[:300].replace("\n", " ")
        hint = " (key rejected: check for a typo, stray spaces/quotes, or an expired key)" if r.status_code in (401, 403) else ""
        raise RuntimeError(f"{who} returned HTTP {r.status_code}: {body}{hint}")


def _clean_key(v):
    return (v or "").strip().strip("\"'").strip()

STOP = set("a an the of to in on for and or is are be it its at by with as from that this what how do does i my me we our you your can may must "
           "who when which there any per each if so than then also".split())


def tokens(text: str) -> list[str]:
    ws = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in ws if w not in STOP]


# --------------------------------------------------------------------------- embedders
class TfidfEmbedder:
    """Offline, deterministic. Used in tests and as a fallback when there is no Cohere key."""
    model_id = "tfidf-v1"
    default_min_score = 0.29  # calibrated on the DEV set (apps.rag.calibrate), not the test set

    def embed_documents(self, texts):
        toks = [tokens(t) for t in texts]
        df = Counter()
        for t in toks:
            df.update(set(t))
        n = len(texts)
        self.idf = {w: math.log((1 + n) / (1 + d)) + 1 for w, d in df.items()}
        return [self._vec(t) for t in toks]

    def embed_query(self, text):
        return self._vec(tokens(text))

    def _vec(self, toks):
        v = {w: (1 + math.log(c)) * self.idf[w] for w, c in Counter(toks).items() if w in self.idf}
        norm = math.sqrt(sum(x * x for x in v.values()))
        return {w: x / norm for w, x in v.items()} if norm else {}

    @staticmethod
    def sim(a, b):
        if len(a) > len(b):
            a, b = b, a
        return sum(x * b.get(w, 0.0) for w, x in a.items())


class CohereEmbedder:
    """Cohere embed v3 with DIFFERENT input types for documents and queries (the asymmetry fix from AskMyDocs)."""
    MODEL = "embed-english-v3.0"
    default_min_score = 0.30
    URL = "https://api.cohere.com/v2/embed"

    def __init__(self, api_key: str, client: httpx.Client | None = None, cache_path: str = "data/cohere_embed_cache.json"):
        self.key, self.client = api_key, client or httpx.Client(timeout=60)
        self.model_id = f"cohere:{self.MODEL}"
        self.cache_path = Path(cache_path)
        self.cache = json.loads(self.cache_path.read_text()) if self.cache_path.exists() else {}

    def _key(self, text, input_type):
        return hashlib.sha256(f"{self.MODEL}|{input_type}|{text}".encode()).hexdigest()

    def _embed(self, texts, input_type):
        missing = [t for t in dict.fromkeys(texts) if self._key(t, input_type) not in self.cache]
        for i in range(0, len(missing), 96):  # Cohere accepts up to 96 texts per call
            batch = missing[i:i + 96]
            vecs = self._post(batch, input_type)
            for t, v in zip(batch, vecs):
                norm = math.sqrt(sum(x * x for x in v)) or 1.0
                self.cache[self._key(t, input_type)] = [x / norm for x in v]
        if missing:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache))
        return [self.cache[self._key(t, input_type)] for t in texts]

    def _post(self, batch, input_type):
        body = {"model": self.MODEL, "texts": batch, "input_type": input_type, "embedding_types": ["float"]}
        for attempt in range(4):
            r = self.client.post(self.URL, json=body, headers={"Authorization": f"Bearer {self.key}"})
            if r.status_code in (429, 500, 502, 503) and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            _check(r, "Cohere embed")
            emb = r.json()["embeddings"]
            return emb["float"] if isinstance(emb, dict) else emb
        raise RuntimeError("cohere embed failed")

    def embed_documents(self, texts):
        return self._embed(texts, "search_document")

    def embed_query(self, text):
        return self._embed([text], "search_query")[0]

    @staticmethod
    def sim(a, b):
        return sum(x * y for x, y in zip(a, b))


# --------------------------------------------------------------------------- LLM
NOT_IN_DOCS = "NOT_IN_DOCUMENTS"


class GroqLLM:
    """Groq's OpenAI-compatible endpoint. temperature 0 + seed; the model id is pinned and printed in the report."""
    URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, api_key: str, model: str | None = None, client: httpx.Client | None = None, seed: int = 7):
        self.key, self.client, self.seed = api_key, client or httpx.Client(timeout=60), seed
        self.model = model or os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
        self.model_id = f"groq:{self.model}"

    def answer(self, question: str, chunks: list[dict], allow_refusal: bool) -> str:
        ctx = "\n\n".join(f"[{c['chunk_id']}] {c['text']}" for c in chunks)
        rule = (f"If the context does not contain the answer, reply with exactly {NOT_IN_DOCS} and nothing else. "
                if allow_refusal else "")
        system = ("You answer questions about company policy using ONLY the context. Be brief (one or two sentences). " + rule)
        payload = {"model": self.model, "temperature": 0, "seed": self.seed, "max_completion_tokens": 600,
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": f"Context:\n{ctx}\n\nQuestion: {question}"}]}
        if self.model.startswith("openai/gpt-oss"):
            payload["reasoning_effort"] = "low"
        for attempt in range(5):
            r = self.client.post(self.URL, json=payload, headers={"Authorization": f"Bearer {self.key}"})
            if r.status_code == 400 and "reasoning_effort" in payload:
                payload.pop("reasoning_effort")  # model/endpoint rejected the optional parameter
                continue
            if r.status_code in (429, 500, 502, 503) and attempt < 4:
                time.sleep(min(float(r.headers.get("retry-after", 2 ** attempt)), 20))
                continue
            _check(r, "Groq chat")
            text = (r.json()["choices"][0]["message"].get("content") or "").strip()
            if not text:
                raise RuntimeError("Groq returned an empty answer")
            return text
        raise RuntimeError("groq chat failed")


# --------------------------------------------------------------------------- bot
_INDEX_CACHE: dict = {}


def make_embedder(name: str = "auto", client=None):
    key = _clean_key(os.getenv("COHERE_API_KEY"))
    if name == "cohere" or (name == "auto" and key):
        if not key:
            raise RuntimeError("COHERE_API_KEY is not set")
        return CohereEmbedder(key, client)
    return TfidfEmbedder()


def make_llm(name: str = "auto", client=None):
    key = _clean_key(os.getenv("GROQ_API_KEY"))
    if name == "groq" or (name == "auto" and key):
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set")
        return GroqLLM(key, client=client)
    return None  # extractive fallback


class RagBot:
    def __init__(self, embedder, llm=None, k: int = 4, refusal: str = "on", min_score: float | None = None):
        self.llm, self.k, self.refusal = llm, k, refusal
        self.chunks = chunk_docs()
        ck = embedder.model_id
        if ck not in _INDEX_CACHE:
            # cache the embedder WITH its vectors: TF-IDF keeps its vocabulary on the instance, so a cached index
            # paired with a fresh embedder would crash on the second run
            _INDEX_CACHE[ck] = (embedder, embedder.embed_documents([f"{c['title']}. {c['text']}" for c in self.chunks]))
        self.emb, self.vecs = _INDEX_CACHE[ck]
        self.min_score = self.emb.default_min_score if min_score is None else min_score

    def retrieve(self, question: str) -> list[dict]:
        qv = self.emb.embed_query(question)
        scored = sorted(((self.emb.sim(qv, v), i) for i, v in enumerate(self.vecs)), key=lambda x: (-x[0], x[1]))[: self.k]
        return [{"rank": r + 1, "chunk_id": self.chunks[i]["chunk_id"], "doc_id": self.chunks[i]["doc_id"],
                 "title": self.chunks[i]["title"], "score": round(s, 4), "text": self.chunks[i]["text"]}
                for r, (s, i) in enumerate(scored)]

    def answer(self, question: str) -> dict:
        retrieved = self.retrieve(question)
        top = retrieved[0]["score"] if retrieved else 0.0
        out = {"retrieved": retrieved, "top_score": top, "min_score": self.min_score, "refused": False,
               "refusal_reason": None, "answer": ""}
        if self.refusal == "on" and top < self.min_score:
            out.update(refused=True, refusal_reason="top retrieval score below threshold",
                       answer="I can't answer that from the policy documents.")
            return out
        if self.llm is None:
            out["answer"] = retrieved[0]["text"]  # extractive fallback: no generation
            return out
        text = self.llm.answer(question, retrieved, allow_refusal=self.refusal == "on")
        if self.refusal == "on" and text.strip().strip(".") == NOT_IN_DOCS:
            out.update(refused=True, refusal_reason="model reported the context lacks the answer",
                       answer="I can't answer that from the policy documents.")
        else:
            out["answer"] = text
        return out
