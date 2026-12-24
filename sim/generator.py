"""Seeded synthetic last-mile delivery dataset generator for Bengaluru."""

from __future__ import annotations

import math
from typing import Any

import h3
import numpy as np

from sim.digipin import encode as digipin_encode, format_digipin

HUB = {
    "id": "HUB-BLR-KRM",
    "name": "Koramangala Micro-Hub",
    "lat": 12.9352,
    "lng": 77.6245,
    "pincode": "560034",
}

# Pincode base characteristics (realistic relative failure friction)
PINCODES: list[dict[str, Any]] = [
    {"pincode": "560034", "area": "Koramangala", "lat": 12.9345, "lng": 77.6230, "base_fail": 0.14},
    {"pincode": "560095", "area": "Koramangala 6th Blk", "lat": 12.9408, "lng": 77.6195, "base_fail": 0.16},
    {"pincode": "560102", "area": "HSR Layout", "lat": 12.9121, "lng": 77.6446, "base_fail": 0.15},
    {"pincode": "560038", "area": "Indiranagar", "lat": 12.9719, "lng": 77.6412, "base_fail": 0.13},
    {"pincode": "560047", "area": "Vivek Nagar / Ejipura", "lat": 12.9450, "lng": 77.6380, "base_fail": 0.23},
    {"pincode": "560068", "area": "BTM Layout / Madiwala", "lat": 12.9166, "lng": 77.6101, "base_fail": 0.21},
    {"pincode": "560103", "area": "Bellandur", "lat": 12.9279, "lng": 77.6701, "base_fail": 0.18},
]

