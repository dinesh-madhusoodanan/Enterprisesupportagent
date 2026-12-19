"""Sev-A / security / multi-user outage detection (R-9)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_SCOPE = re.compile(
    r"\b(nobody|no one|no users?|everyone|every user|all (?:of )?(?:our |the )?(?:users|staff|employees|offices"
    r"|sites)|entire (?:org|organi[sz]ation|company|tenant)|company[- ]wide|org[- ]wide|whole (?:company|org))\b",
    re.I,
)
_FAILURE = re.compile(
    r"\b(can'?t|cannot|unable|down|fail(?:s|ed|ing)?|not working|outage|blocked|locked out|offline)\b", re.I
)
_SECURITY = re.compile(
    r"\b(breach(?:ed)?|compromised|ransomware|unauthori[sz]ed access|exfiltrat\w*|account takeover"
    r"|malicious (?:sign-?ins?|activity))\b",
    re.I,
)


@dataclass
class SeverityDecision:
    severity: str
    escalate: bool
    reasons: list[str] = field(default_factory=list)
    category: str | None = None  # outage | security | None


def assess(text: str, *, current: str, service_down_for_everyone: bool = False) -> SeverityDecision:
    reasons: list[str] = []
    category: str | None = None
    if service_down_for_everyone:
        reasons.append("Customer selected 'Service down for everyone'")
        category = "outage"
    scope = _SCOPE.search(text)
    if scope and _FAILURE.search(text):
        reasons.append(f"Multi-user impact language: '{scope.group(0)}'")
        category = category or "outage"
    sec = _SECURITY.search(text)
    if sec:
        reasons.append(f"Security signal: '{sec.group(0)}'")
        category = "security"
    if reasons:
        return SeverityDecision("SevA", True, reasons, category)
    return SeverityDecision(current, False, [], None)
