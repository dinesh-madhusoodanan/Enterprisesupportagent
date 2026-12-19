"""R-11: all 10 spans, cohort/tenant/ticket attributes, zero secrets in exported telemetry."""

from __future__ import annotations

from app.models import Ticket
from app.services import hitl, incidents
from app.services.ingest import ingest_ticket
from app.services.pipeline import process_ticket
from app.telemetry import SPAN_NAMES

SECRET = "Password=Tr0ub4dor&3xyz"
EMAIL = "dana@fabrikam.com"


def test_full_lifecycle_emits_all_spans_without_secrets(session, seeded, spans):
    tenant = seeded["tenants"]["fabrikam"]
    t, _ = ingest_ticket(session, {
        "title": f"Bounce for {EMAIL} {SECRET}", "product": "Exchange Online",
        "description": f"550 5.7.708 bounce, connection Server=x;User=y;{SECRET};",
        "business_impact": "Finance team cannot send invoices.",
    }, tenant_id=tenant)
    d = process_ticket(session, t)
    if hitl.open_blockers(d):
        d.guardrail_flags = [{**f, "resolved": True} for f in d.guardrail_flags]
    hitl.review(session, d, action="approve", reviewer_id="eng-1")
    t2, _ = ingest_ticket(session, {"title": "Everyone is down", "product": "Teams",
                                    "description": "Nobody in our company can sign in to Teams."}, tenant_id=tenant)
    process_ticket(session, t2)
    incidents.escalate(session, session.get(Ticket, t2.id), auto=False)

    exported = spans.get_finished_spans()
    names = {s.name for s in exported}
    assert set(SPAN_NAMES) <= names, set(SPAN_NAMES) - names
    for s in exported:
        if s.name in SPAN_NAMES:
            attrs = dict(s.attributes)
            assert {"ticket_id", "tenant_id", "cohort"} <= set(attrs), s.name
            assert attrs["cohort"] in ("A", "B", "C")
        blob = str(dict(s.attributes)) + s.name
        assert "Tr0ub4dor" not in blob and EMAIL not in blob
    session.rollback()


def test_exporter_scrubs_attributes_set_directly(spans):
    from app.telemetry import tracer

    with tracer.start_as_current_span("adhoc") as sp:
        sp.set_attribute("note", "client_secret=SuperSecretValue123 from dana@fabrikam.com")
    exported = spans.get_finished_spans()[-1]
    assert "SuperSecretValue123" not in str(exported.attributes)
    assert "dana@fabrikam.com" not in str(exported.attributes)
