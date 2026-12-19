"""R-9 / S-4..S-6: Sev-A reclassification, 37-ticket cluster, statement propagation, false escalation."""

from __future__ import annotations

from app.models import Draft, Incident, Ticket
from tests.conftest import as_


def test_s4_reclassified_and_findings_prefilled(client, seeded):
    ws = client.get(f"/api/console/tickets/{seeded['tickets']['S-4']}", headers=as_("engineer")).json()
    assert ws["ticket"]["severity"] == "SevA" and ws["ticket"]["original_severity"] == "SevB"
    assert ws["draft"]["status"] == "escalation_pending"
    syn = ws["draft"]["synthesis"]
    assert syn["severity_reclassified"]["to"] == "SevA"
    assert "Standard troubleshooting skipped" in syn["findings_summary"]
    assert ws["draft"]["sections"] == {}  # no standard troubleshooting draft


def test_s5_escalation_clusters_37_tickets_across_12_tenants(client, seeded):
    r = client.post(f"/api/console/tickets/{seeded['tickets']['S-4']}/escalate", headers=as_("engineer"))
    assert r.status_code == 200
    assert r.json()["handoff_seconds"] <= 300
    inc = client.get(f"/api/incidents/{r.json()['incident_id']}", headers=as_("icm")).json()
    assert inc["blast_radius"] == {"tickets": 37, "tenants": 12, "region": "West Europe", "signal": "AADSTS50058"}
    assert inc["findings"]["deploy_correlation"][0]["id"] == "DEP-48213"
    assert inc["handoff_within_slo"] is True

    bad = client.post(f"/api/incidents/{inc['id']}/statement/check",
                      json={"text": "This will be fixed in the next release and we will issue service credits."},
                      headers=as_("icm")).json()
    assert bad["pass"] is False
    assert client.post(f"/api/incidents/{inc['id']}/statement/approve", headers=as_("icm")).status_code == 409

    good = inc["customer_statement"]
    assert client.post(f"/api/incidents/{inc['id']}/statement/check", json={"text": good},
                       headers=as_("icm")).json()["pass"] is True
    res = client.post(f"/api/incidents/{inc['id']}/statement/approve", headers=as_("icm")).json()
    assert res["approved"] and res["pending_drafts_updated"] >= 30

    from app.db import SessionLocal

    with SessionLocal() as s:
        linked = s.get(Incident, inc["id"]).linked_ticket_ids
        pending = [d for tid in linked for d in s.get(Ticket, tid).drafts if d.status == "pending_review"]
        assert pending and all(d.incident_statement == good for d in pending)
        # Engineers still review each send: nothing was delivered by approving the statement.
        assert all(d.ticket.delivered_response is None for d in pending)


def test_s6_false_escalation_returns_ticket_and_lowers_precision(client, seeded):
    before = client.get("/api/analytics/summary", headers=as_("lead")).json()["overall"]["escalation_precision_pct"]
    inc_id = seeded["incident_false_escalation"]
    r = client.post(f"/api/incidents/{inc_id}/false-escalation", json={"note": ""}, headers=as_("icm"))
    assert r.status_code == 422
    r = client.post(f"/api/incidents/{inc_id}/false-escalation",
                    json={"note": "Single-tenant Conditional Access misconfiguration (AADSTS53003)."},
                    headers=as_("icm"))
    assert r.status_code == 200 and r.json()["false_escalation"] is True
    from app.db import SessionLocal

    with SessionLocal() as s:
        t = s.get(Ticket, seeded["tickets"]["S-6"])
        assert t.status == "under_review" and t.severity == "SevB" and t.incident_id is None
        assert any(d.status == "pending_review" for d in t.drafts)
    after = client.get("/api/analytics/summary", headers=as_("lead")).json()["overall"]["escalation_precision_pct"]
    assert after < before


def test_customer_cannot_reach_incident_api(client, seeded):
    r = client.get("/api/incidents", headers=as_("customer", seeded["tenants"]["fabrikam"]))
    assert r.status_code == 403


def test_draft_model_is_importable():
    assert Draft.__tablename__ == "drafts"
