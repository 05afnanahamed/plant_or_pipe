"""Automated tests T1-T10 for Member B core server and diagnostic logic."""
import os
import time
import pytest
from fastapi.testclient import TestClient

from server.diagnose import CFG, classify, estimate_range, ratio
from server.expected import biomass_expected, hydro_expected, solar_expected, wind_expected
from server.main import create_app


@pytest.fixture()
def client(tmp_path):
    db_file = str(tmp_path / "test_readings.db")
    app = create_app(db_path=db_file, enable_fault_injection=True)
    return TestClient(app)


# T3: Expected models
def test_t3_expected_models():
    assert wind_expected(2.0, 2500.0) == 0.0
    assert wind_expected(3.0, 2500.0) == 0.0
    w_mid = wind_expected(7.5, 2500.0)
    assert 500.0 < w_mid < 700.0
    assert wind_expected(12.0, 2500.0) == 2500.0
    assert wind_expected(20.0, 2500.0) == 2500.0
    assert wind_expected(26.0, 2500.0) == 0.0
    assert 795.0 < hydro_expected(0.96, 100.0, 0.85) < 805.0
    assert biomass_expected(0.5, 15000.0, 0.20) == 1500.0
    assert solar_expected(0.8, 25.0, 3000.0) == pytest.approx(2400.0)
    assert solar_expected(0.8, 45.0, 3000.0) < 2400.0


# T2: Diagnose decision table + boundaries
@pytest.mark.parametrize(
    "age_s,r_now,r_last,q,flatline,exp_trust,exp_status,exp_cause",
    [
        (2.0, 0.90, 0.90, "good", False, "LIVE", "HEALTHY", "none"),
        (5.0, 0.85, 0.85, "good", False, "LIVE", "HEALTHY", "none"),
        (3.0, 0.849, 0.85, "good", False, "LIVE", "UNDERPERFORMING", "plant"),
        (3.0, 0.60, 0.60, "good", False, "LIVE", "UNDERPERFORMING", "plant"),
        (3.0, 0.599, 0.60, "good", False, "LIVE", "PLANT_FAULT", "plant"),
        (3.0, 0.0, 0.90, "good", False, "LIVE", "PLANT_FAULT", "plant"),
        (3.0, None, 0.90, "good", False, "LIVE", "IDLE", "none"),
        (3.0, 0.95, 0.95, "suspect", False, "SUSPECT", "SUSPECT", "data"),
        (3.0, 0.95, 0.95, "good", True, "SUSPECT", "SUSPECT", "data"),
        (5.1, 0.95, 0.95, "good", False, "STALE", "LIKELY_COMMS", "comms"),
        (15.0, 0.95, 0.60, "good", False, "STALE", "LIKELY_COMMS", "comms"),
        (15.1, 0.95, 0.95, "good", False, "OFFLINE", "LIKELY_COMMS", "comms"),
        (8.0, 0.40, 0.40, "good", False, "STALE", "SUSPECT", "ambiguous"),
        (20.0, 0.40, 0.40, "good", False, "OFFLINE", "SUSPECT", "ambiguous"),
    ],
)
def test_t2_diagnose_table(age_s, r_now, r_last, q, flatline, exp_trust, exp_status, exp_cause):
    trust, status, cause, _ = classify(age_s, r_now, r_last, q_last=q, flatline=flatline, cfg=CFG)
    assert (trust, status, cause) == (exp_trust, exp_status, exp_cause)


def test_ratio_night_returns_none():
    assert ratio([0, 0, 0, 0, 0], [10, 10, 10, 10, 10], 3000.0) is None


def test_estimate_range():
    lo, hi = estimate_range(2000.0, 0.95)
    assert lo == pytest.approx(1500.0)
    assert hi == pytest.approx(2100.0)


