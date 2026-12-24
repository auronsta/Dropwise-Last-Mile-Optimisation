"""Paired-seed Monte Carlo simulator comparing all 4 plans & 200+ paired 7-day weeks.

Pairing is exact: every order draws its two outcome uniforms (attempt 1, attempt 2) once
per simulated week-day, and baseline (c) and DropWise (d) read the same draws. The only
difference is the plan (routes, on-time adherence, interventions), so savings are not
polluted by random noise.

Cost per delivery = (rider shifts + fuel + reattempts + return-to-sender [+ actions])
                    / successful deliveries.
Headline saving is always against baseline (c) (hand-planned 3 waves).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from backend.app.opt.baseline import solve_baseline
from backend.app.opt.consolidate import consolidate_orders
from backend.app.opt.interventions import simulate_interventions
from backend.app.opt.vrp import solve_vrptw
from ml.predict import predict_orders
from sim.cost_model import CostParams, expected_order_outcomes
from sim.generator import generate_day
from sim.rider_history import learn_zone_penalties

OFF_WINDOW_FAIL_BUMP = 0.08
DEFAULT_VRP_TIME_LIMIT_MS = 1400


def _ci95(values: list[float]) -> dict[str, float]:
    arr = np.array(values, dtype=float)
    mean = float(arr.mean())
    if len(arr) <= 1:
        return {"mean": round(mean, 2), "ci95": 0.0, "low": round(mean, 2), "high": round(mean, 2)}
    se = float(arr.std(ddof=1) / math.sqrt(len(arr)))
    half = 1.96 * se
    return {
        "mean": round(mean, 2),
        "ci95": round(half, 2),
        "low": round(mean - half, 2),
        "high": round(mean + half, 2),
    }


def _outcome_draws(orders: list[dict[str, Any]], seed: int) -> dict[str, tuple[float, float]]:
    """One (attempt-1, attempt-2) uniform pair per order, shared across every plan."""
    rng = np.random.default_rng(seed * 10 + 1)
    return {o["order_id"]: (float(rng.random()), float(rng.random())) for o in orders}


def _adjusted_p(o: dict[str, Any], on_time_map: dict[str, bool], p: float) -> float:
    if not on_time_map.get(o["order_id"], True):
        return min(0.95, p + OFF_WINDOW_FAIL_BUMP)
    return p


def _realise_day_outcomes(
    orders: list[dict[str, Any]],
    on_time_map: dict[str, bool],
    p_fail_override: dict[str, float] | None,
    params: CostParams,
    draws: dict[str, tuple[float, float]],
) -> tuple[float, float, float, float]:
    """Return (reattempt_cost, rto_cost, successful_deliveries, first_attempt_success_pct)."""
    reatt_cost = 0.0
    rto_cost = 0.0
    delivered = 0
    first_success = 0
    for o in orders:
        oid = o["order_id"]
        p = float(p_fail_override[oid]) if p_fail_override is not None else float(o["p_fail_true"])
        p = _adjusted_p(o, on_time_map, p)
        u1, u2 = draws[oid]
        if u1 < p:
            reatt_cost += params.reattempt_cost_inr
            p2 = min(max(p * 1.15, 0.20), 0.92) * params.second_attempt_fail_factor
            if u2 < p2:
                rto_cost += params.rto_cost_inr
            else:
                delivered += 1
        else:
            first_success += 1
            delivered += 1
    pct = (first_success / max(len(orders), 1)) * 100.0
    return reatt_cost, rto_cost, float(max(delivered, 1)), pct


def _expected_day_outcomes(
    orders: list[dict[str, Any]],
    on_time_map: dict[str, bool],
    p_fail_by_id: dict[str, float],
    params: CostParams,
) -> tuple[float, float, float, float]:
    """Return (reattempt_cost, rto_cost, expected_successful_deliveries, first_attempt_success_pct)."""
    reatt_cost = 0.0
    rto_cost = 0.0
    delivered = 0.0
    succ = 0.0
    for o in orders:
        p = _adjusted_p(o, on_time_map, float(p_fail_by_id[o["order_id"]]))
        re, rto, p_del = expected_order_outcomes(p, params)
        reatt_cost += re
        rto_cost += rto
        delivered += p_del
        succ += 1.0 - p
    return reatt_cost, rto_cost, max(delivered, 1.0), (succ / max(len(orders), 1)) * 100.0


def run_single_day_comparison(
    seed: int,
    n_orders: int = 1000,
    n_riders: int = 28,
    params: CostParams | None = None,
    risk_threshold: float = 0.0,
    weather: str | None = None,
    cod_share_override: float | None = None,
    fail_rate_multiplier: float = 1.0,
    vrp_time_limit_ms: int = DEFAULT_VRP_TIME_LIMIT_MS,
    realise_mc: bool = True,
    use_rider_preferences: bool = True,
    zone_penalties: dict[str, dict[str, Any]] | None = None,
    include_vectors: bool = False,
) -> dict[str, Any]:
    """Run all 4 plans on one day seed with identical inputs and ground-truth replay."""
    cost_params = params or CostParams()
    zones = learn_zone_penalties() if zone_penalties is None else zone_penalties
    day = generate_day(
        seed=seed,
        n_orders=n_orders,
        n_riders=n_riders,
        weather=weather,
        cod_share_override=cod_share_override,
        fail_rate_multiplier=fail_rate_multiplier,
    )
    orders = day["orders"]
    riders = day["riders"]
    hub = day["hub"]
    wx = day["weather"]

    preds = predict_orders(orders)
    preds_by_id = {p["order_id"]: p for p in preds}
    cons = consolidate_orders(orders, preds_by_id)
    stops = cons["stops"]

    # (a) Today's dispatch: unconsolidated, 1 load per rider
    base_res = solve_baseline(hub, orders, riders, weather=wx, max_trips=1, shift_hours=cost_params.shift_hours)
    # (b) Consolidation only: consolidated stops, 1 load per rider
    consol_res = solve_baseline(
        hub, stops, riders, weather=wx, service_min_key="service_min", parcel_count_key="parcel_count", max_trips=1, shift_hours=cost_params.shift_hours
    )
    # (c) Strong baseline: hand-planned 3 waves (riders sorted by capacity, stops sorted by pincode)
    mw_res = solve_baseline(
        hub, stops, riders, weather=wx, service_min_key="service_min", parcel_count_key="parcel_count", max_trips=3, shift_hours=cost_params.shift_hours
    )
    # (d) DropWise optimiser: OR-Tools VRPTW 3 waves + interventions
    vrp_res = solve_vrptw(
        hub,
        stops,
        riders,
        cost_params,
        weather=wx,
        zone_penalties=zones,
        use_rider_preferences=use_rider_preferences,
        total_time_limit_ms=vrp_time_limit_ms,
    )
    interv = simulate_interventions(orders, preds_by_id, cost_params, risk_threshold=risk_threshold)

    stop_orders = {s["stop_id"]: s["order_ids"] for s in stops}

    def _ot_map(res: dict[str, Any], raw: bool = False) -> dict[str, bool]:
        ot: dict[str, bool] = {}
        for r in res["routes"]:
            for st in r["stops"]:
                if raw:
                    ot[st["id"]] = bool(st["on_time"])
                elif st.get("order_ids"):
                    for oid in st["order_ids"]:
                        ot[oid] = bool(st["on_time"])
                else:
                    for oid in stop_orders.get(st["id"], []):
                        ot[oid] = bool(st["on_time"])
        return ot

    base_ot = _ot_map(base_res, raw=True)
    cons_ot = _ot_map(consol_res)
    mw_ot = _ot_map(mw_res)
    vrp_ot = _ot_map(vrp_res)

    p_true: dict[str, float] = {o["order_id"]: float(o["p_fail_true"]) for o in orders}
    opt_p_true: dict[str, float] = {}
    for o in orders:
        dec = interv["decisions"][o["order_id"]]
        pred_p = max(float(dec["p_fail_before"]), 1e-4)
        ratio = float(dec["p_fail_after"]) / pred_p
        opt_p_true[o["order_id"]] = float(np.clip(float(o["p_fail_true"]) * ratio, 0.02, 0.96))

    if realise_mc:
        draws = _outcome_draws(orders, seed)
        base_out = _realise_day_outcomes(orders, base_ot, None, cost_params, draws)
        cons_out = _realise_day_outcomes(orders, cons_ot, None, cost_params, draws)
        mw_out = _realise_day_outcomes(orders, mw_ot, None, cost_params, draws)
        vrp_out = _realise_day_outcomes(orders, vrp_ot, None, cost_params, draws)
        opt_out = _realise_day_outcomes(orders, vrp_ot, opt_p_true, cost_params, draws)
    else:
        base_out = _expected_day_outcomes(orders, base_ot, p_true, cost_params)
        cons_out = _expected_day_outcomes(orders, cons_ot, p_true, cost_params)
        mw_out = _expected_day_outcomes(orders, mw_ot, p_true, cost_params)
        vrp_out = _expected_day_outcomes(orders, vrp_ot, p_true, cost_params)
        opt_out = _expected_day_outcomes(orders, vrp_ot, opt_p_true, cost_params)

    def _cpd(res: dict[str, Any], out: tuple[float, float, float, float], int_cost: float = 0.0) -> float:
        reatt, rto, deliv, _ = out
        total = (
            res["total_km"] * cost_params.fuel_per_km_inr
            + res["total_rider_hours"] * cost_params.rider_hourly_inr
            + reatt
            + rto
            + int_cost
        )
        return total / max(deliv, 1.0)

    int_cost = float(interv["summary"]["total_action_cost_inr"])
    base_cpd = _cpd(base_res, base_out)
    cons_cpd = _cpd(consol_res, cons_out)
    mw_cpd = _cpd(mw_res, mw_out)
    vrp_cpd = _cpd(vrp_res, vrp_out)
    opt_cpd = _cpd(vrp_res, opt_out, int_cost)

    # Headline saving is against baseline (c) (manual 3 waves)
    saving_vs_c = mw_cpd - opt_cpd
    saving_vs_today = base_cpd - opt_cpd

    result: dict[str, Any] = {
        "seed": seed,
        "day_name": day["day_name"],
        "weather": wx,
        "orders": len(orders),
        "stops_before": cons["summary"]["stops_before"],
        "stops_after": cons["summary"]["stops_after"],
        "config": {
            "risk_threshold": risk_threshold,
            "use_rider_preferences": use_rider_preferences,
            "vrp_time_limit_ms": vrp_time_limit_ms,
            "realised": realise_mc,
        },
        "baseline": {
            "cost_per_delivery_inr": round(base_cpd, 2),
            "first_attempt_success_pct": round(base_out[3], 1),
            "km_per_delivery": round(base_res["total_km"] / max(base_out[2], 1.0), 3),
            "stops_per_delivery": 1.0,
            "on_time_pct": base_res["on_time_pct"],
            "total_km": base_res["total_km"],
            "rider_hours": base_res["total_rider_hours"],
            "active_riders": base_res["active_riders"],
            "trips_used": base_res.get("trips_used", base_res["active_riders"]),
        },
        "consol_only": {
            "cost_per_delivery_inr": round(cons_cpd, 2),
            "first_attempt_success_pct": round(cons_out[3], 1),
            "on_time_pct": consol_res["on_time_pct"],
            "total_km": consol_res["total_km"],
            "rider_hours": consol_res["total_rider_hours"],
            "active_riders": consol_res["active_riders"],
            "trips_used": consol_res.get("trips_used", consol_res["active_riders"]),
        },
        "manual_waves": {
            "cost_per_delivery_inr": round(mw_cpd, 2),
            "first_attempt_success_pct": round(mw_out[3], 1),
            "km_per_delivery": round(mw_res["total_km"] / max(mw_out[2], 1.0), 3),
            "stops_per_delivery": round(len(stops) / max(len(orders), 1), 3),
            "on_time_pct": mw_res["on_time_pct"],
            "total_km": mw_res["total_km"],
            "rider_hours": mw_res["total_rider_hours"],
            "active_riders": mw_res["active_riders"],
            "trips_used": mw_res.get("trips_used", mw_res["active_riders"]),
        },
        "vrp_only": {
            "cost_per_delivery_inr": round(vrp_cpd, 2),
            "total_km": vrp_res["total_km"],
            "rider_hours": vrp_res["total_rider_hours"],
            "active_riders": vrp_res["active_riders"],
            "on_time_pct": vrp_res["on_time_pct"],
        },
        "optimised": {
            "cost_per_delivery_inr": round(opt_cpd, 2),
            "first_attempt_success_pct": round(opt_out[3], 1),
            "km_per_delivery": round(vrp_res["total_km"] / max(opt_out[2], 1.0), 3),
            "stops_per_delivery": round(len(stops) / max(len(orders), 1), 3),
            "on_time_pct": vrp_res["on_time_pct"],
            "total_km": vrp_res["total_km"],
            "rider_hours": vrp_res["total_rider_hours"],
            "intervention_cost_inr": round(int_cost, 2),
            "active_riders": vrp_res["active_riders"],
            "trips_used": vrp_res.get("trips_used", vrp_res["active_riders"]),
            "capacity_shortfall_parcels": vrp_res["capacity_shortfall_parcels"],
            "dropped_stops": len(vrp_res["dropped_stop_ids"]),
            "solve_ms": vrp_res["solve_ms"],
        },
        # Signed headline saving vs baseline (c) (never abs!)
        "saving_inr": round(saving_vs_c, 2),
        "saving_pct": round((saving_vs_c / max(mw_cpd, 1e-4)) * 100.0, 1),
        "saving_vs_today_inr": round(saving_vs_today, 2),
        "saving_vs_today_pct": round((saving_vs_today / max(base_cpd, 1e-4)) * 100.0, 1),
        "saving_vs_consolidated_inr": round(cons_cpd - opt_cpd, 2),
    }

    if include_vectors:
        p_c = np.array([_adjusted_p(o, mw_ot, float(o["p_fail_true"])) for o in orders], dtype=float)
        p_d = np.array([_adjusted_p(o, vrp_ot, float(opt_p_true[o["order_id"]])) for o in orders], dtype=float)
        result["_vectors"] = {
            "p_c": p_c,
            "p_d": p_d,
            "fixed_c": mw_res["total_km"] * cost_params.fuel_per_km_inr + mw_res["total_rider_hours"] * cost_params.rider_hourly_inr,
            "fixed_d": vrp_res["total_km"] * cost_params.fuel_per_km_inr + vrp_res["total_rider_hours"] * cost_params.rider_hourly_inr + int_cost,
        }

    return result


def run_weekly_paired_mc(
    daily_with_vectors: list[dict[str, Any]],
    params: CostParams,
    n_weeks: int = 200,
    rng_seed: int = 2026,
) -> dict[str, Any]:
    """Run >=200 paired 7-day outcome simulations from pre-solved routes (vectorised NumPy)."""
    n_sims = max(1, int(n_weeks))
    rng = np.random.default_rng(rng_seed)

    reatt_c = params.reattempt_cost_inr
    rto_c = params.rto_cost_inr
    f2 = params.second_attempt_fail_factor

    week_cost_c = np.zeros(n_sims, dtype=float)
    week_cost_d = np.zeros(n_sims, dtype=float)
    week_deliv_c = np.zeros(n_sims, dtype=float)
    week_deliv_d = np.zeros(n_sims, dtype=float)

    for d in daily_with_vectors:
        vec = d["_vectors"]
        p_c: np.ndarray = vec["p_c"]
        p_d: np.ndarray = vec["p_d"]
        p2_c = np.clip(p_c * 1.15, 0.20, 0.92) * f2
        p2_d = np.clip(p_d * 1.15, 0.20, 0.92) * f2
        m = len(p_c)

        # Paired random uniforms shared between baseline (c) and DropWise (d)
        u1 = rng.random((n_sims, m))
        u2 = rng.random((n_sims, m))

        fail1_c = u1 < p_c
        rto_ev_c = fail1_c & (u2 < p2_c)
        week_cost_c += vec["fixed_c"] + fail1_c.sum(axis=1) * reatt_c + rto_ev_c.sum(axis=1) * rto_c
        week_deliv_c += m - rto_ev_c.sum(axis=1)

        fail1_d = u1 < p_d
        rto_ev_d = fail1_d & (u2 < p2_d)
        week_cost_d += vec["fixed_d"] + fail1_d.sum(axis=1) * reatt_c + rto_ev_d.sum(axis=1) * rto_c
        week_deliv_d += m - rto_ev_d.sum(axis=1)

    cpd_c = week_cost_c / np.maximum(week_deliv_c, 1.0)
    cpd_d = week_cost_d / np.maximum(week_deliv_d, 1.0)
    savings = cpd_c - cpd_d  # positive means DropWise is cheaper

    counts, edges = np.histogram(savings, bins=16)
    histogram = [
        {
            "bin_label": f"{edges[i]:.2f}",
            "bin_min": round(float(edges[i]), 2),
            "bin_max": round(float(edges[i + 1]), 2),
            "count": int(counts[i]),
            "is_saving": float((edges[i] + edges[i + 1]) / 2.0) >= 0.0,
        }
        for i in range(len(counts))
    ]

    return {
        "n_weeks": n_sims,
        "days_per_week": len(daily_with_vectors),
        "baseline_label": "(c) Manual 3 waves",
        "mean_saving_per_delivery_inr": round(float(savings.mean()), 2),
        "p5_saving_per_delivery_inr": round(float(np.percentile(savings, 5)), 2),
        "p95_saving_per_delivery_inr": round(float(np.percentile(savings, 95)), 2),
        "min_saving_per_delivery_inr": round(float(savings.min()), 2),
        "max_saving_per_delivery_inr": round(float(savings.max()), 2),
        "mean_baseline_cpd_inr": round(float(cpd_c.mean()), 2),
        "mean_dropwise_cpd_inr": round(float(cpd_d.mean()), 2),
        "dropwise_cheaper_pct": round(float((savings > 0).mean() * 100.0), 1),
        "histogram": histogram,
    }


def run_montecarlo(
    n_days: int = 7,
    start_seed: int = 500,
    n_orders: int = 1000,
    n_riders: int = 28,
    params: CostParams | None = None,
    risk_threshold: float = 0.0,
    vrp_time_limit_ms: int = DEFAULT_VRP_TIME_LIMIT_MS,
    use_rider_preferences: bool = True,
    n_weeks: int = 200,
) -> dict[str, Any]:
    """Run 7-day paired routing + >=200 paired weekly outcome simulations."""
    cost_params = params or CostParams()
    zones = learn_zone_penalties()
    daily_raw = [
        run_single_day_comparison(
            seed=start_seed + i,
            n_orders=n_orders,
            n_riders=n_riders,
            params=cost_params,
            risk_threshold=risk_threshold,
            vrp_time_limit_ms=vrp_time_limit_ms,
            realise_mc=True,
            use_rider_preferences=use_rider_preferences,
            zone_penalties=zones,
            include_vectors=True,
        )
        for i in range(n_days)
    ]

    weekly_paired = run_weekly_paired_mc(daily_raw, cost_params, n_weeks=n_weeks, rng_seed=start_seed * 13 + 7)
    daily = [{k: v for k, v in d.items() if k != "_vectors"} for d in daily_raw]

    def _agg(side: str, key: str) -> dict[str, float]:
        return _ci95([float(d[side][key]) for d in daily])

    metrics = {
        "cost_per_delivery_inr": {
            "baseline": _agg("baseline", "cost_per_delivery_inr"),
            "manual_waves": _agg("manual_waves", "cost_per_delivery_inr"),
            "optimised": _agg("optimised", "cost_per_delivery_inr"),
        },
        "first_attempt_success_pct": {
            "baseline": _agg("baseline", "first_attempt_success_pct"),
            "manual_waves": _agg("manual_waves", "first_attempt_success_pct"),
            "optimised": _agg("optimised", "first_attempt_success_pct"),
        },
        "km_per_delivery": {
            "baseline": _agg("baseline", "km_per_delivery"),
            "manual_waves": _agg("manual_waves", "km_per_delivery"),
            "optimised": _agg("optimised", "km_per_delivery"),
        },
        "stops_per_delivery": {
            "baseline": _agg("baseline", "stops_per_delivery"),
            "optimised": _agg("optimised", "stops_per_delivery"),
        },
        "on_time_pct": {
            "baseline": _agg("baseline", "on_time_pct"),
            "manual_waves": _agg("manual_waves", "on_time_pct"),
            "optimised": _agg("optimised", "on_time_pct"),
        },
        "saving_per_delivery_inr": _ci95([float(d["saving_inr"]) for d in daily]),
        "saving_pct": _ci95([float(d["saving_pct"]) for d in daily]),
        "saving_vs_today_inr": _ci95([float(d["saving_vs_today_inr"]) for d in daily]),
    }

    return {
        "n_days": n_days,
        "start_seed": start_seed,
        "n_orders_per_day": n_orders,
        "n_riders": n_riders,
        "config": {
            "risk_threshold": risk_threshold,
            "use_rider_preferences": use_rider_preferences,
            "vrp_time_limit_ms": vrp_time_limit_ms,
            "n_weeks": n_weeks,
        },
        "daily": daily,
        "summary": metrics,
        "weekly_paired": weekly_paired,
    }