# 28 residential societies + 7 market clusters for realistic stop consolidation
SOCIETIES: list[dict[str, Any]] = [
    # Koramangala 560034 / 560095
    {"id": "SOC-01", "name": "Prestige Acropolis", "pin": 0, "dlat": 0.0020, "dlng": -0.0090, "wt": 3.0, "kind": "society"},
    {"id": "SOC-02", "name": "Raheja Residency", "pin": 0, "dlat": -0.0035, "dlng": 0.0035, "wt": 2.8, "kind": "society"},
    {"id": "SOC-03", "name": "Mantri Classic", "pin": 0, "dlat": 0.0010, "dlng": -0.0030, "wt": 2.4, "kind": "society"},
    {"id": "SOC-04", "name": "Sterling Terraces", "pin": 1, "dlat": 0.0025, "dlng": 0.0018, "wt": 2.3, "kind": "society"},
    {"id": "SOC-05", "name": "National Games Village", "pin": 1, "dlat": 0.0040, "dlng": 0.0065, "wt": 3.2, "kind": "society"},
    {"id": "MKT-01", "name": "Forum Mall Commercial", "pin": 0, "dlat": -0.0005, "dlng": -0.0110, "wt": 2.0, "kind": "market"},
    # HSR Layout 560102
    {"id": "SOC-06", "name": "Salarpuria Sattva Greenage", "pin": 2, "dlat": -0.0055, "dlng": -0.0040, "wt": 3.5, "kind": "society"},
    {"id": "SOC-07", "name": "Sobha Daffodil", "pin": 2, "dlat": 0.0038, "dlng": 0.0060, "wt": 2.8, "kind": "society"},
    {"id": "SOC-08", "name": "Purva Vantage", "pin": 2, "dlat": 0.0062, "dlng": 0.0022, "wt": 2.6, "kind": "society"},
    {"id": "SOC-09", "name": "Brigade Lakefront East", "pin": 2, "dlat": -0.0022, "dlng": 0.0075, "wt": 2.4, "kind": "society"},
    {"id": "SOC-10", "name": "HSR Sector 2 Enclave", "pin": 2, "dlat": -0.0030, "dlng": -0.0085, "wt": 2.1, "kind": "society"},
    {"id": "MKT-02", "name": "27th Main HSR Market", "pin": 2, "dlat": 0.0012, "dlng": 0.0010, "wt": 2.2, "kind": "market"},
    # Indiranagar 560038
    {"id": "SOC-11", "name": "Embassy Golf Views", "pin": 3, "dlat": -0.0075, "dlng": 0.0045, "wt": 3.0, "kind": "society"},
    {"id": "SOC-12", "name": "Sterling Residency", "pin": 3, "dlat": 0.0045, "dlng": -0.0038, "wt": 2.4, "kind": "society"},
    {"id": "SOC-13", "name": "Gopalan Millennium", "pin": 3, "dlat": 0.0068, "dlng": 0.0032, "wt": 2.2, "kind": "society"},
    {"id": "SOC-14", "name": "HAL 2nd Stage Flats", "pin": 3, "dlat": -0.0025, "dlng": -0.0055, "wt": 2.1, "kind": "society"},
    {"id": "MKT-03", "name": "100 Feet Road Retail", "pin": 3, "dlat": 0.0005, "dlng": 0.0002, "wt": 2.3, "kind": "market"},
    # Vivek Nagar / Ejipura 560047
    {"id": "SOC-15", "name": "Ejipura Corner Apts", "pin": 4, "dlat": -0.0035, "dlng": -0.0060, "wt": 2.5, "kind": "society"},
    {"id": "SOC-16", "name": "Neelasandra Heights", "pin": 4, "dlat": 0.0040, "dlng": -0.0045, "wt": 2.2, "kind": "society"},
    {"id": "SOC-17", "name": "Vivek Nagar Officers Qtrs", "pin": 4, "dlat": 0.0055, "dlng": 0.0030, "wt": 2.0, "kind": "society"},
    {"id": "MKT-04", "name": "Ejipura Main Bazaar", "pin": 4, "dlat": -0.0010, "dlng": -0.0020, "wt": 2.4, "kind": "market"},
    # BTM / Madiwala 560068
    {"id": "SOC-18", "name": "Mantri Elegance", "pin": 5, "dlat": 0.0042, "dlng": 0.0052, "wt": 2.9, "kind": "society"},
    {"id": "SOC-19", "name": "BTM 2nd Stage Towers", "pin": 5, "dlat": -0.0030, "dlng": -0.0048, "wt": 2.5, "kind": "society"},
    {"id": "SOC-20", "name": "Madiwala Lake Apts", "pin": 5, "dlat": 0.0060, "dlng": 0.0085, "wt": 2.4, "kind": "society"},
    {"id": "SOC-21", "name": "Tavarekere Residency", "pin": 5, "dlat": 0.0092, "dlng": -0.0015, "wt": 2.0, "kind": "society"},
    {"id": "MKT-05", "name": "Madiwala Market Hub", "pin": 5, "dlat": 0.0025, "dlng": 0.0095, "wt": 2.3, "kind": "market"},
    # Bellandur 560103
    {"id": "SOC-22", "name": "Sobha Jasmine", "pin": 6, "dlat": 0.0055, "dlng": 0.0065, "wt": 3.4, "kind": "society"},
    {"id": "SOC-23", "name": "Prestige Ferns Residency", "pin": 6, "dlat": -0.0060, "dlng": -0.0070, "wt": 3.1, "kind": "society"},
    {"id": "SOC-24", "name": "Adarsh Palm Retreat", "pin": 6, "dlat": 0.0020, "dlng": 0.0110, "wt": 3.3, "kind": "society"},
    {"id": "SOC-25", "name": "Mantri Espana", "pin": 6, "dlat": -0.0025, "dlng": -0.0025, "wt": 2.7, "kind": "society"},
    {"id": "SOC-26", "name": "EcoSpace Tech Park", "pin": 6, "dlat": 0.0005, "dlng": 0.0050, "wt": 2.6, "kind": "market"},
    {"id": "MKT-06", "name": "Bellandur Central Plaza", "pin": 6, "dlat": -0.0015, "dlng": 0.0018, "wt": 2.0, "kind": "market"},
    # Extra mid-density infill
    {"id": "SOC-27", "name": "SNN Raj Serenity", "pin": 2, "dlat": -0.0085, "dlng": 0.0015, "wt": 2.3, "kind": "society"},
    {"id": "SOC-28", "name": "Domlur Embassy Crest", "pin": 3, "dlat": -0.0095, "dlng": -0.0025, "wt": 2.4, "kind": "society"},
    {"id": "MKT-07", "name": "Koramangala 80ft Rd", "pin": 1, "dlat": 0.0010, "dlng": 0.0040, "wt": 1.9, "kind": "market"},
]

LANDMARKS = [
    "Near Big Bazaar signal",
    "Opposite water tank",
    "Behind Ganesha temple",
    "Next to HP petrol bunk",
    "Near bus stop circle",
    "Opposite old medical shop",
    "Beside Chai Point lane",
    "Near Metro pillar 42",
]

# Time windows expressed as minutes from 09:00 shift start (0..540 = 09:00..18:00; evening extends to 660 = 20:00)
TIME_SLOTS = {
    "morning": (0, 180),     # 09:00 - 12:00
    "afternoon": (180, 360), # 12:00 - 15:00
    "evening": (360, 540),   # 15:00 - 18:00
    "any": (0, 540),         # 09:00 - 18:00
}

WEATHER_LOGIT = {"clear": 0.0, "rain": 0.35, "heavy_rain": 0.72}
WEATHER_SPEED_MULT = {"clear": 1.0, "rain": 1.24, "heavy_rain": 1.48}

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(min(x, 20.0), -20.0)))


