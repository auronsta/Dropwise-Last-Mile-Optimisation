"""Train LightGBM failed-delivery predictor with strict day-grouped holdout & calibration.

Run: python -m ml.train
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import lightgbm as lgb
import numpy as np
import shap
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from ml.features import FEATURE_COLUMNS, orders_to_features, reliability_curve
from sim.generator import generate_day

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"


def _collect_days(seeds: list[int], n_orders: int = 1000) -> tuple[Any, np.ndarray]:
    all_orders: list[dict[str, Any]] = []
    for s in seeds:
        day = generate_day(seed=s, n_orders=n_orders, n_riders=28)
        all_orders.extend(day["orders"])
    X = orders_to_features(all_orders)
    y = np.array([o["failed"] for o in all_orders], dtype=int)
    return X, y


def _fit_best_calibrator(raw_cal: np.ndarray, y_cal: np.ndarray) -> tuple[str, Any]:
    """Compare Platt scaling (sigmoid) vs Isotonic on held-out calibration days."""
    logit_cal = np.log(np.clip(raw_cal, 1e-5, 1 - 1e-5) / np.clip(1 - raw_cal, 1e-5, 1 - 1e-5)).reshape(-1, 1)
    platt = LogisticRegression(C=1.0)
    platt.fit(logit_cal, y_cal)
    p_platt = platt.predict_proba(logit_cal)[:, 1]
    b_platt = brier_score_loss(y_cal, p_platt)

    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.01, y_max=0.98)
    iso.fit(raw_cal, y_cal)
    p_iso = iso.predict(raw_cal)
    b_iso = brier_score_loss(y_cal, p_iso)

    if b_platt <= b_iso:
        return "platt", platt
    return "isotonic", iso


def apply_calibration(raw_probs: np.ndarray, method: str, calibrator: Any) -> np.ndarray:
    if method == "platt":
        logits = np.log(np.clip(raw_probs, 1e-5, 1 - 1e-5) / np.clip(1 - raw_probs, 1e-5, 1 - 1e-5)).reshape(-1, 1)
        return np.clip(calibrator.predict_proba(logits)[:, 1], 0.01, 0.98)
    return np.clip(calibrator.predict(raw_probs), 0.01, 0.98)


def train_and_save() -> dict[str, Any]:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    # Strict day-grouped split: no overlap with demo seed 42 or MC seeds 500..506
    X_train, y_train = _collect_days(list(range(1001, 1011)), n_orders=1000)   # 10,000 rows
    X_cal, y_cal = _collect_days([1501, 1502, 1503], n_orders=1000)           # 3,000 rows
    X_test, y_test = _collect_days([2001, 2002, 2003], n_orders=1000)         # 3,000 rows

    model = lgb.LGBMClassifier(
        n_estimators=220,
        learning_rate=0.045,
        num_leaves=23,
        min_child_samples=40,
        subsample=0.85,
        colsample_bytree=0.85,
        reg_alpha=0.5,
        reg_lambda=1.5,
        random_state=42,
        verbose=-1,
    )
    model.fit(
        X_train,
        y_train,
        eval_set=[(X_cal, y_cal)],
        callbacks=[lgb.early_stopping(stopping_rounds=25, verbose=False)],
    )

    raw_cal = model.predict_proba(X_cal)[:, 1]
    cal_method, calibrator = _fit_best_calibrator(raw_cal, y_cal)

    raw_test = model.predict_proba(X_test)[:, 1]
    cal_test = apply_calibration(raw_test, cal_method, calibrator)

    # Global SHAP importance on a slice of held-out test rows
    explainer = shap.TreeExplainer(model)
    shap_sample = X_test.iloc[:500]
    sv = explainer.shap_values(shap_sample)
    if isinstance(sv, list):
        sv = sv[1]
    mean_abs = np.abs(sv).mean(axis=0)
    order_idx = np.argsort(mean_abs)[::-1]
    global_shap = [
        {"feature": FEATURE_COLUMNS[i], "mean_abs_shap": round(float(mean_abs[i]), 4)}
        for i in order_idx
    ]

    metrics = {
        "model_type": "LightGBM",
        "calibration_method": cal_method,
        "train_rows": int(len(X_train)),
        "calibration_rows": int(len(X_cal)),
        "test_rows": int(len(X_test)),
        "test_prevalence": round(float(y_test.mean()), 4),
        "roc_auc": round(float(roc_auc_score(y_test, cal_test)), 4),
        "pr_auc": round(float(average_precision_score(y_test, cal_test)), 4),
        "brier_uncalibrated": round(float(brier_score_loss(y_test, raw_test)), 4),
        "brier_calibrated": round(float(brier_score_loss(y_test, cal_test)), 4),
        "calibration_curve_uncalibrated": reliability_curve(y_test, raw_test, n_bins=10),
        "calibration_curve_calibrated": reliability_curve(y_test, cal_test, n_bins=10),
        "global_shap": global_shap,
        "feature_columns": FEATURE_COLUMNS,
    }

    joblib.dump(
        {"model": model, "cal_method": cal_method, "calibrator": calibrator},
        ARTIFACTS_DIR / "model.joblib",
    )
    (ARTIFACTS_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    m = train_and_save()
    print(
        f"Trained LightGBM ({m['calibration_method']}): "
        f"AUC={m['roc_auc']:.4f} PR-AUC={m['pr_auc']:.4f} "
        f"Brier {m['brier_uncalibrated']:.4f} -> {m['brier_calibrated']:.4f} "
        f"(base rate {m['test_prevalence']:.3f})"
    )
