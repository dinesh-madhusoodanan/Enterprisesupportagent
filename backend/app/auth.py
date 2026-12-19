"""SSO stub + RBAC (PRD: "SSO (OIDC stub locally, enterprise IdP in deployment)").

Locally the web app signs in by choosing a persona; requests carry ``X-Persona`` and, for customers,
``X-Tenant-Id``. In deployment these headers are replaced by claims from the enterprise IdP's OIDC
token (validated by a gateway or middleware); the dependency signatures below stay the same.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header, HTTPException

PERSONAS = {"customer", "engineer", "icm", "fde", "lead"}


@dataclass(frozen=True)
class Principal:
    persona: str
    user_id: str
    tenant_id: str | None


def principal(
    x_persona: str = Header(default="customer"),
    x_user_id: str = Header(default="anonymous"),
    x_tenant_id: str | None = Header(default=None),
) -> Principal:
    if x_persona not in PERSONAS:
        raise HTTPException(401, "unknown persona")
    if x_persona == "customer" and not x_tenant_id:
        raise HTTPException(401, "customer requests must carry a tenant")
    return Principal(x_persona, x_user_id, x_tenant_id)


def require(p: Principal, *allowed: str) -> None:
    if p.persona not in allowed:
        raise HTTPException(403, f"{p.persona} cannot use this endpoint")
