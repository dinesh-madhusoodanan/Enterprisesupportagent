"""100% human-in-the-loop gate, accuracy census and customer delivery (R-7, R-8, D-2, Q-3).

Accuracy (Q-3): a review counts as accurate when the draft is approved unchanged, or sent after edits
with text similarity >= 0.90. Both the exact-approval rate and the similarity-based rate are stored.
Reject counts as inaccurate. Escalations are excluded from the accuracy census.

Autonomy: while global accuracy < 95% or fewer than 200 reviews exist, every delivery requires a human
approval record. Only after that may an FDE request step-up for a ticket type that itself clears 95%.
"""

from __future__ import annotations

import copy
import difflib
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import telemetry
from app.config import settings
from app.models import Draft, Incident, ReviewAction, Tenant, Ticket
from app.services.crm_adapter import crm
from app.services.drafting import SECTION_LABELS, render_text
from app.services.pipeline import recheck_draft

PUBLIC_REVIEWER_LABEL = "Reviewed by a Microsoft Support Specialist"


class GateError(Exception):
    """Raised when an action would bypass the HITL gate or a blocking flag."""


# ---------------- census ----------------

def _is_accurate(r: ReviewAction) -> bool:
    if r.action == "approve":
        return r.text_similarity >= 0.999
    if r.action == "edit":
        return r.text_similarity >= settings.similarity_accept
    return False


def census(
    session: Session, ticket_type: str | None = None, cohort: str | None = None, tenant_id: str | None = None
) -> dict:
    q = select(ReviewAction).where(ReviewAction.action.in_(["approve", "edit", "reject"]))
    if ticket_type:
        q = q.where(ReviewAction.ticket_type == ticket_type)
    if cohort:
        q = q.where(ReviewAction.cohort == cohort)
    if tenant_id:
        q = q.where(ReviewAction.tenant_id == tenant_id)
    rows = session.scalars(q).all()
    n = len(rows)
    accurate = sum(1 for r in rows if _is_accurate(r))
    exact = sum(1 for r in rows if r.action == "approve" and r.text_similarity >= 0.999)
    return {
        "reviews": n,
        "accuracy_pct": round(100 * accurate / n, 1) if n else 0.0,
        "approval_without_edit_pct": round(100 * exact / n, 1) if n else 0.0,
        "avg_handle_time_sec": round(sum(r.handle_time_sec for r in rows) / n, 1) if n else 0.0,
    }


def gate_status(session: Session) -> dict:
    g = census(session)
    unlocked = g["accuracy_pct"] >= settings.accuracy_lock_pct and g["reviews"] >= settings.accuracy_lock_min_reviews
    types = sorted({r for (r,) in session.execute(select(ReviewAction.ticket_type).distinct())})
    per_type = {t: census(session, ticket_type=t) for t in types}
    return {
        **g,
        "lock_pct": settings.accuracy_lock_pct,
        "lock_min_reviews": settings.accuracy_lock_min_reviews,
        "global_unlocked": unlocked,
        "banner": (
            "Human approval required on every response — Rolling accuracy: "
            f"{g['accuracy_pct']:.1f}% over {g['reviews']} reviews "
            f"(Lock: {settings.accuracy_lock_pct:.0f}% over {settings.accuracy_lock_min_reviews})"
        ),
        "per_type": {
            t: {**c, "eligible_for_step_up": unlocked and c["accuracy_pct"] >= settings.accuracy_lock_pct}
            for t, c in per_type.items()
        },
    }


def autonomy_allowed(session: Session, ticket: Ticket) -> bool:
    gate = gate_status(session)
    if not gate["global_unlocked"]:
        return False
    t = gate["per_type"].get(ticket.product)
    tenant = session.get(Tenant, ticket.tenant_id)
    return bool(
        t and t["eligible_for_step_up"] and tenant and ticket.product in (tenant.autonomy_unlocked_types or [])
    )


# ---------------- approval blockers ----------------

def open_blockers(draft: Draft) -> list[str]:
    blockers = [f["message"] for f in draft.guardrail_flags or [] if not f.get("resolved")]
    tone = draft.tone_scores or {}
    if tone and tone.get("mean", 0) < settings.tone_threshold:
        blockers.append(f"Tone mean {tone.get('mean')} is below {settings.tone_threshold}")
    if tone and not draft.rubric_pass:
        blockers.extend(tone.get("rubric", {}).get("failures", []))
    if draft.status != "pending_review":
        blockers.append(f"Draft is {draft.status}")
    return blockers


