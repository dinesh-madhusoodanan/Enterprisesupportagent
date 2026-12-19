"use client";

import { Chip, ErrorBanner, Skeleton, StatTile, useApi } from "@/components/ui";
import { GRAFANA_URL } from "@/lib/api";

type Block = {
  tickets: number; accuracy_pct: number; reviews: number; approval_without_edit_pct: number; avg_handle_time_sec: number;
  guardrail_leaks: number; guardrail_block_rate_pct: number; faithfulness_pass_pct: number;
  draft_latency_p95_ms: number | null; draft_latency_p99_ms: number | null; tone_mean: number | null; rubric_fail_pct: number;
  escalations: number; escalation_precision_pct: number | null; escalation_handoff_p95_s: number | null; cost_per_ticket_usd: number | null;
  meaning?: string;
};
type Summary = {
  overall: Block; cohorts: Record<string, Block>; per_type: Record<string, { reviews: number; accuracy_pct: number; eligible_for_step_up: boolean }>;
  gate: { accuracy_pct: number; reviews: number; lock_pct: number; lock_min_reviews: number };
  sev_a_recall_pct: number | null; cost_budget_per_ticket: number; cost_budget_breached: boolean;
  alerts: { id: string; title: string; value: number | null; state: string; firing: boolean }[];
};

const fmt = (v: number | null | undefined, suffix = "", digits = 1) => (v == null ? "—" : `${v.toFixed(digits)}${suffix}`);

const ROWS: [string, (b: Block) => string][] = [
  ["Tickets", (b) => String(b.tickets)],
  ["Accuracy (census)", (b) => fmt(b.accuracy_pct, "%")],
  ["Approval without edit", (b) => fmt(b.approval_without_edit_pct, "%")],
  ["Avg handle time", (b) => fmt(b.avg_handle_time_sec / 60, " min")],
  ["Guardrail block rate", (b) => fmt(b.guardrail_block_rate_pct, "%")],
  ["Guardrail leaks", (b) => String(b.guardrail_leaks)],
  ["Faithfulness pass", (b) => fmt(b.faithfulness_pass_pct, "%")],
  ["Draft p95 / p99", (b) => `${fmt(b.draft_latency_p95_ms, " ms", 0)} / ${fmt(b.draft_latency_p99_ms, " ms", 0)}`],
  ["Tone mean", (b) => fmt(b.tone_mean, "/5", 2)],
  ["Rubric fail rate", (b) => fmt(b.rubric_fail_pct, "%")],
  ["Escalation precision", (b) => fmt(b.escalation_precision_pct, "%")],
  ["$ / ticket (est.)", (b) => (b.cost_per_ticket_usd == null ? "—" : `$${b.cost_per_ticket_usd.toFixed(4)}`)],
];

