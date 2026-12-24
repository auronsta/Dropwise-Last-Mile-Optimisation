"""One focused test per upgrade item (Items 1 through 10)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.importer import generate_template_csv, parse_csv_orders, preview_csv
from backend.app.main import app
from backend.app.opt.baseline import solve_baseline
from backend.app.opt.consolidate import consolidate_orders
from backend.app.opt.interventions import ACTION_SPECS, simulate_interventions
from backend.app.opt.vrp import solve_vrptw
from ml.predict import predict_orders
from sim.cost_model import CostParams, compute_stage_cost, compute_term_waterfall
from sim.generator import generate_day
from sim.montecarlo import run_montecarlo


def test_item_01_four_baselines_and_manual_wave_sorting():
    day = generate_day(seed=42, n_orders=240, n_riders=10, weather="rain")
    cons = consolidate_orders(day["orders"])
    # Riders sorted by capacity descending should handle highest demand in manual waves (c)
    mw = solve_baseline(
        day["hub"],
        cons["stops"],
        day["riders"],
        weather="rain",
        service_min_key="service_min",
        parcel_count_key="parcel_count",
        max_trips=3,
    )
    assert mw["active_riders"] > 0
    assert all("trip" in st for r in mw["routes"] for st in r["stops"])

    with TestClient(app) as client:
        r = client.post("/plan", json={"seed": 42, "n_orders": 240, "n_riders": 10, "weather": "rain"})
        assert r.status_code == 200
        s = r.json()["summary"]
        assert len(s["plans_comparison"]) == 4
        keys = [p["key"] for p in s["plans_comparison"]]
        assert keys == ["today", "consol_only", "manual_waves", "optimised"]
        # Headline saving is strictly (c) - (d); saving_vs_today is (a) - (d)
        assert round(s["saving_per_delivery_inr"], 2) == round(
            s["manual_waves"]["cost_per_delivery_inr"] - s["optimised"]["cost_per_delivery_inr"], 2
        )
        assert round(s["saving_vs_today_inr"], 2) == round(
            s["baseline"]["cost_per_delivery_inr"] - s["optimised"]["cost_per_delivery_inr"], 2
        )


def test_item_02_cost_per_delivery_and_signed_waterfall():
    params = CostParams()
    c_from = compute_stage_cost(
        100, 100.0, 27.0, 0.0, 0.0, params,
        reattempt_cost_inr=650.0, rto_cost_inr=435.0, successful_deliveries=97.0,
    )
    c_to = compute_stage_cost(
        100, 120.0, 18.0, 0.0, 100.0, params,
        reattempt_cost_inr=520.0, rto_cost_inr=290.0, successful_deliveries=98.0,
    )
    expected_cpd = (27.0 * 165.0 + 100.0 * 3.8 + 650.0 + 435.0) / 97.0
    assert abs(c_from["cost_per_delivery_inr"] - round(expected_cpd, 2)) <= 0.01

    wf = compute_term_waterfall(c_from, c_to)
    fuel_step = next(x for x in wf if x["step"] == "Fuel")
    # Fuel increased (120km/98 vs 100km/97) -> MUST be positive with kind == 'increase', never abs()
    assert fuel_step["value"] > 0
    assert fuel_step["kind"] == "increase"
    # Sum of term deltas matches (to - from) within rounding tolerance
    deltas = sum(float(x["value"]) for x in wf if x["kind"] in ("saving", "increase"))
    assert abs((c_from["cost_per_delivery_inr"] + deltas) - c_to["cost_per_delivery_inr"]) <= 0.05


def test_item_03_three_actions_strictly_net_positive():
    assert set(ACTION_SPECS.keys()) == {"confirm_call", "move_wave", "hold_store"}
    day = generate_day(seed=42, n_orders=120, n_riders=6, weather="rain")
    preds = predict_orders(day["orders"])
    p_by_id = {p["order_id"]: p for p in preds}
    for p in preds:
        assert len(p["top_reasons"]) == 3

    res = simulate_interventions(day["orders"], p_by_id, CostParams(), risk_threshold=0.0)
    for oid, dec in res["decisions"].items():
        if dec["action"] != "none":
            assert dec["action"] in ACTION_SPECS
            assert dec["expected_saving_inr"] > dec["action_cost_inr"]
            assert dec["net_benefit_inr"] > 0
    assert res["summary"]["total_net_benefit_inr"] >= 0


def test_item_04_weekly_paired_montecarlo():
    res = run_montecarlo(n_days=7, start_seed=500, n_orders=120, n_riders=6, n_weeks=200, vrp_time_limit_ms=400)
    wp = res["weekly_paired"]
    assert wp["n_weeks"] == 200
    assert wp["p5_saving_per_delivery_inr"] <= wp["mean_saving_per_delivery_inr"] <= wp["p95_saving_per_delivery_inr"]
    assert 0.0 <= wp["dropwise_cheaper_pct"] <= 100.0
    assert sum(b["count"] for b in wp["histogram"]) == 200


def test_item_05_affected_trips_only_disruption():
    with TestClient(app) as client:
        client.post("/plan", json={"seed": 42, "n_orders": 240, "n_riders": 10, "weather": "clear"})
        r_rider = client.post("/api/disruption", json={"kind": "rider_absent", "count": 1})
        assert r_rider.status_code == 200
        d = r_rider.json()["disruption"]
        assert "disruption_cost_inr" in d
        assert "orders_moved" in d and d["orders_moved"] >= 0
        assert "delta_on_time_pp" in d
        assert d["solve_ms"] >= 0
        assert d["unaffected_trips_count"] > 0

        r_flood = client.post("/api/disruption", json={"kind": "flood", "blocked_pincode": "560047"})
        assert r_flood.status_code == 200
        assert r_flood.json()["disruption"]["blocked_pincode"] == "560047"


def test_item_06_csv_import_aliases_and_unmapped_columns():
    tpl = generate_template_csv()
    assert "order_id,lat,lng,pincode,slot_start,slot_end,cod_amount,weight_gm,phone_verified" in tpl

    csv_variants = (
        "awb,latitude,long,pin_code,slot_from,slot_to,cod,weight_g,otp_verified,extra_note,warehouse_zone\n"
        "A1,12.9355,77.6248,560034,09:00,12:00,0,500,true,leave at gate,Z1\n"
        "A2,12.9125,77.6442,560102,12:00,15:00,999,1200,false,call first,Z2\n"
    )
    prev = preview_csv(csv_variants)
    assert prev["missing_required"] == []
    assert set(prev["unmapped_columns"]) == {"extra_note", "warehouse_zone"}

    orders, meta = parse_csv_orders(csv_variants, weather="clear")
    assert len(orders) == 2
    assert orders[0]["pincode"] == "560034"
    assert orders[1]["payment_mode"] == "COD"
    assert meta["unmapped_columns"] == ["extra_note", "warehouse_zone"]


def test_item_07_planned_vs_measured_and_data_labels():
    with TestClient(app) as client:
        r = client.post("/plan", json={"seed": 43, "n_orders": 200, "n_riders": 10, "weather": "clear"})
        assert r.status_code == 200
        s = r.json()["summary"]
        assert s["seed"] == 43
        assert s["weather"] == "clear"
        assert "simulated data, seed 43" in s["data_label"]
        for row in s["plans_comparison"]:
            pvm = row["planned_vs_measured"]
            assert "planned_km" in pvm and "measured_km" in pvm and "delta_km" in pvm
            assert "planned_on_time_pct" in pvm and "measured_on_time_pct" in pvm


def test_item_08_copilot_api_only_and_no_data():
    with TestClient(app) as client:
        client.post("/plan", json={"seed": 42, "n_orders": 200, "n_riders": 10, "weather": "clear"})
        for q in (
            "What is the cost per delivery today?",
            "Which three areas have the most failed deliveries?",
            "What happens if two riders call in sick?",
        ):
            r = client.post("/api/copilot/ask", json={"question": q})
            assert r.status_code == 200
            body = r.json()
            assert body["provider"] == "backend_api"
            assert len(body["queries_run"]) >= 1

        unknown = client.post("/api/copilot/ask", json={"question": "What is the weather in Mumbai tomorrow?"})
        assert unknown.status_code == 200
        assert unknown.json()["intent"] == "no_data"
        assert "no data" in unknown.json()["answer"].lower()


def test_item_09_sector_fallback_never_drops_orders():
    day = generate_day(seed=42, n_orders=450, n_riders=16, weather="clear")
    cons = consolidate_orders(day["orders"])
    stops = cons["stops"]

    # Force every sector solver call to raise an exception; fallback must still serve every stop.
    with patch("backend.app.opt.vrp._solve_wave_sector", side_effect=RuntimeError("simulated solver crash")):
        res = solve_vrptw(day["hub"], stops, day["riders"], CostParams(), weather="clear", total_time_limit_ms=600)
    assert res["dropped_stop_ids"] == []
    served = {st["id"] for r in res["routes"] for st in r["stops"]}
    assert served == {s["stop_id"] for s in stops}


def test_item_10_docs_and_benchmark_cli():
    root = Path(__file__).resolve().parent.parent.parent
    assert (root / "docs" / "benchmark.md").exists()
    assert (root / "docs" / "demo-script.md").exists()
    assert (root / "docs" / "assumptions.md").exists()
    assert (root / "README.md").exists()
