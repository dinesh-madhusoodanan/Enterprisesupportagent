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

const REGIONS = ["West Europe", "North Europe", "France Central", "UK South", "East US", "West US 2"];

export default function SupportHome() {
  const meta = useApi<Meta>("/api/support/meta");
  const cases = useApi<Case[]>("/api/support/tickets");
  const router = useRouter();
  const [form, setForm] = useState({
    title: "", product: "Exchange Online", severity: "SevB", region: "West Europe",
    description: "", business_impact: "", logs: "", service_down_for_everyone: false,
  });
  const [hidden, setHidden] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Mask secrets as the user types or pastes, so the raw value never sits in the form state.
  const setText = (key: "title" | "description" | "business_impact" | "logs", value: string) => {
    const r = redactSecrets(value);
    if (r.findings.length) setHidden((h) => h + r.findings.length);
    setForm((f) => ({ ...f, [key]: r.text }));
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    // Final pass right before the network call.
    const payload = { ...form };
    let count = hidden;
    for (const k of ["title", "description", "business_impact", "logs"] as const) {
      const r = redactSecrets(payload[k]);
      payload[k] = r.text;
      count += r.findings.length;
    }
    try {
      const res = await api<{ id: string }>("/api/support/tickets", {
        method: "POST",
        json: { ...payload, client_redaction_applied: count > 0, client_redaction_count: count },
      });
      router.push(`/support/ticket/${res.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit the case");
      setSubmitting(false); // form input is preserved
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <section aria-labelledby="new-case" className="card space-y-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 id="new-case" className="text-xl font-semibold">Open a new case</h1>
            <p className="text-sm text-slate-700">{meta.data?.tenant?.name ?? ""} · English only</p>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => {
              for (const [k, v] of [["title", S1_SAMPLE.title], ["description", S1_SAMPLE.description],
                ["business_impact", S1_SAMPLE.businessImpact], ["logs", S1_SAMPLE.logs]] as const) setText(k, v);
              setForm((f) => ({ ...f, product: S1_SAMPLE.product }));
            }}
          >
            Fill demo case
          </button>
        </div>
        {error && <ErrorBanner message={error} />}
        {hidden > 0 && (
          <div role="status" data-testid="redaction-notice" className="rounded-md border border-amber-400 bg-amber-50 p-3 text-sm text-amber-950">
            <strong>⚠ {REDACTION_NOTICE}</strong>{" "}
            <a className="font-semibold text-blue-800 underline" href={ROTATION_URL} target="_blank" rel="noreferrer">
              Rotate the exposed secret
            </a>
          </div>
        )}
        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="label" htmlFor="title">Summary</label>
            <input id="title" required minLength={3} className="input" value={form.title}
              onChange={(e) => setText("title", e.target.value)} />
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="label" htmlFor="product">Product</label>
              <select id="product" className="input" value={form.product}
                onChange={(e) => setForm({ ...form, product: e.target.value })}>
                {(meta.data?.products ?? ["Exchange Online"]).map((p) => <option key={p}>{p}</option>)}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="severity">Severity</label>
              <select id="severity" className="input" value={form.severity}
                onChange={(e) => setForm({ ...form, severity: e.target.value })}>
                <option value="SevA">A - critical business impact</option>
                <option value="SevB">B - significant impact</option>
                <option value="SevC">C - minimal impact</option>
              </select>
            </div>
            <div>
              <label className="label" htmlFor="region">Region</label>
              <select id="region" className="input" value={form.region}
                onChange={(e) => setForm({ ...form, region: e.target.value })}>
                {REGIONS.map((r) => <option key={r}>{r}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="label" htmlFor="description">What is happening?</label>
            <textarea id="description" required minLength={3} rows={4} className="input" value={form.description}
              onChange={(e) => setText("description", e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="impact">Business impact</label>
            <input id="impact" className="input" value={form.business_impact}
              onChange={(e) => setText("business_impact", e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="logs">Error messages and logs</label>
            <textarea id="logs" rows={4} className="input font-mono" value={form.logs}
              onChange={(e) => setText("logs", e.target.value)} />
            <p className="mt-1 text-xs text-slate-600">Secrets such as passwords, keys and connection strings are hidden before anything is sent.</p>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.service_down_for_everyone}
              onChange={(e) => setForm({ ...form, service_down_for_everyone: e.target.checked })} />
            Service down for everyone in my organization
          </label>
          <button className="btn-primary" disabled={submitting}>{submitting ? "Submitting..." : "Submit case"}</button>
        </form>
      </section>

      <section aria-labelledby="my-cases" className="space-y-3">
        <h2 id="my-cases" className="text-lg font-semibold">My cases</h2>
        {cases.loading && <Skeleton label="Loading your cases..." />}
        {cases.error && <ErrorBanner message={cases.error} onRetry={cases.reload} />}
        {cases.data && cases.data.length === 0 && (
          <Empty title="No open cases">Use the form to open a new case.</Empty>
        )}
        <ul className="space-y-2">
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
    </div>
  );
}
