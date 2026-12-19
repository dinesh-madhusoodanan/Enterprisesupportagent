"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getSession, setSession, type Session } from "@/lib/session";

const LINKS: Record<string, { href: string; label: string }[]> = {
  customer: [{ href: "/support", label: "My cases" }],
  engineer: [
    { href: "/console/queue", label: "Review queue" },
    { href: "/incident", label: "Incidents" },
    { href: "/console/analytics", label: "Analytics" },
  ],
  icm: [{ href: "/incident", label: "Incidents" }],
  fde: [{ href: "/fde", label: "Tenants" }],
  lead: [
    { href: "/console/analytics", label: "Analytics" },
    { href: "/console/queue", label: "Review queue" },
    { href: "/incident", label: "Incidents" },
  ],
};

const NAMES: Record<string, string> = {
  customer: "Customer",
  engineer: "Support Engineer",
  icm: "ICM Owner",
  fde: "FDE",
  lead: "Team Lead",
};

export function Nav() {
  const [s, setS] = useState<Session | null>(null);
  const router = useRouter();
  useEffect(() => {
    const sync = () => setS(getSession());
    sync();
    window.addEventListener("esa-session", sync);
    return () => window.removeEventListener("esa-session", sync);
  }, []);
  return (
    <header className="border-b border-slate-200 bg-white">
      <nav aria-label="Main" className="mx-auto flex max-w-7xl items-center gap-6 px-4 py-3">
        <Link href="/" className="font-semibold text-slate-900">
          Enterprise Support
        </Link>
        {s &&
          (LINKS[s.persona] ?? []).map((l) => (
            <Link key={l.href} href={l.href} className="text-sm text-slate-700 hover:text-blue-800">
              {l.label}
            </Link>
          ))}
        <div className="ml-auto flex items-center gap-3 text-sm">
          {s ? (
            <>
              <span className="text-slate-700">
                {NAMES[s.persona]}
                {s.tenantName ? ` · ${s.tenantName}` : ""}
              </span>
              <button
                className="btn-secondary"
                onClick={() => {
                  setSession(null);
                  router.push("/");
                }}
              >
                Sign out
              </button>
            </>
          ) : (
            <Link href="/" className="btn-secondary">
              Sign in
            </Link>
          )}
        </div>
      </nav>
    </header>
  );
}
