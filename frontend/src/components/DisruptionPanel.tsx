"use client";

import { useState } from "react";
import { AlertTriangle, Construction, PlusCircle, UserMinus, Wrench } from "lucide-react";
import { formatINR, formatSignedINR } from "@/lib/format";
import type { DisruptionResponse, RiderRoute } from "@/lib/types";

const PINCODES = [
  { pincode: "560034", area: "Koramangala" },
  { pincode: "560095", area: "Koramangala 6th Blk" },
  { pincode: "560102", area: "HSR Layout" },
  { pincode: "560038", area: "Indiranagar" },
  { pincode: "560047", area: "Vivek Nagar / Ejipura" },
  { pincode: "560068", area: "BTM / Madiwala" },
  { pincode: "560103", area: "Bellandur" },
];

export function DisruptionPanel({
  busy,
  active,
  routes,
  onTrigger,
  onClear,
}: {
  busy: boolean;
  active: DisruptionResponse["disruption"] | null;
  routes: RiderRoute[];
  onTrigger: (opts: {
    kind: "rider_absent" | "breakdown" | "order_surge" | "road_blockage" | "flood";
    rider_id?: string;
    blocked_pincode?: string;
    count?: number;
  }) => void;
  onClear: () => void;
}) {
  const [selectedRider, setSelectedRider] = useState("");
  const [selectedPin, setSelectedPin] = useState("560047");

  const riderChoice = selectedRider || routes[0]?.rider_id || "";

  return (
    <div className="rounded-2xl border-2 border-border bg-surface p-4 shadow-sm space-y-3">
      <div className="flex items-center justify-between gap-2 pb-2 border-b border-border">
        <div className="flex items-center gap-2">
          <div className="p-1.5 rounded-lg bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300">
            <AlertTriangle className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-ink">Mid-Morning Re-Plan</h3>
            <p className="text-[10px] text-muted">Simulated · Re-plans affected trips only</p>
          </div>
        </div>
        {active && (
          <button
            onClick={onClear}
            className="rounded-lg bg-surface-2 border border-border px-2 py-0.5 text-[11px] font-semibold text-ink hover:border-[#0B3D91]"
          >
            Reset
          </button>
        )}
      </div>

      {/* Mark one rider unavailable */}
      <div className="space-y-1.5">
        <label className="text-[11px] font-bold text-muted block">Mark one rider unavailable</label>
        <div className="flex gap-1.5">
          <select
            value={riderChoice}
            onChange={(e) => setSelectedRider(e.target.value)}
            disabled={routes.length === 0}
            className="flex-1 min-w-0 rounded-xl border border-border bg-surface-2 px-2 py-1.5 text-xs font-mono text-ink"
          >
            {routes.map((r) => (
              <option key={r.rider_id} value={r.rider_id}>
                {r.rider_id} ({r.parcels_count}p)
              </option>
            ))}
          </select>
          <button
            disabled={busy || !riderChoice}
            onClick={() => onTrigger({ kind: "rider_absent", count: 1, rider_id: riderChoice })}
            className="shrink-0 inline-flex items-center gap-1 rounded-xl border-2 border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-900 px-2.5 py-1.5 text-[11px] font-bold disabled:opacity-45"
          >
            <UserMinus className="w-3.5 h-3.5" />
            Unavailable
          </button>
        </div>
      </div>

      {/* Mark one area flooded */}
      <div className="space-y-1.5">
        <label className="text-[11px] font-bold text-muted block">Mark one area flooded</label>
        <div className="flex gap-1.5">
          <select
            value={selectedPin}
            onChange={(e) => setSelectedPin(e.target.value)}
            className="flex-1 min-w-0 rounded-xl border border-border bg-surface-2 px-2 py-1.5 text-xs text-ink"
          >
            {PINCODES.map((p) => (
              <option key={p.pincode} value={p.pincode}>
                {p.pincode} · {p.area}
              </option>
            ))}
          </select>
          <button
            disabled={busy || routes.length === 0}
            onClick={() => onTrigger({ kind: "flood", blocked_pincode: selectedPin })}
            className="shrink-0 inline-flex items-center gap-1 rounded-xl border-2 border-violet-300 bg-violet-50 hover:bg-violet-100 text-violet-900 px-2.5 py-1.5 text-[11px] font-bold disabled:opacity-45"
          >
            <Construction className="w-3.5 h-3.5" />
            Flooded
          </button>
        </div>
      </div>

      {/* Quick presets */}
      <div className="grid grid-cols-2 gap-2 pt-1">
        <button
          disabled={busy || routes.length === 0}
          onClick={() => onTrigger({ kind: "rider_absent", count: 2 })}
          className="inline-flex items-center justify-center gap-1 rounded-xl border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-900 px-2 py-2 text-[11px] font-bold disabled:opacity-45"
        >
          <Wrench className="w-3.5 h-3.5" />
          2 Riders Absent
        </button>
        <button
          disabled={busy || routes.length === 0}
          onClick={() => onTrigger({ kind: "order_surge" })}
          className="inline-flex items-center justify-center gap-1 rounded-xl border border-blue-300 bg-blue-50 hover:bg-blue-100 text-[#0B3D91] px-2 py-2 text-[11px] font-bold disabled:opacity-45"
        >
          <PlusCircle className="w-3.5 h-3.5" />
          +120 Surge
        </button>
      </div>

      {active && (
        <div className="rounded-xl border-2 border-rose-400 bg-rose-50 dark:bg-rose-500/15 p-3 text-xs space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="font-bold text-rose-900 dark:text-rose-200 leading-tight">{active.label}</span>
            <span className="shrink-0 rounded-full bg-[#138808] px-2 py-0.5 font-mono text-[10px] font-bold text-white">
              {Math.round(active.solve_ms)} ms
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2 text-[11px] font-mono">
            <div className="rounded-lg bg-white/80 dark:bg-slate-900/60 p-1.5 border border-rose-200">
              <div className="text-[10px] text-muted font-sans">Cost of disruption</div>
              <div className={`font-extrabold ${active.disruption_cost_inr > 0 ? "text-rose-700" : "text-[#138808]"}`}>
                {formatSignedINR(active.disruption_cost_inr, 2)}
              </div>
            </div>
            <div className="rounded-lg bg-white/80 dark:bg-slate-900/60 p-1.5 border border-rose-200">
              <div className="text-[10px] text-muted font-sans">Orders moved</div>
              <div className="font-extrabold text-ink">{active.orders_moved}</div>
            </div>
            <div className="rounded-lg bg-white/80 dark:bg-slate-900/60 p-1.5 border border-rose-200">
              <div className="text-[10px] text-muted font-sans">On-time change</div>
              <div className={`font-extrabold ${active.delta_on_time_pp < 0 ? "text-rose-700" : "text-[#138808]"}`}>
                {active.delta_on_time_pp >= 0 ? "+" : ""}{active.delta_on_time_pp.toFixed(1)} pp
              </div>
            </div>
            <div className="rounded-lg bg-white/80 dark:bg-slate-900/60 p-1.5 border border-rose-200">
              <div className="text-[10px] text-muted font-sans">Trips re-planned</div>
              <div className="font-extrabold text-ink">
                {active.affected_trips_count} / {active.affected_trips_count + active.unaffected_trips_count}
              </div>
            </div>
          </div>
          <div className="text-[10px] text-muted font-mono">
            Total cost: {formatINR(active.before.total_cost_inr, 0)} → {formatINR(active.after.total_cost_inr, 0)} · Δ {active.delta_km >= 0 ? "+" : ""}{active.delta_km.toFixed(1)} km
          </div>
        </div>
      )}
    </div>
  );
}
