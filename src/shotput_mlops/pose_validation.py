"""Compare image-plane angle candidates with independently reviewed frames."""
from __future__ import annotations

import math
from statistics import median
from typing import Any, Mapping


def evaluate_projected_angles(record: Mapping[str, Any]) -> dict[str, Any]:
    """Report paired 2D angle errors and missing predictions, not 3D accuracy."""
    attempt, frame_count = record.get("attempt_id"), record.get("frame_count")
    side, samples = record.get("side"), record.get("reviewed_samples")
    if (not isinstance(attempt, str) or not attempt.strip() or type(frame_count) is not int
            or frame_count <= 0 or side not in ("left", "right")
            or record.get("independent_review_confirmed") is not True
            or not isinstance(samples, list) or not samples):
        raise ValueError("Independent reviewed samples, attempt, side, and frame count are required")
    seen: set[int] = set()
    errors: list[float] = []
    for item in samples:
        if not isinstance(item, dict):
            raise ValueError("Each sample must be an object")
        frame = item.get("frame")
        if type(frame) is not int or not 0 <= frame < frame_count or frame in seen:
            raise ValueError("Reviewed sample frames must be unique and within the recording")
        seen.add(frame)
        reference, predicted = item.get("reference_deg"), item.get("predicted_deg")
        for value in (reference, predicted):
            if value is not None and (type(value) not in (int, float)
                    or not 0 <= value <= 180 or not math.isfinite(value)):
                raise ValueError("Angles must be finite degrees from 0 to 180 or null")
        if reference is None:
            raise ValueError("Every reviewed sample requires a reference angle")
        if predicted is not None:
            errors.append(abs(predicted - reference))
    return {"attempt_id": attempt, "side": side, "reviewed_frames": len(samples),
            "paired_frames": len(errors), "missing_prediction_frames": len(samples) - len(errors),
            "mean_absolute_error_deg": sum(errors) / len(errors) if errors else None,
            "median_absolute_error_deg": median(errors) if errors else None,
            "maximum_absolute_error_deg": max(errors) if errors else None,
            "limitations": "Agreement with supplied image-plane references only; this is not anatomical 3D accuracy or population validation."}
