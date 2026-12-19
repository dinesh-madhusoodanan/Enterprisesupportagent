"""The 7-stage agent pipeline: ingest -> synthesize -> Sev-A check -> hybrid RAG -> draft -> guardrails
-> tone eval. Ingest happens in ``ingest.ingest_ticket``; this module runs the rest for a ticket.

Failure contract (Quality bar "Data safety"): any exception leaves the ticket in ``draft_failed`` with
the failing stage recorded, writes nothing customer-visible and does not touch the CRM status.
"""

from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import telemetry
from app.models import Draft, TenantGuardrail, Ticket
from app.services import severity as sev
from app.services.crm_adapter import crm
from app.services.drafting import generate_draft, validate_draft_format
from app.services.guardrails import run_guardrails
from app.services.ingest import synthesize_context, ticket_text
from app.services.llm_gateway import CostLedger
from app.services.rag import Retrieved, retrieve
from app.services.tone import evaluate_tone


class StageError(RuntimeError):
    def __init__(self, stage: str, cause: Exception) -> None:
        super().__init__(f"{stage}: {cause}")
        self.stage = stage


def tenant_patterns(session: Session, tenant_id: str) -> list[tuple[str, str]]:
    rows = session.scalars(
        select(TenantGuardrail).where(
            TenantGuardrail.tenant_id == tenant_id, TenantGuardrail.rule_type == "forbidden_pattern"
        )
    ).all()
    return [(r.id, r.pattern_or_prompt) for r in rows]


def retrieval_query(ticket: Ticket, synthesis: dict) -> str:
    q = f"{ticket.product} {' '.join(synthesis.get('error_codes', []))} {ticket_text(ticket)}"
    if ticket.security_flag:
        q += " exposed client secret rotate revoke sessions"
    return q


def findings_summary(ticket: Ticket, synthesis: dict, decision: sev.SeverityDecision) -> str:
    codes = ", ".join(synthesis.get("error_codes") or []) or "no error code supplied"
    return (
        f"Reclassified {ticket.original_severity} -> SevA ({decision.category}). "
        f"Signals: {'; '.join(decision.reasons)}. Product: {ticket.product}. Region: {ticket.region or 'unknown'}. "
        f"Error codes: {codes}. Customer impact: {synthesis.get('business_impact') or 'not stated'}. "
        "Standard troubleshooting skipped; recommend ICM escalation."
    )


def citations_for(passages: list[Retrieved]) -> list[dict]:
    return [p.citation(i) for i, p in enumerate(passages, start=1)]


