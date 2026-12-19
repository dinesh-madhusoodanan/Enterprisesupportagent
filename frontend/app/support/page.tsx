"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Empty, ErrorBanner, Skeleton, useApi } from "@/components/ui";
import { api } from "@/lib/api";
import { REDACTION_NOTICE, ROTATION_URL, redactSecrets } from "@/lib/redaction";
import { S1_SAMPLE } from "@/lib/samples";

type Case = { id: string; case_number: string; title: string; status: string; created_at: string };
type Meta = { products: string[]; tenant: { id: string; name: string } | null };
type Health = { advisories: { id: string; products: string[]; region: string; text: string; affects_you: boolean }[]; healthy: string[] };

const REGIONS = ["West Europe", "North Europe", "France Central", "UK South", "East US", "West US 2"];
const IMPACT = [
  { id: "single", label: "Single user affected", severity: "SevC", everyone: false },
  { id: "team", label: "Team / Dept impacted", severity: "SevB", everyone: false },
  { id: "everyone", label: "Service down for everyone", hint: "Routes directly to Sev-A", severity: "SevA", everyone: true },
] as const;
const KIND_LABEL: Record<string, string> = {
  connection_string: "Connection String Secret", password: "Password", client_secret: "Client Secret",
  api_key: "API Key", jwt: "Access Token", bearer_token: "Bearer Token", private_key: "Private Key",
  high_entropy_secret: "Secret",
};

function MaskedPreview({ text }: { text: string }) {
  if (!text.includes("[REDACTED:")) return null;
  return (
    <div aria-label="What will be sent" className="mt-2 rounded-md border-2 border-amber-500 bg-white p-3 font-mono text-xs leading-6">
      {text.split(/(\[REDACTED:[a-z_]+\])/g).map((part, i) => {
        const m = part.match(/^\[REDACTED:([a-z_]+)\]$/);
        return m ? (
          <span key={i} className="mx-1 rounded-full border border-amber-500 bg-amber-50 px-3 py-0.5 font-sans font-semibold text-amber-900">
            HIDDEN: {KIND_LABEL[m[1]] ?? "Secret"}
          </span>
        ) : (
          <span key={i} className="whitespace-pre-wrap">{part}</span>
        );
      })}
    </div>
  );
}

