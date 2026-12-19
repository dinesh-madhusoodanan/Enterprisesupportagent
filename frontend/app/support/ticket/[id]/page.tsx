"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { ErrorBanner, Skeleton, useApi } from "@/components/ui";
import { api } from "@/lib/api";
import { redactSecrets } from "@/lib/redaction";

type Section = { key: string; label: string; text?: string; steps?: { text: string; citations: number[] }[] };
type Source = { n: number; title: string; url: string | null; attribution: string; version?: string | null };
type View = {
  id: string; case_number: string; title: string; status: string; progress_step: number; region: string;
  progress_steps: string[]; expected_wait_minutes: number | null; security_notice: string | null;
  advisories: { title: string; text: string; next_update_at: string | null }[]; turn_count: number;
  response: null | {
    sections: Section[]; turn2_checklist: string[]; incident_statement: string | null;
    sources: Source[]; reviewed_by: string; ai_disclosure: boolean; delivered_at?: string;
  };
};

function Code({ text }: { text: string }) {
  const parts = text.split(/(`[^`]+`)/g);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("`") ? <code key={i} className="rounded bg-slate-100 px-1 font-mono text-[0.85em]">{p.slice(1, -1)}</code> : <span key={i}>{p}</span>,
      )}
    </>
  );
}

function Stepper({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol aria-label="Case progress" className="flex items-start">
      {steps.map((s, i) => {
        const n = i + 1;
        const state = n < current ? "done" : n === current ? "current" : "todo";
        return (
          <li key={s} aria-current={state === "current" ? "step" : undefined} className="relative flex flex-1 flex-col items-center text-center">
            {i > 0 && (
              <span aria-hidden className={`absolute left-0 right-1/2 top-4 h-0.5 ${n <= current ? "bg-[#1b3358]" : "bg-slate-300"}`} />
            )}
            {i < steps.length - 1 && (
              <span aria-hidden className={`absolute left-1/2 right-0 top-4 h-0.5 ${n < current ? "bg-[#1b3358]" : "bg-slate-300"}`} />
            )}
            <span className={`relative z-10 flex h-8 w-8 items-center justify-center rounded-full border-2 text-sm font-bold ${
              state === "done" ? "border-[#1b3358] bg-[#1b3358] text-white"
                : state === "current" ? "border-[#1b3358] bg-white text-[#1b3358] ring-4 ring-blue-100"
                  : "border-slate-300 bg-white text-slate-500"}`}>
              {state === "done" ? "✓" : n}
            </span>
            <span className={`mt-1 text-xs ${state === "todo" ? "text-slate-500" : "font-semibold text-slate-900"}`}>{s}</span>
          </li>
        );
      })}
    </ol>
  );
}

