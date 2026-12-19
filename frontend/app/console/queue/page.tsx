"use client";

import Link from "next/link";
import { useState } from "react";
import { Chip, Empty, ErrorBanner, Skeleton, useApi } from "@/components/ui";

type Tone = "neutral" | "warn" | "bad" | "good" | "info";
type Card = {
  id: string; case_number: string; title: string; tenant: string; product: string; severity: string;
  status: string; cohort: string; sla_minutes_left: number; chips: string[]; meta: string[];
  primary_chip: { label: string; tone: Tone }; action_label: string; has_guardrail_flags: boolean; sev_a_suggested: boolean;
};
type Queue = { cards: Card[]; counts: { all: number; guardrail_flags: number; sev_a_suggested: number } };

const BORDER: Record<string, string> = { SevA: "border-l-red-700", SevB: "border-l-amber-500", SevC: "border-l-blue-600" };
const SEV_PILL: Record<string, string> = {
  SevA: "bg-red-700 text-white", SevB: "bg-amber-200 text-amber-950", SevC: "bg-blue-100 text-blue-900",
};
const SEV_ICON: Record<string, string> = { SevA: "▲", SevB: "◆", SevC: "●" };

function sla(m: number) {
  if (m < 0) return `SLA: breached ${Math.abs(m)}m ago`;
  if (m < 120) return `SLA: ${m}m left`;
  return `SLA: ${Math.floor(m / 60)}h ${m % 60}m left`;
}

type Filter = "all" | "flags" | "seva";

export default function Queue() {
  const { data, error, loading, reload } = useApi<Queue>("/api/console/queue", 10000);
  const [filter, setFilter] = useState<Filter>("all");
  if (loading) return <Skeleton lines={5} label="Loading review queue..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Queue unavailable"} onRetry={reload} />;
  if (!data.cards.length) return <Empty title="Queue clear — no tickets awaiting review" />;
  const cards = data.cards.filter((c) => filter === "all" || (filter === "flags" ? c.has_guardrail_flags : c.sev_a_suggested));
  const pills: { id: Filter; label: string }[] = [
    { id: "all", label: `All Open (${data.counts.all})` },
    { id: "flags", label: `Guardrail Flags (${data.counts.guardrail_flags})` },
    { id: "seva", label: `Sev-A Suggested (${data.counts.sev_a_suggested})` },
  ];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="mr-auto text-xl font-semibold">Review Queue — Sorted by SLA Time Remaining</h1>
        <div role="group" aria-label="Filter queue" className="flex flex-wrap gap-2">
          {pills.map((p) => (
            <button key={p.id} type="button" aria-pressed={filter === p.id} onClick={() => setFilter(p.id)}
              className={`rounded-full border px-3 py-1 text-sm font-medium ${
                filter === p.id ? "border-[#1b3358] bg-[#1b3358] text-white" : "border-slate-300 bg-white text-slate-800 hover:bg-slate-50"}`}>
              {p.label}
            </button>
          ))}
        </div>
      </div>
      {!cards.length && <Empty title="No tickets match this filter" />}
      <ul className="space-y-3">
        {cards.map((c) => (
          <li key={c.id} className={`card flex flex-wrap items-center gap-4 border-l-8 ${BORDER[c.severity] ?? ""}`}>
            <span className={`inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-bold ${SEV_PILL[c.severity] ?? SEV_PILL.SevC}`}
              aria-label={`Severity ${c.severity.replace("Sev", "Sev ")}`}>
              <span aria-hidden>{SEV_ICON[c.severity] ?? "●"}</span>SEV {c.severity.replace("Sev", "")}
            </span>
            <div className="min-w-0 flex-1">
              <Link href={`/console/ticket/${c.id}`} className="font-semibold hover:underline">
                {c.case_number} • {c.tenant} — &ldquo;{c.title}&rdquo;
              </Link>
              <p className="text-xs text-slate-600">{[...c.meta, `Cohort ${c.cohort}`].join(" • ")}</p>
              <div className="mt-1 flex flex-wrap gap-1">
                <Chip tone={c.primary_chip.tone}>{c.primary_chip.label}</Chip>
                {c.chips.filter((ch) => !c.primary_chip.label.includes(ch)).map((ch) => (
                  <Chip key={ch} tone={/Sev-A|Security|failed/.test(ch) ? "bad" : /blocked|missing|Tone/.test(ch) ? "warn" : "neutral"}>{ch}</Chip>
                ))}
              </div>
            </div>
            <span className={`text-sm font-semibold ${c.sla_minutes_left < 60 ? "text-red-800" : "text-slate-700"}`}>{sla(c.sla_minutes_left)}</span>
            <Link href={`/console/ticket/${c.id}`} aria-hidden tabIndex={-1} className={c.sev_a_suggested ? "btn-danger" : "btn-primary"}>
              {c.action_label} <span aria-hidden>→</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
