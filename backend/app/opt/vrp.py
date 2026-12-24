"""Google OR-Tools multi-rider VRPTW with risk, rider-preference, and fairness modes.

For fast <3s live re-optimisation on 1,000+ orders, large instances are partitioned
into balanced angular sectors around the hub and solved concurrently with OR-Tools.

Riders are paid per rostered shift and may run up to three dispatch waves in a day,
so the solver chooses both the routes and how many riders to roster (see
`_solve_sector`). Every plan is then re-played on the ground-truth travel model
(`evaluate.measure_routes`), so the dashboard compares what the city delivers, not
what each planner assumed.

Search budget
-------------
The search runs on a wall-clock budget (`total_time_limit_ms`): guided local search
with large-neighbourhood operators, cut off by the clock. That keeps every solve fast
enough for a live demo, but the final routes can differ slightly between two runs on
the same input. `python -m sim.benchmark --repeats 5` measures that spread and reports
it next to the headline saving, so the numbers quoted in the docs carry a stated
tolerance.
"""

from __future__ import annotations

import logging
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from backend.app.opt.evaluate import measure_routes, merge_trips, on_time
from backend.app.opt.matrix import build_matrices
from sim.cost_model import CostParams, rider_shift_cost_inr

logger = logging.getLogger(__name__)

COST_SCALE = 100  # integer paise/scaled-rupee precision for OR-Tools

# Riders finish their last delivery by the end of the declared shift; the trip back
# to the hub may spill past it by at most this many minutes (paid as overtime).
RETURN_TO_HUB_BUFFER_MIN = 45
# Fairness mode caps the working day (incl. the return trip) at 8.25 hours.
FAIRNESS_SHIFT_CAP_MIN = 495
# Number of dispatch waves a rider may run in one shift (morning / afternoon / evening).
MAX_TRIPS_PER_RIDER = 3
# Length of one dispatch wave, in minutes from 09:00 (the customer slots use the same grid).
WAVE_MIN = 180


def _build_search_params(time_limit_ms: int, first_solution_only: bool = False) -> Any:
    search_params = pywrapcp.DefaultRoutingSearchParameters()
    search_params.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    if first_solution_only:
        # Stop as soon as one complete plan exists; no local search on top of it.
        search_params.solution_limit = 1
        search_params.local_search_metaheuristic = (
            routing_enums_pb2.LocalSearchMetaheuristic.GREEDY_DESCENT
        )
    else:
        search_params.local_search_metaheuristic = (
            routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        )
    # Wall-clock budget: the actual search time for live re-optimisation.
    search_params.time_limit.FromMilliseconds(max(300, int(time_limit_ms)))
    return search_params


def _shift_cap(riders: list[dict[str, Any]], fairness_mode: bool) -> int:
    if fairness_mode:
        return FAIRNESS_SHIFT_CAP_MIN
    declared = max(int(r.get("shift_end_min", 540)) for r in riders)
    return declared + RETURN_TO_HUB_BUFFER_MIN


