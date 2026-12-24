"use client";

import { useEffect, useMemo, useState } from "react";
import { Search } from "lucide-react";
import { api } from "@/lib/api";
import { formatINR, formatSignedINR } from "@/lib/format";
import type { OptimiseSummary, OrderRiskRow } from "@/lib/types";

const PAGE_SIZE = 25;

export function InterventionsTab({
  summary,
  threshold,
}: {
  summary: OptimiseSummary | null;
  threshold: number;
}) {
  const [rows, setRows] = useState<OrderRiskRow[]>([]);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!summary) return;
    setLoading(true);
    api
      .ordersRisk()
      .then((res) => {
        setRows(res.orders);
        setPage(0);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [summary]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (r) =>
        r.order_id.toLowerCase().includes(q) ||
        r.pincode.includes(q) ||
        r.area.toLowerCase().includes(q) ||
        r.action_label.toLowerCase().includes(q) ||
        r.top_reasons.some((x) => x.toLowerCase().includes(q))
    );
  }, [rows, search]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const slice = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  if (!summary) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-8 text-center text-sm text-muted">
        Optimise a day first to inspect simulated pre-dispatch actions for every order.
      </div>
    );
  }

  const s = summary.interventions;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          {
            label: "Total Expected Benefit",
            value: formatINR(s.total_net_benefit_inr, 2),
            note: "Net of action cost (all recommended orders)",
            cls: "text-[#138808]",
          },
          {
            label: "Orders With Action",
            value: `${s.intervened_orders} / ${summary.consolidation.orders_total}`,
            note: `Only recommended when benefit > cost (min ${(threshold * 100).toFixed(0)}%)`,
            cls: "text-ink",
          },
          {
            label: "Total Action Cost",
            value: formatINR(s.total_action_cost_inr, 2),
            note: "Call / Move wave / Hold at store",
            cls: "text-rose-600",
          },
          {
            label: "Expected Prevented Fails",
            value: s.prevented_failures.toFixed(1),
            note: `Gross saving ${formatINR(s.total_expected_saving_inr, 2)}`,
            cls: "text-ink",
          },
        ].map((k) => (
          <div key={k.label} className="rounded-2xl border-2 border-border bg-surface p-4">
            <div className="text-xs text-muted font-semibold">{k.label}</div>
            <div className={`mt-1 text-2xl font-extrabold font-mono ${k.cls}`}>{k.value}</div>
            <div className="mt-0.5 text-[11px] text-muted">{k.note}</div>
          </div>
        ))}
      </div>

      {/* 3-action summary table */}
      <div className="rounded-2xl border-2 border-border bg-surface overflow-x-auto">
        <div className="px-4 py-3 border-b border-border">
          <h4 className="text-sm font-extrabold text-[#0B3D91] dark:text-sky-400">
            Simulated Pre-Dispatch Actions Summary (3 Actions)
          </h4>
        </div>
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-border text-muted text-left">
              <th className="py-2.5 px-4 font-bold">Action (Simulated)</th>
              <th className="py-2.5 px-4 font-bold text-right">Orders</th>
              <th className="py-2.5 px-4 font-bold text-right">Prevented Fails</th>
              <th className="py-2.5 px-4 font-bold text-right">Action Cost</th>
              <th className="py-2.5 px-4 font-bold text-right">Gross Saving</th>
              <th className="py-2.5 px-4 font-bold text-right">Net Expected Benefit</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {summary.interventions_table.map((row) => (
              <tr key={row.action} className="border-b border-border/60 last:border-0">
                <td className="py-2.5 px-4 font-sans font-bold text-ink">{row.label}</td>
                <td className="py-2.5 px-4 text-right">{row.count}</td>
                <td className="py-2.5 px-4 text-right">{row.prevented_failures.toFixed(1)}</td>
                <td className="py-2.5 px-4 text-right text-rose-600">{formatINR(row.total_cost_inr, 2)}</td>
                <td className="py-2.5 px-4 text-right">{formatINR(row.expected_saving_inr, 2)}</td>
                <td className="py-2.5 px-4 text-right font-bold text-[#138808]">
                  {formatSignedINR(row.net_benefit_inr, 2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* All orders risk & SHAP table */}
      <div className="rounded-2xl border-2 border-border bg-surface p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h4 className="text-sm font-extrabold text-[#0B3D91] dark:text-sky-400">
              All Orders — Failure Probability, Top-3 SHAP Reasons &amp; Recommended Action ({filtered.length})
            </h4>
            <p className="text-xs text-muted">
              Every order is scored by LightGBM + SHAP; actions are only suggested when expected benefit exceeds cost.
            </p>
          </div>
          <label className="relative">
            <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(0);
              }}
              placeholder="Search order, pincode, reason…"
              className="pl-8 pr-3 py-1.5 rounded-xl border border-border bg-surface-2 text-xs text-ink focus:outline-none focus:border-[#0B3D91]"
            />
          </label>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b-2 border-border text-muted text-left">
                <th className="py-2 pr-2 font-bold">Order / Area</th>
                <th className="py-2 px-2 font-bold text-right">Fail Prob</th>
                <th className="py-2 px-2 font-bold">Top 3 SHAP Reasons</th>
                <th className="py-2 px-2 font-bold">Recommended Action</th>
                <th className="py-2 px-2 font-bold text-right">Cost</th>
                <th className="py-2 pl-2 font-bold text-right">Net Benefit</th>
              </tr>
            </thead>
            <tbody>
              {loading && slice.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-muted">Loading all orders…</td>
                </tr>
              )}
              {slice.map((r) => (
                <tr key={r.order_id} className="border-b border-border/50 last:border-0 hover:bg-surface-2">
                  <td className="py-2 pr-2 whitespace-nowrap">
                    <div className="font-mono font-bold text-ink">{r.order_id}</div>
                    <div className="text-[10px] text-muted">{r.area} ({r.pincode}) · {r.payment_mode}</div>
                  </td>
                  <td className="py-2 px-2 text-right font-mono font-bold">
                    <span
                      className={`rounded-md px-1.5 py-0.5 border ${
                        r.risk_bucket === "high"
                          ? "bg-rose-100 text-rose-800 border-rose-300"
                          : r.risk_bucket === "medium"
                          ? "bg-amber-100 text-amber-900 border-amber-300"
                          : "bg-green-100 text-[#138808] border-green-300"
                      }`}
                    >
                      {(r.p_fail * 100).toFixed(1)}%
                    </span>
                  </td>
                  <td className="py-2 px-2 text-[11px] text-ink">
                    {r.top_reasons.slice(0, 3).join(" · ")}
                  </td>
                  <td className="py-2 px-2 whitespace-nowrap">
                    <span className={r.action === "none" ? "text-muted" : "font-bold text-[#138808]"}>
                      {r.action_label}
                    </span>
                  </td>
                  <td className="py-2 px-2 text-right font-mono text-muted">
                    {r.action_cost_inr > 0 ? formatINR(r.action_cost_inr, 2) : "—"}
                  </td>
                  <td className={`py-2 pl-2 text-right font-mono font-bold ${r.net_benefit_inr > 0 ? "text-[#138808]" : "text-muted"}`}>
                    {r.net_benefit_inr > 0 ? formatSignedINR(r.net_benefit_inr, 2) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between text-xs pt-2 border-t border-border">
          <span className="text-muted font-mono">
            Page {page + 1} of {totalPages} ({filtered.length} orders)
          </span>
          <div className="flex gap-2">
            <button
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              className="rounded-lg border border-border px-3 py-1 font-semibold disabled:opacity-40"
            >
              Prev
            </button>
            <button
              disabled={page + 1 >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
              className="rounded-lg border border-border px-3 py-1 font-semibold disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
