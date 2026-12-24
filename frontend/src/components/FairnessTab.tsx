"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { OptimiseSummary, RiderRoute, ZonePenalty } from "@/lib/types";

export function FairnessTab({
  summary,
  routes,
  zonePenalties,
  fairnessMode,
}: {
  summary: OptimiseSummary | null;
  routes: RiderRoute[];
  zonePenalties: Record<string, ZonePenalty>;
  fairnessMode: boolean;
}) {
  if (!summary) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-8 text-center text-sm text-muted">
        Optimise a day first to inspect rider workload balance and zone preferences.
      </div>
    );
  }

  const fc = summary.fairness_comparison;
  const riderBars = routes.map((r) => ({
    rider: r.rider_id.replace("RDR-", "R"),
    hours: r.duration_hours,
    stops: r.stops_count,
    parcels: r.parcels_count,
  }));

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { label: "Workload Gini (hours)", value: summary.fairness.gini_hours.toFixed(3), note: fairnessMode ? "Fairness mode ON" : "Standard cost mode" },
          { label: "Shift Spread (Max − Min)", value: `${summary.fairness.spread_hours.toFixed(2)}h`, note: `${summary.fairness.min_hours.toFixed(1)}h – ${summary.fairness.max_hours.toFixed(1)}h` },
          { label: "Cost of Fairness", value: `₹${fc.cost_of_fairness_per_delivery_inr >= 0 ? "+" : ""}${fc.cost_of_fairness_per_delivery_inr.toFixed(2)}`, note: "per delivery vs min-cost" },
          { label: "Active Riders", value: routes.length.toString(), note: `Spread Δ ${(fc.fair.spread_hours - fc.unfair.spread_hours).toFixed(2)}h when fair` },
        ].map((k) => (
          <div key={k.label} className="rounded-2xl border border-border bg-surface p-4">
            <div className="text-xs text-muted">{k.label}</div>
            <div className="mt-1 text-2xl font-bold font-mono text-ink">{k.value}</div>
            <div className="mt-0.5 text-[11px] text-muted">{k.note}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 rounded-2xl border border-border bg-surface p-4">
          <h4 className="text-sm font-semibold text-ink">Rider Shift Hours Distribution</h4>
          <p className="text-xs text-muted mb-3">
            Toggle &ldquo;Fairness mode&rdquo; in the Cost Model panel to cap long shifts and rebalance stops.
          </p>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={riderBars} margin={{ top: 8, right: 8, left: -16, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                <XAxis dataKey="rider" tick={{ fill: "#94a3b8", fontSize: 10 }} />
                <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} unit="h" />
                <Tooltip contentStyle={{ backgroundColor: "var(--surface)", borderColor: "var(--border)", borderRadius: 10, fontSize: 12 }} />
                <Bar dataKey="hours" name="Shift hours" fill={fairnessMode ? "#10b981" : "#38bdf8"} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-5 rounded-2xl border border-border bg-surface p-4 overflow-x-auto">
          <h4 className="text-sm font-semibold text-ink">Learned Zone Preference Penalties</h4>
          <p className="text-xs text-muted mb-2">
            Inferred from 14 days of planned-vs-actual GPS deviations
          </p>
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-border text-muted text-left">
                <th className="py-2 font-medium">Pincode</th>
                <th className="py-2 font-medium text-right">Multiplier</th>
                <th className="py-2 font-medium text-right">Dev %</th>
              </tr>
            </thead>
            <tbody>
              {Object.values(zonePenalties)
                .sort((a, b) => b.multiplier - a.multiplier)
                .map((z) => (
                  <tr key={z.pincode} className="border-b border-border/60 last:border-0" title={z.note}>
                    <td className="py-2">
                      <div className="font-mono font-medium text-ink">{z.pincode}</div>
                      <div className="text-[10px] text-muted">{z.note}</div>
                    </td>
                    <td className="py-2 text-right font-mono font-semibold text-amber-400">{z.multiplier.toFixed(2)}×</td>
                    <td className="py-2 text-right font-mono text-muted">{(z.deviation_rate * 100).toFixed(0)}%</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
