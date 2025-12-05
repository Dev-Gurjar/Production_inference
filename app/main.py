# app/main.py
import logging
import asyncio
import time
from typing import Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel

from .model import Model
from .batching import Batcher
from .auth import verify_jwt
from .telemetry import REQUEST_COUNT, REQUEST_LATENCY, metrics_endpoint
from .config import settings

# logging config so batcher logs appear
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Production Inference Service")

_model: Optional[Model] = None
_batcher: Optional[Batcher] = None

class PredictRequest(BaseModel):
    data: dict

@app.on_event("startup")
async def startup_event():
    global _model, _batcher
    logger.info("Starting up: loading model and starting batcher")
    _model = Model()
    await _model.load()
    # warmup to avoid cold-start jitter
    try:
        await _model.warmup()
        logger.info("Model warmup completed")
    except Exception:
        logger.exception("Warmup failed (continuing)")

    _batcher = Batcher(_model)
    await _batcher.start()
    logger.info("Batcher started")

@app.on_event("shutdown")
async def shutdown_event():
    global _batcher
    logger.info("Shutting down: stopping batcher")
    if _batcher:
        await _batcher.stop()
        logger.info("Batcher stopped")

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/metrics")
async def metrics():
    # telemetry.metrics_endpoint returns a FastAPI Response
    return metrics_endpoint()

@app.post("/predict")
async def predict(req: PredictRequest, user=Depends(verify_jwt)):
    """
    Receives a single request (JSON `{"data": ...}`), submits to the batcher,
    and returns the single-item inference result. Authentication via verify_jwt.
    """
    if _batcher is None:
        raise HTTPException(status_code=503, detail="Service not ready")
    REQUEST_COUNT.labels(endpoint="/predict").inc()
    start = time.time()
    try:
        # leave timeout as None to use settings.REQUEST_TIMEOUT_S inside Batcher.submit
        res = await _batcher.submit(req.data, timeout=None)
        REQUEST_LATENCY.labels(endpoint="/predict").observe(time.time() - start)
        return {"result": res}
    except asyncio.TimeoutError:
        logger.warning("Request timed out")
        raise HTTPException(status_code=504, detail="Request timed out")
    except Exception as e:
        logger.exception("Internal error handling predict")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    # run with: python -m app.main OR uvicorn app.main:app --host 0.0.0.0 --port 8000
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, log_level="info")
