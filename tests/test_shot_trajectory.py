import unittest

from shotput_mlops.shot_trajectory import estimate_shot_trajectory


def example():
    return {
        "schema_version": 1, "attempt_id": "demo", "coordinate_frame": "field_m",
        "frame_rate_hz": 100, "calibration_status": "validated",
        "geometry_status": "validated", "track_status": "human_reviewed",
        "first_contact_status": "human_confirmed", "circle_center_xy_m": [0, 0],
        "circle_radius_m": 1, "geometry_horizontal_error_bound_m": 0.02,
        "landing_horizontal_error_bound_m": 0.08, "first_contact_frame": 10,
        "contact_evidence_frames": [9, 10], "first_contact_xy_m": [3, 4],
        "observations": [
            {"frame_index": 5, "position_m": [1, 1, 2], "confidence": 0.9, "visible": True},
            {"frame_index": 7, "position_m": [2, 2, 1], "confidence": 0.9, "visible": True},
            {"frame_index": 10, "position_m": [3, 4, 0], "confidence": 0.9, "visible": True},
        ],
    }


class TrajectoryTests(unittest.TestCase):
    def test_reviewed_landing_and_bounded_distance(self):
        result = estimate_shot_trajectory(example())
        self.assertEqual(result["status"], "estimate")
        self.assertEqual(result["estimated_distance_m"], 4)
        self.assertEqual(result["distance_interval_m"], [3.9, 4.1])
        self.assertEqual([p["frame_index"] for p in result["trajectory"]], [5, 7])
        self.assertIsNone(result["official_distance_m"])

    def test_gates_missing_critical_evidence(self):
        for field in ("calibration_status", "geometry_status", "track_status", "first_contact_status"):
            data = example()
            data[field] = "unknown"
            self.assertEqual(estimate_shot_trajectory(data)["status"], "insufficient_evidence")

    def test_no_extrapolated_landing_and_low_quality_points(self):
        data = example()
        data["observations"][1]["confidence"] = 0.3
        self.assertEqual(estimate_shot_trajectory(data)["status"], "insufficient_evidence")
        data = example()
        data["contact_evidence_frames"] = [9]
        with self.assertRaises(ValueError):
            estimate_shot_trajectory(data)

    def test_uncertainty_and_order(self):
        data = example()
        data["landing_horizontal_error_bound_m"] = 5
        self.assertEqual(estimate_shot_trajectory(data)["status"], "insufficient_evidence")
        data = example()
        data["observations"][1]["frame_index"] = 5
        with self.assertRaises(ValueError):
            estimate_shot_trajectory(data)


if __name__ == "__main__":
    unittest.main()
