from __future__ import annotations

import asyncio
import logging
import os
import signal

from .bot import build_app, notify_all
from .config import load_config
from .db import Database
from .poller import Poller
from .zcs import ZcsClient

log = logging.getLogger("pannelli")


async def amain() -> None:
    cfg = load_config()
    db = Database(cfg.db_path)
    client = ZcsClient(cfg.api_url, cfg.client_code, cfg.thing_key, authorization=cfg.authorization)
    app = build_app(cfg, db)

    async def notify(text: str) -> None:
        await notify_all(app, cfg.allowed_chat_ids, text)

    poller = Poller(cfg, client, db, notify)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    async with app:
        await app.start()
        await app.updater.start_polling(drop_pending_updates=True)
        task = asyncio.create_task(poller.run())
        log.info("Started: polling every %ss, db=%s", cfg.poll_interval, cfg.db_path)
        await stop.wait()
        log.info("Shutting down")
        task.cancel()
        await app.updater.stop()
        await app.stop()
    await client.aclose()
    db.close()


def run() -> None:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # httpx logs full URLs; the bot token is part of Telegram URLs, so keep it quiet
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(amain())
