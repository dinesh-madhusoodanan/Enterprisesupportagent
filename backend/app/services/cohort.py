"""Stable A/B/C cohort assignment (R-11). Deterministic on tenant_id so a tenant never changes cohort."""

from __future__ import annotations

import hashlib

COHORTS = ("A", "B", "C")
COHORT_MEANING = {
    "A": "Control: engineer works the ticket without AI assistance panels",
    "B": "AI draft + evidence rail + guardrails (full assist)",
    "C": "AI draft + guardrails, evidence rail collapsed (lean assist)",
}


def assign_cohort(tenant_id: str) -> str:
    digest = hashlib.sha256(f"cohort:{tenant_id}".encode()).digest()
    return COHORTS[digest[0] % 3]
