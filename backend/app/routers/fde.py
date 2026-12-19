"""FDE Tenant Deployment Workspace API (/fde/tenant/:id)."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import Principal, principal, require
from app.config import settings
from app.db import get_session
from app.models import Chunk, DocGap, GroundingSource, ReplayRun, Tenant, TenantGuardrail
from app.services import hitl
from app.services.guardrails import GLOBAL_REDLINES
from app.services.rag import index_document
from app.services.replay import run_replay

router = APIRouter(prefix="/api/fde", tags=["fde"])

ROLLOUT_STAGES = ["Ticket Feed", "Grounding", "Guardrails", "Prove Accuracy",
                  "Per-Type Autonomy"]


class RunbookUpload(BaseModel):
    title: str = Field(min_length=3)
    product: str = "General"
    content: str = Field(min_length=10)
    version_stamp: str | None = None


class GuardrailBody(BaseModel):
    rule_type: str = "forbidden_pattern"
    pattern_or_prompt: str
    description: str = ""


class ReplayBody(BaseModel):
    size: int = 200
    note: str = ""


class DocGapBody(BaseModel):
    product: str
    description: str


class StepUpBody(BaseModel):
    ticket_type: str


def _tenant(session: Session, tenant_id: str) -> Tenant:
    t = session.get(Tenant, tenant_id)
    if not t:
        raise HTTPException(404, "tenant not found")
    return t


def _valid_regex(pattern: str) -> None:
    try:
        re.compile(pattern)
    except re.error as e:
        raise HTTPException(422, f"invalid pattern: {e}") from e


@router.get("/tenants")
def tenants(p: Principal = Depends(principal), session: Session = Depends(get_session)) -> list[dict]:
    require(p, "fde", "lead")
    return [{"id": t.id, "name": t.name} for t in session.scalars(select(Tenant).order_by(Tenant.name)).all()]


@router.get("/tenants/{tenant_id}")
def workspace(tenant_id: str, p: Principal = Depends(principal), session: Session = Depends(get_session)) -> dict:
    require(p, "fde", "lead")
    t = _tenant(session, tenant_id)
    sources = session.scalars(
        select(GroundingSource).where((GroundingSource.tenant_id.is_(None)) | (GroundingSource.tenant_id == t.id))
        .order_by(GroundingSource.indexed_at.desc())
    ).all()
    chunk_counts: dict[str, int] = {
        source_id: int(n)
        for source_id, n in session.execute(
            select(Chunk.source_id, func.count(Chunk.id))
            .where((Chunk.tenant_id.is_(None)) | (Chunk.tenant_id == t.id))
            .group_by(Chunk.source_id)
        ).all()
    }
    runs = session.scalars(select(ReplayRun).where(ReplayRun.tenant_id == t.id)
                           .order_by(ReplayRun.created_at.desc())).all()
    latest = runs[0] if runs else None
    gate = hitl.gate_status(session)
    replay_ok = bool(latest and latest.accuracy_pct >= settings.accuracy_lock_pct
                     and latest.sample_size >= settings.accuracy_lock_min_reviews)
    live_ok = gate["global_unlocked"]
    return {
        "tenant": {"id": t.id, "name": t.name, "region_boundary": t.region_boundary,
                   "ai_disclosure_enabled": t.ai_disclosure_enabled,
                   "autonomy_unlocked_types": t.autonomy_unlocked_types, "rollout_stage": t.rollout_stage},
        "rollout_stages": ROLLOUT_STAGES,
        "sources": [{"id": s.id, "scope": "tenant" if s.tenant_id else "global", "repo_or_name": s.repo_or_name,
                     "title": s.title, "path": s.doc_path, "version_stamp": s.version_stamp, "license": s.license,
                     "product": s.product, "chunks": chunk_counts.get(s.id, 0),
                     "indexed_at": s.indexed_at.isoformat()} for s in sources],
        "global_redlines": [{"id": r.id, "kind": r.kind, "message": r.message, "immutable": True}
                            for r in GLOBAL_REDLINES],
        "tenant_guardrails": [
            {"id": g.id, "rule_type": g.rule_type, "pattern": g.pattern_or_prompt, "description": g.description,
             "enforced_by": "guardrail engine" if g.rule_type == "forbidden_pattern" else "escalation routing"}
            for g in session.scalars(select(TenantGuardrail).where(TenantGuardrail.tenant_id == t.id)).all()
        ],
        "replay_runs": [{"id": r.id, "sample_size": r.sample_size, "accuracy_pct": r.accuracy_pct,
                         "groundedness_pct": r.groundedness_pct, "leaks_count": r.leaks_count,
                         "sev_a_recall_pct": r.sev_a_recall_pct, "edit_hotspots": r.edit_hotspots,
                         "per_product": r.per_product, "note": r.note, "created_at": r.created_at.isoformat(),
                         "sev_a_detected": (r.extra or {}).get("sev_a_detected"),
                         "sev_a_total": (r.extra or {}).get("sev_a_total")}
                        for r in runs],
        "doc_gaps": [{"id": g.id, "product": g.product, "description": g.description, "status": g.status}
                     for g in session.scalars(select(DocGap).where(DocGap.tenant_id == t.id)).all()],
        "accuracy_gate": {
            "replay_accuracy_pct": latest.accuracy_pct if latest else None,
            "replay_sample": latest.sample_size if latest else 0,
            "live_accuracy_pct": gate["accuracy_pct"], "live_reviews": gate["reviews"],
            "tenant_approval_without_edit_pct": hitl.census(session, tenant_id=t.id)["approval_without_edit_pct"],
            "points_below_lock": round(settings.accuracy_lock_pct - latest.accuracy_pct, 1) if latest else None,
            "lock_pct": settings.accuracy_lock_pct, "lock_min_reviews": settings.accuracy_lock_min_reviews,
            "step_up_enabled": replay_ok and live_ok,
            "reason": None if (replay_ok and live_ok) else (
                "Replay accuracy below lock" if not replay_ok else "Global live accuracy below lock"),
        },
    }


@router.post("/tenants/{tenant_id}/sources", status_code=201)
def upload_runbook(tenant_id: str, body: RunbookUpload, p: Principal = Depends(principal),
                   session: Session = Depends(get_session)) -> dict:
    require(p, "fde")
    t = _tenant(session, tenant_id)
    stamp = body.version_stamp or datetime.now(UTC).strftime("v%Y%m%d-%H%M%S")
    text = body.content if body.content.startswith("---") else (
        f"---\ntitle: {body.title}\nproduct: {body.product}\n---\n{body.content}")
    src = index_document(session, text, tenant_id=t.id, default_repo=f"{t.name} runbooks",
                         doc_path=body.title, version_stamp=stamp)
    t.rollout_stage = max(t.rollout_stage, 2)
    session.commit()
    return {"id": src.id, "version_stamp": src.version_stamp, "title": src.title}


@router.post("/tenants/{tenant_id}/guardrails", status_code=201)
def add_guardrail(tenant_id: str, body: GuardrailBody, p: Principal = Depends(principal),
                  session: Session = Depends(get_session)) -> dict:
    require(p, "fde")  # customers can never edit tenant guardrails in v1
    t = _tenant(session, tenant_id)
    _valid_regex(body.pattern_or_prompt)
    g = TenantGuardrail(tenant_id=t.id, rule_type=body.rule_type, pattern_or_prompt=body.pattern_or_prompt,
                        description=body.description)
    session.add(g)
    t.rollout_stage = max(t.rollout_stage, 3)
    session.commit()
    return {"id": g.id}


@router.post("/tenants/{tenant_id}/guardrails/test")
def test_guardrail(tenant_id: str, body: GuardrailBody, p: Principal = Depends(principal),
                   session: Session = Depends(get_session)) -> dict:
    """Test a candidate policy against the replay set without saving it."""
    require(p, "fde")
    t = _tenant(session, tenant_id)
    _valid_regex(body.pattern_or_prompt)
    summary = run_replay(session, t.id, extra_patterns=[("candidate", body.pattern_or_prompt)], persist=False)
    session.rollback()
    return {"drafts_flagged": summary["policy_hits"], "sample_size": summary["sample_size"],
            "accuracy_pct_with_policy": summary["accuracy_pct"]}


@router.post("/tenants/{tenant_id}/replay")
def replay(tenant_id: str, body: ReplayBody, p: Principal = Depends(principal),
           session: Session = Depends(get_session)) -> dict:
    require(p, "fde")
    t = _tenant(session, tenant_id)
    summary = run_replay(session, t.id, size=max(1, min(body.size, 200)), note=body.note)
    t.rollout_stage = max(t.rollout_stage, 4)
    session.commit()
    return summary


@router.post("/tenants/{tenant_id}/doc-gaps", status_code=201)
def file_doc_gap(tenant_id: str, body: DocGapBody, p: Principal = Depends(principal),
                 session: Session = Depends(get_session)) -> dict:
    require(p, "fde")
    gap = DocGap(tenant_id=_tenant(session, tenant_id).id, product=body.product, description=body.description)
    session.add(gap)
    session.commit()
    return {"id": gap.id}


@router.post("/tenants/{tenant_id}/autonomy/request")
def request_step_up(tenant_id: str, body: StepUpBody, p: Principal = Depends(principal),
                    session: Session = Depends(get_session)) -> dict:
    require(p, "fde")
    ws = workspace(tenant_id, p, session)
    gate = hitl.gate_status(session)
    per_type = gate["per_type"].get(body.ticket_type, {})
    if not ws["accuracy_gate"]["step_up_enabled"] or not per_type.get("eligible_for_step_up"):
        raise HTTPException(409, "Autonomy step-up stays locked: accuracy is below 95% over 200 reviews")
    t = _tenant(session, tenant_id)
    t.autonomy_unlocked_types = sorted({*t.autonomy_unlocked_types, body.ticket_type})
    t.rollout_stage = 5
    session.commit()
    return {"autonomy_unlocked_types": t.autonomy_unlocked_types}
