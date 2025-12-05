import threading
import math
from prometheus_client import Gauge, Histogram
import itertools
from .model import Model
from typing import Any

# Prometheus metrics for adaptive batching
BATCH_SIZE_GAUGE = Gauge("batch_size", "Batch size per lane", ["lane"])
QUEUE_LENGTH_GAUGE = Gauge("queue_length", "Queue length per lane", ["lane"])
BATCH_LATENCY_HIST = Histogram("batch_latency_seconds", "Batch latency per lane", ["lane"])

class AdaptiveBatcher:
    """
    Adaptive batcher with two lanes (latency/throughput), EMA-based batch size, and Prometheus metrics.
    """
    def __init__(self, model: Model, target_latency_ms=50, min_batch=2, max_batch=32):
        self.model = model
        self.target_latency_ms = target_latency_ms
        self.min_batch = min_batch
        self.max_batch = max_batch
        self.ema_batch = min_batch
        self.alpha = 0.2  # EMA smoothing
        self.lanes = None
        self._task = None
        self._batch_id = itertools.count()
        self._lock = threading.Lock()

    def start(self):
        self._task = asyncio.create_task(self._worker())

    async def stop(self):
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def submit(self, payload: Any, lane: str = "throughput", timeout: float | None = None):
        logger.info(f"submit called: payload={payload} lane={lane} timeout={timeout}")
        if lane not in self.lanes:
            raise ValueError(f"Unknown lane: {lane}")
        if timeout is None:
            timeout = settings.REQUEST_TIMEOUT_S
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        await self.lanes[lane].put((payload, fut, time.time()))
        logger.info(f"Request enqueued in lane={lane}, queue size={self.lanes[lane].qsize()}")
        try:
            logger.info(f"Waiting for result in submit for lane={lane}")
            result = await asyncio.wait_for(fut, timeout)
            logger.info(f"submit returning result for lane={lane}")
            return result
        except asyncio.TimeoutError:
            logger.warning(f"submit timed out for lane={lane}")
            if not fut.done():
                fut.set_exception(asyncio.TimeoutError())
            raise

    async def _worker(self):
        logger.info("AdaptiveBatcher worker started")
        while True:
            logger.info("Worker loop: checking lanes")
            batch, futures, lane, enqueue_times = [], [], None, []
            for lane_name in ["latency", "throughput"]:
                if not self.lanes[lane_name].empty():
                    lane = lane_name
                    logger.info(f"Worker found non-empty lane: {lane}")
                    item = await self.lanes[lane].get()
                    logger.info(f"Worker got item from lane={lane}")
                    break
            else:
                logger.info("Worker waiting for any lane to fill")
                tasks = {l: asyncio.create_task(self.lanes[l].get()) for l in self.lanes}
                done, _ = await asyncio.wait(list(tasks.values()), return_when=asyncio.FIRST_COMPLETED)
                lane = None
                for l, t in tasks.items():
                    if t in done:
                        lane = l
                        item = t.result()
                        logger.info(f"Worker got item from lane={lane} after wait")
                        break
                if lane is None:
                    logger.info("Worker found no lane after wait, continuing")
                    continue
            payload, fut, enq = item
            batch.append(payload); futures.append(fut); enqueue_times.append(enq)
            batch_target = int(round(self.ema_batch))
            start = time.time()
            while len(batch) < batch_target and not self.lanes[lane].empty():
                p, f, enq = await self.lanes[lane].get()
                batch.append(p); futures.append(f); enqueue_times.append(enq)
            logger.info(f"Batcher processing batch: lane={lane} size={len(batch)} batch_target={batch_target}")
            BATCH_SIZE_GAUGE.labels(lane=lane).set(len(batch))
            QUEUE_LENGTH_GAUGE.labels(lane=lane).set(self.lanes[lane].qsize())
            batch_id = next(self._batch_id)
            logger.info(f"Processing batch_id={batch_id} lane={lane} size={len(batch)}")
            t0 = time.time()
            try:
                results = await self.model.predict_batch(batch)
                logger.info(f"Batcher got results for batch_id={batch_id}")
                for f, r in zip(futures, results):
                    if not f.done():
                        f.set_result(r)
            except Exception as e:
                logger.exception("Error during batch prediction")
                for f in futures:
                    if not f.done():
                        f.set_exception(e)
            latency = (time.time() - t0)
            BATCH_LATENCY_HIST.labels(lane=lane).observe(latency)
            with self._lock:
                observed_latency_ms = latency * 1000
                if observed_latency_ms > 0:
                    new_batch = self.ema_batch * (self.target_latency_ms / observed_latency_ms)
                    new_batch = max(self.min_batch, min(self.max_batch, new_batch))
                    self.ema_batch = self.alpha * new_batch + (1 - self.alpha) * self.ema_batch

    def set_knobs(self, target_latency_ms=None, min_batch=None, max_batch=None):
        with self._lock:
            if target_latency_ms is not None:
                self.target_latency_ms = target_latency_ms
            if min_batch is not None:
                self.min_batch = min_batch
            if max_batch is not None:
                self.max_batch = max_batch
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
