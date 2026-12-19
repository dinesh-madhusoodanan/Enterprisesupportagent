"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { Chip, ErrorBanner, Skeleton, StatTile, useApi } from "@/components/ui";
import { api } from "@/lib/api";
import { PROXY_RUNBOOK } from "@/lib/samples";

type Run = { id: string; sample_size: number; accuracy_pct: number; groundedness_pct: number; leaks_count: number;
  sev_a_recall_pct: number; note: string; created_at: string; sev_a_detected: number | null; sev_a_total: number | null;
  edit_hotspots: { product: string; section: string; edit_rate_pct: number; tickets: number; hint: string }[];
  per_product: Record<string, { tickets: number; accuracy_pct: number; edit_rate_pct: number }> };
type WS = {
  tenant: { id: string; name: string; region_boundary: string | null; rollout_stage: number; autonomy_unlocked_types: string[]; ai_disclosure_enabled: boolean };
  rollout_stages: string[];
  sources: { id: string; scope: string; repo_or_name: string; title: string; version_stamp: string; license: string; product: string; chunks: number }[];
  global_redlines: { id: string; kind: string; message: string }[];
  tenant_guardrails: { id: string; rule_type: string; pattern: string; description: string; enforced_by: string }[];
  replay_runs: Run[];
  doc_gaps: { id: string; product: string; description: string; status: string }[];
  accuracy_gate: { replay_accuracy_pct: number | null; replay_sample: number; live_accuracy_pct: number; live_reviews: number;
    lock_pct: number; lock_min_reviews: number; step_up_enabled: boolean; reason: string | null;
    tenant_approval_without_edit_pct: number | null; points_below_lock: number | null };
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

  const unlocked = data.tenant.autonomy_unlocked_types.length > 0;
  const hot = latest?.edit_hotspots[0];
  const sourcesByScope = [
    { scope: "global", label: "Microsoft Learn (global, CC-BY-4.0)" },
    { scope: "tenant", label: `${data.tenant.name} runbooks (tenant only)` },
  ];
  const addSource = (product: string) => {
    setRb((r) => ({ ...r, product }));
    document.getElementById("rb-title")?.focus();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="mr-auto text-xl font-semibold">
          FDE Deployment Workspace • Tenant: {data.tenant.name}
          {data.tenant.region_boundary && <span className="font-normal text-slate-600"> (Region Boundary: {data.tenant.region_boundary})</span>}
        </h1>
        <span className={`rounded-full px-3 py-1 text-xs font-bold ${unlocked ? "bg-green-100 text-green-900" : "bg-[#1b3358] text-white"}`}>
          <span aria-hidden>{unlocked ? "✓ " : "🔒 "}</span>
          {unlocked ? `Autonomy: unlocked for ${data.tenant.autonomy_unlocked_types.join(", ")}` : "Autonomy: 100% HITL Locked"}
        </span>
      </div>
      {err && <ErrorBanner message={err} />}
      {msg && <p role="status" className="card border-green-500 text-sm"><span aria-hidden>✓ </span>{msg}</p>}

      <ol aria-label="Rollout stages" className="card flex flex-wrap items-center gap-2">
        {data.rollout_stages.map((s, i) => {
          const n = i + 1;
          const isLast = n === data.rollout_stages.length;
          const done = n < data.tenant.rollout_stage || (isLast && unlocked);
          const cur = n === data.tenant.rollout_stage;
          return (
            <li key={s} aria-current={cur ? "step" : undefined} className="flex items-center gap-2">
              {i > 0 && <span aria-hidden className="h-0.5 w-6 bg-slate-300" />}
              <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                cur ? "border-[#1b3358] bg-[#1b3358] text-white" : done ? "border-green-500 bg-green-50 text-green-900" : "border-slate-300 text-slate-600"}`}>
                {done ? "✓ " : `${n}. `}{s}{isLast && !unlocked ? " (LOCKED)" : ""}
              </span>
            </li>
          );
        })}
      </ol>

      <section aria-label="Accuracy gate" className="card space-y-3" data-testid="accuracy-gate">
        <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-5">
          <StatTile label="Replay Accuracy" value={g.replay_accuracy_pct != null ? `${g.replay_accuracy_pct.toFixed(1)}%` : "—"}
            hint={`${g.replay_sample} tickets • lock ${g.lock_pct}%`} status={g.replay_accuracy_pct != null && g.replay_accuracy_pct < g.lock_pct ? "breach" : "ok"} />
          <StatTile label="Approved w/o Edit" value={g.tenant_approval_without_edit_pct != null ? `${g.tenant_approval_without_edit_pct.toFixed(1)}%` : "—"}
            hint="Live reviews for this tenant" />
          <StatTile label="Groundedness" value={latest ? `${latest.groundedness_pct}%` : "—"} hint="Claims with a cited source" />
          <StatTile label="Guardrail Leaks" value={latest ? String(latest.leaks_count) : "—"} hint="Target: 0" status={latest && latest.leaks_count > 0 ? "breach" : "ok"} />
          <StatTile label="Sev-A Recall"
            value={latest ? (latest.sev_a_total != null ? `${latest.sev_a_detected} / ${latest.sev_a_total}` : `${latest.sev_a_recall_pct}%`) : "—"}
            hint="Outages caught in replay" />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <p className="mr-auto text-sm">
            {g.points_below_lock != null && g.points_below_lock > 0 ? (
              <><span aria-hidden>🔒 </span><strong>{data.tenant.name} is {g.points_below_lock} pts below the {g.lock_pct}% global accuracy lock.</strong>{" "}
                Every draft stays at 100% human review{g.reason ? ` (${g.reason.toLowerCase()})` : ""}.</>
            ) : g.reason ? <><span aria-hidden>🔒 </span>Locked at 100% human review: {g.reason}.</> : <><span aria-hidden>✓ </span>Accuracy lock met.</>}
          </p>
          <button className="btn-secondary" disabled={!g.step_up_enabled || !!busy}
            onClick={() => run("stepup", async () => { await api(`/api/fde/tenants/${id}/autonomy/request`, { method: "POST", json: { ticket_type: "Teams" } }); return "Step-up requested"; })}>
            Request Autonomy Step-Up
          </button>
          <button className="btn-primary" disabled={!!busy}
            onClick={() => run("replay", async () => { const r = await api<Run>(`/api/fde/tenants/${id}/replay`, { method: "POST", json: { note: "Manual rerun" } }); return `Replay complete: ${r.accuracy_pct}% over ${r.sample_size} tickets`; })}>
            {busy === "replay" ? "Replaying 200 tickets..." : "Run 200-Ticket Replay"}
          </button>
        </div>
      </section>

      {latest && (
        <section aria-label="Per-product accuracy" className="grid gap-4 lg:grid-cols-[1fr_360px]">
          <div className="card">
            <h2 className="mb-2 font-semibold">Accuracy by Product (last replay)</h2>
            <ul className="space-y-2 text-sm">
              {Object.entries(latest.per_product).map(([p, v]) => {
                const h = latest.edit_hotspots.find((x) => x.product === p);
                return (
                  <li key={p}>
                    <div className="flex items-center justify-between">
                      <span className="font-medium">{p} <span className="text-xs text-slate-600">({v.tickets} tickets)</span></span>
                      <span className="flex items-center gap-2">
                        {h && <Chip tone="warn">Hotspot {v.edit_rate_pct}% • {h.section}</Chip>}
                        <span className={`font-semibold ${v.accuracy_pct < g.lock_pct ? "text-amber-900" : "text-green-800"}`}>{v.accuracy_pct}%</span>
                      </span>
                    </div>
                    <div className="mt-1 h-2 rounded bg-slate-100" aria-hidden>
                      <div className={`h-2 rounded ${h ? "bg-amber-500" : "bg-[#1b3358]"}`} style={{ width: `${v.accuracy_pct}%` }} />
                    </div>
                  </li>
                );
              })}
            </ul>
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer">Replay history</summary>
              <ul>{data.replay_runs.map((r) => <li key={r.id}>{new Date(r.created_at).toLocaleString()} • {r.accuracy_pct}% • {r.note}</li>)}</ul>
            </details>
          </div>
          {hot ? (
            <div className="rounded-lg border-2 border-amber-500 bg-amber-50 p-4 text-sm text-amber-950" aria-label="Edit hotspot">
              <p className="font-bold"><span aria-hidden>⚠ </span>Edit Hotspot Detected: {hot.product} ({Math.round(hot.edit_rate_pct / 10)} in 10 drafts edited)</p>
              <p className="mt-1">Reviewers keep rewriting the <strong>{hot.section}</strong> section. {hot.hint}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button className="btn-primary" onClick={() => addSource(hot.product)}>Add Source &amp; Rerun</button>
                <button className="btn-secondary" disabled={!!busy}
                  onClick={() => run("gap", async () => { await api(`/api/fde/tenants/${id}/doc-gaps`, { method: "POST", json: { product: hot.product, description: `${hot.product}: ${hot.hint}` } }); return "Doc gap filed"; })}>
                  File Doc Gap
                </button>
              </div>
              {data.doc_gaps.map((dg) => <p key={dg.id} className="mt-2"><span aria-hidden>📄 </span>Doc gap ({dg.status}): {dg.description}</p>)}
            </div>
          ) : (
            <div className="card text-sm"><span aria-hidden>✓ </span>No edit hotspots in the last replay.</div>
          )}
        </section>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <section aria-label="Grounding sources" className="card space-y-2 text-sm">
          <h2 className="font-semibold">Grounding Sources</h2>
          {sourcesByScope.map((grp) => (
            <div key={grp.scope}>
              <h3 className="text-xs font-semibold uppercase text-slate-600">{grp.label}</h3>
              <ul className="max-h-48 space-y-1 overflow-auto">
                {data.sources.filter((s) => s.scope === grp.scope).map((s) => (
                  <li key={s.id} className="flex justify-between gap-2 border-b border-slate-100 py-1">
                    <span>{s.title}</span>
                    <span className="shrink-0 text-xs text-slate-600">Rev <span className="font-mono">{s.version_stamp}</span> • <span className="text-green-800">✓ Synced/Indexed</span> ({s.chunks})</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <h3 className="pt-2 font-semibold">+ Upload Runbook</h3>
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

        <section aria-label="Guardrails" className="card space-y-3 text-sm">
          <h2 className="font-semibold">Layered Tenant Guardrails</h2>
          <div className="rounded-md border border-slate-300 bg-slate-50 p-3">
            <h3 className="text-xs font-bold uppercase text-slate-700"><span aria-hidden>🔒 </span>Immutable Global Redlines</h3>
            <ul className="mt-1 list-disc pl-5">{data.global_redlines.map((r) => <li key={r.id}>{r.message}</li>)}</ul>
          </div>
          <ul className="space-y-2">
            {data.tenant_guardrails.map((r, i) => (
              <li key={r.id} className="rounded-md border border-slate-200 p-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold">POLICY-{i + 1}</span>
                  <Chip tone="good">ACTIVE</Chip>
                </div>
                <p>{r.description}</p>
                <p className="text-xs text-slate-600"><code>{r.pattern}</code> • enforced by {r.enforced_by}</p>
              </li>
            ))}
          </ul>
          <label htmlFor="pol-pattern" className="label">Forbidden pattern (regular expression)</label>
          <input id="pol-pattern" className="input font-mono" value={policy.pattern_or_prompt} onChange={(e) => setPolicy({ ...policy, pattern_or_prompt: e.target.value })} />
          <label htmlFor="pol-desc" className="label">Description</label>
          <input id="pol-desc" className="input" value={policy.description} onChange={(e) => setPolicy({ ...policy, description: e.target.value })} />
          <div className="flex flex-wrap gap-2">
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
