"""Address Intelligence: score completeness/ambiguity/geocode & suggest DIGIPIN fix."""

from __future__ import annotations

from typing import Any

from ml.predict import predict_orders
from sim.digipin import decode_center, encode as digipin_encode, format_digipin


def score_address(order: dict[str, Any]) -> dict[str, Any]:
    """Compute interpretable sub-scores for an order address."""
    base = float(order.get("address_quality_score", 0.5))
    atype = order.get("address_type", "partial")
    is_soc = bool(order.get("is_society", False))

    if atype == "complete":
        completeness = min(0.99, base + 0.05)
        ambiguity = max(0.04, 0.16 - base * 0.12)
        geocode_conf = min(0.98, 0.84 + (0.09 if is_soc else 0.02))
    elif atype == "partial":
        completeness = base
        ambiguity = 0.42
        geocode_conf = 0.71 if is_soc else 0.62
    else:
        completeness = base
        ambiguity = 0.78
        geocode_conf = 0.48

    issues: list[str] = []
    if completeness < 0.60:
        issues.append("Missing flat/door or building number")
    if ambiguity > 0.40:
        issues.append("Relies on ambiguous landmark reference")
    if geocode_conf < 0.75:
        issues.append("Low geocode confidence (>50 m drift risk)")

    return {
        "order_id": order["order_id"],
        "overall_score": round(base, 3),
        "completeness": round(completeness, 3),
        "landmark_ambiguity": round(ambiguity, 3),
        "geocode_confidence": round(geocode_conf, 3),
        "needs_correction": base < 0.65,
        "issues": issues,
    }


def suggest_digipin_correction(order: dict[str, Any]) -> dict[str, Any]:
    """Propose DIGIPIN-anchored correction and compute predicted failure risk reduction."""
    current_score = score_address(order)
    current_pred = predict_orders([order])[0]

    snapped_code = digipin_encode(float(order["lat"]), float(order["lng"]), precision=10)
    snapped_lat, snapped_lng = decode_center(snapped_code)
    formatted = format_digipin(snapped_code)

    suggested_text = (
        f"[DIGIPIN {formatted}] {order.get('society_name', 'Verified Pin')}, "
        f"Door/Flat Confirmed, {order.get('area', '')}, Bengaluru {order.get('pincode', '')}"
    )

    # Simulate feature improvement after customer confirms DIGIPIN + unit number
    corrected = dict(order)
    corrected["address_type"] = "complete"
    corrected["address_quality_score"] = max(float(order.get("address_quality_score", 0.5)), 0.90)
    corrected["address_text"] = suggested_text
    corrected_pred = predict_orders([corrected])[0]
    corrected_score = score_address(corrected)

    delta = round(current_pred["p_fail"] - corrected_pred["p_fail"], 4)
    return {
        "order_id": order["order_id"],
        "current": {
            "address_text": order["address_text"],
            "digipin": order["digipin"],
            "p_fail": current_pred["p_fail"],
            "scores": current_score,
        },
        "suggested": {
            "address_text": suggested_text,
            "digipin": formatted,
            "snapped_lat": round(snapped_lat, 6),
            "snapped_lng": round(snapped_lng, 6),
            "p_fail": corrected_pred["p_fail"],
            "scores": corrected_score,
        },
        "risk_reduction_abs": delta,
        "risk_reduction_pct": round((delta / max(current_pred["p_fail"], 1e-4)) * 100.0, 1),
    }
