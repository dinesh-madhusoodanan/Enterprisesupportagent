"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { Chip, ErrorBanner, Skeleton, StatTile, useApi } from "@/components/ui";
import { api } from "@/lib/api";
import { PROXY_RUNBOOK } from "@/lib/samples";

type Run = { id: string; sample_size: number; accuracy_pct: number; groundedness_pct: number; leaks_count: number;
  sev_a_recall_pct: number; note: string; created_at: string;
  edit_hotspots: { product: string; section: string; edit_rate_pct: number; tickets: number; hint: string }[];
  per_product: Record<string, { tickets: number; accuracy_pct: number; edit_rate_pct: number }> };
type WS = {
  tenant: { id: string; name: string; rollout_stage: number; autonomy_unlocked_types: string[]; ai_disclosure_enabled: boolean };
  rollout_stages: string[];
  sources: { id: string; scope: string; repo_or_name: string; title: string; version_stamp: string; license: string; product: string; chunks: number }[];
  global_redlines: { id: string; kind: string; message: string }[];
  tenant_guardrails: { id: string; pattern: string; description: string }[];
  replay_runs: Run[];
  doc_gaps: { id: string; product: string; description: string; status: string }[];
  accuracy_gate: { replay_accuracy_pct: number | null; replay_sample: number; live_accuracy_pct: number; live_reviews: number;
    lock_pct: number; lock_min_reviews: number; step_up_enabled: boolean; reason: string | null };
};

