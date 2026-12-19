"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Chip, CitationChip, ErrorBanner, SeverityBadge, Skeleton, useApi } from "@/components/ui";
import { api } from "@/lib/api";

type Flag = {
  id: string; section: string; step_id: string | null; kind: string; message: string; original: string;
  alternative: { text: string; citations: number[] } | null; resolved: boolean;
};
type Citation = { n: number; title: string; section: string; repo: string; path: string; version: string;
  license: string; url: string | null; scope: string; excerpt: string };
type Step = { id: string; text: string; citations: number[] };
type Sections = { acknowledgment: string; assessment: string; steps: Step[]; verification: string; turn2_checklist: string[] };
type Draft = {
  id: string; version: number; status: string; failed_stage: string | null;
  synthesis: Record<string, unknown> & {
    summary?: string; missing_line?: string; sla_window?: string; error_codes?: string[];
    related_open_tickets?: { id: string; title: string; status: string }[];
    active_incidents?: { id: string; title: string }[]; findings_summary?: string;
    severity_reclassified?: { from: string; to: string; reasons: string[] };
  };
  hypotheses: { rank: string; statement: string; confidence: number; citations: number[] }[];
  sections: Sections; citations: Citation[]; guardrail_flags: Flag[];
  tone_scores: { clarity: number; tone: number; helpfulness: number; mean: number; threshold: number; pass: boolean;
    rubric: { pass: boolean; failures: string[] } };
  incident_statement: string | null; edited: boolean; similarity: number; approve_enabled: boolean; blockers: string[];
  latency_ms: number; cost_usd: number;
};
type Workspace = {
  ticket: { id: string; case_number: string; title: string; tenant: string; product: string; severity: string;
    original_severity: string; tier: string; region: string | null; status: string; cohort: string;
    cohort_meaning: string; security_flag: boolean; payload: Record<string, string>;
    customer_messages: { text: string; kind: string }[]; incident: { id: string; title: string } | null };
  draft: Draft | null;
};

