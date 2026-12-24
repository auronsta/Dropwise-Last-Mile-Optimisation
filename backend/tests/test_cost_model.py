"""Unit tests for the DropWise cost model and additive waterfall reconciliation."""

from sim.cost_model import CostParams, compute_stage_cost, compute_waterfall, expected_failure_cost_per_order


def test_expected_failure_cost_monotonic():
    params = CostParams()
    low = expected_failure_cost_per_order(0.05, params)
    mid = expected_failure_cost_per_order(0.25, params)
    high = expected_failure_cost_per_order(0.65, params)
    assert 0 < low < mid < high
    assert expected_failure_cost_per_order(0.0, params) == 0.0


def test_waterfall_reconciles_identically():
    wf = compute_waterfall(
        baseline_cpd=72.40,
        consol_only_cpd=64.10,
        vrp_only_cpd=56.80,
        optimised_cpd=49.35,
    )
    by_step = {x["step"]: x["value"] for x in wf}
    savings_sum = -(by_step["Consolidation"] + by_step["Smart Routing"] + by_step["Failure Prevention"])
    assert round(savings_sum, 2) == round(by_step["Baseline"] - by_step["Optimised"], 2)
    assert round(by_step["Total Saved"], 2) == round(savings_sum, 2)


def test_stage_cost_scales_with_sliders():
    p1 = CostParams(fuel_per_km_inr=3.0, rider_hourly_inr=150.0)
    p2 = CostParams(fuel_per_km_inr=6.0, rider_hourly_inr=300.0)
    c1 = compute_stage_cost(100, 200.0, 20.0, 1000.0, 100.0, p1)
    c2 = compute_stage_cost(100, 200.0, 20.0, 1000.0, 100.0, p2)
    assert c2["fuel_cost_inr"] == 2 * c1["fuel_cost_inr"]
    assert c2["rider_cost_inr"] == 2 * c1["rider_cost_inr"]
    assert c2["cost_per_delivery_inr"] > c1["cost_per_delivery_inr"]
