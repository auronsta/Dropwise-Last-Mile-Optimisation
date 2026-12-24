"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, MapPin, MessageCircle, QrCode, Sparkles, X } from "lucide-react";
import { api } from "@/lib/api";
import type {
  AddressSuggestResponse,
  ConsolidatedStop,
  InterventionDecision,
  Order,
  OrderPrediction,
} from "@/lib/types";

export function AddressModal({
  stop,
  ordersById,
  predsById,
  interventions,
  onClose,
}: {
  stop: ConsolidatedStop | null;
  ordersById: Record<string, Order>;
  predsById: Record<string, OrderPrediction>;
  interventions: Record<string, InterventionDecision>;
  onClose: () => void;
}) {
  const [selectedOrderId, setSelectedOrderId] = useState<string>("");
  const [addrFix, setAddrFix] = useState<AddressSuggestResponse | null>(null);
  const [loadingFix, setLoadingFix] = useState(false);
  const [waLang, setWaLang] = useState<"en" | "hi">("en");
  const [waSent, setWaSent] = useState(false);

  useEffect(() => {
    if (stop && stop.order_ids.length > 0) {
      const ranked = [...stop.order_ids].sort(
        (a, b) => (predsById[b]?.p_fail ?? 0) - (predsById[a]?.p_fail ?? 0)
      );
      setSelectedOrderId(ranked[0]);
      setAddrFix(null);
      setWaSent(false);
    }
  }, [stop, predsById]);

  if (!stop) return null;

  const order = ordersById[selectedOrderId];
  const pred = predsById[selectedOrderId];
  const interv = interventions[selectedOrderId];

  const handleSuggest = async () => {
    if (!selectedOrderId) return;
    setLoadingFix(true);
    try {
      const res = await api.suggestAddress(selectedOrderId);
      setAddrFix(res);
    } finally {
      setLoadingFix(false);
    }
  };

  const upiLink = order
    ? `upi://pay?pa=dropwise@upi&pn=DropWise&am=${order.order_value_inr}&cu=INR&tr=${order.order_id}`
    : "";

  const waMessage =
    order && waLang === "hi"
      ? `नमस्ते! आपका पार्सल ${order.order_id} आज (${order.time_window_slot}) डिलीवरी के लिए तैयार है। DIGIPIN: ${order.digipin}। उपलब्धता की पुष्टि करने के लिए 1 लिखें या UPI से ₹${order.order_value_inr} का भुगतान करें।`
      : order
      ? `Hi! Your order ${order.order_id} is scheduled today (${order.time_window_slot} slot) at DIGIPIN ${order.digipin}. Reply 1 to confirm availability, or prepay ₹${order.order_value_inr} via UPI to avoid doorstep delay.`
      : "";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 backdrop-blur-sm p-4">
      <div className="w-full max-w-2xl rounded-2xl border-2 border-[#0B3D91] bg-surface shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
        <div className="flex items-start justify-between px-5 py-4 bg-[#0B3D91] text-white">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <MapPin className="w-4 h-4 text-amber-300" />
              <h3 className="text-base font-extrabold">{stop.society_name}</h3>
              <span className="rounded-full bg-white/20 px-2.5 py-0.5 text-[11px] font-mono font-bold">
                {stop.parcel_count} parcel{stop.parcel_count > 1 ? "s" : ""}
              </span>
            </div>
            <p className="text-xs text-blue-200 mt-0.5 font-mono">
              {stop.stop_id} • {stop.area} ({stop.pincode}) • DIGIPIN {stop.digipin}
            </p>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-white/20">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-4 overflow-y-auto text-sm">
          {stop.order_ids.length > 1 && (
            <div>
              <label className="text-xs font-bold text-muted block mb-1">
                Select Order in Consolidated Stop ({stop.order_ids.length})
              </label>
              <select
                value={selectedOrderId}
                onChange={(e) => {
                  setSelectedOrderId(e.target.value);
                  setAddrFix(null);
                  setWaSent(false);
                }}
                className="w-full rounded-xl border-2 border-border bg-surface-2 px-3 py-2 text-xs font-mono font-semibold text-ink"
              >
                {stop.order_ids.map((oid) => (
                  <option key={oid} value={oid}>
                    {oid} — {ordersById[oid]?.payment_mode} • ₹{ordersById[oid]?.order_value_inr} • risk {((predsById[oid]?.p_fail ?? 0) * 100).toFixed(1)}%
                  </option>
                ))}
              </select>
            </div>
          )}

          {order && pred && (
            <>
              <div className="grid grid-cols-3 gap-3">
                <div className="rounded-xl border-2 border-border bg-surface-2 p-3">
                  <div className="text-[11px] font-semibold text-muted">Failure Risk</div>
                  <div
                    className={`text-2xl font-extrabold font-mono ${
                      pred.risk_bucket === "high"
                        ? "text-[#dc2626]"
                        : pred.risk_bucket === "medium"
                        ? "text-[#e67e00]"
                        : "text-[#138808]"
                    }`}
                  >
                    {(pred.p_fail * 100).toFixed(1)}%
                  </div>
                  <div className="text-[10px] font-bold uppercase text-muted">{pred.risk_bucket} risk</div>
                </div>
                <div className="rounded-xl border-2 border-border bg-surface-2 p-3">
                  <div className="text-[11px] font-semibold text-muted">Payment / Value</div>
                  <div className="text-lg font-extrabold font-mono text-ink">{order.payment_mode}</div>
                  <div className="text-xs font-mono font-semibold text-muted">₹{order.order_value_inr.toLocaleString("en-IN")}</div>
                </div>
                <div className="rounded-xl border-2 border-border bg-surface-2 p-3">
                  <div className="text-[11px] font-semibold text-muted">Preferred Slot</div>
                  <div className="text-lg font-extrabold capitalize text-ink">{order.time_window_slot}</div>
                  <div className="text-xs text-muted">{order.prior_failures} prior fails</div>
                </div>
              </div>

              <div>
                <h4 className="text-xs font-extrabold uppercase tracking-wide text-[#0B3D91] dark:text-sky-400 mb-2">
                  Top-3 SHAP Risk Drivers
                </h4>
                <div className="space-y-1.5">
                  {pred.top_reasons.map((r) => (
                    <div
                      key={r.feature}
                      className="flex items-center justify-between rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs font-semibold"
                    >
                      <span className="text-ink">{r.label}</span>
                      <span
                        className={`font-mono font-bold ${
                          r.direction === "increases_risk" ? "text-[#dc2626]" : "text-[#138808]"
                        }`}
                      >
                        {r.impact >= 0 ? "+" : ""}
                        {r.impact.toFixed(2)} log-odds
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {interv && interv.action !== "none" && (
                <div className="rounded-xl border-2 border-[#138808]/40 bg-green-50 dark:bg-green-500/15 p-3.5 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-extrabold text-[#138808] dark:text-green-300">
                      Recommended: {interv.label}
                    </div>
                    <div className="text-muted">
                      Risk {(interv.p_fail_before * 100).toFixed(1)}% → {(interv.p_fail_after * 100).toFixed(1)}% (cost Rs {interv.action_cost_inr})
                    </div>
                  </div>
                  <div className="font-mono text-sm font-extrabold text-[#138808] dark:text-green-300">
                    +Rs {interv.net_benefit_inr.toFixed(2)} net
                  </div>
                </div>
              )}

              {/* Winning Feature: Bilingual WhatsApp + Dynamic UPI Preview */}
              <div className="rounded-xl border-2 border-emerald-300 bg-emerald-50/70 dark:bg-emerald-500/10 p-3.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-extrabold text-[#138808] dark:text-green-300">
                    <MessageCircle className="w-4 h-4" />
                    Pre-Dispatch WhatsApp / SMS + UPI Preview
                  </span>
                  <div className="flex items-center gap-1 text-[11px]">
                    <button
                      onClick={() => setWaLang("en")}
                      className={`px-2 py-0.5 rounded-md font-bold ${waLang === "en" ? "bg-[#0B3D91] text-white" : "bg-surface border border-border text-ink"}`}
                    >
                      EN
                    </button>
                    <button
                      onClick={() => setWaLang("hi")}
                      className={`px-2 py-0.5 rounded-md font-bold ${waLang === "hi" ? "bg-[#0B3D91] text-white" : "bg-surface border border-border text-ink"}`}
                    >
                      हिं
                    </button>
                  </div>
                </div>
                <p className="rounded-lg bg-white dark:bg-slate-900 border border-emerald-200 dark:border-emerald-700 px-3 py-2 text-xs text-ink leading-relaxed">
                  {waMessage}
                </p>
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <span className="inline-flex items-center gap-1 font-mono text-muted truncate max-w-[340px]">
                    <QrCode className="w-3.5 h-3.5 shrink-0 text-[#0B3D91]" />
                    {upiLink}
                  </span>
                  <button
                    onClick={() => setWaSent(true)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                      waSent ? "bg-[#138808] text-white" : "bg-[#0B3D91] hover:bg-[#082d6e] text-white"
                    }`}
                  >
                    {waSent ? "✓ Mock Dispatch Queued" : "Simulate Send"}
                  </button>
                </div>
              </div>

              {/* DIGIPIN Address Intelligence */}
              <div className="border-t border-border pt-3 space-y-2.5">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <h4 className="text-xs font-extrabold text-ink">India Post DIGIPIN Address Intelligence</h4>
                    <p className="text-[11px] text-muted">{order.address_text}</p>
                  </div>
                  <button
                    onClick={handleSuggest}
                    disabled={loadingFix}
                    className="gov-btn-primary shrink-0 px-4 py-2 text-xs"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    {loadingFix ? "Scoring…" : "Fix w/ DIGIPIN"}
                  </button>
                </div>

                {addrFix && (
                  <div className="rounded-xl border-2 border-[#138808]/40 bg-green-50 dark:bg-green-500/10 p-3 text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="inline-flex items-center gap-1.5 font-extrabold text-[#138808] dark:text-green-300">
                        <CheckCircle2 className="w-4 h-4" />
                        DIGIPIN-Anchored Correction (Simulated)
                      </span>
                      <span className="font-mono font-extrabold text-[#138808] dark:text-green-300">
                        −{(addrFix.risk_reduction_abs * 100).toFixed(1)} pp (−{addrFix.risk_reduction_pct.toFixed(0)}%)
                      </span>
                    </div>
                    <p className="font-mono text-[11px] text-ink">{addrFix.suggested.address_text}</p>
                    <div className="grid grid-cols-3 gap-2 text-[11px] font-mono font-semibold text-muted pt-1 border-t border-green-300/40">
                      <span>Complete: {(addrFix.current.scores.completeness * 100).toFixed(0)}→{(addrFix.suggested.scores.completeness * 100).toFixed(0)}%</span>
                      <span>Ambiguity: {(addrFix.current.scores.landmark_ambiguity * 100).toFixed(0)}→{(addrFix.suggested.scores.landmark_ambiguity * 100).toFixed(0)}%</span>
                      <span>p_fail: {(addrFix.current.p_fail * 100).toFixed(1)}→{(addrFix.suggested.p_fail * 100).toFixed(1)}%</span>
                    </div>
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
