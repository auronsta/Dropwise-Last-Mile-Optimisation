"""Single source of truth for DropWise last-mile cost formulas."""

from pydantic import BaseModel, Field


class CostParams(BaseModel):
    rider_hourly_inr: float = Field(default=165.0, ge=20.0, le=1000.0)
    # A rostered rider is paid for the whole shift, however short their rounds are.
    shift_hours: float = Field(default=9.0, ge=1.0, le=24.0)
    fuel_per_km_inr: float = Field(default=3.8, ge=0.0, le=50.0)
    reattempt_cost_inr: float = Field(default=65.0, ge=0.0, le=500.0)
    rto_cost_inr: float = Field(default=145.0, ge=0.0, le=1000.0)
    # Probability a first-attempt failure converts to RTO after max_attempts
    second_attempt_fail_factor: float = Field(default=0.72, ge=0.0, le=1.0)
    # Fixed hub/dispatch overhead is omitted from the delta; rider pay is charged through
    # `total_rider_hours`, which callers set to rostered riders x shift_hours.
    # Planning price of missing a customer's slot, in ₹ per minute outside the slot. It is
    # not added to any reported cost: it only tells the route planner how hard to try.
    # One rider-day costs rider_hourly_inr x shift_hours, so the planner rosters one more
    # rider whenever that rider removes at least (shift cost / this price) slot-minutes.
    slot_miss_inr_per_min: float = Field(default=150.0, ge=0.0, le=1000.0)
    intervention_cost_whatsapp_inr: float = Field(default=4.0, ge=0.0, le=100.0)
    intervention_cost_prepaid_inr: float = Field(default=12.0, ge=0.0, le=100.0)
    intervention_cost_reschedule_inr: float = Field(default=6.0, ge=0.0, le=100.0)
    intervention_cost_holdback_inr: float = Field(default=15.0, ge=0.0, le=200.0)
    # Three dispatch intervention actions (Item 3)
    intervention_cost_call_inr: float = Field(default=8.0, ge=0.0, le=100.0)
    intervention_cost_move_wave_inr: float = Field(default=6.0, ge=0.0, le=100.0)
    intervention_cost_hold_store_inr: float = Field(default=15.0, ge=0.0, le=200.0)


def rider_shift_cost_inr(params: CostParams) -> float:
    """Cost of rostering one rider for a day."""
    return params.rider_hourly_inr * params.shift_hours


def expected_order_outcomes(p_fail: float, params: CostParams) -> tuple[float, float, float]:
    """Return (expected_reattempt_cost, expected_rto_cost, p_delivered) for one order.

    Model (max 2 attempts):
    - Fail attempt 1 (prob p): pay re-attempt cost.
    - Fail attempt 2 (prob p * p2): pay RTO forward+reverse cost, where
      p2 = clamp(p * 1.15, 0.20, 0.92) * second_attempt_fail_factor reflects
      correlated customer unavailability on repeat attempt.
    - Successful delivery probability = 1 - p * p2.
    """
    p = min(max(p_fail, 0.0), 1.0)
    p2 = min(max(p * 1.15, 0.20), 0.92) * params.second_attempt_fail_factor
    reattempt_cost = p * params.reattempt_cost_inr
    rto_cost = p * p2 * params.rto_cost_inr
    p_delivered = 1.0 - (p * p2)
    return reattempt_cost, rto_cost, p_delivered


def expected_failure_cost_per_order(p_fail: float, params: CostParams) -> float:
    """Expected re-attempt + RTO cost for an order given first-attempt failure prob."""
    reattempt_cost, rto_cost, _ = expected_order_outcomes(p_fail, params)
    return reattempt_cost + rto_cost