export default function Analytics() {
  const { data, error, loading, reload } = useApi<Summary>("/api/analytics/summary", 15000);
  if (loading) return <Skeleton lines={6} label="Loading quality analytics..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Telemetry query error"} onRetry={reload} />;
  const o = data.overall;
  if (!o.tickets && !data.gate.reviews) return <p className="card">No review telemetry recorded yet</p>;
  const firing = data.alerts.filter((a) => a.firing);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-semibold">Quality analytics</h1>
        <a className="btn-secondary" href={GRAFANA_URL} target="_blank" rel="noreferrer">Open Grafana dashboard ↗</a>
      </div>
      {firing.map((a) => (
        <p key={a.id} role="alert" className="rounded-md border border-red-400 bg-red-50 p-3 text-sm font-semibold text-red-900">✖ Alert firing: {a.title} (value {a.value})</p>
      ))}

      <section aria-label="Key metrics" className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <StatTile label="Rolling accuracy" value={fmt(data.gate.accuracy_pct, "%")} hint={`${data.gate.reviews} reviews · lock ${data.gate.lock_pct}% / ${data.gate.lock_min_reviews}`} />
        <StatTile label="Approval without edit" value={fmt(o.approval_without_edit_pct, "%")} />
        <StatTile label="Guardrail leaks" value={String(o.guardrail_leaks)} status={o.guardrail_leaks > 0 ? "breach" : "ok"} />
        <StatTile label="Escalation precision / recall" value={`${fmt(o.escalation_precision_pct, "%", 0)} / ${fmt(data.sev_a_recall_pct, "%", 0)}`} hint="recall from latest replay" />
        <StatTile label="Draft latency p95 / p99" value={`${fmt((o.draft_latency_p95_ms ?? 0) / 1000, "s", 2)} / ${fmt((o.draft_latency_p99_ms ?? 0) / 1000, "s", 2)}`} hint="SLO 60 s / 120 s"
          status={(o.draft_latency_p95_ms ?? 0) > 60000 ? "breach" : "ok"} />
        <StatTile label="Tone mean · rubric fails" value={`${fmt(o.tone_mean, "", 2)} · ${fmt(o.rubric_fail_pct, "%", 0)}`} />
        <StatTile label="Avg handle time" value={fmt(o.avg_handle_time_sec / 60, " min")} />
        <StatTile label="$ / ticket (est.)" value={o.cost_per_ticket_usd == null ? "—" : `$${o.cost_per_ticket_usd.toFixed(4)}`}
          hint={`budget $${data.cost_budget_per_ticket.toFixed(2)}`} status={data.cost_budget_breached ? "breach" : "ok"} />
        <StatTile label="Faithfulness pass" value={fmt(o.faithfulness_pass_pct, "%")} hint="before engineer fixes" />
        <StatTile label="Escalation hand-off p95" value={fmt(o.escalation_handoff_p95_s, " s", 0)} hint="SLO 300 s" status={(o.escalation_handoff_p95_s ?? 0) > 300 ? "breach" : "ok"} />
      </section>

      <section aria-label="Cohort comparison" className="card overflow-x-auto">
        <h2 className="mb-2 font-semibold">A/B/C cohort comparison</h2>
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Quality metrics by rollout cohort</caption>
          <thead>
            <tr className="border-b"><th className="py-1">Metric</th>{Object.keys(data.cohorts).map((c) => <th key={c} scope="col">Cohort {c}</th>)}</tr>
          </thead>
          <tbody>
            {ROWS.map(([label, f]) => (
              <tr key={label} className="border-b last:border-0"><th scope="row" className="py-1 font-normal">{label}</th>
                {Object.values(data.cohorts).map((b, i) => <td key={i} className="tabular-nums">{f(b)}</td>)}</tr>
            ))}
          </tbody>
        </table>
        <ul className="mt-2 text-xs text-slate-600">{Object.entries(data.cohorts).map(([c, b]) => <li key={c}>{c}: {b.meaning}</li>)}</ul>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section aria-label="Per-type accuracy" className="card">
          <h2 className="mb-2 font-semibold">Accuracy by ticket type</h2>
          <table className="w-full text-left text-sm">
            <thead><tr className="border-b"><th className="py-1">Type</th><th>Reviews</th><th>Accuracy</th><th>Step-up</th></tr></thead>
            <tbody>
              {Object.entries(data.per_type).map(([t, v]) => (
                <tr key={t} className="border-b last:border-0"><td className="py-1">{t}</td><td>{v.reviews}</td><td className="tabular-nums">{fmt(v.accuracy_pct, "%")}</td>
                  <td>{v.eligible_for_step_up ? <Chip tone="good">Eligible</Chip> : <Chip>Locked</Chip>}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
        <section aria-label="Alert rules" className="card">
          <h2 className="mb-2 font-semibold">Alert rules (also provisioned in Grafana)</h2>
          <ul className="space-y-1 text-sm">
            {data.alerts.map((a) => (
              <li key={a.id} className="flex items-center justify-between gap-2">
                <span>{a.title}</span>
                <Chip tone={a.firing ? "bad" : a.state === "ok" ? "good" : "neutral"}>{a.state}{a.value != null ? ` · ${a.value}` : ""}</Chip>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
