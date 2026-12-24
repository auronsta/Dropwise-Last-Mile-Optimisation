"use client";

import { useState } from "react";
import { Check, Copy, FileCode2, X } from "lucide-react";

export function OndcModal({
  payload,
  onClose,
}: {
  payload: Record<string, unknown> | null;
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  if (!payload) return null;
  const text = JSON.stringify(payload, null, 2);

  const handleCopy = () => {
    navigator.clipboard.writeText(text).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4">
      <div className="w-full max-w-3xl max-h-[85vh] rounded-2xl border-2 border-[#0B3D91] bg-surface shadow-2xl flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-3.5 bg-[#0B3D91] text-white">
          <div className="flex items-center gap-2">
            <FileCode2 className="w-5 h-5 text-amber-300" />
            <div>
              <h3 className="text-sm font-bold">ONDC / Beckn-Aligned Dispatch Payload</h3>
              <p className="text-[11px] text-blue-200">
                Standard `on_confirm` logistics schema (domain nic2004:60232 · DIGIPIN · EV/CO₂ tags)
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={handleCopy}
              className="inline-flex items-center gap-1 rounded-lg bg-white/15 hover:bg-white/25 px-3 py-1.5 text-xs font-bold"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-green-300" /> : <Copy className="w-3.5 h-3.5" />}
              {copied ? "Copied" : "Copy JSON"}
            </button>
            <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-white/20">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
        <pre className="flex-1 overflow-auto p-4 text-xs font-mono bg-slate-950 text-emerald-300 leading-relaxed">
          {text}
        </pre>
      </div>
    </div>
  );
}
