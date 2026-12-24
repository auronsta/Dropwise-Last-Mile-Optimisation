"""Shared feature extraction for ML training and inference (zero leakage)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

FEATURE_COLUMNS: list[str] = [
    "is_cod",
    "address_quality_score",
    "is_landmark_only",
    "is_partial_address",
    "prior_failures",
    "past_failure_rate",
    "is_evening_slot",
    "is_afternoon_slot",
    "is_morning_slot",
    "order_value_inr",
    "cod_x_high_value",
    "pincode_fail_rate",
    "weather_severity",
    "is_weekend",
    "is_society",
]

WEATHER_MAP = {"clear": 0, "rain": 1, "heavy_rain": 2}


def orders_to_features(orders: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert raw order dicts to numeric feature DataFrame using observable fields only."""
    rows: list[dict[str, float]] = []
    for o in orders:
        is_cod = 1.0 if o.get("payment_mode") == "COD" else 0.0
        addr_type = o.get("address_type", "partial")
        slot = o.get("time_window_slot", "any")
        val = float(o.get("order_value_inr", 500.0))
        pf = float(o.get("prior_failures", 0))
        past = max(float(o.get("past_orders", pf + 1)), 1.0)
        dow = int(o.get("day_of_week", 0))

        rows.append({
            "is_cod": is_cod,
            "address_quality_score": float(o.get("address_quality_score", 0.5)),
            "is_landmark_only": 1.0 if addr_type == "landmark_only" else 0.0,
            "is_partial_address": 1.0 if addr_type == "partial" else 0.0,
            "prior_failures": pf,
            "past_failure_rate": min(pf / past, 1.0),
            "is_evening_slot": 1.0 if slot == "evening" else 0.0,
            "is_afternoon_slot": 1.0 if slot == "afternoon" else 0.0,
            "is_morning_slot": 1.0 if slot == "morning" else 0.0,
            "order_value_inr": val,
            "cod_x_high_value": is_cod * val,
            "pincode_fail_rate": float(o.get("pincode_fail_rate", 0.16)),
            "weather_severity": float(WEATHER_MAP.get(o.get("weather", "clear"), 0)),
            "is_weekend": 1.0 if dow in (5, 6) else 0.0,
            "is_society": 1.0 if o.get("is_society", False) else 0.0,
        })
    return pd.DataFrame(rows, columns=FEATURE_COLUMNS)


def format_shap_reason(feature: str, value: float, order: dict[str, Any]) -> str:
    """Turn a SHAP feature contribution into concise plain language."""
    if feature == "is_cod":
        return "COD payment mode" if value >= 0.5 else "Prepaid order (lower risk)"
    if feature == "cod_x_high_value":
        val = int(round(order.get("order_value_inr", 0)))
        return f"High-value COD (₹{val:,})" if value >= 1500 else f"COD ticket ₹{val:,}"
    if feature == "order_value_inr":
        return f"Order value ₹{int(round(value)):,}"
    if feature == "is_landmark_only":
        return "Landmark-only address" if value >= 0.5 else "Structured street address"
    if feature == "is_partial_address":
        return "Incomplete address details" if value >= 0.5 else "Complete address line"
    if feature == "address_quality_score":
        pct = int(round(value * 100))
        return f"Low address quality ({pct}/100)" if value < 0.5 else f"Strong address quality ({pct}/100)"
    if feature == "prior_failures":
        n = int(round(value))
        return f"{n} prior failed deliver{'y' if n == 1 else 'ies'}" if n > 0 else "No prior failures"
    if feature == "past_failure_rate":
        return f"Customer fail history ({value * 100:.0f}%)"
    if feature == "is_evening_slot":
        return "Evening delivery slot (4–8 PM)" if value >= 0.5 else "Non-evening slot"
    if feature == "is_afternoon_slot":
        return "Afternoon delivery slot" if value >= 0.5 else "Non-afternoon slot"
    if feature == "is_morning_slot":
        return "Morning delivery slot" if value >= 0.5 else "Flexible window"
    if feature == "pincode_fail_rate":
        return f"High-friction pincode ({value * 100:.1f}% base)" if value >= 0.17 else f"Low-friction pincode ({value * 100:.1f}%)"
    if feature == "weather_severity":
        w = order.get("weather", "clear")
        return f"Weather disruption ({w.replace('_', ' ')})" if value > 0 else "Clear weather"
    if feature == "is_weekend":
        return "Weekend delivery" if value >= 0.5 else "Weekday delivery"
    if feature == "is_society":
        return "Gated society drop" if value >= 0.5 else "Independent house"
    return feature.replace("_", " ").capitalize()


def reliability_curve(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> list[dict[str, float]]:
    """Compute equal-width calibration curve bins for UI plotting."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    result: list[dict[str, float]] = []
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (y_prob >= lo) & (y_prob < hi if i < n_bins - 1 else y_prob <= hi)
        if mask.sum() == 0:
            continue
        result.append({
            "bin_center": round(float((lo + hi) / 2.0), 3),
            "mean_predicted": round(float(y_prob[mask].mean()), 4),
            "observed_rate": round(float(y_true[mask].mean()), 4),
            "count": int(mask.sum()),
        })
    return result
