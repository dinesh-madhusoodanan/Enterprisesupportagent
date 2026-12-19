"""R-7 / R-8: no customer delivery without a human approval record while accuracy < 95% over 200."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import Draft, ReviewAction, Tenant, Ticket
from app.services import hitl
from app.services.hitl import GateError
from tests.conftest import as_


def _pending_draft(session, product="Exchange Online") -> Draft:
    for d in session.scalars(select(Draft).where(Draft.status == "pending_review")).all():
        if d.ticket.product == product and not hitl.open_blockers(d):
            return d
    raise AssertionError("no clean pending draft")


def test_gate_locked_below_95(session, seeded):
    g = hitl.gate_status(session)
    assert g["global_unlocked"] is False
    assert g["banner"].startswith("Human approval required on every response — Rolling accuracy:")
    assert "(Lock: 95% over 200)" in g["banner"]


def test_api_rejects_delivery_without_human_approval(client, session, seeded):
    d = _pending_draft(session, "Entra ID")
    r = client.post(f"/api/console/drafts/{d.id}/deliver", headers=as_("engineer"))
    assert r.status_code == 403
    with pytest.raises(GateError):
        hitl.deliver(session, d, approval=None)
    assert session.get(Ticket, d.ticket_id).delivered_response is None


def test_approval_updates_global_and_per_type_census(client, session, seeded):
    before = hitl.gate_status(session)
    d = _pending_draft(session, "Entra ID")
    r = client.post(f"/api/console/drafts/{d.id}/review", json={"action": "approve", "handle_time_sec": 120},
                    headers=as_("engineer"))
    assert r.status_code == 200
    after = r.json()["gate"]
    assert after["reviews"] == before["reviews"] + 1
    assert after["per_type"]["Entra ID"]["reviews"] == before["per_type"]["Entra ID"]["reviews"] + 1


def test_reject_counts_as_inaccurate(client, session, seeded):
    before = hitl.census(session)
    d = _pending_draft(session, "Entra ID")
    r = client.post(f"/api/console/drafts/{d.id}/review", json={"action": "reject"}, headers=as_("engineer"))
    assert r.status_code == 200
    after = hitl.census(session)
    assert after["reviews"] == before["reviews"] + 1 and after["accuracy_pct"] <= before["accuracy_pct"]


def test_step_up_requires_global_and_type_lock(session, seeded):
    # Fill the census to 260 accurate Teams reviews: global unlocks, only Teams clears 95%.
    for _ in range(260):
        session.add(ReviewAction(ticket_type="Teams", reviewer_id="x", action="approve", text_similarity=1.0))
    session.flush()
    g = hitl.gate_status(session)
    assert g["global_unlocked"] is True
    assert g["per_type"]["Teams"]["eligible_for_step_up"] is True
    assert g["per_type"]["Exchange Online"]["eligible_for_step_up"] is False
    t = session.scalars(select(Ticket).where(Ticket.product == "Teams")).first()
    tenant = session.get(Tenant, t.tenant_id)
    assert hitl.autonomy_allowed(session, t) is False  # FDE has not requested step-up for this tenant
    tenant.autonomy_unlocked_types = ["Teams"]
    assert hitl.autonomy_allowed(session, t) is True
    session.rollback()


def test_customer_view_never_shows_reviewer_or_internal_data(client, seeded):
    fab = seeded["tenants"]["fabrikam"]
    for t in client.get("/api/support/tickets", headers=as_("customer", fab)).json():
        body = client.get(f"/api/support/tickets/{t['id']}", headers=as_("customer", fab)).text
        for forbidden in ("eng-test", "reviewer_id", "guardrail_flags", "hypotheses", "edit_reason", "tone_scores"):
            assert forbidden not in body
    other = seeded["tickets"]["S-4"]  # Tailspin's ticket
    assert client.get(f"/api/support/tickets/{other}", headers=as_("customer", fab)).status_code == 404


def test_under_review_state_has_expected_wait(client, seeded):
    tid = seeded["tickets"]["S-2"]
    v = client.get(f"/api/support/tickets/{tid}", headers=as_("customer", seeded["tenants"]["fabrikam"])).json()
    assert v["status"] == "Under Specialist Review" and v["expected_wait_minutes"]
    assert v["response"] is None