# T1: Dedupe + T8: Reboot new boot_id
def test_t1_dedupe_and_t8_reboot(client):
    now = int(time.time() * 1000)
    batch = {
        "gateway_id": "gw-hydro-01",
        "boot_id": "boot0001",
        "readings": [
            {"asset_id": "HYDRO-01", "seq": 0, "ts": now - 1000, "value": 800.0, "unit": "kW", "tag": "SIMULATED", "q": "good"},
            {"asset_id": "HYDRO-01", "seq": 1, "ts": now, "value": 801.0, "unit": "kW", "tag": "SIMULATED", "q": "good"},
        ],
    }
    r1 = client.post("/ingest", json=batch)
    assert r1.status_code == 200
    assert r1.json() == {"accepted": 2, "duplicates": 0, "unknown_asset": 0}

    # Same batch posted twice -> duplicates = 2, DB unchanged
    r2 = client.post("/ingest", json=batch)
    assert r2.status_code == 200
    assert r2.json() == {"accepted": 0, "duplicates": 2, "unknown_asset": 0}

    # T8: Reboot with new boot_id and seq=0 -> no collision
    batch["boot_id"] = "boot0002"
    batch["readings"][0]["seq"] = 0
    batch["readings"] = [batch["readings"][0]]
    r3 = client.post("/ingest", json=batch)
    assert r3.status_code == 200
    assert r3.json() == {"accepted": 1, "duplicates": 0, "unknown_asset": 0}


# T4, T5, T6, T10: Unknown is not zero, real zero is allowed, contract check
def test_t4_t5_t6_t10_state_and_history(client):
    now = int(time.time() * 1000)
    # Feed HYDRO-01 with 0 kW (real trip while link alive) -> T6
    # Feed BIO-01 with 1500 kW (healthy) -> T4
    # Leave WIND-01 silent -> excluded from confirmed, included in unreported
    r = client.post("/ingest", json={
        "gateway_id": "gw-test",
        "boot_id": "b1",
        "readings": [
            {"asset_id": "HYDRO-01", "seq": 0, "ts": now - 1000, "value": 0.0, "unit": "kW", "tag": "SIMULATED", "q": "good"},
            {"asset_id": "BIO-01", "seq": 0, "ts": now - 1000, "value": 1500.0, "unit": "kW", "tag": "SIMULATED", "q": "good"},
        ],
    })
    assert r.status_code == 200

    st = client.get("/api/state").json()
    # T10: top-level contract keys
    for k in ("server_ms", "sim_time", "fleet", "assets", "bench", "alerts", "recommendations", "ingest"):
        assert k in st

    hydro = next(x for x in st["assets"] if x["asset_id"] == "HYDRO-01")
    assert hydro["trust"] == "LIVE"
    assert hydro["status"] == "PLANT_FAULT"  # T6: real zero allowed

    wind = next(x for x in st["assets"] if x["asset_id"] == "WIND-01")
    assert wind["trust"] in ("STALE", "OFFLINE")
    assert "WIND-01" in st["fleet"]["unreported"]["assets"]
    assert st["fleet"]["confirmed_kw"] == pytest.approx(1500.0)

    # T5: History of silent WIND-01 has None (null), never 0
    hist = client.get("/api/history?asset_id=WIND-01&seconds=10").json()
    assert len(hist["series"]) == 10
    assert all(pt["value"] is None for pt in hist["series"])


def test_inject_and_commands(client):
    res = client.post("/api/inject", json={"asset_id": "WIND-01", "fault": "trip"})
    assert res.status_code == 200
    cmds = client.get("/api/commands?gateway_id=gw-wind-01").json()
    assert len(cmds["commands"]) == 1
    assert cmds["commands"][0]["cmd"] == "trip"
    # Second poll is empty
    assert client.get("/api/commands?gateway_id=gw-wind-01").json()["commands"] == []


# T7: Backfill detection and dedupe
def test_t7_backfill_and_mock_state(client):
    now = int(time.time() * 1000)
    old_ts = now - 20_000  # 20s old -> backfilled=1
    batch = {
        "gateway_id": "gw-bio-01",
        "boot_id": "bf001",
        "readings": [
            {"asset_id": "BIO-01", "seq": i, "ts": old_ts + i * 1000, "value": 1500.0, "unit": "kW", "tag": "SIMULATED", "q": "good"}
            for i in range(5)
        ],
    }
    r1 = client.post("/ingest", json=batch)
    assert r1.status_code == 200
    assert r1.json() == {"accepted": 5, "duplicates": 0, "unknown_asset": 0}
    st = client.get("/api/state").json()
    assert st["ingest"]["backfilled"] == 5

    # Mock state query param
    mock_st = client.get("/api/state?mock=1").json()
    assert mock_st["fleet"]["unreported"]["count"] == 1

    # Outlook has 6 points labelled oracle weather
    assert len(st["outlook"]) == 6
    assert st["outlook"][0]["offset_h"] == 1
    assert "oracle weather" in st["outlook"][0]["label"]


