"""R-10 / S-7 / S-8: replay accuracy gate, edit hotspot, runbook upload, policy tester."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import as_

RUNBOOK = Path(__file__).resolve().parents[2] / "fixtures" / "runbooks" / "contoso-intune-proxy-bypass.md"


def test_s7_contoso_replay_keeps_step_up_disabled(client, seeded):
    ws = client.get(f"/api/fde/tenants/{seeded['tenants']['contoso']}", headers=as_("fde")).json()
    gate = ws["accuracy_gate"]
    assert gate["replay_accuracy_pct"] == 91.0 and gate["replay_sample"] == 200
    assert gate["step_up_enabled"] is False
    hotspot = ws["replay_runs"][0]["edit_hotspots"][0]
    assert hotspot["product"] == "Intune" and hotspot["edit_rate_pct"] == 40.0
    assert any(s["scope"] == "tenant" and s["version_stamp"] for s in ws["sources"])
    assert all(r["immutable"] for r in ws["global_redlines"])
    r = client.post(f"/api/fde/tenants/{seeded['tenants']['contoso']}/autonomy/request",
                    json={"ticket_type": "Intune"}, headers=as_("fde"))
    assert r.status_code == 409


def test_policy_tester_reports_hits_without_saving(client, seeded):
    tid = seeded["tenants"]["contoso"]
    before = len(client.get(f"/api/fde/tenants/{tid}", headers=as_("fde")).json()["tenant_guardrails"])
    r = client.post(f"/api/fde/tenants/{tid}/guardrails/test",
                    json={"pattern_or_prompt": r"dsregcmd", "description": "test"}, headers=as_("fde")).json()
    assert r["drafts_flagged"] > 0 and r["sample_size"] == 200
    after = len(client.get(f"/api/fde/tenants/{tid}", headers=as_("fde")).json()["tenant_guardrails"])
    assert before == after


def test_s8_uploading_missing_runbook_clears_hotspot(client, seeded):
    tid = seeded["tenants"]["contoso"]
    r = client.post(f"/api/fde/tenants/{tid}/sources", json={
        "title": "Contoso Intune proxy bypass", "product": "Intune", "content": RUNBOOK.read_text()},
        headers=as_("fde"))
    assert r.status_code == 201 and r.json()["version_stamp"]
    gap = client.post(f"/api/fde/tenants/{tid}/doc-gaps", json={
        "product": "Intune", "description": "Global docs lack proxy bypass guidance"}, headers=as_("fde"))
    assert gap.status_code == 201
    run = client.post(f"/api/fde/tenants/{tid}/replay", json={"note": "after proxy runbook"},
                      headers=as_("fde")).json()
    assert run["per_product"]["Intune"]["edit_rate_pct"] < 40.0
    assert run["accuracy_pct"] > 91.0
    assert run["sev_a_recall_pct"] == 100.0
    assert run["leaks_count"] == 0


def test_customers_cannot_edit_guardrails(client, seeded):
    r = client.post(f"/api/fde/tenants/{seeded['tenants']['contoso']}/guardrails",
                    json={"pattern_or_prompt": "x"}, headers=as_("customer", seeded["tenants"]["contoso"]))
    assert r.status_code == 403
