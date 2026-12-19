/**
 * Client-side secret redaction (R-1). Runs in the browser on every keystroke and again right before
 * submit, so raw secrets never leave the device. Mirrors backend/app/services/redaction.py; the API
 * repeats the check server-side as a safety net.
 */

export type RedactionFinding = { kind: string };
export type RedactionResult = { text: string; findings: RedactionFinding[] };

const mask = (kind: string) => `[REDACTED:${kind}]`;

type Rule = { kind: string; re: RegExp; group?: boolean };

const RULES: Rule[] = [
  {
    kind: "connection_string",
    re: /\b(?:Server|Data Source|Host|Endpoint|DefaultEndpointsProtocol)=[^\s"']*;[^\s"']*(?:Password|Pwd|AccountKey|SharedAccessKey)=(?!\[REDACTED)[^;\s"']+[^\s"']*/gi,
  },
  { kind: "private_key", re: /-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----[\s\S]+?-----END[^-]*-----/g },
  { kind: "jwt", re: /\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b/g },
  { kind: "api_key", re: /\b(?:sk|pk|rk)-(?:ant-|proj-|live-|test-)?[A-Za-z0-9_-]{20,}\b/g },
  { kind: "api_key", re: /\bAKIA[0-9A-Z]{16}\b/g },
  { kind: "api_key", re: /\bgh[pousr]_[A-Za-z0-9]{30,}\b/g },
  { kind: "client_secret", re: /\b[A-Za-z0-9_.-]{3}\d?Q~[A-Za-z0-9_.~-]{30,40}\b/g },
  {
    kind: "client_secret",
    re: /\b((?:client[_ -]?secret|secret)\s*[:=]\s*["']?)(?!\[REDACTED)([^\s"',;]{8,})/gi,
    group: true,
  },
  {
    kind: "password",
    re: /\b((?:password|passwd|pwd|passphrase)\s*[:=]\s*["']?)(?!\[REDACTED)([^\s"',;]{4,})/gi,
    group: true,
  },
  { kind: "bearer_token", re: /\bBearer\s+[A-Za-z0-9._~+/=-]{20,}/gi },
];

const HIGH_ENTROPY = /\b[A-Za-z0-9+/=_-]{32,}\b/g;
const HEXISH = /^[0-9a-fA-F-]+$/;

export function shannonEntropy(value: string): number {
  if (!value) return 0;
  const counts = new Map<string, number>();
  for (const ch of value) counts.set(ch, (counts.get(ch) ?? 0) + 1);
  let h = 0;
  for (const c of counts.values()) {
    const p = c / value.length;
    h -= p * Math.log2(p);
  }
  return h;
}

function isHighEntropySecret(token: string): boolean {
  if (HEXISH.test(token)) return false;
  return /[A-Z]/.test(token) && /[a-z]/.test(token) && /\d/.test(token) && shannonEntropy(token) >= 4.2;
}

export function redactSecrets(input: string): RedactionResult {
  const findings: RedactionFinding[] = [];
  let text = input;
  for (const rule of RULES) {
    text = text.replace(rule.re, (...args: string[]) => {
      findings.push({ kind: rule.kind });
      return rule.group ? `${args[1]}${mask(rule.kind)}` : mask(rule.kind);
    });
  }
  text = text.replace(HIGH_ENTROPY, (token) => {
    if (token.includes("REDACTED") || !isHighEntropySecret(token)) return token;
    findings.push({ kind: "high_entropy_secret" });
    return mask("high_entropy_secret");
  });
  return { text, findings };
}

export const REDACTION_NOTICE = "We hid a secret before it left your browser. Support never needs secrets.";
export const ROTATION_URL =
  "https://learn.microsoft.com/entra/identity-platform/howto-create-service-principal-portal";
