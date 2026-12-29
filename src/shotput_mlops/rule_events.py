"""Conservative candidate checks over explicitly reviewed video events."""
from __future__ import annotations

from shotput_mlops.attempt_rule_review import assemble_attempt_review
from shotput_mlops.rule_review import FrameEvidence, RuleReview, RuleReviewOutcome, RuleSpecification


EXIT_TIMING_SPEC = RuleSpecification(
    rule_id="exit_timing", specification_version="wa-shot-put-2024-v1",
    source_name="World Athletics Competition and Technical Rules", source_edition="2024",
    source_rule_reference="Technical Rule 32.17",
    criterion_text="Review whether the athlete leaves the circle before the shot touches the ground.",
    observable_evidence=("First exit contact", "first shot-ground contact"),
    exceptions=("Review interrupted trials under Technical Rule 32.15.",),
)


def detect_exit_timing_candidate(
    attempt_id: str, *, first_exit: FrameEvidence | None,
    first_ground_contact: FrameEvidence | None,
    events_human_confirmed: bool, uninterrupted_trial_confirmed: bool,
    applicable_2024_confirmed: bool,
) -> dict:
    """Compare two reviewed intervals from the same recording and camera.

    This does not locate contacts in video, select the governing edition, or
    assess the truth of the reviewer's confirmations.
    """
    if any(type(value) is not bool for value in (events_human_confirmed,
            uninterrupted_trial_confirmed, applicable_2024_confirmed)):
        raise ValueError("Review confirmations must be explicit booleans")
    evidence = tuple(e for e in (first_exit, first_ground_contact) if e is not None)
    outcome = RuleReviewOutcome.INSUFFICIENT_EVIDENCE
    reason = "Confirmed rule edition, first contacts, uninterrupted-trial review, and comparable coverage are required."
    if (events_human_confirmed and uninterrupted_trial_confirmed and applicable_2024_confirmed
            and first_exit is not None and first_ground_contact is not None
            and first_exit.source_video_ref == first_ground_contact.source_video_ref
            and first_exit.camera_id == first_ground_contact.camera_id):
        if first_exit.end_frame < first_ground_contact.start_frame:
            outcome = RuleReviewOutcome.REVIEW_REQUIRED
            reason = "The reviewed exit interval precedes first ground contact; human adjudication is required."
        elif first_ground_contact.end_frame < first_exit.start_frame:
            outcome = RuleReviewOutcome.NO_ISSUE_OBSERVED
            reason = "The reviewed ground-contact interval precedes first exit contact."
        else:
            reason = "The reviewed event intervals overlap; their order is uncertain."
    review = RuleReview(
        attempt_id=attempt_id, check_id="exit_timing", rule_id=EXIT_TIMING_SPEC.rule_id,
        specification_version=EXIT_TIMING_SPEC.specification_version, outcome=outcome,
        camera_coverage="Reviewer supplied event-interval coverage.", evidence=evidence,
        source_name=EXIT_TIMING_SPEC.source_name, source_edition=EXIT_TIMING_SPEC.source_edition,
        source_rule_reference=EXIT_TIMING_SPEC.source_rule_reference, reason=reason,
    )
    return assemble_attempt_review(attempt_id, [review], [EXIT_TIMING_SPEC])
