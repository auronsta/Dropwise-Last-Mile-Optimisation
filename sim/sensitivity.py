"""Sensitivity analysis (Tornado chart): vary COD share, failure rate, and fleet size."""

from __future__ import annotations

from typing import Any

from sim.cost_model import CostParams
from sim.montecarlo import run_single_day_comparison


def run_sensitivity(
    seed: int = 42,
    n_orders: int = 1000,
    n_riders: int = 28,
    params: CostParams | None = None,
    risk_threshold: float = 0.30,
) -> dict[str, Any]:
    """One-at-a-time tornado sweep on the same day seed for honest robustness bounds."""
    cost_params = params or CostParams()

    base = run_single_day_comparison(
        seed=seed,
        n_orders=n_orders,
        n_riders=n_riders,
        params=cost_params,
        risk_threshold=risk_threshold,
        weather="clear",
        vrp_time_limit_ms=650,
        realise_mc=False,
    )
    base_saving = base["saving_inr"]

    sweeps = [
        {
            "factor": "Base Failure Rate",
            "low_label": "0.7× failure rate",
            "high_label": "1.4× failure rate",
            "low_kwargs": {"fail_rate_multiplier": 0.70},
            "high_kwargs": {"fail_rate_multiplier": 1.40},
        },
        {
            "factor": "COD Share",
            "low_label": "25% COD",
            "high_label": "70% COD",
            "low_kwargs": {"cod_share_override": 0.25},
            "high_kwargs": {"cod_share_override": 0.70},
        },
        {
            "factor": "Fleet Size",
            "low_label": "20 riders (tight)",
            "high_label": "36 riders (slack)",
            "low_kwargs": {"n_riders": 20},
            "high_kwargs": {"n_riders": 36},
        },
    ]

    tornado: list[dict[str, Any]] = []
    for sw in sweeps:
        low_res = run_single_day_comparison(
            seed=seed,
            n_orders=sw["low_kwargs"].get("n_orders", n_orders),
            n_riders=sw["low_kwargs"].get("n_riders", n_riders),
            params=cost_params,
            risk_threshold=risk_threshold,
            weather="clear",
            cod_share_override=sw["low_kwargs"].get("cod_share_override"),
            fail_rate_multiplier=sw["low_kwargs"].get("fail_rate_multiplier", 1.0),
            vrp_time_limit_ms=600,
            realise_mc=False,
        )
        high_res = run_single_day_comparison(
            seed=seed,
            n_orders=sw["high_kwargs"].get("n_orders", n_orders),
            n_riders=sw["high_kwargs"].get("n_riders", n_riders),
            params=cost_params,
            risk_threshold=risk_threshold,
            weather="clear",
            cod_share_override=sw["high_kwargs"].get("cod_share_override"),
            fail_rate_multiplier=sw["high_kwargs"].get("fail_rate_multiplier", 1.0),
            vrp_time_limit_ms=600,
            realise_mc=False,
        )
        tornado.append({
            "factor": sw["factor"],
            "base_saving_inr": base_saving,
            "low_label": sw["low_label"],
            "low_saving_inr": low_res["saving_inr"],
            "low_delta_inr": round(low_res["saving_inr"] - base_saving, 2),
            "high_label": sw["high_label"],
            "high_saving_inr": high_res["saving_inr"],
            "high_delta_inr": round(high_res["saving_inr"] - base_saving, 2),
            "swing_inr": round(abs(high_res["saving_inr"] - low_res["saving_inr"]), 2),
        })

    tornado.sort(key=lambda x: x["swing_inr"], reverse=True)
    return {
        "seed": seed,
        "base_saving_inr": base_saving,
        "base_saving_pct": base["saving_pct"],
        "tornado": tornado,
    }
