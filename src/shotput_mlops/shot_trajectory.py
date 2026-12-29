"""Quality-gated trajectory and landing estimates from reviewed 3D evidence."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


def _number(value: Any, field: str, *, nonnegative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{field} must be a finite number") from exc
    if not math.isfinite(result) or (nonnegative and result < 0):
        raise ValueError(f"{field} must be {'nonnegative and ' if nonnegative else ''}finite")
    return result


def _vector(value: Any, size: int, field: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise ValueError(f"{field} must have {size} coordinates")
    return [_number(v, field) for v in value]


def estimate_shot_trajectory(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Summarize observed 3D points and a reviewed first-ground-contact location.

    Position and uncertainty inputs must already be in the same calibrated
    throwing-area frame; no depth, contact, or landing is inferred from 2D.
    """
    if not isinstance(payload, Mapping):
        raise ValueError("payload must be an object")
    if type(payload.get("schema_version")) is not int or payload["schema_version"] != 1:
        raise ValueError("schema_version must be 1")
    attempt_id = payload.get("attempt_id")
    if not isinstance(attempt_id, str) or not attempt_id.strip():
        raise ValueError("attempt_id must be a non-empty string")
    result: dict[str, Any] = {
        "schema_version": 1, "attempt_id": attempt_id,
        "status": "insufficient_evidence", "official_distance_m": None,
    }
    for key, required, reason in (
        ("calibration_status", "validated", "Validated 3D spatial calibration is required."),
        ("geometry_status", "validated", "Validated throwing-area geometry is required."),
        ("track_status", "human_reviewed", "The 3D shot track must be human-reviewed."),
        ("first_contact_status", "human_confirmed", "First ground contact must be human-confirmed."),
    ):
        if payload.get(key) != required:
            result["reason"] = reason
            return result
    frame_name = payload.get("coordinate_frame")
    if not isinstance(frame_name, str) or not frame_name.strip():
        raise ValueError("coordinate_frame must be a non-empty string")
    frame_rate = _number(payload.get("frame_rate_hz"), "frame_rate_hz")
    if frame_rate <= 0:
        raise ValueError("frame_rate_hz must be positive")
    center = _vector(payload.get("circle_center_xy_m"), 2, "circle_center_xy_m")
    radius = _number(payload.get("circle_radius_m"), "circle_radius_m")
    if radius <= 0:
        raise ValueError("circle_radius_m must be positive")
    geometry_error = _number(payload.get("geometry_horizontal_error_bound_m"),
                             "geometry_horizontal_error_bound_m", nonnegative=True)
    landing_error = _number(payload.get("landing_horizontal_error_bound_m"),
                            "landing_horizontal_error_bound_m", nonnegative=True)
    contact_frame = payload.get("first_contact_frame")
    if type(contact_frame) is not int or contact_frame < 0:
        raise ValueError("first_contact_frame must be a nonnegative integer")
    evidence = payload.get("contact_evidence_frames")
    if (not isinstance(evidence, list) or not evidence or
            any(type(i) is not int or i < 0 for i in evidence) or contact_frame not in evidence):
        raise ValueError("contact_evidence_frames must include the first contact frame")
    landing = _vector(payload.get("first_contact_xy_m"), 2, "first_contact_xy_m")
    observations = payload.get("observations")
    if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
        raise ValueError("observations must be an array")
    trajectory = []
    last_frame = -1
    for index, point in enumerate(observations):
        if not isinstance(point, Mapping):
            raise ValueError(f"observations[{index}] must be an object")
        frame = point.get("frame_index")
        if type(frame) is not int or frame < 0 or frame <= last_frame:
            raise ValueError("observation frames must be nonnegative and strictly increasing")
        last_frame = frame
        confidence = _number(point.get("confidence"), "confidence")
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")
        if point.get("visible") is not True or confidence < 0.8:
            continue
        if frame < contact_frame:
            trajectory.append({"frame_index": frame, "time_s": frame / frame_rate,
                               "position_m": _vector(point.get("position_m"), 3, "position_m"),
                               "confidence": confidence})
    if len(trajectory) < 2:
        result["reason"] = "At least two qualified pre-contact trajectory points are required."
        return result
    distance = math.hypot(landing[0] - center[0], landing[1] - center[1]) - radius
    error = landing_error + geometry_error
    if not math.isfinite(distance) or not math.isfinite(error) or distance - error <= 0:
        result["reason"] = "Landing distance and uncertainty do not establish a point outside the circle."
        return result
    result.update({
        "status": "estimate", "coordinate_frame": frame_name,
        "calibration_status": "validated", "geometry_status": "validated",
        "track_status": "human_reviewed", "first_contact_status": "human_confirmed",
        "trajectory": trajectory, "first_contact_frame": contact_frame,
        "first_contact_time_s": contact_frame / frame_rate,
        "contact_evidence_frames": evidence, "landing_xy_m": landing,
        "estimated_distance_m": distance, "distance_error_bound_m": error,
        "distance_interval_m": [distance - error, distance + error],
        "distance_method": "horizontal distance from circle centre to reviewed contact point minus circle radius",
        "official_result": False,
    })
    return result
