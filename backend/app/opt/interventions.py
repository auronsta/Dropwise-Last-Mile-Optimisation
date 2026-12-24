"""Pre-dispatch Intervention Simulator with three actions:
1. Confirm the slot by call
2. Deliver in another wave
3. Hold at the nearest store

An action is recommended strictly when its expected benefit exceeds its cost.
"""

from __future__ import annotations

from typing import Any

from sim.cost_model import CostParams, expected_failure_cost_per_order

# Assumed relative failure-risk reductions documented in /docs/assumptions.md
ACTION_SPECS: dict[str, dict[str, Any]] = {
    "confirm_call": {
        "label": "Confirm slot by call",
        "risk_reduction": 0.28,
        "cost_field": "intervention_cost_call_inr",
    },
    "move_wave": {
        "label": "Deliver in another wave",
        "risk_reduction": 0.22,
        "cost_field": "intervention_cost_move_wave_inr",
    },
    "hold_store": {
        "label": "Hold at nearest store",
        "risk_reduction": 0.45,
        "cost_field": "intervention_cost_hold_store_inr",
    },
}


def simulate_interventions(
    orders: list[dict[str, Any]],
    predictions_by_id: dict[str, dict[str, Any]],
    cost_params: CostParams,
    risk_threshold: float = 0.0,
) -> dict[str, Any]:
    """Select the single action with the highest positive net benefit (> 0) per order."""
    decisions: dict[str, dict[str, Any]] = {}
    action_totals: dict[str, dict[str, Any]] = {
        k: {
            "action": k,
            "label": spec["label"],
            "count": 0,
            "total_cost_inr": 0.0,
            "expected_saving_inr": 0.0,
            "net_benefit_inr": 0.0,
            "prevented_failures": 0.0,
        }
        for k, spec in ACTION_SPECS.items()
    }

    total_action_cost = 0.0
    total_net_benefit = 0.0
    total_prevented_failures = 0.0
    total_base_fail_cost = 0.0
    total_post_fail_cost = 0.0

    for o in orders:
        oid = o["order_id"]
        p_base = float(predictions_by_id[oid]["p_fail"])
        base_cost = expected_failure_cost_per_order(p_base, cost_params)
        total_base_fail_cost += base_cost

        best: dict[str, Any] = {
            "order_id": oid,
            "action": "none",
            "label": "No action",
            "p_fail_before": round(p_base, 4),
            "p_fail_after": round(p_base, 4),
            "action_cost_inr": 0.0,
            "expected_saving_inr": 0.0,
            "net_benefit_inr": 0.0,
        }

        if p_base >= risk_threshold:
            candidates = ["confirm_call"]
            if o.get("time_window_slot") in ("evening", "afternoon", "morning"):
                candidates.append("move_wave")
            if p_base >= 0.40 or o.get("address_type") == "landmark_only":
                candidates.append("hold_store")

            for act in candidates:
                spec = ACTION_SPECS[act]
                cost = float(getattr(cost_params, spec["cost_field"]))
                p_after = max(0.02, p_base * (1.0 - spec["risk_reduction"]))
                after_cost = expected_failure_cost_per_order(p_after, cost_params)
                gross_saving = base_cost - after_cost
                # Only recommend when expected benefit strictly exceeds action cost.
                net = gross_saving - cost
                if net > best["net_benefit_inr"] and gross_saving > cost:
                    best = {
                        "order_id": oid,
                        "action": act,
                        "label": spec["label"],
                        "p_fail_before": round(p_base, 4),
                        "p_fail_after": round(p_after, 4),
                        "action_cost_inr": round(cost, 2),
                        "expected_saving_inr": round(gross_saving, 2),
                        "net_benefit_inr": round(net, 2),
                    }

        decisions[oid] = best
        p_final = float(best["p_fail_after"])
        total_post_fail_cost += expected_failure_cost_per_order(p_final, cost_params)
        if best["action"] != "none":
            a = action_totals[best["action"]]
            a["count"] += 1
            a["total_cost_inr"] += best["action_cost_inr"]
            a["expected_saving_inr"] += best["expected_saving_inr"]
            a["net_benefit_inr"] += best["net_benefit_inr"]
            pf_delta = p_base - p_final
            a["prevented_failures"] += pf_delta
            total_action_cost += best["action_cost_inr"]
            total_net_benefit += best["net_benefit_inr"]
            total_prevented_failures += pf_delta

    actions_list = [
        {
            **v,
            "total_cost_inr": round(v["total_cost_inr"], 2),
            "expected_saving_inr": round(v["expected_saving_inr"], 2),
            "net_benefit_inr": round(v["net_benefit_inr"], 2),
            "prevented_failures": round(v["prevented_failures"], 2),
        }
        for v in action_totals.values()
    ]
    total_gross = total_base_fail_cost - total_post_fail_cost

    return {
        "threshold": risk_threshold,
        "decisions": decisions,
        "actions_summary": actions_list,
        "summary": {
            "flagged_orders": sum(1 for o in orders if predictions_by_id[o["order_id"]]["p_fail"] >= risk_threshold),
            "intervened_orders": sum(a["count"] for a in actions_list),
            "hold_back_count": action_totals["hold_store"]["count"],
            "total_action_cost_inr": round(total_action_cost, 2),
            "total_expected_saving_inr": round(total_gross, 2),
            "total_expected_benefit_inr": round(total_net_benefit, 2),
            "total_net_benefit_inr": round(total_net_benefit, 2),
            "prevented_failures": round(total_prevented_failures, 1),
            "base_expected_failure_cost_inr": round(total_base_fail_cost, 2),
            "post_expected_failure_cost_inr": round(total_post_fail_cost, 2),
        },
    }
