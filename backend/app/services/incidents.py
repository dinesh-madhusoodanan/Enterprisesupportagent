"""Sev-A / outage / security escalation to ICM, blast-radius clustering, unified customer statement and
false-escalation handling (R-9, S-4..S-6, Q-5)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import telemetry
from app.models import Draft, EscalationOutcome, Incident, Tenant, Ticket
from app.services.crm_adapter import crm
from app.services.guardrails import check_redlines
from app.services.ingest import ERROR_CODE, ticket_text

DEPLOYMENTS_FILE = Path(__file__).resolve().parents[3] / "fixtures" / "deployments.json"
ESCALATION_SLO_SECONDS = 300
CLUSTER_WINDOW = timedelta(hours=24)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def signal_for(ticket: Ticket) -> str:
    codes = ERROR_CODE.findall(ticket_text(ticket))
    return codes[0] if codes else f"{ticket.product} outage"


def cluster(session: Session, signal: str, region: str | None, since: datetime) -> list[Ticket]:
    q = select(Ticket).where(Ticket.status.notin_(["closed"]), Ticket.created_at >= since)
    if region:
        q = q.where(Ticket.region == region)
    return [t for t in session.scalars(q).all() if signal in ticket_text(t)]


def deploy_correlation(region: str | None, first_seen: datetime) -> list[dict]:
    if not DEPLOYMENTS_FILE.exists():
        return []
    out = []
    # Local stand-in for the deployment-feed adapter. Fixture entries may use "offset_minutes"
    # (relative to now) so the seeded demo always has a deployment shortly before the first ticket.
    for d in json.loads(DEPLOYMENTS_FILE.read_text(encoding="utf-8")):
        at = (datetime.now(UTC) + timedelta(minutes=d["offset_minutes"])) if "offset_minutes" in d \
            else datetime.fromisoformat(d["at"])
        d = {**d, "at": at.isoformat()}
        if (not region or d.get("region") == region) and first_seen - timedelta(hours=6) <= at <= first_seen:
            out.append(d)
    return out


def draft_statement(signal: str, region: str | None, product: str, next_update: datetime) -> str:
    where = f" in {region}" if region else ""
    return (
        f"We are investigating an issue affecting {product} sign-in for some users{where}. "
        f"Affected users may see error {signal}. Our engineering team is actively working on mitigation, "
        f"and we will post the next update by {next_update.strftime('%H:%M UTC')}."
        if "AADSTS" in signal else
        f"We are investigating an issue affecting {product}{where}. Our engineering team is actively "
        f"working on mitigation, and we will post the next update by {next_update.strftime('%H:%M UTC')}."
    )


def escalate(session: Session, ticket: Ticket, *, auto: bool, actor: str = "engineer") -> Incident:
    """Escalate a ticket to ICM, joining an active incident for the same signal + region if one exists."""
    with telemetry.stage_span("escalate.route", ticket, auto=auto) as span:
        signal = signal_for(ticket)
        incident = session.scalars(
            select(Incident).where(
                Incident.status == "active", Incident.common_signal == signal, Incident.region == ticket.region
            )
        ).first()
        now = datetime.now(UTC)
        members = cluster(session, signal, ticket.region, now - CLUSTER_WINDOW)
        if ticket not in members:
            members.append(ticket)
        if incident is None:
            first_seen = min(_aware(t.created_at) for t in members)
            next_update = now + timedelta(minutes=30)
            tenants = {t.tenant_id for t in members}
            pending = next((d for d in ticket.drafts if d.status == "escalation_pending"), None)
            findings_text = (pending.synthesis.get("findings_summary") if pending else None) or (
                f"{ticket.product} issue escalated by {actor}."
            )
            incident = Incident(
                severity="SevA",
                title=f"{signal} — {ticket.product} — {ticket.region or 'multi-region'}",
                region=ticket.region,
                common_signal=signal,
                findings={
                    "summary": findings_text,
                    "ticket_count": len(members),
                    "tenant_count": len(tenants),
                    "first_seen": first_seen.isoformat(),
                    "last_seen": max(_aware(t.created_at) for t in members).isoformat(),
                    "deploy_correlation": deploy_correlation(ticket.region, first_seen),
                    "triggering_ticket_id": ticket.id,
                    "products": sorted({t.product for t in members}),
                },
                customer_statement=draft_statement(signal, ticket.region, ticket.product, next_update),
                next_update_at=next_update,
                linked_ticket_ids=[t.id for t in members],
            )
            session.add(incident)
            session.flush()
            incident.findings = {**incident.findings, "icm_id": crm.open_icm(incident.id, "SevA", incident.title)}
        else:
            incident.linked_ticket_ids = sorted(set(incident.linked_ticket_ids) | {t.id for t in members})
            incident.findings = {**incident.findings, "ticket_count": len(incident.linked_ticket_ids),
                                 "tenant_count": len({t.tenant_id for t in _tickets(session, incident)})}
        handoff = (now - _aware(ticket.created_at)).total_seconds()
        incident.handoff_seconds = incident.handoff_seconds or handoff
        for t in members:
            t.incident_id = incident.id
        ticket.status = "escalated"
        ticket.severity = "SevA"
        for d in ticket.drafts:
            if d.status in ("escalation_pending", "pending_review"):
                d.status = "escalated"
        session.add(EscalationOutcome(ticket_id=ticket.id, incident_id=incident.id, cohort=ticket.cohort,
                                      auto_detected=auto, handoff_seconds=handoff))
        crm.sync_status(ticket.crm_ticket_id, "escalated", f"ICM {incident.findings.get('icm_id')}")
        telemetry.escalation_latency.record(handoff, telemetry.metric_attrs(ticket))
        span.set_attribute("incident_id", incident.id)
        span.set_attribute("cluster_size", len(incident.linked_ticket_ids))
        span.set_attribute("handoff_seconds", round(handoff, 1))
    session.flush()
    return incident


def sweep_pending_escalations(session: Session) -> int:
    """Watchdog: any Sev-A detection not escalated by a human within the SLO is auto-escalated."""
    cutoff = datetime.now(UTC) - timedelta(seconds=ESCALATION_SLO_SECONDS - 30)
    pending = session.scalars(select(Ticket).where(Ticket.status == "escalation_pending")).all()
    n = 0
    for t in pending:
        if _aware(t.created_at) <= cutoff:
            escalate(session, t, auto=True, actor="watchdog")
            n += 1
    return n


def _tickets(session: Session, incident: Incident) -> list[Ticket]:
    if not incident.linked_ticket_ids:
        return []
    return list(session.scalars(select(Ticket).where(Ticket.id.in_(incident.linked_ticket_ids))).all())


def incident_view(session: Session, incident: Incident) -> dict:
    tickets = _tickets(session, incident)
    names = {t.id: t.name for t in session.scalars(select(Tenant)).all()}
    return {
        "id": incident.id,
        "severity": incident.severity,
        "title": incident.title,
        "region": incident.region,
        "common_signal": incident.common_signal,
        "status": incident.status,
        "findings": incident.findings,
        "blast_radius": {
            "tickets": len(tickets),
            "tenants": len({t.tenant_id for t in tickets}),
            "region": incident.region,
            "signal": incident.common_signal,
        },
        "customer_statement": incident.customer_statement,
        "statement_check": incident.statement_check,
        "statement_approved": incident.statement_approved,
        "next_update_at": incident.next_update_at.isoformat() if incident.next_update_at else None,
        "false_escalation": incident.false_escalation,
        "false_escalation_note": incident.false_escalation_note,
        "handoff_seconds": round(incident.handoff_seconds, 1),
        "handoff_within_slo": incident.handoff_seconds <= ESCALATION_SLO_SECONDS,
        "linked_tickets": [
            {"id": t.id, "case_number": t.crm_ticket_id, "tenant": names.get(t.tenant_id, t.tenant_id),
             "title": t.title, "status": t.status, "severity": t.severity,
             "created_at": t.created_at.isoformat() if t.created_at else None}
            for t in sorted(tickets, key=lambda t: t.created_at)
        ],
    }


def check_statement(session: Session, incident: Incident, text: str) -> dict:
    hits = check_redlines(text)
    result = {"pass": not hits, "issues": [h["message"] for h in hits], "checked_at": datetime.now(UTC).isoformat()}
    incident.customer_statement = text
    incident.statement_check = result
    incident.statement_approved = False
    session.flush()
    return result


def approve_statement(session: Session, incident: Incident) -> int:
    """Approve the brand-checked statement and propagate it to all linked *pending* drafts (Q-5)."""
    result = check_statement(session, incident, incident.customer_statement)
    if not result["pass"]:
        raise ValueError("Statement fails brand/legal check: " + "; ".join(result["issues"]))
    incident.statement_approved = True
    updated = 0
    for t in _tickets(session, incident):
        for d in t.drafts:
            if d.status in ("pending_review", "escalated", "escalation_pending"):
                d.incident_statement = incident.customer_statement
                updated += 1
    session.flush()
    return updated


def mark_false_escalation(session: Session, incident: Incident, note: str) -> None:
    if not note.strip():
        raise ValueError("A note is required to mark a false escalation")
    incident.false_escalation = True
    incident.false_escalation_note = note
    incident.status = "returned"
    for t in _tickets(session, incident):
        t.incident_id = None
        t.severity = t.original_severity
        t.status = "under_review"
        crm.sync_status(t.crm_ticket_id, "under_review", "returned from ICM: false escalation")
    for o in session.scalars(select(EscalationOutcome).where(EscalationOutcome.incident_id == incident.id)).all():
        o.false_escalation = True
    session.flush()


def unlink_ticket(session: Session, incident: Incident, ticket_id: str) -> None:
    incident.linked_ticket_ids = [i for i in incident.linked_ticket_ids if i != ticket_id]
    t = session.get(Ticket, ticket_id)
    if t:
        t.incident_id = None
        t.status = "under_review"
    incident.findings = {**incident.findings, "ticket_count": len(incident.linked_ticket_ids)}
    session.flush()


def mark_draft_statement(draft: Draft, statement: str) -> None:
    draft.incident_statement = statement