def compute_stage_cost(
    total_orders: int,
    total_km: float,
    total_rider_hours: float,
    expected_fail_costs: float,
    intervention_cost_inr: float,
    params: CostParams,
    *,
    reattempt_cost_inr: float | None = None,
    rto_cost_inr: float | None = None,
    successful_deliveries: float | None = None,
) -> dict[str, float]:
    """Compute itemized totals and per-successful-delivery averages for a routing stage."""
    fuel_cost = total_km * params.fuel_per_km_inr
    rider_cost = total_rider_hours * params.rider_hourly_inr
    if reattempt_cost_inr is not None and rto_cost_inr is not None:
        reatt_cost = reattempt_cost_inr
        rto_cost = rto_cost_inr
        failure_cost = reatt_cost + rto_cost
    else:
        reatt_cost = expected_fail_costs
        rto_cost = 0.0
        failure_cost = expected_fail_costs
    total_cost = fuel_cost + rider_cost + failure_cost + intervention_cost_inr
    # Denominator is successful deliveries when provided; fallback keeps legacy callers working.
    denom = max(float(successful_deliveries), 1.0) if successful_deliveries is not None else max(float(total_orders), 1.0)
    return {
        "fuel_cost_inr": round(fuel_cost, 2),
        "rider_cost_inr": round(rider_cost, 2),
        "reattempt_cost_inr": round(reatt_cost, 2),
        "rto_cost_inr": round(rto_cost, 2),
        "failure_cost_inr": round(failure_cost, 2),
        "intervention_cost_inr": round(intervention_cost_inr, 2),
        "total_cost_inr": round(total_cost, 2),
        "successful_deliveries": round(denom, 2),
        "cost_per_delivery_inr": round(total_cost / denom, 2),
        "rider_shift_cpd_inr": round(rider_cost / denom, 2),
        "fuel_cpd_inr": round(fuel_cost / denom, 2),
        "reattempt_cpd_inr": round(reatt_cost / denom, 2),
        "rto_cpd_inr": round(rto_cost / denom, 2),
        "intervention_cpd_inr": round(intervention_cost_inr / denom, 2),
        "routing_cost_per_delivery_inr": round((fuel_cost + rider_cost) / denom, 2),
        "failure_cost_per_delivery_inr": round(failure_cost / denom, 2),
        "intervention_cost_per_delivery_inr": round(intervention_cost_inr / denom, 2),
    }


def compute_term_waterfall(
    from_stage: dict[str, float],
    to_stage: dict[str, float],
    from_label: str = "Manual Waves (c)",
    to_label: str = "DropWise (d)",
) -> list[dict[str, float | str]]:
    """Signed 4-term cost-per-delivery waterfall from baseline (c) to DropWise (d).

    Negative values are savings; positive values are cost increases.
    Includes 'Actions' only when non-zero so the waterfall reconciles exactly.
    """
    from_cpd = round(float(from_stage["cost_per_delivery_inr"]), 2)
    to_cpd = round(float(to_stage["cost_per_delivery_inr"]), 2)
    steps: list[dict[str, float | str]] = [{"step": from_label, "value": from_cpd, "kind": "total"}]

    terms = [
        ("Rider shifts", "rider_shift_cpd_inr"),
        ("Fuel", "fuel_cpd_inr"),
        ("Reattempts", "reattempt_cpd_inr"),
        ("Return-to-sender", "rto_cpd_inr"),
    ]
    action_delta = round(float(to_stage.get("intervention_cpd_inr", 0.0)) - float(from_stage.get("intervention_cpd_inr", 0.0)), 2)
    if action_delta != 0.0:
        terms.append(("Actions", "intervention_cpd_inr"))

    for label, key in terms:
        delta = round(float(to_stage.get(key, 0.0)) - float(from_stage.get(key, 0.0)), 2)
        steps.append({
            "step": label,
            "value": delta,
            "kind": "increase" if delta > 0 else "saving",
        })

    steps.append({"step": to_label, "value": to_cpd, "kind": "total"})
    steps.append({"step": "Net Saving", "value": round(from_cpd - to_cpd, 2), "kind": "summary"})
    return steps


def compute_waterfall(
    baseline_cpd: float,
    consol_only_cpd: float,
    vrp_only_cpd: float,
    optimised_cpd: float,
) -> list[dict[str, float | str]]:
    """Exact additive waterfall reconciling Baseline -> Optimised ₹/delivery.

    consolidation_saving + routing_saving + failure_prevention_saving == baseline - optimised
    """
    consol_saving = round(baseline_cpd - consol_only_cpd, 2)
    routing_saving = round(consol_only_cpd - vrp_only_cpd, 2)
    failure_saving = round(vrp_only_cpd - optimised_cpd, 2)
    total_saving = round(baseline_cpd - optimised_cpd, 2)
    return [
        {"step": "Baseline", "value": round(baseline_cpd, 2), "kind": "total"},
        {"step": "Consolidation", "value": -consol_saving, "kind": "saving"},
        {"step": "Smart Routing", "value": -routing_saving, "kind": "saving"},
        {"step": "Failure Prevention", "value": -failure_saving, "kind": "saving"},
        {"step": "Optimised", "value": round(optimised_cpd, 2), "kind": "total"},
        {"step": "Total Saved", "value": total_saving, "kind": "summary"},
    ]