GROUNDING_KINDS = ("unsupported_command", "uncited_claim", "unsupported_link", "unfaithful_claim")


def grounded_claims(draft: Draft) -> tuple[int, int]:
    """(grounded, total) claims: the assessment plus each recommended step."""
    steps = (draft.sections or {}).get("steps", [])
    if not steps and not (draft.sections or {}).get("assessment"):
        return 0, 0
    open_flags = [f for f in draft.guardrail_flags or [] if not f.get("resolved") and f["kind"] in GROUNDING_KINDS]
    bad_steps = {f.get("step_id") for f in open_flags if f.get("step_id")}
    bad_assessment = any(f.get("section") == "assessment" for f in open_flags)
    total = len(steps) + 1
    grounded = total - len([s for s in steps if s["id"] in bad_steps]) - int(bad_assessment)
    return grounded, total


def similarity(a: dict, b: dict) -> float:
    return round(difflib.SequenceMatcher(None, render_text(a), render_text(b)).ratio(), 4)


# ---------------- engineer edits ----------------

def resolve_flag(session: Session, draft: Draft, flag_id: str, mode: str) -> Draft:
    """mode: use_alternative | remove_step"""
    flag = next((f for f in draft.guardrail_flags if f["id"] == flag_id), None)
    if not flag:
        raise GateError("flag not found")
    sections = copy.deepcopy(draft.sections)
    steps = sections.get("steps", [])
    idx = next((i for i, s in enumerate(steps) if s["id"] == flag.get("step_id")), None)
    if mode == "use_alternative":
        if idx is None or not flag.get("alternative"):
            raise GateError("no grounded alternative for this flag")
        steps[idx] = {**steps[idx], "text": flag["alternative"]["text"],
                      "citations": flag["alternative"]["citations"]}
    elif mode == "remove_step":
        if idx is None:
            raise GateError("flag is not attached to a step")
        steps.pop(idx)
    else:
        raise GateError("unknown resolution mode")
    sections["steps"] = steps
    draft.sections = sections
    return recheck_draft(session, draft)


def edit_sections(session: Session, draft: Draft, new_sections: dict) -> Draft:
    allowed = set(SECTION_LABELS) | {"turn2_checklist"}
    merged = copy.deepcopy(draft.sections)
    for k, v in new_sections.items():
        if k in allowed:
            merged[k] = v
    draft.sections = merged
    return recheck_draft(session, draft)


# ---------------- review + delivery ----------------

def review(
    session: Session, draft: Draft, *, action: str, reviewer_id: str, edit_reason: str | None = None,
    handle_time_sec: int = 0,
) -> ReviewAction:
    ticket = draft.ticket
    if action not in ("approve", "reject"):
        raise GateError("action must be approve or reject (escalate has its own endpoint)")
    sim = similarity(draft.original_sections, draft.sections)
    edited = sim < 0.999
    if action == "approve":
        blockers = open_blockers(draft)
        if blockers:
            raise GateError("Approve & Send is disabled: " + "; ".join(blockers))
        if edited and not (edit_reason and edit_reason.strip()):
            raise GateError("An edit reason is required when the draft was changed")
    with telemetry.stage_span("hitl.review", ticket, action=action, edited=edited, similarity=sim) as _:
        record = ReviewAction(
            draft_id=draft.id, tenant_id=ticket.tenant_id, ticket_type=ticket.product, cohort=ticket.cohort,
            reviewer_id=reviewer_id, action=("edit" if (action == "approve" and edited) else action),
            edit_reason=edit_reason, text_similarity=sim if action == "approve" else 0.0,
            handle_time_sec=handle_time_sec,
        )
        session.add(record)
        telemetry.review_actions.add(1, {**telemetry.metric_attrs(ticket), "action": record.action})
        telemetry.handle_time.record(handle_time_sec, telemetry.metric_attrs(ticket))
        if action == "reject":
            draft.status = "rejected"
            ticket.status = "under_review"
            session.flush()
            return record
        draft.status = "approved"
        session.flush()
    deliver(session, draft, approval=record)
    return record