export default function CustomerTicket() {
  const { id } = useParams<{ id: string }>();
  const { data, error, loading, reload, setData } = useApi<View>(`/api/support/tickets/${id}`, 5000);
  const [reply, setReply] = useState("");
  const [showReply, setShowReply] = useState(false);
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);

  if (loading) return <Skeleton lines={4} label="Analyzing case details..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Case not found"} onRetry={reload} />;

  const act = async (action: "close" | "reply" | "talk") => {
    setBusy(true);
    try {
      setData(await api<View>(`/api/support/tickets/${id}/actions`, { method: "POST", json: { action, message: reply } }));
      setReply("");
      setShowReply(false);
    } finally {
      setBusy(false);
    }
  };

  const r = data.response;
  const yourTurn = data.status === "Your Turn";

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {data.advisories.length > 0 ? (
        data.advisories.map((a, i) => (
          <aside key={i} aria-label="Service Health Advisory" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-950">
            <p className="font-semibold"><span aria-hidden>▲ </span>{a.title}</p>
            <p>{a.text}</p>
            {a.next_update_at && <p className="text-xs">Next update: {new Date(a.next_update_at).toLocaleTimeString()}</p>}
          </aside>
        ))
      ) : (
        <aside aria-label="Service Health Advisory" className="rounded-md border border-green-300 bg-green-50 p-3 text-sm text-green-950">
          <span aria-hidden>✓ </span><strong>Service Health:</strong> No active Microsoft 365 outages affect this case ({data.region}).
        </aside>
      )}

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-600">Case {data.case_number}</p>
          <h1 className="text-2xl font-semibold">{data.title}</h1>
        </div>
        {r?.ai_disclosure && (
          <span className="rounded-full border border-blue-300 bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-900">
            Prepared with AI &amp; Specialist Reviewed
          </span>
        )}
      </div>

      <div className="card"><Stepper steps={data.progress_steps} current={data.progress_step} /></div>

      {data.security_notice && (
        <div role="alert" className="rounded-md border border-amber-400 bg-amber-50 p-3 text-sm text-amber-950"><span aria-hidden>⚠ </span>{data.security_notice}</div>
      )}

      {data.status === "Under Specialist Review" && (
        <div role="status" data-testid="under-review" className="card border-blue-300">
          <p className="font-semibold">Under Specialist Review</p>
          <p className="text-sm text-slate-700">
            A Microsoft Support Specialist is reviewing a proposed fix before it is sent to you. Expected wait: about{" "}
            {data.expected_wait_minutes} minutes.
          </p>
        </div>
      )}

      {r && (
        <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
          <article className="card space-y-4" aria-label="Resolution">
            <div className="border-b border-slate-200 pb-3">
              <h2 className="text-lg font-semibold">Approved Resolution</h2>
              <p className="text-xs text-slate-600"><span aria-hidden>✓ </span>{r.reviewed_by} (Turn {Math.max(1, data.turn_count)})</p>
            </div>
            {r.incident_statement && <p className="rounded bg-red-50 p-2 text-sm text-red-950">{r.incident_statement}</p>}
            {r.sections.map((s, idx) => (
              <section key={s.key}>
                <h3 className="font-semibold">{idx + 1}. {s.label}</h3>
                {s.text && <p className="mt-1 text-sm"><Code text={s.text} /></p>}
                {s.steps && (
                  <ol className="mt-1 list-decimal space-y-1 pl-5 text-sm">
                    {s.steps.map((st, i) => (
                      <li key={i}><Code text={st.text} /> {st.citations.map((c) => <sup key={c} className="text-blue-800">[{c}]</sup>)}</li>
                    ))}
                  </ol>
                )}
              </section>
            ))}
            {r.turn2_checklist.length > 0 && (
              <fieldset className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <legend className="px-1 text-sm font-semibold">If it still fails, gather these before replying</legend>
                <ul className="mt-1 space-y-1 text-sm">
                  {r.turn2_checklist.map((c) => (
                    <li key={c}>
                      <label className="flex items-start gap-2">
                        <input type="checkbox" className="mt-1" checked={!!checked[c]}
                          onChange={(e) => setChecked((m) => ({ ...m, [c]: e.target.checked }))} />
                        <span>{c}</span>
                      </label>
                    </li>
                  ))}
                </ul>
              </fieldset>
            )}
          </article>

          <aside className="space-y-4">
            <section className="card" aria-label="HITL Review State">
              <h2 className="text-sm font-semibold">HITL Review State</h2>
              <p className="mt-2 text-sm"><span aria-hidden className="text-green-700">● </span>Reviewed &amp; approved by a Microsoft Support Specialist</p>
              <p className="mt-1 text-xs text-slate-600">Every AI-prepared answer is checked by a person before you see it.</p>
              {r.delivered_at && <p className="mt-1 text-xs text-slate-600">Sent {new Date(r.delivered_at).toLocaleString()}</p>}
            </section>
            <section className="card" aria-label="Verified Documentation Links">
              <h2 className="text-sm font-semibold">Verified Documentation Links</h2>
              <ul className="mt-2 space-y-2 text-xs text-slate-700">
                {r.sources.map((s) => (
                  <li key={s.n} className="rounded border border-slate-200 p-2">
                    <span className="font-bold">[{s.n}]</span>{" "}
                    {s.url ? <a className="text-blue-800 underline" href={s.url} target="_blank" rel="noreferrer">{s.title}</a> : s.title}
                    <div className="text-slate-600">{s.attribution}{s.version ? ` • rev ${s.version}` : ""}</div>
                  </li>
                ))}
              </ul>
            </section>
          </aside>
        </div>
      )}

      {yourTurn && (
        <div className="sticky bottom-0 card space-y-3 border-[#1b3358]">
          <div className="flex flex-wrap items-center gap-3">
            <p className="mr-auto font-semibold">Did these steps resolve your issue?</p>
            <button className="btn-success" disabled={busy} onClick={() => act("close")}>This fixed it, close case</button>
            <button className="btn-secondary" disabled={busy} onClick={() => setShowReply((v) => !v)} aria-expanded={showReply}>
              Still failing, reply with details
            </button>
            <button className="btn-secondary" disabled={busy} onClick={() => act("talk")}>Talk to an engineer</button>
          </div>
          {showReply && (
            <div>
              <label htmlFor="reply" className="label">Tell us what you saw (secrets are hidden automatically)</label>
              <textarea id="reply" rows={3} className="input" value={reply} onChange={(e) => setReply(redactSecrets(e.target.value).text)} />
              <button className="btn-primary mt-2" disabled={busy || !reply.trim()} onClick={() => act("reply")}>Send reply</button>
            </div>
          )}
        </div>
      )}
      {data.status === "Resolved" && <p className="card font-semibold"><span aria-hidden>✓ </span>This case is resolved. Thank you.</p>}
    </div>
  );
}
