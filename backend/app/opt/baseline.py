"""Defensible naive baselines that use no optimiser: pincode split + nearest-neighbour.

Two dispatch habits are modelled:

* Single trip (default): every rider is loaded once at 09:00 and sent out. This is
  "today's manual dispatch", the starting point of the cost waterfall.
* Manual waves (``max_trips > 1``): items are grouped by delivery slot, filled into
  hub-to-hub rounds up to parcel capacity, and each rider runs one round per wave. This
  is the plan a competent ops team would build by hand, so it is used as the strong
  baseline that the optimiser has to beat.

Both are timed on the ground-truth travel model and paid per rostered shift.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.app.opt.consolidate import UNCONSOLIDATED_SERVICE_MIN
from backend.app.opt.evaluate import measure_routes, merge_trips, on_time
from backend.app.opt.matrix import build_matrices

# Start of each delivery wave, in minutes from 09:00.
WAVE_START_MIN = {0: 0, 1: 180, 2: 360}


def _wave_of(item: dict[str, Any]) -> int | None:
    """Morning / afternoon / evening wave for an item; None when the slot is 'any time'."""
    tw_start = int(item.get("tw_start_min", 0))
    tw_end = int(item.get("tw_end_min", 540))
    if tw_start >= 360:
        return 2
    if tw_start >= 180:
        return 1
    if tw_end <= 180:
        return 0
    return None


def _nearest_neighbour_order(indices: list[int], dist_km: np.ndarray) -> list[int]:
    """Simple greedy nearest-neighbour starting from hub index 0."""
    unvisited = set(indices)
    route: list[int] = []
    curr = 0
    while unvisited:
        nxt = min(unvisited, key=lambda j: dist_km[curr, j])
        unvisited.remove(nxt)
        route.append(nxt)
        curr = nxt
    return route


def _empty(shift_hours: float) -> dict[str, Any]:
    return {
        "routes": [],
        "total_km": 0.0,
        "total_rider_hours": 0.0,
        "busy_rider_hours": 0.0,
        "trips_used": 0,
        "on_time_pct": 100.0,
        "active_riders": 0,
        "plan": {"total_km": 0.0, "total_rider_hours": 0.0, "on_time_pct": 100.0},
    }


def solve_baseline(
    hub: dict[str, Any],
    items: list[dict[str, Any]],
    riders: list[dict[str, Any]],
    weather: str = "clear",
    service_min_key: str | None = None,
    parcel_count_key: str | None = None,
    blocked_pincode: str | None = None,
    max_trips: int = 1,
    shift_hours: float = 9.0,
) -> dict[str, Any]:
    """Route items (raw orders OR consolidated stops) naively across riders.

    Used for exact waterfall accounting:
    1. Baseline (raw unconsolidated orders, one load per rider)
    2. + Consolidation only (consolidated stops, still one load per rider)
    3. Strong baseline when ``max_trips > 1`` (consolidated stops, hand-planned waves)
    """
    if not items or not riders:
        return _empty(shift_hours)

    nodes = [hub] + items
    dist_km, dur_min = build_matrices(nodes, weather=weather, blocked_pincode=blocked_pincode)

    def demand_of(i: int) -> int:
        return int(nodes[i].get(parcel_count_key, 1)) if parcel_count_key else 1

    def service_of(i: int) -> float:
        if service_min_key:
            return float(nodes[i].get(service_min_key, UNCONSOLIDATED_SERVICE_MIN))
        return UNCONSOLIDATED_SERVICE_MIN

    # Each round is (wave or None, node indices). A wave of None means "leave at 09:00".
    rounds: list[tuple[int | None, list[int]]] = []
    # For manual waves (baseline c), sort riders by capacity descending before assignment.
    active_riders_list = (
        sorted(riders, key=lambda r: (-int(r["capacity_parcels"]), str(r["rider_id"])))
        if max_trips > 1
        else riders
    )
    if max_trips <= 1:
        # Naive sequential assignment (sorted by pincode only — typical manual dispatch)
        n_riders = len(active_riders_list)
        sorted_indices = sorted(range(1, len(nodes)), key=lambda i: (str(nodes[i].get("pincode", "")), i))
        buckets: list[list[int]] = [[] for _ in range(n_riders)]
        rider_loads = [0] * n_riders

        for idx in sorted_indices:
            demand = demand_of(idx)
            # Assign sequentially into first rider with remaining capacity, else least-loaded
            placed = False
            for r in range(n_riders):
                if rider_loads[r] + demand <= int(active_riders_list[r]["capacity_parcels"]):
                    buckets[r].append(idx)
                    rider_loads[r] += demand
                    placed = True
                    break
            if not placed:
                r = int(np.argmin(rider_loads))
                buckets[r].append(idx)
                rider_loads[r] += demand
        rider_of_round = [r for r, idxs in enumerate(buckets) if idxs]
        rounds = [(None, idxs) for idxs in buckets if idxs]
    else:
        # Hand-planned waves (baseline c): riders sorted by capacity desc, stops sorted by pincode.
        wave_of: dict[int, int] = {}
        wave_load = {0: 0, 1: 0, 2: 0}
        for i in sorted(range(1, len(nodes)), key=lambda i: (str(nodes[i].get("pincode", "")), i)):
            w = _wave_of(nodes[i])
            if w is None:
                w = min(wave_load, key=lambda k: (wave_load[k], k))
            wave_of[i] = w
            wave_load[w] += demand_of(i)

        n_riders = len(active_riders_list)
        rider_of_round = []
        trips_per_rider = [0] * n_riders
        waves_per_rider: list[set[int]] = [set() for _ in active_riders_list]
        for w in (0, 1, 2):
            wave_items = sorted(
                (i for i in range(1, len(nodes)) if wave_of[i] == w),
                key=lambda i: (str(nodes[i].get("pincode", "")), i),
            )
            cursor = 0
            while cursor < len(wave_items):
                chosen = next(
                    (r for r in range(n_riders) if trips_per_rider[r] < max_trips and w not in waves_per_rider[r]),
                    None,
                )
                if chosen is None:
                    chosen = int(np.argmin(trips_per_rider))
                cap = max(1, int(active_riders_list[chosen]["capacity_parcels"]))
                chunk: list[int] = []
                load = 0
                while cursor < len(wave_items):
                    i = wave_items[cursor]
                    demand = demand_of(i)
                    if chunk and load + demand > cap:
                        break
                    chunk.append(i)
                    load += demand
                    cursor += 1
                rounds.append((w, chunk))
                rider_of_round.append(chosen)
                trips_per_rider[chosen] += 1
                waves_per_rider[chosen].add(w)

    trips: list[dict[str, Any]] = []
    textbook_km = 0.0
    textbook_min = 0.0
    for (w, idxs), r in zip(rounds, rider_of_round):
        seq = _nearest_neighbour_order(idxs, dist_km)
        r_km = 0.0
        start_clk = float(WAVE_START_MIN.get(w, 0)) if w is not None else 0.0
        clock = start_clk
        curr = 0
        stops_out: list[dict[str, Any]] = []
        parcels_r = 0
        for nxt in seq:
            node = nodes[nxt]
            r_km += float(dist_km[curr, nxt])
            clock += float(dur_min[curr, nxt])
            demand = demand_of(nxt)
            tw_s = int(node.get("tw_start_min", 0))
            tw_e = int(node.get("tw_end_min", 540))
            parcels_r += demand
            stops_out.append({
                "id": node.get("stop_id") or node.get("order_id"),
                "lat": node["lat"],
                "lng": node["lng"],
                "arrival_min": round(clock, 1),
                "wait_min": 0.0,
                "service_min": service_of(nxt),
                "tw_start_min": tw_s,
                "tw_end_min": tw_e,
                "parcel_count": demand,
                "on_time": on_time(clock, tw_s, tw_e),
                "pincode": node.get("pincode"),
                "trip": (w + 1) if w is not None else 1,
            })
            clock += service_of(nxt)
            curr = nxt
        r_km += float(dist_km[curr, 0])
        clock += float(dur_min[curr, 0])
        textbook_km += r_km
        textbook_min += clock - start_clk
        rider = active_riders_list[r]
        trips.append({
            "rider_id": rider["rider_id"],
            "rider_name": rider["name"],
            "vehicle_type": rider["vehicle_type"],
            "home_area": rider.get("home_area", ""),
            "trip": (w + 1) if w is not None else 1,
            "start_min": round(start_clk, 1),
            "distance_km": round(r_km, 2),
            "duration_min": 0.0,
            "stops_count": len(stops_out),
            "parcels_count": parcels_r,
            "capacity_parcels": rider["capacity_parcels"],
            "stops": stops_out,
        })

    # The naive plan is timed on the same ground truth as the optimised plan, so the
    # two are comparable even though this planner never learned about zone friction.
    planned_parcels = sum(s["parcel_count"] for t in trips for s in t["stops"])
    planned_on_time = sum(s["parcel_count"] for t in trips for s in t["stops"] if s["on_time"])
    measured = measure_routes(trips, hub, weather=weather, blocked_pincode=blocked_pincode)
    routes = merge_trips(measured["routes"], riders, shift_hours)
    return {
        "routes": routes,
        "total_km": measured["total_km"],
        # Riders are paid per rostered shift, not per minute worked.
        "total_rider_hours": round(len(routes) * shift_hours, 2),
        "busy_rider_hours": round(sum(r["busy_min"] for r in routes) / 60.0, 2),
        "trips_used": len(measured["routes"]),
        "on_time_pct": measured["on_time_pct"],
        "active_riders": len(routes),
        "plan": {
            "total_km": round(textbook_km, 2),
            "total_rider_hours": round(textbook_min / 60.0, 2),
            "on_time_pct": round((planned_on_time / max(planned_parcels, 1)) * 100.0, 1),
            "active_riders": len(routes),
        },
    }
