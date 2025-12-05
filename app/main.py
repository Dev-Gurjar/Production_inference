# app/main.py
import logging
import asyncio
import time
from typing import Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel

from .model_manager import ModelManager
from .batching import Batcher, AdaptiveBatcher
from .auth import verify_jwt
from .telemetry import REQUEST_COUNT, REQUEST_LATENCY, metrics_endpoint
from .config import settings

# logging config so batcher logs appear
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Production Inference Service")

_model_manager: Optional[ModelManager] = None
_batcher: Optional[AdaptiveBatcher] = None

class PredictRequest(BaseModel):
    data: dict

@app.on_event("startup")
async def startup_event():
    global _model_manager, _batcher
    logger.info("Starting up: loading model manager and adaptive batcher")
    try:
        # Initial spec: model_name and version
        initial_spec = {"model_name": "distilbert-base-uncased-finetuned-sst-2-english", "version": "v1"}
        _model_manager = ModelManager(initial_spec)
        # Load model weights
        await _model_manager._model_instance.load()
        await _model_manager._model_instance.warmup()
        _batcher = AdaptiveBatcher(_model_manager._model_instance)
        _batcher.lanes = {
            "latency": asyncio.Queue(),
            "throughput": asyncio.Queue(),
        }
        asyncio.get_event_loop().create_task(_batcher._worker())
        logger.info("AdaptiveBatcher started")
    except Exception as e:
        logger.exception(f"Startup failed: {e}")
        import sys
        sys.exit(1)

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

from fastapi import Query


from fastapi import Response, Request
import uuid
import json


@app.post("/predict")
async def predict(
    req: Request,
    user=Depends(verify_jwt)
):
    """
    Receives a single request (JSON {"text": ...}), submits to batcher,
    and returns the intent classification result. Priority lane for urgent requests.
    Annotates response with X-Model-Version and writes audit log.
    """
    if _batcher is None or _model_manager is None:
        raise HTTPException(status_code=503, detail="Service not ready")
    REQUEST_COUNT.labels(endpoint="/predict").inc()
    start = time.time()
    body = await req.json()
    text = body.get("text")
    tenant = req.headers.get("X-Tenant-ID", "public")
    priority = req.headers.get("X-Priority", "throughput")
    request_id = str(uuid.uuid4())
    user_id = user.get("sub", "unknown")
    lane = "latency" if priority == "lowlatency" else "throughput"
    # Submit to batcher
    try:
        # Submit a single string for batch prediction
        result = await _batcher.submit(text, lane=lane, timeout=None)
        REQUEST_LATENCY.labels(endpoint="/predict").observe(time.time() - start)
        model_version = _model_manager.get_version()
        _model_manager.write_audit(request_id, tenant, user_id, model_version, text, result)
        return Response(
            content=json.dumps({"result": result}),
            media_type="application/json",
            headers={"X-Model-Version": str(model_version)}
        )
    except asyncio.TimeoutError:
        logger.warning("Request timed out")
        raise HTTPException(status_code=504, detail="Request timed out")
    except Exception as e:
        logger.exception("Internal error handling predict")
        raise HTTPException(status_code=500, detail=str(e))

# Model version endpoint
@app.get("/model/version")
async def model_version():
    if _model_manager is None:
        raise HTTPException(status_code=503, detail="Model manager not ready")
    version = _model_manager.get_version()
    return {"model_version": version}

# Model reload endpoint
@app.post("/model/reload")
async def model_reload(version: str):
    global _batcher
    if _model_manager is None:
        raise HTTPException(status_code=503, detail="Model manager not ready")
    try:
        logger.info(f"Reloading model: instance={_model_manager._model_instance}")
        load_fn = getattr(_model_manager._model_instance, "load", None)
        warmup_fn = getattr(_model_manager._model_instance, "warmup", None)
        logger.info(f"load_fn={load_fn}, warmup_fn={warmup_fn}")
        if load_fn is None or warmup_fn is None:
            logger.error("Model instance load or warmup method is None!")
            raise HTTPException(status_code=500, detail="Model instance load or warmup method is None!")
        if asyncio.iscoroutinefunction(load_fn):
            await load_fn()
        else:
            load_fn()
        if asyncio.iscoroutinefunction(warmup_fn):
            await warmup_fn()
        else:
            warmup_fn()
        # Restart batcher with new model instance
        if _batcher:
            await _batcher.stop()
        _batcher = AdaptiveBatcher(_model_manager._model_instance)
        _batcher.start()
        return {"status": "ok", "model_version": version}
    except Exception as e:
        logger.exception(f"Model reload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Runtime knob adjustment endpoint
from fastapi import Body

class Knobs(BaseModel):
    target_latency_ms: int | None = None
    min_batch: int | None = None
    max_batch: int | None = None

@app.post("/batcher/knobs")
async def set_batcher_knobs(knobs: Knobs):
    if _batcher is None:
        raise HTTPException(status_code=503, detail="Batcher not ready")
    _batcher.set_knobs(
        target_latency_ms=knobs.target_latency_ms,
        min_batch=knobs.min_batch,
        max_batch=knobs.max_batch,
    )
    return {"status": "ok", "knobs": knobs.dict()}

if __name__ == "__main__":
    # run with: python -m app.main OR uvicorn app.main:app --host 0.0.0.0 --port 8000
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, log_level="info")
