# app/batching.py
import asyncio
from typing import Any, List, Tuple
from .config import settings
from .model import Model
import time
import logging

logger = logging.getLogger(__name__)

class Batcher:
    """
    Batcher collects incoming requests and processes them in batches for efficiency.
    Handles timeouts, batch size, and graceful shutdown. Thread-safe for asyncio.
    """
    def __init__(self, model: Model):
        """
        Args:
            model (Model): The model instance to use for batch prediction.
        """
        self.model = model
        self.queue: asyncio.Queue[Tuple[Any, asyncio.Future]] = asyncio.Queue()
        self._task = None
        self.batch_size = settings.BATCH_SIZE
        self.max_delay = settings.BATCH_MAX_DELAY_MS / 1000.0

    async def start(self):
        """Start the batch processing worker."""
        self._task = asyncio.create_task(self._worker())

    async def stop(self):
        """Stop the batch processing worker gracefully."""
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def submit(self, payload: Any, timeout: float | None = None):
        """
        Submit a single request payload and wait for its result.
        Args:
            payload (Any): The request data.
            timeout (float | None): Timeout in seconds. Defaults to settings.REQUEST_TIMEOUT_S.
        Returns:
            The model's prediction result for this payload.
        Raises:
            asyncio.TimeoutError: If the request times out.
        """
        if timeout is None:
            timeout = settings.REQUEST_TIMEOUT_S

        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        await self.queue.put((payload, fut))
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            # best-effort remove future from queue if still pending (non-atomic)
            try:
                # rebuild queue without this future
                new_q = asyncio.Queue()
                while not self.queue.empty():
                    item = self.queue.get_nowait()
                    if item[1] is not fut:
                        new_q.put_nowait(item)
                self.queue = new_q
            except Exception:
                pass
            if not fut.done():
                fut.set_exception(asyncio.TimeoutError())
            raise

    async def _worker(self):
        """
        Worker coroutine that collects requests into batches and processes them.
        Handles batch size, max delay, and sets results or exceptions on futures.
        """
        while True:
            batch = []
            futures = []
            # always wait for first item
            item = await self.queue.get()
            payload, fut = item
            batch.append(payload); futures.append(fut)
            start = time.time()
            # collect up to batch_size or until max_delay
            while len(batch) < self.batch_size:
                remaining = self.max_delay - (time.time() - start)
                if remaining <= 0:
                    break
                try:
                    item = await asyncio.wait_for(self.queue.get(), timeout=remaining)
                    p, f = item
                    batch.append(p); futures.append(f)
                except asyncio.TimeoutError:
                    break

            # log for demo / debugging
            logger.info("Processing batch size=%d", len(batch))

            # do inference and set futures
            try:
                results = await self.model.predict_batch(batch)
                for f, r in zip(futures, results):
                    if not f.done():
                        f.set_result(r)
            except Exception as e:
                logger.exception("Error during batch prediction")
                for f in futures:
                    if not f.done():
                        f.set_exception(e)
