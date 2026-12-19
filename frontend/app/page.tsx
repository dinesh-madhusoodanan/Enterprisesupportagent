"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorBanner, Skeleton, useApi } from "@/components/ui";
import { setSession, type Persona } from "@/lib/session";

type Personas = {
  personas: { id: Persona; label: string; home: string }[];
  tenants: { id: string; name: string }[];
};

export default function SignIn() {
  const { data, error, loading, reload } = useApi<Personas>("/api/personas");
  const [tenant, setTenant] = useState("");
  const router = useRouter();

  if (loading) return <Skeleton label="Loading sign-in options..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Unavailable"} onRetry={reload} />;

  const fabrikam = data.tenants.find((t) => t.name === "Fabrikam")?.id ?? data.tenants[0]?.id ?? "";
  const chosenTenant = tenant || fabrikam;

  const signIn = (persona: Persona, home: string) => {
    const t = data.tenants.find((x) => x.id === chosenTenant);
    setSession({
      persona,
      userId: persona === "customer" ? "customer-admin" : `${persona}-demo`,
      tenantId: persona === "customer" ? t?.id : undefined,
      tenantName: persona === "customer" ? t?.name : undefined,
    });
    router.push(home);
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Sign in</h1>
        <p className="mt-1 text-sm text-slate-700">
          Local single sign-on stub. In deployment this page is replaced by your enterprise identity provider (OIDC).
        </p>
      </div>
      <div className="card">
        <label htmlFor="tenant" className="label">
          Customer organization (for the customer persona)
        </label>
        <select id="tenant" className="input" value={chosenTenant} onChange={(e) => setTenant(e.target.value)}>
          {data.tenants.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>
      </div>
      <ul className="grid gap-3 sm:grid-cols-2">
        {data.personas.map((p) => (
          <li key={p.id}>
            <button className="card w-full text-left hover:border-blue-600" onClick={() => signIn(p.id, p.home)}>
              <span className="font-semibold">{p.label}</span>
              <span className="mt-1 block text-xs text-slate-600">Opens {p.home}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
