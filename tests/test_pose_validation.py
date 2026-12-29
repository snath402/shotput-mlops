import unittest

from shotput_mlops.pose_validation import evaluate_projected_angles


class PoseValidationTests(unittest.TestCase):
    def test_reports_paired_error_and_missing_predictions(self):
        result = evaluate_projected_angles({
            "attempt_id": "a", "frame_count": 10, "side": "left", "independent_review_confirmed": True,
            "reviewed_samples": [{"frame": 1, "reference_deg": 90, "predicted_deg": 100},
                                 {"frame": 2, "reference_deg": 80, "predicted_deg": None}],
        })
        self.assertEqual(result["mean_absolute_error_deg"], 10)
        self.assertEqual(result["missing_prediction_frames"], 1)

    def test_duplicate_or_unconfirmed_references_are_rejected(self):
        record = {"attempt_id": "a", "frame_count": 10, "side": "left", "independent_review_confirmed": True,
                  "reviewed_samples": [{"frame": 1, "reference_deg": 90, "predicted_deg": 100},
                                       {"frame": 1, "reference_deg": 80, "predicted_deg": 90}]}
        with self.assertRaisesRegex(ValueError, "unique"):
            evaluate_projected_angles(record)
        record["independent_review_confirmed"] = False
        with self.assertRaisesRegex(ValueError, "Independent"):
            evaluate_projected_angles(record)