def causal_failure_prob(
    *,
    is_cod: bool,
    address_quality_score: float,
    address_type: str,
    prior_failures: int,
    time_window_slot: str,
    pincode_fail_rate: float,
    order_value_inr: float,
    weather: str,
    day_of_week: int,
    noise: float = 0.0,
) -> float:
    """Causal logistic model creating real learnable signal for LightGBM."""
    # Base intercept calibrated to ~14-18% average failure rate on clear days, ~20-25% on rain
    logit = -3.05
    logit += 0.85 if is_cod else -0.25
    logit += 1.05 * (1.0 - address_quality_score)
    if address_type == "landmark_only":
        logit += 0.35
    logit += 0.62 * min(prior_failures, 4)
    if time_window_slot == "evening":
        logit += 0.48
    elif time_window_slot == "morning":
        logit += 0.12
    elif time_window_slot == "afternoon":
        logit += 0.22
    # High-value COD causes doorstep refusal/cash-readiness failures
    if is_cod and order_value_inr >= 2500:
        logit += 0.34
    elif is_cod and order_value_inr >= 1500:
        logit += 0.16
    logit += 4.2 * (pincode_fail_rate - 0.16)
    logit += WEATHER_LOGIT.get(weather, 0.0)
    if day_of_week in (5, 6):  # Weekend slight bump (people out)
        logit += 0.18
    logit += noise
    return _sigmoid(logit)


