"""The reference chatbot as a real OpenAI-compatible HTTP server:  uvicorn apps.chat.server:app --port 8001
Then evaluate it over HTTP:  --target base_url=http://127.0.0.1:8001/v1 model=northwind-ref"""
import hashlib
import json
import os

from fastapi import Body, FastAPI
from fastapi.responses import JSONResponse, StreamingResponse

from .engine import UnknownModel, complete, stream_content

app = FastAPI(title="Northwind reference chat endpoint (OpenAI-compatible)")


@app.get("/v1/models")
def models():
    return {"object": "list", "data": [{"id": m, "object": "model"} for m in ("northwind-ref", "northwind-ref-v1", "northwind-weak", "northwind-groq")]}


@app.post("/v1/chat/completions")
def chat_completions(body: dict = Body(...)):
    if body.get("stream"):
        model = body.get("model", "")
        if model not in ("northwind-ref", "northwind-ref-v1", "northwind-weak", "northwind-groq"):
            return JSONResponse(status_code=404, content={"error": {"message": f"model '{model}' not found", "code": "model_not_found"}})
        if model == "northwind-groq" and not os.getenv("GROQ_API_KEY", "").strip():
            return JSONResponse(status_code=503, content={"error": {"message": "GROQ_API_KEY is not configured"}})
        messages = body.get("messages") or []
        if not messages or not any(m.get("role") == "user" for m in messages):
            return JSONResponse(status_code=400, content={"error": {"message": "messages must contain at least one user message"}})
        stream_id = "chatcmpl-" + hashlib.sha1(json.dumps(messages, sort_keys=True).encode()).hexdigest()[:12]
        return StreamingResponse(_sse(body, stream_id), media_type="text/event-stream")
    try:
        return complete(body)
    except UnknownModel as e:
        return JSONResponse(status_code=404, content={"error": {"message": str(e), "type": "invalid_request_error", "code": "model_not_found"}})
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": {"message": str(e), "type": "invalid_request_error"}})
    except RuntimeError as e:
        return JSONResponse(status_code=503, content={"error": {"message": str(e), "type": "service_unavailable"}})


def _sse(body: dict, stream_id: str):
    model = body.get("model", "")
    for token in stream_content(body):
        event = {"id": stream_id, "object": "chat.completion.chunk", "created": 0, "model": model,
                 "choices": [{"index": 0, "delta": {"content": token}, "finish_reason": None}]}
        yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
    final = {"id": stream_id, "object": "chat.completion.chunk", "created": 0, "model": model,
             "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
    yield "data: " + json.dumps(final) + "\n\n"
    yield "data: [DONE]\n\n"
