"""R-6: tone mean < 4.0 or a rubric failure blocks approval until revised and re-scored."""

from __future__ import annotations

from app.models import Draft
from app.services.hitl import open_blockers
from app.services.tone import evaluate_tone

GOOD = {
    "acknowledgment": "We understand your finance team cannot send invoices, and restoring mail flow is our priority.",
    "assessment": "Outbound traffic was rejected because the relay IP has low reputation. [1]",
    "steps": [{"id": "1", "text": "Confirm your domains are verified.", "citations": [1]},
              {"id": "2", "text": "Review the outbound connector.", "citations": [1]}],
    "verification": "Send a test message and confirm it is delivered.",
    "turn2_checklist": ["Full NDR text"],
}
ROBOTIC = {
    **GOOD,
    "acknowledgment": "I hope this email finds you well. Thank you for contacting Microsoft Support. "
                      "We apologize for any inconvenience.",
}


def test_good_draft_passes():
    r = evaluate_tone(GOOD)
    assert r["pass"] and r["mean"] >= 4.0 and r["rubric"]["pass"]
    assert set(r) >= {"clarity", "tone", "helpfulness", "mean", "rubric"}


def test_robotic_filler_fails_rubric_and_mean():
    r = evaluate_tone(ROBOTIC)
    assert not r["rubric"]["pass"]
    assert any("Robotic filler" in f for f in r["rubric"]["failures"])
    assert any("Business impact" in f for f in r["rubric"]["failures"])
    assert r["mean"] < 4.0  # 3.x on this fixture
    assert not r["pass"]


def test_mean_3_6_blocks_approval():
    d = Draft(status="pending_review", guardrail_flags=[], rubric_pass=True,
              tone_scores={"mean": 3.6, "rubric": {"pass": True, "failures": []}})
    assert any("below 4.0" in b for b in open_blockers(d))
