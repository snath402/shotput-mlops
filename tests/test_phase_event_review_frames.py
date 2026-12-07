from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.export_phase_event_review_frames import export_phase_event_frames


class FakeCapture:
    def __init__(self, _video_path: str) -> None:
        self.positions: list[int] = []
        self.released = False

    def isOpened(self) -> bool:
        return True

    def get(self, property_id: int) -> float:
        if property_id == 5:
            return 30.0
        if property_id == 7:
            return 100.0
        return 0.0

    def set(self, _property: int, frame_index: int) -> None:
        self.positions.append(frame_index)

    def read(self) -> tuple[bool, object]:
        return True, object()

    def release(self) -> None:
        self.released = True


class PhaseEventReviewFrameTests(unittest.TestCase):
    def test_exports_candidate_frames_and_attempt_index(self) -> None:
        fields = [
            "attempt_id", "athlete_id", "session_id", "video_path", "fps",
            "frame_count", "event_name", "outcome", "candidate_start_frame",
            "candidate_end_frame", "visibility", "confidence", "source",
            "review_status", "note",
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            video = (
                root / "data" / "athletes" / "athlete_001" / "session_001"
                / "standing_power_position" / "raw" / "throw_001.mp4"
            )
            video.parent.mkdir(parents=True)
            video.touch()
            csv_path = root / "phase_event_review.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerow({
                    "attempt_id": "throw_001",
                    "athlete_id": "athlete_001",
                    "session_id": "session_001",
                    "video_path": "athlete_001/session_001/standing_power_position/raw/throw_001.mp4",
                    "fps": "30",
                    "frame_count": "100",
                    "event_name": "power_position_start",
                    "outcome": "visible",
                    "candidate_start_frame": "20",
                    "candidate_end_frame": "21",
                    "visibility": "visible",
                    "confidence": "0.8",
                    "source": "visual_candidate",
                    "review_status": "needs_human_confirmation",
                    "note": "Check these frames.",
                })
                writer.writerow({
                    "attempt_id": "throw_001",
                    "athlete_id": "athlete_001",
                    "session_id": "session_001",
                    "video_path": "athlete_001/session_001/standing_power_position/raw/throw_001.mp4",
                    "fps": "30",
                    "frame_count": "100",
                    "event_name": "shot_acceleration_start",
                    "outcome": "not_visible",
                    "candidate_start_frame": "",
                    "candidate_end_frame": "",
                    "visibility": "partially_visible",
                    "confidence": "",
                    "source": "visual_candidate",
                    "review_status": "needs_human_confirmation",
                    "note": "No trackable shot.",
                })

            capture = FakeCapture(str(video))

            def save_image(path: str, _frame: object) -> bool:
                Path(path).touch()
                return True

            with (
                patch(
                    "scripts.export_phase_event_review_frames.cv2.VideoCapture",
                    return_value=capture,
                ),
                patch(
                    "scripts.export_phase_event_review_frames.cv2.putText"
                ),
                patch(
                    "scripts.export_phase_event_review_frames.cv2.imwrite",
                    side_effect=save_image,
                ),
            ):
                output_dirs = export_phase_event_frames(root, csv_path)

            output_dir = (
                video.parent.parent / "processed"
                / "throw_001_phase_event_review"
            )
            self.assertEqual(output_dirs, [output_dir])
            self.assertEqual(capture.positions, [20, 21])
            self.assertTrue(capture.released)
            self.assertTrue(
                (output_dir / "power_position_start" / "frame_00020.jpg").is_file()
            )
            self.assertTrue(
                (output_dir / "power_position_start" / "frame_00021.jpg").is_file()
            )
            with (output_dir / "index.csv").open(
                encoding="utf-8-sig", newline=""
            ) as stream:
                index_rows = list(csv.DictReader(stream))
            self.assertEqual(index_rows[0]["exported_frame_count"], "2")
            self.assertEqual(index_rows[1]["exported_frame_count"], "0")

    def test_reuses_complete_export_without_rewriting(self) -> None:
        fields = [
            "attempt_id", "athlete_id", "session_id", "video_path", "fps",
            "frame_count", "event_name", "outcome", "candidate_start_frame",
            "candidate_end_frame", "visibility", "confidence", "source",
            "review_status", "note",
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            attempt_dir = (
                root / "data" / "athletes" / "athlete_001" / "session_001"
                / "standing_power_position"
            )
            video = attempt_dir / "raw" / "throw_001.mp4"
            video.parent.mkdir(parents=True)
            video.touch()
            csv_path = root / "phase_event_review.csv"
            row = {
                "attempt_id": "throw_001",
                "athlete_id": "athlete_001",
                "session_id": "session_001",
                "video_path": "throw_001.mp4",
                "fps": "30",
                "frame_count": "100",
                "event_name": "release",
                "outcome": "visible",
                "candidate_start_frame": "20",
                "candidate_end_frame": "20",
                "visibility": "visible",
                "confidence": "",
                "source": "existing_human",
                "review_status": "existing_human_confirmed",
                "note": "Confirmed release.",
            }
            with csv_path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerow(row)
            output_dir = (
                attempt_dir / "processed" / "throw_001_phase_event_review"
            )
            event_dir = output_dir / "release"
            event_dir.mkdir(parents=True)
            (event_dir / "frame_00020.jpg").touch()
            with (output_dir / "index.csv").open(
                "w", encoding="utf-8-sig", newline=""
            ) as stream:
                writer = csv.DictWriter(
                    stream,
                    fieldnames=[
                        "attempt_id", "event_name", "outcome",
                        "candidate_start_frame", "candidate_end_frame",
                        "visibility", "confidence", "source", "review_status",
                        "note", "exported_frame_count", "frame_paths",
                    ],
                )
                writer.writeheader()
                writer.writerow({
                    **{key: row[key] for key in [
                        "attempt_id", "event_name", "outcome",
                        "candidate_start_frame", "candidate_end_frame",
                        "visibility", "confidence", "source", "review_status",
                        "note",
                    ]},
                    "exported_frame_count": "1",
                    "frame_paths": "release/frame_00020.jpg",
                })
            with patch(
                "scripts.export_phase_event_review_frames.cv2.VideoCapture",
                side_effect=AssertionError("complete export should be reused"),
            ):
                self.assertEqual(
                    export_phase_event_frames(root, csv_path), [output_dir]
                )


if __name__ == "__main__":
    unittest.main()
