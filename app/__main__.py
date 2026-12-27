"""python -m app [init|api|worker|once]"""
import asyncio
import json
import logging
import os
import signal
import sys
import time

from .config import Settings
from .db import Database
from .pods import build_registry
from .scheduler import purge, tick
from .worker import Worker


async def serve(worker: Worker, db, reg, cfg) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    async def schedule():
        last_purge = 0.0
        while not stop.is_set():
            try:
                tick(db, reg, cfg)
                if time.monotonic() - last_purge > 3600:
                    purge(db, cfg)
                    last_purge = time.monotonic()
            except Exception:
                logging.exception("scheduler tick failed; retrying")
            try:
                await asyncio.wait_for(stop.wait(), 15)
            except TimeoutError:
                pass

    await asyncio.gather(schedule(), worker.run(stop))


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"t": self.formatTime(record), "level": record.levelname, "logger": record.name,
               "msg": record.getMessage()}
        if record.exc_info:
            out["exception"] = self.formatException(record.exc_info)
        return json.dumps(out)


def main() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    cfg = Settings()
    if cmd == "api":
        import uvicorn

        from .api import create_app
        port = int(os.environ.get("PORT", "8000"))
        uvicorn.run(create_app(cfg), host="127.0.0.1" if len(sys.argv) < 3 else sys.argv[2], port=port)
        return
    db, reg = Database(cfg.database_url), build_registry()
    if cmd == "init":
        with db.session() as s:
            reg.sync(s)
        print(f"registered {len(reg.leads)} leads + {len(reg.helpers)} helpers = {reg.agent_count} agents")
    elif cmd == "worker":
        asyncio.run(serve(Worker(db, reg, cfg), db, reg, cfg))
    elif cmd == "once":
        tick(db, reg, cfg)
        print(f"executed {asyncio.run(Worker(db, reg, cfg).drain())} jobs")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
