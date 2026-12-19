"use client";

import { useApi } from "./ui";

type Gate = { banner: string; accuracy_pct: number; reviews: number; global_unlocked: boolean };

/** Persistent accuracy-gate banner on every /console page (R-7). */
export function GateBanner() {
  const { data } = useApi<Gate>("/api/console/gate", 15000);
  if (!data) return null;
  return (
    <div role="status" data-testid="gate-banner" className="mb-4 rounded-md border border-indigo-300 bg-indigo-50 p-3 text-sm font-semibold text-indigo-950">
      🔒 {data.banner}
    </div>
  );
}
