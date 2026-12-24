"""Batch failed-delivery inference with calibrated probabilities & plain-language SHAP."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import shap

from ml.features import FEATURE_COLUMNS, format_shap_reason, orders_to_features
from ml.train import ARTIFACTS_DIR, apply_calibration, train_and_save


@lru_cache(maxsize=1)
def _load_bundle() -> tuple[Any, str, Any, shap.TreeExplainer]:
    model_path = ARTIFACTS_DIR / "model.joblib"
    if not model_path.exists():
        train_and_save()
    bundle = joblib.load(model_path)
    explainer = shap.TreeExplainer(bundle["model"])
    return bundle["model"], bundle["cal_method"], bundle["calibrator"], explainer


def load_metrics() -> dict[str, Any]:
    metrics_path = ARTIFACTS_DIR / "metrics.json"
    if not metrics_path.exists():
        return train_and_save()
    return json.loads(metrics_path.read_text())


def risk_bucket(p_fail: float) -> str:
    if p_fail >= 0.40:
        return "high"
    if p_fail >= 0.20:
        return "medium"
    return "low"


def predict_orders(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return calibrated failure probability, bucket, and top-3 SHAP reasons per order."""
    if not orders:
        return []
    model, cal_method, calibrator, explainer = _load_bundle()
    X = orders_to_features(orders)

    raw_probs = model.predict_proba(X)[:, 1]
    cal_probs = apply_calibration(raw_probs, cal_method, calibrator)

    sv = explainer.shap_values(X)
    if isinstance(sv, list):
        sv = sv[1]

    preds: list[dict[str, Any]] = []
    for i, order in enumerate(orders):
        p = round(float(cal_probs[i]), 4)
        row_sv = sv[i]
        # Rank positive risk-increasing contributions first; fall back to highest magnitude
        top_idx = np.argsort(row_sv)[::-1][:3]
        reasons: list[dict[str, Any]] = []
        for idx in top_idx:
            feat = FEATURE_COLUMNS[int(idx)]
            impact = float(row_sv[int(idx)])
            reasons.append({
                "feature": feat,
                "label": format_shap_reason(feat, float(X.iloc[i, int(idx)]), order),
                "impact": round(impact, 3),
                "direction": "increases_risk" if impact >= 0 else "reduces_risk",
            })

        preds.append({
            "order_id": order["order_id"],
            "p_fail": p,
            "risk_bucket": risk_bucket(p),
            "top_reasons": reasons,
            "reason_summary": " + ".join(r["label"] for r in reasons if r["impact"] > 0)[:140]
            or reasons[0]["label"],
        })
    return preds
