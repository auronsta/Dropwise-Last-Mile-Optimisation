"""Reproducible CLI benchmark comparing all 4 plans across N seeds + 200 paired weeks.

Run: PYTHONPATH=. python -m sim.benchmark --repeats 5
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from ml.predict import load_metrics
from sim.cost_model import CostParams
from sim.montecarlo import run_montecarlo, run_single_day_comparison


def _format_markdown(runs: list[dict], mc: dict, ml_metrics: dict, cmd: str) -> str:
    wp = mc["weekly_paired"]
    s_vals = [r["saving_inr"] for r in runs]
    st_vals = [r["saving_vs_today_inr"] for r in runs]

    lines = [
        "# DropWise Benchmark Results (Reproducible)",
        "",
        f"Command: `{cmd}`",
        "",
        "Every number below is measured on the ground-truth simulator (weather, zone friction, "
        "±15 min on-time window including wait time). Cost per delivery = "
        "`(rider shifts + fuel + reattempts + return-to-sender + actions) / successful deliveries`. "
        "Headline saving compares **(d) DropWise optimiser** against **(c) Manual 3 waves**.",
        "",
        f"## Multi-Seed 4-Plan Comparison ({len(runs)} Seeds: {', '.join(str(r['seed']) for r in runs)})",
        "",
        "| Seed | Weather | Plan | Riders | km | On-Time % | Cost / Delivery | vs (c) Manual Waves | vs (a) Today |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|",
    ]

    for r in runs:
        seed = r["seed"]
        wx = r["weather"]
        rows = [
            ("(a) Today (1 load/rider)", r["baseline"]),
            ("(b) Consolidation only", r["consol_only"]),
            ("(c) Manual 3 waves", r["manual_waves"]),
            ("(d) DropWise optimiser", r["optimised"]),
        ]
        mw_cpd = r["manual_waves"]["cost_per_delivery_inr"]
        a_cpd = r["baseline"]["cost_per_delivery_inr"]
        for name, d in rows:
            vs_c = mw_cpd - d["cost_per_delivery_inr"]
            vs_a = a_cpd - d["cost_per_delivery_inr"]
            lines.append(
                f"| {seed} | {wx} | {name} | {d['active_riders']} | {d['total_km']:.1f} | "
                f"{d['on_time_pct']:.1f}% | Rs {d['cost_per_delivery_inr']:.2f} | "
                f"{vs_c:+.2f} | {vs_a:+.2f} |"
            )

    lines.extend([
        "",
        "### Multi-Seed Summary",
        "",
        f"- **Mean saving vs (c) Manual 3 waves:** `Rs {np.mean(s_vals):.2f}` / delivery "
        f"(min `Rs {np.min(s_vals):.2f}`, max `Rs {np.max(s_vals):.2f}`, std `Rs {np.std(s_vals):.2f}`)",
        f"- **Mean saving vs (a) Today:** `Rs {np.mean(st_vals):.2f}` / delivery "
        f"(min `Rs {np.min(st_vals):.2f}`, max `Rs {np.max(st_vals):.2f}`)",
        f"- **Solver speed (1,000 orders):** max `{max(r['optimised']['solve_ms'] for r in runs):.0f} ms`, "
        f"dropped stops total `{sum(r['optimised']['dropped_stops'] for r in runs)}`",
        "",
        f"## {wp['n_weeks']}-Week Paired Monte Carlo (7 days/week, seeds {mc['start_seed']}–{mc['start_seed'] + mc['n_days'] - 1})",
        "",
        "Baseline (c) and DropWise (d) share identical random delivery-outcome draws in every simulated week.",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Mean saving / delivery vs (c) | **Rs {wp['mean_saving_per_delivery_inr']:.2f}** |",
        f"| 5th percentile saving / delivery | Rs {wp['p5_saving_per_delivery_inr']:.2f} |",
        f"| 95th percentile saving / delivery | Rs {wp['p95_saving_per_delivery_inr']:.2f} |",
        f"| Mean Baseline (c) cost / delivery | Rs {wp['mean_baseline_cpd_inr']:.2f} |",
        f"| Mean DropWise (d) cost / delivery | Rs {wp['mean_dropwise_cpd_inr']:.2f} |",
        f"| Weeks where DropWise is cheaper | **{wp['dropwise_cheaper_pct']:.1f}%** ({wp['n_weeks']} weeks) |",
        "",
        "## Failed-Delivery Model (Held-Out Test Days 2001–2003, n=3,000)",
        "",
        f"- **Model:** {ml_metrics['model_type']} with `{ml_metrics['calibration_method']}` calibration",
        f"- **ROC-AUC:** `{ml_metrics['roc_auc']:.4f}`",
        f"- **PR-AUC:** `{ml_metrics['pr_auc']:.4f}` (base failure prevalence `{ml_metrics['test_prevalence']:.3f}`)",
        f"- **Brier Score:** `{ml_metrics['brier_uncalibrated']:.4f}` → `{ml_metrics['brier_calibrated']:.4f}` after calibration",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DropWise multi-seed benchmark.")
    parser.add_argument("--repeats", type=int, default=5, help="Number of seeds starting from --start-seed")
    parser.add_argument("--start-seed", type=int, default=42, help="First seed (default 42 so 42 & 43 are included)")
    parser.add_argument("--n-orders", type=int, default=1000)
    parser.add_argument("--n-riders", type=int, default=28)
    parser.add_argument("--n-weeks", type=int, default=200, help="Paired 7-day Monte Carlo weeks")
    args = parser.parse_args()

    params = CostParams()
    ml_metrics = load_metrics()
    seeds = [args.start_seed + i for i in range(max(1, args.repeats))]
    runs = [
        run_single_day_comparison(
            seed=s,
            n_orders=args.n_orders,
            n_riders=args.n_riders,
            params=params,
            vrp_time_limit_ms=1400,
            realise_mc=False,
        )
        for s in seeds
    ]
    mc = run_montecarlo(
        n_days=7,
        start_seed=500,
        n_orders=args.n_orders,
        n_riders=args.n_riders,
        params=params,
        n_weeks=max(200, args.n_weeks),
    )

    cmd = f"PYTHONPATH=. python -m sim.benchmark --repeats {args.repeats}"
    md = _format_markdown(runs, mc, ml_metrics, cmd)

    out_dir = Path(__file__).resolve().parent.parent / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "benchmark.md").write_text(md)
    (out_dir / "benchmark.json").write_text(
        json.dumps({"command": cmd, "runs": runs, "montecarlo": mc, "ml_metrics": ml_metrics}, indent=2)
    )
    print(md)


if __name__ == "__main__":
    main()
