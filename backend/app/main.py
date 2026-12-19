"""FastAPI entry point: REST API for the four persona surfaces plus analytics."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import telemetry  # noqa: F401  (configures OpenTelemetry providers)
from app.config import settings
from app.db import init_db
from app.routers import analytics, console, fde, incident, support


@asynccontextmanager
async def lifespan(_: FastAPI):  # type: ignore[no-untyped-def]
    init_db()
    yield


app = FastAPI(title="Enterprise Support AI Agent", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (support.router, console.router, incident.router, fde.router, analytics.router):
    app.include_router(r)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "llm_provider": settings.llm_provider}


@app.get("/api/personas")
def personas() -> dict:
    """SSO stub: personas the local login screen offers."""
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import Tenant

    with SessionLocal() as s:
        tenants = [{"id": t.id, "name": t.name} for t in s.scalars(select(Tenant).order_by(Tenant.name)).all()]
    return {
        "personas": [
            {"id": "customer", "label": "Enterprise customer (IT admin)", "home": "/support"},
            {"id": "engineer", "label": "Support Engineer", "home": "/console/queue"},
            {"id": "icm", "label": "Engineering ICM Owner", "home": "/incident"},
            {"id": "fde", "label": "Forward Deployed Engineer", "home": "/fde"},
            {"id": "lead", "label": "Support Team Lead", "home": "/console/analytics"},
        ],
        "tenants": tenants,
    }
