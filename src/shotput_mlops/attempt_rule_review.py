"""Assemble evidence-linked rule checks without creating judging decisions."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Mapping, Sequence

from shotput_mlops.rule_review import (
    HumanAdjudication, OFFICIAL_JUDGING_PROHIBITION, RuleReview,
    RuleSpecification, rule_review_to_dict,
)


def assemble_attempt_review(
    attempt_id: str,
    reviews: Sequence[RuleReview],
    specifications: Sequence[RuleSpecification],
    histories: Mapping[str, Sequence[HumanAdjudication]] | None = None,
) -> dict[str, Any]:
    """Combine already-reviewed checks and a traceable linear decision history.

    This function performs no event detection, evidence sufficiency assessment,
    persistence, or official adjudication. Callers must verify the applicable
    source edition and the visibility of each evidence interval.
    """
    if not attempt_id.strip():
        raise ValueError("attempt_id cannot be empty")
    spec_by_key = {(s.rule_id, s.specification_version): s for s in specifications}
    if len(spec_by_key) != len(specifications):
        raise ValueError("duplicate rule specification")
    check_ids = [r.check_id for r in reviews]
    if len(set(check_ids)) != len(check_ids):
        raise ValueError("duplicate check_id")
    histories = histories or {}
    if set(histories) - set(check_ids):
        raise ValueError("history refers to an unknown check")
    checks = []
    for review in reviews:
        if review.attempt_id != attempt_id:
            raise ValueError("review belongs to another attempt")
        spec = spec_by_key.get((review.rule_id, review.specification_version))
        if spec is None:
            raise ValueError("review has no matching rule specification")
        for name in ("source_name", "source_edition", "source_rule_reference"):
            value = getattr(review, name)
            if value is not None and value != getattr(spec, name):
                raise ValueError(f"review {name} does not match specification")
        history = histories.get(review.check_id, ())
        ids: set[str] = set()
        previous = None
        for decision in history:
            if decision.adjudication_id in ids:
                raise ValueError("duplicate adjudication_id")
            if decision.supersedes_adjudication_id != previous:
                raise ValueError("adjudication history must be a linear chain")
            ids.add(decision.adjudication_id)
            previous = decision.adjudication_id
        if review.adjudication is not None:
            if not history or history[-1] != review.adjudication:
                raise ValueError("current adjudication must match latest history")
        elif history:
            raise ValueError("history requires a current adjudication")
        checks.append({
            "review": rule_review_to_dict(review),
            "rule_specification": asdict(spec),
            "adjudication_history": [asdict(item) for item in history],
        })
    return {
        "attempt_id": attempt_id,
        "checks": checks,
        "official_judging_prohibition": OFFICIAL_JUDGING_PROHIBITION,
    }
