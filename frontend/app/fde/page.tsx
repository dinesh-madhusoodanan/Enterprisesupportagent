"use client";

import Link from "next/link";
import { Empty, ErrorBanner, Skeleton, useApi } from "@/components/ui";

export default function FdeHome() {
  const { data, error, loading, reload } = useApi<{ id: string; name: string }[]>("/api/fde/tenants");
  if (loading) return <Skeleton label="Loading tenants..." />;
  if (error || !data) return <ErrorBanner message={error ?? "Unavailable"} onRetry={reload} />;
  if (!data.length) return <Empty title="Connect a ticket feed and grounding source to begin" />;
  return (
    <div className="space-y-3">
      <h1 className="text-xl font-semibold">Tenant deployments</h1>
      <ul className="grid gap-2 sm:grid-cols-3">
        {data.map((t) => (
          <li key={t.id}><Link className="card block hover:border-blue-600" href={`/fde/tenant/${t.id}`}>{t.name}</Link></li>
        ))}
      </ul>
    </div>
  );
}
