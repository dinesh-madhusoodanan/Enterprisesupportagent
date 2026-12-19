"use client";

import Link from "next/link";
import { Chip, Empty, ErrorBanner, SeverityBadge, Skeleton, useApi } from "@/components/ui";

type Card = {
  id: string; case_number: string; title: string; tenant: string; product: string; severity: string;
  status: string; cohort: string; sla_minutes_left: number; chips: string[];
};

const BORDER: Record<string, string> = { SevA: "border-l-red-700", SevB: "border-l-amber-500", SevC: "border-l-slate-400" };

function sla(m: number) {
  if (m < 0) return `SLA breached ${Math.abs(m)} min ago`;
  if (m < 120) return `${m} min to SLA`;
  return `${Math.round(m / 60)} h to SLA`;
}

export default function Queue() {
  const { data, error, loading, reload } = useApi<{ cards: Card[] }>("/api/console/queue", 10000);
  if (loading) return <Skeleton lines={5} label="Loading review queue..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Queue unavailable"} onRetry={reload} />;
  if (!data.cards.length) return <Empty title="Queue clear — no tickets awaiting review" />;
  return (
    <div className="space-y-3">
      <h1 className="text-xl font-semibold">Review queue <span className="text-sm font-normal text-slate-600">({data.cards.length}, SLA order)</span></h1>
      <ul className="space-y-2">
        {data.cards.map((c) => (
          <li key={c.id}>
            <Link href={`/console/ticket/${c.id}`}
              className={`card flex flex-wrap items-center gap-3 border-l-8 hover:border-blue-600 ${BORDER[c.severity] ?? ""}`}>
              <SeverityBadge severity={c.severity} />
              <span className="min-w-0 flex-1">
                <span className="block font-medium">{c.title}</span>
                <span className="text-xs text-slate-600">{c.case_number} · {c.tenant} · {c.product} · Cohort {c.cohort}</span>
              </span>
              <span className={`text-sm font-semibold ${c.sla_minutes_left < 60 ? "text-red-800" : "text-slate-700"}`}>{sla(c.sla_minutes_left)}</span>
              <span className="flex w-full flex-wrap gap-1 sm:w-auto">
                {c.chips.map((ch) => (
                  <Chip key={ch} tone={/blocked|Sev-A|Security|failed|Tone/.test(ch) ? "bad" : /missing/.test(ch) ? "warn" : "neutral"}>{ch}</Chip>
                ))}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
