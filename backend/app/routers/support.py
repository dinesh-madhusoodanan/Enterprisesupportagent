"""Customer Support Portal API (/support, /support/ticket/:id). Customer-safe responses only (R-8)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Principal, principal, require
from app.db import SessionLocal, get_session
from app.models import Tenant, Ticket
from app.services import hitl
from app.services.crm_adapter import crm
from app.services.ingest import ingest_ticket
from app.services.pipeline import safe_process

router = APIRouter(prefix="/api/support", tags=["support"])

PRODUCTS = ["Exchange Online", "Entra ID", "Intune", "Teams", "SharePoint"]


class TicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    product: str
    severity: str = "SevB"
    description: str = Field(min_length=3, max_length=20000)
    business_impact: str = ""
    logs: str = ""
    region: str | None = None
    service_down_for_everyone: bool = False
    client_redaction_applied: bool = False
    client_redaction_count: int = 0


class CustomerAction(BaseModel):
    action: str  # close | reply | talk
    message: str = ""


def run_pipeline_async(ticket_id: str) -> None:
    session = SessionLocal()
    try:
        ticket = session.get(Ticket, ticket_id)
        if ticket:
            safe_process(session, ticket)
            session.commit()
    finally:
        session.close()


def _own_ticket(session: Session, p: Principal, ticket_id: str) -> Ticket:
    ticket = session.get(Ticket, ticket_id)
    if not ticket or ticket.tenant_id != p.tenant_id:
        raise HTTPException(404, "case not found")  # never reveal other tenants' tickets
    return ticket


@router.get("/meta")
def meta(p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, "customer")
    tenant = session.get(Tenant, p.tenant_id)
    return {"products": PRODUCTS, "tenant": {"id": tenant.id, "name": tenant.name} if tenant else None,
            "rotation_url": "https://learn.microsoft.com/entra/identity-platform/howto-create-service-principal-portal"}


@router.get("/service-health")
def service_health(p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    """Public-safe health view: only incidents whose customer statement passed brand check and was approved."""
    require(p, "customer")
    from app.models import Incident

    own_regions = {t.region for t in session.scalars(select(Ticket).where(Ticket.tenant_id == p.tenant_id)).all()}
    advisories = []
    affected_products: set[str] = set()
    for inc in session.scalars(select(Incident).where(Incident.status == "active")).all():
        if not inc.statement_approved:
            continue
        products = inc.findings.get("products") or []
        affected_products.update(products)
        advisories.append({"id": inc.findings.get("icm_id") or inc.id[:8], "products": products, "region": inc.region,
                           "text": inc.customer_statement, "affects_you": inc.region in own_regions})
    return {
        "advisories": advisories,
        "healthy": [prod for prod in PRODUCTS if prod not in affected_products],
    }


@router.post("/tickets", status_code=201)
def create_ticket(
    body: TicketCreate, background: BackgroundTasks, p: Principal = Depends(principal),
    session: Session = Depends(get_session),
) -> dict:
    require(p, "customer")
    if not session.get(Tenant, p.tenant_id):
        raise HTTPException(404, "tenant not found")
    if body.product not in PRODUCTS:
        raise HTTPException(422, "unknown product")
    ticket, findings = ingest_ticket(session, body.model_dump(), tenant_id=p.tenant_id or "")
    session.commit()
    background.add_task(run_pipeline_async, ticket.id)
    # Never echo submitted content back: only ids and a count of server-side redactions.
    return {"id": ticket.id, "case_number": ticket.crm_ticket_id, "server_side_redactions": len(findings),
            "routed_to_security": bool(findings)}


@router.get("/tickets")
def list_tickets(p: Principal = Depends(principal), session: Session = Depends(get_session)) -> list[dict]:
    require(p, "customer")
    rows = session.scalars(
        select(Ticket).where(Ticket.tenant_id == p.tenant_id).order_by(Ticket.created_at.desc())
    ).all()
    return [{"id": t.id, "case_number": t.crm_ticket_id, "title": t.title,
             "status": hitl.CUSTOMER_STATUS.get(t.status, ("Under Specialist Review", 3))[0],
             "created_at": t.created_at.isoformat()} for t in rows]


@router.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: str, p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, "customer")
    return hitl.customer_view(session, _own_ticket(session, p, ticket_id))


@router.post("/tickets/{ticket_id}/actions")
def customer_action(
    ticket_id: str, body: CustomerAction, background: BackgroundTasks, p: Principal = Depends(principal),
    session: Session = Depends(get_session),
) -> dict:
    require(p, "customer")
    ticket = _own_ticket(session, p, ticket_id)
    now = datetime.now(UTC)
    if body.action == "close":
        ticket.status = "closed"
        ticket.closed_at = now
        crm.sync_status(ticket.crm_ticket_id, "closed", f"closed by customer after turn {ticket.turn_count}")
    elif body.action in ("reply", "talk"):
        from app.services.redaction import redact_secrets

        r = redact_secrets(body.message or ("Customer asked to talk to an engineer" if body.action == "talk" else ""))
        ticket.customer_messages = [*(ticket.customer_messages or []), {"text": r.text, "at": now.isoformat(),
                                                                        "kind": body.action}]
        ticket.status = "received" if body.action == "reply" else "under_review"
        crm.sync_status(ticket.crm_ticket_id, ticket.status, f"customer {body.action}")
        if body.action == "reply":
            session.commit()
            background.add_task(run_pipeline_async, ticket.id)
    else:
        raise HTTPException(422, "unknown action")
    session.commit()
    return hitl.customer_view(session, ticket)
