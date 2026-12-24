"use client";

import { useState } from "react";
import { AlertCircle, CheckCircle2, Download, Upload, X } from "lucide-react";
import { api } from "@/lib/api";
import type { CsvPreviewResponse } from "@/lib/types";

export function CsvImportModal({
  open,
  onClose,
  onImported,
}: {
  open: boolean;
  onClose: () => void;
  onImported: (csvText: string, filename: string, weather: string) => Promise<void>;
}) {
  const [csvText, setCsvText] = useState("");
  const [filename, setFilename] = useState("orders.csv");
  const [weather, setWeather] = useState("clear");
  const [preview, setPreview] = useState<CsvPreviewResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    setFilename(file.name);
    const text = await file.text();
    setCsvText(text);
    setBusy(true);
    try {
      const res = await api.previewCsv({ csv_text: text });
      setPreview(res);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = async () => {
    if (!csvText || !preview || preview.missing_required.length > 0) return;
    setBusy(true);
    setError(null);
    try {
      await onImported(csvText, filename, weather);
      setPreview(null);
      setCsvText("");
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 backdrop-blur-sm p-4">
      <div className="w-full max-w-2xl rounded-2xl border-2 border-[#0B3D91] bg-surface shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 bg-[#0B3D91] text-white">
          <div className="flex items-center gap-2">
            <Upload className="w-5 h-5 text-amber-300" />
            <div>
              <h3 className="text-base font-extrabold">Import Real Orders (CSV)</h3>
              <p className="text-xs text-blue-200">
                Maps common column variants automatically and lists every unmapped column before import
              </p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-white/20">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-4 overflow-y-auto text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <a
              href={api.csvTemplateUrl()}
              download="dropwise_orders_template.csv"
              className="inline-flex items-center gap-1.5 rounded-xl border-2 border-[#0B3D91]/30 bg-surface-2 hover:border-[#0B3D91] px-3 py-2 font-bold text-[#0B3D91] dark:text-sky-400"
            >
              <Download className="w-4 h-4" />
              Download CSV Template
            </a>
            <select
              value={weather}
              onChange={(e) => setWeather(e.target.value)}
              className="rounded-xl border border-border bg-surface-2 px-3 py-2 font-semibold text-ink"
            >
              <option value="clear">Weather assumption: Clear</option>
              <option value="rain">Weather assumption: Rain</option>
              <option value="heavy_rain">Weather assumption: Heavy Rain</option>
            </select>
          </div>

          <label className="block rounded-xl border-2 border-dashed border-border hover:border-[#0B3D91] bg-surface-2 p-5 text-center cursor-pointer transition">
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => handleFile(e.target.files?.[0])}
              className="hidden"
            />
            <div className="font-bold text-ink">
              {csvText ? `Loaded: ${filename}` : "Click to choose a CSV file"}
            </div>
            <div className="mt-1 text-[11px] text-muted">
              Required: order_id, lat, lng, pincode, slot_start, slot_end, cod_amount, weight_gm, phone_verified
            </div>
          </label>

          {error && (
            <div className="rounded-xl border border-rose-400 bg-rose-50 px-3 py-2 text-rose-800 font-semibold flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              {error}
            </div>
          )}

          {preview && (
            <div className="space-y-3">
              <div className="flex items-center justify-between font-bold">
                <span className="text-ink">Preview ({preview.row_count} rows)</span>
                {preview.missing_required.length === 0 ? (
                  <span className="inline-flex items-center gap-1 text-[#138808]">
                    <CheckCircle2 className="w-4 h-4" /> All required columns mapped
                  </span>
                ) : (
                  <span className="text-rose-600">
                    Missing: {preview.missing_required.join(", ")}
                  </span>
                )}
              </div>

              <div className="rounded-xl border border-border bg-surface-2 p-3">
                <div className="font-bold text-ink mb-1.5">Column Mapping</div>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5 font-mono text-[11px]">
                  {Object.entries(preview.column_mapping).map(([src, canon]) => (
                    <div key={src} className="rounded-lg bg-surface border border-border px-2 py-1">
                      <span className="text-muted">{src}</span> → <span className="font-bold text-[#0B3D91] dark:text-sky-400">{canon}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-amber-300 bg-amber-50 dark:bg-amber-500/10 p-3">
                <div className="font-bold text-amber-900 dark:text-amber-300 mb-1">
                  Unmapped Columns ({preview.unmapped_columns.length})
                </div>
                {preview.unmapped_columns.length === 0 ? (
                  <p className="text-amber-800 dark:text-amber-200">None — every CSV column was mapped.</p>
                ) : (
                  <div className="flex flex-wrap gap-1.5 font-mono text-[11px]">
                    {preview.unmapped_columns.map((col) => (
                      <span key={col} className="rounded-md bg-white dark:bg-slate-900 border border-amber-300 px-2 py-0.5 text-amber-900 dark:text-amber-200">
                        {col}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2 border-t border-border">
            <button onClick={onClose} className="gov-btn-outline px-4 py-2 text-xs">
              Cancel
            </button>
            <button
              onClick={handleConfirm}
              disabled={busy || !preview || preview.missing_required.length > 0 || preview.row_count === 0}
              className="gov-btn-green px-5 py-2 text-xs"
            >
              {busy ? "Importing…" : "Confirm Import & Optimise"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
