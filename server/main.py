"""FastAPI core server for Plant or Pipe?"""
import asyncio
from contextlib import asynccontextmanager
import json
import os
import time
from typing import Any, Dict, List, Optional

import yaml
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from server.db import ReadingsDB
from server.fleet import FleetEngine
from server.weather_feed import WeatherFeed

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY_PATH = os.path.join(BASE_DIR, "server", "registry.yaml")
MOCK_STATE_PATH = os.path.join(BASE_DIR, "server", "mock_state.json")
DASHBOARD_DIR = os.path.join(BASE_DIR, "dashboard")
DB_PATH = os.path.join(BASE_DIR, "data", "readings.db")


class ReadingIn(BaseModel):
    asset_id: str
    seq: int
    ts: int
    value: float
    unit: str = "kW"
    tag: str
    q: str = "good"
    extra: Dict[str, Any] = {}


class IngestBatch(BaseModel):
    gateway_id: str
    boot_id: str
    readings: List[ReadingIn]


class InjectBody(BaseModel):
    asset_id: str
    fault: str


class HeartbeatBody(BaseModel):
    gateway_id: str
    asset_id: str
    ts: int = 0


def load_registry(path: str = REGISTRY_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def create_app(
    db_path: str = DB_PATH,
    registry_path: str = REGISTRY_PATH,
    enable_fault_injection: Optional[bool] = None,
) -> FastAPI:
    registry = load_registry(registry_path)
    known_assets = {a["id"] for a in registry["assets"]}
    db = ReadingsDB(db_path=db_path)
    weather = WeatherFeed(data_dir=os.path.join(BASE_DIR, "data"))
    engine = FleetEngine(registry=registry, db=db, weather_feed=weather)
    fault_inj_enabled = (
        enable_fault_injection
        if enable_fault_injection is not None
        else os.environ.get("ENABLE_FAULT_INJECTION", "0") == "1"
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.loop_active = True
        task = asyncio.create_task(_state_loop())
        app.state.state_task = task
        try:
            yield
        finally:
            app.state.loop_active = False
            task.cancel()

    app = FastAPI(title="Plant or Pipe?", version="1.0.0", lifespan=lifespan)
    app.state.engine = engine
    app.state.db = db
    app.state.registry = registry
    app.state.known_assets = known_assets
    app.state.loop_active = False
    app.state.cached_state = engine.build_state()

    async def _state_loop():
        ticks = 0
        while True:
            app.state.cached_state = engine.build_state(advance=True)
            ticks += 1
            if ticks % 60 == 0:
                db.prune_old()
            await asyncio.sleep(1.0)

    @app.post("/ingest")
    def ingest(batch: IngestBatch, x_ingest_token: Optional[str] = Header(default=None)):
        expected_token = os.environ.get("INGEST_TOKEN")
        if expected_token and x_ingest_token != expected_token:
            raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")
        return db.store_batch(
            batch.gateway_id,
            batch.boot_id,
            batch.readings,
            known_assets,
            on_accept=engine.on_accept,
        )

    @app.get("/api/clock")
    def get_clock():
        return engine.clock_cfg

    @app.get("/api/assets")
    def get_assets():
        return {"assets": registry["assets"]}

    @app.get("/api/state")
    def get_state(mock: int = Query(0)):
        if (mock == 1 or os.environ.get("MOCK") == "1") and os.path.exists(MOCK_STATE_PATH):
            with open(MOCK_STATE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        if app.state.loop_active:
            return app.state.cached_state
        return engine.build_state(advance=False)

    @app.get("/api/history")
    def get_history(asset_id: str = Query(...), seconds: int = Query(600, ge=1, le=3600)):
        if asset_id not in known_assets:
            raise HTTPException(status_code=404, detail=f"Unknown asset_id: {asset_id}")
        return {"asset_id": asset_id, "series": db.query_history(asset_id, seconds=seconds)}

    @app.post("/api/inject")
    def inject_fault(body: InjectBody):
        if not fault_inj_enabled:
            raise HTTPException(status_code=403, detail="Fault injection disabled (set ENABLE_FAULT_INJECTION=1)")
        valid_faults = {"trip", "derate", "stuck", "meter_dead", "comms_cut", "comms_restore", "clear"}
        if body.asset_id not in known_assets:
            raise HTTPException(status_code=404, detail=f"Unknown asset_id: {body.asset_id}")
        if body.fault not in valid_faults:
            raise HTTPException(status_code=422, detail=f"Invalid fault: {body.fault}")
        return engine.queue_command(body.asset_id, body.fault)

    @app.get("/api/commands")
    def get_commands(gateway_id: str = Query(...), x_ingest_token: Optional[str] = Header(default=None)):
        expected_token = os.environ.get("INGEST_TOKEN")
        if expected_token and x_ingest_token != expected_token:
            raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")
        return {"commands": engine.pop_commands(gateway_id)}

    @app.post("/api/heartbeat")
    def post_heartbeat(body: HeartbeatBody, x_ingest_token: Optional[str] = Header(default=None)):
        expected_token = os.environ.get("INGEST_TOKEN")
        if expected_token and x_ingest_token != expected_token:
            raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")
        if body.asset_id not in known_assets:
            raise HTTPException(status_code=404, detail=f"Unknown asset_id: {body.asset_id}")
        engine.record_heartbeat(body.gateway_id, body.asset_id)
        return {"ok": True}

    @app.get("/api/metrics")
    def get_metrics():
        return engine.get_metrics()

    if os.path.isdir(DASHBOARD_DIR):
        @app.get("/")
        def serve_index():
            return FileResponse(os.path.join(DASHBOARD_DIR, "index.html"))

        app.mount("/", StaticFiles(directory=DASHBOARD_DIR, html=True), name="dashboard")

    return app


app = create_app()
