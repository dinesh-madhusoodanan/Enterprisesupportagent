"""Ticket ingestion and context synthesis (R-1 server side, R-2)."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import telemetry
from app.models import Incident, Ticket
from app.services.cohort import assign_cohort
from app.services.crm_adapter import crm
from app.services.redaction import redact_payload

SLA_HOURS = {"SevA": 1, "SevB": 4, "SevC": 8}
ERROR_CODE = re.compile(
    r"\b(\d{3} \d\.\d\.\d{1,3}|AADSTS\d{5,6}|0x[0-9A-Fa-f]{8}|CAA[0-9A-F]{5,8})\b"
)
GUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
UTC_TIME = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?Z?\b|\b\d{2}:\d{2} ?UTC\b")

# What an engineer needs to close each ticket type in Turn 2. Detected from the submitted text only;
# a field we cannot see is reported missing, never invented.
REQUIRED_FIELDS: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    "Exchange Online": [
        ("full NDR", re.compile(r"diagnostic information for administrators|remote server returned|generating server",
                                re.I)),
        ("message trace for one failed message", re.compile(r"message ?trace|MessageTraceId", re.I)),
        ("affected sender address", re.compile(r"\bsender\b|\bfrom:", re.I)),
    ],
    "Entra ID": [
        ("correlation ID of a failed sign-in", GUID),
        ("timestamp (UTC) of a failed sign-in", UTC_TIME),
    ],
    "Intune": [
        ("enrollment error code", re.compile(r"0x8[0-9A-Fa-f]{7}")),
        ("dsregcmd /status output", re.compile(r"dsregcmd|AzureAdJoined", re.I)),
    ],
    "Teams": [("Teams error code or screenshot text", re.compile(r"\b(caa[0-9a-f]+|error code)\b", re.I))],
    "SharePoint": [("affected site URL", re.compile(r"https?://\S+sharepoint\.com\S*", re.I))],
}


def ticket_text(ticket: Ticket) -> str:
    p = ticket.raw_payload_redacted or {}
    msgs = " ".join(m.get("text", "") for m in ticket.customer_messages or [])
    return " ".join(
        str(p.get(k, "")) for k in ("title", "description", "business_impact", "logs")
    ) + " " + msgs


def ingest_ticket(session: Session, payload: dict, *, tenant_id: str) -> tuple[Ticket, list[str]]:
    """Persist a redacted ticket. Returns (ticket, server_side_findings).

    Any secret that reached the API (client filtering bypassed) is masked here before persistence,
    never echoed back, and the ticket is routed to security review.
    """
    redacted, findings = redact_payload(payload)
    severity = redacted.get("severity") or "SevB"
    now = datetime.now(UTC)
    ticket = Ticket(
        crm_ticket_id="pending",
        tenant_id=tenant_id,
        title=redacted.get("title") or "Untitled case",
        severity=severity,
        original_severity=severity,
        product=redacted.get("product") or "Exchange Online",
        tier=redacted.get("tier") or "Premier",
        region=redacted.get("region"),
        sla_due_at=now + timedelta(hours=SLA_HOURS.get(severity, 4)),
        cohort=assign_cohort(tenant_id),
        status="received",
        raw_payload_redacted=redacted,
        security_flag=bool(findings),
        service_down_for_everyone=bool(redacted.get("service_down_for_everyone")),
        customer_messages=[],
        created_at=now,
    )
    session.add(ticket)
    session.flush()
    with telemetry.stage_span(
        "ticket.ingest", ticket, product=ticket.product, severity=ticket.severity,
        server_side_redactions=len(findings),
        client_redaction_applied=bool(redacted.get("client_redaction_applied")),
    ):
        ticket.crm_ticket_id = crm.create_case(tenant_id, ticket.title, ticket.severity)
        if findings:
            ticket.status = "security_review"
            crm.sync_status(ticket.crm_ticket_id, "security_review", "secret detected server-side")
        telemetry.tickets_ingested.add(1, telemetry.metric_attrs(ticket))
    session.flush()
    return ticket, findings


def synthesize_context(session: Session, ticket: Ticket) -> dict:
    """Context summary for the engineer: facts from the ticket, related work, and what is missing."""
    text = ticket_text(ticket)
    p = ticket.raw_payload_redacted or {}
    error_codes = sorted(set(ERROR_CODE.findall(text)))
    missing = [label for label, pat in REQUIRED_FIELDS.get(ticket.product, []) if not pat.search(text)]

    related = session.scalars(
        select(Ticket).where(
            Ticket.tenant_id == ticket.tenant_id,
            Ticket.id != ticket.id,
            Ticket.product == ticket.product,
            Ticket.status.notin_(["closed"]),
        ).limit(5)
    ).all()
    incidents = session.scalars(select(Incident).where(Incident.status == "active")).all()
    active_incidents = [
        {"id": i.id, "title": i.title, "region": i.region, "signal": i.common_signal}
        for i in incidents
        if ticket.id in (i.linked_ticket_ids or [])
        or (i.common_signal in error_codes)
        or (ticket.region and i.region == ticket.region and i.common_signal in text)
    ]
    sla_window = f"{SLA_HOURS.get(ticket.severity, 4)}h ({ticket.tier})"
    summary_bits = [f"{ticket.product} case from tier {ticket.tier}, {ticket.severity}"]
    if error_codes:
        summary_bits.append("error codes " + ", ".join(error_codes))
    if p.get("business_impact"):
        summary_bits.append(f"impact: {p['business_impact']}")
    synthesis = {
        "product": ticket.product,
        "severity": ticket.severity,
        "enterprise_tier": ticket.tier,
        "sla_window": sla_window,
        "sla_due_at": ticket.sla_due_at.isoformat() if ticket.sla_due_at else None,
        "region": ticket.region,
        "error_codes": error_codes,
        "symptom": p.get("description", "")[:500],
        "business_impact": p.get("business_impact") or None,
        "related_open_tickets": [{"id": t.id, "title": t.title, "status": t.status} for t in related],
        "active_incidents": active_incidents,
        "missing_fields": missing,
        "summary": "; ".join(summary_bits) + ".",
        "missing_line": ("Missing: " + ", ".join(missing)) if missing else "Missing: none",
    }
    return synthesis
