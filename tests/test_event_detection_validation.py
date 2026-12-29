import unittest

from shotput_mlops.event_detection_validation import evaluate_event_detection


def sample():
    return {"attempt_id": "a", "event_type": "reviewed_contact", "frame_count": 100,
            "tolerance_frames": 0, "coverage_human_reviewed": True,
            "reviewed_ranges": [[0, 49]], "reference_events": [[10, 12], [20, 22]],
            "predicted_events": [[10, 22], [10, 12], [30, 31], [60, 61]]}


class EventValidationTests(unittest.TestCase):
    def test_one_to_one_matching_and_unreviewed_exclusion(self):
        result = evaluate_event_detection(sample())
        self.assertEqual((result["true_positives"], result["false_positives"], result["false_negatives"]), (2, 1, 0))
        self.assertEqual(result["excluded_predictions"], 1)
        self.assertAlmostEqual(result["precision"], 2 / 3)
        self.assertEqual(result["recall"], 1)

    def test_unreviewed_reference_and_unconfirmed_coverage_are_rejected(self):
        record = sample()
        record["reference_events"] = [[60, 61]]
        with self.assertRaisesRegex(ValueError, "inside reviewed coverage"):
            evaluate_event_detection(record)
        record = sample()
        record["coverage_human_reviewed"] = False
        with self.assertRaisesRegex(ValueError, "reviewed coverage"):
            evaluate_event_detection(record)

    def test_empty_positives_and_unreviewed_predictions_have_no_rates(self):
        record = sample()
        record["reference_events"] = []
        record["predicted_events"] = [[50, 60]]
        result = evaluate_event_detection(record)
        self.assertIsNone(result["precision"])
        self.assertIsNone(result["recall"])
        self.assertEqual(result["excluded_predictions"], 1)

    def test_tolerance_does_not_bridge_unreviewed_coverage(self):
        record = sample()
        record.update(reviewed_ranges=[[0, 10], [20, 30]], reference_events=[[10, 10]],
                      predicted_events=[[20, 20]], tolerance_frames=10)
        result = evaluate_event_detection(record)
        self.assertEqual(result["true_positives"], 0)


if __name__ == "__main__":
    unittest.main()
