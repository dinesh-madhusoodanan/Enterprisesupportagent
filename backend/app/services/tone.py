"""Brand-voice evaluator: 1-5 Likert on clarity, tone, helpfulness + enterprise-polish rubric (R-6, D-4).

The deterministic rubric (robotic filler, business impact in sentences 1-2) is always enforced. With
a live model configured, the Likert scores come from an LLM judge; offline they come from a
transparent heuristic so the gate works in CI and the demo.
"""

from __future__ import annotations

import re

from app.config import settings
from app.services.drafting import render_text
from app.services.llm_gateway import CostLedger, LLMGatewayError, gateway

ROBOTIC_FILLER = (
    "i hope this email finds you well",
    "i hope this message finds you well",
    "thank you for contacting",
    "thank you for reaching out",
    "we apologize for any inconvenience",
    "sorry for any inconvenience",
    "please do not hesitate",
    "don't hesitate to reach out",
    "as an ai",
    "i am just a",
    "rest assured",
    "at your earliest convenience",
    "per my last",
    "kindly do the needful",
)
IMPACT_WORDS = re.compile(
    r"\b(impact\w*|disrupt\w*|business|users?|team|staff|finance|customers?|operations?|revenue|deadline"
    r"|productivity|blocked|outage|work)\b",
    re.I,
)
_SENT = re.compile(r"(?<=[.!?])\s+")

TONE_SCHEMA = {
    "type": "object",
    "properties": {
        "clarity": {"type": "integer"},
        "tone": {"type": "integer"},
        "helpfulness": {"type": "integer"},
        "rationale": {"type": "string"},
    },
    "required": ["clarity", "tone", "helpfulness", "rationale"],
    "additionalProperties": False,
}


def rubric(sections: dict) -> dict:
    text = render_text(sections).lower()
    filler = [f for f in ROBOTIC_FILLER if f in text]
    first_two = " ".join(_SENT.split(sections.get("acknowledgment", "").strip())[:2])
    impact = bool(IMPACT_WORDS.search(first_two))
    failures = []
    if filler:
        failures.append("Robotic filler: " + ", ".join(f"'{f}'" for f in filler))
    if not impact:
        failures.append("Business impact not acknowledged in sentences 1-2")
    return {"pass": not failures, "failures": failures, "filler": filler, "impact_acknowledged": impact}


def _heuristic_scores(sections: dict, rub: dict) -> dict:
    text = render_text(sections)
    sentences = [s for s in _SENT.split(text.replace("\n", " ")) if s.strip()]
    avg_len = sum(len(s.split()) for s in sentences) / max(1, len(sentences))
    clarity = 5.0 if avg_len <= 24 else 4.0 if avg_len <= 32 else 3.0
    clarity -= 0.5 * len(rub["filler"])
    tone = 5.0 - 1.0 * len(rub["filler"])
    tone -= 0.5 if text.count("!") > 1 else 0
    tone -= 0.5 if re.search(r"\b[A-Z]{5,}\b", text.replace("NDR", "")) else 0
    if not rub["impact_acknowledged"]:
        tone -= 1.0
    steps = len(sections.get("steps", []))
    helpful = 5.0 if steps >= 2 else 4.0 if steps == 1 else 2.0
    if not sections.get("turn2_checklist"):
        helpful -= 1.0
    if not sections.get("verification"):
        helpful -= 1.0
    clamp = lambda v: max(1.0, min(5.0, v))  # noqa: E731
    return {"clarity": clamp(clarity), "tone": clamp(tone), "helpfulness": clamp(helpful),
            "rationale": "heuristic evaluator (offline)"}


def evaluate_tone(sections: dict, ledger: CostLedger | None = None) -> dict:
    rub = rubric(sections)
    scores: dict | None = None
    if ledger is not None and not gateway.offline:
        try:
            scores = gateway.complete_json(
                system="Score this enterprise support reply 1-5 for clarity, tone and helpfulness. "
                       "5 = calm, direct, executive-ready, acknowledges business impact early, no filler.",
                prompt=render_text(sections),
                schema=TONE_SCHEMA,
                ledger=ledger,
                model=settings.judge_model,
                max_tokens=2000,
            )
        except LLMGatewayError:
            scores = None
    scores = scores or _heuristic_scores(sections, rub)
    mean = round((scores["clarity"] + scores["tone"] + scores["helpfulness"]) / 3, 2)
    passed = mean >= settings.tone_threshold and rub["pass"]
    return {
        "clarity": scores["clarity"],
        "tone": scores["tone"],
        "helpfulness": scores["helpfulness"],
        "mean": mean,
        "threshold": settings.tone_threshold,
        "rubric": rub,
        "pass": passed,
        "rationale": scores.get("rationale", ""),
    }
