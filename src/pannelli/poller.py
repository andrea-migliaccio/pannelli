from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone

from .alarms import AlarmEvent, ZeroConsumptionAlarm
from .config import Config
from .db import Database
from .zcs import ZcsClient, ZcsError

log = logging.getLogger(__name__)

Notify = Callable[[str], Awaitable[None]]


class Poller:
    def __init__(self, cfg: Config, client: ZcsClient, db: Database, notify: Notify):
        self.cfg, self.client, self.db, self.notify = cfg, client, db, notify
        self.alarm = ZeroConsumptionAlarm(
            cfg.zero_consumption_readings, cfg.alarm_reminder_minutes, cfg.poll_interval // 60
        )
        self.api_failures = 0
        self._api_notice_at: datetime | None = None

    async def poll_once(self) -> None:
        try:
            reading = await self.client.realtime()
        except ZcsError as e:
            self.api_failures += 1
            log.warning("API error (%d in a row): %s", self.api_failures, e)
            await self._maybe_notify_api_down()
            return
        if self.api_failures >= 3:
            await self.notify("✅ ZCS API reachable again.")
        self.api_failures = 0
        self._api_notice_at = None
        if not self.db.insert_reading(reading):
            log.info("Stale sample (lastUpdate unchanged), not counted")
            return
        ev: AlarmEvent | None = self.alarm.evaluate(reading)
        if ev:
            self.db.log_event(ev.kind, ev.message)
            await self.notify(ev.message)

    async def _maybe_notify_api_down(self) -> None:
        now = datetime.now(timezone.utc)
        if self.api_failures >= 3 and (
            self._api_notice_at is None or now - self._api_notice_at > timedelta(hours=6)
        ):
            self._api_notice_at = now
            msg = f"⚠️ ZCS API unreachable for {self.api_failures} polls in a row."
            self.db.log_event("api_down", msg)
            await self.notify(msg)

    async def run(self) -> None:
        purge_day = None
        while True:
            try:
                await self.poll_once()
                today = datetime.now(timezone.utc).date()
                if purge_day != today:
                    self.db.purge(self.cfg.retention_days)
                    purge_day = today
            except Exception:  # never let the loop die
                log.exception("Unexpected error in poll loop")
            await asyncio.sleep(self.cfg.poll_interval)