export default function FdeWorkspace() {
  const { id } = useParams<{ id: string }>();
  const { data, error, loading, reload } = useApi<WS>(`/api/fde/tenants/${id}`);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [rb, setRb] = useState({ title: "", product: "Intune", content: "" });
  const [policy, setPolicy] = useState({ pattern_or_prompt: "", description: "" });

  if (loading) return <Skeleton lines={5} label="Loading tenant workspace..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Tenant not found"} onRetry={reload} />;

  const run = async (label: string, fn: () => Promise<string | void>) => {
    setBusy(label);
    setErr(null);
    setMsg(null);
    try {
      const m = await fn();
      if (m) setMsg(m);
      await reload();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed");
    } finally {
      setBusy(null);
    }
  };
  const latest = data.replay_runs[0];
  const g = data.accuracy_gate;

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{data.tenant.name} · deployment workspace</h1>
      {err && <ErrorBanner message={err} />}
      {msg && <p role="status" className="card border-green-500 text-sm">✓ {msg}</p>}

      <ol aria-label="Rollout stages" className="flex flex-wrap gap-2">
        {data.rollout_stages.map((s, i) => {
          const n = i + 1;
          const done = n < data.tenant.rollout_stage || (n === 5 && data.tenant.autonomy_unlocked_types.length > 0);
          const cur = n === data.tenant.rollout_stage;
          return (
            <li key={s} aria-current={cur ? "step" : undefined}
              className={`rounded-full border px-3 py-1 text-xs font-semibold ${cur ? "border-blue-700 bg-blue-700 text-white" : done ? "border-blue-300 bg-blue-50 text-blue-900" : "border-slate-300 text-slate-600"}`}>
              {done ? "✓ " : `${n}. `}{s}
            </li>
          );
        })}
      </ol>

      <section aria-label="Accuracy gate" className="card space-y-2" data-testid="accuracy-gate">
        <h2 className="font-semibold">Accuracy gate</h2>
        <div className="grid gap-3 sm:grid-cols-4">
          <StatTile label="Replay accuracy" value={g.replay_accuracy_pct != null ? `${g.replay_accuracy_pct.toFixed(1)}%` : "—"}
            hint={`${g.replay_sample} tickets · lock ${g.lock_pct}%`} status={g.replay_accuracy_pct != null && g.replay_accuracy_pct < g.lock_pct ? "breach" : "ok"} />
          <StatTile label="Live accuracy (global)" value={`${g.live_accuracy_pct.toFixed(1)}%`} hint={`${g.live_reviews} reviews · lock ${g.lock_min_reviews}`} />
          <StatTile label="Groundedness" value={latest ? `${latest.groundedness_pct}%` : "—"} />
          <StatTile label="Guardrail leaks / Sev-A recall" value={latest ? `${latest.leaks_count} / ${latest.sev_a_recall_pct}%` : "—"} />
        </div>
        <button className="btn-primary" disabled={!g.step_up_enabled || !!busy}
          onClick={() => run("stepup", async () => { await api(`/api/fde/tenants/${id}/autonomy/request`, { method: "POST", json: { ticket_type: "Teams" } }); return "Step-up requested"; })}>
          Request Autonomy Step-Up
        </button>
        {g.reason && <p className="text-sm text-amber-950">🔒 Locked at 100% human review: {g.reason}.</p>}
        <button className="btn-secondary" disabled={!!busy}
          onClick={() => run("replay", async () => { const r = await api<Run>(`/api/fde/tenants/${id}/replay`, { method: "POST", json: { note: "Manual rerun" } }); return `Replay complete: ${r.accuracy_pct}% over ${r.sample_size} tickets`; })}>
          {busy === "replay" ? "Replaying 200 tickets..." : "Run replay (200 tickets)"}
        </button>
      </section>

      {latest && (
        <section aria-label="Per-product accuracy" className="card">
          <h2 className="mb-2 font-semibold">Per-product accuracy and edit hotspots</h2>
          <table className="w-full text-left text-sm">
            <thead><tr className="border-b"><th className="py-1">Product</th><th>Tickets</th><th>Accuracy</th><th>Edit rate</th><th></th></tr></thead>
            <tbody>
              {Object.entries(latest.per_product).map(([p, v]) => {
                const hot = latest.edit_hotspots.find((h) => h.product === p);
                return (
                  <tr key={p} className={`border-b last:border-0 ${hot ? "bg-amber-50" : ""}`}>
                    <td className="py-1">{p}</td><td>{v.tickets}</td><td>{v.accuracy_pct}%</td>
                    <td>{hot ? <Chip tone="warn">Hotspot {v.edit_rate_pct}% · {hot.section}</Chip> : `${v.edit_rate_pct}%`}</td>
                    <td>{hot && (
                      <button className="btn-secondary py-1" disabled={!!busy}
                        onClick={() => run("gap", async () => { await api(`/api/fde/tenants/${id}/doc-gaps`, { method: "POST", json: { product: p, description: `${p}: ${hot.hint}` } }); return "Doc gap filed"; })}>
                        File doc gap
                      </button>)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {data.doc_gaps.map((dg) => <p key={dg.id} className="mt-2 text-sm">📄 Doc gap ({dg.status}): {dg.description}</p>)}
          <details className="mt-3 text-sm">
            <summary className="cursor-pointer">Replay history</summary>
            <ul>{data.replay_runs.map((r) => <li key={r.id}>{new Date(r.created_at).toLocaleString()} · {r.accuracy_pct}% · {r.note}</li>)}</ul>
          </details>
        </section>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <section aria-label="Grounding sources" className="card space-y-2 text-sm">
          <h2 className="font-semibold">Grounding sources</h2>
          <ul className="max-h-64 space-y-1 overflow-auto">
            {data.sources.map((s) => (
              <li key={s.id}><Chip tone={s.scope === "tenant" ? "warn" : "neutral"}>{s.scope}</Chip> {s.title} · <span className="font-mono">{s.version_stamp}</span> · {s.license} · {s.chunks} chunks</li>
            ))}
          </ul>
          <h3 className="pt-2 font-semibold">Upload tenant runbook</h3>
          <button className="btn-secondary py-1" onClick={() => setRb({ title: "Contoso Intune proxy bypass", product: "Intune", content: PROXY_RUNBOOK })}>Load sample: proxy bypass runbook</button>
          <label htmlFor="rb-title" className="label">Title</label>
          <input id="rb-title" className="input" value={rb.title} onChange={(e) => setRb({ ...rb, title: e.target.value })} />
          <label htmlFor="rb-product" className="label">Product</label>
          <input id="rb-product" className="input" value={rb.product} onChange={(e) => setRb({ ...rb, product: e.target.value })} />
          <label htmlFor="rb-content" className="label">Markdown content (## sections, numbered steps)</label>
          <textarea id="rb-content" rows={6} className="input font-mono" value={rb.content} onChange={(e) => setRb({ ...rb, content: e.target.value })} />
          <button className="btn-primary" disabled={!!busy || rb.title.length < 3 || rb.content.length < 10}
            onClick={() => run("upload", async () => { const r = await api<{ version_stamp: string }>(`/api/fde/tenants/${id}/sources`, { method: "POST", json: rb }); setRb({ title: "", product: "Intune", content: "" }); return `Indexed as ${r.version_stamp}`; })}>
            Index runbook
          </button>
        </section>

        <section aria-label="Guardrails" className="card space-y-2 text-sm">
          <h2 className="font-semibold">Guardrails</h2>
          <p className="text-xs text-slate-600">Global redlines are immutable. Tenant policies layer on top.</p>
          <ul>{data.global_redlines.map((r) => <li key={r.id}>🔒 {r.message}</li>)}</ul>
          <ul>{data.tenant_guardrails.map((r) => <li key={r.id}>🏢 {r.description} <code className="text-xs">{r.pattern}</code></li>)}</ul>
          <label htmlFor="pol-pattern" className="label">Forbidden pattern (regular expression)</label>
          <input id="pol-pattern" className="input font-mono" value={policy.pattern_or_prompt} onChange={(e) => setPolicy({ ...policy, pattern_or_prompt: e.target.value })} />
          <label htmlFor="pol-desc" className="label">Description</label>
          <input id="pol-desc" className="input" value={policy.description} onChange={(e) => setPolicy({ ...policy, description: e.target.value })} />
          <div className="flex gap-2">
            <button className="btn-secondary" disabled={!!busy || !policy.pattern_or_prompt}
              onClick={() => run("test", async () => { const r = await api<{ drafts_flagged: number; sample_size: number }>(`/api/fde/tenants/${id}/guardrails/test`, { method: "POST", json: policy }); return `Policy would flag ${r.drafts_flagged} of ${r.sample_size} replayed drafts`; })}>
              {busy === "test" ? "Testing..." : "Test Policy Against Replay Set"}
            </button>
            <button className="btn-primary" disabled={!!busy || !policy.pattern_or_prompt}
              onClick={() => run("add", async () => { await api(`/api/fde/tenants/${id}/guardrails`, { method: "POST", json: policy }); setPolicy({ pattern_or_prompt: "", description: "" }); return "Policy added"; })}>
              Add policy
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}
