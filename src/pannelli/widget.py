"""Render the energy-flow 'widget' as a PNG."""
from __future__ import annotations

import io
import math
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

from .models import Reading

W, H = 900, 1230
BG, CARD, TEXT, MUTED = (18, 22, 30), (30, 36, 48), (236, 240, 245), (140, 150, 165)
C_SOLAR, C_IMPORT, C_EXPORT = (255, 193, 7), (239, 83, 80), (102, 187, 106)
C_HOUSE, C_CHARGE, C_DISCH, C_IDLE = (66, 165, 245), (102, 187, 106), (255, 152, 0), (70, 78, 92)
FONTS = Path(__file__).parent / "fonts"


@lru_cache(maxsize=None)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


def fmt_power(w: float | None) -> str:
    if w is None:
        return "–"
    return f"{w / 1000:.2f} kW" if abs(w) >= 1000 else f"{w:.0f} W"


def fmt_kwh(v: float | None) -> str:
    return "–" if v is None else f"{v:.1f} kWh"


def _arrow(d: ImageDraw.ImageDraw, a, b, power: float, color, max_power: float = 6000.0):
    """Draw an arrow from a to b; thickness scales with power. power<=0 → grey dashed line."""
    if power <= 0:
        _dashed(d, a, b)
        return
    width = int(4 + 14 * min(power / max_power, 1.0))
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    head = 18 + width
    end = (b[0] - math.cos(ang) * head * 0.8, b[1] - math.sin(ang) * head * 0.8)
    d.line([a, end], fill=color, width=width)
    left = (b[0] - head * math.cos(ang - 0.45), b[1] - head * math.sin(ang - 0.45))
    right = (b[0] - head * math.cos(ang + 0.45), b[1] - head * math.sin(ang + 0.45))
    d.polygon([b, left, right], fill=color)


def _dashed(d, a, b, dash=12, gap=10):
    dist = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / dist, (b[1] - a[1]) / dist
    t = 0.0
    while t < dist:
        e = min(t + dash, dist)
        d.line([(a[0] + ux * t, a[1] + uy * t), (a[0] + ux * e, a[1] + uy * e)], fill=C_IDLE, width=4)
        t += dash + gap


def _node(d, cx, cy, title, value, sub, color, r=88):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=CARD, outline=color, width=5)
    d.text((cx, cy - 34), title, font=font(22), fill=MUTED, anchor="mm")
    d.text((cx, cy + 4), value, font=font(34, True), fill=TEXT, anchor="mm")
    if sub:
        d.text((cx, cy + 40), sub, font=font(21, True), fill=color, anchor="mm")


