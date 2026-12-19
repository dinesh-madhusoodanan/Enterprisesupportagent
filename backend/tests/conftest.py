"""Test setup: a throwaway SQLite database seeded with the S-1..S-8 fixtures, offline LLM provider,
and an in-memory OpenTelemetry exporter wrapped by the production scrubber."""

from __future__ import annotations

import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="support-agent-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["LLM_PROVIDER"] = "offline"
os.environ.pop("OTEL_EXPORTER_OTLP_ENDPOINT", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter  # noqa: E402

from app import telemetry  # noqa: E402
from app.db import Base, SessionLocal, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

SPANS = InMemorySpanExporter()
telemetry.add_test_exporter(SPANS)


@pytest.fixture(scope="session")
def seeded() -> dict:
    Base.metadata.drop_all(engine)
    init_db()
    with SessionLocal() as s:
        ids = seed(s)
        s.commit()
    return ids


@pytest.fixture()
def session(seeded):  # type: ignore[no-untyped-def]
    s = SessionLocal()
    yield s
    s.rollback()
    s.close()


@pytest.fixture(scope="session")
def client(seeded) -> TestClient:  # type: ignore[no-untyped-def]
    with TestClient(app) as c:
        yield c


def as_(persona: str, tenant_id: str | None = None, user: str = "eng-test") -> dict:
    h = {"X-Persona": persona, "X-User-Id": user}
    if tenant_id:
        h["X-Tenant-Id"] = tenant_id
    return h


@pytest.fixture()
def spans() -> InMemorySpanExporter:
    SPANS.clear()
    return SPANS
