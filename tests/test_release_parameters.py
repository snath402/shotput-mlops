import unittest

from shotput_mlops.release_parameters import estimate_release_parameters


def payload() -> dict:
    return {
        "schema_version": 1,
        "attempt_id": "throw_demo_001",
        "coordinate_frame": "world_m",
        "frame_rate_hz": 100.0,
        "calibration_status": "validated",
        "track_status": "human_reviewed",
        "release_frame": 10,
        "release_evidence_status": "available",
        "observations": [
            {
                "frame_index": 10 + index,
                "position_m": [2.0 + 0.01 * index, 1.0, 1.8 + 0.005 * index],
                "confidence": 0.99,
                "visible": True,
            }
            for index in range(5)
        ],
    }


class ReleaseParameterTests(unittest.TestCase):
    def test_fits_calibrated_3d_post_release_segment(self) -> None:
        result = estimate_release_parameters(payload())
        self.assertEqual(result["status"], "estimate")
        self.assertAlmostEqual(result["speed_m_s"], 1.118033988749895)
        self.assertAlmostEqual(result["elevation_angle_deg"], 26.56505117707799)
        self.assertAlmostEqual(result["horizontal_direction_deg"], 0.0)

    def test_requires_calibration_and_human_release(self) -> None:
        record = payload()
        record["calibration_status"] = "unvalidated"
        result = estimate_release_parameters(record)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIsNone(result["speed_m_s"])

        record = payload()
        record["release_evidence_status"] = "insufficient_evidence"
        result = estimate_release_parameters(record)
        self.assertIn("release frame", result["reason"])

    def test_rejects_post_release_frame_gaps(self) -> None:
        record = payload()
        record["observations"][2]["frame_index"] = 13
        record["observations"][3]["frame_index"] = 15
        record["observations"][4]["frame_index"] = 17
        result = estimate_release_parameters(record)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIn("frame gaps", result["reason"])


if __name__ == "__main__":
    unittest.main()
