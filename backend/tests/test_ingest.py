"""R-2: ingestion persists routing fields and synthesis lists missing fields without inventing values."""

from __future__ import annotations

from app.models import Tenant
from app.services.ingest import ingest_ticket, synthesize_context


def test_missing_ndr_is_reported(session, seeded):
    t, _ = ingest_ticket(session, {
        "title": "Mail bouncing", "product": "Exchange Online", "severity": "SevB", "tier": "Unified",
        "description": "Outbound mail bounces with 550 5.7.708 for our sender.",
    }, tenant_id=seeded["tenants"]["fabrikam"])
    syn = synthesize_context(session, t)
    assert syn["missing_line"].startswith("Missing: full NDR")
    assert "full NDR" in syn["missing_fields"]
    assert syn["error_codes"] == ["550 5.7.708"]
    assert t.severity == "SevB" and t.product == "Exchange Online" and t.tier == "Unified"
    assert t.sla_due_at is not None and syn["sla_window"].startswith("4h")
    assert t.cohort in ("A", "B", "C")
    assert t.crm_ticket_id.startswith("CRM-")


def test_no_values_are_invented(session, seeded):
    t, _ = ingest_ticket(session, {"title": "Sign-in issue", "product": "Entra ID", "description": "Users fail."},
                         tenant_id=seeded["tenants"]["contoso"])
    syn = synthesize_context(session, t)
    assert syn["business_impact"] is None
    assert syn["error_codes"] == []
    assert set(syn["missing_fields"]) == {"correlation ID of a failed sign-in", "timestamp (UTC) of a failed sign-in"}


def test_related_open_tickets_and_incidents_surface(session, seeded):
    fab = session.get(Tenant, seeded["tenants"]["fabrikam"])
    t, _ = ingest_ticket(session, {"title": "More AADSTS50058", "product": "Entra ID", "region": "North Europe",
                                   "description": "AADSTS50058 again"}, tenant_id=fab.id)
    syn = synthesize_context(session, t)
    assert syn["related_open_tickets"], "Fabrikam has other open Entra ID tickets in the seed"
