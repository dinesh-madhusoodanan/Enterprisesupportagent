"""Engineering ICM Incident View API (/incident/:id)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Principal, principal, require
from app.db import get_session
from app.models import Incident, Ticket
from app.services import incidents
from app.services.pipeline import safe_process

router = APIRouter(prefix="/api/incidents", tags=["incident"])
ROLES = ("icm", "engineer", "lead")


class StatementBody(BaseModel):
    text: str


class FalseEscalationBody(BaseModel):
    note: str


def _incident(session: Session, incident_id: str) -> Incident:
    inc = session.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "incident not found")
    return inc


@router.get("")
def list_incidents(p: Principal = Depends(principal), session: Session = Depends(get_session)) -> list[dict]:
    require(p, *ROLES)
    rows = session.scalars(select(Incident).order_by(Incident.detected_at.desc())).all()
    return [{"id": i.id, "title": i.title, "severity": i.severity, "status": i.status, "region": i.region,
             "tickets": len(i.linked_ticket_ids), "false_escalation": i.false_escalation} for i in rows]


@router.get("/{incident_id}")
def get_incident(incident_id: str, p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, *ROLES)
    return incidents.incident_view(session, _incident(session, incident_id))


@router.post("/{incident_id}/statement/check")
def check_statement(incident_id: str, body: StatementBody, p: Principal = Depends(principal),
                    session: Session = Depends(get_session)) -> dict:
    require(p, "icm", "lead")
    result = incidents.check_statement(session, _incident(session, incident_id), body.text)
    session.commit()
    return result


@router.post("/{incident_id}/statement/approve")
def approve_statement(incident_id: str, p: Principal = Depends(principal),
                      session: Session = Depends(get_session)) -> dict:
    require(p, "icm", "lead")
    inc = _incident(session, incident_id)
    try:
        updated = incidents.approve_statement(session, inc)
    except ValueError as e:
        session.commit()
        raise HTTPException(409, str(e)) from e
    session.commit()
    return {"approved": True, "pending_drafts_updated": updated, "incident": incidents.incident_view(session, inc)}


@router.post("/{incident_id}/false-escalation")
def false_escalation(incident_id: str, body: FalseEscalationBody, p: Principal = Depends(principal),
                     session: Session = Depends(get_session)) -> dict:
    require(p, "icm", "lead")
    inc = _incident(session, incident_id)
    try:
        incidents.mark_false_escalation(session, inc, body.note)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    # Returned tickets get a standard troubleshooting draft so the engineer can continue.
    returned = session.scalars(select(Ticket).where(Ticket.id.in_(inc.linked_ticket_ids))).all()
    for t in returned:
        safe_process(session, t, force_standard=True)
    session.commit()
    return incidents.incident_view(session, inc)


@router.delete("/{incident_id}/links/{ticket_id}")
def unlink(incident_id: str, ticket_id: str, p: Principal = Depends(principal),
           session: Session = Depends(get_session)) -> dict:
    require(p, "icm", "lead")
    inc = _incident(session, incident_id)
    incidents.unlink_ticket(session, inc, ticket_id)
    session.commit()
    return incidents.incident_view(session, inc)
