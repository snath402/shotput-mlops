"""Minimize and validate trajectory data before exposing it in the dashboard."""

import math
from typing import Any


def summarize_trajectory(record: dict[str, Any], attempt_id: str) -> dict[str, Any]:
    def insufficient(reason: str) -> dict[str, Any]:
        return {"availability_status": "available", "quality_status": "insufficient_evidence",
                "reason": reason, "values": None}

    if (type(record.get("schema_version")) is not int or record["schema_version"] != 1
            or record.get("attempt_id") != attempt_id or record.get("status") != "estimate"
            or record.get("calibration_status") != "validated"
            or record.get("geometry_status") != "validated"
            or record.get("track_status") != "human_reviewed"
            or record.get("first_contact_status") != "human_confirmed"
            or record.get("official_result") is not False
            or record.get("official_distance_m") is not None):
        return insufficient("Validated calibration, reviewed tracking and confirmed landing are required.")

    def finite(value: Any) -> bool:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        try:
            return math.isfinite(value)
        except OverflowError:
            return False

    distance, error, interval = (record.get("estimated_distance_m"),
                                 record.get("distance_error_bound_m"), record.get("distance_interval_m"))
    frame, evidence = record.get("first_contact_frame"), record.get("contact_evidence_frames")
    if (not finite(distance) or not finite(error) or distance <= 0 or error < 0
            or not isinstance(interval, list) or len(interval) != 2
            or not all(finite(v) for v in interval)
            or not math.isclose(interval[0], distance - error, abs_tol=1e-9)
            or not math.isclose(interval[1], distance + error, abs_tol=1e-9)
            or interval[0] <= 0 or type(frame) is not int or frame < 0
            or not isinstance(evidence, list) or frame not in evidence
            or any(type(v) is not int or v < 0 for v in evidence)):
        return insufficient("Landing frame, estimate or uncertainty bounds are invalid.")
    return {"availability_status": "available", "quality_status": "estimate",
            "reason": "Reviewed 3D estimate; this is not an official distance.",
            "calibration_status": "validated", "uncertainty_status": "bounded",
            "values": {"estimated_distance_m": distance, "distance_interval_m": interval,
                       "first_contact_frame": frame, "contact_evidence_frames": evidence}}
