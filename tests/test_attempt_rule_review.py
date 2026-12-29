import unittest
import json
from dataclasses import replace

from shotput_mlops.attempt_rule_review import assemble_attempt_review
from shotput_mlops.rule_review_dashboard import summarize_rule_review
from shotput_mlops.rule_review import (
    AdjudicationStatus, FrameEvidence, HumanAdjudication, RuleReview,
    RuleReviewOutcome, RuleSpecification,
)


class AttemptRuleReviewTests(unittest.TestCase):
    def setUp(self):
        self.spec = RuleSpecification("r", "v1", "source", "edition", "rule", "criterion", ("view",))
        self.evidence = FrameEvidence("video", "side", 4, 6, "candidate", "visible", 0.8)
        self.review = RuleReview("attempt", "check", "r", "v1", RuleReviewOutcome.REVIEW_REQUIRED,
                                 "side view", (self.evidence,), source_name="source",
                                 source_edition="edition", source_rule_reference="rule")

    def test_assembly_preserves_source_and_evidence(self):
        payload = assemble_attempt_review("attempt", [self.review], [self.spec])
        self.assertEqual(payload["checks"][0]["review"]["evidence"][0]["start_frame"], 4)
        self.assertEqual(payload["checks"][0]["rule_specification"]["source_edition"], "edition")
        self.assertIn("not an official judge", payload["official_judging_prohibition"])

    def test_rejects_mismatched_source_and_attempt(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            assemble_attempt_review("attempt", [self.review], [replace(self.spec, source_edition="other")])
        with self.assertRaisesRegex(ValueError, "another attempt"):
            assemble_attempt_review("other", [self.review], [self.spec])

    def test_dashboard_exposes_minimized_validated_review(self):
        artifact = json.loads(json.dumps(assemble_attempt_review("attempt", [self.review], [self.spec])))
        result = summarize_rule_review(artifact, "attempt")
        self.assertEqual(result["quality_status"], "review")
        self.assertEqual(result["checks"][0]["frames"][0]["start_frame"], 4)
        self.assertNotIn("source_video_ref", json.dumps(result))
        artifact["checks"][0]["review"]["source_edition"] = "other"
        self.assertEqual(summarize_rule_review(artifact, "attempt")["quality_status"], "insufficient_evidence")

    def test_adjudication_chain_is_traceable(self):
        first = HumanAdjudication("a1", "reviewer", "2026-01-01", RuleReviewOutcome.REVIEW_REQUIRED, "review")
        second = HumanAdjudication("a2", "reviewer", "2026-01-02", RuleReviewOutcome.INSUFFICIENT_EVIDENCE, "occluded", "a1")
        review = replace(self.review, adjudication_status=AdjudicationStatus.COMPLETED, adjudication=second)
        result = assemble_attempt_review("attempt", [review], [self.spec], {"check": [first, second]})
        self.assertEqual(len(result["checks"][0]["adjudication_history"]), 2)
        with self.assertRaisesRegex(ValueError, "linear chain"):
            assemble_attempt_review("attempt", [review], [self.spec], {"check": [second]})


if __name__ == "__main__":
    unittest.main()
