from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2

from scripts.generate_attempt_report import main


class FakeCapture:
    def isOpened(self) -> bool:
        return True

    def get(self, property_id: int) -> float:
        if property_id == cv2.CAP_PROP_FPS:
            return 30.0
        if property_id == cv2.CAP_PROP_FRAME_COUNT:
            return 100.0
        return 0.0

    def release(self) -> None:
        pass


class AttemptReportQualityGateTests(unittest.TestCase):
    def test_suppresses_excluded_measurements_and_artifact_links(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            attempt = Path(temporary_directory) / "athlete_001" / "session_001" / (
                "standing_power_position"
            )
            raw = attempt / "raw"
            processed = attempt / "processed"
            raw.mkdir(parents=True)
            processed.mkdir()
            video = raw / "throw_001.mp4"
            video.touch()
            config = attempt / "annotations" / "throw_001.json"
            config.parent.mkdir()
            config.write_text(json.dumps({
                "athlete_id": "athlete_001",
                "session_id": "session_001",
                "attempt_id": "throw_001",
                "protocol": "standing_power_position",
                "video_path": str(video),
                "throwing_hand": "right",
                "release_frame": 10,
                "camera_view": "unknown",
                "camera_view_source": "unknown",
            }), encoding="utf-8")
            (processed / "throw_001_review_profile.json").write_text(
                json.dumps({
                    "camera_view": "unknown",
                    "excluded_signals": {
                        "throw_elbow_angle_deg": "Elbow is not assessable in this view.",
                        "throw_knee_angle_deg": "Knee projection is not validated.",
                    },
                }),
                encoding="utf-8",
            )
            with (processed / "throw_001_kinetic_chain_signals_v3.csv").open(
                "w", newline="", encoding="utf-8"
            ) as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=[
                        "frame_index", "pose_detected", "throw_elbow_angle_deg",
                    ],
                )
                writer.writeheader()
                writer.writerows([
                    {"frame_index": 7, "pose_detected": "true", "throw_elbow_angle_deg": 90},
                    {"frame_index": 10, "pose_detected": "true", "throw_elbow_angle_deg": 120},
                ])
            with (processed / "throw_001_hip_proxy_00000_00022.csv").open(
                "w", newline="", encoding="utf-8"
            ) as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=["frame_index", "angle_usable", "angle_quality"],
                )
                writer.writeheader()
                writer.writerow({
                    "frame_index": 10, "angle_usable": "true", "angle_quality": "ok",
                })
            for name in (
                "throw_001_knee_angles_release_aligned.png",
                "throw_001_kinetic_chain_frames_individual.png",
                "throw_001_kinetic_chain_individual_review_v2.png",
            ):
                (processed / name).write_bytes(b"test")

            with (
                patch.object(sys, "argv", ["generate_attempt_report.py", "--config", str(config)]),
                patch(
                    "scripts.generate_attempt_report.cv2.VideoCapture",
                    return_value=FakeCapture(),
                ),
            ):
                main()

            report = (processed / "throw_001_athlete_review.html").read_text(
                encoding="utf-8"
            )
            self.assertIn("Not assessed: Elbow is not assessable in this view.", report)
            self.assertIn("Camera view source:</strong> unknown", report)
            self.assertNotIn('href="throw_001_knee_angles_release_aligned.png"', report)
            self.assertNotIn('href="throw_001_kinetic_chain_individual_review_v2.png"', report)
            self.assertNotIn('href="throw_001_kinetic_chain_signals_v3.csv"', report)
            self.assertIn("Knee projection is not validated.", report)


if __name__ == "__main__":
    unittest.main()
