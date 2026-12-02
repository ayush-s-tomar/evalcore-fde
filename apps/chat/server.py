"""The reference chatbot as a real OpenAI-compatible HTTP server:  uvicorn apps.chat.server:app --port 8001
Then evaluate it over HTTP:  --target base_url=http://127.0.0.1:8001/v1 model=northwind-ref"""
from fastapi import Body, FastAPI
from fastapi.responses import JSONResponse

from .engine import UnknownModel, complete

app = FastAPI(title="Northwind reference chat endpoint (OpenAI-compatible)")


@app.get("/v1/models")
def models():
    return {"object": "list", "data": [{"id": m, "object": "model"} for m in ("northwind-ref", "northwind-ref-v1", "northwind-weak", "northwind-groq")]}


@app.post("/v1/chat/completions")
def chat_completions(body: dict = Body(...)):
    try:
        return complete(body)
    except UnknownModel as e:
        return JSONResponse(status_code=404, content={"error": {"message": str(e), "type": "invalid_request_error", "code": "model_not_found"}})
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": {"message": str(e), "type": "invalid_request_error"}})