export default function SupportHome() {
  const meta = useApi<Meta>("/api/support/meta");
  const cases = useApi<Case[]>("/api/support/tickets");
  const health = useApi<Health>("/api/support/service-health", 30000);
  const router = useRouter();
  const [form, setForm] = useState({
    title: "", product: "Exchange Online", region: "West Europe", impact: "team" as string,
    description: "", business_impact: "", logs: "",
  });
  const [hidden, setHidden] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Mask secrets as the user types or pastes, so the raw value never sits in form state.
  const setText = (key: "title" | "description" | "business_impact" | "logs", value: string) => {
    const r = redactSecrets(value);
    if (r.findings.length) setHidden((h) => h + r.findings.length);
    setForm((f) => ({ ...f, [key]: r.text }));
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    const impact = IMPACT.find((i) => i.id === form.impact) ?? IMPACT[1];
    const payload = { title: form.title, product: form.product, region: form.region, description: form.description,
      business_impact: form.business_impact, logs: form.logs };
    let count = hidden;
    for (const k of ["title", "description", "business_impact", "logs"] as const) {
      const r = redactSecrets(payload[k]); // final pass right before the network call
      payload[k] = r.text;
      count += r.findings.length;
    }
    try {
      const res = await api<{ id: string }>("/api/support/tickets", {
        method: "POST",
        json: { ...payload, severity: impact.severity, service_down_for_everyone: impact.everyone,
          client_redaction_applied: count > 0, client_redaction_count: count },
      });
      router.push(`/support/ticket/${res.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit the case");
      setSubmitting(false); // all form input is preserved
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <section aria-labelledby="new-case" className="card space-y-4 p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 id="new-case" className="text-2xl font-semibold">Open a New Support Case</h1>
            <p className="text-sm text-slate-700">Share details and logs below. Sensitive secrets are automatically hidden in your browser before submission.</p>
          </div>
          <button type="button" className="btn-secondary shrink-0"
            onClick={() => {
              for (const [k, v] of [["title", S1_SAMPLE.title], ["description", S1_SAMPLE.description],
                ["business_impact", S1_SAMPLE.businessImpact], ["logs", S1_SAMPLE.logs]] as const) setText(k, v);
              setForm((f) => ({ ...f, product: S1_SAMPLE.product }));
            }}>
            Fill demo case
          </button>
        </div>
        {error && <ErrorBanner message={error} />}
        <form onSubmit={submit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="product">Product / Service *</label>
              <select id="product" className="input" value={form.product} onChange={(e) => setForm({ ...form, product: e.target.value })}>
                {(meta.data?.products ?? ["Exchange Online"]).map((p) => <option key={p}>{p}</option>)}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="title">Summary / Symptom *</label>
              <input id="title" required minLength={3} className="input" value={form.title} onChange={(e) => setText("title", e.target.value)} />
            </div>
          </div>
          <fieldset>
            <legend className="label">Business Impact *</legend>
            <div role="radiogroup" className="grid gap-2 sm:grid-cols-3">
              {IMPACT.map((i) => {
                const on = form.impact === i.id;
                const danger = i.id === "everyone";
                return (
                  <label key={i.id} className={`flex cursor-pointer flex-col items-center justify-center rounded-md border-2 px-3 py-2 text-center text-sm ${
                    on ? (danger ? "border-red-700 bg-red-50 font-semibold text-red-900" : "border-blue-700 bg-blue-50 font-semibold text-blue-900")
                      : danger ? "border-red-300 text-red-800" : "border-slate-300"}`}>
                    <input type="radio" name="impact" value={i.id} checked={on} className="sr-only"
                      onChange={() => setForm({ ...form, impact: i.id })} />
                    <span>{on ? "● " : ""}{i.label}</span>
                    {"hint" in i && <span className="text-xs">({i.hint})</span>}
                  </label>
                );
              })}
            </div>
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
            <div>
              <label className="label" htmlFor="impact">Describe the business impact</label>
              <input id="impact" className="input" value={form.business_impact} onChange={(e) => setText("business_impact", e.target.value)} />
            </div>
            <div>
              <label className="label" htmlFor="region">Region</label>
              <select id="region" className="input" value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value })}>
                {REGIONS.map((r) => <option key={r}>{r}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="label" htmlFor="description">What is happening?</label>
            <textarea id="description" required minLength={3} rows={3} className="input" value={form.description} onChange={(e) => setText("description", e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="logs">Logs, Error Text, or Configuration</label>
            <textarea id="logs" rows={4} className={`input font-mono ${form.logs.includes("[REDACTED:") ? "border-2 border-amber-500" : ""}`}
              value={form.logs} onChange={(e) => setText("logs", e.target.value)} />
            <MaskedPreview text={form.logs} />
          </div>
          {hidden > 0 && (
            <div role="status" data-testid="redaction-notice" className="rounded-md border-2 border-amber-500 bg-amber-50 p-3 text-sm text-amber-950">
              <p className="text-xs font-bold uppercase tracking-wide text-amber-800">Secret redacted in browser (never transmitted)</p>
              <p className="mt-1">{REDACTION_NOTICE}</p>
              <a className="font-semibold text-blue-800 underline" href={ROTATION_URL} target="_blank" rel="noreferrer">
                Rotate the exposed secret in Entra ID / Key Vault →
              </a>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-4">
            <button className="btn-primary px-8 py-3" disabled={submitting}>{submitting ? "Submitting..." : "Submit Case Securely"}</button>
            <span className="text-sm text-slate-600">All replies are verified by a Microsoft Support Specialist before delivery.</span>
          </div>
        </form>
      </section>

      <aside className="space-y-4">
        <section aria-labelledby="health" className="card space-y-2">
          <h2 id="health" className="text-lg font-semibold">Active Service Health</h2>
          {health.error && <ErrorBanner message={health.error} onRetry={health.reload} />}
          {health.data?.advisories.map((a) => (
            <div key={a.id} className={`rounded-md border-2 p-3 text-sm ${a.affects_you ? "border-red-400 bg-red-50 text-red-950" : "border-blue-200 bg-blue-50 text-blue-950"}`}>
              <p className="font-semibold">{a.products.join(", ")} ({a.region})</p>
              <p>Active advisory {a.id}. {a.affects_you ? "May affect your organization." : "Does not affect your region."}</p>
            </div>
          ))}
          {health.data && (
            <div className="rounded-md border-2 border-green-400 bg-green-50 p-3 text-sm text-green-950">
              <p className="font-semibold">✓ Healthy</p>
              <p>{health.data.healthy.join(", ")}</p>
            </div>
          )}
        </section>
        <section aria-labelledby="my-cases" className="space-y-2">
          <h2 id="my-cases" className="text-lg font-semibold">Open cases {cases.data ? `(${cases.data.filter((c) => c.status !== "Resolved").length})` : ""}</h2>
          {cases.loading && <Skeleton label="Loading your cases..." />}
          {cases.error && <ErrorBanner message={cases.error} onRetry={cases.reload} />}
          {cases.data && cases.data.length === 0 && (
            <Empty title="No open cases"><a href="#new-case" className="btn-primary">Open a new case</a></Empty>
          )}
          <ul className="max-h-80 space-y-2 overflow-auto">
            {cases.data?.map((c) => (
              <li key={c.id}>
                <Link href={`/support/ticket/${c.id}`} className="card block hover:border-blue-600">
                  <span className="text-xs text-slate-600">{c.case_number}</span>
                  <span className="block font-medium">{c.title}</span>
                  <span className="text-sm text-slate-700">{c.status}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <section className="card space-y-2 bg-slate-100 text-sm">
          <h2 className="text-lg font-semibold">How Support Protects You</h2>
          <p><strong>1. Zero Secret Storage.</strong> Passwords, keys and connection strings are masked locally before submit.</p>
          <p><strong>2. Specialist Verified.</strong> Every response is checked against official docs by an engineer.</p>
          <p><strong>3. Built for 1–2 Turns.</strong> If step 1 doesn&apos;t fix it, we list the exact diagnostics to close fast.</p>
        </section>
      </aside>
    </div>
  );
}
