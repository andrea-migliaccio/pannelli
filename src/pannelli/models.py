from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import datetime, timezone


@dataclass
class Reading:
    """One realtimeData sample. Power in W, energy in kWh (daily), soc in %."""

    thing_key: str
    last_update: str  # ISO timestamp reported by the inverter
    power_generating: float | None = None
    power_importing: float | None = None
    power_exporting: float | None = None
    power_consuming: float | None = None
    power_charging: float | None = None
    power_discharging: float | None = None
    battery_soc: float | None = None
    energy_generating: float | None = None
    energy_importing: float | None = None
    energy_exporting: float | None = None
    energy_consuming: float | None = None
    energy_charging: float | None = None
    energy_discharging: float | None = None
    fetched_at: str = ""

    @staticmethod
    def columns() -> list[str]:
        return [f.name for f in fields(Reading)]

    @property
    def last_update_dt(self) -> datetime | None:
        try:
            return datetime.fromisoformat(self.last_update.replace("Z", "+00:00"))
        except ValueError:
            return None


def _camel_to_snake(s: str) -> str:
    out = []
    for ch in s:
        if ch.isupper():
            out.append("_")
            out.append(ch.lower())
        else:
            out.append(ch)
    return "".join(out)


def reading_from_api(thing_key: str, data: dict) -> Reading:
    names = set(Reading.columns())
    kwargs: dict = {}
    for k, v in data.items():
        snake = "battery_soc" if k == "batterySoC" else _camel_to_snake(k)
        if snake in names and snake not in ("thing_key", "last_update", "fetched_at"):
            try:
                kwargs[snake] = float(v)
            except (TypeError, ValueError):
                pass
    return Reading(
        thing_key=thing_key,
        last_update=str(data.get("lastUpdate", "")),
        fetched_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **kwargs,
    )
