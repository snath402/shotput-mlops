import unittest

from shotput_mlops.rule_review import (
    FrameEvidence,
    HumanAdjudication,
    RuleReview,
    RuleReviewStatus,
    RuleSpecification,
    contract_payload,
    rule_review_to_dict,
)


class RuleReviewContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.specification = RuleSpecification(
            rule_id="example_rule",
            specification_version="0.1.0",
            source_name="Source supplied by reviewer",
            source_edition="Edition supplied by reviewer",
            source_rule_reference="Reference supplied by reviewer",
            criterion_text="Criterion supplied by reviewer",
            observable_evidence=("Visible frame interval",),
        )
        self.evidence = FrameEvidence(
            source_video_ref="attempt/throw.mp4",
            start_frame=20,
            end_frame=22,
            description="Candidate event is visible.",
            camera_coverage="Relevant contact area visible.",
            confidence=0.8,
        )

    def test_potential_failure_requires_linked_frame_evidence(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires linked frame evidence"):
            RuleReview(
                attempt_id="throw_001",
                rule_id=self.specification.rule_id,
                specification_version=self.specification.specification_version,
                status=RuleReviewStatus.POTENTIAL_FAILURE,
                camera_coverage="Side view",
            )

        review = RuleReview(
            attempt_id="throw_001",
            rule_id=self.specification.rule_id,
            specification_version=self.specification.specification_version,
            status=RuleReviewStatus.POTENTIAL_FAILURE,
            camera_coverage="Side view",
            evidence=(self.evidence,),
        )
        serialized = rule_review_to_dict(review)
        self.assertEqual(serialized["status"], "potential_failure")
        self.assertEqual(serialized["specification_version"], "0.1.0")
        self.assertEqual(serialized["evidence"][0]["start_frame"], 20)
        self.assertEqual(serialized["evidence"][0]["end_frame"], 22)

    def test_adjudication_state_requires_traceable_human_decision(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires an adjudication record"):
            RuleReview(
                attempt_id="throw_001",
                rule_id="example_rule",
                specification_version="0.1.0",
                status=RuleReviewStatus.HUMAN_ADJUDICATION,
                camera_coverage="Side view",
            )

        adjudication = HumanAdjudication(
            adjudication_id="adj-2",
            reviewer_id="coach-1",
            adjudicated_at="2026-12-21T10:00:00Z",
            decision=RuleReviewStatus.INSUFFICIENT_EVIDENCE,
            rationale="Relevant boundary is occluded.",
            supersedes_adjudication_id="adj-1",
        )
        review = RuleReview(
            attempt_id="throw_001",
            rule_id="example_rule",
            specification_version="0.1.0",
            status=RuleReviewStatus.HUMAN_ADJUDICATION,
            camera_coverage="Boundary occluded",
            evidence=(self.evidence,),
            adjudication=adjudication,
        )
        serialized = rule_review_to_dict(review)
        self.assertEqual(
            serialized["adjudication"]["decision"], "insufficient_evidence"
        )
        self.assertEqual(
            serialized["adjudication"]["supersedes_adjudication_id"], "adj-1"
        )

    def test_unknown_review_state_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "supported rule-review state"):
            RuleReview(
                attempt_id="throw_001",
                rule_id="example_rule",
                specification_version="0.1.0",
                status="official_decision",
                camera_coverage="Side view",
            )

    def test_frame_ranges_and_source_provenance_are_validated(self) -> None:
        with self.assertRaisesRegex(ValueError, "non-negative and ordered"):
            FrameEvidence(
                source_video_ref="attempt/throw.mp4",
                start_frame=22,
                end_frame=20,
                description="Candidate event.",
                camera_coverage="Side view",
            )
        with self.assertRaisesRegex(ValueError, "source_rule_reference"):
            RuleSpecification(
                rule_id="example_rule",
                specification_version="0.1.0",
                source_name="Source",
                source_edition="Edition",
                source_rule_reference=" ",
                criterion_text="Criterion",
                observable_evidence=("Frame interval",),
            )

    def test_contract_exposes_all_review_states_and_disclaimer(self) -> None:
        payload = contract_payload()
        self.assertEqual(
            [state["value"] for state in payload["statuses"]],
            [status.value for status in RuleReviewStatus],
        )
        self.assertIn("not an official judge decision", payload["official_judging_prohibition"])


if __name__ == "__main__":
    unittest.main()
