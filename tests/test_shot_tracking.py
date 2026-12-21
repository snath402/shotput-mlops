from __future__ import annotations

import unittest

from shotput_mlops.shot_tracking import analyze_shot_review


def review_record() -> dict:
    return {
        "schema_version": 1,
        "attempt_id": "throw_demo_001",
        "frame_count": 20,
        "frame_rate_hz": 50.0,
        "time_base": "constant_frame_rate",
        "image_size_px": [640, 480],
        "camera_motion_status": "stable",
        "camera_motion_source": "human_confirmed",
        "observations": [
            {
                "frame_index": frame,
                "x_px": 100 + 3 * frame,
                "y_px": 200 - frame,
                "visibility": "visible",
                "source": "human_confirmed",
                "confidence": None,
            }
            for frame in (2, 3, 4)
        ],
        "release": {
            "outcome": "visible",
            "frame_index": 4,
            "last_contact_frame": 3,
            "source": "human_confirmed",
        },
    }


class ShotTrackingReviewTests(unittest.TestCase):
    def test_qualifies_only_reviewed_image_space_track(self) -> None:
        result = analyze_shot_review(review_record())

        self.assertEqual(result["release"]["status"], "available")
        self.assertEqual(result["release"]["frame_index"], 4)
        self.assertEqual(result["track_quality"]["track_status"], "human_reviewed")
        self.assertEqual(
            result["track_quality"]["identity_status"],
            "single_reviewed_identity",
        )
        self.assertEqual(
            result["track_quality"]["visible_frame_count"], 3
        )
        self.assertGreater(
            len(result["track_quality"]["missing_track_intervals"]), 0
        )
        trajectory = result["trajectory"]
        self.assertEqual(trajectory["status"], "qualified")
        self.assertEqual(trajectory["coordinate_space"], "image_px")
        self.assertAlmostEqual(trajectory["points"][0]["timestamp_seconds"], 0.04)
        self.assertAlmostEqual(trajectory["segments"][0]["image_speed_px_s"], 50 * (10**0.5))
        self.assertIsNone(trajectory["physical_speed_m_s"])
        self.assertIsNone(trajectory["physical_acceleration_m_s2"])

    def test_model_candidates_and_ambiguous_release_remain_insufficient(self) -> None:
        record = review_record()
        for observation in record["observations"]:
            observation["source"] = "model_candidate"
        record["release"] = {
            "outcome": "ambiguous",
            "frame_index": None,
            "last_contact_frame": None,
            "source": "model_candidate",
        }

        result = analyze_shot_review(record)

        self.assertEqual(result["release"]["status"], "insufficient_evidence")
        self.assertEqual(result["trajectory"]["status"], "insufficient_evidence")
        self.assertIn("human review", result["trajectory"]["reason"])
        self.assertEqual(len(result["trajectory"]["points"]), 3)
        self.assertEqual(
            result["track_quality"]["track_status"],
            "insufficient_evidence",
        )
        self.assertEqual(
            result["track_quality"]["identity_status"],
            "identity_not_confirmed",
        )

    def test_unknown_camera_motion_and_variable_timing_gate_trajectory(self) -> None:
        record = review_record()
        record["camera_motion_status"] = "unknown"
        record["time_base"] = "variable_or_unknown"

        result = analyze_shot_review(record)

        self.assertEqual(result["trajectory"]["status"], "insufficient_evidence")
        self.assertIn("constant frame rate", result["trajectory"]["reason"])
        self.assertIsNone(result["trajectory"]["points"][0]["timestamp_seconds"])

    def test_frame_gaps_do_not_become_a_continuous_trajectory(self) -> None:
        record = review_record()
        record["observations"][1]["frame_index"] = 5

        result = analyze_shot_review(record)

        self.assertEqual(result["trajectory"]["status"], "insufficient_evidence")
        self.assertIn("frame gaps", result["trajectory"]["reason"])

    def test_requires_human_confirmation_of_camera_motion(self) -> None:
        record = review_record()
        record["camera_motion_source"] = "unknown"

        result = analyze_shot_review(record)

        self.assertEqual(result["trajectory"]["status"], "insufficient_evidence")
        self.assertIn("not human-confirmed", result["trajectory"]["reason"])

    def test_rejects_out_of_bounds_coordinates_and_duplicate_frames(self) -> None:
        record = review_record()
        record["observations"][0]["x_px"] = 640
        with self.assertRaisesRegex(ValueError, "inside image_size_px"):
            analyze_shot_review(record)

        record = review_record()
        record["observations"][1]["frame_index"] = 2
        with self.assertRaisesRegex(ValueError, "duplicate observation"):
            analyze_shot_review(record)

    def test_rejects_records_outside_the_versioned_contract(self) -> None:
        record = review_record()
        del record["frame_rate_hz"]
        with self.assertRaisesRegex(ValueError, "missing frame_rate_hz"):
            analyze_shot_review(record)

        record = review_record()
        record["video_path"] = "private/athlete/video.mp4"
        with self.assertRaisesRegex(ValueError, "unexpected video_path"):
            analyze_shot_review(record)


if __name__ == "__main__":
    unittest.main()