def render(r: Reading | None, tz: str = "Europe/Rome", stale_minutes: int | None = None) -> bytes:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((W // 2, 50), "Solar system", font=font(34, True), fill=TEXT, anchor="mm")

    if r is None:
        d.text((W // 2, H // 2), "No data yet", font=font(40), fill=MUTED, anchor="mm")
        return _png(img)

    gen = r.power_generating or 0
    imp, exp = r.power_importing or 0, r.power_exporting or 0
    cons = r.power_consuming or 0
    chg, dis = r.power_charging or 0, r.power_discharging or 0

    hub = (W // 2, 480)
    solar, grid, house, batt = (W // 2, 190), (150, 480), (W - 150, 480), (W // 2, 790)
    gap = 100  # keep arrows clear of the circles

    def toward(a, b, g=gap):
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        return (a[0] + math.cos(ang) * g, a[1] + math.sin(ang) * g)

    # arrows (direction encodes energy flow)
    _arrow(d, toward(solar, hub), toward(hub, solar, 60), gen, C_SOLAR)
    if imp > 0 or exp == 0:
        _arrow(d, toward(grid, hub), toward(hub, grid, 60), imp, C_IMPORT)
    else:
        _arrow(d, toward(hub, grid, 60), toward(grid, hub), exp, C_EXPORT)
    _arrow(d, toward(hub, house, 60), toward(house, hub), cons, C_HOUSE)
    if dis > 0:
        _arrow(d, toward(batt, hub), toward(hub, batt, 60), dis, C_DISCH)
    else:
        _arrow(d, toward(hub, batt, 60), toward(batt, hub), chg, C_CHARGE)

    # hub (inverter)
    d.rounded_rectangle([hub[0] - 55, hub[1] - 55, hub[0] + 55, hub[1] + 55], 16, fill=CARD, outline=MUTED, width=3)
    d.text(hub, "INV", font=font(30, True), fill=TEXT, anchor="mm")

    _node(d, *solar, "SOLAR", fmt_power(r.power_generating), "producing" if gen > 0 else "idle", C_SOLAR)
    if imp > 0 or exp == 0:
        _node(d, *grid, "GRID", fmt_power(imp), "importing" if imp > 0 else "idle", C_IMPORT)
    else:
        _node(d, *grid, "GRID", fmt_power(exp), "exporting", C_EXPORT)
    _node(d, *house, "HOUSE", fmt_power(r.power_consuming), "consuming" if cons > 0 else "no reading", C_HOUSE)
    if dis > 0:
        bsub, bval, bcol = "discharging", dis, C_DISCH
    elif chg > 0:
        bsub, bval, bcol = "charging", chg, C_CHARGE
    else:
        bsub, bval, bcol = "idle", 0, C_IDLE
    _node(d, *batt, "BATTERY", fmt_power(bval), bsub, bcol)

    # battery SoC bar
    soc = r.battery_soc
    bx0, bx1, by = 250, 650, 925
    d.rounded_rectangle([bx0, by, bx1, by + 36], 10, fill=CARD, outline=MUTED, width=2)
    if soc is not None:
        fill_w = int((bx1 - bx0 - 8) * max(0, min(soc, 100)) / 100)
        col = C_CHARGE if soc >= 30 else (C_DISCH if soc >= 15 else C_IMPORT)
        if fill_w > 0:
            d.rounded_rectangle([bx0 + 4, by + 4, bx0 + 4 + fill_w, by + 32], 7, fill=col)
    d.text((W // 2, by + 18), "–" if soc is None else f"{soc:.0f}%", font=font(22, True), fill=TEXT, anchor="mm")

    # daily totals
    tiles = [
        ("Consumed today", fmt_kwh(r.energy_consuming), C_HOUSE),
        ("Produced today", fmt_kwh(r.energy_generating), C_SOLAR),
        ("Imported today", fmt_kwh(r.energy_importing), C_IMPORT),
        ("Exported today", fmt_kwh(r.energy_exporting), C_EXPORT),
    ]
    tw, th, x0, y0 = 400, 78, 40, 990
    for i, (label, val, col) in enumerate(tiles):
        x, y = x0 + (i % 2) * (tw + 20), y0 + (i // 2) * (th + 14)
        d.rounded_rectangle([x, y, x + tw, y + th], 14, fill=CARD)
        d.rectangle([x, y + 12, x + 6, y + th - 12], fill=col)
        d.text((x + 24, y + 22), label, font=font(20), fill=MUTED, anchor="lm")
        d.text((x + 24, y + 54), val, font=font(30, True), fill=TEXT, anchor="lm")

    # footer: when
    z = ZoneInfo(tz)
    dt = r.last_update_dt
    when = dt.astimezone(z).strftime("%d/%m %H:%M") if dt else "unknown"
    note = f"Last inverter update: {when}"
    d.text((W // 2, H - 22), note, font=font(20), fill=MUTED, anchor="mm")
    if stale_minutes is not None and stale_minutes > 20:
        d.text((W // 2, 85), f"⚠ data is {stale_minutes} min old", font=font(22, True), fill=C_DISCH, anchor="mm")
    return _png(img)


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def stale_minutes(r: Reading | None) -> int | None:
    if r is None or r.last_update_dt is None:
        return None
    return int((datetime.now(r.last_update_dt.tzinfo) - r.last_update_dt).total_seconds() // 60)
