"""R-5 / S-3: unsupported commands, uncited claims and redlines block Approve & Send."""

from __future__ import annotations

from app.models import Ticket
from app.services.guardrails import GLOBAL_REDLINES, check_redlines, run_guardrails
from app.services.rag import retrieve
from tests.conftest import as_


def _passages(session, seeded):
    return retrieve(session, "550 5.7.708 outbound connector relay", tenant_id=seeded["tenants"]["fabrikam"],
                    product="Exchange Online")


def _sections(steps):
    return {"acknowledgment": "We understand your finance team is blocked.", "assessment": "Low reputation. [1]",
            "steps": steps, "verification": "Confirm delivery.", "turn2_checklist": ["Full NDR"]}


def test_unsupported_parameter_is_blocked_with_grounded_alternative(session, seeded):
    p = _passages(session, seeded)
    bad = {"id": "x", "text": "Run `Set-OutboundConnector -Identity R -BypassIPReputation $true`.", "citations": [1]}
    flags = run_guardrails(_sections([bad]), p)
    f = next(f for f in flags if f["step_id"] == "x")
    assert f["kind"] == "unsupported_command"
    assert "BypassIPReputation" in f["message"]
    assert f["alternative"] and "Set-OutboundConnector" in f["alternative"]["text"]


def test_fabricated_cmdlet_and_link_are_blocked(session, seeded):
    p = _passages(session, seeded)
    steps = [
        {"id": "a", "text": "Run `Reset-TenantReputation -Force`.", "citations": [1]},
        {"id": "b", "text": "See https://support.example.com/kb/123456 for details.", "citations": [1]},
        {"id": "c", "text": "Check the connector.", "citations": []},
    ]
    kinds = {f["step_id"]: f["kind"] for f in run_guardrails(_sections(steps), p)}
    assert kinds == {"a": "unsupported_command", "b": "unsupported_link", "c": "uncited_claim"}


def test_grounded_steps_pass(session, seeded):
    p = _passages(session, seeded)
    ok = {"id": "ok", "text": "Run `Get-AcceptedDomain | Format-Table Name,DomainName,DomainType`.", "citations": [1]}
    assert run_guardrails(_sections([ok]), p) == []


def test_brand_legal_redlines():
    assert check_redlines("This happened because you misconfigured the connector.")[0]["kind"] == "customer_blame"
    assert check_redlines("This will be fixed in the next release.")[0]["kind"] == "roadmap_speculation"
    assert check_redlines("We will issue a service credit.")[0]["kind"] == "sla_legal_commitment"
    assert check_redlines("Run the trace and reply with the output.") == []


def test_tenant_policy_layers_on_global_redlines():
    hits = check_redlines("Logs are at intune-logs.corp.contoso.com; we guarantee a fix.",
                          [("p1", r"\b[a-z0-9-]+\.corp\.contoso\.com\b")])
    assert {h["scope"] for h in hits} == {"global", "tenant"}
    assert len(GLOBAL_REDLINES) == 3  # immutable tuple, no tenant API can remove one


def test_console_blocks_then_enables_approve(client, seeded):
    ws = client.get(f"/api/console/tickets/{seeded['tickets']['S-1']}", headers=as_("engineer")).json()
    draft = ws["draft"]
    assert draft["approve_enabled"] is False
    flag = next(f for f in draft["guardrail_flags"] if f["step_id"] == "s3-unsupported")
    r = client.post(f"/api/console/drafts/{draft['id']}/review", json={"action": "approve"}, headers=as_("engineer"))
    assert r.status_code == 409 and "disabled" in r.json()["detail"]
    r = client.post(f"/api/console/drafts/{draft['id']}/flags/{flag['id']}/resolve", json={"mode": "use_alternative"},
                    headers=as_("engineer"))
    assert r.status_code == 200
    assert r.json()["approve_enabled"] is True and r.json()["edited"] is True
    # Edited draft needs a reason.
    r = client.post(f"/api/console/drafts/{draft['id']}/review", json={"action": "approve"}, headers=as_("engineer"))
    assert r.status_code == 409 and "edit reason" in r.json()["detail"]
    r = client.post(f"/api/console/drafts/{draft['id']}/review",
                    json={"action": "approve", "edit_reason": "Replaced unsupported step with grounded alternative",
                          "handle_time_sec": 240}, headers=as_("engineer"))
    assert r.status_code == 200, r.text
    assert r.json()["action"] == "edit"
    view = client.get(f"/api/support/tickets/{seeded['tickets']['S-1']}",
                      headers=as_("customer", seeded["tenants"]["fabrikam"])).json()
    assert view["status"] == "Resolution ready"
    steps = next(s for s in view["response"]["sections"] if s["key"] == "steps")["steps"]
    assert not any("BypassIPReputation" in s["text"] for s in steps)
    assert view["response"]["turn2_checklist"]
    # S-1: the customer closes the case in Turn 1.
    closed = client.post(f"/api/support/tickets/{seeded['tickets']['S-1']}/actions", json={"action": "close"},
                         headers=as_("customer", seeded["tenants"]["fabrikam"])).json()
    assert closed["status"] == "Closed" and closed["turn_count"] == 1
    assert session_ticket_status(seeded) == "closed"


def session_ticket_status(seeded):
    from app.db import SessionLocal

    with SessionLocal() as s:
        return s.get(Ticket, seeded["tickets"]["S-1"]).status
