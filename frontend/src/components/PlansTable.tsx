"use client";

import { formatINR, formatSignedINR } from "@/lib/format";
import type { PlanComparisonRow } from "@/lib/types";

export function PlansTable({ plans }: { plans: PlanComparisonRow[] }) {
  if (!plans || plans.length === 0) return null;

  return (
    <div className="rounded-2xl border-2 border-border bg-surface p-4 shadow-sm overflow-x-auto">
      <div className="mb-3">
        <h3 className="text-sm font-extrabold text-[#0B3D91] dark:text-sky-400">
          Four-Plan Comparison — Planned vs Ground-Truth Replay
        </h3>
        <p className="text-xs text-muted">
          All four plans run on the same orders and are replayed on the ground-truth simulator (weather, zone friction, ±15 min slot window). Cost per delivery divides by successful deliveries.
        </p>
      </div>
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b-2 border-border text-muted text-left">
            <th className="py-2 pr-3 font-bold">Plan</th>
            <th className="py-2 px-2 font-bold text-right">Riders</th>
            <th className="py-2 px-2 font-bold text-right">Trips</th>
            <th className="py-2 px-2 font-bold text-right">km (Plan / Meas / Δ)</th>
            <th className="py-2 px-2 font-bold text-right">On-Time % (Plan / Meas / Δ)</th>
            <th className="py-2 px-2 font-bold text-right">Cost / Delivery</th>
            <th className="py-2 px-2 font-bold text-right">vs (c)</th>
            <th className="py-2 pl-2 font-bold text-right">vs Today (a)</th>
          </tr>
        </thead>
        <tbody className="font-mono">
          {plans.map((p) => {
            const pvm = p.planned_vs_measured;
            const isOpt = p.key === "optimised";
            const isC = p.key === "manual_waves";
            const dKm = pvm.delta_km;
            const dOt = pvm.delta_on_time_pp;
            return (
              <tr
                key={p.key}
                className={`border-b border-border/60 last:border-0 ${
                  isOpt ? "bg-green-50/70 dark:bg-green-500/10 font-semibold" : isC ? "bg-blue-50/50 dark:bg-sky-500/10" : ""
                }`}
              >
                <td className="py-2.5 pr-3 font-sans font-bold text-ink">{p.label}</td>
                <td className="py-2.5 px-2 text-right">{p.active_riders}</td>
                <td className="py-2.5 px-2 text-right">{p.trips_used}</td>
                <td className="py-2.5 px-2 text-right whitespace-nowrap">
                  <span className="text-muted">{pvm.planned_km.toFixed(1)}</span>
                  {" / "}
                  <span className="text-ink font-bold">{pvm.measured_km.toFixed(1)}</span>
                  {" "}
                  <span className={`text-[10px] ${dKm > 0.5 ? "text-rose-600" : dKm < -0.5 ? "text-[#138808]" : "text-muted"}`}>
                    ({dKm >= 0 ? "+" : ""}{dKm.toFixed(1)})
                  </span>
                </td>
                <td className="py-2.5 px-2 text-right whitespace-nowrap">
                  <span className="text-muted">{pvm.planned_on_time_pct.toFixed(1)}%</span>
                  {" / "}
                  <span className="text-ink font-bold">{pvm.measured_on_time_pct.toFixed(1)}%</span>
                  {" "}
                  <span className={`text-[10px] ${dOt < -0.5 ? "text-rose-600" : dOt > 0.5 ? "text-[#138808]" : "text-muted"}`}>
                    ({dOt >= 0 ? "+" : ""}{dOt.toFixed(1)}pp)
                  </span>
                </td>
                <td className="py-2.5 px-2 text-right font-bold text-ink">
                  {formatINR(p.cost_per_delivery_inr, 2)}
                </td>
                <td className={`py-2.5 px-2 text-right font-bold ${p.saving_vs_c_inr > 0 ? "text-[#138808]" : p.saving_vs_c_inr < 0 ? "text-rose-600" : "text-muted"}`}>
                  {p.key === "manual_waves" ? "—" : formatSignedINR(p.saving_vs_c_inr, 2)}
                </td>
                <td className={`py-2.5 pl-2 text-right font-bold ${p.saving_vs_today_inr > 0 ? "text-[#138808]" : p.saving_vs_today_inr < 0 ? "text-rose-600" : "text-muted"}`}>
                  {p.key === "today" ? "—" : formatSignedINR(p.saving_vs_today_inr, 2)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
