"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  Brain,
  Check,
  Download,
  FileCode2,
  Loader2,
  Moon,
  Play,
  Printer,
  Scale,
  ShieldCheck,
  Sun,
  Truck,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import { formatINR } from "@/lib/format";
import {
  DEFAULT_COST_PARAMS,
  type Cluster,
  type ConsolidatedStop,
  type CostParams,
  type DisruptionResponse,
  type Hub,
  type InterventionDecision,
  type MlMetrics,
  type MonteCarloResponse,
  type OptimiseSummary,
  type Order,
  type OrderPrediction,
  type RiderRoute,
  type SensitivityResponse,
  type ZonePenalty,
} from "@/lib/types";
import { HeroKpi } from "@/components/HeroKpi";
import { CostControls } from "@/components/CostControls";
import { WaterfallChart } from "@/components/WaterfallChart";
import { DeliveryMap } from "@/components/DeliveryMap";
import { DisruptionPanel } from "@/components/DisruptionPanel";
import { ModelTab } from "@/components/ModelTab";
import { InterventionsTab } from "@/components/InterventionsTab";
import { SimulationTab } from "@/components/SimulationTab";
import { FairnessTab } from "@/components/FairnessTab";
import { AddressModal } from "@/components/AddressModal";
import { CsvImportModal } from "@/components/CsvImportModal";
import { OndcModal } from "@/components/OndcModal";
import { OpsCopilot } from "@/components/OpsCopilot";
import { PlansTable } from "@/components/PlansTable";

type TabId = "overview" | "model" | "interventions" | "simulation" | "fairness";

