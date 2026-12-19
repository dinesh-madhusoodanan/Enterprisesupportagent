"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Chip, ErrorBanner, Skeleton, StatTile, useApi } from "@/components/ui";
import { api } from "@/lib/api";

type Incident = {
  id: string; severity: string; title: string; region: string | null; common_signal: string; status: string;
  findings: { summary: string; first_seen: string; last_seen: string; icm_id?: string;
    deploy_correlation: { id: string; service: string; region: string; ring: string; change: string; at: string }[] };
  blast_radius: { tickets: number; tenants: number; region: string | null; signal: string };
  customer_statement: string; statement_check: { pass?: boolean; issues?: string[] }; statement_approved: boolean;
  next_update_at: string | null; false_escalation: boolean; false_escalation_note: string | null;
  handoff_seconds: number; handoff_within_slo: boolean;
  linked_tickets: { id: string; case_number: string; tenant: string; title: string; status: string; created_at: string }[];
};

const t = (iso: string) => new Date(iso).toISOString().slice(11, 16) + " UTC";

export default function IncidentView() {
  const { id } = useParams<{ id: string }>();
  const { data, error, loading, reload, setData } = useApi<Incident>(`/api/incidents/${id}`);
  const [statement, setStatement] = useState("");
  const [checkedText, setCheckedText] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- seed the editor from the loaded statement
    if (data && !statement) setStatement(data.customer_statement);
  }, [data, statement]);

  if (loading) return <Skeleton lines={5} label="Loading blast radius and timeline..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Incident not found"} onRetry={reload} />;

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setErr(null);
    try { await fn(); } catch (e) { setErr(e instanceof Error ? e.message : "Failed"); } finally { setBusy(false); }
  };
  const check = () => run(async () => {
    const r = await api<{ pass: boolean; issues: string[] }>(`/api/incidents/${id}/statement/check`, { method: "POST", json: { text: statement } });
    setData({ ...data, statement_check: r, statement_approved: false, customer_statement: statement });
    setCheckedText(statement);
  });
  const approve = () => run(async () => {
    const r = await api<{ pending_drafts_updated: number; incident: Incident }>(`/api/incidents/${id}/statement/approve`, { method: "POST" });
    setData(r.incident);
    setMsg(`Statement approved and added to ${r.pending_drafts_updated} pending drafts. Engineers still review each send.`);
  });
  const falseEsc = () => run(async () => {
    setData(await api<Incident>(`/api/incidents/${id}/false-escalation`, { method: "POST", json: { note } }));
    setMsg("Marked as false escalation. Tickets returned to the support queue.");
  });
  const unlink = (ticketId: string) => run(async () => setData(await api<Incident>(`/api/incidents/${id}/links/${ticketId}`, { method: "DELETE" })));

  const canApprove = data.statement_check?.pass === true && checkedText === statement && !data.statement_approved;

  return (
    <div className="space-y-4">
      <header className={`rounded-lg p-4 text-white ${data.false_escalation ? "bg-slate-700" : "bg-red-700"}`}>
        <p className="text-sm font-semibold">▲ {data.severity} · {data.findings.icm_id ?? "ICM"} · {data.status}</p>
        <h1 className="text-2xl font-bold">{data.title}</h1>
        <p className="text-sm">Hand-off {Math.round(data.handoff_seconds)} s {data.handoff_within_slo ? "(within 5 min SLO)" : "(SLO breached)"}</p>
      </header>
      {err && <ErrorBanner message={err} />}
      {msg && <p role="status" className="card border-green-500 text-sm">✓ {msg}</p>}

      <section aria-label="Blast radius" className="grid gap-3 sm:grid-cols-4">
        <StatTile label="Linked tickets" value={String(data.blast_radius.tickets)} />
        <StatTile label="Tenants" value={String(data.blast_radius.tenants)} />
        <StatTile label="Region" value={data.blast_radius.region ?? "Multiple"} />
        <StatTile label="Common signal" value={data.blast_radius.signal} />
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card space-y-2 text-sm">
          <h2 className="font-semibold">Findings</h2>
          <p data-testid="incident-findings">{data.findings.summary}</p>
          <h3 className="pt-2 font-semibold">Timeline</h3>
          <ol className="space-y-1">
            {data.findings.deploy_correlation.map((d) => (
              <li key={d.id}>🛠 {t(d.at)} · Deployment {d.id}: {d.service} ({d.ring}) — {d.change}</li>
            ))}
            <li>⚠ {t(data.findings.first_seen)} · First customer report</li>
            <li>⚠ {t(data.findings.last_seen)} · Latest customer report</li>
          </ol>
        </section>

        <section className="card space-y-2 text-sm">
          <h2 className="font-semibold">Unified customer statement</h2>
          <label htmlFor="statement" className="sr-only">Customer statement</label>
          <textarea id="statement" rows={5} className="input" value={statement} disabled={data.false_escalation}
            onChange={(e) => setStatement(e.target.value)} />
          {data.statement_check?.pass === true && checkedText === statement && <Chip tone="good">Brand check PASS</Chip>}
          {data.statement_check?.pass === false && data.statement_check.issues?.map((i) => <p key={i} className="text-red-800">✖ {i}</p>)}
          {data.statement_approved && <Chip tone="good">Approved and propagated</Chip>}
          <div className="flex gap-2">
            <button className="btn-secondary" disabled={busy || data.false_escalation} onClick={check}>Run brand check</button>
            <button className="btn-primary" disabled={busy || !canApprove} onClick={approve}>Approve Statement</button>
          </div>
          <p className="text-xs text-slate-600">Edits after approval update pending drafts only; sent replies never change.</p>
        </section>
      </div>

      <section className="card">
        <h2 className="mb-2 font-semibold">Linked tickets</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead><tr className="border-b"><th className="py-1">Case</th><th>Tenant</th><th>Title</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>
              {data.linked_tickets.map((lt) => (
                <tr key={lt.id} className="border-b last:border-0">
                  <td className="py-1"><a className="text-blue-800 underline" href={`/console/ticket/${lt.id}`}>{lt.case_number}</a></td>
                  <td>{lt.tenant}</td><td>{lt.title}</td><td>{lt.status}</td>
                  <td><button className="btn-secondary py-1" disabled={busy || data.false_escalation} onClick={() => unlink(lt.id)}>Unlink</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {!data.false_escalation ? (
        <section className="card space-y-2 text-sm">
          <h2 className="font-semibold">Mark false escalation</h2>
          <label htmlFor="note" className="label">Contradicting evidence (required)</label>
          <textarea id="note" rows={2} className="input" value={note} onChange={(e) => setNote(e.target.value)} />
          <button className="btn-secondary" disabled={busy || !note.trim()} onClick={falseEsc}>Mark false escalation and return to support</button>
        </section>
      ) : (
        <p className="card text-sm">False escalation: {data.false_escalation_note}</p>
      )}
    </div>
  );
}
