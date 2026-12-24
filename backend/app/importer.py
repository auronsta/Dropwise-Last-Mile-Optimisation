"""CSV order importer with template export, column-alias mapping & unmapped reporting."""

from __future__ import annotations

import csv
import io
import re
from typing import Any

import h3

from sim.digipin import LAT_MAX, LAT_MIN, LNG_MAX, LNG_MIN, encode as digipin_encode, format_digipin
from sim.generator import PINCODES

REQUIRED_COLUMNS: list[str] = [
    "order_id",
    "lat",
    "lng",
    "pincode",
    "slot_start",
    "slot_end",
    "cod_amount",
    "weight_gm",
    "phone_verified",
]

# Normalized alias -> canonical column name
COLUMN_ALIASES: dict[str, list[str]] = {
    "order_id": ["order_id", "orderid", "order_no", "order_number", "id", "awb", "waybill", "tracking_id", "shipment_id"],
    "lat": ["lat", "latitude", "drop_lat", "customer_lat", "geo_lat", "y"],
    "lng": ["lng", "lon", "long", "longitude", "drop_lng", "drop_lon", "customer_lng", "geo_lng", "x"],
    "pincode": ["pincode", "pin", "pin_code", "postal_code", "postcode", "zip", "zipcode", "area_code"],
    "slot_start": ["slot_start", "slot_from", "window_start", "tw_start", "start_time", "delivery_from", "from_time"],
    "slot_end": ["slot_end", "slot_to", "window_end", "tw_end", "end_time", "delivery_to", "to_time"],
    "cod_amount": ["cod_amount", "cod", "cod_amt", "cash_on_delivery", "amount_cod", "cod_value"],
    "weight_gm": ["weight_gm", "weight_g", "weight_grams", "weight", "wt_gm", "wt_g", "parcel_weight_gm", "weight_kg"],
    "phone_verified": ["phone_verified", "phone_ok", "verified_phone", "is_phone_verified", "phone_confirmed", "otp_verified"],
}

_LOOKUP: dict[str, str] = {
    alias: canon for canon, aliases in COLUMN_ALIASES.items() for alias in aliases
}

_PINCODE_MAP = {p["pincode"]: p for p in PINCODES}


def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_")


def map_headers(headers: list[str], mapping_override: dict[str, str] | None = None) -> tuple[dict[str, str], list[str], list[str]]:
    """Return (source_to_canonical, missing_required, unmapped_columns)."""
    override = mapping_override or {}
    mapped: dict[str, str] = {}
    used_canon: set[str] = set()
    unmapped: list[str] = []

    for h in headers:
        raw = h.strip()
        if not raw:
            continue
        if raw in override and override[raw] in REQUIRED_COLUMNS and override[raw] not in used_canon:
            canon = override[raw]
            mapped[raw] = canon
            used_canon.add(canon)
            continue
        canon = _LOOKUP.get(_norm_header(raw))
        if canon and canon not in used_canon:
            mapped[raw] = canon
            used_canon.add(canon)
        else:
            unmapped.append(raw)

    missing = [c for c in REQUIRED_COLUMNS if c not in used_canon]
    return mapped, missing, unmapped


def _parse_slot_min(val: str) -> int:
    """Parse 'HH:MM' (relative to 09:00 shift start) or integer minutes from 09:00."""
    s = val.strip()
    if ":" in s:
        parts = s.split(":")
        hh = int(parts[0])
        mm = int(parts[1])
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise ValueError(f"Invalid time '{val}'")
        return max(0, min(720, (hh - 9) * 60 + mm))
    mins = int(float(s))
    return max(0, min(720, mins))


def _parse_bool(val: str) -> bool:
    s = val.strip().lower()
    if s in ("true", "1", "yes", "y", "verified", "t"):
        return True
    if s in ("false", "0", "no", "n", "unverified", "f", ""):
        return False
    raise ValueError(f"Invalid boolean '{val}'")


def _slot_label(tw_start: int, tw_end: int) -> str:
    if tw_start >= 360:
        return "evening"
    if tw_start >= 180 and tw_end <= 420:
        return "afternoon"
    if tw_end <= 210:
        return "morning"
    return "any"


