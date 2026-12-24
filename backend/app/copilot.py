"""Grounded API-only Ops Assistant: zero external network calls, every number from backend state."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from backend.app.state import ScenarioState

_WORD_NUMS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def _extract_rider_count(q: str) -> int:
    m_digit = re.search(r"(\d+)\s*riders?", q)
    if m_digit:
        return min(max(int(m_digit.group(1)), 1), 10)
    m_word = re.search(r"\b(" + "|".join(_WORD_NUMS) + r")\s*riders?", q)
    if m_word:
        return _WORD_NUMS[m_word.group(1)]
    return 2


def ask_copilot(question: str, st: ScenarioState) -> dict[str, Any]:
    """Answer strictly using deterministic backend queries (zero external LLM/network calls)."""
    st.ensure_optimised()
    q = question.lower().strip()
    summary = st.last_summary
    orders_by_id = {o["order_id"]: o for o in st.day["orders"]}
    queries_run: list[dict[str, str]] = []

    # 1. What-if riders sick / absent -> run live affected-trips-only disruption query
    if any(k in q for k in ("sick", "absent", "call in", "leave", "breakdown", "unavailable", "missing")):
        n = _extract_rider_count(q)
        queries_run.append({"endpoint": "POST /api/disruption", "query": f"kind=rider_absent, count={n}"})
        res = st.apply_disruption("rider_absent", count=n)
        d = res["disruption"]
        facts = {
            "disruption": d["label"],
            "solve_ms": d["solve_ms"],
            "disruption_cost_inr": d["disruption_cost_inr"],
            "orders_moved": d["orders_moved"],
            "before_km": d["before"]["total_km"],
            "after_km": d["after"]["total_km"],
            "delta_km": d["delta_km"],
            "before_on_time_pct": d["before"]["on_time_pct"],
            "after_on_time_pct": d["after"]["on_time_pct"],
            "delta_on_time_pp": d["delta_on_time_pp"],
            "affected_trips_count": d["affected_trips_count"],
            "unaffected_trips_count": d["unaffected_trips_count"],
        }
        ans = (
            f"Re-planned affected trips only for **{d['label']}** in **{d['solve_ms']:.0f} ms** "
            f"({d['affected_trips_count']} affected trips, {d['unaffected_trips_count']} unchanged):\n"
            f"- Disruption cost: **Rs {d['disruption_cost_inr']:+,.2f}**\n"
            f"- Orders moved: **{d['orders_moved']}**\n"
            f"- On-time change: **{d['before']['on_time_pct']:.1f}% → {d['after']['on_time_pct']:.1f}% ({d['delta_on_time_pp']:+.1f} pp)**\n"
            f"- Distance change: **{d['before']['total_km']:.1f} km → {d['after']['total_km']:.1f} km ({d['delta_km']:+.1f} km)**"
        )
        return {"intent": "what_if_disruption", "provider": "backend_api", "answer": ans, "facts": facts, "queries_run": queries_run}

    # 2. Failed-delivery areas / pincodes
    if any(k in q for k in ("pincode", "area", "zone", "hotspot", "most fail", "failed deliver", "worst")):
        queries_run.append({"endpoint": "GET /api/orders/risk", "query": "aggregate expected failures by area/pincode"})
        by_pin: dict[str, list[float]] = defaultdict(list)
        areas: dict[str, str] = {}
        for o in st.day["orders"]:
            by_pin[o["pincode"]].append(st.preds_by_id[o["order_id"]]["p_fail"])
            areas[o["pincode"]] = o["area"]
        ranked = sorted(
            [
                {
                    "pincode": p,
                    "area": areas[p],
                    "orders": len(v),
                    "avg_p_fail_pct": round((sum(v) / len(v)) * 100.0, 1),
                    "expected_failures": round(sum(v), 1),
                }
                for p, v in by_pin.items()
            ],
            key=lambda x: x["expected_failures"],
            reverse=True,
        )
        top3 = ranked[:3]
        facts = {"top_pincodes": top3}
        lines = [
            f"{i+1}. **{p['area']} ({p['pincode']})**: {p['expected_failures']:.1f} expected failures "
            f"({p['avg_p_fail_pct']:.1f}% across {p['orders']} orders)"
            for i, p in enumerate(top3)
        ]
        ans = "Top three areas by expected failed deliveries (from backend risk predictions):\n" + "\n".join(lines)
        return {"intent": "pincode_hotspots", "provider": "backend_api", "answer": ans, "facts": facts, "queries_run": queries_run}

    # 3. Cost per delivery / savings / waterfall
    if any(k in q for k in ("cost", "today", "saving", "save", "waterfall", "per delivery", "rupee", "price")):
        queries_run.append({"endpoint": "POST /api/pipeline/optimise", "query": "summary.plans_comparison & summary.waterfall"})
        b = summary["baseline"]
        mw = summary["manual_waves"]
        opt = summary["optimised"]
        wf_lines = [
            f"- {w['step']}: {'+' if w['value'] > 0 else ''}Rs {w['value']:.2f}/delivery ({w['kind']})"
            for w in summary["waterfall"]
            if w["kind"] in ("saving", "increase")
        ]
        facts = {
            "data_label": summary["data_label"],
            "weather": summary["weather"],
            "today_cpd_inr": b["cost_per_delivery_inr"],
            "manual_waves_cpd_inr": mw["cost_per_delivery_inr"],
            "dropwise_cpd_inr": opt["cost_per_delivery_inr"],
            "saving_vs_c_inr": summary["saving_per_delivery_inr"],
            "saving_vs_today_inr": summary["saving_vs_today_inr"],
            "waterfall": summary["waterfall"],
        }
        ans = (
            f"From **{summary['data_label']}** (weather: `{summary['weather']}`):\n"
            f"- **(a) Today (1 load/rider):** Rs {b['cost_per_delivery_inr']:.2f} / successful delivery\n"
            f"- **(c) Manual 3 waves:** Rs {mw['cost_per_delivery_inr']:.2f} / successful delivery\n"
            f"- **(d) DropWise optimiser:** Rs {opt['cost_per_delivery_inr']:.2f} / successful delivery\n"
            f"- Headline delta vs (c): **Rs {summary['saving_per_delivery_inr']:.2f} ({summary['saving_pct']:.1f}%)**; "
            f"versus today (a): **Rs {summary['saving_vs_today_inr']:.2f} ({summary['saving_vs_today_pct']:.1f}%)**\n"
            + "\n".join(wf_lines)
        )
        return {"intent": "cost_summary", "provider": "backend_api", "answer": ans, "facts": facts, "queries_run": queries_run}

    # 4. Specific order explanation
    m_ord = re.search(r"(ord-[\w-]+|srg-[\w-]+|imp-[\w-]+|#\d+)", q)
    if m_ord or "routed last" in q:
        queries_run.append({"endpoint": "GET /api/orders/risk", "query": "lookup order & route stop position"})
        target_id = None
        if m_ord:
            tok = m_ord.group(1).upper().lstrip("#")
            if tok in orders_by_id:
                target_id = tok
            elif tok.isdigit():
                matches = [oid for oid in orders_by_id if oid.endswith(f"{int(tok):04d}")]
                if matches:
                    target_id = matches[0]
        if target_id is None and "routed last" in q:
            cand = max(
                (st_item for r in st.vrp_res["routes"] for st_item in r["stops"][-2:]),
                key=lambda s: s.get("p_fail_avg", 0.0),
                default=None,
            )
            if cand and cand.get("order_ids"):
                target_id = cand["order_ids"][0]
        if target_id and target_id in orders_by_id:
            o = orders_by_id[target_id]
            pred = st.preds_by_id[target_id]
            interv = st.interventions["decisions"].get(target_id, {})
            for r in st.vrp_res["routes"]:
                for pos, s in enumerate(r["stops"], start=1):
                    if target_id in s.get("order_ids", []):
                        arr = s["arrival_min"]
                        arr_hh = 9 + int(arr // 60)
                        arr_mm = int(arr % 60)
                        facts = {
                            "order_id": target_id,
                            "rider_id": r["rider_id"],
                            "stop_position": f"{pos}/{len(r['stops'])}",
                            "eta": f"{arr_hh:02d}:{arr_mm:02d}",
                            "p_fail": pred["p_fail"],
                            "top_reasons": [x["label"] for x in pred["top_reasons"]],
                            "action": interv.get("label", "No action"),
                            "net_benefit_inr": interv.get("net_benefit_inr", 0.0),
                        }
                        ans = (
                            f"**{target_id}** ({o['area']}, {o['pincode']}) is on **{r['rider_id']}** at stop **{pos}/{len(r['stops'])}** "
                            f"(ETA {arr_hh:02d}:{arr_mm:02d}). Predicted failure risk: **{pred['p_fail']*100:.1f}%**. "
                            f"Reasons: {', '.join(x['label'] for x in pred['top_reasons'])}. "
                            f"Recommended action: **{facts['action']}** (net benefit Rs {facts['net_benefit_inr']:.2f})."
                        )
                        return {"intent": "explain_order", "provider": "backend_api", "answer": ans, "facts": facts, "queries_run": queries_run}
        return {
            "intent": "no_data",
            "provider": "backend_api",
            "answer": "The backend API has no data for that order ID.",
            "facts": {},
            "queries_run": queries_run,
        }

    # 5. Fairness / workload
    if any(k in q for k in ("fair", "workload", "balance", "gini", "hours")):
        queries_run.append({"endpoint": "POST /api/pipeline/optimise", "query": "summary.fairness_comparison"})
        fc = summary["fairness_comparison"]
        ans = (
            f"Current workload Gini is **{summary['fairness']['gini_hours']:.3f}** "
            f"(min {summary['fairness']['min_hours']:.1f}h, max {summary['fairness']['max_hours']:.1f}h, "
            f"spread {summary['fairness']['spread_hours']:.1f}h). "
            f"Enabling fairness mode changes routing cost by **Rs {fc['cost_of_fairness_per_delivery_inr']:+.2f}/delivery**."
        )
        return {"intent": "fairness", "provider": "backend_api", "answer": ans, "facts": fc, "queries_run": queries_run}

    # 6. Honest explicit no-data response (never fabricate or fall back blindly)
    return {
        "intent": "no_data",
        "provider": "backend_api",
        "answer": (
            "The backend API has no data for that question. I can only answer using live backend queries for: "
            "cost per delivery today & waterfall, areas with the most failed deliveries, specific order IDs, "
            "rider workload fairness, and what-if rider absences."
        ),
        "facts": {},
        "queries_run": [],
    }
