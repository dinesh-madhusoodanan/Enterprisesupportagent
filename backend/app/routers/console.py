"""Support Engineer Review Console API (/console/*): queue, gate banner, ticket workspace, HITL actions."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Principal, principal, require
from app.db import get_session
from app.models import Draft, Incident, Tenant, Ticket
from app.services import hitl, incidents
from app.services.cohort import COHORT_MEANING
from app.services.hitl import GateError
from app.services.pipeline import StageError, process_ticket

router = APIRouter(prefix="/api/console", tags=["console"])

QUEUE_STATES = ("received", "diagnosing", "under_review", "security_review", "escalation_pending", "draft_failed")
ENGINEERS = ("engineer", "lead", "icm")


class FlagResolution(BaseModel):
    mode: str  # use_alternative | remove_step


class SectionEdit(BaseModel):
    sections: dict


class ReviewBody(BaseModel):
    action: str  # approve | reject
    edit_reason: str | None = None
    handle_time_sec: int = 0


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def current_draft(ticket: Ticket) -> Draft | None:
    live = [d for d in ticket.drafts if d.status != "superseded"]
    return live[-1] if live else None


def draft_view(draft: Draft | None) -> dict | None:
    if not draft:
        return None
    blockers = hitl.open_blockers(draft) if draft.status == "pending_review" else []
    return {
        "id": draft.id,
        "version": draft.version,
        "status": draft.status,
        "failed_stage": draft.failed_stage,
        "synthesis": draft.synthesis,
        "missing_fields": draft.missing_fields,
        "hypotheses": draft.hypotheses,
        "sections": draft.sections,
        "citations": draft.citations,
        "guardrail_flags": draft.guardrail_flags,
        "tone_scores": draft.tone_scores,
        "rubric_pass": draft.rubric_pass,
        "faithfulness_pass": draft.faithfulness_pass,
        "incident_statement": draft.incident_statement,
        "edited": hitl.similarity(draft.original_sections, draft.sections) < 0.999 if draft.sections else False,
        "similarity": hitl.similarity(draft.original_sections, draft.sections) if draft.sections else 1.0,
        "approve_enabled": draft.status == "pending_review" and not blockers,
        "blockers": blockers,
        "grounded_claims": hitl.grounded_claims(draft),
        "latency_ms": draft.latency_ms,
        "cost_usd": draft.cost_usd,
    }


@router.get("/gate")
def gate(p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, *ENGINEERS, "fde")
    return hitl.gate_status(session)


@router.get("/queue")
def queue(p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, *ENGINEERS)
    escalated = incidents.sweep_pending_escalations(session)
    session.commit()
    tenants = {t.id: t.name for t in session.scalars(select(Tenant)).all()}
    rows = session.scalars(select(Ticket).where(Ticket.status.in_(QUEUE_STATES))).all()
    now = datetime.now(UTC)
    cluster_sizes = {
        t.id: len(incidents.cluster(session, incidents.signal_for(t), t.region, now - incidents.CLUSTER_WINDOW))
        for t in rows if t.status == "escalation_pending"
    }
    cards = []
    for t in rows:
        d = current_draft(t)
        open_flags = [f for f in (d.guardrail_flags if d else []) if not f.get("resolved")]
        chips = []
        if t.status == "escalation_pending":
            chips.append("Sev-A detected")
        if t.security_flag:
            chips.append("Security")
        if open_flags:
            chips.append(f"{len(open_flags)} blocked step{'s' if len(open_flags) != 1 else ''}")
        if d and d.tone_scores and not d.tone_scores.get("pass"):
            chips.append("Tone flag")
        if d and d.missing_fields:
            chips.append(f"{len(d.missing_fields)} missing field{'s' if len(d.missing_fields) != 1 else ''}")
        if t.status == "draft_failed":
            chips.append("Draft failed")
        if t.customer_messages and t.customer_messages[-1].get("kind") == "talk":
            chips.append("Customer asked for engineer")
        meta = [t.product, t.tier]
        turn2 = bool(t.customer_messages) and t.customer_messages[-1].get("kind") == "reply"
        if t.status == "escalation_pending":
            meta.append(f"Auto-reclassified from {t.original_severity}")
            meta.append(f"{cluster_sizes.get(t.id, 1)} related tickets clustered")
            primary = ("Escalation suggested", "bad", "Open & Escalate")
        elif t.status == "draft_failed":
            primary = ("Draft failed", "bad", "Re-run draft")
        elif open_flags:
            primary = (f"{len(open_flags)} guardrail flag{'s' if len(open_flags) != 1 else ''}", "warn", "Review Draft")
        elif turn2:
            primary = ("Turn 2, customer replied", "info", "Review Turn 2")
        elif t.security_flag:
            primary = ("Security review", "bad", "Review Draft")
        else:
            primary = ("Draft ready", "good", "Review Draft")
        if d and d.sections:
            g, total = hitl.grounded_claims(d)
            meta.append(f"Grounded {g}/{total} claims")
            if d.tone_scores:
                meta.append(f"Tone: {d.tone_scores['mean']:.1f}/5 {'PASS' if d.tone_scores.get('pass') else 'FAIL'}")
        redacted = int((t.raw_payload_redacted or {}).get("client_redaction_count") or 0)
        if redacted or t.security_flag:
            meta.append(f"{max(redacted, 1)} secret auto-redacted")
        if turn2:
            meta.append("Turn 2: customer replied with details")
        cards.append({
            "id": t.id, "case_number": t.crm_ticket_id, "title": t.title, "tenant": tenants.get(t.tenant_id),
            "product": t.product, "tier": t.tier, "severity": t.severity, "status": t.status, "cohort": t.cohort,
            "sla_due_at": _aware(t.sla_due_at).isoformat(),
            "sla_minutes_left": round((_aware(t.sla_due_at) - now).total_seconds() / 60),
            "chips": chips, "turn_count": t.turn_count, "meta": meta,
            "primary_chip": {"label": primary[0], "tone": primary[1]}, "action_label": primary[2],
            "has_guardrail_flags": bool(open_flags), "sev_a_suggested": t.status == "escalation_pending",
        })
    sev_rank = {"SevA": 0, "SevB": 1, "SevC": 2}
    cards.sort(key=lambda c: (c["sla_minutes_left"], sev_rank.get(str(c["severity"]), 3)))
    counts = {"all": len(cards), "guardrail_flags": sum(1 for c in cards if c["has_guardrail_flags"]),
              "sev_a_suggested": sum(1 for c in cards if c["sev_a_suggested"])}
    return {"cards": cards, "counts": counts, "auto_escalated": escalated}


@router.get("/tickets/{ticket_id}")
def workspace(ticket_id: str, p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, *ENGINEERS)
    t = session.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "ticket not found")
    tenant = session.get(Tenant, t.tenant_id)
    incident = session.get(Incident, t.incident_id) if t.incident_id else None
    tenant_tickets = session.scalars(select(Ticket).where(Ticket.tenant_id == t.tenant_id)).all()
    active_incidents = [i for i in session.scalars(select(Incident).where(Incident.status == "active")).all()
                        if set(i.linked_ticket_ids) & {x.id for x in tenant_tickets}]
    history = {
        "tenant": tenant.name if tenant else None,
        "region_boundary": tenant.region_boundary if tenant else None,
        "open_tickets": sum(1 for x in tenant_tickets if x.status != "closed"),
        "open_same_product": sum(1 for x in tenant_tickets if x.status != "closed" and x.product == t.product),
        "active_incidents": len(active_incidents),
        "recent_closed": [{"case_number": x.crm_ticket_id, "title": x.title} for x in tenant_tickets
                          if x.status == "closed"][:5],
    }
    return {
        "ticket": {
            "id": t.id, "case_number": t.crm_ticket_id, "title": t.title, "tenant": tenant.name if tenant else None,
            "tenant_id": t.tenant_id, "product": t.product, "severity": t.severity,
            "original_severity": t.original_severity, "tier": t.tier, "region": t.region, "status": t.status,
            "cohort": t.cohort, "cohort_meaning": COHORT_MEANING.get(t.cohort), "security_flag": t.security_flag,
            "sla_due_at": _aware(t.sla_due_at).isoformat(), "payload": t.raw_payload_redacted,
            "customer_messages": t.customer_messages, "turn_count": t.turn_count,
            "incident": {"id": incident.id, "title": incident.title} if incident else None,
        },
        "draft": draft_view(current_draft(t)),
        "gate": hitl.gate_status(session),
        "tenant_history": history,
    }


def _draft(session: Session, draft_id: str) -> Draft:
    d = session.get(Draft, draft_id)
    if not d:
        raise HTTPException(404, "draft not found")
    return d


@router.post("/drafts/{draft_id}/flags/{flag_id}/resolve")
def resolve_flag(draft_id: str, flag_id: str, body: FlagResolution, p: Principal = Depends(principal),
                 session: Session = Depends(get_session)) -> dict:
    require(p, *ENGINEERS)
    try:
        d = hitl.resolve_flag(session, _draft(session, draft_id), flag_id, body.mode)
    except GateError as e:
        raise HTTPException(409, str(e)) from e
    session.commit()
    return draft_view(d) or {}


@router.put("/drafts/{draft_id}/sections")
def edit_sections(draft_id: str, body: SectionEdit, p: Principal = Depends(principal),
                  session: Session = Depends(get_session)) -> dict:
    require(p, *ENGINEERS)
    d = hitl.edit_sections(session, _draft(session, draft_id), body.sections)
    session.commit()
    return draft_view(d) or {}


@router.post("/drafts/{draft_id}/review")
def review(draft_id: str, body: ReviewBody, p: Principal = Depends(principal),
           session: Session = Depends(get_session)) -> dict:
    require(p, *ENGINEERS)
    d = _draft(session, draft_id)
    try:
        record = hitl.review(session, d, action=body.action, reviewer_id=p.user_id, edit_reason=body.edit_reason,
                             handle_time_sec=body.handle_time_sec)
    except GateError as e:
        session.rollback()
        raise HTTPException(409, str(e)) from e
    session.commit()
    return {"review_id": record.id, "action": record.action, "similarity": record.text_similarity,
            "draft": draft_view(d), "gate": hitl.gate_status(session)}


@router.post("/drafts/{draft_id}/deliver")
def autonomous_deliver(draft_id: str, p: Principal = Depends(principal),
                       session: Session = Depends(get_session)) -> dict:
    """Auto-send path. Rejected while the 95% accuracy lock is active (R-7)."""
    require(p, *ENGINEERS)
    d = _draft(session, draft_id)
    if hitl.open_blockers(d):
        raise HTTPException(409, "draft has open blockers")
    try:
        hitl.deliver(session, d, approval=None)
    except GateError as e:
        session.rollback()
        raise HTTPException(403, str(e)) from e
    session.commit()
    return {"delivered": True}


@router.post("/tickets/{ticket_id}/escalate")
def escalate(ticket_id: str, p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, *ENGINEERS)
    t = session.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "ticket not found")
    inc = incidents.escalate(session, t, auto=False, actor=p.user_id)
    session.commit()
    return {"incident_id": inc.id, "handoff_seconds": round(inc.handoff_seconds, 1)}


@router.post("/tickets/{ticket_id}/rerun")
def rerun(ticket_id: str, p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, *ENGINEERS)
    t = session.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "ticket not found")
    try:
        d = process_ticket(session, t)
    except StageError as e:
        session.commit()
        raise HTTPException(502, f"Draft failed at stage {e.stage}") from e
    session.commit()
    return draft_view(d) or {}
