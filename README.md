<div align="center">

# DropWise

### Last-Mile Delivery Optimisation, Order Consolidation & Failed-Delivery Prevention for Indian Cities

**Hackathon Track:** Supply Chain, Logistics & Operations — Last-Mile Delivery Optimisation  
**Aligned with India's DPI:** `India Post DIGIPIN` · `ONDC Beckn 1.2` · `Keyless OpenStreetMap` · `Offline-Capable Runtime`

[![Backend](https://img.shields.io/badge/Backend-FastAPI_Python_3.12-009688?style=flat-square)](backend/)
[![Frontend](https://img.shields.io/badge/Frontend-Next.js_15_%2B_TypeScript-0B3D91?style=flat-square)](frontend/)
[![Optimisation](https://img.shields.io/badge/Optimisation-Google_OR--Tools_VRPTW-138808?style=flat-square)](backend/app/opt/vrp.py)
[![ML](https://img.shields.io/badge/ML-LightGBM_%2B_Isotonic_%2B_SHAP-FF9933?style=flat-square)](ml/)
[![Tests](https://img.shields.io/badge/Tests-18_Passed-138808?style=flat-square)](backend/tests/)

**Team:** **Anurag Kumar Singh** (Team Leader) · **Prakhar Gupta** (Team Member)

[![Watch DropWise Walkthrough on YouTube](docs/screenshots/youtube-thumbnail.jpg)](https://youtu.be/I2ZkJkeK9Gk)

**[▶ Watch the Full Walkthrough Video on YouTube](https://youtu.be/I2ZkJkeK9Gk)** · **[🌐 Live Demo on Vercel](https://dropwise-tau.vercel.app)**

</div>

---

## Table of Contents

- [Overview](#1-overview)
- [Screenshots](#2-screenshots)
- [System Architecture](#3-system-architecture)
- [End-to-End Execution Flow](#4-end-to-end-execution-flow)
- [Benchmark Results (Ground-Truth Replay)](#5-benchmark-results-ground-truth-replay)
- [Key Capabilities](#6-key-capabilities)
- [Install & Run](#7-install--run)
- [Verification Commands](#8-verification-commands)
- [API Endpoints](#9-api-endpoints)
- [Repository Structure](#10-repository-structure)
- [Assumptions & Limitations](#11-assumptions--limitations)
- [Team & Credits](#12-team--credits)

---

## 1. Overview

Urban last-mile deliveries in Indian metros lose money on two avoidable problems: riders repeatedly visiting the same residential complexes under manual pincode dispatch, and high first-attempt delivery failures (COD reluctance, landmark-only addresses, evening unavailability) triggering **Rs 65 reattempts** and **Rs 145 return-to-sender (RTO)** costs.

**DropWise** plans routes, consolidates stops, predicts failed deliveries with plain-language SHAP reasons, recommends net-positive pre-dispatch actions, and measures **every plan on a separate ground-truth simulator** (`weather`, `zone friction`, `±15 min` slot window including door waiting time):

- **Rider shift pay:** `9 h × Rs 165 = Rs 1,485` per rostered rider-day (paid once across multiple waves)
- **Dispatch waves:** 3 waves of `180 min` (`09:00–12:00`, `12:00–15:00`, `15:00–18:00`)
- **Fuel:** `Rs 3.80 / km` · **Reattempt:** `Rs 65` · **RTO:** `Rs 145`
- **Cost per delivery:** `(rider shifts + fuel + reattempts + return-to-sender + actions) / successful deliveries`
- **Honest baseline:** Headline saving compares **(d) DropWise optimiser** against **(c) Manual 3 waves** (riders sorted by capacity descending, stops sorted by pincode). Negative savings are displayed honestly as cost increases — never masked with `Math.abs`.

---

## 2. Screenshots

### Overview, Hero KPI & Four-Plan Comparison (`simulated data, seed 42`, `rain`)
![DropWise Overview KPI and Four-Plan Table](docs/screenshots/overview-kpi.jpg)

### Mid-Morning Re-Plan & Wave-Colored Before/After Diff Map
![DropWise Mid-Morning Re-Plan and Wave-Colored Diff Map](docs/screenshots/replan-diff-map.jpg)

### Signed 4-Term Cost Waterfall & Pincode Risk Leaderboard
![DropWise Cost Waterfall and Pincode Risk Leaderboard](docs/screenshots/waterfall-risk.jpg)

### Failure Prediction, Top-3 SHAP Reasons & 3 Net-Positive Actions
![DropWise Interventions and All-Orders SHAP Table](docs/screenshots/interventions-shap.jpg)

### API-Only Operations Assistant (Zero External Calls)
![DropWise API-Only Operations Assistant](docs/screenshots/ops-assistant.jpg)

---

## 3. System Architecture

### Overview, Hero KPI & Four-Plan Comparison (`simulated data, seed 42`, `rain`)
![DropWise Overview KPI and Four-Plan Table](docs/screenshots/overview-kpi.png)

### Mid-Morning Re-Plan & Wave-Colored Before/After Diff Map
![DropWise Mid-Morning Re-Plan and Wave-Colored Diff Map](docs/screenshots/replan-diff-map.png)

### Signed 4-Term Cost Waterfall & Pincode Risk Leaderboard
![DropWise Cost Waterfall and Pincode Risk Leaderboard](docs/screenshots/waterfall-risk.png)

### Failure Prediction, Top-3 SHAP Reasons & 3 Net-Positive Actions
![DropWise Interventions and All-Orders SHAP Table](docs/screenshots/interventions-shap.png)

### API-Only Operations Assistant (Zero External Calls)
![DropWise API-Only Operations Assistant](docs/screenshots/ops-assistant.png)

---

## 3. System Architecture

```mermaid
flowchart TB
    subgraph INPUT["Data Layer (Zero External APIs at Runtime)"]
        GEN["Synthetic Bengaluru Generator<br/>sim/generator.py<br/>1 Hub • 1,000 Orders • 28 Riders • 35 Societies"]
        CSV["Real Order CSV Importer<br/>backend/app/importer.py<br/>Template • Alias Mapping • Unmapped Report"]
        DGP["India Post DIGIPIN Encoder<br/>sim/digipin.py<br/>4x4 Hierarchical Grid (~3.8 m cell)"]
        HIST["14-Day Rider GPS History<br/>sim/rider_history.py<br/>Learned vs True Zone Friction"]
    end

    subgraph ML["Prediction & Explainability (ml/)"]
        FEAT["Feature Pipeline<br/>ml/features.py<br/>Day-Grouped Split, Zero Leakage"]
        LGB["LightGBM + Isotonic Calibration<br/>ml/train.py & ml/predict.py"]
        SHAP["SHAP TreeExplainer<br/>Top-3 Plain-Language Reasons per Order"]
        ADDR["Address Intelligence<br/>ml/address_intel.py<br/>DIGIPIN Snap Preview"]
    end

    subgraph OPT["Consolidation, Routing & Evaluation (backend/app/opt/)"]
        CONS["Order Consolidation<br/>consolidate.py<br/>Society + DIGIPIN-8 + H3/DBSCAN"]
        MAT["Travel Matrix<br/>matrix.py<br/>Haversine x 1.32 x Weather x Zone"]
        BASE["Manual Baselines (a, b, c)<br/>baseline.py<br/>1-Load & Capacity-Sorted 3 Waves"]
        VRP["Google OR-Tools VRPTW (d)<br/>vrp.py<br/>Parallel Sectors • Single-Trip Fallback"]
        INT["3-Action Interventions<br/>interventions.py<br/>Call • Move Wave • Hold at Store"]
        EVAL["Ground-Truth Replay<br/>evaluate.py<br/>Weather • True Friction • +/-15 min Slot"]
    end

    subgraph SIM["Cost & Statistical Proof (sim/)"]
        COST["Cost Model & 4-Term Waterfall<br/>sim/cost_model.py"]
        MC["200-Week Paired Monte Carlo<br/>sim/montecarlo.py<br/>Vectorised NumPy Outcome Draws"]
        BENCH["Multi-Seed CLI Benchmark<br/>sim/benchmark.py --repeats 5"]
    end

    subgraph API["Backend API (backend/app/)"]
        FAST["FastAPI REST API<br/>main.py (/plan & /api/*) • state.py"]
        DB["SQLAlchemy Storage<br/>Postgres or SQLite Fallback"]
        CACHE["Cache Layer<br/>Redis or In-Memory Fallback"]
        ASST["API-Only Operations Assistant<br/>copilot.py (Zero External LLM Calls)"]
    end

    subgraph UI["Frontend Portal (frontend/ — Next.js 15, Offline Build)"]
        KPI["Hero KPI & Four-Plan Table<br/>HeroKpi.tsx • PlansTable.tsx"]
        MAP["MapLibre Wave-Colored Map<br/>DeliveryMap.tsx<br/>1 Polyline/Trip • Offline Stop List"]
        WF["4-Term Cost Waterfall<br/>WaterfallChart.tsx (Signed Deltas)"]
        ACT["All-Orders Risk & SHAP Table<br/>InterventionsTab.tsx"]
        DIS["Mid-Morning Re-Plan Panel<br/>DisruptionPanel.tsx (Affected Trips Only)"]
        MCS["200-Week Histogram & Tornado<br/>SimulationTab.tsx"]
        IMP["CSV Import Modal<br/>CsvImportModal.tsx"]
        CHAT["Operations Assistant Widget<br/>OpsCopilot.tsx (API Query Citations)"]
    end

    GEN --> DGP & FEAT & CONS
    CSV --> DGP & FEAT & CONS
    FEAT --> LGB --> SHAP --> INT
    LGB --> ADDR
    CONS --> MAT --> BASE & VRP
    HIST --> MAT
    BASE & VRP --> EVAL
    EVAL & INT --> COST --> MC & BENCH
    COST & EVAL & MC & ADDR & CSV --> FAST
    FAST <--> DB & CACHE & ASST
    FAST --> KPI & MAP & WF & ACT & DIS & MCS & IMP & CHAT
```

---

## 4. End-to-End Execution Flow

```mermaid
flowchart LR
    A["1. Load Day<br/>Simulated (seed N)<br/>or CSV Import"] --> B["2. Predict Risk<br/>LightGBM p_fail +<br/>Top-3 SHAP Reasons"]
    B --> C["3. Consolidate<br/>Society & DIGIPIN-8<br/>(H3 + DBSCAN)"]
    C --> D["4. Plan 4 Strategies<br/>(a) Today • (b) Consol<br/>(c) Manual Waves • (d) VRP"]
    D --> E["5. Ground-Truth Replay<br/>Weather + Zone Friction<br/>+/-15 min On-Time Check"]
    E --> F["6. Recommend Actions<br/>Call • Move Wave • Hold<br/>Only if Benefit > Cost"]
    F --> G["7. Report & Prove<br/>4-Term Waterfall<br/>200-Week Paired MC"]
    G --> H{"Mid-Morning<br/>Disruption?"}
    H -- "Rider Unavailable / Area Flooded" --> I["Freeze Unaffected Trips<br/>Re-Plan Affected Only"]
    I --> E
    H -- "Export" --> J["Dispatch CSV<br/>ONDC Beckn 1.2 JSON"]
```

---

## 5. Benchmark Results (Ground-Truth Replay)

Every figure below is generated by `PYTHONPATH=. python -m sim.benchmark --repeats 5` (full 5-seed report in [docs/benchmark.md](docs/benchmark.md)).

### Seed 42 (`weather = rain`, `1,000` orders, `28` riders available)

| Plan | Riders | km | On-Time % | Cost / Delivery | vs (c) Manual Waves | vs Today (a) |
|---|---:|---:|---:|---:|---:|---:|
| **(a) Today (1 load/rider)** | 19 | 536.2 | 51.2% | Rs 65.58 | -Rs 25.62 | Rs 0.00 |
| **(b) Consolidation only** | 20 | 466.9 | 85.1% | Rs 62.56 | -Rs 22.60 | +Rs 3.02 |
| **(c) Manual 3 waves** | 7 | 531.4 | 98.6% | Rs 39.96 | Rs 0.00 | +Rs 25.62 |
| **(d) DropWise optimiser** | 9 | 387.1 | 100.0% | Rs 36.54 | **+Rs 3.42** | **+Rs 29.04** |

### Seed 43 (`weather = clear`, `1,000` orders, `28` riders available)

| Plan | Riders | km | On-Time % | Cost / Delivery | vs (c) Manual Waves | vs Today (a) |
|---|---:|---:|---:|---:|---:|---:|
| **(a) Today (1 load/rider)** | 19 | 474.5 | 52.5% | Rs 56.11 | -Rs 22.44 | Rs 0.00 |
| **(b) Consolidation only** | 20 | 452.4 | 87.4% | Rs 53.64 | -Rs 19.97 | +Rs 2.47 |
| **(c) Manual 3 waves** | 8 | 531.3 | 99.8% | Rs 33.67 | Rs 0.00 | +Rs 22.44 |
| **(d) DropWise optimiser** | 11 | 375.6 | 100.0% | Rs 34.62 | **-Rs 0.95** | **+Rs 21.49** |

> On clear-day seed 43, DropWise rosters 3 more riders than manual waves to reach `100.0%` on-time and cut distance by `155.7 km` (`531.3 → 375.6 km`), resulting in `Rs 0.95`/delivery **higher** cost than manual waves (c). Negative savings are shown honestly as cost increases.

### Multi-Seed Summary (Seeds 42–46) & 200-Week Paired Monte Carlo (Seeds 500–506)

| Metric | Value |
|---|---|
| Mean saving vs (c) Manual 3 waves (5 seeds) | **Rs 1.11 / delivery** (min `Rs -1.16`, max `Rs 3.42`, std `Rs 1.90`) |
| Mean saving vs (a) Today (5 seeds) | **Rs 25.77 / delivery** (min `Rs 21.49`, max `Rs 29.04`) |
| Solver speed (1,000 orders) | Max **`1,592 ms`** (`< 3,500 ms`); live `POST /plan` seed 42 rain: **`1,344.4 ms`** |
| Dropped stops across all 5 seeds | **`0`** (deterministic single-trip sector fallback) |
| 200 paired 7-day weeks — mean saving vs (c) | **Rs 0.18 / delivery** (p5 `Rs -0.54`, p95 `Rs 0.90`) |
| Share of weeks DropWise is cheaper than (c) | **69.5%** (`Rs 36.34` vs `Rs 36.16`) |
| LightGBM held-out test (`2001–2003`, `n = 3,000`) | ROC-AUC **`0.7227`**, PR-AUC **`0.3874`** (base `0.202`), Brier `0.1432 → 0.1438` (`isotonic`) |

---

## 6. Key Capabilities

1. **Four-Plan Side-by-Side Comparison:** Today `(a)`, Consolidation only `(b)`, Manual 3 waves `(c)` (capacity-sorted riders, pincode-sorted stops), and DropWise `(d)` — all replayed on the same ground-truth simulator with `Planned / Measured / Δ` columns.
2. **Exact Signed Cost Waterfall:** Decomposes `(c) → (d)` into `Rider shifts`, `Fuel`, `Reattempts`, `Return-to-sender`, and `Actions` (when > 0), divided by `successful deliveries`. Any cost increase renders red.
3. **Failure Prediction + 3 Net-Positive Actions:** Every order shows calibrated `p_fail`, top-3 SHAP reasons in plain language, and one recommended action — **Confirm slot by call** (`Rs 8`, `-28%`), **Deliver in another wave** (`Rs 6`, `-22%`), or **Hold at nearest store** (`Rs 15`, `-45%`) — recommended **strictly when `expected_benefit > cost`**.
4. **200-Week Paired Monte Carlo:** Pre-solves 7 days once and executes 200 vectorised paired outcome simulations using identical random draws for `(c)` and `(d)`, plotted as a distribution histogram.
5. **Mid-Morning Live Re-Optimisation:** Mark one specific rider unavailable or one pincode flooded; unaffected trips stay frozen while only affected trips are re-planned. Reports disruption cost (`Rs`), orders moved, `Δ` on-time percentage points, and solve time (`ms`).
6. **Real Order CSV Import:** Downloadable template, automatic column-variant mapping (`latitude`, `pin_code`, `slot_from`, `awb`, etc.), explicit listing of every unmapped column prior to import, and strict row validation.
7. **Honesty & Wave-Colored Map:** Visible seed/weather/data-source badges (`simulated data, seed N` vs `imported CSV`), Indian number formatting (`Rs 1,48,500`), one polyline per trip colored by wave (Wave 1 blue, Wave 2 saffron, Wave 3 green), and offline tile-error fallback with a full stops list.
8. **API-Only Operations Assistant:** Zero external LLM/network calls; cites the exact backend API query executed for every figure, answers the three suggested questions (including word numbers like `"two riders"`), and explicitly reports when the API has no data.
9. **Offline-Ready & Resilient:** Local system font stack (no `next/font/google`), sector exception catching with deterministic single-trip fallback so zero orders are dropped, and `beforeunload` warning for unsaved edits.

---

## 7. Install & Run

### Backend (FastAPI + OR-Tools + LightGBM + SHAP)

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e "backend[dev]"

# macOS note: LightGBM requires libomp. Install via `brew install libomp`
# or use the copy bundled with scikit-learn:
export DYLD_LIBRARY_PATH=.venv/lib/python3.12/site-packages/sklearn/.dylibs

PYTHONPATH=. .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

- API base: `http://127.0.0.1:8000`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`

### Frontend (Next.js 15, Offline-Capable Build)

```bash
cd frontend
npm install
npm run build   # succeeds with zero network access
npm run dev     # http://localhost:3000
```

---

## 8. Verification Commands

```bash
# 1. Run full backend test suite (18 passed)
PYTHONPATH=. .venv/bin/python -m pytest backend/tests -q

# 2. Regenerate 5-seed benchmark + 200-week paired Monte Carlo
PYTHONPATH=. .venv/bin/python -m sim.benchmark --repeats 5

# 3. Verify one-shot /plan endpoint for 1,000 orders (<3.5s, 0 dropped stops)
curl -s -X POST http://127.0.0.1:8000/plan \
  -H "Content-Type: application/json" \
  -d '{"seed":42,"n_orders":1000,"n_riders":28,"weather":"rain"}'

# 4. Offline production build
cd frontend && npm run build
```

---

## 9. API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Service health & cache backend |
| `POST` | `/plan` | One-shot generate → predict → consolidate → optimise (`dropped_stop_ids`, `solve_ms`) |
| `POST` | `/api/pipeline/generate` | Generate seeded synthetic day (`simulated data, seed N`) |
| `POST` | `/api/pipeline/predict` | Calibrated LightGBM `p_fail` + top-3 SHAP reasons |
| `POST` | `/api/pipeline/consolidate` | Society/DIGIPIN-8 consolidation + H3/DBSCAN clusters |
| `POST` | `/api/pipeline/optimise` | All 4 plans, signed term waterfall, planned vs measured, CO₂ |
| `POST` | `/api/recalculate` | Recompute costs/actions on slider change without re-solving |
| `POST` | `/api/disruption` | Re-plan affected trips only (`rider_absent`, `breakdown`, `flood`, `road_blockage`, `order_surge`) |
| `GET` | `/api/orders/risk` | Every order with `p_fail`, 3 SHAP reasons & recommended action |
| `GET` | `/api/orders/template` | Downloadable CSV template |
| `POST` | `/api/orders/preview-csv` | Auto-map variants & list every unmapped column |
| `POST` | `/api/orders/import-csv` | Validate & import real orders into the active scenario |
| `POST` | `/api/simulate/montecarlo` | 7-day plans + 200 paired weekly outcome simulations |
| `POST` | `/api/simulate/sensitivity` | One-at-a-time tornado sensitivity sweep |
| `POST` | `/api/copilot/ask` | API-only grounded Operations Assistant |
| `GET` | `/api/ml/metrics` | Held-out ROC-AUC, PR-AUC, Brier, calibration & global SHAP |
| `POST` | `/api/address/suggest` | DIGIPIN-anchored address correction preview |
| `GET` | `/api/export/ondc` | ONDC Beckn 1.2 `on_confirm` JSON export |

---

## 10. Repository Structure

```text
Dropwise-Last-Mile-Optimisation/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI routes (/plan + /api/*)
│   │   ├── state.py             # 4-plan orchestration, waterfall, affected-trips re-plan
│   │   ├── importer.py          # CSV template, alias mapping & validation
│   │   ├── copilot.py           # API-only grounded Operations Assistant
│   │   ├── db.py / models.py    # SQLAlchemy (Postgres; SQLite fallback)
│   │   ├── cache.py             # Redis (in-memory fallback)
│   │   └── opt/                 # matrix, consolidate, baseline, vrp, evaluate, interventions
│   └── tests/                   # 18 pytest tests (existing + Items 1–10)
├── frontend/
│   └── src/
│       ├── app/                 # Offline layout (system fonts) & main portal page
│       ├── lib/                 # format.ts (Rs en-IN), types.ts, api.ts
│       └── components/          # HeroKpi, PlansTable, DeliveryMap, WaterfallChart,
│                                # InterventionsTab, SimulationTab, DisruptionPanel,
│                                # CsvImportModal, OpsCopilot, AddressModal, CostControls,
│                                # ModelTab, FairnessTab, OndcModal
├── ml/                          # features.py, train.py, predict.py, address_intel.py
├── sim/                         # generator.py, digipin.py, cost_model.py, rider_history.py,
│                                # montecarlo.py, sensitivity.py, benchmark.py
├── docs/
│   ├── screenshots/             # Live UI screenshots shown above
│   ├── benchmark.md / .json     # Auto-generated 5-seed + 200-week MC results
│   └── assumptions.md           # Modeling assumptions, prices & fallbacks
├── docker-compose.yml
└── Makefile
```

---

## 11. Assumptions & Limitations

Full details are documented in [docs/assumptions.md](docs/assumptions.md). Key points:
- Default dataset is synthetic Bengaluru demand (`~72%` clustered in 35 societies); sparser areas yield lower consolidation.
- Travel distances use Haversine `× 1.32` circuity unless `OSRM_URL` is configured.
- Intervention uplifts (`28%`, `22%`, `45%`) are modeling assumptions that require live A/B calibration.
- Capacity uses parcel counts rather than 3D volume/weight packing.
- DropWise's `0.85 × avg_cap` wave slack and `Rs 150/min` soft slot penalty prioritise `100%` on-time and lower km, which can roster extra riders on clear days (see seed 43 above).

---

## 12. Team & Credits

| Name | Role |
|---|---|
| **Anurag Kumar Singh** | Team Leader |
| **Prakhar Gupta** | Team Member |

Built independently by **Anurag Kumar Singh** and **Prakhar Gupta** for the Supply Chain, Logistics & Operations — Last-Mile Delivery Optimisation hackathon track.
