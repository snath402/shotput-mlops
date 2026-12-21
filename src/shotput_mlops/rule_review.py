"""Versioned contracts for evidence-linked, human-reviewed rule observations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any


class RuleReviewOutcome(StrEnum):
    NO_ISSUE_OBSERVED = "no_issue_observed"
    REVIEW_REQUIRED = "review_required"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    NOT_APPLICABLE = "not_applicable"


class AdjudicationStatus(StrEnum):
    NOT_REQUESTED = "not_requested"
    PENDING = "pending"
    COMPLETED = "completed"


OFFICIAL_JUDGING_PROHIBITION = (
    "This is an evidence-review aid, not an official judge decision or competition result."
)

OUTCOME_DESCRIPTIONS = {
    RuleReviewOutcome.NO_ISSUE_OBSERVED.value: (
        "No issue was observed in the available evidence; this is not a guarantee "
        "that no rule issue occurred."
    ),
    RuleReviewOutcome.REVIEW_REQUIRED.value: (
        "Evidence needs human review; this outcome is not a finding of a rule breach."
    ),
    RuleReviewOutcome.INSUFFICIENT_EVIDENCE.value: (
        "Visibility, camera coverage, or other evidence is inadequate to assess."
    ),
    RuleReviewOutcome.NOT_APPLICABLE.value: (
        "The confirmed rules exclude this check; a reason is required."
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
    camera_id: str
    start_frame: int
    end_frame: int
    description: str
    camera_coverage: str
    confidence: float | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "source_video_ref", "camera_id", "description", "camera_coverage",
        ):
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
    decision: RuleReviewOutcome
    rationale: str
    supersedes_adjudication_id: str | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "adjudication_id", "reviewer_id", "adjudicated_at", "rationale",
        ):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} cannot be empty")
        if not isinstance(self.decision, RuleReviewOutcome):
            raise ValueError("adjudication decision must be a supported review outcome")


@dataclass(frozen=True)
class RuleReview:
    """One check's observed outcome, separate from adjudication and official result."""

    attempt_id: str
    check_id: str
    rule_id: str
    specification_version: str
    outcome: RuleReviewOutcome
    camera_coverage: str
    evidence: tuple[FrameEvidence, ...] = ()
    confidence: float | None = None
    source_name: str | None = None
    source_edition: str | None = None
    source_rule_reference: str | None = None
    reason: str | None = None
    adjudication_status: AdjudicationStatus = AdjudicationStatus.NOT_REQUESTED
    adjudication: HumanAdjudication | None = None
    official_result: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.outcome, RuleReviewOutcome):
            raise ValueError("outcome must be a supported per-check outcome")
        for field_name in (
            "attempt_id", "check_id", "rule_id", "specification_version",
            "camera_coverage",
        ):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} cannot be empty")
        if (
            self.outcome == RuleReviewOutcome.NO_ISSUE_OBSERVED
            and not self.evidence
        ):
            raise ValueError(
                "no_issue_observed requires sufficient linked frame evidence"
            )
        if self.outcome == RuleReviewOutcome.REVIEW_REQUIRED:
            if not self.evidence:
                raise ValueError("review_required requires linked frame evidence")
            for field_name in (
                "source_name", "source_edition", "source_rule_reference",
            ):
                value = getattr(self, field_name)
                if value is None or not value.strip():
                    raise ValueError(
                        f"review_required requires {field_name} source provenance"
                    )
        if self.outcome == RuleReviewOutcome.NOT_APPLICABLE:
            if self.reason is None or not self.reason.strip():
                raise ValueError("not_applicable requires a reason")
        if not isinstance(self.adjudication_status, AdjudicationStatus):
            raise ValueError("adjudication_status must be a supported state")
        if self.adjudication_status == AdjudicationStatus.COMPLETED:
            if self.adjudication is None:
                raise ValueError("completed adjudication requires a traceable record")
        elif self.adjudication is not None:
            raise ValueError("adjudication record requires completed adjudication_status")
        if self.official_result is not None and not self.official_result.strip():
            raise ValueError("official_result cannot be empty")
        for field_name in ("source_name", "source_edition", "source_rule_reference"):
            value = getattr(self, field_name)
            if value is not None and not value.strip():
                raise ValueError(f"{field_name} cannot be empty")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")


def rule_review_to_dict(review: RuleReview) -> dict[str, Any]:
    """Serialize a validated review for storage or API transport."""
    data = asdict(review)
    data["outcome"] = review.outcome.value
    data["adjudication_status"] = review.adjudication_status.value
    if review.adjudication is not None:
        data["adjudication"]["decision"] = review.adjudication.decision.value
    return data


def contract_payload() -> dict[str, Any]:
    """Return displayable contract metadata without inventing rule criteria."""
    return {
        "contract_version": "2.0.0",
        "outcomes": [
            {"value": outcome.value, "description": OUTCOME_DESCRIPTIONS[outcome.value]}
            for outcome in RuleReviewOutcome
        ],
        "statuses": [
            {"value": outcome.value, "description": OUTCOME_DESCRIPTIONS[outcome.value]}
            for outcome in RuleReviewOutcome
        ],
        "adjudication_statuses": [status.value for status in AdjudicationStatus],
        "rule_source_fields": [
            "rule_id", "specification_version", "source_name", "source_edition",
            "source_rule_reference", "criterion_text", "observable_evidence",
            "exceptions", "human_review_required",
        ],
        "frame_evidence_fields": [
            "source_video_ref", "camera_id", "start_frame", "end_frame", "description",
            "camera_coverage", "confidence",
        ],
        "adjudication_fields": [
            "adjudication_id", "reviewer_id", "adjudicated_at", "decision",
            "rationale", "supersedes_adjudication_id",
        ],
        "official_result_fields": ["official_result"],
        "not_applicable_reason_required": True,
        "official_judging_prohibition": OFFICIAL_JUDGING_PROHIBITION,
    }