def _solve_sector(
    hub: dict[str, Any],
    stops: list[dict[str, Any]],
    riders: list[dict[str, Any]],
    cost_params: CostParams,
    weather: str,
    zone_penalties: dict[str, dict[str, Any]] | None,
    use_rider_preferences: bool,
    fairness_mode: bool,
    blocked_pincode: str | None,
    time_limit_ms: int,
    max_trips_per_rider: int = MAX_TRIPS_PER_RIDER,
    wave: int | None = None,
) -> tuple[list[dict[str, Any]], list[str], int]:
    """Solve one sector and return (trips, dropped stop ids, capacity shortfall).

    With `wave` set and single trips, every trip is confined to that dispatch wave.

    The day has `max_trips_per_rider` dispatch waves of three hours each (morning,
    afternoon, evening). Every rider gets one vehicle per wave: a wave-k trip leaves and
    returns inside wave k, so the trips of one rider can never overlap, and a rider is
    only given a later wave when the earlier one is used. The shift is paid once, on the
    rider's first wave, so the solver prefers another round for a rider who is already
    rostered over rostering one more person. With `max_trips_per_rider=1` every rider
    makes a single trip that may last the whole day ("one load per rider" dispatch).
    The routes returned are one dict per trip.
    """
    if not stops or not riders:
        return [], [s["stop_id"] for s in stops], 0

    nodes = [hub] + stops
    dist_km, dur_min = build_matrices(
        nodes,
        weather=weather,
        zone_penalties=zone_penalties,
        use_rider_preferences=use_rider_preferences,
        blocked_pincode=blocked_pincode,
    )
    dur_int = np.rint(dur_min).astype(int)
    svc_times = [0.0] + [float(s["service_min"]) for s in stops]
    svc_int = [int(round(x)) for x in svc_times]

    n_nodes = len(nodes)
    n_riders = len(riders)
    trips_per_rider = max(1, min(int(max_trips_per_rider), MAX_TRIPS_PER_RIDER))
    n_veh = n_riders * trips_per_rider

    # If the remaining fleet physically cannot carry every parcel even with every wave
    # (severe rider loss), the model still produces a plan but reports how many parcels
    # exceed real capacity.
    total_demand = sum(int(s["parcel_count"]) for s in stops)
    rider_caps = [int(r["capacity_parcels"]) for r in riders]
    capacity_shortfall = max(0, total_demand - sum(rider_caps) * trips_per_rider)
    if capacity_shortfall > 0:
        extra = math.ceil(capacity_shortfall / n_veh) + 2
        rider_caps = [c + extra for c in rider_caps]
    caps = [rider_caps[v // trips_per_rider] for v in range(n_veh)]

    manager = pywrapcp.RoutingIndexManager(n_nodes, n_veh, 0)
    routing = pywrapcp.RoutingModel(manager)

    # Arc cost is fuel only. A rostered rider costs one shift whatever the route length,
    # so rider pay enters as a fixed cost per rider below, not per minute of travel.
    fuel_km = cost_params.fuel_per_km_inr
    cost_int = np.rint(dist_km * fuel_km * COST_SCALE).astype(int)

    def transit_cost(from_idx: int, to_idx: int) -> int:
        return int(cost_int[manager.IndexToNode(from_idx), manager.IndexToNode(to_idx)])

    cost_cb_idx = routing.RegisterTransitCallback(transit_cost)
    routing.SetArcCostEvaluatorOfAllVehicles(cost_cb_idx)

    # Capacity dimension: parcels loaded at the hub for one trip.
    demands = [0] + [int(s["parcel_count"]) for s in stops]

    def demand_cb(from_idx: int) -> int:
        return demands[manager.IndexToNode(from_idx)]

    demand_cb_idx = routing.RegisterUnaryTransitCallback(demand_cb)
    routing.AddDimensionWithVehicleCapacity(
        demand_cb_idx,
        0,
        caps,
        True,
        "Capacity",
    )

    def time_cb(from_idx: int, to_idx: int) -> int:
        i = manager.IndexToNode(from_idx)
        j = manager.IndexToNode(to_idx)
        return int(dur_int[i, j]) + svc_int[i]

    time_cb_idx = routing.RegisterTransitCallback(time_cb)
    # Allow slight overtime buffer so severe disruptions remain feasible
    shift_cap = _shift_cap(riders, fairness_mode)
    routing.AddDimension(
        time_cb_idx,
        90,  # wait slack for early arrival into customer window
        shift_cap,
        False,
        "Time",
    )
    time_dim = routing.GetDimensionOrDie("Time")

    # Apply soft customer time windows — tighter penalty for higher-risk stops!
    for i, stop in enumerate(stops, start=1):
        idx = manager.NodeToIndex(i)
        tw_s = max(0, int(stop["tw_start_min"]))
        tw_e = min(shift_cap, max(tw_s + 30, int(stop["tw_end_min"])))
        time_dim.CumulVar(idx).SetRange(0, shift_cap)
        p_fail = float(stop.get("p_fail_avg", 0.15))
        # `slot_miss_inr_per_min` ₹ per minute outside the promised slot (scaled like every
        # other cost). The slot is a service promise: the planner only misses it when
        # dodging the miss would cost more, i.e. more rider time than the miss is worth.
        # Riskier stops are charged a little more because a late parcel there is likelier
        # to end as a failed delivery.
        penalty = int(cost_params.slot_miss_inr_per_min * (1.0 + p_fail) * COST_SCALE)
        time_dim.SetCumulVarSoftLowerBound(idx, tw_s, penalty)
        time_dim.SetCumulVarSoftUpperBound(idx, tw_e, penalty)

    # Trip windows and pay. A wave trip leaves and returns inside its wave; a single-trip
    # dispatch may use the whole day. Fairness mode keeps every first trip at the same
    # start and balances the workload.
    shift_cost = int(round(rider_shift_cost_inr(cost_params) * COST_SCALE))
    rider_min = cost_params.rider_hourly_inr / 60.0
    solver = routing.solver()

    def _used(vehicle: int) -> Any:
        """Boolean that is true only when the vehicle leaves the hub for a non-empty trip."""
        return solver.IsDifferentCstVar(routing.NextVar(routing.Start(vehicle)), routing.End(vehicle))

    for v in range(n_veh):
        # `wave` (the parameter) names the one wave of a single-trip solve; a multi-trip
        # solve derives it from the vehicle. Never overwrite the parameter here.
        v_wave = v % trips_per_rider if trips_per_rider > 1 else (wave or 0)
        if trips_per_rider > 1 or wave is not None:
            wave_begin = v_wave * WAVE_MIN
            wave_end = min(shift_cap, (v_wave + 1) * WAVE_MIN)
        else:
            wave_begin, wave_end = 0, shift_cap
        latest_start = 30 if (fairness_mode and v_wave == 0) else wave_end
        time_dim.CumulVar(routing.Start(v)).SetRange(wave_begin, latest_start)
        time_dim.CumulVar(routing.End(v)).SetMax(wave_end)
        routing.AddVariableMinimizedByFinalizer(time_dim.CumulVar(routing.End(v)))
        if v_wave == 0:
            routing.SetFixedCostOfVehicle(shift_cost, v)
        elif v_wave > 0 and trips_per_rider > 1:
            # A rider only gets a later wave when the earlier one is used, so the shift
            # is paid exactly once per rostered rider. (Single-wave solves have no
            # earlier-wave vehicle: vehicle 0 would look up vehicle -1 and crash.)
            solver.Add(_used(v) <= _used(v - 1))

    if fairness_mode:
        # Balance route durations across riders (visible trade-off in ₹ cost of fairness)
        time_dim.SetGlobalSpanCostCoefficient(int(rider_min * 1.45 * COST_SCALE))
        cap_dim = routing.GetDimensionOrDie("Capacity")
        cap_dim.SetGlobalSpanCostCoefficient(180)
    else:
        time_dim.SetGlobalSpanCostCoefficient(int(rider_min * 0.15 * COST_SCALE))

    # Every stop must be served. The price of leaving one out is far above the largest
    # possible late/early penalty (a full day outside the slot), so the solver never
    # prefers dropping a stop over delivering it outside its window.
    drop_penalty = 10_000_000_000
    for i in range(1, n_nodes):
        routing.AddDisjunction([manager.NodeToIndex(i)], drop_penalty)

    # Two phases. Phase 1 builds one complete plan under a generous clock: when several
    # sectors share the CPU, a clock-cut during this phase would otherwise hand back an
    # empty or half-assigned day. Phase 2 then improves that plan for the remaining
    # budget and can only make it cheaper, so a busy machine degrades route quality,
    # never completeness.
    solve_started = time.perf_counter()
    first_params = _build_search_params(max(3000, 4 * time_limit_ms), first_solution_only=True)
    first = routing.SolveWithParameters(first_params)
    if first is None:
        return [], [s["stop_id"] for s in stops], capacity_shortfall
    remaining_ms = time_limit_ms - int((time.perf_counter() - solve_started) * 1000.0)
    if remaining_ms >= 100:
        search_params = _build_search_params(remaining_ms)
        solution = routing.SolveFromAssignmentWithParameters(first, search_params) or first
    else:
        solution = first

    routes_out: list[dict[str, Any]] = []
    served_ids: set[str] = set()

    for v in range(n_veh):
        index = routing.Start(v)
        r_km = 0.0
        r_min = 0.0
        curr_node = 0
        parcels_r = 0
        nodes_seq: list[int] = []
        arrivals: list[float] = []

        while not routing.IsEnd(index):
            next_idx = solution.Value(routing.NextVar(index))
            next_node = manager.IndexToNode(next_idx)
            r_km += float(dist_km[curr_node, next_node])
            r_min += float(dur_min[curr_node, next_node])

            if next_node != 0:
                served_ids.add(stops[next_node - 1]["stop_id"])
                parcels_r += int(stops[next_node - 1]["parcel_count"])
                nodes_seq.append(next_node)
                arrivals.append(float(solution.Value(time_dim.CumulVar(next_idx))))
                r_min += float(stops[next_node - 1]["service_min"])

            curr_node = next_node
            index = next_idx

        if nodes_seq:
            start_min = float(solution.Value(time_dim.CumulVar(routing.Start(v))))
            end_min = float(solution.Value(time_dim.CumulVar(routing.End(v))))
            stops_seq: list[dict[str, Any]] = []
            for k, node in enumerate(nodes_seq):
                s = stops[node - 1]
                arr = arrivals[k]
                tw_s, tw_e = int(s["tw_start_min"]), int(s["tw_end_min"])
                # Planned waiting time at this stop, derived from arrival times:
                # next arrival = arrival + wait + service + travel. (SlackVar itself is
                # not safe to query from a worker thread while other sectors still solve.)
                last = k == len(nodes_seq) - 1
                next_arr = end_min if last else arrivals[k + 1]
                next_node = 0 if last else nodes_seq[k + 1]
                wait = max(0.0, next_arr - arr - float(s["service_min"]) - float(dur_int[node, next_node]))
                stops_seq.append({
                    "id": s["stop_id"],
                    "order_ids": s["order_ids"],
                    "society_name": s["society_name"],
                    "lat": s["lat"],
                    "lng": s["lng"],
                    "arrival_min": round(arr, 1),
                    "wait_min": round(wait, 1),
                    "service_min": float(s["service_min"]),
                    "tw_start_min": tw_s,
                    "tw_end_min": tw_e,
                    "parcel_count": s["parcel_count"],
                    "p_fail_avg": s["p_fail_avg"],
                    "on_time": on_time(arr, tw_s, tw_e, wait),
                    "pincode": s["pincode"],
                    "digipin": s["digipin"],
                    "cluster_id": s.get("cluster_id"),
                })

            # Time out of the hub for this trip, from leaving it to returning.
            span_min = max(0.0, end_min - start_min)
            rider = riders[v // trips_per_rider]
            routes_out.append({
                "rider_id": rider["rider_id"],
                "rider_name": rider["name"],
                "vehicle_type": rider["vehicle_type"],
                "home_area": rider.get("home_area", ""),
                "trip": v % trips_per_rider + 1,
                "start_min": round(start_min, 1),
                "distance_km": round(r_km, 2),
                "duration_min": round(span_min, 1),
                "duration_hours": round(span_min / 60.0, 2),
                "busy_min": round(r_min, 1),
                "idle_min": round(max(0.0, span_min - r_min), 1),
                "stops_count": len(stops_seq),
                "parcels_count": parcels_r,
                "capacity_parcels": caps[v],
                "stops": stops_seq,
            })

    dropped = [s["stop_id"] for s in stops if s["stop_id"] not in served_ids]
    return routes_out, dropped, capacity_shortfall


def _wave_of(stop: dict[str, Any]) -> int | None:
    """Morning / afternoon / evening wave for a stop; None when the slot is 'any time'."""
    tw_start = int(stop["tw_start_min"])
    tw_end = int(stop["tw_end_min"])
    if tw_start >= 2 * WAVE_MIN:
        return 2
    if tw_start >= WAVE_MIN:
        return 1
    if tw_end <= WAVE_MIN:
        return 0
    return None


def _solve_wave_sector(
    hub: dict[str, Any],
    stops: list[dict[str, Any]],
    riders: list[dict[str, Any]],
    cost_params: CostParams,
    weather: str,
    zone_penalties: dict[str, dict[str, Any]] | None,
    use_rider_preferences: bool,
    fairness_mode: bool,
    blocked_pincode: str | None,
    time_limit_ms: int,
) -> tuple[list[dict[str, Any]], list[str], int]:
    """Cluster first, route second: plan the three dispatch waves, then optimise each one.

    Every stop is placed in the wave of its slot ("any time" stops go to the emptiest
    wave). Each wave is then solved on its own as a small single-trip VRPTW with hard
    wave bounds: the solver only has to sequence and cluster a few dozen stops, which it
    does to near-optimality in well under a second. The same riders (largest bags first)
    serve every wave, so a rider works either all waves or none, and is paid one shift.
    This is the default planner because it is fast and stable on any machine; the
    all-in-one multi-wave model (`_solve_sector` with several trips) is kept for
    experiments and offline runs.
    """
    if not stops or not riders:
        return [], [s["stop_id"] for s in stops], 0

    total_parcels = sum(int(s["parcel_count"]) for s in stops)
    shortfall = max(0, total_parcels - sum(int(r["capacity_parcels"]) for r in riders) * MAX_TRIPS_PER_RIDER)

    loads = [0, 0, 0]
    wave_of: list[int] = []
    for s in stops:
        w = _wave_of(s)
        if w is None:
            w = loads.index(min(loads))
        wave_of.append(w)
        loads[w] += int(s["parcel_count"])

    # Sweep around the hub so that each wave's stops form compact groups.
    hlat, hlng = float(hub["lat"]), float(hub["lng"])
    order = sorted(range(len(stops)), key=lambda i: math.atan2(float(stops[i]["lat"]) - hlat, float(stops[i]["lng"]) - hlng))
    riders_sorted = sorted(riders, key=lambda r: -int(r["capacity_parcels"]))
    avg_cap = sum(int(r["capacity_parcels"]) for r in riders) / len(riders)
    per_wave_ms = max(300, int(time_limit_ms / MAX_TRIPS_PER_RIDER))

    routes: list[dict[str, Any]] = []
    dropped: list[str] = []
    for w in range(MAX_TRIPS_PER_RIDER):
        members = [stops[i] for i in order if wave_of[i] == w]
        if not members:
            continue
        wave_parcels = sum(int(s["parcel_count"]) for s in members)
        # Just enough riders to carry the wave, each bag about 85% full to leave slack for the slot.
        k = 1
        while k < len(riders_sorted) and (
            sum(int(r["capacity_parcels"]) for r in riders_sorted[:k]) < wave_parcels
            or wave_parcels / k > 0.85 * avg_cap
        ):
            k += 1
        for attempt in range(2):
            res, miss, _ = _solve_sector(
                hub, members, riders_sorted[:k], cost_params, weather, zone_penalties,
                use_rider_preferences, fairness_mode, blocked_pincode, per_wave_ms, 1, wave=w,
            )
            if not miss or k >= len(riders_sorted):
                break
            k = len(riders_sorted)  # a stop did not fit: give the wave the whole sector fleet
        for r in res:
            r["trip"] = w + 1
        routes.extend(res)
        dropped.extend(miss)
    return routes, dropped, shortfall


def _partition_sectors(
    hub: dict[str, Any],
    stops: list[dict[str, Any]],
    riders: list[dict[str, Any]],
    n_sectors: int,
) -> list[tuple[list[dict[str, Any]], list[dict[str, Any]]]]:
    """Balanced angular sector partitioning around hub by parcel demand."""
    hlat, hlng = float(hub["lat"]), float(hub["lng"])
    ranked = sorted(
        stops,
        key=lambda s: math.atan2(float(s["lat"]) - hlat, float(s["lng"]) - hlng),
    )
    total_parcels = max(sum(int(s["parcel_count"]) for s in ranked), 1)
    n_riders = len(riders)
    n_sectors = max(1, min(n_sectors, n_riders, len(ranked)))

    # Divide riders as evenly as possible
    rider_splits: list[list[dict[str, Any]]] = []
    q, rem = divmod(n_riders, n_sectors)
    cursor = 0
    for k in range(n_sectors):
        cnt = q + (1 if k < rem else 0)
        rider_splits.append(riders[cursor: cursor + cnt])
        cursor += cnt

    # Assign contiguous angular stops matching rider share of capacity
    total_cap = max(sum(r["capacity_parcels"] for r in riders), 1)
    sectors: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]] = []
    s_idx = 0
    cum_demand = 0.0
    cum_cap_target = 0.0
    for k, r_group in enumerate(rider_splits):
        group_stops: list[dict[str, Any]] = []
        cum_cap_target += (sum(r["capacity_parcels"] for r in r_group) / total_cap) * total_parcels
        while s_idx < len(ranked):
            is_last = k == n_sectors - 1
            nxt_demand = int(ranked[s_idx]["parcel_count"])
            if not is_last and group_stops and (cum_demand + nxt_demand * 0.5) > cum_cap_target:
                break
            group_stops.append(ranked[s_idx])
            cum_demand += nxt_demand
            s_idx += 1
        sectors.append((group_stops, r_group))
    return sectors


def _empty_result() -> dict[str, Any]:
    return {
        "routes": [],
        "dropped_stop_ids": [],
        "total_km": 0.0,
        "total_rider_hours": 0.0,
        "busy_rider_hours": 0.0,
        "trips_used": 0,
        "on_time_pct": 100.0,
        "active_riders": 0,
        "solve_ms": 0.0,
        "capacity_shortfall_parcels": 0,
        "plan": {"total_km": 0.0, "total_rider_hours": 0.0, "on_time_pct": 100.0},
        "fairness": {"gini_hours": 0.0, "max_hours": 0.0, "min_hours": 0.0, "spread_hours": 0.0},
    }


def _single_trip_fallback_trips(
    hub: dict[str, Any],
    stops: list[dict[str, Any]],
    riders: list[dict[str, Any]],
    weather: str,
    blocked_pincode: str | None,
) -> list[dict[str, Any]]:
    """Deterministic single-trip fallback so a failed sector never drops an order."""
    if not stops or not riders:
        return []
    nodes = [hub] + stops
    dist_km, dur_min = build_matrices(nodes, weather=weather, blocked_pincode=blocked_pincode)
    ordered_riders = sorted(riders, key=lambda r: (-int(r["capacity_parcels"]), str(r["rider_id"])))
    buckets: list[list[int]] = [[] for _ in ordered_riders]
    loads = [0] * len(ordered_riders)
    for i, s in enumerate(sorted(stops, key=lambda x: str(x.get("pincode", ""))), start=1):
        demand = int(s["parcel_count"])
        placed = False
        for r_idx, rider in enumerate(ordered_riders):
            if loads[r_idx] + demand <= int(rider["capacity_parcels"]):
                buckets[r_idx].append(i)
                loads[r_idx] += demand
                placed = True
                break
        if not placed:
            r_idx = int(np.argmin(loads))
            buckets[r_idx].append(i)
            loads[r_idx] += demand

    trips: list[dict[str, Any]] = []
    for r_idx, idxs in enumerate(buckets):
        if not idxs:
            continue
        rider = ordered_riders[r_idx]
        clock = 0.0
        r_km = 0.0
        curr = 0
        seq: list[dict[str, Any]] = []
        for j in idxs:
            s = stops[j - 1]
            r_km += float(dist_km[curr, j])
            clock += float(dur_min[curr, j])
            tw_s, tw_e = int(s.get("tw_start_min", 0)), int(s.get("tw_end_min", 540))
            seq.append({
                "id": s["stop_id"],
                "order_ids": s["order_ids"],
                "society_name": s.get("society_name", ""),
                "lat": s["lat"],
                "lng": s["lng"],
                "arrival_min": round(clock, 1),
                "wait_min": 0.0,
                "service_min": float(s.get("service_min", 3.4)),
                "tw_start_min": tw_s,
                "tw_end_min": tw_e,
                "parcel_count": int(s["parcel_count"]),
                "p_fail_avg": float(s.get("p_fail_avg", 0.15)),
                "on_time": on_time(clock, tw_s, tw_e, 0.0),
                "pincode": s.get("pincode"),
                "digipin": s.get("digipin", ""),
                "cluster_id": s.get("cluster_id"),
                "trip": 1,
            })
            clock += float(s.get("service_min", 3.4))
            curr = j
        r_km += float(dist_km[curr, 0])
        clock += float(dur_min[curr, 0])
        trips.append({
            "rider_id": rider["rider_id"],
            "rider_name": rider["name"],
            "vehicle_type": rider["vehicle_type"],
            "home_area": rider.get("home_area", ""),
            "trip": 1,
            "start_min": 0.0,
            "distance_km": round(r_km, 2),
            "duration_min": round(clock, 1),
            "duration_hours": round(clock / 60.0, 2),
            "busy_min": round(clock, 1),
            "idle_min": 0.0,
            "stops_count": len(seq),
            "parcels_count": sum(x["parcel_count"] for x in seq),
            "capacity_parcels": int(rider["capacity_parcels"]),
            "stops": seq,
        })
    return trips


def solve_vrptw(
    hub: dict[str, Any],
    stops: list[dict[str, Any]],
    riders: list[dict[str, Any]],
    cost_params: CostParams,
    weather: str = "clear",
    zone_penalties: dict[str, dict[str, Any]] | None = None,
    use_rider_preferences: bool = False,
    fairness_mode: bool = False,
    blocked_pincode: str | None = None,
    total_time_limit_ms: int = 1800,
    max_trips_per_rider: int = MAX_TRIPS_PER_RIDER,
    strategy: str = "waves",
) -> dict[str, Any]:
    """Solve the multi-rider, multi-trip VRPTW, partitioned across parallel sectors for <3s speed.

    `strategy="waves"` (default) plans the three dispatch waves and optimises each wave's
    trips; `strategy="full"` solves every wave of a rider in one model.

    Riders are paid per rostered shift (`CostParams.shift_hours`); `total_rider_hours` is
    the paid total and `busy_rider_hours` the time actually spent riding and serving.
    `max_trips_per_rider=1` models the "one load per rider" dispatch for comparison.
    The result carries `capacity_shortfall_parcels`: parcels that exceed the real fleet
    capacity when too many riders are missing (the plan is then a best effort).
    """
    t0 = time.perf_counter()
    if not stops or not riders:
        out = _empty_result()
        out["dropped_stop_ids"] = [s["stop_id"] for s in stops]
        return out
    trips_per_rider = max(1, min(int(max_trips_per_rider), MAX_TRIPS_PER_RIDER))
    sector_solver = _solve_wave_sector if strategy == "waves" else _solve_sector
    sector_args: tuple[Any, ...] = () if strategy == "waves" else (trips_per_rider,)

    # Partition when instance is large enough to benefit from parallel solving
    if len(stops) > 150 and len(riders) >= 8:
        n_sectors = 4 if len(riders) >= 16 else 2
        sectors = _partition_sectors(hub, stops, riders, n_sectors)
        # One solver per CPU core at most: more threads only fight for the interpreter
        # lock inside the cost callbacks. Sectors that do not fit in the first wave are
        # solved in later rounds, so the budget is split evenly between the rounds.
        workers = max(1, min(len(sectors), os.cpu_count() or 1))
        rounds = math.ceil(len(sectors) / workers)
        per_sector_ms = max(450, int(total_time_limit_ms * 0.9 / rounds))
        all_routes: list[dict[str, Any]] = []
        all_dropped: list[str] = []
        shortfall = 0
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [
                ex.submit(
                    sector_solver,
                    hub,
                    s_stops,
                    s_riders,
                    cost_params,
                    weather,
                    zone_penalties,
                    use_rider_preferences,
                    fairness_mode,
                    blocked_pincode,
                    per_sector_ms,
                    *sector_args,
                )
                for s_stops, s_riders in sectors
            ]
            for (s_stops, s_riders), f in zip(sectors, futs):
                try:
                    r_part, d_part, c_part = f.result()
                    all_routes.extend(r_part)
                    all_dropped.extend(d_part)
                    shortfall += c_part
                except Exception as exc:
                    logger.warning("Sector solve raised %s; falling back to single-trip plan", exc)
                    fb_trips = _single_trip_fallback_trips(hub, s_stops, s_riders, weather, blocked_pincode)
                    all_routes.extend(fb_trips)
                    served_fb = {st["id"] for t in fb_trips for st in t["stops"]}
                    all_dropped.extend(s["stop_id"] for s in s_stops if s["stop_id"] not in served_fb)
        # Safety net: if a sector returned no plan (or left any stop dropped), fall back
        # to a simple single-trip plan for those stops so no order is silently dropped.
        for s_stops, s_riders in sectors:
            ids = {s["stop_id"] for s in s_stops}
            dropped_in_sector = [s for s in s_stops if s["stop_id"] in all_dropped]
            if dropped_in_sector:
                if ids.issubset(set(all_dropped)):
                    try:
                        r_part, d_part, c_part = _solve_sector(
                            hub, s_stops, s_riders, cost_params, weather, zone_penalties,
                            use_rider_preferences, fairness_mode, blocked_pincode, per_sector_ms, 1, *sector_args[1:],
                        )
                        all_dropped = [d for d in all_dropped if d not in ids]
                        all_routes.extend(r_part)
                        all_dropped.extend(d_part)
                        shortfall += c_part
                    except Exception as exc:
                        logger.warning("Sector single-trip retry raised %s; using greedy fallback", exc)
                still_dropped = [s for s in s_stops if s["stop_id"] in all_dropped]
                if still_dropped:
                    fb_trips = _single_trip_fallback_trips(hub, still_dropped, s_riders, weather, blocked_pincode)
                    all_routes.extend(fb_trips)
                    served_fb = {st["id"] for t in fb_trips for st in t["stops"]}
                    all_dropped = [d for d in all_dropped if d not in served_fb]
    else:
        try:
            all_routes, all_dropped, shortfall = sector_solver(
                hub,
                stops,
                riders,
                cost_params,
                weather,
                zone_penalties,
                use_rider_preferences,
                fairness_mode,
                blocked_pincode,
                total_time_limit_ms,
                *sector_args,
            )
        except Exception as exc:
            logger.warning("Single-sector solve raised %s; falling back to single-trip plan", exc)
            all_routes = _single_trip_fallback_trips(hub, stops, riders, weather, blocked_pincode)
            served_fb = {st["id"] for t in all_routes for st in t["stops"]}
            all_dropped = [s["stop_id"] for s in stops if s["stop_id"] not in served_fb]
            shortfall = 0
        if all_dropped:
            remaining = [s for s in stops if s["stop_id"] in set(all_dropped)]
            fb_trips = _single_trip_fallback_trips(hub, remaining, riders, weather, blocked_pincode)
            all_routes.extend(fb_trips)
            served_fb = {st["id"] for t in fb_trips for st in t["stops"]}
            all_dropped = [d for d in all_dropped if d not in served_fb]

    def _plan_totals(routes: list[dict[str, Any]]) -> dict[str, float]:
        parcels = sum(s["parcel_count"] for r in routes for s in r["stops"])
        on_time_parcels = sum(s["parcel_count"] for r in routes for s in r["stops"] if s["on_time"])
        return {
            "total_km": round(sum(r["distance_km"] for r in routes), 2),
            "total_rider_hours": round(sum(float(r.get("duration_min", 0.0)) for r in routes) / 60.0, 2),
            "on_time_pct": round((on_time_parcels / max(parcels, 1)) * 100.0, 1),
        }

    # What the planner believes (its own travel model) vs what the city delivers.
    plan = _plan_totals(all_routes)
    measured = measure_routes(all_routes, hub, weather=weather, blocked_pincode=blocked_pincode)
    all_routes = merge_trips(measured["routes"], riders, cost_params.shift_hours)

    hours_list = sorted(r["duration_hours"] for r in all_routes)
    gini = 0.0
    if len(hours_list) > 1 and sum(hours_list) > 0:
        n = len(hours_list)
        cum = sum((i + 1) * h for i, h in enumerate(hours_list))
        gini = (2.0 * cum) / (n * sum(hours_list)) - (n + 1.0) / n

    solve_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "routes": sorted(all_routes, key=lambda r: r["rider_id"]),
        "dropped_stop_ids": all_dropped,
        "total_km": measured["total_km"],
        # Riders are paid per rostered shift, not per minute worked.
        "total_rider_hours": round(len(all_routes) * cost_params.shift_hours, 2),
        "busy_rider_hours": round(sum(r["busy_min"] for r in all_routes) / 60.0, 2),
        "trips_used": sum(r["trips_count"] for r in all_routes),
        "on_time_pct": measured["on_time_pct"],
        "active_riders": len(all_routes),
        "solve_ms": round(solve_ms, 1),
        "capacity_shortfall_parcels": shortfall,
        "plan": plan,
        "fairness": {
            "gini_hours": round(max(0.0, gini), 3),
            "max_hours": round(max(hours_list), 2) if hours_list else 0.0,
            "min_hours": round(min(hours_list), 2) if hours_list else 0.0,
            "spread_hours": round((max(hours_list) - min(hours_list)), 2) if hours_list else 0.0,
        },
    }
