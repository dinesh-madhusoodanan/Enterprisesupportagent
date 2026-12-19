"""Structured RCA hypotheses (R-3) and the fixed 4-part draft with Turn-2 checklist (R-4).

Draft schema (``Draft.sections``)::

    {
      "acknowledgment": str,
      "assessment": str,                      # contains [n] citation markers
      "steps": [{"id": str, "text": str, "citations": [int]}],
      "verification": str,
      "turn2_checklist": [str],
    }

With a live model (LLM_PROVIDER=anthropic|openai_compatible) the gateway returns this JSON shape,
constrained by ``DRAFT_SCHEMA``. Offline, a deterministic composer builds it from retrieved passages
only, so every sentence is traceable to a citation.
"""

from __future__ import annotations

import re
import uuid

from app.services.llm_gateway import CostLedger, LLMGatewayError, gateway
from app.services.rag import Retrieved

SECTION_ORDER = ("acknowledgment", "assessment", "steps", "verification")
SECTION_LABELS = {
    "acknowledgment": "Acknowledgment",
    "assessment": "Assessment",
    "steps": "Recommended steps",
    "verification": "Verification and next",
}

_NUMBERED = re.compile(r"^\s*\d+\.\s+(.*)$")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")

DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "hypotheses": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "statement": {"type": "string"},
                    "confidence": {"type": "number"},
                    "citations": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["statement", "confidence", "citations"],
                "additionalProperties": False,
            },
        },
        "acknowledgment": {"type": "string"},
        "assessment": {"type": "string"},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "citations": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["text", "citations"],
                "additionalProperties": False,
            },
        },
        "verification": {"type": "string"},
        "turn2_checklist": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["hypotheses", "acknowledgment", "assessment", "steps", "verification", "turn2_checklist"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """You draft replies for enterprise Microsoft support cases. A support engineer reviews \
every draft before the customer sees it.

Use only the numbered passages provided. Every technical claim, command, parameter and link must come \
from a passage, and each step lists the passage numbers it relies on. If the passages do not cover \
something, leave it out and ask for it in the Turn-2 checklist instead.

Write in a calm, direct, executive-ready voice. Acknowledge the business impact in the first or \
second sentence. Do not use filler such as "I hope this finds you well" or "we apologize for any \
inconvenience". Never blame the customer, speculate about the product roadmap, or promise SLAs, \
credits, refunds or legal outcomes.

Return exactly one primary hypothesis first, then at most two secondary hypotheses, each with a \
confidence between 0 and 1. The Turn-2 checklist lists the exact diagnostics needed to close the case \
in the next reply if the steps do not resolve it."""


def _sid() -> str:
    return uuid.uuid4().hex[:8]


def _first_sentence(text: str) -> str:
    return _SENTENCE.split(text.strip())[0]


def _passage_block(passages: list[Retrieved]) -> str:
    return "\n\n".join(
        f"[{i}] {p.title} - {p.section} ({p.repo_or_name}@{p.version_stamp})\n{p.content}"
        for i, p in enumerate(passages, start=1)
    )


# ---------------- hypotheses ----------------

def generate_hypotheses(passages: list[Retrieved]) -> list[dict]:
    """1 primary + up to 2 secondary, grounded in distinct source documents."""
    seen: set[str] = set()
    out: list[dict] = []
    top = passages[0].score if passages else 1.0
    for i, p in enumerate(passages, start=1):
        if p.source_id in seen:
            continue
        seen.add(p.source_id)
        same_doc = [q for q in passages if q.source_id == p.source_id]
        cause = next((q for q in same_doc if q.section.lower() == "cause"), None) or next(
            (q for q in same_doc if q.section.lower() == "symptoms"), p
        )
        n = passages.index(cause) + 1 if cause in passages else i
        statement = _first_sentence(cause.content)
        out.append({
            "rank": "primary" if not out else "secondary",
            "statement": statement,
            "confidence": round(min(0.95, 0.5 + 0.45 * (p.score / top)) * (1.0 if not out else 0.7), 2),
            "citations": [n],
        })
        if len(out) == 3:
            break
    return out


# ---------------- offline composer ----------------

def _impact_phrase(synthesis: dict) -> str:
    impact = (synthesis.get("business_impact") or "").strip().rstrip(".")
    if impact:
        return impact[0].lower() + impact[1:]
    return "this is disrupting your users' work"


def _plain(text: str) -> str:
    """Flatten Markdown links and emphasis from source docs: '[Uninstall Teams](url)' -> 'Uninstall Teams (url)'."""
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", text)
    return re.sub(r"(\*\*|__)(.+?)\1", r"\2", text).strip()


def _compose_offline(synthesis: dict, passages: list[Retrieved], hypotheses: list[dict]) -> dict:
    product = synthesis.get("product", "the service")
    codes = synthesis.get("error_codes") or []
    code_txt = f" ({', '.join(codes)})" if codes else ""
    ack = (
        f"We understand {_impact_phrase(synthesis)}, and restoring {product} for your team is our priority. "
        f"We reviewed the details you shared{code_txt} and have a specific fix for you to try now."
    )

    primary = hypotheses[0] if hypotheses else None
    if primary:
        assessment = f"{primary['statement']} [{primary['citations'][0]}]"
    else:
        assessment = "We could not match this issue to a documented cause yet."

    # Steps: the numbered resolution lines of the best-matching document(s).
    # Prefer the document behind the primary hypothesis, so steps and assessment come from the same
    # article even when a broad corpus (e.g. synced Microsoft support articles) returns neighbours.
    steps: list[dict] = []
    primary_source = passages[primary["citations"][0] - 1].source_id if primary and passages else None
    fix_words = ("resolution", "proxy", "fix", "solution", "workaround", "resolve")
    ranked = sorted(
        enumerate(passages, start=1),
        key=lambda ip: (ip[1].source_id != primary_source, not any(w in ip[1].section.lower() for w in fix_words)),
    )
    for i, p in ranked:
        if not any(w in p.section.lower() for w in fix_words) and p.source_id != primary_source:
            continue
        for line in p.content.splitlines():
            m = _NUMBERED.match(line)
            if m:
                steps.append({"id": _sid(), "text": _plain(m.group(1)), "citations": [i]})
        if len(steps) >= 3:
            break
    steps = steps[:5]

    checklist: list[str] = []
    for p in passages:
        if "information to collect" in p.section.lower() or "collect" in p.section.lower():
            for part in re.split(r",\s*(?:and\s+)?|\s+and\s+", p.content.replace("Collect ", "", 1)):
                part = part.strip().rstrip(".")
                if 4 < len(part) < 140:
                    checklist.append(part[0].upper() + part[1:])
            break
    for missing in synthesis.get("missing_fields") or []:
        item = missing[0].upper() + missing[1:]
        if not any(missing.split()[0].lower() in c.lower() for c in checklist):
            checklist.append(item)

    if not checklist:
        checklist = [
            "The exact error text and the time (UTC) it last occurred",
            "How many users are affected and whether it started after a change",
        ]

    verification = (
        "After completing the steps, send a test message or repeat the action that failed and confirm it "
        "succeeds. If it still fails, reply with the items below so we can close this in the next reply."
    )
    return {
        "acknowledgment": ack,
        "assessment": assessment,
        "steps": steps,
        "verification": verification,
        "turn2_checklist": checklist[:6],
    }


def generate_draft(
    synthesis: dict, passages: list[Retrieved], ledger: CostLedger
) -> tuple[dict, list[dict]]:
    """Returns (sections, hypotheses)."""
    if not gateway.offline:
        prompt = (
            f"Case context:\n{synthesis['summary']}\nSymptom: {synthesis.get('symptom')}\n"
            f"Business impact: {synthesis.get('business_impact')}\n{synthesis['missing_line']}\n\n"
            f"Passages:\n{_passage_block(passages)}"
        )
        try:
            data = gateway.complete_json(system=SYSTEM_PROMPT, prompt=prompt, schema=DRAFT_SCHEMA, ledger=ledger)
        except LLMGatewayError:
            raise
        hyps = data["hypotheses"][:3]
        for i, h in enumerate(hyps):
            h["rank"] = "primary" if i == 0 else "secondary"
        sections = {
            "acknowledgment": data["acknowledgment"],
            "assessment": data["assessment"],
            "steps": [{"id": _sid(), **s} for s in data["steps"]],
            "verification": data["verification"],
            "turn2_checklist": data["turn2_checklist"],
        }
        return sections, hyps

    hyps = generate_hypotheses(passages)
    sections = _compose_offline(synthesis, passages, hyps)
    ledger.add_estimate(SYSTEM_PROMPT + _passage_block(passages), render_text(sections))
    return sections, hyps


def render_text(sections: dict) -> str:
    """Plain-text rendering used for tone scoring, similarity and customer delivery."""
    lines = [sections.get("acknowledgment", ""), "", sections.get("assessment", ""), ""]
    for i, s in enumerate(sections.get("steps", []), start=1):
        lines.append(f"{i}. {s['text']}")
    lines += ["", sections.get("verification", "")]
    for item in sections.get("turn2_checklist", []):
        lines.append(f"- {item}")
    return "\n".join(lines).strip()


def validate_draft_format(sections: dict, hypotheses: list[dict]) -> list[str]:
    """Schema rules from R-4 and the Draft entity; returns a list of violations (empty = valid)."""
    errors: list[str] = []
    for key in ("acknowledgment", "assessment", "verification"):
        if not isinstance(sections.get(key), str) or not sections[key].strip():
            errors.append(f"missing section: {SECTION_LABELS[key]}")
    if not isinstance(sections.get("steps"), list) or not sections["steps"]:
        errors.append("missing section: Recommended steps")
    else:
        for s in sections["steps"]:
            if not s.get("citations"):
                errors.append(f"step without citation: {s.get('text', '')[:60]}")
    if not sections.get("turn2_checklist"):
        errors.append("missing Turn-2 checklist")
    primaries = [h for h in hypotheses if h.get("rank") == "primary"]
    if len(primaries) != 1:
        errors.append("exactly one primary hypothesis required")
    if len(hypotheses) - len(primaries) > 2:
        errors.append("at most two secondary hypotheses allowed")
    return errors
