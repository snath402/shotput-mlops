import unittest

from shotput_mlops.rule_review import (
    AdjudicationStatus,
    FrameEvidence,
    HumanAdjudication,
    RuleReview,
    RuleReviewOutcome,
    contract_payload,
    rule_review_to_dict,
)


class RuleReviewContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evidence = FrameEvidence(
            source_video_ref="attempt/throw.mp4",
            camera_id="camera-side",
            start_frame=20,
            end_frame=22,
            description="Check is visible in this interval.",
            camera_coverage="Relevant contact area visible.",
            confidence=0.8,
        )

    def make_review(self, **overrides: object) -> RuleReview:
        values: dict[str, object] = {
            "attempt_id": "throw_001",
            "check_id": "check_01",
            "rule_id": "source-rule-reference",
            "specification_version": "source-version-1",
            "outcome": RuleReviewOutcome.NO_ISSUE_OBSERVED,
            "camera_coverage": "Side view; relevant area visible.",
            "evidence": (self.evidence,),
            "confidence": 0.8,
        }
        values.update(overrides)
        return RuleReview(**values)  # type: ignore[arg-type]

    def test_outcome_values_and_evidence_provenance_are_preserved(self) -> None:
        review = self.make_review()

        serialized = rule_review_to_dict(review)
        self.assertEqual(serialized["outcome"], "no_issue_observed")
        self.assertEqual(serialized["evidence"][0]["camera_id"], "camera-side")
        self.assertEqual(serialized["evidence"][0]["source_video_ref"], "attempt/throw.mp4")
        self.assertEqual(serialized["evidence"][0]["start_frame"], 20)
        self.assertEqual(serialized["confidence"], 0.8)
        self.assertEqual(
            set(outcome.value for outcome in RuleReviewOutcome),
            {
                "no_issue_observed", "review_required",
                "insufficient_evidence", "not_applicable",
            },
        )

    def test_no_issue_observed_requires_sufficient_frame_evidence(self) -> None:
        with self.assertRaisesRegex(
            ValueError, "no_issue_observed requires sufficient linked frame evidence"
        ):
            self.make_review(evidence=())

    def test_review_required_needs_source_version_and_linked_frames(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires linked frame evidence"):
            self.make_review(
                outcome=RuleReviewOutcome.REVIEW_REQUIRED,
                evidence=(),
                source_name="Source",
                source_edition="Edition",
                source_rule_reference="Rule reference",
            )
        with self.assertRaisesRegex(ValueError, "source_name source provenance"):
            self.make_review(
                outcome=RuleReviewOutcome.REVIEW_REQUIRED,
                source_edition="Edition",
                source_rule_reference="Rule reference",
            )

        review = self.make_review(
            outcome=RuleReviewOutcome.REVIEW_REQUIRED,
            source_name="Verified source",
            source_edition="Applicable edition",
            source_rule_reference="Applicable rule",
        )
        serialized = rule_review_to_dict(review)
        self.assertEqual(serialized["outcome"], "review_required")
        self.assertEqual(serialized["source_edition"], "Applicable edition")
        self.assertEqual(serialized["evidence"][0]["end_frame"], 22)

    def test_not_applicable_requires_reason(self) -> None:
        with self.assertRaisesRegex(ValueError, "not_applicable requires a reason"):
            self.make_review(outcome=RuleReviewOutcome.NOT_APPLICABLE)

        review = self.make_review(
            outcome=RuleReviewOutcome.NOT_APPLICABLE,
            reason="The confirmed event profile excludes this check.",
        )
        self.assertEqual(rule_review_to_dict(review)["reason"],
                         "The confirmed event profile excludes this check.")

    def test_adjudication_is_separate_traceable_state_and_official_result(self) -> None:
        adjudication = HumanAdjudication(
            adjudication_id="adj-2",
            reviewer_id="reviewer-1",
            adjudicated_at="2026-12-21T10:00:00Z",
            decision=RuleReviewOutcome.INSUFFICIENT_EVIDENCE,
            rationale="Relevant boundary is occluded.",
            supersedes_adjudication_id="adj-1",
        )
        review = self.make_review(
            outcome=RuleReviewOutcome.NO_ISSUE_OBSERVED,
            adjudication_status=AdjudicationStatus.COMPLETED,
            adjudication=adjudication,
            official_result="External competition result: valid",
        )

        serialized = rule_review_to_dict(review)
        self.assertEqual(serialized["outcome"], "no_issue_observed")
        self.assertEqual(serialized["adjudication_status"], "completed")
        self.assertEqual(
            serialized["adjudication"]["decision"], "insufficient_evidence"
        )
        self.assertEqual(
            serialized["adjudication"]["supersedes_adjudication_id"], "adj-1"
        )
        self.assertEqual(
            serialized["official_result"], "External competition result: valid"
        )

    def test_completed_adjudication_requires_record(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires a traceable record"):
            self.make_review(adjudication_status=AdjudicationStatus.COMPLETED)

    def test_frame_ranges_and_unknown_outcomes_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "non-negative and ordered"):
            FrameEvidence(
                source_video_ref="attempt/throw.mp4",
                camera_id="camera-side",
                start_frame=22,
                end_frame=20,
                description="Candidate event.",
                camera_coverage="Side view",
            )
        with self.assertRaisesRegex(ValueError, "supported per-check outcome"):
            self.make_review(outcome="official_decision")

    def test_contract_exposes_outcomes_and_official_judging_prohibition(self) -> None:
        payload = contract_payload()
        self.assertEqual(
            [outcome["value"] for outcome in payload["outcomes"]],
            [outcome.value for outcome in RuleReviewOutcome],
        )
        self.assertEqual(payload["statuses"], payload["outcomes"])
        self.assertIn("not an official judge decision", payload["official_judging_prohibition"])
        self.assertIn("official_result", payload["official_result_fields"])
        self.assertIn("camera_id", payload["frame_evidence_fields"])


if __name__ == "__main__":
    unittest.main()
