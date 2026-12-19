"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

export function useApi<T>(path: string | null, pollMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (!path) return;
    try {
      const d = await api<T>(path);
      setData(d);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setLoading(false);
    }
  }, [path]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    void load();
    if (!pollMs) return;
    const t = setInterval(load, pollMs);
    return () => clearInterval(t);
  }, [load, pollMs]);

  return { data, error, loading, reload: load, setData };
}

export function Skeleton({ lines = 3, label }: { lines?: number; label: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-2">
      <span className="text-sm text-slate-700">{label}</span>
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} className="skeleton h-4" style={{ width: `${90 - i * 12}%` }} />
      ))}
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-center justify-between gap-4 rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-900">
      <span>
        <strong>Error:</strong> {message}
      </span>
      {onRetry && (
        <button className="btn-secondary" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="card text-center text-slate-700">
      <p className="font-semibold">{title}</p>
      {children && <div className="mt-3">{children}</div>}
    </div>
  );
}

const SEV: Record<string, { label: string; icon: string; cls: string }> = {
  SevA: { label: "Sev A", icon: "▲", cls: "bg-red-700 text-white" },
  SevB: { label: "Sev B", icon: "◆", cls: "bg-amber-200 text-amber-950" },
  SevC: { label: "Sev C", icon: "●", cls: "bg-slate-200 text-slate-900" },
};

/** Severity is shown as icon + text, never color alone. */
export function SeverityBadge({ severity }: { severity: string }) {
  const s = SEV[severity] ?? SEV.SevC;
  return (
    <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-bold ${s.cls}`} aria-label={`Severity ${s.label}`}>
      <span aria-hidden>{s.icon}</span>
      {s.label}
    </span>
  );
}

export function Chip({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "warn" | "bad" | "good" | "info" }) {
  const cls = {
    neutral: "bg-slate-100 text-slate-800 border-slate-300",
    warn: "bg-amber-50 text-amber-950 border-amber-400",
    bad: "bg-red-50 text-red-900 border-red-400",
    good: "bg-green-50 text-green-900 border-green-500",
    info: "bg-blue-50 text-blue-900 border-blue-400",
  }[tone];
  const icon = { neutral: "", warn: "⚠ ", bad: "✖ ", good: "✓ ", info: "↺ " }[tone];
  return <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${cls}`}>{icon}{children}</span>;
}

export function CitationChip({ n, onClick }: { n: number; onClick?: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={`Citation ${n}`}
      className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded bg-blue-100 px-1 text-xs font-bold text-blue-900 hover:bg-blue-200"
    >
      {n}
    </button>
  );
}

export function StatTile({ label, value, hint, status }: { label: string; value: string; hint?: string; status?: "ok" | "breach" }) {
  return (
    <div className={`card ${status === "breach" ? "border-red-500" : ""}`}>
      <p className="text-xs font-medium uppercase tracking-wide text-slate-600">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-600">{hint}</p>}
      {status === "breach" && <p className="mt-1 text-xs font-semibold text-red-800">✖ SLO breach</p>}
    </div>
  );
}
