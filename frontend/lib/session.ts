/** SSO stub: the signed-in persona lives in localStorage locally; an OIDC session replaces it in deployment. */
export type Persona = "customer" | "engineer" | "icm" | "fde" | "lead";
export type Session = { persona: Persona; tenantId?: string; tenantName?: string; userId: string };

const KEY = "esa.session";

export function getSession(): Session | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function setSession(s: Session | null): void {
  if (s) window.localStorage.setItem(KEY, JSON.stringify(s));
  else window.localStorage.removeItem(KEY);
  window.dispatchEvent(new Event("esa-session"));
}