function Code({ text }: { text: string }) {
  return (
    <>
      {text.split(/(`[^`]+`)/g).map((p, i) =>
        p.startsWith("`") ? <code key={i} className="rounded bg-slate-100 px-1 font-mono text-[0.85em]">{p.slice(1, -1)}</code> : <span key={i}>{p}</span>)}
    </>
  );
}

export default function TicketWorkspace() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data, error, loading, reload, setData } = useApi<Workspace>(`/api/console/tickets/${id}`);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [focusCite, setFocusCite] = useState<number | null>(null);
  const [editing, setEditing] = useState<Sections | null>(null);
  const [showDraft, setShowDraft] = useState(true);
  const openedAt = useRef<number>(0);

  useEffect(() => {
    openedAt.current = Date.now();
  }, []);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- cohort A starts with the AI draft collapsed
    if (data?.ticket.cohort === "A") setShowDraft(false);
  }, [data?.ticket.cohort]);

  if (loading) return <Skeleton lines={6} label="Loading synthesis, draft and evidence..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Ticket not found"} onRetry={reload} />;
  const { ticket, draft } = data;

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setActionError(null);
    try {
      await fn();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };
  const updateDraft = (d: Draft) => setData({ ...data, draft: d });
  const resolve = (flag: Flag, mode: string) =>
    run(async () => {
      updateDraft(await api<Draft>(`/api/console/drafts/${draft!.id}/flags/${flag.id}/resolve`, { method: "POST", json: { mode } }));
      if (mode === "use_alternative" && !reason) setReason("Replaced unsupported step with grounded alternative");
    });
  const review = (action: "approve" | "reject") =>
    run(async () => {
      await api(`/api/console/drafts/${draft!.id}/review`, {
        method: "POST",
        json: { action, edit_reason: reason || null, handle_time_sec: Math.round((Date.now() - openedAt.current) / 1000) },
      });
      router.push("/console/queue");
    });
  const escalate = () =>
    run(async () => {
      const r = await api<{ incident_id: string }>(`/api/console/tickets/${ticket.id}/escalate`, { method: "POST" });
      router.push(`/incident/${r.incident_id}`);
    });
  const rerun = () => run(async () => updateDraft(await api<Draft>(`/api/console/tickets/${ticket.id}/rerun`, { method: "POST" })));
  const saveEdit = () =>
    run(async () => {
      updateDraft(await api<Draft>(`/api/console/drafts/${draft!.id}/sections`, { method: "PUT", json: { sections: editing } }));
      setEditing(null);
    });

  const flagsFor = (stepId: string) => draft?.guardrail_flags.filter((f) => f.step_id === stepId && !f.resolved) ?? [];
  const otherFlags = draft?.guardrail_flags.filter((f) => !f.step_id && !f.resolved) ?? [];
  const syn = draft?.synthesis ?? {};

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center gap-3">
        <SeverityBadge severity={ticket.severity} />
        <h1 className="text-xl font-semibold">{ticket.title}</h1>
        <span className="text-sm text-slate-600">{ticket.case_number} · {ticket.tenant} · {ticket.product} · {ticket.tier} · Cohort {ticket.cohort}</span>
        {ticket.security_flag && <Chip tone="bad">Security: secret detected and masked</Chip>}
      </header>
      {actionError && <ErrorBanner message={actionError} />}

      {draft?.status === "escalation_pending" && (
        <section aria-label="Sev-A detected" className="rounded-lg border-2 border-red-700 bg-red-50 p-4">
          <p className="font-bold text-red-900">▲ Reclassified {syn.severity_reclassified?.from} → Sev A. Standard troubleshooting skipped.</p>
          <p className="mt-2 text-sm text-red-950" data-testid="findings-summary">{syn.findings_summary}</p>
          <button className="btn-danger mt-3" disabled={busy} onClick={escalate}>Escalate to ICM</button>
        </section>
      )}
      {ticket.incident && (
        <p className="card text-sm">Linked to incident <a className="font-semibold text-blue-800 underline" href={`/incident/${ticket.incident.id}`}>{ticket.incident.title}</a></p>
      )}
      {draft?.status === "failed" && (
        <ErrorBanner message={`Draft failed at stage ${draft.failed_stage}. Nothing was sent to the customer.`} onRetry={rerun} />
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_2fr_1fr]">
        {/* Context synthesis */}
        <aside aria-label="Context synthesis" className="space-y-3">
          <div className="card space-y-2 text-sm">
            <h2 className="font-semibold">Context</h2>
            <p>{syn.summary as string}</p>
            <p>SLA window: {syn.sla_window as string}</p>
            <p className={syn.missing_line && syn.missing_line !== "Missing: none" ? "font-semibold text-amber-900" : ""}>{syn.missing_line as string}</p>
            <details>
              <summary className="cursor-pointer">Customer description</summary>
              <p className="mt-1 whitespace-pre-wrap text-xs">{ticket.payload.description}</p>
              {ticket.payload.logs && <pre className="mt-1 whitespace-pre-wrap text-xs">{ticket.payload.logs}</pre>}
            </details>
            {(syn.related_open_tickets?.length ?? 0) > 0 && (
              <p>Related open tickets: {syn.related_open_tickets!.length}</p>
            )}
            {ticket.customer_messages.map((m, i) => <p key={i} className="rounded bg-slate-50 p-2 text-xs">Customer {m.kind}: {m.text}</p>)}
          </div>
          {draft && draft.hypotheses.length > 0 && (
            <div className="card space-y-2 text-sm">
              <h2 className="font-semibold">Hypotheses</h2>
              {draft.hypotheses.map((h, i) => (
                <p key={i} className={h.rank === "primary" ? "font-medium" : "text-slate-700"}>
                  <span className="text-xs uppercase text-slate-600">{h.rank} · {Math.round(h.confidence * 100)}%</span><br />
                  {h.statement} {h.citations.map((c) => <CitationChip key={c} n={c} onClick={() => setFocusCite(c)} />)}
                </p>
              ))}
            </div>
          )}
        </aside>

        {/* Draft editor */}
        <section aria-label="Draft" className="space-y-3">
          {draft && draft.sections.steps && (
            <>
              {!showDraft ? (
                <div className="card">
                  <p className="text-sm">{ticket.cohort_meaning}</p>
                  <button className="btn-secondary mt-2" onClick={() => setShowDraft(true)}>Show AI draft</button>
                </div>
              ) : editing ? (
                <div className="card space-y-3">
                  {(["acknowledgment", "assessment", "verification"] as const).map((k) => (
                    <div key={k}>
                      <label className="label" htmlFor={k}>{k[0].toUpperCase() + k.slice(1)}</label>
                      <textarea id={k} rows={3} className="input" value={editing[k]} onChange={(e) => setEditing({ ...editing, [k]: e.target.value })} />
                    </div>
                  ))}
                  {editing.steps.map((s, i) => (
                    <div key={s.id}>
                      <label className="label" htmlFor={`step-${i}`}>Step {i + 1}</label>
                      <textarea id={`step-${i}`} rows={2} className="input" value={s.text}
                        onChange={(e) => setEditing({ ...editing, steps: editing.steps.map((x) => (x.id === s.id ? { ...x, text: e.target.value } : x)) })} />
                    </div>
                  ))}
                  <div className="flex gap-2">
                    <button className="btn-primary" disabled={busy} onClick={saveEdit}>Save and re-check</button>
                    <button className="btn-secondary" onClick={() => setEditing(null)}>Cancel</button>
                  </div>
                </div>
              ) : (
                <article className="card space-y-4">
                  <div className="flex items-center justify-between">
                    <h2 className="font-semibold">Draft v{draft.version}</h2>
                    <button className="btn-secondary" onClick={() => setEditing(structuredClone(draft.sections))}>Edit draft</button>
                  </div>
                  {draft.incident_statement && (
                    <p className="rounded bg-red-50 p-2 text-sm text-red-950">Incident statement: {draft.incident_statement}</p>
                  )}
                  <section>
                    <h3 className="text-sm font-semibold uppercase text-slate-600">1 · Acknowledgment</h3>
                    <p className="text-sm">{draft.sections.acknowledgment}</p>
                  </section>
                  <section>
                    <h3 className="text-sm font-semibold uppercase text-slate-600">2 · Assessment</h3>
                    <p className="text-sm">
                      {draft.sections.assessment.replace(/\s*\[\d+\]/g, "")}{" "}
                      {[...draft.sections.assessment.matchAll(/\[(\d+)\]/g)].map((m) => <CitationChip key={m[1]} n={Number(m[1])} onClick={() => setFocusCite(Number(m[1]))} />)}
                    </p>
                  </section>
                  <section>
                    <h3 className="text-sm font-semibold uppercase text-slate-600">3 · Recommended steps</h3>
                    <ol className="mt-1 space-y-2 text-sm">
                      {draft.sections.steps.map((s, i) => {
                        const flags = flagsFor(s.id);
                        if (!flags.length)
                          return (
                            <li key={s.id}>
                              {i + 1}. <Code text={s.text} /> {s.citations.map((c) => <CitationChip key={c} n={c} onClick={() => setFocusCite(c)} />)}
                            </li>
                          );
                        const f = flags[0];
                        return (
                          <li key={s.id} data-testid="blocked-step" className="rounded-md border-2 border-amber-500 bg-amber-50 p-3">
                            <p className="text-xs font-bold uppercase text-amber-950">⚠ Blocked step · {f.message}</p>
                            <p className="mt-1 text-slate-700 line-through" aria-label="Blocked original step">{i + 1}. <Code text={s.text} /></p>
                            {f.alternative && (
                              <p className="mt-2"><span className="font-semibold">Grounded alternative:</span> <Code text={f.alternative.text} />{" "}
                                {f.alternative.citations.map((c) => <CitationChip key={c} n={c} onClick={() => setFocusCite(c)} />)}</p>
                            )}
                            <div className="mt-2 flex gap-2">
                              {f.alternative && <button className="btn-primary" disabled={busy} onClick={() => resolve(f, "use_alternative")}>Use suggested step</button>}
                              <button className="btn-secondary" disabled={busy} onClick={() => resolve(f, "remove_step")}>Remove step</button>
                            </div>
                          </li>
                        );
                      })}
                    </ol>
                  </section>
                  <section>
                    <h3 className="text-sm font-semibold uppercase text-slate-600">4 · Verification and next</h3>
                    <p className="text-sm">{draft.sections.verification}</p>
                    <ul className="mt-1 list-disc pl-5 text-sm">{draft.sections.turn2_checklist.map((c) => <li key={c}>{c}</li>)}</ul>
                  </section>
                  {otherFlags.map((f) => (
                    <p key={f.id} className="rounded-md border-2 border-amber-500 bg-amber-50 p-2 text-sm text-amber-950">⚠ {f.section}: {f.message}</p>
                  ))}
                </article>
              )}

              {/* Tone panel */}
              <div className="card text-sm" aria-label="Tone evaluation">
                <h2 className="font-semibold">Brand voice</h2>
                <p>
                  Clarity {draft.tone_scores.clarity} · Tone {draft.tone_scores.tone} · Helpfulness {draft.tone_scores.helpfulness} ·{" "}
                  <strong>Mean {draft.tone_scores.mean}/5</strong> (gate {draft.tone_scores.threshold}) ·{" "}
                  {draft.tone_scores.rubric.pass ? <Chip tone="good">Rubric PASS</Chip> : <Chip tone="bad">Rubric FAIL</Chip>}
                </p>
                {draft.tone_scores.rubric.failures.map((f) => <p key={f} className="text-red-800">✖ {f}</p>)}
              </div>

              {/* HITL actions */}
              {draft.status === "pending_review" && (
                <div className="card space-y-3">
                  {draft.edited && (
                    <div>
                      <label className="label" htmlFor="reason">Edit reason (required, counts toward the 95% gate)</label>
                      <input id="reason" className="input" value={reason} onChange={(e) => setReason(e.target.value)} />
                    </div>
                  )}
                  {draft.blockers.length > 0 && (
                    <ul className="text-sm text-amber-950" aria-label="Why Approve & Send is disabled">
                      {draft.blockers.map((b) => <li key={b}>⚠ {b}</li>)}
                    </ul>
                  )}
                  <div className="flex flex-wrap gap-2">
                    <button className="btn-primary" disabled={busy || !draft.approve_enabled || (draft.edited && !reason.trim())}
                      onClick={() => review("approve")}>Approve &amp; Send</button>
                    <button className="btn-secondary" disabled={busy} onClick={() => review("reject")}>Reject</button>
                    <button className="btn-danger" disabled={busy} onClick={escalate}>Escalate to ICM</button>
                    <button className="btn-secondary" disabled={busy} onClick={rerun}>Re-run draft</button>
                  </div>
                  <p className="text-xs text-slate-600">Draft latency {Math.round(draft.latency_ms)} ms · est. ${draft.cost_usd.toFixed(4)}</p>
                </div>
              )}
            </>
          )}
          {!draft && <p className="card">Select a ticket from the queue</p>}
        </section>

        {/* Evidence rail */}
        <aside aria-label="Evidence" className="space-y-2">
          <h2 className="font-semibold">Evidence</h2>
          {draft?.citations.map((c) => (
            <div key={c.n} id={`cite-${c.n}`} className={`card text-xs ${focusCite === c.n ? "border-blue-700 ring-2 ring-blue-300" : ""}`}>
              <p className="font-semibold">[{c.n}] {c.title}</p>
              <p className="text-slate-600">{c.section} · {c.scope === "tenant" ? "Tenant runbook" : c.repo}@{c.version} · {c.license}</p>
              <p className="mt-1 line-clamp-6">{c.excerpt}</p>
              {c.url && <a className="text-blue-800 underline" href={c.url} target="_blank" rel="noreferrer">Open source</a>}
            </div>
          ))}
        </aside>
      </div>
    </div>
  );
}
