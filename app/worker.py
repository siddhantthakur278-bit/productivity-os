"""Shared bounded worker pool. A failing helper only fails its own job."""
import asyncio
import logging
import os
import socket
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import psutil

from . import events, models as m, queue
from .config import Settings
from .db import Database, utcnow
from .registry import Registry
from .state import is_paused

log = logging.getLogger("worker")


class JobCancelled(Exception):
    pass


class Worker:
    def __init__(self, db: Database, reg: Registry, cfg: Settings):
        self.db, self.reg, self.cfg = db, reg, cfg
        self.owner = f"{socket.gethostname()[:30]}:{os.getpid()}:{uuid.uuid4().hex[:8]}"
        self.pool = ThreadPoolExecutor(max_workers=cfg.worker_concurrency, thread_name_prefix="helper")

    def limit(self) -> int:
        if psutil.virtual_memory().percent >= self.cfg.memory_high_percent:
            return 1
        return self.cfg.worker_concurrency

    def _claim(self):
        with self.db.session() as s:
            return queue.claim(s, self.owner, self.cfg.lease_seconds, critical_only=is_paused(s))

    def _load(self, helper, params):
        with self.db.session() as s:
            return helper.load(s, params, utcnow())

    def _commit(self, job_id, helper, output) -> bool:
        with self.db.session() as s:
            if not queue.succeed(s, job_id, self.owner, output.model_dump(mode="json")):
                return False  # lease lost or cancelled: discard, so effects never apply twice
            if helper.apply:
                helper.apply(s, output, utcnow())
            for new in (helper.emit(output) if helper.emit else []):
                events.emit(s, self.reg, new)
            for nxt in helper.then:
                target = self.reg.helpers[nxt]
                queue.enqueue(s, nxt, f"after:{job_id}:{nxt}", priority=target.priority,
                              max_attempts=target.max_attempts)
        return True

    async def _compute(self, job, helper):
        loop = asyncio.get_running_loop()

        def work():
            data = self._load(helper, job.params)
            return helper.output_model.model_validate(helper.run(data))

        future = loop.run_in_executor(self.pool, work)
        deadline = loop.time() + helper.timeout_seconds
        interval = max(self.cfg.lease_seconds / 3, 0.05)
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise TimeoutError(f"exceeded {helper.timeout_seconds}s")
            done, _ = await asyncio.wait({future}, timeout=min(interval, remaining))
            if done:
                return future.result()
            with self.db.session() as s:
                alive = queue.heartbeat(s, job.id, self.owner, self.cfg.lease_seconds)
            if not alive:
                raise JobCancelled()

    async def execute(self, job) -> None:
        started, outcome, error = time.monotonic(), "succeeded", None
        try:
            helper = self.reg.helpers.get(job.agent_id)
            if helper is None:
                raise LookupError(f"no handler for {job.agent_id}")
            output = await self._compute(job, helper)
            if not self._commit(job.id, helper, output):
                raise JobCancelled()
        except JobCancelled:
            outcome, error = "cancelled", "cancelled or lease lost"
            with self.db.session() as s:
                queue.fail(s, job.id, self.owner, error)
        except Exception as exc:
            outcome, error = "failed", f"{type(exc).__name__}: {exc}"
            log.warning("job %s %s failed: %s", job.id, job.agent_id, error)
            with self.db.session() as s:
                queue.fail(s, job.id, self.owner, error)
        with self.db.session() as s:
            s.add(m.ExecutionLog(job_id=job.id, agent_id=job.agent_id, attempt=job.attempts, outcome=outcome,
                                 duration_ms=int((time.monotonic() - started) * 1000),
                                 error=error[:2000] if error else None))

    async def drain(self) -> int:
        """Run everything currently due, then return (used by tests and the CLI)."""
        running: set[asyncio.Task] = set()
        total = 0
        while True:
            while len(running) < self.limit() and (job := self._claim()):
                running.add(asyncio.create_task(self.execute(job)))
                total += 1
            if not running:
                return total
            _, running = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)

    async def run(self, stop: asyncio.Event) -> None:
        running: set[asyncio.Task] = set()
        while not stop.is_set():
            try:
                while len(running) < self.limit() and (job := self._claim()):
                    running.add(asyncio.create_task(self.execute(job)))
            except Exception:
                log.exception("claim failed; retrying")
            running = {t for t in running if not t.done()}
            try:
                await asyncio.wait_for(stop.wait(), self.cfg.poll_seconds)
            except TimeoutError:
                pass
        if running:
            await asyncio.wait(running)
