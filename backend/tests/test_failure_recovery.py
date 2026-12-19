"""Quality bar (data safety): a failed stage leaves draft_failed, leaks nothing, keeps CRM consistent."""

from __future__ import annotations

import pytest

from app.services import pipeline
from app.services.crm_adapter import crm
from app.services.ingest import ingest_ticket
from app.services.pipeline import StageError, process_ticket


def test_rag_failure_leaves_ticket_in_draft_failed(session, seeded, monkeypatch):
    t, _ = ingest_ticket(session, {"title": "Mail issue", "product": "Exchange Online",
                                   "description": "550 5.7.708 bounce"}, tenant_id=seeded["tenants"]["fabrikam"])

    def boom(*a, **k):
        raise TimeoutError("vector store timeout")

    monkeypatch.setattr(pipeline, "retrieve", boom)
    events_before = len(crm.events)
    with pytest.raises(StageError) as exc:
        process_ticket(session, t)
    assert exc.value.stage == "rca.hypotheses"
    assert t.status == "draft_failed"
    d = t.drafts[-1]
    assert d.status == "failed" and d.failed_stage == "rca.hypotheses" and d.sections == {}
    assert t.delivered_response is None
    assert not any(e.get("crm_id") == t.crm_ticket_id and e.get("status") == "awaiting_customer"
                   for e in crm.events[events_before:])
    monkeypatch.undo()
    d2 = process_ticket(session, t)  # Re-run draft recovers
    assert d2.status == "pending_review" and d2.version == d.version + 1
    session.rollback()
