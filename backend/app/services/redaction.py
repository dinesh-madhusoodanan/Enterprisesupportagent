"""Server-side secret and PII redaction (R-1, R-11).

The browser runs the same patterns first (frontend/lib/redaction.ts). This module is the safety net:
anything that slips through client filtering is masked here before persistence, and the ticket is
routed to security. The patterns are kept in sync with the TypeScript copy by tests on both sides.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

MASK = "[REDACTED:{kind}]"

# Ordered: the most specific patterns first so a connection string is reported as such, not as a password.
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "connection_string",
        re.compile(
            r"(?i)\b(?:Server|Data Source|Host|Endpoint|DefaultEndpointsProtocol)=[^\s\"']*;"
            r"[^\s\"']*(?:Password|Pwd|AccountKey|SharedAccessKey)=(?!\[REDACTED)[^;\s\"']+[^\s\"']*"
        ),
    ),
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----[\s\S]+?-----END[^-]*-----")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
    ("api_key", re.compile(r"\b(?:sk|pk|rk)-(?:ant-|proj-|live-|test-)?[A-Za-z0-9_-]{20,}\b")),
    ("api_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("api_key", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    # Entra ID (Azure AD) client secrets: 34-40 chars containing a '~' after a 3-char prefix.
    ("client_secret", re.compile(r"\b[A-Za-z0-9_.\-]{3}\d?Q~[A-Za-z0-9_.~\-]{30,40}\b")),
    (
        "client_secret",
        re.compile(r"(?i)\b(?:client[_ -]?secret|secret)\s*[:=]\s*[\"']?(?!\[REDACTED)([^\s\"',;]{8,})"),
    ),
    (
        "password",
        re.compile(r"(?i)\b(?:password|passwd|pwd|passphrase)\s*[:=]\s*[\"']?(?!\[REDACTED)([^\s\"',;]{4,})"),
    ),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{20,}")),
]

PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"(?<![\w.])(?:\+\d{1,3}[\s-]?)?\(?\d{3}\)?[\s-]\d{3}[\s-]\d{4}(?![\w.])")),
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
]

_HIGH_ENTROPY_TOKEN = re.compile(r"\b[A-Za-z0-9+/=_\-]{32,}\b")
_HEXISH = re.compile(r"^[0-9a-fA-F-]+$")


@dataclass
class RedactionResult:
    text: str
    findings: list[str] = field(default_factory=list)

    @property
    def found_secret(self) -> bool:
        return any(not f.startswith("pii:") for f in self.findings)


def shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(value)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def _is_high_entropy_secret(token: str) -> bool:
    # GUIDs, hashes and correlation ids are hex-ish and are useful diagnostics: keep them.
    if _HEXISH.match(token):
        return False
    has_upper = any(c.isupper() for c in token)
    has_lower = any(c.islower() for c in token)
    has_digit = any(c.isdigit() for c in token)
    return has_upper and has_lower and has_digit and shannon_entropy(token) >= 4.2


def redact_secrets(text: str) -> RedactionResult:
    findings: list[str] = []
    out = text
    for kind, pattern in SECRET_PATTERNS:
        def _sub(m: re.Match[str], kind: str = kind) -> str:
            findings.append(kind)
            if m.groups() and m.group(1):
                start, end = m.span(1)
                whole = m.group(0)
                rel_s, rel_e = start - m.start(), end - m.start()
                return whole[:rel_s] + MASK.format(kind=kind) + whole[rel_e:]
            return MASK.format(kind=kind)

        out = pattern.sub(_sub, out)

    def _entropy_sub(m: re.Match[str]) -> str:
        token = m.group(0)
        if "REDACTED" in token or not _is_high_entropy_secret(token):
            return token
        findings.append("high_entropy_secret")
        return MASK.format(kind="high_entropy_secret")

    out = _HIGH_ENTROPY_TOKEN.sub(_entropy_sub, out)
    return RedactionResult(out, findings)


def redact_pii(text: str) -> RedactionResult:
    findings: list[str] = []
    out = text
    for kind, pattern in PII_PATTERNS:
        def _sub(m: re.Match[str], kind: str = kind) -> str:
            findings.append(f"pii:{kind}")
            return MASK.format(kind=kind)

        out = pattern.sub(_sub, out)
    return RedactionResult(out, findings)


def redact_all(text: str) -> RedactionResult:
    """Secrets then PII. Used for telemetry export, where nothing sensitive may leave the process."""
    s = redact_secrets(text)
    p = redact_pii(s.text)
    return RedactionResult(p.text, s.findings + p.findings)


def redact_payload(payload: dict) -> tuple[dict, list[str]]:
    """Redact every string value in a (possibly nested) ticket payload. Returns (payload, findings)."""
    findings: list[str] = []

    def walk(value):  # type: ignore[no-untyped-def]
        if isinstance(value, str):
            r = redact_secrets(value)
            findings.extend(r.findings)
            return r.text
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        return value

    return walk(payload), findings
