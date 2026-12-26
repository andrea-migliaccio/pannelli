from datetime import datetime, timedelta, timezone

import pytest

from pannelli import widget
from pannelli.alarms import ZeroConsumptionAlarm
from pannelli.config import MIN_POLL_SECONDS, load_config
from pannelli.db import Database
from pannelli.models import Reading, reading_from_api

# Sample taken from the ZCS API spec v1.6 (realtimeData, hybrid inverter)
SAMPLE = {
    "powerConsuming": 800, "thingFind": "2021-04-29T12:23:20Z", "energyAutoconsuming": 0.57,
    "batteryCycletime": 161, "energyImportingTotal": 2053, "energyCharging": 0,
    "powerExporting": 0, "powerGenerating": 570, "energyImporting": 4.7, "powerImporting": 230,
    "energyGenerating": 0.57, "energyDischarging": 0.12, "energyConsuming": 5.39,
    "energyExporting": 0, "batterySoC": 17, "powerCharging": 0, "powerDischarging": 0,
    "lastUpdate": "2022-01-10T09:44:11Z",
}


def mk(consuming, last="2026-01-01T10:00:00Z"):
    return Reading(thing_key="X", last_update=last, power_consuming=consuming, battery_soc=50)


def test_parsing():
    r = reading_from_api("X", SAMPLE)
    assert r.power_consuming == 800 and r.battery_soc == 17 and r.energy_importing == 4.7
    assert r.last_update == "2022-01-10T09:44:11Z"


def test_db_dedup_and_latest():
    db = Database(":memory:")
    r = reading_from_api("X", SAMPLE)
    assert db.insert_reading(r) is True
    assert db.insert_reading(r) is False  # stale: same lastUpdate
    assert db.latest("X").power_consuming == 800


def test_alarm_fires_once_and_recovers():
    a = ZeroConsumptionAlarm(3)
    assert a.evaluate(mk(0)) is None
    assert a.evaluate(mk(0)) is None
    ev = a.evaluate(mk(0))
    assert ev and ev.kind == "zero_consumption"
    assert a.evaluate(mk(0)) is None  # no repeat
    ev = a.evaluate(mk(300))
    assert ev and ev.kind == "recovered"
    assert a.evaluate(mk(300)) is None


def test_alarm_resets_if_not_consecutive():
    a = ZeroConsumptionAlarm(3)
    a.evaluate(mk(0)); a.evaluate(mk(0)); a.evaluate(mk(100))
    assert a.evaluate(mk(0)) is None and a.count == 1


def test_alarm_reminder():
    a = ZeroConsumptionAlarm(1, reminder_minutes=30)
    t = datetime.now(timezone.utc)
    assert a.evaluate(mk(0), t).kind == "zero_consumption"
    assert a.evaluate(mk(0), t + timedelta(minutes=10)) is None
    assert a.evaluate(mk(0), t + timedelta(minutes=31)).kind == "zero_consumption_reminder"


def test_config_min_poll_and_required(tmp_path):
    env = dict(CLIENT_CODE="c", THING_KEY="k", TELEGRAM_TOKEN="t", ALLOWED_CHAT_IDS="1, 2", POLL_INTERVAL="60")
    cfg = load_config(str(tmp_path / "none.yaml"), env)
    assert cfg.poll_interval == MIN_POLL_SECONDS and cfg.allowed_chat_ids == [1, 2]
    with pytest.raises(SystemExit):
        load_config(str(tmp_path / "none.yaml"), {})


@pytest.mark.parametrize("imp,exp,chg,dis,cons", [
    (0, 0, 0, 0, 0), (500, 0, 300, 0, 800), (0, 900, 200, 0, 300), (0, 0, 0, 1500, 1500),
])
def test_widget_renders(imp, exp, chg, dis, cons):
    r = Reading("X", "2026-01-01T10:00:00Z", power_generating=1200, power_importing=imp, power_exporting=exp,
                power_charging=chg, power_discharging=dis, power_consuming=cons, battery_soc=64,
                energy_consuming=7.2, energy_generating=9.1, energy_importing=1.2, energy_exporting=3.3)
    assert widget.render(r)[:8] == b"\x89PNG\r\n\x1a\n"


def test_widget_no_data():
    assert widget.render(None)[:4] == b"\x89PNG"


def test_zcs_headers():
    from pannelli.zcs import ZcsClient
    c = ZcsClient("http://x", "MYCODE", "K")
    assert c._headers["Authorization"] == "Zcs eHWAeEq0aYO0"
    assert c._headers["client"] == "MYCODE"
