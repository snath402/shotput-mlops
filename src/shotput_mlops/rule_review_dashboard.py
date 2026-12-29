"""Validate and minimize a manifest-listed evidence review for display."""
from typing import Any

from shotput_mlops.attempt_rule_review import assemble_attempt_review
from shotput_mlops.rule_review import (AdjudicationStatus, FrameEvidence,
    HumanAdjudication, RuleReview, RuleReviewOutcome, RuleSpecification)


def summarize_rule_review(record: dict[str, Any], attempt_id: str) -> dict[str, Any]:
    def insufficient() -> dict[str, Any]:
        return {"availability_status": "available", "quality_status": "insufficient_evidence",
                "reason": "The rule review is incomplete or invalid.", "checks": []}

    try:
        checks = record["checks"]
        if record["attempt_id"] != attempt_id or not isinstance(checks, list) or not 0 < len(checks) <= 100:
            return insufficient()
        reviews, specifications, histories = [], [], {}
        for item in checks:
            review_data = dict(item["review"])
            spec_data = dict(item["rule_specification"])
            evidence_data = review_data.pop("evidence")
            history_data = item["adjudication_history"]
            if (not isinstance(evidence_data, list) or len(evidence_data) > 20
                    or not isinstance(history_data, list) or len(history_data) > 100):
                return insufficient()
            evidence = tuple(FrameEvidence(**frame) for frame in evidence_data)
            review_data["outcome"] = RuleReviewOutcome(review_data["outcome"])
            review_data["adjudication_status"] = AdjudicationStatus(review_data["adjudication_status"])

            def decision(data: dict[str, Any]) -> HumanAdjudication:
                values = dict(data)
                values["decision"] = RuleReviewOutcome(values["decision"])
                return HumanAdjudication(**values)

            adjudication = review_data.pop("adjudication")
            review = RuleReview(**review_data, evidence=evidence,
                                adjudication=decision(adjudication) if adjudication else None)
            specification = RuleSpecification(**spec_data)
            reviews.append(review)
            specifications.append(specification)
            histories[review.check_id] = [decision(value) for value in history_data]
        # A specification may apply to several distinct checks.
        unique = {(s.rule_id, s.specification_version): s for s in specifications}
        if any(unique[(s.rule_id, s.specification_version)] != s for s in specifications):
            return insufficient()
        assemble_attempt_review(attempt_id, reviews, list(unique.values()), histories)
        return {"availability_status": "available", "quality_status": "review",
                "reason": "Evidence review only; this is not an official decision.",
                "checks": [{"check_id": r.check_id, "rule_id": r.rule_id,
                    "specification_version": r.specification_version,
                    "source_name": s.source_name, "source_edition": s.source_edition,
                    "source_rule_reference": s.source_rule_reference,
                    "outcome": r.outcome.value, "reason": r.reason,
                    "camera_coverage": r.camera_coverage,
                    "confidence": r.confidence, "adjudication_status": r.adjudication_status.value,
                    "adjudication_decision": r.adjudication.decision.value if r.adjudication else None,
                    "frames": [{"camera_id": e.camera_id, "start_frame": e.start_frame,
                                "end_frame": e.end_frame, "confidence": e.confidence}
                               for e in r.evidence]} for r, s in zip(reviews, specifications)]}
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return insufficient()