export default function DropWisePage() {
  // Default to crisp Government / DPI LIGHT mode!
  const [dark, setDark] = useState(false);
  const [lang, setLang] = useState<"en" | "hi">("en");
  const [tab, setTab] = useState<TabId>("overview");
  const [activeStep, setActiveStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Scenario controls
  const [seed, setSeed] = useState(42);
  const [nOrders, setNOrders] = useState(1000);
  const [nRiders, setNRiders] = useState(28);
  const [weather, setWeather] = useState<string>("auto");

  // Cost & solver controls
  const [costParams, setCostParams] = useState<CostParams>(DEFAULT_COST_PARAMS);
  const [threshold, setThreshold] = useState(0.0);
  const [useRiderPrefs, setUseRiderPrefs] = useState(true);
  const [fairnessMode, setFairnessMode] = useState(false);
  const [isDirty, setIsDirty] = useState(false);
  const [csvOpen, setCsvOpen] = useState(false);

  // Backend scenario state
  const [hub, setHub] = useState<Hub | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [preds, setPreds] = useState<OrderPrediction[]>([]);
  const [stops, setStops] = useState<ConsolidatedStop[]>([]);
  const [clusters, setClusters] = useState<Cluster[]>([]);
  const [routes, setRoutes] = useState<RiderRoute[]>([]);
  const [baselineRoutes, setBaselineRoutes] = useState<RiderRoute[]>([]);
  const [zonePenalties, setZonePenalties] = useState<Record<string, ZonePenalty>>({});
  const [interventions, setInterventions] = useState<Record<string, InterventionDecision>>({});
  const [summary, setSummary] = useState<OptimiseSummary | null>(null);
  const [dayMeta, setDayMeta] = useState<{ day_name: string; weather: string; cod_pct: number; data_label: string; data_source: string; seed: number | null } | null>(null);

  // Differentiator & interactive filter state
  const [disruption, setDisruption] = useState<DisruptionResponse | null>(null);
  const [selectedStop, setSelectedStop] = useState<ConsolidatedStop | null>(null);
  const [selectedPincode, setSelectedPincode] = useState<string | null>(null);
  const [ondcPayload, setOndcPayload] = useState<Record<string, unknown> | null>(null);
  const [mlMetrics, setMlMetrics] = useState<MlMetrics | null>(null);
  const [mc, setMc] = useState<MonteCarloResponse | null>(null);
  const [sensitivity, setSensitivity] = useState<SensitivityResponse | null>(null);
  const [loadingMc, setLoadingMc] = useState(false);
  const [loadingSens, setLoadingSens] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  useEffect(() => {
    api.mlMetrics().then(setMlMetrics).catch(() => {});
  }, []);

  // Warn about unsaved changes before leaving the page (Item 9).
  useEffect(() => {
    if (!isDirty) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [isDirty]);

  const ordersById = useMemo(
    () => Object.fromEntries(orders.map((o) => [o.order_id, o])),
    [orders]
  );
  const predsById = useMemo(
    () => Object.fromEntries(preds.map((p) => [p.order_id, p])),
    [preds]
  );

  // Top 8 high-risk orders for instant interactive action queue
  const priorityQueue = useMemo(() => {
    return [...preds]
      .sort((a, b) => b.p_fail - a.p_fail)
      .slice(0, 8)
      .map((p) => ({
        pred: p,
        order: ordersById[p.order_id],
        interv: interventions[p.order_id],
      }))
      .filter((x) => x.order);
  }, [preds, ordersById, interventions]);

  const STEPS = [
    { id: 1, label: lang === "hi" ? "1. ऑर्डर बनाएं" : "1. Generate Day", sub: lang === "hi" ? "बेंगलुरु डेटा" : "Seeded Hub" },
    { id: 2, label: lang === "hi" ? "2. जोखिम अनुमान" : "2. Predict Risk", sub: "LightGBM + SHAP" },
    { id: 3, label: lang === "hi" ? "3. समेकन (DIGIPIN)" : "3. Consolidate", sub: "H3 + DBSCAN" },
    { id: 4, label: lang === "hi" ? "4. रूट अनुकूलन" : "4. Optimise VRP", sub: "OR-Tools VRPTW" },
    { id: 5, label: lang === "hi" ? "5. बचत डैशबोर्ड" : "5. Impact Report", sub: lang === "hi" ? "लागत और CO₂" : "₹ + CO₂ Proof" },
  ];

  const runGenerate = useCallback(async () => {
    const res = await api.generate({
      seed,
      n_orders: nOrders,
      n_riders: nRiders,
      weather: weather === "auto" ? null : weather,
    });
    setHub(res.hub);
    setOrders(res.orders_preview);
    setZonePenalties(res.zone_penalties);
    setDayMeta({
      day_name: res.day_name,
      weather: res.weather,
      cod_pct: res.counts.cod_pct,
      data_label: res.data_label,
      data_source: res.data_source,
      seed: res.seed,
    });
    setPreds([]);
    setStops([]);
    setClusters([]);
    setRoutes([]);
    setBaselineRoutes([]);
    setSummary(null);
    setDisruption(null);
    setSelectedPincode(null);
    setActiveStep(1);
  }, [seed, nOrders, nRiders, weather]);

  const runPredict = useCallback(async () => {
    const res = await api.predict();
    setPreds(res.predictions);
    setActiveStep(2);
  }, []);

  const runConsolidate = useCallback(async () => {
    const res = await api.consolidate();
    setStops(res.stops);
    setClusters(res.clusters);
    setActiveStep(3);
  }, []);

  const runOptimise = useCallback(
    async (opts?: { riderPrefs?: boolean; fairness?: boolean }) => {
      const res = await api.optimise({
        cost_params: costParams,
        risk_threshold: threshold,
        use_rider_preferences: opts?.riderPrefs ?? useRiderPrefs,
        fairness_mode: opts?.fairness ?? fairnessMode,
      });
      setSummary(res.summary);
      setRoutes(res.routes);
      setBaselineRoutes(res.baseline_routes);
      setStops(res.stops);
      setClusters(res.clusters);
      setZonePenalties(res.zone_penalties);
      setInterventions(res.intervention_decisions);
      setDisruption(null);
      setActiveStep(5);
      setIsDirty(false);
    },
    [costParams, threshold, useRiderPrefs, fairnessMode]
  );

  const handleImportCsv = async (csvText: string, filename: string, wx: string) => {
    setError(null);
    setBusy(true);
    try {
      const res = await api.importCsv({ csv_text: csvText, filename, weather: wx });
      setHub(res.hub);
      setOrders(res.orders_preview);
      setZonePenalties(res.zone_penalties);
      setDayMeta({
        day_name: res.day_name,
        weather: res.weather,
        cod_pct: res.counts.cod_pct,
        data_label: res.data_label,
        data_source: res.data_source,
        seed: res.seed,
      });
      await runPredict();
      await runConsolidate();
      await runOptimise();
      setIsDirty(true); // Mark imported session unsaved until exported
      setTab("overview");
    } finally {
      setBusy(false);
    }
  };

  const handleStep = async (stepId: number) => {
    setError(null);
    setBusy(true);
    try {
      if (stepId === 1) await runGenerate();
      else if (stepId === 2) {
        if (activeStep < 1) await runGenerate();
        await runPredict();
      } else if (stepId === 3) {
        if (activeStep < 1) await runGenerate();
        if (activeStep < 2) await runPredict();
        await runConsolidate();
      } else {
        if (activeStep < 1) await runGenerate();
        if (activeStep < 2) await runPredict();
        if (activeStep < 3) await runConsolidate();
        await runOptimise();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const runFullDemo = async () => {
    setError(null);
    setBusy(true);
    try {
      await runGenerate();
      await runPredict();
      await runConsolidate();
      await runOptimise();
      setTab("overview");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const bootedRef = useRef(false);
  useEffect(() => {
    if (bootedRef.current) return;
    bootedRef.current = true;
    runFullDemo();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const recalcTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const handleCostChange = (next: CostParams) => {
    setCostParams(next);
    setIsDirty(true);
    if (!summary) return;
    if (recalcTimer.current) clearTimeout(recalcTimer.current);
    recalcTimer.current = setTimeout(async () => {
      try {
        const res = await api.recalculate({ cost_params: next, risk_threshold: threshold });
        setSummary(res.summary);
        setInterventions(res.intervention_decisions);
      } catch {}
    }, 120);
  };

  const handleThresholdChange = (v: number) => {
    setThreshold(v);
    setIsDirty(true);
    if (!summary) return;
    if (recalcTimer.current) clearTimeout(recalcTimer.current);
    recalcTimer.current = setTimeout(async () => {
      try {
        const res = await api.recalculate({ cost_params: costParams, risk_threshold: v });
        setSummary(res.summary);
        setInterventions(res.intervention_decisions);
      } catch {}
    }, 120);
  };

  const handleToggleRiderPrefs = async (v: boolean) => {
    setUseRiderPrefs(v);
    if (!summary) return;
    setBusy(true);
    try {
      await runOptimise({ riderPrefs: v, fairness: fairnessMode });
    } finally {
      setBusy(false);
    }
  };

  const handleToggleFairness = async (v: boolean) => {
    setFairnessMode(v);
    if (!summary) return;
    setBusy(true);
    try {
      await runOptimise({ riderPrefs: useRiderPrefs, fairness: v });
    } finally {
      setBusy(false);
    }
  };

  const handleDisruption = async (opts: {
    kind: "rider_absent" | "breakdown" | "order_surge" | "road_blockage" | "flood";
    rider_id?: string;
    blocked_pincode?: string;
    count?: number;
  }) => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.disruption({
        kind: opts.kind,
        count: opts.count ?? 1,
        surge_orders: 120,
        blocked_pincode: opts.blocked_pincode || selectedPincode || "560047",
        rider_id: opts.rider_id,
      });
      setDisruption(res);
      setStops(res.stops);
      setIsDirty(true);
      setTab("overview");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleRunMc = async () => {
    setLoadingMc(true);
    try {
      const res = await api.monteCarlo({ cost_params: costParams, risk_threshold: threshold, n_days: 7, n_weeks: 200 });
      setMc(res);
    } finally {
      setLoadingMc(false);
    }
  };

  const handleRunSens = async () => {
    setLoadingSens(true);
    try {
      const res = await api.sensitivity({ cost_params: costParams, risk_threshold: threshold });
      setSensitivity(res);
    } finally {
      setLoadingSens(false);
    }
  };

  const handleExportCsv = () => {
    if (routes.length === 0) return;
    const header = ["Rider", "Vehicle", "StopSeq", "StopID", "Pincode", "DIGIPIN", "Society", "Parcels", "ETA_min_from_0900", "OnTime", "AvgRiskPct"];
    const lines = [header.join(",")];
    routes.forEach((r) => {
      r.stops.forEach((s, idx) => {
        lines.push([
          r.rider_id,
          r.vehicle_type,
          idx + 1,
          s.id,
          s.pincode ?? "",
          s.digipin ?? "",
          `"${(s.society_name ?? "").replaceAll('"', '""')}"`,
          s.parcel_count,
          s.arrival_min,
          s.on_time ? "YES" : "NO",
          ((s.p_fail_avg ?? 0) * 100).toFixed(1),
        ].join(","));
      });
    });
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `dropwise-dispatch-seed-${seed}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    setIsDirty(false);
  };

  const handleOpenOndc = async () => {
    const payload = await api.exportOndc();
    setOndcPayload(payload);
  };

  const openOrderModal = (orderId: string) => {
    const foundStop = stops.find((s) => s.order_ids.includes(orderId));
    if (foundStop) setSelectedStop(foundStop);
  };

  return (
    <div className="min-h-screen bg-canvas text-ink">
      {/* Indian Government / DPI Portal Header */}
      <header className="sticky top-0 z-30 shadow-md">
        <div className="tricolor-bar" />
        <div className="bg-[#0B3D91] text-white">
          <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3.5">
              <div className="h-12 w-12 rounded-2xl bg-white text-[#0B3D91] flex items-center justify-center shadow-lg border-2 border-amber-400">
                <Truck className="w-7 h-7" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-xl font-extrabold tracking-tight">
                    DropWise
                  </h1>
                  <span className="rounded-md bg-[#FF9933] px-2 py-0.5 text-[10px] font-extrabold text-slate-950 uppercase tracking-wide">
                    DPI Aligned
                  </span>
                  <span className="rounded-md bg-[#138808] px-2 py-0.5 text-[10px] font-bold text-white uppercase tracking-wide">
                    DIGIPIN · ONDC · ULIP
                  </span>
                </div>
                <p className="text-xs text-blue-100 mt-0.5">
                  {lang === "hi"
                    ? "लास्ट-माइल लॉजिस्टिक्स अनुकूलन पोर्टल — बेंगलुरु हब"
                    : "Last-Mile Delivery Optimisation Portal — Bengaluru Koramangala Hub"}
                  {dayMeta
                    ? ` • ${dayMeta.data_label} • ${dayMeta.day_name} • Weather: ${dayMeta.weather.replace("_", " ").toUpperCase()} • ${dayMeta.cod_pct}% COD`
                    : ` • simulated data, seed ${seed}`}
                </p>
              </div>
            </div>

            {/* Official Utility Controls */}
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => setLang(lang === "en" ? "hi" : "en")}
                className="rounded-xl bg-white/15 hover:bg-white/25 border border-white/30 px-3 py-2 text-xs font-extrabold transition"
                title="Switch English / Hindi"
              >
                {lang === "en" ? "हिन्दी / EN" : "EN / हिन्दी"}
              </button>
              <button
                onClick={handleExportCsv}
                disabled={routes.length === 0}
                className="inline-flex items-center gap-1.5 rounded-xl bg-white/15 hover:bg-white/25 border border-white/30 px-3 py-2 text-xs font-bold transition disabled:opacity-40"
              >
                <Download className="w-3.5 h-3.5" />
                {lang === "hi" ? "CSV डाउनलोड" : "Export CSV"}
              </button>
              <button
                onClick={handleOpenOndc}
                disabled={!summary}
                className="inline-flex items-center gap-1.5 rounded-xl bg-white/15 hover:bg-white/25 border border-white/30 px-3 py-2 text-xs font-bold transition disabled:opacity-40"
              >
                <FileCode2 className="w-3.5 h-3.5" />
                ONDC JSON
              </button>
              <button
                onClick={() => window.print()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-white/15 hover:bg-white/25 border border-white/30 px-3 py-2 text-xs font-bold transition"
              >
                <Printer className="w-3.5 h-3.5" />
                {lang === "hi" ? "प्रिंट रिपोर्ट" : "Print"}
              </button>
              <button
                onClick={() => setDark((d) => !d)}
                className="p-2 rounded-xl bg-white/15 hover:bg-white/25 border border-white/30 transition"
                title="Toggle Light / Dark theme"
              >
                {dark ? <Sun className="w-4 h-4 text-amber-300" /> : <Moon className="w-4 h-4" />}
              </button>
            </div>
          </div>
        </div>

        {/* Scenario Control Strip + Primary BIG Button */}
        <div className="bg-surface border-b-2 border-border">
          <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
              <label className="inline-flex items-center gap-1.5 bg-surface-2 border border-border rounded-xl px-3 py-1.5 text-muted">
                {lang === "hi" ? "ऑर्डर" : "Orders"}
                <input
                  type="number"
                  min={300}
                  max={1500}
                  step={100}
                  value={nOrders}
                  onChange={(e) => {
                    setNOrders(Number(e.target.value));
                    setIsDirty(true);
                  }}
                  className="w-14 bg-transparent font-mono font-extrabold text-ink focus:outline-none text-right"
                />
              </label>
              <label className="inline-flex items-center gap-1.5 bg-surface-2 border border-border rounded-xl px-3 py-1.5 text-muted">
                {lang === "hi" ? "राइडर्स" : "Riders"}
                <input
                  type="number"
                  min={15}
                  max={40}
                  value={nRiders}
                  onChange={(e) => {
                    setNRiders(Number(e.target.value));
                    setIsDirty(true);
                  }}
                  className="w-10 bg-transparent font-mono font-extrabold text-ink focus:outline-none text-right"
                />
              </label>
              <select
                value={weather}
                onChange={(e) => {
                  setWeather(e.target.value);
                  setIsDirty(true);
                }}
                className="bg-surface-2 border border-border rounded-xl px-3 py-1.5 text-ink font-semibold focus:outline-none"
              >
                <option value="auto">Weather: Auto</option>
                <option value="clear">Clear</option>
                <option value="rain">Rain</option>
                <option value="heavy_rain">Heavy Rain</option>
              </select>
              <label className="inline-flex items-center gap-1.5 bg-surface-2 border border-border rounded-xl px-3 py-1.5 text-muted">
                Seed
                <input
                  type="number"
                  min={1}
                  value={seed}
                  onChange={(e) => {
                    setSeed(Number(e.target.value));
                    setIsDirty(true);
                  }}
                  className="w-12 bg-transparent font-mono font-extrabold text-ink focus:outline-none text-right"
                />
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {isDirty && (
                <span className="rounded-lg bg-amber-100 border border-amber-300 px-2.5 py-1 text-[11px] font-bold text-amber-900">
                  Unsaved changes
                </span>
              )}
              <button
                onClick={() => setCsvOpen(true)}
                className="gov-btn-outline px-4 py-2 text-xs"
              >
                <Upload className="w-4 h-4" />
                Import CSV
              </button>
              <button
                onClick={runFullDemo}
                disabled={busy}
                className="gov-btn-green px-6 py-2.5 text-sm uppercase tracking-wide"
              >
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4 fill-white" />}
                {busy
                  ? lang === "hi" ? "प्रक्रिया जारी…" : "Optimising…"
                  : lang === "hi" ? "पूरा अनुकूलन चलाएं" : "Run Full Optimisation"}
              </button>
              <button
                onClick={() => {
                  setTab("simulation");
                  handleRunMc();
                }}
                disabled={loadingMc}
                className="gov-btn-primary px-5 py-2.5 text-sm"
              >
                <BarChart3 className="w-4 h-4" />
                {lang === "hi" ? "200-सप्ताह प्रमाण" : "200-Week MC"}
              </button>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-[1440px] mx-auto px-4 sm:px-6 py-5 space-y-5">
        {error && (
          <div className="rounded-xl border-2 border-rose-400 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-800">
            API Error: {error}
          </div>
        )}

        {/* BIG 5-Step Clickable Mission Control Bar */}
        <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5 no-print">
          {STEPS.map((st) => {
            const done = activeStep >= st.id;
            return (
              <button
                key={st.id}
                onClick={() => handleStep(st.id)}
                disabled={busy}
                className={`rounded-2xl border-2 p-3 text-left transition shadow-sm active:scale-[0.98] disabled:opacity-60 ${
                  done
                    ? "border-[#138808] bg-green-50/80 dark:bg-green-500/15"
                    : "border-border bg-surface hover:border-[#0B3D91]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-extrabold text-ink">{st.label}</span>
                  <span
                    className={`inline-flex items-center justify-center h-6 w-6 rounded-full font-mono text-xs font-bold ${
                      done ? "bg-[#138808] text-white" : "bg-surface-2 text-muted border border-border"
                    }`}
                  >
                    {done ? <Check className="w-3.5 h-3.5" /> : st.id}
                  </span>
                </div>
                <div className="mt-1 text-[11px] font-medium text-muted">{st.sub}</div>
              </button>
            );
          })}
        </section>

        {/* Official Headline KPI + 6 Tiles (incl. CO₂ & Fuel!) */}
        <HeroKpi summary={summary} loading={busy} lang={lang} />

        {/* Big Navigation Tabs */}
        <nav className="flex flex-wrap items-center gap-2 no-print">
          {[
            { id: "overview" as const, label: lang === "hi" ? "अवलोकन और मानचित्र" : "Overview & Map", icon: Activity },
            { id: "model" as const, label: lang === "hi" ? "ML मॉडल और SHAP" : "ML Model & SHAP", icon: Brain },
            { id: "interventions" as const, label: lang === "hi" ? "हस्तक्षेप सिमुलेटर" : "Interventions", icon: ShieldCheck },
            { id: "simulation" as const, label: lang === "hi" ? "200-सप्ताह MC और संवेदनशीलता" : "200-Week MC & Tornado", icon: BarChart3 },
            { id: "fairness" as const, label: lang === "hi" ? "राइडर संतुलन और ज़ोन" : "Fairness & Zones", icon: Scale },
          ].map((t) => {
            const Icon = t.icon;
            const isActive = tab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={`inline-flex items-center gap-2 rounded-xl px-5 py-3 text-sm font-bold border-2 transition shadow-sm ${
                  isActive
                    ? "bg-[#0B3D91] border-[#0B3D91] text-white"
                    : "bg-surface border-border text-ink hover:border-[#0B3D91]"
                }`}
              >
                <Icon className="w-4 h-4" />
                {t.label}
              </button>
            );
          })}
        </nav>

        {/* Active Tab Content */}
        {tab === "overview" && (
          <div className="space-y-5">
            <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
              <div className="xl:col-span-3 space-y-4">
                <CostControls
                  params={costParams}
                  threshold={threshold}
                  useRiderPrefs={useRiderPrefs}
                  fairnessMode={fairnessMode}
                  busy={busy}
                  onChangeParams={handleCostChange}
                  onChangeThreshold={handleThresholdChange}
                  onToggleRiderPrefs={handleToggleRiderPrefs}
                  onToggleFairness={handleToggleFairness}
                />
                <DisruptionPanel
                  busy={busy}
                  active={disruption?.disruption ?? null}
                  routes={routes}
                  onTrigger={handleDisruption}
                  onClear={() => setDisruption(null)}
                />
              </div>

              <div className="xl:col-span-9 space-y-4">
                {summary && <PlansTable plans={summary.plans_comparison} />}
                <DeliveryMap
                  dark={dark}
                  hub={hub}
                  stops={stops}
                  clusters={clusters}
                  routes={routes}
                  baselineRoutes={baselineRoutes}
                  beforeRoutes={disruption?.before_routes ?? null}
                  afterRoutes={disruption?.after_routes ?? null}
                  changedRiders={disruption?.disruption.changed_riders ?? []}
                  selectedPincode={selectedPincode}
                  onClearPincode={() => setSelectedPincode(null)}
                  onSelectStop={setSelectedStop}
                />
                {summary && <WaterfallChart waterfall={summary.waterfall} />}
              </div>
            </div>

            {/* Interactive Pincode Leaderboard + High-Risk Action Queue */}
            {summary && (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                {/* Pincode Risk Leaderboard */}
                <div className="lg:col-span-5 rounded-2xl border-2 border-border bg-surface p-4 shadow-sm overflow-x-auto">
                  <div className="flex items-center justify-between mb-3">
                    <div>
                      <h3 className="text-sm font-extrabold text-[#0B3D91] dark:text-sky-400">
                        Pincode Risk Leaderboard
                      </h3>
                      <p className="text-xs text-muted">Click any pincode to filter the map</p>
                    </div>
                    {selectedPincode && (
                      <button
                        onClick={() => setSelectedPincode(null)}
                        className="text-xs font-bold text-[#0B3D91] underline"
                      >
                        Clear filter
                      </button>
                    )}
                  </div>
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b-2 border-border text-muted text-left">
                        <th className="py-2 font-bold">Pincode / Area</th>
                        <th className="py-2 font-bold text-right">Orders</th>
                        <th className="py-2 font-bold text-right">COD</th>
                        <th className="py-2 font-bold text-right">Exp. Fails</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(summary.pincode_risk ?? []).map((row) => {
                        const active = selectedPincode === row.pincode;
                        return (
                          <tr
                            key={row.pincode}
                            onClick={() => setSelectedPincode(active ? null : row.pincode)}
                            className={`border-b border-border/60 cursor-pointer transition ${
                              active ? "bg-[#0B3D91]/10 font-bold" : "hover:bg-surface-2"
                            }`}
                          >
                            <td className="py-2.5">
                              <div className="font-mono font-bold text-ink">{row.pincode}</div>
                              <div className="text-[11px] text-muted">{row.area}</div>
                            </td>
                            <td className="py-2.5 text-right font-mono">{row.orders}</td>
                            <td className="py-2.5 text-right font-mono">{row.cod_pct.toFixed(0)}%</td>
                            <td className="py-2.5 text-right">
                              <span className="rounded-md bg-rose-100 text-rose-800 border border-rose-300 px-2 py-0.5 font-mono font-bold">
                                {row.expected_failures.toFixed(1)} ({(row.avg_p_fail * 100).toFixed(0)}%)
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                {/* High-Risk Priority Action Queue */}
                <div className="lg:col-span-7 rounded-2xl border-2 border-border bg-surface p-4 shadow-sm overflow-x-auto">
                  <div className="flex items-center justify-between mb-3">
                    <div>
                      <h3 className="text-sm font-extrabold text-[#0B3D91] dark:text-sky-400">
                        High-Risk Dispatch Action Queue
                      </h3>
                      <p className="text-xs text-muted">
                        Click any order to launch SHAP, DIGIPIN fix &amp; bilingual WhatsApp/UPI prompt
                      </p>
                    </div>
                  </div>
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b-2 border-border text-muted text-left">
                        <th className="py-2 font-bold">Order / Area</th>
                        <th className="py-2 font-bold text-right">Value</th>
                        <th className="py-2 font-bold text-right">Risk</th>
                        <th className="py-2 font-bold">Recommended Action</th>
                        <th className="py-2 font-bold text-right">Inspect</th>
                      </tr>
                    </thead>
                    <tbody>
                      {priorityQueue.map(({ pred, order, interv }) => (
                        <tr key={pred.order_id} className="border-b border-border/60 hover:bg-surface-2">
                          <td className="py-2">
                            <div className="font-mono font-bold text-ink">{pred.order_id}</div>
                            <div className="text-[11px] text-muted">{order.area} • {order.address_type.replace("_", " ")}</div>
                          </td>
                          <td className="py-2 text-right font-mono">
                            <div>{formatINR(order.order_value_inr, 0)}</div>
                            <div className="text-[10px] font-bold text-muted">{order.payment_mode}</div>
                          </td>
                          <td className="py-2 text-right font-mono">
                            <span className="rounded-md bg-rose-100 border border-rose-300 px-2 py-0.5 font-extrabold text-rose-800">
                              {(pred.p_fail * 100).toFixed(0)}%
                            </span>
                          </td>
                          <td className="py-2">
                            <span className="font-semibold text-[#138808]">
                              {interv?.label ?? "No action"}
                            </span>
                            {interv && interv.net_benefit_inr > 0 && (
                              <span className="ml-1.5 font-mono text-[11px] text-muted">
                                (+{formatINR(interv.net_benefit_inr, 0)})
                              </span>
                            )}
                          </td>
                          <td className="py-2 text-right">
                            <button
                              onClick={() => openOrderModal(pred.order_id)}
                              className="rounded-lg bg-[#0B3D91] hover:bg-[#082d6e] text-white px-2.5 py-1 text-[11px] font-bold transition"
                            >
                              Open
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "model" && <ModelTab metrics={mlMetrics} />}

        {tab === "interventions" && (
          <InterventionsTab summary={summary} threshold={threshold} />
        )}

        {tab === "simulation" && (
          <SimulationTab
            mc={mc}
            sensitivity={sensitivity}
            loadingMc={loadingMc}
            loadingSens={loadingSens}
            onRunMc={handleRunMc}
            onRunSensitivity={handleRunSens}
          />
        )}

        {tab === "fairness" && (
          <FairnessTab
            summary={summary}
            routes={routes}
            zonePenalties={zonePenalties}
            fairnessMode={fairnessMode}
          />
        )}
      </main>

      {/* Clean Official Portal Footer */}
      <footer className="mt-8 border-t-2 border-border bg-surface py-4 text-center text-xs text-muted no-print">
        <div className="max-w-[1440px] mx-auto px-4 flex flex-wrap items-center justify-between gap-2">
          <span>
            <strong>DropWise</strong> — {dayMeta?.data_label ?? `simulated data, seed ${seed}`} • All metrics computed by backend API
          </span>
          <span className="font-mono">
            DIGIPIN · ONDC Beckn 1.2 · LightGBM + SHAP · Google OR-Tools VRPTW
          </span>
        </div>
      </footer>

      <AddressModal
        stop={selectedStop}
        ordersById={ordersById}
        predsById={predsById}
        interventions={interventions}
        onClose={() => setSelectedStop(null)}
      />

      <CsvImportModal
        open={csvOpen}
        onClose={() => setCsvOpen(false)}
        onImported={handleImportCsv}
      />

      <OndcModal payload={ondcPayload} onClose={() => setOndcPayload(null)} />

      <div className="no-print">
        <OpsCopilot />
      </div>
    </div>
  );
}
