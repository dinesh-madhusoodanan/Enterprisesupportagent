"use client";

import { useApi } from "./ui";

type Gate = { banner: string; accuracy_pct: number; reviews: number; lock_pct: number; global_unlocked: boolean };

/** Pinned HITL gate banner on every /console page (R-7, "Humans hold the gate"). */
export function GateBanner() {
  const { data } = useApi<Gate>("/api/console/gate", 15000);
  if (!data) return null;
  const pct = Math.min(100, (data.accuracy_pct / data.lock_pct) * 100);
  return (
    <div role="status" data-testid="gate-banner"
      className="mb-4 flex flex-wrap items-center gap-4 rounded-md bg-[#1b3358] px-4 py-3 text-sm font-semibold text-white">
      <span className="flex-1">
        {data.global_unlocked ? "HITL GATE: lock reached" : "HITL GATE ACTIVE"}: {data.banner}
      </span>
      <span className="flex items-center gap-2" aria-hidden>
        <span className="h-3 w-40 overflow-hidden rounded-full bg-white/30">
          <span className="block h-full rounded-full bg-sky-400" style={{ width: `${pct}%` }} />
        </span>
      </span>
    </div>
  );
}
