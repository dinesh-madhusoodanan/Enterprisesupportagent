"use client";

import Link from "next/link";
import { Chip, Empty, ErrorBanner, SeverityBadge, Skeleton, useApi } from "@/components/ui";

type Row = { id: string; title: string; severity: string; status: string; region: string | null; tickets: number; false_escalation: boolean };

export default function Incidents() {
  const { data, error, loading, reload } = useApi<Row[]>("/api/incidents", 10000);
  if (loading) return <Skeleton label="Loading incidents..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Unavailable"} onRetry={reload} />;
  const active = data.filter((i) => i.status === "active");
  return (
    <div className="space-y-3">
      <h1 className="text-xl font-semibold">Incidents</h1>
      {!active.length && <Empty title="No active Sev-A incidents" />}
      <ul className="space-y-2">
        {data.map((i) => (
          <li key={i.id}>
            <Link href={`/incident/${i.id}`} className="card flex items-center gap-3 hover:border-blue-600">
              <SeverityBadge severity={i.severity} />
              <span className="flex-1 font-medium">{i.title}</span>
              <span className="text-sm text-slate-700">{i.tickets} tickets</span>
              {i.false_escalation ? <Chip>False escalation</Chip> : <Chip tone={i.status === "active" ? "bad" : "neutral"}>{i.status}</Chip>}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
