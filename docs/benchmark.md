# DropWise Benchmark Results (Reproducible)

Command: `PYTHONPATH=. python -m sim.benchmark --repeats 5`

Every number below is measured on the ground-truth simulator (weather, zone friction, ±15 min on-time window including wait time). Cost per delivery = `(rider shifts + fuel + reattempts + return-to-sender + actions) / successful deliveries`. Headline saving compares **(d) DropWise optimiser** against **(c) Manual 3 waves**.

## Multi-Seed 4-Plan Comparison (5 Seeds: 42, 43, 44, 45, 46)

| Seed | Weather | Plan | Riders | km | On-Time % | Cost / Delivery | vs (c) Manual Waves | vs (a) Today |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 42 | rain | (a) Today (1 load/rider) | 19 | 536.2 | 51.2% | Rs 65.58 | -25.62 | +0.00 |
| 42 | rain | (b) Consolidation only | 20 | 466.9 | 85.1% | Rs 62.56 | -22.60 | +3.02 |
| 42 | rain | (c) Manual 3 waves | 7 | 531.4 | 98.6% | Rs 39.96 | +0.00 | +25.62 |
| 42 | rain | (d) DropWise optimiser | 9 | 387.1 | 100.0% | Rs 36.54 | +3.42 | +29.04 |
| 43 | clear | (a) Today (1 load/rider) | 19 | 474.5 | 52.5% | Rs 56.11 | -22.44 | +0.00 |
| 43 | clear | (b) Consolidation only | 20 | 452.4 | 87.4% | Rs 53.64 | -19.97 | +2.47 |
| 43 | clear | (c) Manual 3 waves | 8 | 531.3 | 99.8% | Rs 33.67 | +0.00 | +22.44 |
| 43 | clear | (d) DropWise optimiser | 11 | 375.6 | 100.0% | Rs 34.62 | -0.95 | +21.49 |
| 44 | clear | (a) Today (1 load/rider) | 19 | 530.5 | 52.2% | Rs 60.04 | -25.02 | +0.00 |
| 44 | clear | (b) Consolidation only | 19 | 440.6 | 84.6% | Rs 55.65 | -20.63 | +4.39 |
| 44 | clear | (c) Manual 3 waves | 7 | 513.1 | 100.0% | Rs 35.02 | +0.00 | +25.02 |
| 44 | clear | (d) DropWise optimiser | 9 | 384.0 | 100.0% | Rs 33.69 | +1.33 | +26.35 |
| 45 | clear | (a) Today (1 load/rider) | 19 | 515.3 | 51.3% | Rs 61.34 | -25.09 | +0.00 |
| 45 | clear | (b) Consolidation only | 19 | 436.6 | 86.4% | Rs 56.67 | -20.42 | +4.67 |
| 45 | clear | (c) Manual 3 waves | 7 | 532.1 | 99.8% | Rs 36.25 | +0.00 | +25.09 |
| 45 | clear | (d) DropWise optimiser | 11 | 389.9 | 100.0% | Rs 37.41 | -1.16 | +23.93 |
| 46 | rain | (a) Today (1 load/rider) | 19 | 529.8 | 55.7% | Rs 64.51 | -25.11 | +0.00 |
| 46 | rain | (b) Consolidation only | 19 | 441.6 | 86.0% | Rs 60.09 | -20.69 | +4.42 |
| 46 | rain | (c) Manual 3 waves | 7 | 520.2 | 99.0% | Rs 39.40 | +0.00 | +25.11 |
| 46 | rain | (d) DropWise optimiser | 9 | 391.1 | 100.0% | Rs 36.47 | +2.93 | +28.04 |

### Multi-Seed Summary

- **Mean saving vs (c) Manual 3 waves:** `Rs 1.11` / delivery (min `Rs -1.16`, max `Rs 3.42`, std `Rs 1.90`)
- **Mean saving vs (a) Today:** `Rs 25.77` / delivery (min `Rs 21.49`, max `Rs 29.04`)
- **Solver speed (1,000 orders):** max `1592 ms`, dropped stops total `0`

## 200-Week Paired Monte Carlo (7 days/week, seeds 500–506)

Baseline (c) and DropWise (d) share identical random delivery-outcome draws in every simulated week.

| Metric | Value |
|---|---:|
| Mean saving / delivery vs (c) | **Rs 0.18** |
| 5th percentile saving / delivery | Rs -0.54 |
| 95th percentile saving / delivery | Rs 0.90 |
| Mean Baseline (c) cost / delivery | Rs 36.34 |
| Mean DropWise (d) cost / delivery | Rs 36.16 |
| Weeks where DropWise is cheaper | **69.5%** (200 weeks) |

## Failed-Delivery Model (Held-Out Test Days 2001–2003, n=3,000)

- **Model:** LightGBM with `isotonic` calibration
- **ROC-AUC:** `0.7227`
- **PR-AUC:** `0.3874` (base failure prevalence `0.202`)
- **Brier Score:** `0.1432` → `0.1438` after calibration
