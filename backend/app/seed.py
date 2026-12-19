"""Seed the database with the S-1..S-8 demo scenarios (fixtures/seed_scenarios.json).

Usage:  uv run python -m app.seed [--reset]
"""

from __future__ import annotations

import json
import random
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app.db import Base, SessionLocal, engine, init_db
from app.models import ReviewAction, Tenant, TenantGuardrail, Ticket
from app.services.cohort import assign_cohort
from app.services.incidents import escalate
from app.services.ingest import ingest_ticket
from app.services.pipeline import process_ticket
from app.services.rag import index_document, index_global_corpus
from app.services.replay import run_replay

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures"
NS = uuid.UUID("6f1f3b8e-3c55-4e57-9a7c-2f0d5f1e9a10")


def tenant_id_for(name: str, cohort: str | None) -> str:
    """Deterministic tenant ids; demo tenants are pinned to the cohort the fixture asks for."""
    for salt in range(1000):
        tid = str(uuid.uuid5(NS, f"{name}:{salt}"))
        if cohort is None or assign_cohort(tid) == cohort:
            return tid
    raise RuntimeError("no id for cohort")


def _ticket(session: Session, tenant_id: str, payload: dict, created_at: datetime | None = None) -> Ticket:
    ticket, _ = ingest_ticket(session, dict(payload), tenant_id=tenant_id)
    if created_at:
        ticket.created_at = created_at
    return ticket


def seed(session: Session) -> dict:
    data = json.loads((FIXTURES / "seed_scenarios.json").read_text(encoding="utf-8"))
    sc = data["scenarios"]
    now = datetime.now(UTC)
    index_global_corpus(session)

    tenants: dict[str, Tenant] = {}
    for t in data["tenants"]:
        tenant = Tenant(id=tenant_id_for(t["name"], t.get("cohort")), name=t["name"],
                        region_boundary=t["region_boundary"])
        session.add(tenant)
        tenants[t["key"]] = tenant
    session.flush()

    # S-5 cluster first so the S-4 ticket lands in an existing 36-ticket signal cluster.
    cl = sc["S-5_cluster"]
    rng = random.Random(37)
    for i in range(cl["count"]):
        v = cl["variants"][i % len(cl["variants"])]
        tkey = cl["tenants"][i % len(cl["tenants"])]
        ts = now - timedelta(minutes=cl["spread_minutes"] * (1 - i / cl["count"])) - timedelta(minutes=3)
        t = _ticket(session, tenants[tkey].id, {
            "title": v["title"], "description": v["description"], "business_impact": cl["business_impact"],
            "product": cl["product"], "severity": cl["severity"], "region": cl["region"],
        }, created_at=ts)
        process_ticket(session, t)
        t.sla_due_at = ts + timedelta(hours=4 + rng.random())

    # S-1 / S-3: Fabrikam Exchange case with a known-bad PowerShell step to exercise the guardrail.
    s1 = sc["S-1_S-3"]
    fab = _ticket(session, tenants[s1["tenant"]].id, s1["ticket"], created_at=now - timedelta(minutes=25))
    fab.sla_due_at = now + timedelta(minutes=95)
    process_ticket(session, fab, inject_steps=s1["inject_steps"])

    # S-2: secret reached the API -> masked server-side, routed to security.
    s2 = sc["S-2"]
    sec = _ticket(session, tenants[s2["tenant"]].id, s2["ticket"], created_at=now - timedelta(minutes=12))
    process_ticket(session, sec)

    # S-4: Sev-B outage report the agent reclassifies to Sev-A.
    s4 = sc["S-4"]
    out = _ticket(session, tenants[s4["tenant"]].id, s4["ticket"])
    process_ticket(session, out)

    # S-6: single-tenant Conditional Access misconfiguration that was auto-escalated.
    s6 = sc["S-6"]
    ca = _ticket(session, tenants[s6["tenant"]].id, s6["ticket"], created_at=now - timedelta(minutes=40))
    process_ticket(session, ca)
    false_incident = escalate(session, ca, auto=True, actor="agent")

    for extra in sc["queue_extras"]:
        t = _ticket(session, tenants[extra["tenant"]].id, extra["ticket"], created_at=now - timedelta(minutes=8))
        process_ticket(session, t)

    # S-7 / S-8: Contoso grounding, guardrail and 200-ticket replay.
    s7 = sc["S-7_S-8"]
    contoso = tenants[s7["tenant"]]
    for rb in s7["runbooks"]:
        index_document(session, (FIXTURES / "runbooks" / rb).read_text(encoding="utf-8"), tenant_id=contoso.id,
                       default_repo="Contoso runbooks", doc_path=rb)
    for g in s7["guardrails"]:
        session.add(TenantGuardrail(tenant_id=contoso.id, **g))
    contoso.rollout_stage = 4
    session.flush()
    replay = run_replay(session, contoso.id, size=s7["replay_size"], note="Baseline before proxy-bypass runbook")

    # Census history behind the gate banner (88.4% over 146).
    hist = data["historical_reviews"]
    rng = random.Random(146)
    plan: list[str] = [t for t, n in hist["types"].items() for _ in range(n)]
    rng.shuffle(plan)
    accurate_idx = set(rng.sample(range(hist["total"]), hist["accurate"]))
    tenant_list = list(tenants.values())
    for i, ttype in enumerate(plan):
        tenant = tenant_list[i % len(tenant_list)]
        if i in accurate_idx:
            action, sim = ("approve", 1.0) if rng.random() < 0.8 else ("edit", round(rng.uniform(0.9, 0.99), 3))
        else:
            action, sim = ("edit", round(rng.uniform(0.55, 0.89), 3)) if rng.random() < 0.75 else ("reject", 0.0)
        session.add(ReviewAction(
            draft_id=None, tenant_id=tenant.id, ticket_type=ttype, cohort=assign_cohort(tenant.id),
            reviewer_id=f"eng-{i % 9:02d}", action=action, text_similarity=sim,
            edit_reason="Historical review" if action == "edit" else None,
            handle_time_sec=int(rng.uniform(240, 900) * (0.7 if assign_cohort(tenant.id) == "B" else 1.0)),
            created_at=now - timedelta(days=rng.uniform(1, 30)),
        ))
    session.flush()
    return {
        "tenants": {k: v.id for k, v in tenants.items()},
        "tickets": {"S-1": fab.id, "S-2": sec.id, "S-4": out.id, "S-6": ca.id},
        "incident_false_escalation": false_incident.id,
        "contoso_replay_accuracy": replay["accuracy_pct"],
    }


def main() -> None:
    if "--reset" in sys.argv:
        Base.metadata.drop_all(engine)
    init_db()
    with SessionLocal() as session:
        if session.query(Tenant).count():
            print("Database already seeded; use --reset to reseed.")
            return
        result = seed(session)
        session.commit()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
