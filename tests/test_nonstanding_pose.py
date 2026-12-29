import hashlib
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from shotput_mlops.nonstanding_pose import projected_knee_angle, run_pose_candidates


class NonStandingPoseTests(unittest.TestCase):
    def test_extrema_link_to_frames_and_preserve_visibility_gaps(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video, model = root / "clip", root / "model"
            video.write_bytes(b"clip")
            model.write_bytes(b"model")
            report = {"attempt_id": "a", "review_run_id": "r", "pipeline_status": "review_only",
                      "source": {"sha256": hashlib.sha256(b"clip").hexdigest(), "frame_count": 7,
                                 "width": 100, "height": 100}}
            csv_path, summary = root / "pose.csv", root / "summary.json"

            def fake_run(*args, **kwargs):
                with csv_path.open("w", newline="", encoding="utf-8") as stream:
                    fields = ["frame_index", "pose_detected"] + [f"left_{joint}_{key}" for joint in ("hip", "knee", "ankle") for key in ("x", "y", "visibility")]
                    writer = csv.DictWriter(stream, fieldnames=fields)
                    writer.writeheader()
                    for frame in range(7):
                        writer.writerow({"frame_index": frame, "pose_detected": frame != 2,
                            "left_hip_x": .5, "left_hip_y": .2, "left_hip_visibility": 1,
                            "left_knee_x": .5, "left_knee_y": .5, "left_knee_visibility": 1,
                            "left_ankle_x": .5 if frame == 0 else .7,
                            "left_ankle_y": .8 if frame == 0 else .5, "left_ankle_visibility": 1})

            with patch("shotput_mlops.nonstanding_pose.subprocess.run", side_effect=fake_run):
                run_pose_candidates(video, model, report, csv_path, summary, root)
            import json
            result = json.loads(summary.read_text(encoding="utf-8"))
            self.assertEqual(result["pose_csv_sha256"], hashlib.sha256(csv_path.read_bytes()).hexdigest())
            left = result["projected_knee_angles"]["left"]
            self.assertEqual((left["minimum_frame"], left["maximum_frame"]), (1, 0))
            self.assertEqual(left["longest_contiguous_frames"], 4)

    def test_image_angle_uses_image_aspect_ratio_and_visibility(self):
        row = {"pose_detected": "True", "left_hip_x": "0.5", "left_hip_y": "0.3", "left_hip_visibility": "1",
               "left_knee_x": "0.5", "left_knee_y": "0.5", "left_knee_visibility": "1",
               "left_ankle_x": "0.6", "left_ankle_y": "0.5", "left_ankle_visibility": "1"}
        self.assertAlmostEqual(projected_knee_angle(row, "left", 1920, 1080), 90)
        row["left_ankle_visibility"] = "0.1"
        self.assertIsNone(projected_knee_angle(row, "left", 1920, 1080))

    def test_pose_output_is_tied_to_review_and_cannot_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video, model = root / "clip.mp4", root / "model.task"
            video.write_bytes(b"reviewed clip")
            model.write_bytes(b"model")
            report = {"attempt_id": "a", "review_run_id": "r", "pipeline_status": "review_only",
                      "source": {"sha256": hashlib.sha256(b"reviewed clip").hexdigest(), "frame_count": 2, "width": 100, "height": 100}}
            csv_path, summary = root / "pose.csv", root / "summary.json"

            def fake_run(*args, **kwargs):
                csv_path.write_text("frame_index,pose_detected\n0,True\n1,False\n", encoding="utf-8")

            with patch("shotput_mlops.nonstanding_pose.subprocess.run", side_effect=fake_run):
                run_pose_candidates(video, model, report, csv_path, summary, root)
                with self.assertRaises(FileExistsError):
                    run_pose_candidates(video, model, report, csv_path, summary, root)
            import json
            result = json.loads(summary.read_text(encoding="utf-8"))
            self.assertEqual(result["pose_detected_frames"], 1)
            self.assertEqual(result["status"], "unvalidated_model_candidates")
            self.assertNotIn("video_path", result)

    def test_changed_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video, model = root / "clip", root / "model"
            video.write_bytes(b"different")
            model.write_bytes(b"model")
            report = {"pipeline_status": "review_only", "source": {"sha256": "wrong", "frame_count": 1, "width": 100, "height": 100}}
            with self.assertRaisesRegex(ValueError, "changed"):
                run_pose_candidates(video, model, report, root / "out.csv", root / "summary", root)


if __name__ == "__main__":
    unittest.main()
