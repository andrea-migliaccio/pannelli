"""Client for the ZCS Azzurro third-party API (spec v1.6)."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging

import httpx

from .config import load_config
from .models import Reading, reading_from_api

log = logging.getLogger(__name__)


# Fixed value documented in the ZCS API spec (same for every user); the per-user
# clientCode goes in the separate "client" header.
DEFAULT_AUTHORIZATION = "Zcs eHWAeEq0aYO0"


class ZcsError(Exception):
    pass


class ZcsClient:
    def __init__(
        self,
        api_url: str,
        client_code: str,
        thing_key: str,
        timeout: float = 30.0,
        authorization: str = DEFAULT_AUTHORIZATION,
    ):
        self.api_url = api_url
        self.thing_key = thing_key
        self._headers = {
            "Content-Type": "application/json",
            "Authorization": authorization,
            "client": client_code,
        }
        self._http = httpx.AsyncClient(timeout=timeout)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _post(self, command: str, extra_params: dict | None = None) -> dict:
        params = {"thingKey": self.thing_key, "requiredValues": "*"}
        params.update(extra_params or {})
        body = {command: {"command": command, "params": params}}
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                r = await self._http.post(self.api_url, headers=self._headers, json=body)
                r.raise_for_status()
                payload = r.json()
                break
            except (httpx.HTTPError, ValueError) as e:
                last_exc = e
                await asyncio.sleep(2 * (attempt + 1))
        else:
            raise ZcsError(f"{command} failed: {type(last_exc).__name__}") from last_exc
        # Response key may be "deviceAlarm" or " deviceAlarm" (spec typo): be lenient.
        inner = next((v for k, v in payload.items() if k.strip() == command), None)
        if not inner or not inner.get("success", False):
            raise ZcsError(f"{command}: unsuccessful response")
        return inner["params"]

    async def realtime(self) -> Reading:
        params = await self._post("realtimeData")
        for item in params.get("value", []):
            if self.thing_key in item:
                return reading_from_api(self.thing_key, item[self.thing_key])
        raise ZcsError("device not present in realtimeData response")

    async def alarms(self) -> list[int]:
        params = await self._post("deviceAlarm")
        for item in params.get("value", []):
            if self.thing_key in item:
                return list(item[self.thing_key].get("deviceAlarm", []))
        return []


async def _once() -> None:
    cfg = load_config()
    c = ZcsClient(cfg.api_url, cfg.client_code, cfg.thing_key, authorization=cfg.authorization)
    try:
        print(json.dumps(vars(await c.realtime()), indent=2))
        print("alarms:", await c.alarms())
    finally:
        await c.aclose()


if __name__ == "__main__":
    argparse.ArgumentParser(description="Fetch one realtime sample and print it").parse_args()
    asyncio.run(_once())
