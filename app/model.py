# app/model.py
import asyncio
from typing import Any, List

class Model:
    """
    Minimal demo model: load(), warmup(), predict_batch().
    Replace with real Torch/ONNX load/predict for production.
    """
    def __init__(self, path: str | None = None):
        """
        Args:
            path (str | None): Path to model weights (optional).
        """
        self.path = path
        self._loaded = False

    async def load(self):
        """Simulate model load (replace with real load in production)."""
        await asyncio.sleep(0.05)
        self._loaded = True

    async def warmup(self, n_runs: int = 2):
        """Run small inferences to warm up caches and avoid cold-start latency."""
        for _ in range(n_runs):
            await self.predict_batch([{"warmup": True}])

    async def predict_batch(self, inputs: List[Any]) -> List[Any]:
        """
        Simulate inference cost proportional to batch size.
        Args:
            inputs (List[Any]): List of input payloads.
        Returns:
            List[Any]: List of prediction results.
        """
        await asyncio.sleep(0.01 * max(1, len(inputs)))
        return [{"prediction": "ok", "input_summary": len(inputs)} for _ in inputs]
