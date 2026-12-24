"""Unit tests for DIGIPIN + H3/DBSCAN order consolidation invariants."""

from backend.app.opt.consolidate import consolidate_orders
from sim.digipin import decode_center, encode, format_digipin
from sim.generator import generate_day


def test_digipin_roundtrip_bengaluru():
    lat, lng = 12.9352, 77.6245
    code = encode(lat, lng, precision=10)
    assert len(code) == 10
    assert format_digipin(code).count("-") == 2
    clat, clng = decode_center(code)
    assert abs(clat - lat) < 0.0005
    assert abs(clng - lng) < 0.0005


def test_consolidation_preserves_every_order():
    day = generate_day(seed=42, n_orders=400, n_riders=16)
    orders = day["orders"]
    res = consolidate_orders(orders)
    stops = res["stops"]
    summary = res["summary"]

    # Zero dropped or duplicated orders
    all_ids = [oid for s in stops for oid in s["order_ids"]]
    assert len(all_ids) == len(orders)
    assert set(all_ids) == {o["order_id"] for o in orders}

    # Sum of parcel counts matches total orders
    assert sum(s["parcel_count"] for s in stops) == len(orders)

    # Consolidation reduces stop count meaningfully on clustered urban data
    assert summary["stops_after"] < summary["stops_before"]
    assert summary["stops_reduced_pct"] > 20.0
    assert summary["multi_order_stops"] > 0
