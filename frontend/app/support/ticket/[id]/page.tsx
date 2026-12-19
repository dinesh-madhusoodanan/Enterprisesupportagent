"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { ErrorBanner, Skeleton, useApi } from "@/components/ui";
import { api } from "@/lib/api";
import { redactSecrets } from "@/lib/redaction";

type Section = { key: string; label: string; text?: string; steps?: { text: string; citations: number[] }[] };
type View = {
  id: string; case_number: string; title: string; status: string; progress_step: number;
  progress_steps: string[]; expected_wait_minutes: number | null; security_notice: string | null;
  advisories: { title: string; text: string; next_update_at: string | null }[]; turn_count: number;
  response: null | {
    sections: Section[]; turn2_checklist: string[]; incident_statement: string | null;
    sources: { n: number; title: string; url: string | null; attribution: string }[];
    reviewed_by: string; ai_disclosure: boolean;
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

export default function CustomerTicket() {
  const { id } = useParams<{ id: string }>();
  const { data, error, loading, reload, setData } = useApi<View>(`/api/support/tickets/${id}`, 5000);
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);

  if (loading) return <Skeleton lines={4} label="Analyzing case details..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Case not found"} onRetry={reload} />;

  const act = async (action: "close" | "reply" | "talk") => {
    setBusy(true);
    try {
      setData(await api<View>(`/api/support/tickets/${id}/actions`, { method: "POST", json: { action, message: reply } }));
      setReply("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <p className="text-sm text-slate-600">Case {data.case_number}</p>
        <h1 className="text-2xl font-semibold">{data.title}</h1>
      </div>

      <ol aria-label="Case progress" className="flex flex-wrap gap-2">
        {data.progress_steps.map((s, i) => {
          const n = i + 1;
          const state = n < data.progress_step ? "done" : n === data.progress_step ? "current" : "todo";
          return (
            <li key={s} aria-current={state === "current" ? "step" : undefined}
              className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                state === "current" ? "border-blue-700 bg-blue-700 text-white"
                  : state === "done" ? "border-blue-300 bg-blue-50 text-blue-900" : "border-slate-300 text-slate-600"}`}>
              {state === "done" ? "✓ " : ""}{s}
            </li>
          );
        })}
      </ol>

      {data.status === "Under Specialist Review" && (
        <div role="status" data-testid="under-review" className="card border-blue-300">
          <p className="font-semibold">Under Specialist Review</p>
          <p className="text-sm text-slate-700">
            A Microsoft Support Specialist is reviewing a proposed fix before it is sent to you. Expected wait: about{" "}
            {data.expected_wait_minutes} minutes.
          </p>
        </div>
      )}
      {data.security_notice && (
        <div role="alert" className="rounded-md border border-amber-400 bg-amber-50 p-3 text-sm text-amber-950">⚠ {data.security_notice}</div>
      )}
      {data.advisories.map((a, i) => (
        <aside key={i} aria-label="Service Health Advisory" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-950">
          <p className="font-semibold">▲ {a.title}</p>
          <p>{a.text}</p>
        </aside>
      ))}

      {data.response && (
        <article className="card space-y-4" aria-label="Resolution">
          <div className="flex flex-wrap gap-2 text-xs text-slate-700">
            <span>✓ {data.response.reviewed_by}</span>
            {data.response.ai_disclosure && <span className="rounded bg-slate-100 px-2">Prepared with AI assistance</span>}
          </div>
          {data.response.incident_statement && (
            <p className="rounded bg-red-50 p-2 text-sm text-red-950">{data.response.incident_statement}</p>
          )}
          {data.response.sections.map((s) => (
            <section key={s.key}>
              <h2 className="font-semibold">{s.label}</h2>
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
          {data.response.turn2_checklist.length > 0 && (
            <section className="rounded-md bg-slate-50 p-3">
              <h2 className="font-semibold">If it still fails, send us</h2>
              <ul className="mt-1 list-disc pl-5 text-sm">
                {data.response.turn2_checklist.map((c) => <li key={c}>{c}</li>)}
              </ul>
            </section>
          )}
          <section>
            <h2 className="text-sm font-semibold">Sources</h2>
            <ul className="text-xs text-slate-700">
              {data.response.sources.map((s) => (
                <li key={s.n}>
                  [{s.n}] {s.url ? <a className="text-blue-800 underline" href={s.url} target="_blank" rel="noreferrer">{s.title}</a> : s.title} · {s.attribution}
                </li>
              ))}
            </ul>
          </section>
        </article>
      )}

      {data.status === "Resolution ready" && (
        <div className="card space-y-3">
          <button className="btn-primary" disabled={busy} onClick={() => act("close")}>This fixed it, close case</button>
          <div>
            <label htmlFor="reply" className="label">Still failing? Reply with the details above</label>
            <textarea id="reply" rows={3} className="input" value={reply} onChange={(e) => setReply(redactSecrets(e.target.value).text)} />
            <div className="mt-2 flex gap-2">
              <button className="btn-secondary" disabled={busy || !reply.trim()} onClick={() => act("reply")}>Still failing, reply with details</button>
              <button className="btn-secondary" disabled={busy} onClick={() => act("talk")}>Talk to an engineer</button>
            </div>
          </div>
        </div>
      )}
      {data.status === "Closed" && <p className="card font-semibold">✓ This case is closed. Thank you.</p>}
    </div>
  );
}
