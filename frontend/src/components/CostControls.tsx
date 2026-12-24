"use client";

import { Navigation, RotateCcw, Scale, SlidersHorizontal } from "lucide-react";
import { DEFAULT_COST_PARAMS, type CostParams } from "@/lib/types";

export function CostControls({
  params,
  threshold,
  useRiderPrefs,
  fairnessMode,
  busy,
  onChangeParams,
  onChangeThreshold,
  onToggleRiderPrefs,
  onToggleFairness,
}: {
  params: CostParams;
  threshold: number;
  useRiderPrefs: boolean;
  fairnessMode: boolean;
  busy: boolean;
  onChangeParams: (next: CostParams) => void;
  onChangeThreshold: (v: number) => void;
  onToggleRiderPrefs: (v: boolean) => void;
  onToggleFairness: (v: boolean) => void;
}) {
  const sliders: {
    key: keyof CostParams;
    label: string;
    unit: string;
    min: number;
    max: number;
    step: number;
  }[] = [
    { key: "rider_hourly_inr", label: "Rider Wage (×9h shift)", unit: "Rs/hr", min: 80, max: 350, step: 5 },
    { key: "fuel_per_km_inr", label: "Fuel / EV Energy", unit: "Rs/km", min: 1, max: 12, step: 0.2 },
    { key: "reattempt_cost_inr", label: "Re-attempt Cost", unit: "Rs", min: 20, max: 180, step: 5 },
    { key: "rto_cost_inr", label: "RTO (Fwd + Rev)", unit: "Rs", min: 50, max: 350, step: 5 },
  ];

  return (
    <div className="rounded-2xl border-2 border-border bg-surface p-4 shadow-sm">
      <div className="flex items-center justify-between mb-3 pb-2 border-b border-border">
        <div className="flex items-center gap-2">
          <div className="p-1.5 rounded-lg bg-[#0B3D91]/10 text-[#0B3D91] dark:text-sky-400">
            <SlidersHorizontal className="w-4 h-4" />
          </div>
          <h3 className="text-sm font-bold text-ink">Cost Parameters</h3>
        </div>
        <button
          onClick={() => {
            onChangeParams(DEFAULT_COST_PARAMS);
            onChangeThreshold(0);
          }}
          className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface-2 px-2.5 py-1 text-xs font-semibold text-ink hover:border-[#0B3D91] transition"
        >
          <RotateCcw className="w-3 h-3" />
          Reset
        </button>
      </div>

      <div className="space-y-3.5">
        {sliders.map((s) => (
          <div key={s.key}>
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="font-semibold text-muted">{s.label}</span>
              <span className="rounded-md bg-surface-2 border border-border px-2 py-0.5 font-mono font-bold text-[#0B3D91] dark:text-sky-400">
                {s.key === "fuel_per_km_inr" ? (params[s.key] ?? 0).toFixed(1) : (params[s.key] ?? 0).toFixed(0)} {s.unit}
              </span>
            </div>
            <input
              type="range"
              min={s.min}
              max={s.max}
              step={s.step}
              value={params[s.key] ?? 0}
              onChange={(e) => onChangeParams({ ...params, [s.key]: Number(e.target.value) })}
              className="w-full cursor-pointer"
            />
          </div>
        ))}

        <div className="pt-2.5 border-t border-border">
          <div className="flex items-center justify-between text-xs mb-1">
            <span className="font-semibold text-muted">Min Action Risk Filter</span>
            <span className="rounded-md bg-amber-100 border border-amber-300 px-2 py-0.5 font-mono font-bold text-amber-900">
              ≥ {(threshold * 100).toFixed(0)}% risk
            </span>
          </div>
          <input
            type="range"
            min={0.0}
            max={0.65}
            step={0.05}
            value={threshold}
            onChange={(e) => onChangeThreshold(Number(e.target.value))}
            className="w-full cursor-pointer"
          />
        </div>

        {/* Big tactile toggle buttons */}
        <div className="pt-2.5 border-t border-border grid grid-cols-1 gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => onToggleRiderPrefs(!useRiderPrefs)}
            className={`w-full flex items-center justify-between rounded-xl border-2 px-3 py-2.5 text-xs font-bold transition ${
              useRiderPrefs
                ? "border-[#0B3D91] bg-[#0B3D91]/10 text-[#0B3D91] dark:border-sky-400 dark:bg-sky-500/15 dark:text-sky-300"
                : "border-border bg-surface-2 text-muted hover:text-ink"
            }`}
          >
            <span className="inline-flex items-center gap-2">
              <Navigation className="w-4 h-4" />
              Rider-Aware Zone Penalties
            </span>
            <span className="font-mono">{useRiderPrefs ? "ON" : "OFF"}</span>
          </button>

          <button
            type="button"
            disabled={busy}
            onClick={() => onToggleFairness(!fairnessMode)}
            className={`w-full flex items-center justify-between rounded-xl border-2 px-3 py-2.5 text-xs font-bold transition ${
              fairnessMode
                ? "border-[#138808] bg-green-50 text-[#138808] dark:border-green-400 dark:bg-green-500/15 dark:text-green-300"
                : "border-border bg-surface-2 text-muted hover:text-ink"
            }`}
          >
            <span className="inline-flex items-center gap-2">
              <Scale className="w-4 h-4" />
              Rider Fairness (Capped Hrs)
            </span>
            <span className="font-mono">{fairnessMode ? "ON" : "OFF"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
