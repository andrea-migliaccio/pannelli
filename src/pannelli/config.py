"""Configuration: environment variables, optionally overlaid on a YAML file."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

log = logging.getLogger(__name__)

MIN_POLL_SECONDS = 300  # the inverter does not sample faster than 5 minutes


@dataclass
class Config:
    client_code: str
    thing_key: str
    telegram_token: str
    allowed_chat_ids: list[int]
    api_url: str = "https://third.zcsazzurroportal.com:19003/"
    authorization: str = "Zcs eHWAeEq0aYO0"
    poll_interval: int = MIN_POLL_SECONDS
    zero_consumption_readings: int = 3
    alarm_reminder_minutes: int = 0  # 0 = no repeated reminders
    db_path: str = "/data/pannelli.db"
    timezone: str = "Europe/Rome"
    retention_days: int = 0  # 0 = keep everything
    extra: dict = field(default_factory=dict)


def _get(env: dict, yml: dict, key: str, default=None):
    v = env.get(key.upper())
    if v not in (None, ""):
        return v
    v = yml.get(key.lower())
    return default if v in (None, "") else v


def load_config(path: str | None = None, env: dict | None = None) -> Config:
    env = dict(os.environ) if env is None else env
    path = path or env.get("PANNELLI_CONFIG") or "config.yaml"
    yml: dict = {}
    if Path(path).is_file():
        yml = yaml.safe_load(Path(path).read_text()) or {}

    missing = []

    def req(key: str):
        v = _get(env, yml, key)
        if v is None:
            missing.append(key.upper())
        return v

    client_code = req("client_code")
    thing_key = req("thing_key")
    token = req("telegram_token")
    chats_raw = req("allowed_chat_ids")
    if missing:
        raise SystemExit(f"Missing required configuration: {', '.join(missing)}")

    if isinstance(chats_raw, (list, tuple)):
        chat_ids = [int(c) for c in chats_raw]
    else:
        chat_ids = [int(c) for c in str(chats_raw).replace(";", ",").split(",") if c.strip()]

    poll = int(_get(env, yml, "poll_interval", MIN_POLL_SECONDS))
    if poll < MIN_POLL_SECONDS:
        log.warning("POLL_INTERVAL=%s is below the minimum, using %s", poll, MIN_POLL_SECONDS)
        poll = MIN_POLL_SECONDS

    return Config(
        client_code=str(client_code),
        thing_key=str(thing_key).strip(),
        telegram_token=str(token),
        allowed_chat_ids=chat_ids,
        api_url=str(_get(env, yml, "api_url", Config.api_url)),
        authorization=str(_get(env, yml, "authorization", Config.authorization)),
        poll_interval=poll,
        zero_consumption_readings=max(1, int(_get(env, yml, "zero_consumption_readings", 3))),
        alarm_reminder_minutes=int(_get(env, yml, "alarm_reminder_minutes", 0)),
        db_path=str(_get(env, yml, "db_path", "/data/pannelli.db")),
        timezone=str(_get(env, yml, "timezone", "Europe/Rome")),
        retention_days=int(_get(env, yml, "retention_days", 0)),
    )
