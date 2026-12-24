"use client";

import { useState } from "react";
import { Bot, Send, X } from "lucide-react";
import { api } from "@/lib/api";

interface Msg {
  role: "user" | "assistant";
  text: string;
  queries?: { endpoint: string; query: string }[];
}

const SUGGESTED_QUESTIONS = [
  "What is the cost per delivery today?",
  "Which three areas have the most failed deliveries?",
  "What happens if two riders call in sick?",
];

export function OpsCopilot({ onDisruptionApplied }: { onDisruptionApplied?: () => void }) {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([
    {
      role: "assistant",
      text: "I only answer with numbers returned by the DropWise backend API. Pick a suggested question below or ask about costs, failed-delivery areas, order IDs, fairness, or rider absences.",
    },
  ]);

  const send = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || busy) return;
    setMsgs((m) => [...m, { role: "user", text: trimmed }]);
    setInput("");
    setBusy(true);
    try {
      const res = await api.askCopilot(trimmed);
      setMsgs((m) => [
        ...m,
        { role: "assistant", text: res.answer, queries: res.queries_run },
      ]);
      if (res.intent === "what_if_disruption" && onDisruptionApplied) {
        onDisruptionApplied();
      }
    } catch (e) {
      setMsgs((m) => [
        ...m,
        { role: "assistant", text: `Error querying backend API: ${(e as Error).message}` },
      ]);
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="fixed bottom-5 right-5 z-40 inline-flex items-center gap-2 rounded-full bg-[#0B3D91] hover:bg-[#082d6e] text-white px-5 py-3.5 text-sm font-extrabold shadow-2xl border-2 border-amber-400 transition"
      >
        <Bot className="w-5 h-5 text-amber-300" />
        Operations Assistant
      </button>
    );
  }

  return (
    <div className="fixed bottom-5 right-5 z-40 w-[370px] max-w-[calc(100vw-2rem)] h-[470px] rounded-2xl border-2 border-[#0B3D91] bg-surface shadow-2xl flex flex-col overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-[#0B3D91] text-white">
        <div className="flex items-center gap-2">
          <Bot className="w-4 h-4 text-amber-300" />
          <div>
            <div className="text-sm font-bold">Operations Assistant</div>
            <div className="text-[10px] text-blue-200">API-only answers · Zero external calls</div>
          </div>
        </div>
        <button onClick={() => setOpen(false)} className="p-1 rounded-lg hover:bg-white/20">
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2.5 text-xs">
        {msgs.map((m, i) => (
          <div
            key={i}
            className={`rounded-xl px-3 py-2 whitespace-pre-wrap leading-relaxed ${
              m.role === "user"
                ? "ml-8 bg-[#0B3D91] text-white"
                : "mr-4 bg-surface-2 text-ink border border-border"
            }`}
          >
            {m.text}
            {m.queries && m.queries.length > 0 && (
              <div className="mt-1.5 pt-1 border-t border-border/60 text-[10px] text-muted font-mono">
                API: {m.queries.map((qr) => `${qr.endpoint} (${qr.query})`).join(" · ")}
              </div>
            )}
          </div>
        ))}
        {busy && <div className="text-muted text-[11px] italic px-1">Running backend API query…</div>}
      </div>

      <div className="px-3 pb-2 flex flex-col gap-1">
        {SUGGESTED_QUESTIONS.map((p) => (
          <button
            key={p}
            onClick={() => send(p)}
            disabled={busy}
            className="text-left rounded-lg border border-border bg-surface-2 hover:border-[#0B3D91] px-2.5 py-1.5 text-[11px] font-medium text-ink transition"
          >
            {p}
          </button>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
        className="p-2.5 border-t border-border flex items-center gap-2"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a question grounded in API data…"
          className="flex-1 rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs text-ink focus:outline-none focus:border-[#0B3D91]"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="rounded-xl bg-[#0B3D91] hover:bg-[#082d6e] disabled:opacity-40 p-2 text-white"
        >
          <Send className="w-3.5 h-3.5" />
        </button>
      </form>
    </div>
  );
}
