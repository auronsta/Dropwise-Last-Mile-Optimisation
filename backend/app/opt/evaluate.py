"""Re-play planned routes on the ground-truth travel model.

A planner only knows what it has learned: with rider-behaviour-aware routing it plans
on zone friction estimated from GPS history, without it the plan uses textbook
distances. Either way the parcels are delivered in the same city. `measure_routes`
replays a stop sequence on the true travel model (Haversine x circuity x weather x
true zone friction, plus any road blockage) so every plan, baseline or optimised, is
scored on the same clock and odometer.
"""

from __future__ import annotations

from typing import Any

from backend.app.opt.consolidate import UNCONSOLIDATED_SERVICE_MIN
from backend.app.opt.matrix import build_matrices
from sim.rider_history import TRUE_ZONE_FRICTION

# A parcel counts as on time when it is handed over no more than this many minutes
# before its slot opens or after it closes.
ON_TIME_TOLERANCE_MIN = 15


def on_time(arrival_min: float, tw_start_min: int, tw_end_min: int, wait_min: float = 0.0) -> bool:
    """On time = handed over inside the customer's slot (plus the tolerance).

    The hand-over happens when the rider arrives plus any planned waiting: a rider who
    reaches a building early and waits for the slot to open delivers on time, while one
    who arrives after the slot closes (or rings the bell before it opens) does not.
    """
    handover_min = float(arrival_min) + max(0.0, float(wait_min))
    return (tw_start_min - ON_TIME_TOLERANCE_MIN) <= handover_min <= (tw_end_min + ON_TIME_TOLERANCE_MIN)


def measure_routes(
    routes: list[dict[str, Any]],
    hub: dict[str, Any],
    weather: str = "clear",
    blocked_pincode: str | None = None,
) -> dict[str, Any]:
    """Return copies of `routes` with distance, duration, arrival and on-time measured on the ground truth."""
    if not routes:
        return {
            "routes": [],
            "total_km": 0.0,
            "total_rider_hours": 0.0,
            "on_time_pct": 100.0,
            "active_riders": 0,
        }

    stops_by_id: dict[str, dict[str, Any]] = {}
    for r in routes:
        for s in r["stops"]:
            stops_by_id[s["id"]] = s
    nodes = [hub] + list(stops_by_id.values())
    dist_km, dur_min = build_matrices(
        nodes,
        weather=weather,
        blocked_pincode=blocked_pincode,
        true_zone_friction=TRUE_ZONE_FRICTION,
    )
    index = {sid: i + 1 for i, sid in enumerate(stops_by_id)}

    out_routes: list[dict[str, Any]] = []
    total_km = 0.0
    total_min = 0.0
    on_time_parcels = 0
    total_parcels = 0

    for r in routes:
        clock = float(r.get("start_min", 0.0))
        start = clock
        waited = 0.0
        r_km = 0.0
        curr = 0
        seq: list[dict[str, Any]] = []
        for s in r["stops"]:
            j = index[s["id"]]
            r_km += float(dist_km[curr, j])
            clock += float(dur_min[curr, j])
            arrival = clock
            # The rider waits as planned, then serves the stop.
            wait = float(s.get("wait_min", 0.0))
            is_on_time = on_time(arrival, int(s.get("tw_start_min", 0)), int(s.get("tw_end_min", 540)), wait)
            parcels = int(s.get("parcel_count", 1))
            total_parcels += parcels
            if is_on_time:
                on_time_parcels += parcels
            seq.append({**s, "arrival_min": round(arrival, 1), "on_time": is_on_time})
            waited += wait
            clock = arrival + wait + float(s.get("service_min", UNCONSOLIDATED_SERVICE_MIN))
            curr = j
        r_km += float(dist_km[curr, 0])
        clock += float(dur_min[curr, 0])

        span = clock - start
        total_km += r_km
        total_min += span
        out_routes.append({
            **r,
            "distance_km": round(r_km, 2),
            "duration_min": round(span, 1),
            "duration_hours": round(span / 60.0, 2),
            "busy_min": round(span - waited, 1),
            "idle_min": round(waited, 1),
            "stops": seq,
        })

    return {
        "routes": out_routes,
        "total_km": round(total_km, 2),
        "total_rider_hours": round(total_min / 60.0, 2),
        "on_time_pct": round((on_time_parcels / max(total_parcels, 1)) * 100.0, 1),
        "active_riders": len(out_routes),
    }


def merge_trips(
    trip_routes: list[dict[str, Any]],
    riders: list[dict[str, Any]],
    shift_hours: float,
) -> list[dict[str, Any]]:
    """Combine one rider's trips into a single route that is paid as one rostered shift."""
    rider_by_id = {r["rider_id"]: r for r in riders}
    by_rider: dict[str, list[dict[str, Any]]] = {}
    for t in trip_routes:
        by_rider.setdefault(t["rider_id"], []).append(t)

    merged: list[dict[str, Any]] = []
    for rider_id, trips in by_rider.items():
        trips.sort(key=lambda t: t["start_min"])
        rider = rider_by_id[rider_id]
        start = float(trips[0]["start_min"])
        end = float(trips[-1]["start_min"]) + float(trips[-1]["duration_min"])
        span = end - start
        busy = sum(float(t["busy_min"]) for t in trips)
        stops: list[dict[str, Any]] = []
        for i, t in enumerate(trips, start=1):
            stops.extend({**s, "trip": i} for s in t["stops"])
        parcels = sum(int(t["parcels_count"]) for t in trips)
        merged.append({
            "rider_id": rider_id,
            "rider_name": rider.get("name", trips[0].get("rider_name", "")),
            "vehicle_type": rider.get("vehicle_type", trips[0].get("vehicle_type", "")),
            "home_area": rider.get("home_area", ""),
            "start_min": round(start, 1),
            "end_min": round(end, 1),
            "distance_km": round(sum(float(t["distance_km"]) for t in trips), 2),
            "duration_min": round(span, 1),
            "duration_hours": round(span / 60.0, 2),
            "busy_min": round(busy, 1),
            "idle_min": round(max(0.0, span - busy), 1),
            "paid_hours": shift_hours,
            "trips_count": len(trips),
            "trips": [
                {
                    "trip": i,
                    "start_min": t["start_min"],
                    "end_min": round(float(t["start_min"]) + float(t["duration_min"]), 1),
                    "distance_km": t["distance_km"],
                    "stops_count": t["stops_count"],
                    "parcels_count": t["parcels_count"],
                }
                for i, t in enumerate(trips, start=1)
            ],
            "stops_count": len(stops),
            "parcels_count": parcels,
            "capacity_parcels": rider.get("capacity_parcels", 0),
            "utilization_pct": round(
                (parcels / max(float(rider.get("capacity_parcels", 0)) * len(trips), 1.0)) * 100.0, 1
            ),
            "stops": stops,
        })
    return sorted(merged, key=lambda r: r["rider_id"])
