"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatINR, formatSignedINR } from "@/lib/format";
import type { WaterfallStep } from "@/lib/types";

export function WaterfallChart({ waterfall }: { waterfall: WaterfallStep[] }) {
  // Floating [bottom, top] ranges for an exact additive term waterfall:
  // Manual Waves (c) -> Rider shifts -> Fuel -> Reattempts -> Return-to-sender [-> Actions] -> DropWise (d)
  let running = 0;
  const rows = waterfall
    .filter((w) => w.kind !== "summary")
    .map((w) => {
      if (w.kind === "total") {
        running = w.value;
        return {
          name: w.step,
          range: [0, w.value] as [number, number],
          display: w.value,
          fill: w.step.startsWith("DropWise") ? "#0B3D91" : "#64748b",
          kind: w.kind,
        };
      }
      const next = Math.max(0, running + w.value);
      const low = Math.min(running, next);
      const high = Math.max(running, next);
      running = next;
      return {
        name: w.step,
        range: [low, high] as [number, number],
        display: w.value,
        fill: w.value <= 0 ? "#138808" : "#dc2626",
        kind: w.kind,
      };
    });

  const saved = waterfall.find((w) => w.kind === "summary")?.value ?? 0;
  const isNetSaving = saved >= 0;

  return (
    <div className="rounded-2xl border-2 border-border bg-surface p-4 flex flex-col shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div>
          <h3 className="text-sm font-extrabold text-[#0B3D91] dark:text-sky-400">
            Cost per Successful Delivery Waterfall: Baseline (c) → DropWise (d)
          </h3>
          <p className="text-xs text-muted">
            Green bars = saving (lower cost) · Red bars = cost increase (higher cost) · Divided by successful deliveries
          </p>
        </div>
        <span
          className={`rounded-full border px-2.5 py-0.5 text-xs font-mono font-bold ${
            isNetSaving
              ? "bg-emerald-500/15 border-emerald-500/30 text-[#138808] dark:text-emerald-300"
              : "bg-rose-500/15 border-rose-500/30 text-rose-600 dark:text-rose-300"
          }`}
        >
          Net {isNetSaving ? "saving " : "increase "}{formatSignedINR(isNetSaving ? saved : -saved, 2)}/deliv
        </span>
      </div>

      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 12, right: 12, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
            <XAxis
              dataKey="name"
              tick={{ fill: "#64748b", fontSize: 11 }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              tick={{ fill: "#64748b", fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              tickFormatter={(v) => `Rs ${v}`}
            />
            <ReferenceLine y={0} stroke="#475569" />
            <Tooltip
              cursor={{ fill: "rgba(148,163,184,0.08)" }}
              contentStyle={{
                backgroundColor: "var(--surface)",
                borderColor: "var(--border)",
                borderRadius: 10,
                fontSize: 12,
                color: "var(--ink)",
              }}
              formatter={(_val: unknown, _name: unknown, props: { payload?: { display: number; kind: string } }) => {
                const p = props?.payload;
                if (!p) return ["", ""];
                if (p.kind === "total") return [`${formatINR(p.display, 2)} / successful delivery`, "Total"];
                const label = p.display <= 0 ? "Saving" : "Cost increase";
                return [`${formatSignedINR(p.display, 2)} / delivery`, label];
              }}
            />
            <Bar dataKey="range" radius={[6, 6, 6, 6]} maxBarSize={56}>
              {rows.map((entry, idx) => (
                <Cell key={`cell-${idx}`} fill={entry.fill} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
