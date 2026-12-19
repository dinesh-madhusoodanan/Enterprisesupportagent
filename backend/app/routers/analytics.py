"""Quality analytics (/console/analytics) and JSON/Prometheus-style metrics (R-12).

Values are computed from the system of record tables, so the in-app dashboard and the OpenTelemetry
metrics in Grafana describe the same events.
"""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Principal, principal, require
from app.config import settings
from app.db import get_session
from app.models import Draft, EscalationOutcome, Incident, ReplayRun, Ticket
from app.services import hitl
from app.services.cohort import COHORT_MEANING, COHORTS

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

ALERT_RULES = [
    {"id": "accuracy-below-70", "title": "Rolling accuracy < 70% sustained", "threshold": 70.0},
    {"id": "guardrail-leak", "title": "Guardrail leak > 0", "threshold": 0},
    {"id": "sev-a-handoff", "title": "Sev-A hand-off > 5 min", "threshold": 300},
    {"id": "tone-csat-correlation", "title": "Tone/CSAT correlation < 0.3", "threshold": 0.3},
]


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    k = max(0, min(len(v) - 1, math.ceil(q * len(v)) - 1))
    return round(v[k], 1)


def _leaks(drafts: list[Draft]) -> int:
    """A leak is a delivered draft that still had an open guardrail flag. The gate makes this 0 by
    construction; we count it from data so the alert would fire if that invariant ever broke."""
    return sum(1 for d in drafts if d.status == "approved" and any(not f.get("resolved")
                                                                   for f in d.guardrail_flags or []))


def cohort_block(session: Session, cohort: str | None) -> dict:
    tq = select(Ticket)
    if cohort:
        tq = tq.where(Ticket.cohort == cohort)
    tickets = session.scalars(tq).all()
    ids = {t.id for t in tickets}
    drafts = [d for d in session.scalars(select(Draft)).all() if d.ticket_id in ids and d.status != "superseded"]
    real = [d for d in drafts if d.status != "escalation_pending" and d.sections]
    tones: list[float] = [float(d.tone_scores["mean"]) for d in real if d.tone_scores and "mean" in d.tone_scores]
    esc_q = select(EscalationOutcome)
    if cohort:
        esc_q = esc_q.where(EscalationOutcome.cohort == cohort)
    escs = session.scalars(esc_q).all()
    false_esc = sum(1 for e in escs if e.false_escalation)
    c = hitl.census(session, cohort=cohort)
    costs = [d.cost_usd for d in real]
    return {
        "tickets": len(tickets),
        "accuracy_pct": c["accuracy_pct"],
        "reviews": c["reviews"],
        "approval_without_edit_pct": c["approval_without_edit_pct"],
        "avg_handle_time_sec": c["avg_handle_time_sec"],
        "guardrail_leaks": _leaks(drafts),
        "guardrail_block_rate_pct": round(100 * sum(1 for d in real if d.guardrail_flags) / len(real), 1)
        if real else 0.0,
        "faithfulness_pass_pct": round(100 * sum(1 for d in real if d.faithfulness_pass) / len(real), 1)
        if real else 0.0,
        "draft_latency_p95_ms": _pct([d.latency_ms for d in real], 0.95),
        "draft_latency_p99_ms": _pct([d.latency_ms for d in real], 0.99),
        "tone_mean": round(sum(tones) / len(tones), 2) if tones else None,
        "rubric_fail_pct": round(100 * sum(1 for d in real if not d.rubric_pass) / len(real), 1) if real else 0.0,
        "escalations": len(escs),
        "escalation_precision_pct": round(100 * (len(escs) - false_esc) / len(escs), 1) if escs else None,
        "escalation_handoff_p95_s": _pct([e.handoff_seconds for e in escs], 0.95),
        "cost_per_ticket_usd": round(sum(costs) / len(costs), 4) if costs else None,
    }


@router.get("/summary")
def summary(p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, "lead", "engineer", "fde", "icm")
    overall = cohort_block(session, None)
    gate = hitl.gate_status(session)
    latest_replay = session.scalars(select(ReplayRun).order_by(ReplayRun.created_at.desc())).first()
    recall = latest_replay.sev_a_recall_pct if latest_replay else None
    max_handoff = max((i.handoff_seconds for i in session.scalars(select(Incident)).all()), default=0.0)
    alerts = []
    for rule in ALERT_RULES:
        firing, value = False, None
        if rule["id"] == "accuracy-below-70":
            value = overall["accuracy_pct"]
            firing = overall["reviews"] > 0 and value < 70
        elif rule["id"] == "guardrail-leak":
            value = overall["guardrail_leaks"]
            firing = value > 0
        elif rule["id"] == "sev-a-handoff":
            value = round(max_handoff, 1)
            firing = value > 300
        else:
            value = None  # needs quarterly CSAT import; no CSAT data in this build
        alerts.append({**rule, "value": value, "firing": firing,
                       "state": "firing" if firing else ("no data" if value is None else "ok")})
    budget_breach = (overall["cost_per_ticket_usd"] or 0) > settings.cost_budget_per_ticket
    return {
        "overall": overall,
        "cohorts": {c: {**cohort_block(session, c), "meaning": COHORT_MEANING[c]} for c in COHORTS},
        "gate": gate,
        "per_type": gate["per_type"],
        "sev_a_recall_pct": recall,
        "alerts": alerts,
        "cost_budget_per_ticket": settings.cost_budget_per_ticket,
        "cost_budget_breached": budget_breach,
        "slo": {"draft_p95_ms": 60000, "draft_p99_ms": 120000, "handoff_s": 300, "accuracy_lock_pct": 95.0},
        "grafana_url": settings.grafana_url,
    }


@router.get("/prometheus", response_class=PlainTextResponse)
def prometheus(session: Session = Depends(get_session)) -> str:
    """Gauge snapshot for Prometheus scraping (complements the OTLP metric stream)."""
    lines = []
    gate = hitl.gate_status(session)
    lines.append(f"support_accuracy_pct {gate['accuracy_pct']}")
    lines.append(f"support_reviews_total {gate['reviews']}")
    for c in COHORTS:
        b = cohort_block(session, c)
        for key in ("accuracy_pct", "approval_without_edit_pct", "guardrail_leaks", "tone_mean",
                    "rubric_fail_pct", "cost_per_ticket_usd", "draft_latency_p95_ms", "avg_handle_time_sec",
                    "escalation_precision_pct"):
            if b[key] is not None:
                lines.append(f'support_{key}{{cohort="{c}"}} {b[key]}')
    for t, v in gate["per_type"].items():
        lines.append(f'support_type_accuracy_pct{{ticket_type="{t}"}} {v["accuracy_pct"]}')
    max_handoff = max((i.handoff_seconds for i in session.scalars(select(Incident)).all()), default=0.0)
    lines.append(f"support_max_sev_a_handoff_seconds {round(max_handoff, 1)}")
    return "\n".join(lines) + "\n"
