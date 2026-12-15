from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from scripts.run_standing_throw_pipeline import (
        confirm_camera_view,
        confirm_throw_style,
        main as pipeline_main,
        save_release_review_frames,
    )
except ModuleNotFoundError as error:
    if error.name != "cv2":
        raise
    confirm_camera_view = None
    save_release_review_frames = None


class FakeCapture:
    def __init__(self) -> None:
        self.positions: list[int] = []
        self.released = False

    def isOpened(self) -> bool:
        return True

    def set(self, _property: int, frame_index: int) -> None:
        self.positions.append(frame_index)

    def read(self) -> tuple[bool, object]:
        return True, object()

    def release(self) -> None:
        self.released = True


class ThrowStyleConfirmationTests(unittest.TestCase):
    def test_accepts_cli_confirmed_style_without_prompt(self) -> None:
        with patch("builtins.input") as prompt:
            self.assertEqual(confirm_throw_style("standing"), "standing")
        prompt.assert_not_called()

    def test_rejects_unknown_style(self) -> None:
        with self.assertRaisesRegex(ValueError, "throw_style must be one of"):
            confirm_throw_style("glide-ish")

    def test_noninteractive_run_does_not_assume_a_style(self) -> None:
        with patch("scripts.run_standing_throw_pipeline.sys.stdin") as stdin:
            stdin.isatty.return_value = False
            self.assertIsNone(confirm_throw_style())

    def test_interactive_prompt_retries_until_a_supported_style(self) -> None:
        with (
            patch("scripts.run_standing_throw_pipeline.sys.stdin") as stdin,
            patch("builtins.input", side_effect=["unknown", "half_spin"]),
        ):
            stdin.isatty.return_value = True
            self.assertEqual(confirm_throw_style(), "half_spin")


@unittest.skipIf(
    confirm_camera_view is None,
    "OpenCV is required by the standing-throw pipeline.",
)
class CameraViewConfirmationTests(unittest.TestCase):
    def test_accepts_cli_confirmed_view_without_prompt(self) -> None:
            with patch("builtins.input") as prompt:
                self.assertEqual(confirm_camera_view("rear"), "rear")
            prompt.assert_not_called()

    def test_noninteractive_run_leaves_view_unrecorded(self) -> None:
            with patch("scripts.run_standing_throw_pipeline.sys.stdin") as stdin:
                stdin.isatty.return_value = False
                self.assertIsNone(confirm_camera_view())

    def test_analysis_refuses_config_without_recorded_view(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            config = Path(temporary_directory) / "throw_001.json"
            config.write_text(json.dumps({
                "athlete_id": "athlete_001",
                "session_id": "session_001",
                "attempt_id": "throw_001",
                "throw_style": "standing",
                "protocol": "standing_power_position",
                "video_path": "raw/throw_001.mp4",
                "throwing_hand": "right",
                "release_frame": 10,
                "camera_view": None,
                "camera_view_source": None,
            }), encoding="utf-8")
            with (
                patch.object(
                    sys, "argv", ["run_standing_throw_pipeline.py", "--config", str(config)]
                ),
                self.assertRaisesRegex(ValueError, "camera_view has not been recorded"),
            ):
                pipeline_main()

    def test_rejects_an_unsupported_view(self) -> None:
            with self.assertRaisesRegex(ValueError, "camera_view must be one of"):
                confirm_camera_view("rear-left")


@unittest.skipIf(
    save_release_review_frames is None,
    "OpenCV is required by the standing-throw pipeline.",
)
class PipelineReviewFrameTests(unittest.TestCase):
    def test_saves_each_frame_with_source_frame_number(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_dir = Path(temporary_directory) / "release_review"
            capture = FakeCapture()

            def save_image(path: str, _frame: object) -> bool:
                Path(path).touch()
                return True

            with (
                patch(
                    "scripts.run_standing_throw_pipeline.cv2.VideoCapture",
                    return_value=capture,
                ),
                patch("scripts.run_standing_throw_pipeline.cv2.putText"),
                patch(
                    "scripts.run_standing_throw_pipeline.cv2.imwrite",
                    side_effect=save_image,
                ),
            ):
                save_release_review_frames(
                    Path("attempt.mp4"), output_dir, 20, 22, 60.0
                )

            self.assertEqual(capture.positions, [20, 21, 22])
            self.assertTrue(capture.released)
            self.assertEqual(
                sorted(path.name for path in output_dir.iterdir()),
                ["frame_00020.jpg", "frame_00021.jpg", "frame_00022.jpg"],
            )

    def test_rejects_partial_release_review_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_dir = Path(temporary_directory) / "release_review"
            output_dir.mkdir()
            (output_dir / "frame_00020.jpg").touch()

            with self.assertRaises(FileExistsError):
                save_release_review_frames(
                    Path("attempt.mp4"), output_dir, 20, 22, 60.0
                )


if __name__ == "__main__":
    unittest.main()
