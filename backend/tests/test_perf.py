"""Quality bar: Review Queue and Analytics API p95 <= 500 ms at 1,000 tickets."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

from app.db import SessionLocal
from app.models import Draft, Ticket
from tests.conftest import as_


def test_queue_and_analytics_p95_at_1000_tickets(client, seeded):
    tenant = seeded["tenants"]["northwind"]
    now = datetime.now(UTC)
    with SessionLocal() as s:
        existing = s.query(Ticket).count()
        for i in range(max(0, 1000 - existing)):
            t = Ticket(crm_ticket_id=f"PERF-{i}", tenant_id=tenant, title=f"Perf {i}", product="Teams",
                       sla_due_at=now + timedelta(minutes=i), cohort="A", status="under_review",
                       raw_payload_redacted={"description": "x"}, customer_messages=[])
            s.add(t)
            s.flush()
            s.add(Draft(ticket_id=t.id, sections={"steps": []}, tone_scores={"mean": 4.5}, rubric_pass=True,
                        latency_ms=50.0))
        s.commit()
    timings = {"/api/console/queue": [], "/api/analytics/summary": []}
    for _ in range(10):
        for path in timings:
            start = time.perf_counter()
            assert client.get(path, headers=as_("lead")).status_code == 200
            timings[path].append(time.perf_counter() - start)
    for path, ts in timings.items():
        p95 = sorted(ts)[int(0.95 * len(ts)) - 1]
        assert p95 <= 0.5, f"{path} p95 {p95:.3f}s"
