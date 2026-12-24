# DropWise — 3-Minute Demo Script & Judge Q&A

**Pre-demo setup:** Start backend (`uvicorn`) and frontend (`npm run dev`), open `http://localhost:3000`. The dashboard opens on `simulated data, seed 42` (`1,000` orders, `28` riders available). All numbers below come from `PYTHONPATH=. python -m sim.benchmark --repeats 5` and `POST /plan`.

---

## 3-Minute Demo (Numbered Steps)

1. **0:00 – 0:25 | Four-Plan Table & Honest Headline**
   - **Screen to show:** **Overview & Map** tab — top **Hero KPI card** and **Four-Plan Comparison** table.
   - **Say:** *"Most hackathon routing demos only beat a strawman single-load dispatch. DropWise shows four plans side by side on the same 1,000 Bengaluru orders: (a) today's dispatch at Rs 65.58, (b) consolidation only at Rs 62.56, (c) a strong hand-planned 3-wave baseline at Rs 39.96, and (d) DropWise at Rs 36.54 — saving Rs 3.42 per successful delivery against manual waves and Rs 29.04 versus today."*

2. **0:25 – 0:55 | Planned vs Measured & 4-Term Waterfall**
   - **Screen to show:** **Four-Plan Comparison** table (`Plan / Meas / Δ` columns) and **Cost per Successful Delivery Waterfall**.
   - **Say:** *"Every plan is replayed on a separate ground-truth simulator with weather, zone friction, and ±15-minute slot windows. Our waterfall breaks the gap from manual waves (c) to DropWise (d) into rider shifts, fuel, reattempts, return-to-sender, and actions — and any term that gets pricier is shown in red as a cost increase, never hidden with `Math.abs`."*

3. **0:55 – 1:25 | Wave-Colored Map & Offline Resilience**
   - **Screen to show:** **Bengaluru Dispatch Map** (toggle `DropWise Waves` vs `Today (a)` and `Stop list`).
   - **Say:** *"Each trip is drawn as its own polyline colored by dispatch wave — blue morning, saffron afternoon, green evening. If map tiles fail offline, the app keeps routes and stops on a plain grid with a clear notice and a full stops list below."*

4. **1:25 – 1:55 | Failure Prediction, SHAP & 3 Net-Positive Actions**
   - **Screen to show:** **Interventions** tab — summary cards and **All Orders** table.
   - **Say:** *"Our calibrated LightGBM model (`ROC-AUC 0.7227`) scores every order with top-3 plain-language SHAP reasons and chooses among three actions: confirm slot by call (Rs 8), deliver in another wave (Rs 6), or hold at the nearest store (Rs 15). An action is only recommended when expected benefit exceeds cost."*

5. **1:55 – 2:20 | Mid-Morning Re-Plan (Affected Trips Only)**
   - **Screen to show:** Left sidebar **Mid-Morning Re-Plan** → pick a rider, click **Unavailable**, or pick `560047`, click **Flooded**.
   - **Say:** *"When a rider drops out or Ejipura floods mid-morning, DropWise freezes unaffected trips and re-plans only the affected ones — showing the exact cost of disruption in rupees, orders moved, on-time change, and solve time."*

6. **2:20 – 2:40 | 200-Week Paired Monte Carlo & CSV Import**
   - **Screen to show:** **200-Week MC & Tornado** tab → distribution histogram; briefly open **Import CSV** modal.
   - **Say:** *"Across 200 paired 7-day weeks sharing identical random numbers, DropWise saves a mean of Rs 0.18 per delivery vs manual waves (p5 Rs -0.54, p95 Rs 0.90) and is cheaper in 69.5% of weeks. Operators can also upload real CSVs with automatic variant mapping and a full list of unmapped columns."*

7. **2:40 – 3:00 | API-Only Operations Assistant**
   - **Screen to show:** Click **Operations Assistant** → click `"What happens if two riders call in sick?"`.
   - **Say:** *"The assistant makes zero external LLM calls and only quotes numbers returned by backend API queries — showing the exact endpoints it called, and saying so honestly when the API has no data."*

---

## 8 Likely Judge Questions & Grounded Answers

1. **Why is your headline saving only Rs 3.42 on seed 42 instead of 35%?**
   - *"Because we measure against a strong manual 3-wave baseline (c) (`Rs 39.96`), not just single-load dispatch (`Rs 65.58`). Versus today's single-load dispatch (a), DropWise saves **Rs 29.04/delivery** on seed 42 rain and **Rs 25.77/delivery** averaged over seeds 42–46."*

2. **Does DropWise ever lose money against manual waves?**
   - *"Yes — and we show it openly. On clear-day seed 43, DropWise rosters `11` riders vs `8` for manual waves to cut distance from `531.3` to `375.6 km` and hit `100.0%` on-time, which costs **Rs 34.62 vs Rs 33.67 (`-Rs 0.95`/delivery)**. Across 200 paired 7-day weeks, DropWise is cheaper in **69.5%** of weeks."*

3. **How do you know your savings aren't just the solver grading its own homework?**
   - *"All four plans are replayed on `measure_routes()` using true zone friction and weather multipliers, and every table shows `Planned / Measured / Δ` side by side."*

4. **How fast is it for 1,000 orders, and what if OR-Tools fails on one sector?**
   - *"The live `POST /plan` call for `1,000` orders (`seed 42`, `rain`) solved in **`1,344 ms`** with **`0` dropped stops**. Across all 5 benchmark seeds, max solve time was **`1,592 ms`**. If any sector raises an exception or drops stops, a deterministic single-trip fallback catches them."*

5. **How accurate is your failed-delivery model?**
   - *"Trained with strict day-grouped splits (no overlap with demo or Monte Carlo seeds) on `10,000` orders, calibrated on `3,000`, and tested on `3,000` held-out orders (`2001–2003`, prevalence `0.202`): **ROC-AUC `0.7227`**, **PR-AUC `0.3874`**, **Brier `0.1432 → 0.1438` (`isotonic`)**."*

6. **How is cost per delivery defined?**
   - *"`(rider shifts + fuel + reattempts + return-to-sender + actions) / successful deliveries`, using `Rs 1,485` per rostered rider-day (`9h × Rs 165`), `Rs 3.80/km`, `Rs 65` reattempt, and `Rs 145` RTO."*

7. **Can an ops team plug in real order data today?**
   - *"Yes. Click **Import CSV** to download the template, upload a CSV with common column variants (like `latitude`, `pin_code`, `slot_from`), inspect every unmapped column, and optimise directly."*

8. **Does the app require internet access or paid API keys at runtime?**
   - *"No. Google Fonts are removed, the Operations Assistant uses zero external LLM calls, and the map gracefully falls back to a vector grid + stop list if OSM tiles are unreachable."*
