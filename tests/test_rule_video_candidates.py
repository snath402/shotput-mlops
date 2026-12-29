import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from shotput_mlops.rule_video_candidates import detect_region_motion


class RuleVideoCandidateTests(unittest.TestCase):
    def test_motion_candidates_are_localized_and_never_claim_contact(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video, output = root / "clip.avi", root / "candidates.json"
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (100, 100))
            self.assertTrue(writer.isOpened())
            for i in range(5):
                frame = np.zeros((100, 100, 3), dtype=np.uint8)
                if i >= 2:
                    frame[20:60, 20:60] = 255
                writer.write(frame)
            writer.release()
            report = {"attempt_id": "a", "review_run_id": "r", "pipeline_status": "review_only",
                      "source": {"sha256": hashlib.sha256(video.read_bytes()).hexdigest(), "frame_count": 5}}
            detect_region_motion(video, report, [0, 0, 1, 1], "stopboard", output)
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["candidate_ranges"], [[1, 2]])
            self.assertEqual(result["candidate_details"][0]["peak_frame"], 2)
            self.assertGreater(result["candidate_details"][0]["peak_changed_fraction"], 0.04)
            self.assertEqual(result["status"], "unvalidated_motion_candidates")
            self.assertIn("does not establish contact", result["limitations"])
            with self.assertRaises(FileExistsError):
                detect_region_motion(video, report, [0, 0, 1, 1], "stopboard", output)


if __name__ == "__main__":
    unittest.main()
