"""R-1: secrets are masked before persistence, never echoed, and the case is routed to security."""

from __future__ import annotations

import logging

from app.models import Ticket
from app.services.redaction import redact_all, redact_payload, redact_secrets
from tests.conftest import as_

SECRETS = {
    "password": "Password: Hunter2-Corp!",
    "connection_string": "Server=tcp:fab.database.windows.net;Database=fin;User ID=svc;Password=S3cr3t!Pass;",
    "storage_key": "DefaultEndpointsProtocol=https;AccountName=fab;AccountKey=abcDEF123ghiJKL456+/==;",
    "client_secret_entra": "Xy48Q~fakeFakeFake0123456789abcdEFGHijkl",
    "client_secret_kv": "client_secret=SuperSecretValue123",
    "api_key": "sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789",
    "aws_key": "AKIAIOSFODNN7EXAMPLE",
    "jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
    "bearer": "Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123456789ABCD",
}
RAW_VALUES = ["Hunter2-Corp!", "S3cr3t!Pass", "abcDEF123ghiJKL456", "fakeFakeFake0123456789",
              "SuperSecretValue123", "abcdefghijklmnopqrstuvwxyz0123456789", "AKIAIOSFODNN7EXAMPLE",
              "dozjgNryP4J3jVmNHl0w5N"]


def test_every_secret_pattern_is_masked():
    for name, text in SECRETS.items():
        r = redact_secrets(f"log line: {text} end")
        assert r.found_secret, name
        assert "REDACTED" in r.text, name
    joined = redact_secrets(" ".join(SECRETS.values())).text
    for raw in RAW_VALUES:
        assert raw not in joined


def test_diagnostics_are_kept():
    text = "NDR 550 5.7.708 correlation 3b1f9c2e-7d44-4b8a-a1c2-9f0e8d7c6b5a error AADSTS50058 0x80180014"
    assert redact_secrets(text).text == text


def test_already_masked_values_are_not_double_counted():
    assert redact_secrets("Password=[REDACTED:password]").findings == []


def test_pii_scrub_for_telemetry():
    out = redact_all("contact dana@fabrikam.com or +1 425 555 0100").text
    assert "dana@fabrikam.com" not in out and "555 0100" not in out


def test_payload_redaction_is_recursive():
    payload, findings = redact_payload({"a": ["x", {"b": SECRETS["password"]}]})
    assert findings and "Hunter2" not in str(payload)


def test_api_masks_bypassed_secret_and_routes_to_security(client, seeded, session, caplog):
    tenant = seeded["tenants"]["fabrikam"]
    caplog.set_level(logging.DEBUG)
    body = {
        "title": "App cannot get tokens",
        "product": "Entra ID",
        "description": "Token call fails",
        "logs": f"{SECRETS['client_secret_kv']} and {SECRETS['connection_string']}",
        "client_redaction_applied": False,
    }
    r = client.post("/api/support/tickets", json=body, headers=as_("customer", tenant))
    assert r.status_code == 201
    assert r.json()["routed_to_security"] is True
    for raw in RAW_VALUES:
        assert raw not in r.text
        assert raw not in caplog.text
    ticket = session.get(Ticket, r.json()["id"])
    assert ticket.status in ("security_review",) or ticket.security_flag
    for raw in RAW_VALUES:
        assert raw not in str(ticket.raw_payload_redacted)
    view = client.get(f"/api/support/tickets/{ticket.id}", headers=as_("customer", tenant)).json()
    assert view["security_notice"] and view["status"] == "Under Specialist Review"
