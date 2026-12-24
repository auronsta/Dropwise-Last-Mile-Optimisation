# DropWise — 5-Slide Pitch Deck

## Slide 1: Problem — Indian Last-Mile Economics Are Bleeding
- In Indian metros (Bengaluru, Mumbai, Delhi-NCR), last-mile delivery eats **40–55% of total shipping cost**.
- Two structural culprits drive ₹40–50/order delivery costs:
  1. **Fragmented routes & duplicate stops:** riders visit the same gated society 6–12 times a day with manual pincode sheets.
  2. **Failed first attempts & RTO:** COD reluctance, landmark-only addresses (*"opposite water tank"*), and evening unavailability push failure rates to **15–25%**—triggering ₹65 re-attempts and ₹145 forward+reverse RTOs.

## Slide 2: Insight — Stop Optimising km in Isolation
- Classic VRP tools minimize *kilometres*, ignoring that a **1 km detour beats a ₹145 RTO**.
- In apartment-dense Indian cities, **address quality, DIGIPIN precision, and rider-aware timing** matter as much as road distance:
  - Merging parcels at the society/DIGIPIN-8 level cuts stops before routing even starts.
  - Calibrated risk prediction lets dispatch **prevent failures before the rider leaves the hub**.
  - Learning historical rider deviations makes plans **executable**, not just textbook-optimal.

## Slide 3: Solution — DropWise (Predict → Consolidate → Optimise → Intervene)
1. **Failed-Delivery Predictor:** LightGBM + isotonic calibration + top-3 plain-language **SHAP** reasons (*"COD payment + landmark-only address + 2 prior failures"*).
2. **Order Consolidation Engine:** India Post **DIGIPIN** + building ID + H3/DBSCAN micro-clustering merges duplicate drops into single stops.
3. **Risk & Rider-Aware VRPTW:** Google OR-Tools multi-rider routing minimizing travel + time + expected off-slot failure cost + learned zone friction, with an optional **Fairness mode**.
4. **Pre-Dispatch Simulator & Live Ops:** Net-benefit WhatsApp/UPI/reschedule/hold-back actions, **<3s disruption re-optimisation**, Address Intelligence DIGIPIN fixes, and a strictly grounded **Ops Copilot**.

## Slide 4: Proven Results (Reproducible Bengaluru Synthetic Benchmark)
*Single demo day (seed `42`, 1,000 orders, 28 riders, rain) & 7-day paired Monte Carlo (`500–506`):*

| Metric | Baseline | DropWise Optimised | Improvement |
|---|---:|---:|---:|
| **Cost / Delivery (Demo Day)** | ₹47.27 | ₹29.94 | **−₹17.33 (36.7%)** |
| **Cost / Delivery (7-Day MC)** | ₹43.84 ± 5.32 | ₹28.21 ± 4.76 | **−₹15.63 ± 0.76 (36.1%)** |
| **First-Attempt Success** | 75.0% | 80.9% | **+5.9 pp** |
| **km / Delivery** | 0.530 km | 0.370 km | **−30.2%** |
| **Stops / Delivery** | 1.000 | 0.320 | **−68.0%** |
| **On-Time Delivery** | 51.3% | 93.2% | **+41.9 pp** |

*Additive waterfall (demo day):* Consolidation **−₹10.65** • Smart Routing **−₹2.59** • Failure Prevention **−₹4.09**.  
*ML Predictor (held-out days `n=3,000`):* **ROC-AUC `0.7227`**, **PR-AUC `0.3874`** (base rate `0.202`), **Brier `0.1438`**.

## Slide 5: Impact & Roadmap
- **At 10,000 orders/day (single city hub network):** ~**₹1.56 Lakh/day** (**₹5.7 Cr/year**) projected savings at our 7-day MC mean of ₹15.63/delivery *(synthetic assumption — pilot A/B required before production commitment)*.
- **Honest limitations:** Synthetic demand (72% society share), Haversine+circuity traffic fallback (OSRM hook ready), assumed intervention uplifts.
- **90-day pilot roadmap:**
  1. Connect real courier TMS/OMS exports + self-hosted OSRM Bengaluru road graph.
  2. Replace assumed intervention uplifts with randomised WhatsApp/UPI A/B test results.
  3. Scale horizontally via H3 res-6 sharding, Kafka/Celery async workers, and warm-start OR-Tools LNS for **1M+ orders/day**.
