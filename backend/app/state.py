"""In-process active scenario orchestrator (persisted summaries in DB, sims in Redis)."""

from __future__ import annotations

import math
import time
import uuid
from collections import defaultdict
from typing import Any

import numpy as np

from backend.app.db import SessionLocal
from backend.app.models import RunRecord
from backend.app.opt.baseline import solve_baseline
from backend.app.opt.consolidate import consolidate_orders
from backend.app.opt.evaluate import measure_routes, merge_trips
from backend.app.opt.interventions import simulate_interventions
from backend.app.opt.vrp import solve_vrptw
from ml.address_intel import score_address, suggest_digipin_correction
from ml.predict import predict_orders
from sim.cost_model import (
    CostParams,
    compute_stage_cost,
    compute_term_waterfall,
    expected_failure_cost_per_order,
    expected_order_outcomes,
)
from sim.generator import HUB, PINCODES, generate_day
from sim.rider_history import learn_zone_penalties

OFF_WINDOW_FAIL_BUMP = 0.08


def _unpack_trips(routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Split merged per-rider routes back into individual wave trips."""
    trips: list[dict[str, Any]] = []
    for r in routes:
        by_trip: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for s in r["stops"]:
            by_trip[int(s.get("trip", 1))].append(s)
        trip_meta = {int(t["trip"]): t for t in r.get("trips", [])}
        for trip_num, stops in sorted(by_trip.items()):
            meta = trip_meta.get(trip_num, {})
            start_min = float(meta.get("start_min", (trip_num - 1) * 180.0))
            trips.append({
                "rider_id": r["rider_id"],
                "rider_name": r["rider_name"],
                "vehicle_type": r["vehicle_type"],
                "home_area": r.get("home_area", ""),
                "trip": trip_num,
                "start_min": start_min,
                "distance_km": float(meta.get("distance_km", r["distance_km"])),
                "duration_min": 0.0,
                "stops_count": len(stops),
                "parcels_count": sum(int(s.get("parcel_count", 1)) for s in stops),
                "capacity_parcels": int(r.get("capacity_parcels", 55)),
                "stops": stops,
            })
    return trips


def _planned_vs_measured(res: dict[str, Any]) -> dict[str, float]:
    plan = res.get("plan") or {}
    p_km = float(plan.get("total_km", res["total_km"]))
    m_km = float(res["total_km"])
    p_ot = float(plan.get("on_time_pct", res["on_time_pct"]))
    m_ot = float(res["on_time_pct"])
    p_hr = float(plan.get("total_rider_hours", res.get("busy_rider_hours", res["total_rider_hours"])))
    m_hr = float(res.get("busy_rider_hours", res["total_rider_hours"]))
    return {
        "planned_km": round(p_km, 2),
        "measured_km": round(m_km, 2),
        "delta_km": round(m_km - p_km, 2),
        "planned_on_time_pct": round(p_ot, 1),
        "measured_on_time_pct": round(m_ot, 1),
        "delta_on_time_pp": round(m_ot - p_ot, 1),
        "planned_hours": round(p_hr, 2),
        "measured_hours": round(m_hr, 2),
        "delta_hours": round(m_hr - p_hr, 2),
    }


class ScenarioState:
    def __init__(self) -> None:
        self.zone_penalties = learn_zone_penalties()
        self.reset()

    def reset(self) -> None:
        self.run_id: str | None = None
        self.data_source: str = "simulated"
        self.import_meta: dict[str, Any] | None = None
        self.day: dict[str, Any] | None = None
        self.predictions: list[dict[str, Any]] = []
        self.preds_by_id: dict[str, dict[str, Any]] = {}
        self.address_scores: dict[str, dict[str, Any]] = {}
        self.consolidation: dict[str, Any] | None = None
        self.baseline_res: dict[str, Any] | None = None
        self.consol_res: dict[str, Any] | None = None
        self.manual_waves_res: dict[str, Any] | None = None
        self.vrp_res: dict[str, Any] | None = None
        self.interventions: dict[str, Any] | None = None
        self.cost_params: CostParams = CostParams()
        self.risk_threshold: float = 0.0
        self.use_rider_preferences: bool = True
        self.fairness_mode: bool = False
        self.last_summary: dict[str, Any] | None = None
        self.fairness_comparison: dict[str, Any] | None = None
        self.active_disruption: dict[str, Any] | None = None

    def _data_label(self) -> str:
        if self.data_source == "imported" and self.import_meta:
            return f"imported CSV ({self.import_meta.get('filename', 'orders.csv')}, {self.import_meta.get('row_count', 0)} orders)"
        seed = self.day.get("seed") if self.day else 42
        return f"simulated data, seed {seed}"

    def ensure_generated(self) -> None:
        if self.day is None:
            self.generate(seed=42, n_orders=1000, n_riders=28, weather=None)

    def ensure_predicted(self) -> None:
        self.ensure_generated()
        if not self.preds_by_id:
            self.predict()

    def ensure_consolidated(self) -> None:
        self.ensure_predicted()
        if self.consolidation is None:
            self.consolidate()

    def ensure_optimised(self) -> None:
        self.ensure_consolidated()
        if self.vrp_res is None:
            self.optimise(self.cost_params, self.risk_threshold, self.use_rider_preferences, self.fairness_mode)

    def generate(
        self,
        seed: int = 42,
        n_orders: int = 1000,
        n_riders: int = 28,
        weather: str | None = None,
    ) -> dict[str, Any]:
        self.reset()
        self.data_source = "simulated"
        self.run_id = f"run-{seed}-{uuid.uuid4().hex[:6]}"
        self.day = generate_day(seed=seed, n_orders=n_orders, n_riders=n_riders, weather=weather)
        orders = self.day["orders"]
        cod_count = sum(1 for o in orders if o["payment_mode"] == "COD")
        landmark_count = sum(1 for o in orders if o["address_type"] == "landmark_only")
        return {
            "run_id": self.run_id,
            "data_source": self.data_source,
            "data_label": self._data_label(),
            "seed": seed,
            "day_name": self.day["day_name"],
            "weather": self.day["weather"],
            "hub": self.day["hub"],
            "counts": {
                "orders": len(orders),
                "riders": len(self.day["riders"]),
                "cod_pct": round((cod_count / max(len(orders), 1)) * 100.0, 1),
                "landmark_only_pct": round((landmark_count / max(len(orders), 1)) * 100.0, 1),
                "societies": len({o["building_id"] for o in orders if o["is_society"]}),
            },
            "orders_preview": orders,
            "riders": self.day["riders"],
            "zone_penalties": self.zone_penalties,
        }

    def import_orders(
        self,
        orders: list[dict[str, Any]],
        weather: str = "clear",
        filename: str = "orders.csv",
        meta: dict[str, Any] | None = None,
        n_riders: int | None = None,
    ) -> dict[str, Any]:
        """Load real imported CSV orders into the active scenario."""
        self.reset()
        self.data_source = "imported"
        self.import_meta = {"filename": filename, **(meta or {}), "row_count": len(orders)}
        self.run_id = f"imp-{uuid.uuid4().hex[:8]}"

        hub = {
            **HUB,
            "lat": round(float(np.mean([o["lat"] for o in orders])), 6),
            "lng": round(float(np.mean([o["lng"] for o in orders])), 6),
            "name": f"Hub ({filename})",
        }
        # Size fleet conservatively when caller omits n_riders (approx. 36 orders/rider across 3 waves)
        fleet_n = n_riders or max(4, min(40, math.ceil(len(orders) / 36)))
        riders: list[dict[str, Any]] = []
        for r in range(fleet_n):
            home_pin = PINCODES[r % len(PINCODES)]
            riders.append({
                "rider_id": f"RDR-{r+1:02d}",
                "name": f"Rider {r+1:02d}",
                "vehicle_type": "EV" if r % 2 == 0 else "petrol_2w",
                "capacity_parcels": 55,
                "shift_start_min": 0,
                "shift_end_min": 540,
                "home_pincode": home_pin["pincode"],
                "home_area": home_pin["area"],
                "max_km": 95.0,
            })

        self.day = {
            "seed": None,
            "weather": weather,
            "day_of_week": 2,
            "day_name": "Imported",
            "hub": hub,
            "orders": orders,
            "riders": riders,
        }
        cod_count = sum(1 for o in orders if o["payment_mode"] == "COD")
        return {
            "run_id": self.run_id,
            "data_source": self.data_source,
            "data_label": self._data_label(),
            "import_meta": self.import_meta,
            "seed": None,
            "day_name": "Imported",
            "weather": weather,
            "hub": hub,
            "counts": {
                "orders": len(orders),
                "riders": len(riders),
                "cod_pct": round((cod_count / max(len(orders), 1)) * 100.0, 1),
                "landmark_only_pct": 0.0,
                "societies": 0,
            },
            "orders_preview": orders,
            "riders": riders,
            "zone_penalties": self.zone_penalties,
        }

    def predict(self) -> dict[str, Any]:
        self.ensure_generated()
        orders = self.day["orders"]
        self.predictions = predict_orders(orders)
        self.preds_by_id = {p["order_id"]: p for p in self.predictions}
        self.address_scores = {o["order_id"]: score_address(o) for o in orders}

        high = sum(1 for p in self.predictions if p["risk_bucket"] == "high")
        med = sum(1 for p in self.predictions if p["risk_bucket"] == "medium")
        low = sum(1 for p in self.predictions if p["risk_bucket"] == "low")
        avg_p = sum(p["p_fail"] for p in self.predictions) / max(len(self.predictions), 1)

        pin_stats: dict[str, list[float]] = defaultdict(list)
        for o in orders:
            pin_stats[o["pincode"]].append(self.preds_by_id[o["order_id"]]["p_fail"])
        pincode_risk = sorted(
            [
                {
                    "pincode": pin,
                    "area": next((o["area"] for o in orders if o["pincode"] == pin), ""),
                    "order_count": len(vals),
                    "avg_p_fail": round(sum(vals) / len(vals), 4),
                    "expected_failures": round(sum(vals), 1),
                }
                for pin, vals in pin_stats.items()
            ],
            key=lambda x: x["expected_failures"],
            reverse=True,
        )

        return {
            "summary": {
                "orders_scored": len(self.predictions),
                "avg_p_fail": round(avg_p, 4),
                "high_risk_count": high,
                "medium_risk_count": med,
                "low_risk_count": low,
                "poor_address_count": sum(1 for s in self.address_scores.values() if s["needs_correction"]),
            },
            "pincode_risk": pincode_risk,
            "predictions": self.predictions,
            "address_scores": self.address_scores,
        }

    def consolidate(self) -> dict[str, Any]:
        self.ensure_predicted()
        self.consolidation = consolidate_orders(self.day["orders"], self.preds_by_id)
        return self.consolidation

    def _compute_expected_fail_costs(
        self,
        params: CostParams,
        risk_threshold: float,
    ) -> tuple[dict[str, dict[str, float]], dict[str, Any]]:
        """Compute expected reattempt cost, RTO cost & successful deliveries across all 4 plans."""
        orders = self.day["orders"]
        stops = self.consolidation["stops"]
        interv = simulate_interventions(orders, self.preds_by_id, params, risk_threshold=risk_threshold)
        stop_map = {s["stop_id"]: s["order_ids"] for s in stops}

        def _ot_from_routes(res: dict[str, Any], is_raw_orders: bool = False) -> dict[str, bool]:
            ot: dict[str, bool] = {}
            for r in res["routes"]:
                for st in r["stops"]:
                    if is_raw_orders:
                        ot[st["id"]] = bool(st["on_time"])
                    elif st.get("order_ids"):
                        for oid in st["order_ids"]:
                            ot[oid] = bool(st["on_time"])
                    else:
                        for oid in stop_map.get(st["id"], []):
                            ot[oid] = bool(st["on_time"])
            return ot

        def _sum_outcomes(ot_map: dict[str, bool], use_interv: bool) -> dict[str, float]:
            reatt_tot = 0.0
            rto_tot = 0.0
            deliv_tot = 0.0
            succ_tot = 0.0
            for o in orders:
                oid = o["order_id"]
                p = float(interv["decisions"][oid]["p_fail_after"] if use_interv else self.preds_by_id[oid]["p_fail"])
                if not ot_map.get(oid, True):
                    p = min(0.95, p + OFF_WINDOW_FAIL_BUMP)
                reatt, rto, p_deliv = expected_order_outcomes(p, params)
                reatt_tot += reatt
                rto_tot += rto
                deliv_tot += p_deliv
                succ_tot += (1.0 - p)
            return {
                "reattempt": reatt_tot,
                "rto": rto_tot,
                "delivered": deliv_tot,
                "fail_cost": reatt_tot + rto_tot,
                "first_attempt_pct": (succ_tot / max(len(orders), 1)) * 100.0,
            }

        base_ot = _ot_from_routes(self.baseline_res, is_raw_orders=True)
        cons_ot = _ot_from_routes(self.consol_res)
        mw_ot = _ot_from_routes(self.manual_waves_res)
        vrp_ot = _ot_from_routes(self.vrp_res)

        return (
            {
                "base": _sum_outcomes(base_ot, False),
                "cons": _sum_outcomes(cons_ot, False),
                "manual_waves": _sum_outcomes(mw_ot, False),
                "vrp": _sum_outcomes(vrp_ot, False),
                "opt": _sum_outcomes(vrp_ot, True),
            },
            interv,
        )

    def _build_cost_response(self, params: CostParams, risk_threshold: float) -> dict[str, Any]:
        n = len(self.day["orders"])
        fc, interv = self._compute_expected_fail_costs(params, risk_threshold)
        self.interventions = interv

        def _stage(res: dict[str, Any], out: dict[str, float], int_cost: float = 0.0) -> dict[str, float]:
            return compute_stage_cost(
                n,
                res["total_km"],
                res["total_rider_hours"],
                out["fail_cost"],
                int_cost,
                params,
                reattempt_cost_inr=out["reattempt"],
                rto_cost_inr=out["rto"],
                successful_deliveries=out["delivered"],
            )

        base_c = _stage(self.baseline_res, fc["base"])
        cons_c = _stage(self.consol_res, fc["cons"])
        mw_c = _stage(self.manual_waves_res, fc["manual_waves"])
        vrp_c = _stage(self.vrp_res, fc["vrp"])
        opt_c = _stage(self.vrp_res, fc["opt"], float(interv["summary"]["total_action_cost_inr"]))

        # Headline saving is measured against baseline (c) — strongest hand-planned waves baseline.
        saving_vs_c = round(mw_c["cost_per_delivery_inr"] - opt_c["cost_per_delivery_inr"], 2)
        saving_vs_c_pct = round((saving_vs_c / max(mw_c["cost_per_delivery_inr"], 1e-4)) * 100.0, 1)
        # Secondary saving against baseline (a) — "versus today".
        saving_vs_today = round(base_c["cost_per_delivery_inr"] - opt_c["cost_per_delivery_inr"], 2)
        saving_vs_today_pct = round((saving_vs_today / max(base_c["cost_per_delivery_inr"], 1e-4)) * 100.0, 1)

        waterfall = compute_term_waterfall(mw_c, opt_c, from_label="Manual Waves (c)", to_label="DropWise (d)")

        def _co2_and_fuel(routes: list[dict[str, Any]]) -> tuple[float, float, float, float]:
            co2 = 0.0
            fuel_l = 0.0
            ev_km = 0.0
            tot_km = 0.0
            for r in routes:
                km = float(r["distance_km"])
                tot_km += km
                if r.get("vehicle_type") == "EV":
                    co2 += km * 0.015
                    ev_km += km
                else:
                    co2 += km * 0.042
                    fuel_l += km / 50.0
            return co2, fuel_l, ev_km, tot_km

        b_co2, b_fuel, _, _ = _co2_and_fuel(self.baseline_res["routes"])
        o_co2, o_fuel, o_ev_km, o_tot_km = _co2_and_fuel(self.vrp_res["routes"])
        avoided_fails = max(0.0, (fc["opt"]["first_attempt_pct"] - fc["base"]["first_attempt_pct"]) / 100.0 * n)
        b_co2_adj = b_co2 + avoided_fails * 0.032
        co2_saved = max(0.0, b_co2_adj - o_co2)
        sustainability = {
            "baseline_co2_kg": round(b_co2_adj, 2),
            "optimised_co2_kg": round(o_co2, 2),
            "co2_saved_kg": round(co2_saved, 2),
            "co2_saved_pct": round((co2_saved / max(b_co2_adj, 1e-4)) * 100.0, 1),
            "fuel_saved_litres": round(max(0.0, b_fuel - o_fuel), 2),
            "ev_km_share_pct": round((o_ev_km / max(o_tot_km, 1e-4)) * 100.0, 1),
            "annual_co2_saved_tonnes": round((co2_saved * 365.0) / 1000.0, 2),
        }

        pin_buckets: dict[str, list[float]] = defaultdict(list)
        pin_areas: dict[str, str] = {}
        pin_cod: dict[str, int] = defaultdict(int)
        for o in self.day["orders"]:
            pin_buckets[o["pincode"]].append(self.preds_by_id[o["order_id"]]["p_fail"])
            pin_areas[o["pincode"]] = o["area"]
            if o["payment_mode"] == "COD":
                pin_cod[o["pincode"]] += 1
        pincode_risk = sorted(
            [
                {
                    "pincode": p,
                    "area": pin_areas[p],
                    "orders": len(vals),
                    "cod_pct": round((pin_cod[p] / len(vals)) * 100.0, 1),
                    "avg_p_fail": round(sum(vals) / len(vals), 4),
                    "expected_failures": round(sum(vals), 1),
                }
                for p, vals in pin_buckets.items()
            ],
            key=lambda x: x["expected_failures"],
            reverse=True,
        )

        def _plan_entry(key: str, label: str, res: dict[str, Any], cost: dict[str, float], fa_pct: float, stops_n: int) -> dict[str, Any]:
            cpd = cost["cost_per_delivery_inr"]
            return {
                "key": key,
                "label": label,
                "active_riders": res["active_riders"],
                "trips_used": res.get("trips_used", res["active_riders"]),
                "stops": stops_n,
                "total_km": res["total_km"],
                "on_time_pct": res["on_time_pct"],
                "first_attempt_success_pct": round(fa_pct, 1),
                "rider_hours": res["total_rider_hours"],
                "cost_per_delivery_inr": cpd,
                "saving_vs_c_inr": round(mw_c["cost_per_delivery_inr"] - cpd, 2),
                "saving_vs_today_inr": round(base_c["cost_per_delivery_inr"] - cpd, 2),
                "planned_vs_measured": _planned_vs_measured(res),
                "terms": {
                    "rider_shift_cpd_inr": cost["rider_shift_cpd_inr"],
                    "fuel_cpd_inr": cost["fuel_cpd_inr"],
                    "reattempt_cpd_inr": cost["reattempt_cpd_inr"],
                    "rto_cpd_inr": cost["rto_cpd_inr"],
                    "intervention_cpd_inr": cost["intervention_cpd_inr"],
                },
            }

        stops_after = self.consolidation["summary"]["stops_after"]
        plans_comparison = [
            _plan_entry("today", "(a) Today (1 load/rider)", self.baseline_res, base_c, fc["base"]["first_attempt_pct"], n),
            _plan_entry("consol_only", "(b) Consolidation only", self.consol_res, cons_c, fc["cons"]["first_attempt_pct"], stops_after),
            _plan_entry("manual_waves", "(c) Manual 3 waves", self.manual_waves_res, mw_c, fc["manual_waves"]["first_attempt_pct"], stops_after),
            _plan_entry("optimised", "(d) DropWise optimiser", self.vrp_res, opt_c, fc["opt"]["first_attempt_pct"], stops_after),
        ]

        summary = {
            "data_source": self.data_source,
            "data_label": self._data_label(),
            "seed": self.day.get("seed"),
            "weather": self.day.get("weather"),
            "day_name": self.day.get("day_name"),
            "import_meta": self.import_meta,
            # Headline saving is vs baseline (c) (manual 3 waves)
            "saving_per_delivery_inr": saving_vs_c,
            "saving_pct": saving_vs_c_pct,
            "total_daily_saving_inr": round(saving_vs_c * opt_c["successful_deliveries"], 0),
            # Secondary saving labelled "versus today" (vs baseline a)
            "saving_vs_today_inr": saving_vs_today,
            "saving_vs_today_pct": saving_vs_today_pct,
            "total_daily_saving_vs_today_inr": round(saving_vs_today * opt_c["successful_deliveries"], 0),
            "sustainability": sustainability,
            "pincode_risk": pincode_risk,
            "plans_comparison": plans_comparison,
            "baseline": {
                **base_c,
                "total_km": self.baseline_res["total_km"],
                "km_per_delivery": round(self.baseline_res["total_km"] / max(base_c["successful_deliveries"], 1.0), 3),
                "rider_hours": self.baseline_res["total_rider_hours"],
                "stops": n,
                "stops_per_delivery": 1.0,
                "on_time_pct": self.baseline_res["on_time_pct"],
                "first_attempt_success_pct": round(fc["base"]["first_attempt_pct"], 1),
                "active_riders": self.baseline_res["active_riders"],
                "trips_used": self.baseline_res.get("trips_used", self.baseline_res["active_riders"]),
                "planned_vs_measured": _planned_vs_measured(self.baseline_res),
            },
            "consol_only": {
                **cons_c,
                "total_km": self.consol_res["total_km"],
                "rider_hours": self.consol_res["total_rider_hours"],
                "stops": stops_after,
                "on_time_pct": self.consol_res["on_time_pct"],
                "first_attempt_success_pct": round(fc["cons"]["first_attempt_pct"], 1),
                "active_riders": self.consol_res["active_riders"],
                "trips_used": self.consol_res.get("trips_used", self.consol_res["active_riders"]),
                "planned_vs_measured": _planned_vs_measured(self.consol_res),
            },
            "manual_waves": {
                **mw_c,
                "total_km": self.manual_waves_res["total_km"],
                "rider_hours": self.manual_waves_res["total_rider_hours"],
                "stops": stops_after,
                "on_time_pct": self.manual_waves_res["on_time_pct"],
                "first_attempt_success_pct": round(fc["manual_waves"]["first_attempt_pct"], 1),
                "active_riders": self.manual_waves_res["active_riders"],
                "trips_used": self.manual_waves_res.get("trips_used", self.manual_waves_res["active_riders"]),
                "planned_vs_measured": _planned_vs_measured(self.manual_waves_res),
            },
            "vrp_only": {
                **vrp_c,
                "total_km": self.vrp_res["total_km"],
                "rider_hours": self.vrp_res["total_rider_hours"],
                "stops": stops_after,
                "on_time_pct": self.vrp_res["on_time_pct"],
                "first_attempt_success_pct": round(fc["vrp"]["first_attempt_pct"], 1),
                "active_riders": self.vrp_res["active_riders"],
                "planned_vs_measured": _planned_vs_measured(self.vrp_res),
            },
            "optimised": {
                **opt_c,
                "total_km": self.vrp_res["total_km"],
                "km_per_delivery": round(self.vrp_res["total_km"] / max(opt_c["successful_deliveries"], 1.0), 3),
                "rider_hours": self.vrp_res["total_rider_hours"],
                "stops": stops_after,
                "stops_per_delivery": round(stops_after / max(n, 1), 3),
                "on_time_pct": self.vrp_res["on_time_pct"],
                "first_attempt_success_pct": round(fc["opt"]["first_attempt_pct"], 1),
                "active_riders": self.vrp_res["active_riders"],
                "trips_used": self.vrp_res.get("trips_used", self.vrp_res["active_riders"]),
                "solve_ms": self.vrp_res["solve_ms"],
                "dropped_stops": len(self.vrp_res["dropped_stop_ids"]),
                "dropped_stop_ids": self.vrp_res["dropped_stop_ids"],
                "planned_vs_measured": _planned_vs_measured(self.vrp_res),
            },
            "waterfall": waterfall,
            "fairness": self.vrp_res["fairness"],
            "fairness_comparison": self.fairness_comparison,
            "interventions": interv["summary"],
            "interventions_table": interv["actions_summary"],
            "consolidation": self.consolidation["summary"],
        }
        self.last_summary = summary
        return summary

    def _persist_run(self) -> None:
        if not self.run_id or not self.day or not self.last_summary:
            return
        try:
            with SessionLocal() as db:
                rec = db.get(RunRecord, self.run_id)
                if rec is None:
                    rec = RunRecord(
                        id=self.run_id,
                        seed=int(self.day["seed"] or 0),
                        n_orders=len(self.day["orders"]),
                        n_riders=len(self.day["riders"]),
                        weather=self.day["weather"],
                    )
                    db.add(rec)
                rec.baseline_cpd = self.last_summary["manual_waves"]["cost_per_delivery_inr"]
                rec.optimised_cpd = self.last_summary["optimised"]["cost_per_delivery_inr"]
                rec.saving_inr = self.last_summary["saving_per_delivery_inr"]
                rec.saving_pct = self.last_summary["saving_pct"]
                rec.summary_json = {
                    "waterfall": self.last_summary["waterfall"],
                    "on_time_pct": self.last_summary["optimised"]["on_time_pct"],
                    "first_attempt_success_pct": self.last_summary["optimised"]["first_attempt_success_pct"],
                    "data_source": self.data_source,
                }
                db.commit()
        except Exception:
            pass

    def optimise(
        self,
        cost_params: CostParams,
        risk_threshold: float = 0.0,
        use_rider_preferences: bool = True,
        fairness_mode: bool = False,
        vrp_time_limit_ms: int = 1400,
    ) -> dict[str, Any]:
        self.ensure_consolidated()
        self.cost_params = cost_params
        self.risk_threshold = risk_threshold
        self.use_rider_preferences = use_rider_preferences
        self.fairness_mode = fairness_mode
        self.active_disruption = None

        hub = self.day["hub"]
        orders = self.day["orders"]
        riders = self.day["riders"]
        stops = self.consolidation["stops"]
        wx = self.day["weather"]

        # (a) Today's dispatch: unconsolidated, 1 load per rider
        self.baseline_res = solve_baseline(hub, orders, riders, weather=wx, max_trips=1, shift_hours=cost_params.shift_hours)
        # (b) Consolidation only: consolidated stops, 1 load per rider
        self.consol_res = solve_baseline(
            hub, stops, riders, weather=wx, service_min_key="service_min", parcel_count_key="parcel_count", max_trips=1, shift_hours=cost_params.shift_hours
        )
        # (c) Strong baseline: hand-planned 3 waves (riders sorted by capacity, stops by pincode)
        self.manual_waves_res = solve_baseline(
            hub, stops, riders, weather=wx, service_min_key="service_min", parcel_count_key="parcel_count", max_trips=3, shift_hours=cost_params.shift_hours
        )
        # (d) DropWise optimiser: OR-Tools VRPTW 3 waves
        self.vrp_res = solve_vrptw(
            hub,
            stops,
            riders,
            cost_params,
            weather=wx,
            zone_penalties=self.zone_penalties,
            use_rider_preferences=use_rider_preferences,
            fairness_mode=fairness_mode,
            total_time_limit_ms=vrp_time_limit_ms,
        )

        # Quick counterpart fairness comparison so UI shows exact Rs cost of fairness
        alt_res = solve_vrptw(
            hub,
            stops,
            riders,
            cost_params,
            weather=wx,
            zone_penalties=self.zone_penalties,
            use_rider_preferences=use_rider_preferences,
            fairness_mode=not fairness_mode,
            total_time_limit_ms=600,
        )
        cur_route_cost = self.vrp_res["total_km"] * cost_params.fuel_per_km_inr + self.vrp_res["total_rider_hours"] * cost_params.rider_hourly_inr
        alt_route_cost = alt_res["total_km"] * cost_params.fuel_per_km_inr + alt_res["total_rider_hours"] * cost_params.rider_hourly_inr
        fair_res, unfair_res = (self.vrp_res, alt_res) if fairness_mode else (alt_res, self.vrp_res)
        fair_rc, unfair_rc = (cur_route_cost, alt_route_cost) if fairness_mode else (alt_route_cost, cur_route_cost)
        self.fairness_comparison = {
            "unfair": {**unfair_res["fairness"], "routing_cost_per_delivery_inr": round(unfair_rc / max(len(orders), 1), 2)},
            "fair": {**fair_res["fairness"], "routing_cost_per_delivery_inr": round(fair_rc / max(len(orders), 1), 2)},
            "cost_of_fairness_per_delivery_inr": round((fair_rc - unfair_rc) / max(len(orders), 1), 2),
        }

        summary = self._build_cost_response(cost_params, risk_threshold)
        self._persist_run()
        return {
            "run_id": self.run_id,
            "data_source": self.data_source,
            "data_label": self._data_label(),
            "seed": self.day.get("seed"),
            "weather": wx,
            "solve_ms": self.vrp_res["solve_ms"],
            "dropped_stop_ids": self.vrp_res["dropped_stop_ids"],
            "cost_params": cost_params.model_dump(),
            "risk_threshold": risk_threshold,
            "use_rider_preferences": use_rider_preferences,
            "fairness_mode": fairness_mode,
            "summary": summary,
            "hub": hub,
            "routes": self.vrp_res["routes"],
            "baseline_routes": self.baseline_res["routes"],
            "manual_waves_routes": self.manual_waves_res["routes"],
            "stops": stops,
            "clusters": self.consolidation["clusters"],
            "zone_penalties": self.zone_penalties,
            "intervention_decisions": self.interventions["decisions"],
        }

    def recalculate(self, cost_params: CostParams, risk_threshold: float) -> dict[str, Any]:
        self.ensure_optimised()
        self.cost_params = cost_params
        self.risk_threshold = risk_threshold
        summary = self._build_cost_response(cost_params, risk_threshold)
        return {
            "summary": summary,
            "cost_params": cost_params.model_dump(),
            "risk_threshold": risk_threshold,
            "intervention_decisions": self.interventions["decisions"],
        }

    def _plan_total_cost(self, routes: list[dict[str, Any]], orders: list[dict[str, Any]], total_km: float) -> float:
        """Total daily cost (rider shifts + fuel + expected reattempts + RTO) for a route set."""
        ot_map: dict[str, bool] = {}
        for r in routes:
            for st in r["stops"]:
                for oid in st.get("order_ids", []):
                    ot_map[oid] = bool(st["on_time"])
        fail_cost = 0.0
        for o in orders:
            oid = o["order_id"]
            dec = self.interventions["decisions"].get(oid) if self.interventions else None
            p = float(dec["p_fail_after"]) if dec else float(self.preds_by_id.get(oid, {}).get("p_fail", 0.15))
            if not ot_map.get(oid, True):
                p = min(0.95, p + OFF_WINDOW_FAIL_BUMP)
            fail_cost += expected_failure_cost_per_order(p, self.cost_params)
        rider_cost = len(routes) * self.cost_params.shift_hours * self.cost_params.rider_hourly_inr
        fuel_cost = total_km * self.cost_params.fuel_per_km_inr
        return rider_cost + fuel_cost + fail_cost

    def apply_disruption(
        self,
        kind: str,
        count: int = 1,
        surge_orders: int = 120,
        blocked_pincode: str | None = "560047",
        rider_id: str | None = None,
    ) -> dict[str, Any]:
        """Re-plan affected trips only and report cost of disruption, orders moved & on-time delta."""
        self.ensure_optimised()
        t0 = time.perf_counter()

        before_routes = self.vrp_res["routes"]
        before_km = self.vrp_res["total_km"]
        before_hours = self.vrp_res["total_rider_hours"]
        before_on_time = self.vrp_res["on_time_pct"]

        riders = [dict(r) for r in self.day["riders"]]
        orders = [dict(o) for o in self.day["orders"]]
        stops_by_id = {s["stop_id"]: dict(s) for s in self.consolidation["stops"]}
        existing_trips = _unpack_trips(before_routes)

        # Map order_id -> original rider_id before disruption
        before_order_rider: dict[str, str] = {}
        for r in before_routes:
            for st in r["stops"]:
                for oid in st.get("order_ids", []):
                    before_order_rider[oid] = r["rider_id"]

        removed_riders: list[str] = []
        eff_blocked: str | None = None
        affected_trips: list[dict[str, Any]] = []
        frozen_trips: list[dict[str, Any]] = []
        new_stops: list[dict[str, Any]] = []
        label = ""

        if kind in ("rider_absent", "breakdown"):
            if rider_id:
                removed_riders = [rider_id]
            elif kind == "breakdown":
                removed_riders = [before_routes[0]["rider_id"]] if before_routes else []
            else:
                to_drop = min(count, max(len(riders) - 5, 1))
                active_ids = [r["rider_id"] for r in before_routes]
                removed_riders = active_ids[-to_drop:] if len(active_ids) >= to_drop else [r["rider_id"] for r in riders[-to_drop:]]
            rem_set = set(removed_riders)
            riders = [r for r in riders if r["rider_id"] not in rem_set]
            for t in existing_trips:
                if t["rider_id"] in rem_set:
                    affected_trips.append(t)
                else:
                    frozen_trips.append(t)
            if kind == "breakdown":
                label = f"Vehicle breakdown: {removed_riders[0]} unavailable"
            else:
                label = f"{len(removed_riders)} rider{'s' if len(removed_riders) > 1 else ''} unavailable ({', '.join(removed_riders)})"
        elif kind in ("road_blockage", "flood"):
            eff_blocked = blocked_pincode or "560047"
            for t in existing_trips:
                if any(str(st.get("pincode", "")) == eff_blocked for st in t["stops"]):
                    affected_trips.append(t)
                else:
                    frozen_trips.append(t)
            label = f"Area flooded / blocked: pincode {eff_blocked}"
        elif kind == "order_surge":
            extra_day = generate_day(
                seed=(self.day["seed"] or 42) + 900,
                n_orders=surge_orders,
                n_riders=1,
                weather=self.day["weather"],
                id_prefix="SRG",
            )
            orders.extend(extra_day["orders"])
            extra_preds = predict_orders(extra_day["orders"])
            for p in extra_preds:
                self.preds_by_id[p["order_id"]] = p
            surge_cons = consolidate_orders(extra_day["orders"], self.preds_by_id)
            for idx, s in enumerate(surge_cons["stops"]):
                s = {**s, "stop_id": f"SRG-{idx+1:04d}"}
                stops_by_id[s["stop_id"]] = s
                new_stops.append(s)
            frozen_trips = list(existing_trips)
            label = f"Order surge: +{surge_orders} express orders injected"

        # Collect only the stops belonging to affected trips (+ any new surge stops)
        affected_stops: list[dict[str, Any]] = list(new_stops)
        seen_sids = {s["stop_id"] for s in affected_stops}
        for t in affected_trips:
            for st in t["stops"]:
                sid = st["id"]
                if sid not in seen_sids and sid in stops_by_id:
                    seen_sids.add(sid)
                    affected_stops.append(stops_by_id[sid])

        # Re-plan affected stops only; keep unaffected trips completely frozen.
        replanned_trips: list[dict[str, Any]] = []
        if affected_stops and riders:
            replan_res = solve_vrptw(
                self.day["hub"],
                affected_stops,
                riders,
                self.cost_params,
                weather=self.day["weather"],
                zone_penalties=self.zone_penalties,
                use_rider_preferences=self.use_rider_preferences,
                fairness_mode=self.fairness_mode,
                blocked_pincode=eff_blocked,
                total_time_limit_ms=900,
            )
            replanned_trips = _unpack_trips(replan_res["routes"])

        combined_trips = frozen_trips + replanned_trips
        measured_after = measure_routes(
            combined_trips,
            self.day["hub"],
            weather=self.day["weather"],
            blocked_pincode=eff_blocked,
        )
        all_riders_for_merge = list(self.day["riders"])
        after_routes = merge_trips(measured_after["routes"], all_riders_for_merge, self.cost_params.shift_hours)

        after_order_rider: dict[str, str] = {}
        for r in after_routes:
            for st in r["stops"]:
                for oid in st.get("order_ids", []):
                    after_order_rider[oid] = r["rider_id"]

        orders_moved = sum(
            1 for oid, new_rid in after_order_rider.items()
            if before_order_rider.get(oid) != new_rid
        )

        before_cost = self._plan_total_cost(before_routes, self.day["orders"], before_km)
        after_cost = self._plan_total_cost(after_routes, orders, measured_after["total_km"])
        disruption_cost_inr = round(after_cost - before_cost, 2)

        before_seq = {r["rider_id"]: [s["id"] for s in r["stops"]] for r in before_routes}
        after_seq = {r["rider_id"]: [s["id"] for s in r["stops"]] for r in after_routes}
        changed_riders = sorted(
            rid for rid in (set(before_seq) | set(after_seq))
            if before_seq.get(rid) != after_seq.get(rid)
        )

        solve_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        after_hours = round(len(after_routes) * self.cost_params.shift_hours, 2)

        self.active_disruption = {
            "kind": kind,
            "label": label,
            "solve_ms": solve_ms,
            "removed_riders": removed_riders,
            "blocked_pincode": eff_blocked,
            "affected_trips_count": len(affected_trips) + (len(new_stops) if new_stops else 0),
            "unaffected_trips_count": len(frozen_trips),
            "orders_moved": orders_moved,
            "disruption_cost_inr": disruption_cost_inr,
            "changed_riders_count": len(changed_riders),
            "changed_riders": changed_riders,
            "before": {
                "total_km": before_km,
                "total_hours": before_hours,
                "on_time_pct": before_on_time,
                "active_riders": len(before_routes),
                "total_cost_inr": round(before_cost, 2),
            },
            "after": {
                "total_km": measured_after["total_km"],
                "total_hours": after_hours,
                "on_time_pct": measured_after["on_time_pct"],
                "active_riders": len(after_routes),
                "total_cost_inr": round(after_cost, 2),
            },
            "delta_km": round(measured_after["total_km"] - before_km, 2),
            "delta_hours": round(after_hours - before_hours, 2),
            "delta_on_time_pp": round(measured_after["on_time_pct"] - before_on_time, 1),
        }

        return {
            "disruption": self.active_disruption,
            "before_routes": before_routes,
            "after_routes": after_routes,
            "stops": list(stops_by_id.values()),
            "orders_count": len(orders),
        }

    def get_orders_risk(self, search: str | None = None) -> dict[str, Any]:
        """Return every order with failure probability, top-3 SHAP reasons & recommended action."""
        self.ensure_optimised()
        q = (search or "").strip().lower()
        rows: list[dict[str, Any]] = []
        for o in self.day["orders"]:
            oid = o["order_id"]
            if q and q not in oid.lower() and q not in o["pincode"].lower() and q not in o["area"].lower():
                continue
            pred = self.preds_by_id[oid]
            dec = self.interventions["decisions"].get(oid, {})
            rows.append({
                "order_id": oid,
                "pincode": o["pincode"],
                "area": o["area"],
                "payment_mode": o["payment_mode"],
                "order_value_inr": o["order_value_inr"],
                "time_window_slot": o["time_window_slot"],
                "p_fail": pred["p_fail"],
                "risk_bucket": pred["risk_bucket"],
                "top_reasons": [r["label"] for r in pred["top_reasons"][:3]],
                "action": dec.get("action", "none"),
                "action_label": dec.get("label", "No action"),
                "action_cost_inr": dec.get("action_cost_inr", 0.0),
                "expected_saving_inr": dec.get("expected_saving_inr", 0.0),
                "net_benefit_inr": dec.get("net_benefit_inr", 0.0),
            })
        rows.sort(key=lambda r: r["p_fail"], reverse=True)
        return {
            "total_orders": len(self.day["orders"]),
            "filtered_count": len(rows),
            "total_expected_benefit_inr": self.interventions["summary"]["total_net_benefit_inr"],
            "total_action_cost_inr": self.interventions["summary"]["total_action_cost_inr"],
            "total_gross_saving_inr": self.interventions["summary"]["total_expected_saving_inr"],
            "intervened_orders": self.interventions["summary"]["intervened_orders"],
            "orders": rows,
        }

    def suggest_address(self, order_id: str) -> dict[str, Any]:
        self.ensure_predicted()
        order = next((o for o in self.day["orders"] if o["order_id"] == order_id), None)
        if order is None:
            raise KeyError(f"Order {order_id} not found")
        return suggest_digipin_correction(order)


state = ScenarioState()
