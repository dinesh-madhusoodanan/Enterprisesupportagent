"""R-4: fixed 4-part structure, citations on every step, Turn-2 checklist, 1 primary + <=2 secondary."""

from __future__ import annotations

from sqlalchemy import select

from app.models import Draft
from app.services.drafting import validate_draft_format


def test_seeded_drafts_have_four_sections_and_turn2(session, seeded):
    drafts = session.scalars(select(Draft).where(Draft.status == "pending_review")).all()
    assert drafts
    for d in drafts:
        assert validate_draft_format(d.sections, d.hypotheses) == [], d.id
        assert list(k for k in ("acknowledgment", "assessment", "steps", "verification") if k in d.sections) == [
            "acknowledgment", "assessment", "steps", "verification"]
        assert d.sections["turn2_checklist"]
        for step in d.sections["steps"]:
            assert step["citations"]
        ranks = [h["rank"] for h in d.hypotheses]
        assert ranks.count("primary") == 1 and ranks.count("secondary") <= 2
        for h in d.hypotheses:
            assert 0 <= h["confidence"] <= 1


def test_validator_rejects_bad_shapes():
    errs = validate_draft_format({"acknowledgment": "Hi", "steps": [{"text": "x", "citations": []}]},
                                 [{"rank": "secondary"}] * 3)
    assert "missing section: Assessment" in errs
    assert "missing section: Verification and next" in errs
    assert "missing Turn-2 checklist" in errs
    assert any(e.startswith("step without citation") for e in errs)
    assert "exactly one primary hypothesis required" in errs