def generate_template_csv() -> str:
    """Return a downloadable CSV template with 3 Bengaluru example rows."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(REQUIRED_COLUMNS)
    writer.writerow(["IMP-0001", "12.9362", "77.6248", "560034", "09:00", "12:00", "0", "450", "true"])
    writer.writerow(["IMP-0002", "12.9125", "77.6442", "560102", "12:00", "15:00", "1299", "800", "false"])
    writer.writerow(["IMP-0003", "12.9448", "77.6378", "560047", "15:00", "18:00", "2450", "1200", "true"])
    return buf.getvalue()


def preview_csv(csv_text: str, mapping_override: dict[str, str] | None = None) -> dict[str, Any]:
    """Inspect headers, map variants, list every unmapped column, and validate sample rows."""
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    headers = list(reader.fieldnames or [])
    if not headers:
        return {
            "headers": [],
            "column_mapping": {},
            "missing_required": REQUIRED_COLUMNS,
            "unmapped_columns": [],
            "row_count": 0,
            "errors": ["CSV file is empty or missing header row."],
            "sample_rows": [],
        }

    mapped, missing, unmapped = map_headers(headers, mapping_override)
    rows = list(reader)
    errors: list[str] = []
    if missing:
        errors.append(f"Missing required columns: {', '.join(missing)}")

    sample_rows = []
    for row in rows[:5]:
        sample_rows.append({k.strip(): (v or "").strip() for k, v in row.items() if k})

    return {
        "headers": headers,
        "column_mapping": mapped,
        "missing_required": missing,
        "unmapped_columns": unmapped,
        "row_count": len(rows),
        "errors": errors,
        "sample_rows": sample_rows,
    }


def parse_csv_orders(
    csv_text: str,
    weather: str = "clear",
    mapping_override: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Validate and convert CSV rows into DropWise order dicts."""
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    headers = list(reader.fieldnames or [])
    if not headers:
        raise ValueError("CSV file is empty or missing header row.")

    mapped, missing, unmapped = map_headers(headers, mapping_override)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    canon_to_src = {canon: src for src, canon in mapped.items()}
    weight_is_kg = _norm_header(canon_to_src["weight_gm"]) == "weight_kg"

    orders: list[dict[str, Any]] = []
    errors: list[str] = []
    seen_ids: set[str] = set()

    for line_no, raw_row in enumerate(reader, start=2):
        def get(col: str) -> str:
            return (raw_row.get(canon_to_src[col]) or "").strip()

        try:
            oid = get("order_id")
            if not oid:
                raise ValueError("order_id is empty")
            if oid in seen_ids:
                raise ValueError(f"duplicate order_id '{oid}'")
            seen_ids.add(oid)

            lat = float(get("lat"))
            lng = float(get("lng"))
            if not (LAT_MIN <= lat <= LAT_MAX and LNG_MIN <= lng <= LNG_MAX):
                raise ValueError(f"coordinates ({lat}, {lng}) outside India bounds")

            pincode = get("pincode")
            if not pincode:
                raise ValueError("pincode is empty")

            tw_start = _parse_slot_min(get("slot_start"))
            tw_end = _parse_slot_min(get("slot_end"))
            if tw_end <= tw_start:
                tw_end = min(720, tw_start + 180)

            cod_amount = float(get("cod_amount") or 0.0)
            if cod_amount < 0:
                raise ValueError("cod_amount cannot be negative")

            raw_wt = float(get("weight_gm") or 0.0)
            if raw_wt <= 0:
                raise ValueError("weight_gm must be positive")
            weight_kg = round(raw_wt if weight_is_kg else raw_wt / 1000.0, 3)

            phone_verified = _parse_bool(get("phone_verified"))
        except Exception as exc:
            errors.append(f"Row {line_no}: {exc}")
            if len(errors) >= 20:
                break
            continue

        dpin_raw = digipin_encode(lat, lng, precision=10)
        pin_info = _PINCODE_MAP.get(pincode)
        area = pin_info["area"] if pin_info else f"Pincode {pincode}"
        base_fail = float(pin_info["base_fail"]) if pin_info else 0.16
        is_cod = cod_amount > 0
        slot = _slot_label(tw_start, tw_end)
        # Conservative proxy when historical address score is not in CSV
        addr_score = 0.82 if phone_verified else 0.55

        orders.append({
            "order_id": oid,
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "digipin": format_digipin(dpin_raw),
            "digipin_cell": dpin_raw[:8],
            "h3_cell": h3.latlng_to_cell(lat, lng, 9),
            "building_id": f"IND-{oid}",
            "society_name": f"Imported Stop ({area})",
            "is_society": False,
            "address_text": f"Imported {pincode} (DIGIPIN {format_digipin(dpin_raw)})",
            "address_type": "complete" if phone_verified else "partial",
            "address_quality_score": addr_score,
            "payment_mode": "COD" if is_cod else "PREPAID",
            "order_value_inr": round(cod_amount if is_cod else 500.0, 0),
            "cod_amount": round(cod_amount, 2),
            "weight_kg": weight_kg,
            "weight_gm": round(weight_kg * 1000.0, 1),
            "phone_verified": phone_verified,
            "time_window_slot": slot,
            "tw_start_min": tw_start,
            "tw_end_min": tw_end,
            "prior_failures": 0 if phone_verified else 1,
            "past_orders": 3,
            "pincode": pincode,
            "area": area,
            "pincode_fail_rate": base_fail,
            "weather": weather,
            "day_of_week": 2,
            "day_name": "Imported",
            "dispatch_hour": 9,
            "p_fail_true": base_fail,
            "failed": 0,
            "data_source": "imported",
        })

    if errors:
        raise ValueError("; ".join(errors[:5]))
    if not orders:
        raise ValueError("CSV contains no valid order rows.")

    meta = {
        "row_count": len(orders),
        "column_mapping": mapped,
        "unmapped_columns": unmapped,
        "weight_unit_converted_from_kg": weight_is_kg,
    }
    return orders, meta