def process_ticket(
    session: Session, ticket: Ticket, *, inject_steps: list[dict] | None = None, force_standard: bool = False
) -> Draft:
    """Run stages 2-7 and persist a new draft version. ``inject_steps`` exists only for seeded demo
    fixtures that need a known-bad step (e.g. the S-3 unsupported PowerShell parameter).
    ``force_standard`` skips the Sev-A branch, used after an ICM owner marks a false escalation."""
    started = time.perf_counter()
    ledger = CostLedger()
    for d in ticket.drafts:
        if d.status in ("pending_review", "failed", "escalation_pending"):
            d.status = "superseded"
    version = max((d.version for d in ticket.drafts), default=0) + 1
    draft = Draft(ticket=ticket, version=version, status="pending_review")
    stage = "context.synthesize"
    if ticket.status not in ("security_review",):
        ticket.status = "diagnosing"
    try:
        with telemetry.stage_span("context.synthesize", ticket) as span:
            synthesis = synthesize_context(session, ticket)
            decision = sev.assess(
                ticket_text(ticket), current=ticket.severity,
                service_down_for_everyone=ticket.service_down_for_everyone,
            )
            span.set_attribute("missing_fields", len(synthesis["missing_fields"]))
            span.set_attribute("sev_a_detected", decision.escalate)
        draft.synthesis = synthesis
        draft.missing_fields = synthesis["missing_fields"]

        if decision.escalate and not ticket.incident_id and not force_standard:
            # Sev-A path: bypass standard troubleshooting, pre-fill findings, hand to ICM.
            ticket.severity = "SevA"
            synthesis["severity_reclassified"] = {
                "from": ticket.original_severity, "to": "SevA", "category": decision.category,
                "reasons": decision.reasons,
            }
            synthesis["findings_summary"] = findings_summary(ticket, synthesis, decision)
            draft.synthesis = dict(synthesis)
            draft.status = "escalation_pending"
            ticket.status = "escalation_pending"
            draft.latency_ms = round((time.perf_counter() - started) * 1000, 1)
            session.add(draft)
            session.flush()
            return draft

        stage = "rca.hypotheses"
        with telemetry.stage_span("rca.hypotheses", ticket) as span:
            passages = retrieve(
                session, retrieval_query(ticket, synthesis), tenant_id=ticket.tenant_id, product=ticket.product
            )
            span.set_attribute("passages", len(passages))
            span.set_attribute("tenant_passages", sum(1 for p in passages if p.tenant_id))

        stage = "draft.generate"
        with telemetry.stage_span("draft.generate", ticket):
            sections, hypotheses = generate_draft(synthesis, passages, ledger)
            if inject_steps:
                sections["steps"] = sections["steps"][:1] + inject_steps + sections["steps"][1:]
        draft.sections = sections
        draft.original_sections = sections
        draft.hypotheses = hypotheses

        stage = "grounding.cite"
        with telemetry.stage_span("grounding.cite", ticket) as span:
            draft.citations = citations_for(passages)
            fmt_errors = validate_draft_format(sections, hypotheses)
            span.set_attribute("citations", len(draft.citations))
            span.set_attribute("format_errors", len(fmt_errors))
            if any(e.startswith("missing section") for e in fmt_errors) and not passages:
                raise ValueError("no grounding passages retrieved; cannot draft")
        draft.synthesis = {**synthesis, "format_errors": fmt_errors}

        stage = "guardrail.check"
        with telemetry.stage_span("guardrail.check", ticket) as span:
            flags = run_guardrails(
                sections, passages, tenant_patterns=tenant_patterns(session, ticket.tenant_id), ledger=ledger
            )
            for e in fmt_errors:
                if e.startswith("step without citation"):
                    continue  # already flagged per step by the guardrail
                flags.append({"id": f"g{len(flags) + 1}", "section": "format", "step_id": None,
                              "kind": "format", "message": e, "original": "", "alternative": None,
                              "resolved": False})
            draft.guardrail_flags = flags
            draft.faithfulness_pass = not any(
                f["kind"] in ("unsupported_command", "uncited_claim", "unsupported_link", "unfaithful_claim")
                for f in flags
            )
            span.set_attribute("flags", len(flags))
            span.set_attribute("faithfulness_pass", draft.faithfulness_pass)
            attrs = telemetry.metric_attrs(ticket)
            telemetry.faithfulness_checks.add(1, {**attrs, "pass": draft.faithfulness_pass})
            if flags:
                telemetry.guardrail_blocks.add(len(flags), attrs)

        stage = "tone.evaluate"
        with telemetry.stage_span("tone.evaluate", ticket) as span:
            tone = evaluate_tone(sections, ledger)
            draft.tone_scores = tone
            draft.rubric_pass = tone["rubric"]["pass"]
            span.set_attribute("tone_mean", tone["mean"])
            span.set_attribute("rubric_pass", draft.rubric_pass)
            telemetry.tone_mean.record(tone["mean"], telemetry.metric_attrs(ticket))
            if not draft.rubric_pass:
                telemetry.rubric_failures.add(1, telemetry.metric_attrs(ticket))

        if ticket.status != "security_review":
            ticket.status = "under_review"
        crm.sync_status(ticket.crm_ticket_id, "under_review", "AI draft awaiting specialist review")
    except Exception as exc:  # noqa: BLE001 - failure must never leak a partial draft
        draft.status = "failed"
        draft.failed_stage = stage
        draft.sections = {}
        draft.guardrail_flags = []
        ticket.status = "draft_failed"
        draft.latency_ms = round((time.perf_counter() - started) * 1000, 1)
        session.add(draft)
        session.flush()
        raise StageError(stage, exc) from exc

    draft.cost_usd = ledger.cost_usd
    draft.latency_ms = round((time.perf_counter() - started) * 1000, 1)
    telemetry.draft_latency.record(draft.latency_ms, telemetry.metric_attrs(ticket))
    telemetry.cost_per_ticket.record(draft.cost_usd, telemetry.metric_attrs(ticket))
    session.add(draft)
    session.flush()
    return draft


def safe_process(session: Session, ticket: Ticket, **kw) -> Draft | None:  # type: ignore[no-untyped-def]
    try:
        return process_ticket(session, ticket, **kw)
    except StageError:
        return None


def recheck_draft(session: Session, draft: Draft) -> Draft:
    """Re-run guardrails and tone after an engineer edit. Passages are rebuilt from stored citations."""
    ticket = draft.ticket
    passages = [
        Retrieved(
            chunk_id=c["chunk_id"], source_id="", tenant_id=ticket.tenant_id if c["scope"] == "tenant" else None,
            repo_or_name=c["repo"], doc_path=c["path"], section=c["section"], version_stamp=c["version"],
            license=c["license"], title=c["title"], url=c.get("url"), content=_chunk_content(session, c["chunk_id"]),
            score=1.0,
        )
        for c in draft.citations
    ]
    with telemetry.stage_span("guardrail.check", ticket, recheck=True):
        draft.guardrail_flags = run_guardrails(
            draft.sections, passages, tenant_patterns=tenant_patterns(session, ticket.tenant_id)
        )
        draft.faithfulness_pass = not any(
            f["kind"] in ("unsupported_command", "uncited_claim", "unsupported_link", "unfaithful_claim")
            for f in draft.guardrail_flags
        )
    with telemetry.stage_span("tone.evaluate", ticket, recheck=True):
        draft.tone_scores = evaluate_tone(draft.sections)
        draft.rubric_pass = draft.tone_scores["rubric"]["pass"]
    session.flush()
    return draft


def _chunk_content(session: Session, chunk_id: str) -> str:
    from app.models import Chunk

    c = session.get(Chunk, chunk_id)
    return c.content if c else ""
