"""The prediction endpoint the ML evaluation targets. Mounted by evalcore/api.py at /ml.
POST /ml/predict/{model}  {"rows": [{feature: value, ...}]}  ->  {"proba": [P(good credit), ...]}"""
from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException

from . import models

router = APIRouter(prefix="/ml", tags=["ml-model"])


@router.get("/models")
def list_models():
    try:
        return [models.describe(n) for n in models.MODEL_NAMES]
    except FileNotFoundError as e:
        raise HTTPException(503, str(e))


@router.post("/predict/{model}")
def predict(model: str, body: dict = Body(...)):
    try:
        return {"model": model, "proba": models.predict_proba(model, body["rows"])}
    except KeyError as e:
        raise HTTPException(404, str(e.args[0]))
    except (ValueError, TypeError) as e:
        raise HTTPException(422, str(e))
    except FileNotFoundError as e:
        raise HTTPException(503, str(e))