def generate_day(
    seed: int = 42,
    n_orders: int = 1000,
    n_riders: int = 28,
    weather: str | None = None,
    day_of_week: int | None = None,
    cod_share_override: float | None = None,
    fail_rate_multiplier: float = 1.0,
    id_prefix: str = "ORD",
) -> dict[str, Any]:
    """Generate one deterministic Bengaluru delivery day (hub, riders, orders)."""
    rng = np.random.default_rng(seed)

    if weather is None:
        weather = str(rng.choice(["clear", "rain", "heavy_rain"], p=[0.70, 0.22, 0.08]))
    if day_of_week is None:
        day_of_week = int(rng.integers(0, 7))

    soc_weights = np.array([s["wt"] for s in SOCIETIES], dtype=float)
    soc_weights /= soc_weights.sum()

    # ~72% of orders go to known societies/markets (enabling realistic consolidation), 28% independent houses
    orders: list[dict[str, Any]] = []
    for i in range(n_orders):
        clustered = bool(rng.random() < 0.72)
        if clustered:
            soc = SOCIETIES[int(rng.choice(len(SOCIETIES), p=soc_weights))]
            pin = PINCODES[soc["pin"]]
            base_lat = pin["lat"] + soc["dlat"]
            base_lng = pin["lng"] + soc["dlng"]
            # Tight jitter inside society campus (~15-35m)
            lat = base_lat + float(rng.normal(0.0, 0.00018))
            lng = base_lng + float(rng.normal(0.0, 0.00018))
            building_id = soc["id"]
            society_name = soc["name"]
            is_society = soc["kind"] == "society"
        else:
            pin = PINCODES[int(rng.integers(0, len(PINCODES)))]
            lat = pin["lat"] + float(rng.normal(0.0, 0.0085))
            lng = pin["lng"] + float(rng.normal(0.0, 0.0085))
            building_id = f"IND-{i:04d}"
            society_name = f"Independent House ({pin['area']})"
            is_society = False

        # Clamp inside Bangalore micro-hub bounding box
        lat = round(float(np.clip(lat, 12.895, 12.990)), 6)
        lng = round(float(np.clip(lng, 77.590, 77.695)), 6)

        dpin_raw = digipin_encode(lat, lng, precision=10)
        dpin_cell = dpin_raw[:8]  # ~60m grid cell for consolidation
        h3_cell = h3.latlng_to_cell(lat, lng, 9)

        # Pincode-conditioned COD share (higher friction pincodes tilt slightly COD)
        base_cod = 0.44 if pin["base_fail"] < 0.17 else 0.56
        if cod_share_override is not None:
            base_cod = float(np.clip(cod_share_override, 0.05, 0.95))
        payment_mode = "COD" if rng.random() < base_cod else "PREPAID"
        is_cod = payment_mode == "COD"

        # Address quality: societies usually complete; independent houses often landmark-only
        if clustered:
            addr_type = str(rng.choice(["complete", "partial", "landmark_only"], p=[0.66, 0.24, 0.10]))
        else:
            addr_type = str(rng.choice(["complete", "partial", "landmark_only"], p=[0.28, 0.36, 0.36]))

        if addr_type == "complete":
            addr_score = float(np.clip(rng.normal(0.88, 0.07), 0.70, 0.99))
            flat = f"{rng.choice(['A','B','C','D'])}-{int(rng.integers(101, 1408))}"
            addr_text = f"Flat {flat}, {society_name}, {pin['area']}, Bengaluru {pin['pincode']}"
            if not clustered:
                addr_text = f"#{int(rng.integers(12, 480))}, {int(rng.integers(1, 18))}th Cross, {pin['area']}, Bengaluru {pin['pincode']}"
        elif addr_type == "partial":
            addr_score = float(np.clip(rng.normal(0.56, 0.10), 0.35, 0.74))
            lm = str(rng.choice(LANDMARKS))
            addr_text = f"{society_name}, {lm}, {pin['area']} {pin['pincode']}"
        else:
            addr_score = float(np.clip(rng.normal(0.24, 0.09), 0.05, 0.42))
            lm = str(rng.choice(LANDMARKS))
            addr_text = f"{lm}, {pin['area']}, Bengaluru {pin['pincode']}"

        # Order value (log-normal ₹180 - ₹6500)
        order_value = round(float(np.clip(rng.lognormal(mean=6.65, sigma=0.72), 180.0, 6500.0)), 0)
        weight_kg = round(float(np.clip(rng.lognormal(mean=0.1, sigma=0.55), 0.2, 8.5)), 2)

        slot = str(rng.choice(["morning", "afternoon", "evening", "any"], p=[0.22, 0.20, 0.30, 0.28]))
        tw_start, tw_end = TIME_SLOTS[slot]

        # Prior failures correlate with poor pincodes and COD
        lam = 0.22 + (0.28 if is_cod else 0.0) + (0.25 if addr_type == "landmark_only" else 0.0) + (pin["base_fail"] - 0.14) * 2.0
        prior_failures = int(np.clip(rng.poisson(max(lam, 0.08)), 0, 5))
        past_orders = int(prior_failures + rng.integers(1, 14))
        dispatch_hour = int(rng.choice([9, 10, 11], p=[0.55, 0.30, 0.15]))

        # Observable pincode failure rate (noisy empirical estimate around true rate)
        pin_fail_rate = round(float(np.clip(pin["base_fail"] + rng.normal(0.0, 0.012), 0.06, 0.40)), 4)

        noise = float(rng.normal(0.0, 0.35))
        p_true = causal_failure_prob(
            is_cod=is_cod,
            address_quality_score=addr_score,
            address_type=addr_type,
            prior_failures=prior_failures,
            time_window_slot=slot,
            pincode_fail_rate=pin["base_fail"],
            order_value_inr=order_value,
            weather=weather,
            day_of_week=day_of_week,
            noise=noise,
        )
        p_true = float(np.clip(p_true * fail_rate_multiplier, 0.02, 0.96))
        failed = int(rng.random() < p_true)

        orders.append({
            "order_id": f"{id_prefix}-{seed}-{i+1:04d}",
            "lat": lat,
            "lng": lng,
            "digipin": format_digipin(dpin_raw),
            "digipin_cell": dpin_cell,
            "h3_cell": h3_cell,
            "building_id": building_id,
            "society_name": society_name,
            "is_society": is_society,
            "address_text": addr_text,
            "address_type": addr_type,
            "address_quality_score": round(addr_score, 3),
            "payment_mode": payment_mode,
            "order_value_inr": order_value,
            "weight_kg": weight_kg,
            "time_window_slot": slot,
            "tw_start_min": tw_start,
            "tw_end_min": tw_end,
            "prior_failures": prior_failures,
            "past_orders": past_orders,
            "pincode": pin["pincode"],
            "area": pin["area"],
            "pincode_fail_rate": pin_fail_rate,
            "weather": weather,
            "day_of_week": day_of_week,
            "day_name": DAYS[day_of_week],
            "dispatch_hour": dispatch_hour,
            "p_fail_true": round(p_true, 4),
            "failed": failed,
        })

    # Riders evenly spread across EV/petrol 2W with realistic Bengaluru capacities
    riders: list[dict[str, Any]] = []
    for r in range(n_riders):
        home_pin = PINCODES[r % len(PINCODES)]
        vehicle = "EV" if r % 2 == 0 else "petrol_2w"
        capacity = int(rng.integers(46, 62))
        riders.append({
            "rider_id": f"RDR-{r+1:02d}",
            "name": f"Rider {r+1:02d}",
            "vehicle_type": vehicle,
            "capacity_parcels": capacity,
            "shift_start_min": 0,
            "shift_end_min": 540,  # 9-hour shift (09:00 - 18:00)
            "home_pincode": home_pin["pincode"],
            "home_area": home_pin["area"],
            "max_km": 95.0,
        })

    return {
        "seed": seed,
        "weather": weather,
        "day_of_week": day_of_week,
        "day_name": DAYS[day_of_week],
        "hub": HUB,
        "orders": orders,
        "riders": riders,
    }
