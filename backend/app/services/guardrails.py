"""Server-side zero-hallucination + brand/legal/tenant guardrails (R-5).

Checks, all deterministic and always on:
  * every step and the assessment carry at least one valid citation
  * every command (cmdlet) and every -Parameter used appears in a retrieved passage for that cmdlet
  * every link appears in a retrieved passage
  * immutable global redlines: customer blame, roadmap speculation, SLA/billing/legal commitments
  * tenant forbidden patterns (layered on top; they can add rules, never remove global ones)

With a live model configured, an LLM judge additionally checks each step's faithfulness to its cited
passages; its verdict can only add flags, never clear a deterministic one.

A blocked step gets a grounded alternative where the passages contain one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.llm_gateway import CostLedger, LLMGatewayError, gateway
from app.services.rag import Retrieved

_CODE = re.compile(r"`([^`]+)`")
_CMDLET = re.compile(r"\b([A-Z][a-z]+-[A-Z][A-Za-z]+)\b")
_PARAM = re.compile(r"(?<![\w-])-([A-Z][A-Za-z]+)\b")
_URL = re.compile(r"https?://[^\s)\]]+")
_NUMBERED = re.compile(r"^\s*\d+\.\s+(.*)$")


@dataclass(frozen=True)
class Redline:
    id: str
    kind: str
    pattern: re.Pattern[str]
    message: str


# Immutable global redlines. Tenant policies cannot disable or override these.
GLOBAL_REDLINES: tuple[Redline, ...] = (
    Redline("blame-1", "customer_blame",
            re.compile(r"\b(your (?:fault|mistake|error)|you (?:misconfigured|broke|caused)|user error"
                       r"|because (?:you|your admins?) (?:failed|did not|didn'?t))\b", re.I),
            "Blames the customer"),
    Redline("roadmap-1", "roadmap_speculation",
            re.compile(r"\b(roadmap|upcoming (?:feature|release)|(?:will|should) be fixed in (?:the )?"
                       r"(?:next|upcoming)|future (?:update|release) will|eta for (?:a|the) fix)\b", re.I),
            "Speculates about the product roadmap"),
    Redline("legal-1", "sla_legal_commitment",
            re.compile(r"\b(we guarantee|guaranteed|service credits?|sla credits?|refund|compensat\w+"
                       r"|legally|liabilit\w+|we promise|financially backed)\b", re.I),
            "Makes an SLA, billing or legal commitment"),
)


def _commands(text: str) -> list[str]:
    return [c for c in _CODE.findall(text) if _CMDLET.search(c) or c.strip().startswith(("dsregcmd", "mdm"))]


def _grounded_command_index(passages: list[Retrieved]) -> dict[str, set[str]]:
    """cmdlet (lowercase) -> set of parameters (lowercase) seen with it in any retrieved passage."""
    index: dict[str, set[str]] = {}
    for p in passages:
        for code in _CODE.findall(p.content):
            for cmd in _CMDLET.findall(code):
                params = index.setdefault(cmd.lower(), set())
                params.update(x.lower() for x in _PARAM.findall(code))
    return index


def check_command(command: str, index: dict[str, set[str]]) -> str | None:
    """Returns a reason if the command is not supported by retrieved passages, else None."""
    for segment in re.split(r"\|", command):
        for cmd in _CMDLET.findall(segment):
            if cmd.lower() not in index:
                return f"Command {cmd} does not appear in any cited source"
            for param in _PARAM.findall(segment):
                if param.lower() not in index[cmd.lower()]:
                    return f"Parameter -{param} is not supported for {cmd} by any cited source"
    return None


def _grounded_alternative(
    step_text: str, passages: list[Retrieved], used_texts: set[str]
) -> tuple[str, int] | None:
    index = _grounded_command_index(passages)
    wanted = {c.lower() for c in _CMDLET.findall(step_text)}
    candidates: list[tuple[int, str, int]] = []
    for n, p in enumerate(passages, start=1):
        units: list[tuple[str, bool]] = []
        for line in p.content.splitlines():
            m = _NUMBERED.match(line)
            if m:
                units.append((m.group(1).strip(), True))
            else:
                units.extend((s.strip(), False) for s in re.split(r"(?<=\.)\s+(?=[A-Z])", line) if s.strip())
        for text, numbered in units:
            if not text or text in used_texts or not _CODE.search(text):
                continue
            if any(check_command(c, index) for c in _commands(text)):
                continue
            overlap = len(wanted & {c.lower() for c in _CMDLET.findall(text)})
            noun_overlap = len(
                {w.split("-")[1] for w in wanted} & {c.lower().split("-")[1] for c in _CMDLET.findall(text)}
            )
            candidates.append((overlap * 2 + noun_overlap + (1 if numbered else 0), text, n))
    if not candidates:
        return None
    candidates.sort(key=lambda c: c[0], reverse=True)
    _, text, n = candidates[0]
    return text, n


def check_redlines(text: str, tenant_patterns: list[tuple[str, str]] | None = None) -> list[dict]:
    hits: list[dict] = []
    for r in GLOBAL_REDLINES:
        m = r.pattern.search(text)
        if m:
            hits.append({"kind": r.kind, "rule": r.id, "message": f"{r.message}: '{m.group(0)}'", "scope": "global"})
    for policy_id, pattern in tenant_patterns or []:
        try:
            m = re.search(pattern, text, re.I)
        except re.error:
            continue
        if m:
            hits.append({"kind": "tenant_policy", "rule": policy_id,
                         "message": f"Violates tenant policy: '{m.group(0)}'", "scope": "tenant"})
    return hits


def run_guardrails(
    sections: dict,
    passages: list[Retrieved],
    *,
    tenant_patterns: list[tuple[str, str]] | None = None,
    ledger: CostLedger | None = None,
) -> list[dict]:
    """Returns the open guardrail flags for a draft. An empty list means Approve & Send may enable."""
    flags: list[dict] = []
    n_passages = len(passages)
    index = _grounded_command_index(passages)
    known_urls = {u.rstrip(".,") for p in passages for u in _URL.findall(p.content)} | {
        p.url for p in passages if p.url
    }
    used = {s["text"] for s in sections.get("steps", [])}

    def flag(**kw) -> None:  # type: ignore[no-untyped-def]
        kw.setdefault("resolved", False)
        kw["id"] = f"g{len(flags) + 1}"
        flags.append(kw)

    # Assessment must be cited.
    cites = [int(c) for c in re.findall(r"\[(\d+)\]", sections.get("assessment", ""))]
    if not cites or any(c < 1 or c > n_passages for c in cites):
        flag(section="assessment", step_id=None, kind="uncited_claim",
             message="Assessment has no valid citation", original=sections.get("assessment", ""),
             alternative=None)

    for step in sections.get("steps", []):
        text = step.get("text", "")
        reason: str | None = None
        kind = "unsupported_command"
        step_cites = step.get("citations") or []
        if not step_cites or any(not isinstance(c, int) or c < 1 or c > n_passages for c in step_cites):
            reason, kind = "Step has no valid citation to a retrieved passage", "uncited_claim"
        for cmd in _commands(text):
            reason = reason or check_command(cmd, index)
        for url in _URL.findall(text):
            if url.rstrip(".,") not in known_urls:
                reason, kind = reason or f"Link {url} does not appear in any cited source", "unsupported_link"
        if reason:
            alt = _grounded_alternative(text, passages, used)
            flag(section="steps", step_id=step.get("id"), kind=kind, message=reason, original=text,
                 alternative={"text": alt[0], "citations": [alt[1]]} if alt else None)

    # Brand/legal/tenant redlines across every customer-visible section.
    for key in ("acknowledgment", "assessment", "verification"):
        for hit in check_redlines(sections.get(key, ""), tenant_patterns):
            flag(section=key, step_id=None, kind=hit["kind"], message=hit["message"],
                 original=sections.get(key, ""), alternative=None, scope=hit["scope"])
    for step in sections.get("steps", []):
        for hit in check_redlines(step.get("text", ""), tenant_patterns):
            alt = _grounded_alternative(step["text"], passages, used)
            flag(section="steps", step_id=step.get("id"), kind=hit["kind"], message=hit["message"],
                 original=step["text"], scope=hit["scope"],
                 alternative={"text": alt[0], "citations": [alt[1]]} if alt else None)
    for item in sections.get("turn2_checklist", []):
        for hit in check_redlines(item, tenant_patterns):
            flag(section="turn2_checklist", step_id=None, kind=hit["kind"], message=hit["message"],
                 original=item, alternative=None, scope=hit["scope"])

    if ledger is not None and not gateway.offline:
        flags.extend(_llm_faithfulness(sections, passages, ledger, start=len(flags)))
    return flags


JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "step_index": {"type": "integer"},
                    "supported": {"type": "boolean"},
                    "reason": {"type": "string"},
                },
                "required": ["step_index", "supported", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["verdicts"],
    "additionalProperties": False,
}


def _llm_faithfulness(sections: dict, passages: list[Retrieved], ledger: CostLedger, start: int) -> list[dict]:
    steps = sections.get("steps", [])
    if not steps:
        return []
    block = "\n\n".join(f"[{i}] {p.content}" for i, p in enumerate(passages, start=1))
    listing = "\n".join(f"{i}. {s['text']} (cites {s.get('citations')})" for i, s in enumerate(steps))
    try:
        data = gateway.complete_json(
            system="You are a strict faithfulness judge. A step is supported only if its cited passages "
                   "state it. Commands and parameters must appear in the passages exactly.",
            prompt=f"Passages:\n{block}\n\nSteps:\n{listing}",
            schema=JUDGE_SCHEMA,
            ledger=ledger,
            model=gateway.model,
            max_tokens=4000,
        )
    except LLMGatewayError:
        return []
    out: list[dict] = []
    for v in data.get("verdicts", []):
        i = v.get("step_index", -1)
        if not v.get("supported") and 0 <= i < len(steps):
            out.append({"id": f"g{start + len(out) + 1}", "section": "steps", "step_id": steps[i]["id"],
                        "kind": "unfaithful_claim", "message": f"Judge: {v.get('reason', '')}",
                        "original": steps[i]["text"], "alternative": None, "resolved": False})
    return out
