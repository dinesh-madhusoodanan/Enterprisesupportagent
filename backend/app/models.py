"""Relational entities from PRD section 8. Every tenant-owned row carries tenant_id for strict isolation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

EMBEDDING_DIM = 1536

# JSON everywhere for portability; pgvector's vector(1536) on PostgreSQL.
EmbeddingType = JSON().with_variant(Vector(EMBEDDING_DIM), "postgresql")


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    region_boundary: Mapped[str] = mapped_column(String(64), default="EU")
    ai_disclosure_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    autonomy_unlocked_types: Mapped[list] = mapped_column(JSON, default=list)
    rollout_stage: Mapped[int] = mapped_column(Integer, default=1)  # 1..5 FDE stepper


class Ticket(Base):
    __tablename__ = "tickets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    crm_ticket_id: Mapped[str] = mapped_column(String(64))
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    severity: Mapped[str] = mapped_column(String(8), default="SevB")  # SevA|SevB|SevC
    original_severity: Mapped[str] = mapped_column(String(8), default="SevB")
    product: Mapped[str] = mapped_column(String(64))
    tier: Mapped[str] = mapped_column(String(32), default="Premier")
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sla_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cohort: Mapped[str] = mapped_column(String(1))
    # received | diagnosing | under_review | security_review | escalated | awaiting_customer
    # | closed | draft_failed
    status: Mapped[str] = mapped_column(String(32), default="received")
    turn_count: Mapped[int] = mapped_column(Integer, default=0)
    raw_payload_redacted: Mapped[dict] = mapped_column(JSON)
    security_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    service_down_for_everyone: Mapped[bool] = mapped_column(Boolean, default=False)
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    delivered_response: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    customer_messages: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    drafts: Mapped[list[Draft]] = relationship(back_populates="ticket", order_by="Draft.version")


class Draft(Base):
    __tablename__ = "drafts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    synthesis: Mapped[dict] = mapped_column(JSON, default=dict)
    missing_fields: Mapped[list] = mapped_column(JSON, default=list)
    hypotheses: Mapped[list] = mapped_column(JSON, default=list)
    sections: Mapped[dict] = mapped_column(JSON, default=dict)
    original_sections: Mapped[dict] = mapped_column(JSON, default=dict)
    citations: Mapped[list] = mapped_column(JSON, default=list)
    guardrail_flags: Mapped[list] = mapped_column(JSON, default=list)
    tone_scores: Mapped[dict] = mapped_column(JSON, default=dict)
    rubric_pass: Mapped[bool] = mapped_column(Boolean, default=False)
    faithfulness_pass: Mapped[bool] = mapped_column(Boolean, default=False)
    # pending_review | approved | rejected | escalated | superseded | failed
    status: Mapped[str] = mapped_column(String(32), default="pending_review")
    failed_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    incident_statement: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ticket: Mapped[Ticket] = relationship(back_populates="drafts")


class ReviewAction(Base):
    __tablename__ = "review_actions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    draft_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    tenant_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    ticket_type: Mapped[str] = mapped_column(String(64))  # product, the per-type autonomy unit
    cohort: Mapped[str] = mapped_column(String(1), default="A")
    reviewer_id: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(16))  # approve|edit|reject|escalate
    edit_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    text_similarity: Mapped[float] = mapped_column(Float, default=1.0)
    handle_time_sec: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    severity: Mapped[str] = mapped_column(String(8), default="SevA")
    title: Mapped[str] = mapped_column(String(300))
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    common_signal: Mapped[str] = mapped_column(String(128))
    findings: Mapped[dict] = mapped_column(JSON, default=dict)
    customer_statement: Mapped[str] = mapped_column(Text, default="")
    statement_check: Mapped[dict] = mapped_column(JSON, default=dict)
    statement_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    next_update_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    false_escalation: Mapped[bool] = mapped_column(Boolean, default=False)
    false_escalation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    linked_ticket_ids: Mapped[list] = mapped_column(JSON, default=list)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    handoff_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active|mitigated|returned


class GroundingSource(Base):
    __tablename__ = "grounding_sources"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    repo_or_name: Mapped[str] = mapped_column(String(200))
    doc_path: Mapped[str] = mapped_column(String(300))
    version_stamp: Mapped[str] = mapped_column(String(64))
    license: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(300))
    product: Mapped[str] = mapped_column(String(64), default="General")
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(ForeignKey("grounding_sources.id"), index=True)
    tenant_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    section: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list] = mapped_column(EmbeddingType)

    source: Mapped[GroundingSource] = relationship()


class TenantGuardrail(Base):
    __tablename__ = "tenant_guardrails"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    rule_type: Mapped[str] = mapped_column(String(32))  # forbidden_pattern | required_phrase
    pattern_or_prompt: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReplayRun(Base):
    __tablename__ = "replay_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    sample_size: Mapped[int] = mapped_column(Integer)
    accuracy_pct: Mapped[float] = mapped_column(Float)
    groundedness_pct: Mapped[float] = mapped_column(Float)
    leaks_count: Mapped[int] = mapped_column(Integer)
    sev_a_recall_pct: Mapped[float] = mapped_column(Float, default=100.0)
    edit_hotspots: Mapped[list] = mapped_column(JSON, default=list)
    per_product: Mapped[dict] = mapped_column(JSON, default=dict)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)  # sev-A counts, policy hits
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DocGap(Base):
    __tablename__ = "doc_gaps"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), index=True)
    product: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EscalationOutcome(Base):
    """One row per escalation decision; feeds escalation precision/recall (R-9, S-6)."""

    __tablename__ = "escalation_outcomes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ticket_id: Mapped[str] = mapped_column(String(36), index=True)
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    cohort: Mapped[str] = mapped_column(String(1), default="A")
    auto_detected: Mapped[bool] = mapped_column(Boolean, default=True)
    false_escalation: Mapped[bool] = mapped_column(Boolean, default=False)
    handoff_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
