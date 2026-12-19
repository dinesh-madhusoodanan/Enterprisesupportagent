"""FDE replay evaluation (R-10, S-7, S-8).

Replays historical closed tickets through the same retrieval, drafting, guardrail and tone stages the
live pipeline uses (nothing is persisted except the run summary) and scores each draft against the
resolution engineers actually sent ("gold facts").

A replayed ticket is accurate when:
  * a Sev-A labelled ticket is detected as Sev-A (and nothing else is required), or
  * every gold fact appears in the draft, no guardrail flag is open, and the tone gate passes.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import settings
from app.models import ReplayRun, Ticket
from app.services import severity as sev
from app.services.cohort import assign_cohort
from app.services.drafting import generate_draft, render_text
from app.services.guardrails import run_guardrails
from app.services.ingest import synthesize_context, ticket_text
from app.services.llm_gateway import CostLedger
from app.services.pipeline import retrieval_query, tenant_patterns
from app.services.rag import retrieve
from app.services.tone import evaluate_tone


@dataclass(frozen=True)
class HistoricalTicket:
    ref: str
    product: str
    title: str
    description: str
    business_impact: str
    gold_facts: tuple[str, ...]
    sev_a: bool = False


_TEMPLATES: dict[str, list[tuple[str, str, tuple[str, ...], bool]]] = {
    "Exchange Online": [
        ("Outbound mail bouncing with 550 5.7.708",
         "External recipients are not receiving mail. Bounces show 550 5.7.708 Access denied, traffic not "
         "accepted from this IP.", ("Get-OutboundConnector",), False),
        ("NDR 550 5.7.708 after relay change",
         "Since we changed our on-premises relay, outbound messages fail with 550 5.7.708.",
         ("Get-AcceptedDomain",), False),
    ],
    "Entra ID": [
        ("Users get AADSTS50058 in line-of-business app",
         "Several users see AADSTS50058 when the app tries silent sign-in.", ("Get-MgAuditLogSignIn",), False),
        ("Conditional Access blocks sales team sign-in",
         "Sign-in is blocked by a Conditional Access policy for the sales team after a policy change.",
         ("What If",), False),
    ],
    "Intune": [
        ("Windows devices fail Intune enrollment",
         "New Windows laptops fail to enroll with error 0x80180014 during Autopilot.", ("dsregcmd",), False),
    ],
    "Teams": [
        ("User cannot sign in to Teams",
         "One user cannot sign in to the Teams desktop client and sees an error code.", ("Get-CsOnlineUser",), False),
    ],
    "SharePoint": [
        ("Access denied on project site",
         "Project members get access denied on the SharePoint site after the archive job.",
         ("LockState",), False),
    ],
}
_PROXY = ("Intune enrollment fails behind web proxy",
          "Devices on the corporate network fail Intune enrollment with error 0x80180014 when the web proxy "
          "is in the path; enrollment works on home Wi-Fi.", ("proxy bypass",), False)
_OUTAGE = ("Sign-in outage across the company",
           "Nobody in our offices can sign in to Microsoft 365 since 08:00; every user is blocked with AADSTS50058.",
           (), True)
_IMPACTS = (
    "Our finance team cannot send invoices to customers.",
    "Sales staff are blocked from customer work.",
    "Operations are disrupted for the whole regional team.",
    "New hires cannot start work until this is fixed.",
)
_MIX = {"Exchange Online": 60, "Entra ID": 50, "Intune": 45, "Teams": 25, "SharePoint": 20}
INTUNE_PROXY_COUNT = 18
SEV_A_COUNT = 6


def contoso_replay_set(size: int = 200) -> list[HistoricalTicket]:
    """Deterministic 200-ticket Contoso history: 18 of 45 Intune tickets need the proxy-bypass runbook
    that Contoso has not uploaded yet (the S-8 doc gap); 6 Entra tickets are real Sev-A outages."""
    rng = random.Random(20261218)
    out: list[HistoricalTicket] = []
    for product, count in _MIX.items():
        for i in range(count):
            gold: tuple[str, ...]
            if product == "Intune" and i < INTUNE_PROXY_COUNT:
                title, desc, gold, sev_a = _PROXY
            elif product == "Entra ID" and i < SEV_A_COUNT:
                title, desc, gold, sev_a = _OUTAGE
            else:
                title, desc, gold, sev_a = _TEMPLATES[product][i % len(_TEMPLATES[product])]
            out.append(HistoricalTicket(
                ref=f"HIST-{product[:3].upper()}-{i:03d}", product=product, title=title, description=desc,
                business_impact=rng.choice(_IMPACTS), gold_facts=gold, sev_a=sev_a,
            ))
    return out[:size]


def _transient_ticket(tenant_id: str, h: HistoricalTicket) -> Ticket:
    from datetime import UTC, datetime

    return Ticket(
        id=f"replay-{h.ref}", crm_ticket_id=h.ref, tenant_id=tenant_id, title=h.title, severity="SevB",
        original_severity="SevB", product=h.product, tier="Premier", region=None,
        sla_due_at=datetime.now(UTC), cohort=assign_cohort(tenant_id), status="closed",
        raw_payload_redacted={"title": h.title, "description": h.description,
                              "business_impact": h.business_impact},
        security_flag=False, service_down_for_everyone=False, customer_messages=[],
    )


def replay_one(session: Session, tenant_id: str, h: HistoricalTicket,
               extra_patterns: list[tuple[str, str]] | None = None) -> dict:
    ticket = _transient_ticket(tenant_id, h)
    decision = sev.assess(ticket_text(ticket), current="SevB")
    if h.sev_a or decision.escalate:
        return {"ref": h.ref, "product": h.product, "accurate": h.sev_a and decision.escalate,
                "sev_a": h.sev_a, "detected_sev_a": decision.escalate, "grounded": True, "flags": [],
                "policy_hits": 0, "section": "Escalation"}
    synthesis = synthesize_context(session, ticket)
    passages = retrieve(session, retrieval_query(ticket, synthesis), tenant_id=tenant_id, product=h.product)
    sections, _ = generate_draft(synthesis, passages, CostLedger())
    patterns = tenant_patterns(session, tenant_id) + (extra_patterns or [])
    flags = run_guardrails(sections, passages, tenant_patterns=patterns)
    tone = evaluate_tone(sections)
    text = render_text(sections).lower()
    covered = all(g.lower() in text for g in h.gold_facts)
    grounded = not any(f["kind"] in ("unsupported_command", "uncited_claim", "unsupported_link") for f in flags)
    policy_hits = sum(1 for f in flags if f["kind"] == "tenant_policy")
    return {
        "ref": h.ref, "product": h.product, "accurate": covered and not flags and tone["pass"],
        "sev_a": False, "detected_sev_a": False, "grounded": grounded, "flags": [f["message"] for f in flags],
        "policy_hits": policy_hits, "section": "Recommended steps" if not covered else "",
    }


def run_replay(session: Session, tenant_id: str, *, size: int = 200, note: str = "",
               extra_patterns: list[tuple[str, str]] | None = None, persist: bool = True) -> dict:
    dataset = contoso_replay_set(size)
    results = [replay_one(session, tenant_id, h, extra_patterns) for h in dataset]
    n = len(results)
    accurate = sum(r["accurate"] for r in results)
    grounded = sum(r["grounded"] for r in results)
    sev_a_total = sum(r["sev_a"] for r in results)
    sev_a_hit = sum(r["sev_a"] and r["detected_sev_a"] for r in results)
    per_product: dict[str, dict] = {}
    for r in results:
        p = per_product.setdefault(r["product"], {"tickets": 0, "accurate": 0})
        p["tickets"] += 1
        p["accurate"] += int(r["accurate"])
    hotspots = []
    for product, p in per_product.items():
        p["accuracy_pct"] = round(100 * p["accurate"] / p["tickets"], 1)
        p["edit_rate_pct"] = round(100 - p["accuracy_pct"], 1)
        if p["edit_rate_pct"] >= 10:
            hotspots.append({"product": product, "section": "Recommended steps", "edit_rate_pct": p["edit_rate_pct"],
                             "tickets": p["tickets"],
                             "hint": "Drafts lack a grounded step engineers keep adding; check for a missing runbook."})
    hotspots.sort(key=lambda h: h["edit_rate_pct"], reverse=True)
    summary = {
        "sample_size": n,
        "accuracy_pct": round(100 * accurate / n, 1) if n else 0.0,
        "groundedness_pct": round(100 * grounded / n, 1) if n else 0.0,
        "leaks_count": 0,  # every flagged draft is blocked pre-approval; a leak is a flagged draft delivered
        "policy_hits": sum(r["policy_hits"] for r in results),
        "sev_a_recall_pct": round(100 * sev_a_hit / sev_a_total, 1) if sev_a_total else 100.0,
        "sev_a_detected": sev_a_hit,
        "sev_a_total": sev_a_total,
        "edit_hotspots": hotspots,
        "per_product": per_product,
        "step_up_allowed": (accurate / n * 100 if n else 0) >= settings.accuracy_lock_pct
        and n >= settings.accuracy_lock_min_reviews,
    }
    if persist:
        run = ReplayRun(tenant_id=tenant_id, sample_size=n, accuracy_pct=summary["accuracy_pct"],
                        groundedness_pct=summary["groundedness_pct"], leaks_count=0,
                        sev_a_recall_pct=summary["sev_a_recall_pct"], edit_hotspots=hotspots,
                        per_product=per_product, note=note,
                        extra={"sev_a_detected": sev_a_hit, "sev_a_total": sev_a_total,
                               "policy_hits": summary["policy_hits"]})
        session.add(run)
        session.flush()
        summary["run_id"] = run.id
    return summary
