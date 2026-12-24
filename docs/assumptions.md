# DropWise Assumptions & Modeling Notes

Every number shown in DropWise is computed by the backend using either a **seeded synthetic Bengaluru dataset** (`simulated data, seed N`) or an **imported CSV**. Nothing is fabricated or fetched from paid external APIs at runtime.

## 1. Geography, Waves & Fleet
- **Hub:** Koramangala Micro-Hub (`12.9352, 77.6245`, `560034`).
- **Coverage:** 7 Bengaluru pincodes (`560034`, `560095`, `560102`, `560038`, `560047`, `560068`, `560103`).
- **Default day:** 1,000 orders/day (~72% clustered in 35 residential societies/markets, ~28% independent houses), 28 available 2W riders (mixed EV / petrol, parcel capacity 46–62).
- **Dispatch waves:** 3 waves of `180 minutes` each starting from `09:00`:
  - Wave 1 (Morning): `09:00–12:00` (`0–180 min`)
  - Wave 2 (Afternoon): `12:00–15:00` (`180–360 min`)
  - Wave 3 (Evening): `15:00–18:00` (`360–540 min`)
  - A rider may serve multiple waves and is paid **one full shift per day**.
- **On-time definition:** Parcel is handed over inside the customer's slot `± 15 minutes`, counting any planned waiting time at the door (`arrival_min + wait_min`).
- **DIGIPIN:** India Post 4×4 hierarchical grid (`23456789CFJKLMPT`), precision 10 (~3.8 m) for addresses and precision 8 (~60 m) for consolidation.

## 2. Travel Matrix & Ground-Truth Replay
- **Distance:** Haversine × `1.32` Bengaluru road circuity factor.
- **Base speed:** `18 km/h` average before multipliers.
- **Weather speed multipliers:** `clear = 1.00×`, `rain = 1.24×`, `heavy_rain = 1.48×`.
- **Learned zone friction (planning) vs true zone friction (ground truth):**
  - Planners with rider-preference mode ON use penalties estimated from 14 days of simulated GPS traces.
  - Every plan — (a), (b), (c), and (d) — is replayed on `measure_routes()` using `TRUE_ZONE_FRICTION` (`560034: 1.02×`, `560095: 1.05×`, `560102: 1.00×`, `560038: 1.14×`, `560047: 1.28×`, `560068: 1.20×`, `560103: 1.16×`).
- **Flood / road blockage:** Multiplies distance by `1.38×` and travel time by `1.65×` on edges entering or leaving the flooded pincode.

## 3. Cost Model & Prices (`sim/cost_model.py`)
| Parameter | Value | Notes |
|---|---|---|
| Rider shift pay | **Rs 1,485 / rider-day** | `9 hours × Rs 165 / hour`, paid once per rostered rider regardless of trip length |
| Fuel / energy | **Rs 3.80 / km** | Blended petrol 2W + EV energy cost |
| Reattempt | **Rs 65 / attempt** | Charged when first attempt fails |
| Return-to-sender (RTO) | **Rs 145 / order** | Forward + reverse logistics when attempt 2 also fails |
| Second-attempt fail factor | **0.72** | `p2 = clamp(p * 1.15, 0.20, 0.92) * 0.72` |
| Off-window fail bump | **+0.08** | Added to `p_fail` when a delivery misses its slot `± 15 min` |
| Solver slot-miss planning price | **Rs 150 / min** | Used only inside OR-Tools soft constraints; never added to reported costs |

**Cost per delivery formula:**
```text
cost_per_delivery = (rider_shifts + fuel + reattempts + return_to_sender + actions)
                    / successful_deliveries
```
Where `successful_deliveries` counts orders delivered on attempt 1 or attempt 2 (excluding RTOs).

## 4. Four Plans Compared Side by Side
- **(a) Today (`1 load/rider`):** Raw unconsolidated orders, pincode-sorted, greedy nearest-neighbour, one departure per rider.
- **(b) Consolidation only:** Society/DIGIPIN-8 consolidated stops, still one load per rider.
- **(c) Manual 3 waves (strong baseline):** Consolidated stops grouped into 3 waves by slot, stops sorted by pincode within each wave, **riders sorted by capacity descending**, greedy nearest-neighbour.
- **(d) DropWise optimiser:** Consolidated stops + parallel sector Google OR-Tools VRPTW across 3 waves + pre-dispatch actions.

**Headline saving** is always `(c) - (d)`. **Versus today** is `(a) - (d)`. Negative savings are shown honestly as cost increases (no `Math.abs` masking).

## 5. Pre-Dispatch Actions (`backend/app/opt/interventions.py`)
Only three actions are modeled, and an action is recommended **strictly when `expected_benefit > action_cost`**:

| Action | Cost | Modeled Relative Risk Reduction | Eligibility |
|---|---:|---:|---|
| Confirm slot by call (`confirm_call`) | **Rs 8** | 28% | All orders |
| Deliver in another wave (`move_wave`) | **Rs 6** | 22% | Orders with a specific slot (not `any`) |
| Hold at nearest store (`hold_store`) | **Rs 15** | 45% | `p_fail >= 0.40` or `landmark_only` address |

Uplifts are modeling assumptions and must be validated via live A/B testing in production.

## 6. CSV Import Heuristics (`backend/app/importer.py`)
- Required columns: `order_id`, `lat`, `lng`, `pincode`, `slot_start`, `slot_end`, `cod_amount`, `weight_gm`, `phone_verified`.
- Common header variants are auto-mapped (e.g. `latitude`, `lon`/`long`, `pin`/`pin_code`, `slot_from`/`slot_to`, `cod`, `weight_g`/`weight_kg`, `otp_verified`). If `weight_kg` is mapped, values are converted `× 1000` to grams.
- Every unmapped column is listed explicitly before import.
- Because real CSVs lack historical address-quality scores and prior-failure counts, the importer uses conservative proxies: `phone_verified = true` → `address_quality_score = 0.82, prior_failures = 0`; `false` → `0.55, prior_failures = 1`.
- Fleet size for imported CSVs defaults to `max(4, min(40, ceil(n_orders / 36)))` riders of 55-parcel capacity unless overridden.

## 7. Robustness & Offline Rules
- **Parallel solver:** Splits large days into angular sectors solved with at most `min(n_sectors, os.cpu_count())` workers.
- **Sector fallback:** If a sector raises an exception or leaves any stop unassigned, those stops fall back to a deterministic single-trip greedy plan so no order is ever silently dropped.
- **Offline runtime:** No `next/font/google` (uses system font stack), no external LLM calls in the Operations Assistant, and MapLibre falls back to a plain vector grid + stops list if OSM tiles cannot load.

## 8. Known Limitations
- Synthetic demand is ~72% clustered in societies; sparser suburban/rural areas will see smaller consolidation gains.
- Road distances use Haversine × circuity rather than live traffic routing unless `OSRM_URL` is configured.
- Parcel capacity uses parcel counts rather than 3D volume/weight packing.
- DropWise's `0.85 × avg_cap` wave slack and `Rs 150/min` soft slot penalty favour `100%` on-time and lower km; on clear days (e.g., seed 43), this can roster extra riders and cost slightly more than manual waves (c).
