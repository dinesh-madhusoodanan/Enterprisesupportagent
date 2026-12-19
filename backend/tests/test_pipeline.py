"""M-2 demo check: the end-to-end pipeline through the public API (S-1 submit -> review state)."""

from __future__ import annotations

from tests.conftest import as_


def test_submit_flows_to_queue_and_portal(client, seeded):
    fab = seeded["tenants"]["fabrikam"]
    r = client.post("/api/support/tickets", json={
        "title": "Outbound invoices bouncing", "product": "Exchange Online", "severity": "SevB",
        "description": "Invoices bounce with 550 5.7.708 Access denied, traffic not accepted from this IP.",
        "business_impact": "Finance cannot bill customers.", "client_redaction_applied": True,
        "client_redaction_count": 1, "logs": "[REDACTED:connection_string]",
    }, headers=as_("customer", fab))
    assert r.status_code == 201 and r.json()["routed_to_security"] is False
    tid = r.json()["id"]
    # TestClient runs background tasks before returning, so the draft exists now.
    view = client.get(f"/api/support/tickets/{tid}", headers=as_("customer", fab)).json()
    assert view["status"] == "Under Specialist Review" and view["expected_wait_minutes"] == 10
    queue = client.get("/api/console/queue", headers=as_("engineer")).json()["cards"]
    assert any(c["id"] == tid for c in queue)
    ws = client.get(f"/api/console/tickets/{tid}", headers=as_("engineer")).json()
    d = ws["draft"]
    assert d["status"] == "pending_review" and d["approve_enabled"] is True
    assert d["tone_scores"]["mean"] >= 4.0 and d["faithfulness_pass"]
    assert d["latency_ms"] < 60000
    assert all(c["version"] for c in d["citations"])
    assert ws["gate"]["banner"].startswith("Human approval required on every response")


def test_queue_is_sla_sorted(client, seeded):
    cards = client.get("/api/console/queue", headers=as_("engineer")).json()["cards"]
    mins = [c["sla_minutes_left"] for c in cards]
    assert mins == sorted(mins)


def test_analytics_has_cohorts_and_alert_rules(client, seeded):
    s = client.get("/api/analytics/summary", headers=as_("lead")).json()
    assert set(s["cohorts"]) == {"A", "B", "C"}
    assert {a["id"] for a in s["alerts"]} == {"accuracy-below-70", "guardrail-leak", "sev-a-handoff",
                                              "tone-csat-correlation"}
    assert s["overall"]["guardrail_leaks"] == 0
    prom = client.get("/api/analytics/prometheus").text
    assert 'support_accuracy_pct{cohort="B"}' in prom
