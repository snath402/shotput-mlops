"""Versioned contracts for evidence-linked, human-reviewed rule observations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any


class RuleReviewStatus(StrEnum):
    NO_ISSUE_OBSERVED = "no_issue_observed"
    POTENTIAL_FAILURE = "potential_failure"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    HUMAN_ADJUDICATION = "human_adjudication"


ADJUDICATED_DECISIONS = (
    RuleReviewStatus.NO_ISSUE_OBSERVED,
    RuleReviewStatus.POTENTIAL_FAILURE,
    RuleReviewStatus.INSUFFICIENT_EVIDENCE,
)

OFFICIAL_JUDGING_PROHIBITION = (
    "This is an evidence-review aid, not an official judge decision or competition result."
)

STATUS_DESCRIPTIONS = {
    RuleReviewStatus.NO_ISSUE_OBSERVED.value: (
        "No issue was observed in the available evidence; this is not a guarantee "
        "that no rule issue occurred."
    ),
    RuleReviewStatus.POTENTIAL_FAILURE.value: (
        "A candidate issue was observed and must be reviewed by a human."
    ),
    RuleReviewStatus.INSUFFICIENT_EVIDENCE.value: (
        "Visibility, camera coverage, or other evidence is inadequate to assess."
    ),
    RuleReviewStatus.HUMAN_ADJUDICATION.value: (
        "A human reviewer recorded a traceable adjudication for this review."
    ),
}


@dataclass(frozen=True)
class RuleSpecification:
    """A rule criterion tied to an explicitly identified source and version."""

    rule_id: str
    specification_version: str
    source_name: str
    source_edition: str
    source_rule_reference: str
    criterion_text: str
    observable_evidence: tuple[str, ...]
    exceptions: tuple[str, ...] = ()
    human_review_required: bool = True

    def __post_init__(self) -> None:
        for field_name in (
            "rule_id", "specification_version", "source_name", "source_edition",
            "source_rule_reference", "criterion_text",
        ):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} cannot be empty")
        if not self.observable_evidence or any(
            not item.strip() for item in self.observable_evidence
        ):
            raise ValueError("observable_evidence must contain non-empty descriptions")
        if any(not item.strip() for item in self.exceptions):
            raise ValueError("exceptions cannot contain empty descriptions")
        if not self.human_review_required:
            raise ValueError("rule review must require human review")


@dataclass(frozen=True)
class FrameEvidence:
    """A source-video frame interval supporting or limiting an observation."""

    source_video_ref: str
    start_frame: int
    end_frame: int
    description: str
    camera_coverage: str
    confidence: float | None = None

    def __post_init__(self) -> None:
        for field_name in ("source_video_ref", "description", "camera_coverage"):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} cannot be empty")
        if self.start_frame < 0 or self.end_frame < self.start_frame:
            raise ValueError("frame range must be non-negative and ordered")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")


@dataclass(frozen=True)
class HumanAdjudication:
    """A reviewer decision with enough metadata to preserve its history."""

    adjudication_id: str
    reviewer_id: str
    adjudicated_at: str
    decision: RuleReviewStatus
    rationale: str
    supersedes_adjudication_id: str | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "adjudication_id", "reviewer_id", "adjudicated_at", "rationale",
        ):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} cannot be empty")
        if self.decision not in ADJUDICATED_DECISIONS:
            raise ValueError("adjudication decision must be a terminal review state")


@dataclass(frozen=True)
class RuleReview:
    """Attempt-level observation linked to a versioned rule and frame evidence."""

    attempt_id: str
    rule_id: str
    specification_version: str
    status: RuleReviewStatus
    camera_coverage: str
    evidence: tuple[FrameEvidence, ...] = ()
    confidence: float | None = None
    adjudication: HumanAdjudication | None = None

    def __post_init__(self) -> None:
        if self.status not in tuple(RuleReviewStatus):
            raise ValueError("status must be a supported rule-review state")
        for field_name in (
            "attempt_id", "rule_id", "specification_version", "camera_coverage",
        ):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} cannot be empty")
        if self.status == RuleReviewStatus.POTENTIAL_FAILURE and not self.evidence:
            raise ValueError("potential_failure requires linked frame evidence")
        if self.status == RuleReviewStatus.HUMAN_ADJUDICATION:
            if self.adjudication is None:
                raise ValueError("human_adjudication status requires an adjudication record")
        elif self.adjudication is not None:
            raise ValueError("adjudication records require human_adjudication status")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")


def rule_review_to_dict(review: RuleReview) -> dict[str, Any]:
    """Serialize a validated review for storage or API transport."""
    data = asdict(review)
    data["status"] = review.status.value
    if review.adjudication is not None:
        data["adjudication"]["decision"] = review.adjudication.decision.value
    return data


def contract_payload() -> dict[str, Any]:
    """Return displayable contract metadata without inventing rule criteria."""
    return {
        "contract_version": "1.0.0",
        "statuses": [
            {"value": status.value, "description": STATUS_DESCRIPTIONS[status.value]}
            for status in RuleReviewStatus
        ],
        "rule_source_fields": [
            "rule_id", "specification_version", "source_name", "source_edition",
            "source_rule_reference", "criterion_text", "observable_evidence",
            "exceptions", "human_review_required",
        ],
        "frame_evidence_fields": [
            "source_video_ref", "start_frame", "end_frame", "description",
            "camera_coverage", "confidence",
        ],
        "adjudication_fields": [
            "adjudication_id", "reviewer_id", "adjudicated_at", "decision",
            "rationale", "supersedes_adjudication_id",
        ],
        "official_judging_prohibition": OFFICIAL_JUDGING_PROHIBITION,
    }