def test_bench_alert_uses_mw_unit():
    from server.alerts import AlertTracker
    tracker = AlertTracker(confirm_n=1)
    tracker.update(
        {
            "asset_id": "BENCH-01",
            "name": "Edge Node (bench source)",
            "site": "Bench",
            "unit": "mW",
            "status": "PLANT_FAULT",
            "cause": "plant",
            "ratio": 0.45,
            "expected_kw": 900.0,
            "last": {"value_kw": 405.0},
        },
        1000,
    )
    alerts = tracker.get_alerts(1000)
    assert len(alerts) == 1
    assert "mW" in alerts[0]["text"]
    assert "kW" not in alerts[0]["text"]


# T9: Replay gap (missing inverters / >20min gap returns None, not 0)
def test_t9_replay_gap():
    from datetime import datetime
    import pandas as pd
    from gateway.replay_gateway import ReplaySolarAsset

    cfg = {"id": "SOL-01", "ref_kw": 3000, "type": "solar", "tag": "REPLAYED"}
    clk = {
        "t0_ms": 1767000000000,
        "sim_start": "2020-05-18T10:30:00",
        "dataset_start": "2020-05-15T00:00:00",
        "dataset_days": 34,
        "speed": 300,
    }
    obj = ReplaySolarAsset(cfg, "http://127.0.0.1:9999", clk, data_dir="data")
    obj.df = pd.DataFrame({
        "DATE_TIME": [pd.Timestamp("2020-05-18 10:00:00"), pd.Timestamp("2020-05-18 11:00:00")],
        "ac": [10000.0, 12000.0],
        "n_inv": [22, 22],
    })
    # 10:30 falls inside a 60-minute gap (> 1200 s) -> must return None, never 0
    assert obj._sample_value(datetime(2020, 5, 18, 10, 30, 0)) is None


def test_idle_ratio_is_none(tmp_path):
    from server.fleet import FleetEngine
    from server.db import ReadingsDB
    from server.main import load_registry
    reg = load_registry()
    db = ReadingsDB(db_path=str(tmp_path / "idle.db"))
    eng = FleetEngine(reg, db)
    now = int(time.time() * 1000)
    eng.on_accept("gw-sol", "SOL-01", 0, now, now, 0.0, "kW", "SIMULATED", "good", {}, False)
    eng.runtimes["SOL-01"].r_last = 1.0
    eng.runtimes["SOL-01"].actuals.clear()
    eng.runtimes["SOL-01"].expecteds.clear()
    eng.runtimes["SOL-01"].actuals.append(0.0)
    eng.runtimes["SOL-01"].expecteds.append(1.0)
    st = eng.build_state(now_ms=now, advance=False)
    sol = next(x for x in st["assets"] if x["asset_id"] == "SOL-01")
    assert sol["status"] == "IDLE"
    assert sol["ratio"] is None


def test_alert_sorted_by_severity_then_recency():
    from server.alerts import AlertTracker
    tr = AlertTracker(confirm_n=1)
    tr.update({"asset_id": "BIO-01", "name": "Bio", "site": "S5", "status": "PLANT_FAULT", "cause": "plant", "expected_kw": 1500.0, "last": {"value_kw": 0.0}}, 1000)
    tr.update({"asset_id": "WIND-01", "name": "Wind", "site": "S3", "status": "LIKELY_COMMS", "cause": "comms"}, 2000)
    alerts = tr.get_alerts(3000)
    assert len(alerts) == 2
    assert alerts[0]["severity"] == "critical"
    assert alerts[0]["asset_id"] == "BIO-01"


def test_future_timestamp_clamped(client):
    now = int(time.time() * 1000)
    future = now + 600_000
    r = client.post("/ingest", json={
        "gateway_id": "gw-hydro-01",
        "boot_id": "b1",
        "readings": [{"asset_id": "HYDRO-01", "seq": 0, "ts": future, "value": 800.0, "unit": "kW", "tag": "SIMULATED", "q": "good"}],
    })
    assert r.status_code == 200
    st = client.get("/api/state").json()
    hydro = next(x for x in st["assets"] if x["asset_id"] == "HYDRO-01")
    assert hydro["last"]["ts"] <= int(time.time() * 1000) + 6000


