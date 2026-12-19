"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getSession, setSession, type Session } from "@/lib/session";

const LINKS: Record<string, { href: string; label: string }[]> = {
  customer: [{ href: "/support", label: "Open cases" }],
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

const SURFACE: Record<string, string> = {
  customer: "Microsoft Enterprise Support",
  engineer: "Support Engineer Console",
  icm: "Engineering ICM",
  fde: "FDE Tenant Workspace",
  lead: "Support Quality",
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
    <header className="bg-[#1b3358] text-white">
      <nav aria-label="Main" className="mx-auto flex max-w-7xl flex-wrap items-center gap-5 px-4 py-3">
        <Link href="/" className="text-lg font-semibold">
          {s ? SURFACE[s.persona] : "Enterprise Support"}
        </Link>
        {s &&
          (LINKS[s.persona] ?? []).map((l) => (
            <Link key={l.href} href={l.href} className="text-sm text-blue-100 hover:text-white">
              {l.label}
            </Link>
          ))}
        <div className="ml-auto flex items-center gap-3 text-sm">
          {s?.tenantName && <span className="rounded-full bg-[#2c4a78] px-3 py-1">{s.tenantName}</span>}
          {s ? (
            <button
              className="rounded-full bg-white px-3 py-1 font-semibold text-[#1b3358]"
              onClick={() => {
                setSession(null);
                router.push("/");
              }}
            >
              Sign out
            </button>
          ) : (
            <Link href="/" className="rounded-full bg-white px-3 py-1 font-semibold text-[#1b3358]">
              Sign in
            </Link>
          )}
        </div>
      </nav>
    </header>
  );
}
