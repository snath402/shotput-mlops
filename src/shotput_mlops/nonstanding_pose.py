"""Experimental whole-clip 2D pose candidate extraction for reviewed throws."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any


def projected_knee_angle(row: dict[str, str], side: str, width: int, height: int) -> float | None:
    """Return an unvalidated image-plane angle for visible candidate landmarks."""
    if row.get("pose_detected") != "True":
        return None
    points = []
    for joint in ("hip", "knee", "ankle"):
        prefix = f"{side}_{joint}"
        try:
            x, y, visibility = (float(row[f"{prefix}_{key}"]) for key in ("x", "y", "visibility"))
        except (KeyError, ValueError, TypeError):
            return None
        if (not all(math.isfinite(v) for v in (x, y, visibility))
                or not 0 <= x <= 1 or not 0 <= y <= 1 or not 0.8 <= visibility <= 1):
            return None
        points.append((x * width, y * height))
    hip, knee, ankle = points
    a = (hip[0] - knee[0], hip[1] - knee[1])
    b = (ankle[0] - knee[0], ankle[1] - knee[1])
    lengths = math.hypot(*a) * math.hypot(*b)
    if lengths < 1e-9:
        return None
    cosine = max(-1.0, min(1.0, (a[0] * b[0] + a[1] * b[1]) / lengths))
    return math.degrees(math.acos(cosine))


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run_pose_candidates(video: Path, model: Path, report: dict[str, Any],
                        output_csv: Path, output_summary: Path, root: Path) -> None:
    """Track a reviewed clip; generated coordinates are unvalidated candidates."""
    source = report["source"]
    count = source["frame_count"]
    width, height = source.get("width"), source.get("height")
    if (type(count) is not int or count < 1 or report.get("pipeline_status") != "review_only"
            or type(width) is not int or width < 1 or type(height) is not int or height < 1
            or not model.is_file() or _digest(video) != source["sha256"]):
        raise ValueError("Reviewed source or pose model is missing or has changed")
    if output_summary.exists():
        raise FileExistsError("Pose output already exists for this review packet")
    model_digest = _digest(model)
    # Reserve the CSV name, so a retry cannot overwrite an earlier result.
    with output_csv.open("x", encoding="utf-8"):
        pass
    script = Path(__file__).resolve().parents[2] / "scripts" / "track_pose_window.py"
    subprocess.run([sys.executable, str(script), "--video", str(video), "--model", str(model),
                    "--output", str(output_csv), "--start-frame", "0", "--end-frame", str(count - 1)],
                   cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                   text=True, timeout=3600, check=True)
    if _digest(video) != source["sha256"]:
        raise ValueError("Source video changed while pose candidates were generated")
    if _digest(model) != model_digest:
        raise ValueError("Pose model changed while pose candidates were generated")
    detected = 0
    row_count = 0
    angles: dict[str, list[tuple[int, float]]] = {"left": [], "right": []}
    with output_csv.open(newline="", encoding="utf-8") as stream:
        rows = csv.DictReader(stream)
        for index, row in enumerate(rows):
            if index >= count or row.get("frame_index") != str(index) or row.get("pose_detected") not in {"True", "False"}:
                raise ValueError("Pose output has missing, unordered, or invalid frames")
            detected += row["pose_detected"] == "True"
            for side in angles:
                angle = projected_knee_angle(row, side, width, height)
                if angle is not None:
                    angles[side].append((index, angle))
            row_count += 1
        if row_count != count:
            raise ValueError("Pose output frame count does not match the reviewed clip")
    def angle_summary(values: list[tuple[int, float]]) -> dict[str, Any]:
        if len(values) < 5:
            return {"status": "insufficient_evidence", "sample_count": len(values), "range_deg": None}
        minimum = min(values, key=lambda item: item[1])
        maximum = max(values, key=lambda item: item[1])
        longest = current = 0
        previous = None
        for frame_index, _ in values:
            current = current + 1 if previous is not None and frame_index == previous + 1 else 1
            longest = max(longest, current)
            previous = frame_index
        return {"status": "unvalidated_candidates", "sample_count": len(values),
                "range_deg": [minimum[1], maximum[1]], "minimum_frame": minimum[0],
                "maximum_frame": maximum[0], "longest_contiguous_frames": longest}

    summary = {
        "schema_version": 1, "attempt_id": report["attempt_id"],
        "review_run_id": report["review_run_id"], "video_sha256": source["sha256"],
        "model_sha256": model_digest, "pose_csv_sha256": _digest(output_csv), "frame_count": count,
        "pose_detected_frames": detected, "status": "unvalidated_model_candidates",
        "projected_knee_angles": {side: angle_summary(values) for side, values in angles.items()},
        "reason": "Whole-clip 2D pose candidates require human review; the clip is not segmented into throws, and detection is not anatomical accuracy, a technique score, or a rule decision.",
    }
    with output_summary.open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2)
        stream.write("\n")
