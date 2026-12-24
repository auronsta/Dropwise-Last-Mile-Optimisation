"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MlMetrics } from "@/lib/types";

export function ModelTab({ metrics }: { metrics: MlMetrics | null }) {
  if (!metrics) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-8 text-center text-sm text-muted">
        Loading model evaluation metrics…
      </div>
    );
  }

  // Merge calibrated & uncalibrated reliability bins for one crisp chart
  const calData = metrics.calibration_curve_calibrated.map((c, idx) => ({
    bin: Math.round(c.mean_predicted * 100),
    perfect: Math.round(c.mean_predicted * 100),
    calibrated: Math.round(c.observed_rate * 100),
    uncalibrated: metrics.calibration_curve_uncalibrated[idx]
      ? Math.round(metrics.calibration_curve_uncalibrated[idx].observed_rate * 100)
      : null,
  }));

  const shapRows = metrics.global_shap.slice(0, 10).map((s) => ({
    feature: s.feature.replaceAll("_", " "),
    value: s.mean_abs_shap,
  }));

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { label: "ROC-AUC (held-out)", value: metrics.roc_auc.toFixed(4), note: `n=${metrics.test_rows.toLocaleString()} orders` },
          { label: "PR-AUC", value: metrics.pr_auc.toFixed(4), note: `Base rate ${(metrics.test_prevalence * 100).toFixed(1)}%` },
          { label: "Brier Score", value: metrics.brier_calibrated.toFixed(4), note: `Raw ${metrics.brier_uncalibrated.toFixed(4)} (${metrics.calibration_method})` },
          { label: "Training Split", value: `${metrics.train_rows.toLocaleString()}`, note: "Day-grouped, zero leakage" },
        ].map((k) => (
          <div key={k.label} className="rounded-2xl border border-border bg-surface p-4">
            <div className="text-xs text-muted">{k.label}</div>
            <div className="mt-1 text-2xl font-bold font-mono text-ink">{k.value}</div>
            <div className="mt-0.5 text-[11px] text-muted">{k.note}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-2xl border border-border bg-surface p-4">
          <h4 className="text-sm font-semibold text-ink">Calibration Reliability Curve</h4>
          <p className="text-xs text-muted mb-3">
            Predicted vs observed failure rate across held-out days (closer to diagonal = better calibrated)
          </p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={calData} margin={{ top: 8, right: 12, left: -12, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
                <XAxis dataKey="bin" unit="%" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis unit="%" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ backgroundColor: "var(--surface)", borderColor: "var(--border)", borderRadius: 10, fontSize: 12 }}
                />
                <Line type="monotone" dataKey="perfect" name="Ideal" stroke="#64748b" strokeDasharray="4 4" dot={false} />
                <Line type="monotone" dataKey="uncalibrated" name="Raw LightGBM" stroke="#f59e0b" strokeWidth={1.8} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="calibrated" name={`Calibrated (${metrics.calibration_method})`} stroke="#14b8a6" strokeWidth={2.6} dot={{ r: 4 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-surface p-4">
          <h4 className="text-sm font-semibold text-ink">Global SHAP Feature Importance</h4>
          <p className="text-xs text-muted mb-3">
            Mean |SHAP| impact on log-odds of failed delivery (top 10 features)
          </p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={shapRows} layout="vertical" margin={{ top: 4, right: 16, left: 28, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" horizontal={false} />
                <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis type="category" dataKey="feature" width={115} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ backgroundColor: "var(--surface)", borderColor: "var(--border)", borderRadius: 10, fontSize: 12 }}
                />
                <Bar dataKey="value" name="Mean |SHAP|" fill="#38bdf8" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
