"""Zero-consumption alarm.

When the house consumption reads 0 W for N consecutive *new* readings, a breaker has
probably tripped and the inverter no longer sees the consumption meter.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .models import Reading


@dataclass
class AlarmEvent:
    kind: str  # "zero_consumption" | "zero_consumption_reminder" | "recovered"
    message: str


class ZeroConsumptionAlarm:
    def __init__(self, threshold: int, reminder_minutes: int = 0, poll_minutes: int = 5):
        self.threshold = threshold
        self.reminder = timedelta(minutes=reminder_minutes) if reminder_minutes > 0 else None
        self.poll_minutes = poll_minutes
        self.count = 0
        self.fired = False
        self._last_notice: datetime | None = None

    def evaluate(self, r: Reading, now: datetime | None = None) -> AlarmEvent | None:
        """Call once per NEW reading (not for stale/duplicate samples)."""
        now = now or datetime.now(timezone.utc)
        if r.power_consuming is None:
            return None
        if r.power_consuming == 0:
            self.count += 1
            if not self.fired and self.count >= self.threshold:
                self.fired = True
                self._last_notice = now
                return AlarmEvent(
                    "zero_consumption",
                    f"⚠️ House consumption has been 0 W for {self.count} consecutive readings "
                    f"(~{self.count * self.poll_minutes} min).\n"
                    "A breaker/disconnector has probably tripped, so the inverter cannot read the "
                    "grid meter and cannot feed the house or the grid. "
                    f"Battery: {_soc(r)}, solar: {_w(r.power_generating)}.",
                )
            if self.fired and self.reminder and self._last_notice and now - self._last_notice >= self.reminder:
                self._last_notice = now
                return AlarmEvent(
                    "zero_consumption_reminder",
                    f"⚠️ Still no house consumption reading ({self.count} readings). "
                    f"Battery: {_soc(r)}.",
                )
            return None
        # consumption > 0
        was_fired = self.fired
        self.count = 0
        self.fired = False
        self._last_notice = None
        if was_fired:
            return AlarmEvent("recovered", f"✅ House consumption is back: {r.power_consuming:.0f} W.")
        return None


def _soc(r: Reading) -> str:
    return "n/a" if r.battery_soc is None else f"{r.battery_soc:.0f}%"


def _w(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.0f} W"
