import json
import unittest

from shotput_mlops.rule_events import detect_exit_timing_candidate
from shotput_mlops.rule_review import FrameEvidence
from shotput_mlops.rule_review_dashboard import summarize_rule_review


def frame(start, end, camera="side"):
    return FrameEvidence("video", camera, start, end, "reviewed first contact", "visible")


class RuleEventTests(unittest.TestCase):
    def check(self, exit, landing, **overrides):
        confirmations = {"events_human_confirmed": True, "uninterrupted_trial_confirmed": True,
                         "applicable_2024_confirmed": True}
        confirmations.update(overrides)
        result = detect_exit_timing_candidate("attempt", first_exit=exit, first_ground_contact=landing, **confirmations)
        return result["checks"][0]["review"]["outcome"], result

    def test_ordered_events_produce_review_candidate_or_no_issue(self):
        outcome, result = self.check(frame(10, 11), frame(15, 16))
        self.assertEqual(outcome, "review_required")
        self.assertEqual(summarize_rule_review(json.loads(json.dumps(result)), "attempt")["quality_status"], "review")
        self.assertEqual(self.check(frame(20, 21), frame(15, 16))[0], "no_issue_observed")

    def test_overlap_missing_context_or_unsynchronized_cameras_remain_unknown(self):
        self.assertEqual(self.check(frame(10, 15), frame(15, 18))[0], "insufficient_evidence")
        self.assertEqual(self.check(frame(10, 11), frame(15, 16, "other"))[0], "insufficient_evidence")
        self.assertEqual(self.check(frame(10, 11), frame(15, 16), uninterrupted_trial_confirmed=False)[0], "insufficient_evidence")
        self.assertEqual(self.check(frame(10, 11), frame(15, 16), applicable_2024_confirmed=False)[0], "insufficient_evidence")


if __name__ == "__main__":
    unittest.main()