def deliver(session: Session, draft: Draft, approval: ReviewAction | None) -> None:
    """The only path that makes a reply visible on /support/ticket/:id."""
    ticket = draft.ticket
    if approval is None and not autonomy_allowed(session, ticket):
        raise GateError("Customer delivery requires a human approval record while the accuracy lock is active")
    if approval is not None and approval.draft_id != draft.id:
        raise GateError("approval record does not belong to this draft")
    with telemetry.stage_span("response.deliver", ticket, autonomous=approval is None):
        tenant = session.get(Tenant, ticket.tenant_id)
        ticket.delivered_response = customer_response(draft, tenant)
        ticket.status = "awaiting_customer"
        ticket.turn_count += 1
        wait = (datetime.now(UTC) - _aware(draft.created_at)).total_seconds()
        telemetry.review_wait.record(wait, telemetry.metric_attrs(ticket))
        crm.sync_status(ticket.crm_ticket_id, "awaiting_customer", "approved reply delivered")
    session.flush()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def customer_response(draft: Draft, tenant: Tenant | None) -> dict:
    """Only customer-safe fields: no reviewer identity, internal notes, flags, hypotheses, or other tenants."""
    s = draft.sections
    used = sorted({c for st in s.get("steps", []) for c in st.get("citations", [])}
                  | {int(x) for x in re.findall(r"\[(\d+)\]", s.get("assessment", ""))})
    sources = [
        {"n": c["n"], "title": c["title"], "url": c.get("url") if c["scope"] == "global" else None,
         "attribution": (f"{c['repo']} ({c['license']})" if c["scope"] == "global" else "Your organization's runbook"),
         "version": c.get("version")}
        for c in draft.citations if c["n"] in used
    ]
    return {
        "sections": [
            {"key": "acknowledgment", "label": "Acknowledgment", "text": s.get("acknowledgment", "")},
            {"key": "assessment", "label": "Assessment", "text": s.get("assessment", "")},
            {"key": "steps", "label": "Recommended steps",
             "steps": [{"text": st["text"], "citations": st.get("citations", [])} for st in s.get("steps", [])]},
            {"key": "verification", "label": "Verification and next", "text": s.get("verification", "")},
        ],
        "turn2_checklist": s.get("turn2_checklist", []),
        "incident_statement": draft.incident_statement,
        "sources": sources,
        "reviewed_by": PUBLIC_REVIEWER_LABEL,
        "ai_disclosure": bool(tenant.ai_disclosure_enabled) if tenant else True,
        "delivered_at": datetime.now(UTC).isoformat(),
    }


# ---------------- customer view ----------------

CUSTOMER_STATUS = {
    "received": ("Received", 1),
    "diagnosing": ("Diagnosed", 2),
    "under_review": ("Under Specialist Review", 3),
    "security_review": ("Under Specialist Review", 3),
    "escalation_pending": ("Under Specialist Review", 3),
    "escalated": ("Under Specialist Review", 3),
    "draft_failed": ("Under Specialist Review", 3),
    "awaiting_customer": ("Your Turn", 4),
    "closed": ("Resolved", 5),
}


def customer_view(session: Session, ticket: Ticket) -> dict:
    label, step = CUSTOMER_STATUS.get(ticket.status, ("Under Specialist Review", 3))
    tenant = session.get(Tenant, ticket.tenant_id)
    advisories = []
    for inc in session.scalars(select(Incident).where(Incident.status == "active")).all():
        if inc.statement_approved and (ticket.id in inc.linked_ticket_ids or (
            tenant and inc.region and ticket.region == inc.region
        )):
            advisories.append({"title": "Service Health Advisory", "text": inc.customer_statement,
                               "next_update_at": inc.next_update_at.isoformat() if inc.next_update_at else None})
    p = ticket.raw_payload_redacted or {}
    return {
        "id": ticket.id,
        "case_number": ticket.crm_ticket_id,
        "title": ticket.title,
        "product": ticket.product,
        "severity": ticket.severity,
        "status": label,
        "progress_step": step,
        "progress_steps": ["Received", "Diagnosed", "Under Specialist Review", "Your Turn", "Resolved"],
        "expected_wait_minutes": settings.expected_review_wait_min if step == 3 else None,
        "security_notice": (
            "We hid a secret before it was stored. Support never needs secrets. Rotate it now."
            if ticket.security_flag else None
        ),
        "description": p.get("description", ""),
        "region": ticket.region,
        "response": ticket.delivered_response if ticket.status in ("awaiting_customer", "closed") else None,
        "advisories": advisories,
        "turn_count": ticket.turn_count,
        "messages": [{"text": m.get("text"), "at": m.get("at")} for m in ticket.customer_messages or []],
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
    }
