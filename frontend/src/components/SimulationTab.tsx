"use client";

import { Play } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatINR, formatSignedINR } from "@/lib/format";
import type { MonteCarloResponse, SensitivityResponse } from "@/lib/types";

export function SimulationTab({
  mc,
  sensitivity,
  loadingMc,
  loadingSens,
  onRunMc,
  onRunSensitivity,
}: {
  mc: MonteCarloResponse | null;
  sensitivity: SensitivityResponse | null;
  loadingMc: boolean;
  loadingSens: boolean;
  onRunMc: () => void;
  onRunSensitivity: () => void;
}) {
  const wp = mc?.weekly_paired;
  const dailyChart = mc?.daily.map((d) => ({
    day: `${d.day_name} (${d.weather === "clear" ? "clr" : "rain"})`,
    "Today (a)": d.baseline.cost_per_delivery_inr,
    "Manual Waves (c)": d.manual_waves.cost_per_delivery_inr,
    "DropWise (d)": d.optimised.cost_per_delivery_inr,
  })) ?? [];

  const tornadoChart = sensitivity?.tornado.map((t) => ({
    factor: t.factor,
    Low: t.low_delta_inr,
    High: t.high_delta_inr,
  })) ?? [];

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border-2 border-border bg-surface p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h4 className="text-sm font-extrabold text-[#0B3D91] dark:text-sky-400">
              200-Week Paired Monte Carlo Simulation (7 Days / Week)
            </h4>
            <p className="text-xs text-muted">
              DropWise (d) and Manual Waves baseline (c) draw from the exact same random numbers in every simulated week.
            </p>
          </div>
          <button
            onClick={onRunMc}
            disabled={loadingMc}
            className="gov-btn-green px-4 py-2 text-xs"
          >
            <Play className="w-3.5 h-3.5" />
            {loadingMc ? "Simulating 200 weeks…" : mc ? "Re-run 200 Weeks" : "Run 200-Week MC"}
          </button>
        </div>

        {wp && (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              {[
                {
                  label: "Mean Saving / Delivery vs (c)",
                  value: formatSignedINR(wp.mean_saving_per_delivery_inr, 2),
                  note: `${wp.n_weeks} paired 7-day weeks`,
                  cls: wp.mean_saving_per_delivery_inr >= 0 ? "text-[#138808]" : "text-rose-600",
                },
                {
                  label: "5th Percentile",
                  value: formatSignedINR(wp.p5_saving_per_delivery_inr, 2),
                  note: "Lower tail (p5)",
                  cls: wp.p5_saving_per_delivery_inr >= 0 ? "text-ink" : "text-rose-600",
                },
                {
                  label: "95th Percentile",
                  value: formatSignedINR(wp.p95_saving_per_delivery_inr, 2),
                  note: "Upper tail (p95)",
                  cls: "text-ink",
                },
                {
                  label: "Weeks DropWise Is Cheaper",
                  value: `${wp.dropwise_cheaper_pct.toFixed(1)}%`,
                  note: `${formatINR(wp.mean_baseline_cpd_inr, 2)} (c) vs ${formatINR(wp.mean_dropwise_cpd_inr, 2)} (d)`,
                  cls: "text-[#0B3D91] dark:text-sky-400",
                },
              ].map((k) => (
                <div key={k.label} className="rounded-xl border border-border bg-surface-2 p-3">
                  <div className="text-[11px] font-semibold text-muted">{k.label}</div>
                  <div className={`mt-1 text-xl font-extrabold font-mono ${k.cls}`}>{k.value}</div>
                  <div className="text-[10px] text-muted">{k.note}</div>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div>
                <div className="text-xs font-bold text-ink mb-2">
                  Distribution of Weekly Saving / Delivery vs Baseline (c)
                </div>
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={wp.histogram} margin={{ top: 8, right: 8, left: -12, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                      <XAxis dataKey="bin_label" tick={{ fill: "#64748b", fontSize: 10 }} tickFormatter={(v) => `Rs ${v}`} />
                      <YAxis tick={{ fill: "#64748b", fontSize: 10 }} />
                      <ReferenceLine x="0.00" stroke="#475569" />
                      <Tooltip
                        contentStyle={{ backgroundColor: "var(--surface)", borderColor: "var(--border)", borderRadius: 10, fontSize: 12 }}
                        formatter={(v: unknown) => [`${v} weeks`, "Count"]}
                        labelFormatter={(l) => `Saving bin: Rs ${l} / delivery`}
                      />
                      <Bar dataKey="count" name="Weeks" radius={[4, 4, 0, 0]}>
                        {wp.histogram.map((b, i) => (
                          <Cell key={i} fill={b.is_saving ? "#138808" : "#dc2626"} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div>
                <div className="text-xs font-bold text-ink mb-2">
                  7-Day Cost / Delivery (Today vs Manual Waves vs DropWise)
                </div>
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={dailyChart} margin={{ top: 8, right: 8, left: -12, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                      <XAxis dataKey="day" tick={{ fill: "#64748b", fontSize: 10 }} />
                      <YAxis tick={{ fill: "#64748b", fontSize: 10 }} tickFormatter={(v) => `Rs ${v}`} />
                      <Tooltip contentStyle={{ backgroundColor: "var(--surface)", borderColor: "var(--border)", borderRadius: 10, fontSize: 12 }} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="Today (a)" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="Manual Waves (c)" fill="#e67e00" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="DropWise (d)" fill="#0B3D91" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </>
        )}
      </div>

      <div className="rounded-2xl border-2 border-border bg-surface p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h4 className="text-sm font-extrabold text-[#0B3D91] dark:text-sky-400">Sensitivity Tornado Chart</h4>
            <p className="text-xs text-muted">
              How Rs saved/delivery vs (c) shifts when COD share, failure rate, and fleet size vary
            </p>
          </div>
          <button
            onClick={onRunSensitivity}
            disabled={loadingSens}
            className="gov-btn-outline px-3.5 py-2 text-xs"
          >
            <Play className="w-3.5 h-3.5 text-[#0B3D91]" />
            {loadingSens ? "Sweeping…" : sensitivity ? "Re-run Sweep" : "Run Sensitivity"}
          </button>
        </div>

        {sensitivity && (
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={tornadoChart} layout="vertical" margin={{ top: 8, right: 20, left: 32, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" horizontal={false} />
                <XAxis type="number" tick={{ fill: "#64748b", fontSize: 11 }} tickFormatter={(v) => `${v >= 0 ? "+" : ""}Rs ${v}`} />
                <YAxis type="category" dataKey="factor" width={115} tick={{ fill: "#64748b", fontSize: 11 }} />
                <ReferenceLine x={0} stroke="#64748b" />
                <Tooltip
                  contentStyle={{ backgroundColor: "var(--surface)", borderColor: "var(--border)", borderRadius: 10, fontSize: 12 }}
                  formatter={(v: unknown) => [`${formatSignedINR(Number(v), 2)} vs base ${formatINR(sensitivity.base_saving_inr, 2)}`, "Δ Saving/delivery"]}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Low" name="Low scenario" fill="#f59e0b" radius={[4, 4, 4, 4]} />
                <Bar dataKey="High" name="High scenario" fill="#138808" radius={[4, 4, 4, 4]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}