def test_security_gates(tmp_path, monkeypatch):
    app_closed = create_app(db_path=str(tmp_path / "sec.db"), enable_fault_injection=False)
    c = TestClient(app_closed)
    assert c.post("/api/inject", json={"asset_id": "WIND-01", "fault": "trip"}).status_code == 403

    monkeypatch.setenv("INGEST_TOKEN", "secret123")
    now = int(time.time() * 1000)
    batch = {"gateway_id": "gw", "boot_id": "b", "readings": [{"asset_id": "HYDRO-01", "seq": 0, "ts": now, "value": 800.0, "unit": "kW", "tag": "SIMULATED", "q": "good"}]}
    assert c.post("/ingest", json=batch).status_code == 401
    assert c.post("/ingest", json=batch, headers={"X-Ingest-Token": "secret123"}).status_code == 200


def test_stuck_sensor_on_constant_hydro(tmp_path):
    from server.fleet import FleetEngine
    from server.db import ReadingsDB
    from server.main import load_registry
    reg = load_registry()
    db = ReadingsDB(db_path=str(tmp_path / "stuck.db"))
    eng = FleetEngine(reg, db)
    now = int(time.time() * 1000)
    for i in range(10):
        eng.on_accept("gw-hydro", "HYDRO-01", i, now + i * 100, now + i * 100, 800.0, "kW", "SIMULATED", "good", {}, False)
    st = eng.build_state(now_ms=now + 1000, advance=False)
    hydro = next(x for x in st["assets"] if x["asset_id"] == "HYDRO-01")
    assert hydro["trust"] == "SUSPECT"
    assert hydro["status"] == "SUSPECT"


def test_trip_then_cut_cant_tell():
    from server.diagnose import classify
    # Heartbeat also dead while output was already low -> CANT_TELL
    trust, status, cause, _ = classify(8.0, None, 0.25, hb_age_s=8.0)
    assert trust == "STALE"
    assert status == "CANT_TELL"
    assert cause == "ambiguous"
    # Heartbeat alive while meter silent -> PLANT_FAULT
    trust2, status2, cause2, _ = classify(8.0, None, 0.95, hb_age_s=1.0)
    assert status2 == "PLANT_FAULT"
    assert cause2 == "plant"


def test_all_sites_silent_never_zero(client):
    st = client.get("/api/state").json()
    assert st["fleet"]["confirmed_kw"] is None
    assert st["fleet"]["renewable_share_pct"] is None


def test_growing_estimate_band():
    from server.diagnose import estimate_range
    lo5, hi5 = estimate_range(2000.0, 0.90, age_s=5.0)
    lo120, hi120 = estimate_range(2000.0, 0.90, age_s=120.0)
    assert (hi120 - lo120) > (hi5 - lo5)


def test_tripped_firm_asset_not_recommended_for_headroom():
    from server.alerts import build_recommendations
    assets = [{
        "asset_id": "HYDRO-01", "name": "Mini-Hydro", "site": "Site 4",
        "firmness": "firm", "trust": "LIVE", "status": "PLANT_FAULT",
        "expected_kw": 800.0, "last": {"value_kw": 0.0},
    }]
    fleet = {"gap_range_kw": [500.0, 700.0], "gap_confirmed_kw": 600.0}
    reg_assets = [{"id": "HYDRO-01", "ref_kw": 800.0}]
    recs = build_recommendations(assets, fleet, reg_assets)
    assert not any("raising Mini-Hydro" in r["text"] for r in recs)


def test_heartbeat_and_commands_token_auth(tmp_path, monkeypatch):
    app = create_app(db_path=str(tmp_path / "hb_auth.db"), enable_fault_injection=True)
    c = TestClient(app)
    monkeypatch.setenv("INGEST_TOKEN", "tok999")
    assert c.post("/api/heartbeat", json={"gateway_id": "gw", "asset_id": "WIND-01"}).status_code == 401
    assert c.get("/api/commands?gateway_id=gw").status_code == 401
    assert c.post("/api/heartbeat", json={"gateway_id": "gw", "asset_id": "WIND-01"}, headers={"X-Ingest-Token": "tok999"}).status_code == 200
    assert c.get("/api/commands?gateway_id=gw", headers={"X-Ingest-Token": "tok999"}).status_code == 200
