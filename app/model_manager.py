import asyncio
from typing import List, Any
from .models.intent_model import IntentModel
from .fallback import keyword_fallback
import time
import uuid
import csv
import os

class ModelManager:
    def __init__(self, initial_spec: dict):
        self._lock = asyncio.Lock()
        self._model_instance = None
        self._version = None
        self.audit_dir = "audit"
        os.makedirs(self.audit_dir, exist_ok=True)
        self._load_initial(initial_spec)

    def _load_initial(self, spec):
        m = IntentModel(spec["model_name"])
        self._model_instance = m
        self._version = spec.get("version", "v0")

    async def load_and_swap(self, model_name: str, version: str):
        new_model = IntentModel(model_name)
        await new_model.load()
        await new_model.warmup()
        async with self._lock:
            old = self._model_instance
            self._model_instance = new_model
            self._version = version
        return {"old_version": getattr(old, "model_name", None), "new_version": version}

    def get_version(self):
        return self._version

    async def predict_batch(self, inputs):
        try:
            return await self._model_instance.predict_batch(inputs)
        except Exception as e:
            return keyword_fallback(inputs)

    def write_audit(self, request_id, tenant, user, model_version, inputs, outputs):
        fpath = os.path.join(self.audit_dir, f"audit_{int(time.time())}.csv")
        row = {
            "request_id": request_id, "tenant": tenant, "user": user, "model_version": model_version,
            "inputs": str(inputs), "outputs": str(outputs), "ts": int(time.time())
        }
        with open(fpath, "a", newline='') as fh:
            writer = csv.DictWriter(fh, fieldnames=list(row.keys()))
            if fh.tell() == 0:
                writer.writeheader()
            writer.writerow(row)
