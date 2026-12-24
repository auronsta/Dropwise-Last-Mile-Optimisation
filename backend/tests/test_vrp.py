"""Unit tests for OR-Tools VRPTW constraints and rider-preference / fairness modes."""

from backend.app.opt.consolidate import consolidate_orders
from backend.app.opt.vrp import solve_vrptw
from sim.cost_model import CostParams
from sim.generator import generate_day
from sim.rider_history import learn_zone_penalties


def test_vrptw_constraints_hold():
    day = generate_day(seed=7, n_orders=260, n_riders=10, weather="clear")
    cons = consolidate_orders(day["orders"])
    stops = cons["stops"]
    riders = day["riders"]
    params = CostParams()

    res = solve_vrptw(
        day["hub"],
        stops,
        riders,
        params,
        weather="clear",
        zone_penalties=learn_zone_penalties(),
        use_rider_preferences=True,
        fairness_mode=False,
        total_time_limit_ms=1200,
    )

    # Every consolidated stop is served exactly once
    visited = [st["id"] for r in res["routes"] for st in r["stops"]]
    assert len(visited) == len(stops)
    assert set(visited) == {s["stop_id"] for s in stops}
    assert res["dropped_stop_ids"] == []

    # Vehicle capacity respected per trip (wave) and across merged rider route
    for r in res["routes"]:
        trips_n = r.get("trips_count", 1)
        assert r["parcels_count"] <= r["capacity_parcels"] * trips_n
        for t in r.get("trips", []):
            assert t["parcels_count"] <= r["capacity_parcels"]
        assert r["distance_km"] > 0
        assert r["duration_min"] > 0
        assert r["stops_count"] == len(r["stops"])

    # Fast enough for interactive demos
    assert res["solve_ms"] < 4000


def test_vrptw_fairness_mode_produces_valid_solution():
    day = generate_day(seed=11, n_orders=220, n_riders=10, weather="clear")
    cons = consolidate_orders(day["orders"])
    params = CostParams()
    res = solve_vrptw(
        day["hub"],
        cons["stops"],
        day["riders"],
        params,
        fairness_mode=True,
        total_time_limit_ms=1000,
    )
    assert len(res["dropped_stop_ids"]) == 0
    assert res["fairness"]["max_hours"] >= res["fairness"]["min_hours"]
    assert 0.0 <= res["fairness"]["gini_hours"] <= 1.0
