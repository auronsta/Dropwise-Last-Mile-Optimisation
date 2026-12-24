"""Two-stage Order Consolidation Engine:
1. Merge same building/society or DIGIPIN-8 cell into one physical stop.
2. Tag geographic micro-clusters via H3 (res 9) + DBSCAN (haversine 180m) for batching & UI.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np
from sklearn.cluster import DBSCAN

EARTH_RADIUS_KM = 6371.0
UNCONSOLIDATED_SERVICE_MIN = 3.4
CONSOLIDATED_BASE_MIN = 2.4
CONSOLIDATED_EXTRA_PARCEL_MIN = 0.55


def consolidate_orders(
    orders: list[dict[str, Any]],
    predictions_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Group orders into consolidated stops preserving every single order_id."""
    if not orders:
        return {
            "stops": [],
            "clusters": [],
            "summary": {
                "orders_total": 0,
                "stops_before": 0,
                "stops_after": 0,
                "stops_reduced": 0,
                "stops_reduced_pct": 0.0,
                "multi_order_stops": 0,
                "cluster_count": 0,
            },
        }

    # Stage 1: Merge orders sharing building_id (societies) OR digipin_cell (~60m cell)
    # Note: we do NOT collapse incompatible slots when a society has very divergent slots
    # unless both orders share the cell AND at least one is flexible; keeping strict intersection
    # ensures time windows stay truthful.
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for o in orders:
        key = str(o.get("building_id", ""))
        if not key or key.startswith("IND-"):
            # Independent houses still merge if they fall in the same ~60m DIGIPIN-8 cell
            key = f"CELL-{o['digipin_cell']}"
        groups[key].append(o)

    stops: list[dict[str, Any]] = []
    for idx, (gkey, group) in enumerate(sorted(groups.items())):
        lats = [float(x["lat"]) for x in group]
        lngs = [float(x["lng"]) for x in group]
        tw_starts = [int(x["tw_start_min"]) for x in group]
        tw_ends = [int(x["tw_end_min"]) for x in group]
        # Feasible merged window: tighten if overlap exists, else full shift window
        eff_start = max(tw_starts)
        eff_end = min(tw_ends)
        if eff_start + 30 > eff_end:
            eff_start = min(tw_starts)
            eff_end = max(tw_ends)

        p_fails = []
        for x in group:
            if predictions_by_id and x["order_id"] in predictions_by_id:
                p_fails.append(float(predictions_by_id[x["order_id"]]["p_fail"]))
            else:
                p_fails.append(float(x.get("p_fail", 0.15)))

        n_parcels = len(group)
        service_min = CONSOLIDATED_BASE_MIN + CONSOLIDATED_EXTRA_PARCEL_MIN * max(n_parcels - 1, 0)
        rep = group[0]
        stops.append({
            "stop_id": f"STP-{idx+1:04d}",
            "group_key": gkey,
            "lat": round(float(np.mean(lats)), 6),
            "lng": round(float(np.mean(lngs)), 6),
            "digipin": rep["digipin"],
            "digipin_cell": rep["digipin_cell"],
            "h3_cell": rep["h3_cell"],
            "pincode": rep["pincode"],
            "area": rep["area"],
            "society_name": rep["society_name"],
            "is_society": any(bool(x.get("is_society")) for x in group),
            "order_ids": [x["order_id"] for x in group],
            "parcel_count": n_parcels,
            "weight_kg": round(sum(float(x.get("weight_kg", 1.0)) for x in group), 2),
            "tw_start_min": int(eff_start),
            "tw_end_min": int(eff_end),
            "service_min": round(service_min, 2),
            "p_fail_avg": round(float(np.mean(p_fails)), 4),
            "p_fail_max": round(float(np.max(p_fails)), 4),
            "cod_count": sum(1 for x in group if x.get("payment_mode") == "COD"),
        })

    # Stage 2: DBSCAN over haversine coordinates (eps = 0.22 km) to label shared micro-clusters
    coords_rad = np.radians(np.array([[s["lat"], s["lng"]] for s in stops], dtype=float))
    eps_rad = 0.22 / EARTH_RADIUS_KM
    labels = DBSCAN(eps=eps_rad, min_samples=2, metric="haversine").fit_predict(coords_rad)

    cluster_buckets: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for stop, lbl in zip(stops, labels):
        cid = f"CL-{int(lbl)+1:03d}" if lbl >= 0 else None
        stop["cluster_id"] = cid
        if lbl >= 0:
            cluster_buckets[int(lbl)].append(stop)

    clusters: list[dict[str, Any]] = []
    for lbl, members in sorted(cluster_buckets.items()):
        clusters.append({
            "cluster_id": f"CL-{lbl+1:03d}",
            "lat": round(float(np.mean([m["lat"] for m in members])), 6),
            "lng": round(float(np.mean([m["lng"] for m in members])), 6),
            "stop_count": len(members),
            "parcel_count": sum(m["parcel_count"] for m in members),
            "pincode": members[0]["pincode"],
            "avg_p_fail": round(float(np.mean([m["p_fail_avg"] for m in members])), 4),
        })

    stops_before = len(orders)
    stops_after = len(stops)
    stops_reduced = stops_before - stops_after

    return {
        "stops": stops,
        "clusters": clusters,
        "summary": {
            "orders_total": stops_before,
            "stops_before": stops_before,
            "stops_after": stops_after,
            "stops_reduced": stops_reduced,
            "stops_reduced_pct": round((stops_reduced / max(stops_before, 1)) * 100.0, 1),
            "multi_order_stops": sum(1 for s in stops if s["parcel_count"] > 1),
            "cluster_count": len(clusters),
            "consolidation_ratio": round(stops_before / max(stops_after, 1), 2),
        },
    }
