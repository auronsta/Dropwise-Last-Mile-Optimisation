"""FastAPI entrypoint for DropWise."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from backend.app.cache import cache
from backend.app.config import settings
from backend.app.copilot import ask_copilot
from backend.app.db import init_db
from backend.app.importer import generate_template_csv, parse_csv_orders, preview_csv
from backend.app.schemas import (
    AddressSuggestRequest,
    CopilotRequest,
    CsvImportRequest,
    CsvPreviewRequest,
    DisruptionRequest,
    GenerateRequest,
    OptimiseRequest,
    PlanRequest,
    RecalculateRequest,
    SimulateRequest,
)
from backend.app.state import state
from ml.predict import load_metrics
from sim.montecarlo import run_montecarlo
from sim.sensitivity import run_sensitivity


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    load_metrics()  # Warm/verify ML artifacts on startup
    yield


app = FastAPI(title="DropWise API", version="0.2.0", lifespan=lifespan)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "cache_backend": cache.backend_name,
        "has_run": state.run_id is not None,
    }


@app.post("/plan")
def plan(req: PlanRequest) -> dict[str, Any]:
    """One-shot full day plan returning complete routes, dropped_stop_ids and solve_ms."""
    state.generate(
        seed=req.seed,
        n_orders=req.n_orders,
        n_riders=req.n_riders,
        weather=req.weather,
    )
    state.predict()
    state.consolidate()
    return state.optimise(
        cost_params=req.cost_params,
        risk_threshold=req.risk_threshold,
        use_rider_preferences=req.use_rider_preferences,
        fairness_mode=req.fairness_mode,
        vrp_time_limit_ms=req.vrp_time_limit_ms,
    )


@app.post("/api/pipeline/generate")
def pipeline_generate(req: GenerateRequest) -> dict[str, Any]:
    return state.generate(
        seed=req.seed,
        n_orders=req.n_orders,
        n_riders=req.n_riders,
        weather=req.weather,
    )


@app.post("/api/pipeline/predict")
def pipeline_predict() -> dict[str, Any]:
    return state.predict()


@app.post("/api/pipeline/consolidate")
def pipeline_consolidate() -> dict[str, Any]:
    return state.consolidate()


@app.post("/api/pipeline/optimise")
def pipeline_optimise(req: OptimiseRequest) -> dict[str, Any]:
    return state.optimise(
        cost_params=req.cost_params,
        risk_threshold=req.risk_threshold,
        use_rider_preferences=req.use_rider_preferences,
        fairness_mode=req.fairness_mode,
        vrp_time_limit_ms=req.vrp_time_limit_ms,
    )


@app.post("/api/recalculate")
def recalculate(req: RecalculateRequest) -> dict[str, Any]:
    return state.recalculate(cost_params=req.cost_params, risk_threshold=req.risk_threshold)


@app.post("/api/disruption")
def disruption(req: DisruptionRequest) -> dict[str, Any]:
    return state.apply_disruption(
        kind=req.kind,
        count=req.count,
        surge_orders=req.surge_orders,
        blocked_pincode=req.blocked_pincode,
        rider_id=req.rider_id,
    )


@app.get("/api/orders/risk")
def orders_risk(search: str | None = None) -> dict[str, Any]:
    return state.get_orders_risk(search=search)


@app.get("/api/orders/template", response_class=PlainTextResponse)
def orders_template() -> PlainTextResponse:
    return PlainTextResponse(
        content=generate_template_csv(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="dropwise_orders_template.csv"'},
    )


@app.post("/api/orders/preview-csv")
def orders_preview_csv(req: CsvPreviewRequest) -> dict[str, Any]:
    return preview_csv(req.csv_text, mapping_override=req.mapping_override)


@app.post("/api/orders/import-csv")
def orders_import_csv(req: CsvImportRequest) -> dict[str, Any]:
    try:
        orders, meta = parse_csv_orders(req.csv_text, weather=req.weather, mapping_override=req.mapping_override)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return state.import_orders(
        orders=orders,
        weather=req.weather,
        filename=req.filename,
        meta=meta,
        n_riders=req.n_riders,
    )


@app.get("/api/ml/metrics")
def ml_metrics() -> dict[str, Any]:
    return load_metrics()


@app.post("/api/address/suggest")
def address_suggest(req: AddressSuggestRequest) -> dict[str, Any]:
    try:
        return state.suggest_address(req.order_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/simulate/montecarlo")
def simulate_mc(req: SimulateRequest) -> dict[str, Any]:
    state.ensure_generated()
    n_orders = len(state.day["orders"])
    n_riders = len(state.day["riders"])
    key = f"mc2:{req.start_seed}:{req.n_days}:{req.n_weeks}:{n_orders}:{n_riders}:{req.risk_threshold}:{json.dumps(req.cost_params.model_dump(), sort_keys=True)}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    result = run_montecarlo(
        n_days=req.n_days,
        start_seed=req.start_seed,
        n_orders=n_orders,
        n_riders=n_riders,
        params=req.cost_params,
        risk_threshold=req.risk_threshold,
        n_weeks=req.n_weeks,
    )
    cache.set(key, result, ttl_sec=1800)
    return result


@app.post("/api/simulate/sensitivity")
def simulate_sensitivity(req: SimulateRequest) -> dict[str, Any]:
    state.ensure_generated()
    seed = int(state.day["seed"] or 42)
    n_orders = len(state.day["orders"])
    n_riders = len(state.day["riders"])
    key = f"sens:{seed}:{n_orders}:{n_riders}:{req.risk_threshold}:{json.dumps(req.cost_params.model_dump(), sort_keys=True)}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    result = run_sensitivity(
        seed=seed,
        n_orders=n_orders,
        n_riders=n_riders,
        params=req.cost_params,
        risk_threshold=req.risk_threshold,
    )
    cache.set(key, result, ttl_sec=1800)
    return result


@app.post("/api/copilot/ask")
def copilot_ask(req: CopilotRequest) -> dict[str, Any]:
    return ask_copilot(req.question, state)


@app.get("/api/export/ondc")
def export_ondc() -> dict[str, Any]:
    """Return an ONDC/Beckn-aligned logistics fulfillment payload for the active plan."""
    state.ensure_optimised()
    hub = state.day["hub"]
    fulfillments = []
    for r in state.vrp_res["routes"][:12]:
        fulfillments.append({
            "id": f"FL-{r['rider_id']}",
            "type": "Delivery",
            "state": {"descriptor": {"code": "Order-packed"}},
            "agent": {"name": r["rider_name"], "id": r["rider_id"]},
            "vehicle": {"category": "TWO_WHEELER", "variant": r["vehicle_type"]},
            "start": {
                "location": {
                    "id": hub["id"],
                    "gps": f"{hub['lat']},{hub['lng']}",
                    "address": {"area_code": hub["pincode"], "name": hub["name"]},
                }
            },
            "tags": [
                {"code": "route_metrics", "list": [
                    {"code": "distance_km", "value": str(r["distance_km"])},
                    {"code": "stops", "value": str(r["stops_count"])},
                    {"code": "parcels", "value": str(r["parcels_count"])},
                ]}
            ],
            "stops": [
                {
                    "id": s["id"],
                    "gps": f"{s['lat']},{s['lng']}",
                    "digipin": s.get("digipin", ""),
                    "eta_min_from_0900": s["arrival_min"],
                    "parcel_count": s["parcel_count"],
                    "risk_score": s.get("p_fail_avg", 0.0),
                }
                for s in r["stops"][:5]
            ],
        })
    return {
        "context": {
            "domain": "nic2004:60232",
            "country": "IND",
            "city": "std:080",
            "action": "on_confirm",
            "core_version": "1.2.0",
            "bpp_id": "dropwise.dpi.local",
            "message_id": state.run_id,
        },
        "message": {
            "order": {
                "id": state.run_id,
                "provider": {"id": hub["id"], "descriptor": {"name": "DropWise Bengaluru Hub"}},
                "fulfillments_sample": fulfillments,
                "total_fulfillments": len(state.vrp_res["routes"]),
                "sustainability": state.last_summary.get("sustainability") if state.last_summary else {},
            }
        },
    }
