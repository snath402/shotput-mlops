"""Experimental motion candidates in a reviewer-selected video region."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from shotput_mlops.nonstanding_pose import _digest


def detect_region_motion(video: Path, report: dict[str, Any], region: list[float],
                         region_label: str, output: Path) -> None:
    """Find changed pixels in a fixed image region; this never detects contact."""
    if (region_label not in {"stopboard", "circle_boundary", "landing_area"}
            or len(region) != 4 or any(type(x) not in (float, int) or not 0 <= x <= 1 for x in region)):
        raise ValueError("A valid normalized region and supported label are required")
    left, top, right, bottom = region
    if right <= left or bottom <= top:
        raise ValueError("Region bounds must be ordered and have positive area")
    source = report["source"]
    if report.get("pipeline_status") != "review_only" or _digest(video) != source["sha256"]:
        raise ValueError("The reviewed video is missing or has changed")
    capture = cv2.VideoCapture(str(video))
    ranges: list[list[int]] = []
    details: list[dict[str, Any]] = []
    detected_count = 0
    segment_count = 0
    current_start: int | None = None
    peak_fraction = 0.0
    peak_frame = 0
    total = 0
    try:
        if not capture.isOpened():
            raise ValueError("Could not open video")
        previous = None
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            height, width = frame.shape[:2]
            x0, x1 = int(left * width), int(right * width)
            y0, y1 = int(top * height), int(bottom * height)
            if x1 - x0 < 4 or y1 - y0 < 4:
                raise ValueError("Region must be at least four pixels wide and high")
            gray = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (5, 5), 0)
            moving = False
            changed_fraction = 0.0
            if previous is not None:
                difference = cv2.absdiff(previous, gray)
                changed_fraction = float(np.count_nonzero(difference > 20)) / difference.size
                moving = changed_fraction >= 0.04
            if moving:
                detected_count += 1
                if current_start is None:
                    current_start = max(0, total - 1)
                    peak_fraction = changed_fraction
                    peak_frame = total
                elif changed_fraction > peak_fraction:
                    peak_fraction = changed_fraction
                    peak_frame = total
            elif current_start is not None:
                segment_count += 1
                if len(ranges) < 100:
                    ranges.append([current_start, total - 1])
                    details.append({"peak_frame": peak_frame, "peak_changed_fraction": peak_fraction})
                current_start = None
            previous = gray
            total += 1
        if current_start is not None:
            segment_count += 1
            if len(ranges) < 100:
                ranges.append([current_start, total - 1])
                details.append({"peak_frame": peak_frame, "peak_changed_fraction": peak_fraction})
    finally:
        capture.release()
    if total != source["frame_count"] or _digest(video) != source["sha256"]:
        raise ValueError("Decoded frames or video identity do not match the review packet")
    result = {
        "schema_version": 1, "attempt_id": report["attempt_id"],
        "review_run_id": report["review_run_id"], "video_sha256": source["sha256"],
        "region_label": region_label, "region": region, "frame_count": total,
        "candidate_ranges": ranges, "motion_frame_count": detected_count,
        "candidate_details": details,
        "truncated": segment_count > len(ranges),
        "status": "unvalidated_motion_candidates",
        "limitations": "Pixel motion in a manually selected region does not establish contact, a rule breach, or an official result. Camera motion, lighting and unrelated objects can trigger candidates; absence of candidates does not establish compliance.",
    }
    with output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
