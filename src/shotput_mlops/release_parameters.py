"""Conservative calibrated 3D shot-release parameter estimates."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np


def estimate_release_parameters(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Fit a release velocity vector only from validated 3D tracked positions."""
    if not isinstance(payload, Mapping):
        raise ValueError("payload must be an object")
    required = {
        "schema_version",
        "attempt_id",
        "coordinate_frame",
        "frame_rate_hz",
        "calibration_status",
        "track_status",
        "release_frame",
        "release_evidence_status",
        "observations",
    }
    missing = required - payload.keys()
    extra = payload.keys() - required
    if missing or extra:
        details = []
        if missing:
            details.append(f"missing {', '.join(sorted(missing))}")
        if extra:
            details.append(f"unexpected {', '.join(sorted(extra))}")
        raise ValueError(f"payload has {'; '.join(details)}")
    if payload["schema_version"] != 1:
        raise ValueError("schema_version must be 1")
    attempt_id = payload["attempt_id"]
    if not isinstance(attempt_id, str) or not attempt_id.strip():
        raise ValueError("attempt_id must be a non-empty identifier")
    frame_rate = payload["frame_rate_hz"]
    if (
        isinstance(frame_rate, bool)
        or not isinstance(frame_rate, (int, float))
        or not math.isfinite(float(frame_rate))
        or float(frame_rate) <= 0
    ):
        raise ValueError("frame_rate_hz must be positive and finite")
    frame_rate = float(frame_rate)
    if payload["calibration_status"] != "validated":
        return insufficient(
            "3D tracking requires validated camera calibration and spatial scale."
        )
    if payload["track_status"] != "human_reviewed":
        return insufficient("The 3D shot track is not human-reviewed.")
    if payload["release_evidence_status"] != "available":
        return insufficient("A human-confirmed release frame is required.")
    release_frame = payload["release_frame"]
    if isinstance(release_frame, bool) or not isinstance(release_frame, int):
        raise ValueError("release_frame must be an integer")

    coordinate_frame = payload["coordinate_frame"]
    if not isinstance(coordinate_frame, str) or not coordinate_frame.strip():
        raise ValueError("coordinate_frame must be a non-empty string")
    observations = payload["observations"]
    if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
        raise ValueError("observations must be an array")

    track: list[tuple[int, float, np.ndarray]] = []
    for index, observation in enumerate(observations):
        if not isinstance(observation, Mapping):
            raise ValueError(f"observations[{index}] must be an object")
        if set(observation) != {"frame_index", "position_m", "confidence", "visible"}:
            raise ValueError(
                f"observations[{index}] has unexpected or missing fields"
            )
        frame = observation["frame_index"]
        if isinstance(frame, bool) or not isinstance(frame, int) or frame < 0:
            raise ValueError(f"observations[{index}].frame_index is invalid")
        visible = observation["visible"]
        if not isinstance(visible, bool):
            raise ValueError(f"observations[{index}].visible must be boolean")
        confidence = observation["confidence"]
        if (
            visible
            and (
                isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not 0 <= float(confidence) <= 1
            )
        ):
            raise ValueError(
                f"observations[{index}].confidence must be between 0 and 1"
            )
        position = np.asarray(observation["position_m"], dtype=float)
        if not visible:
            continue
        if position.shape != (3,) or not np.isfinite(position).all():
            raise ValueError(
                f"observations[{index}].position_m must be a finite 3-vector"
            )
        track.append((frame, float(confidence), position))

    post_release = sorted(
        (row for row in track if row[0] >= release_frame),
        key=lambda row: row[0],
    )
    if len(post_release) < 3:
        return insufficient(
            "At least three visible, human-reviewed post-release 3D positions are required."
        )
    for previous, current in zip(post_release, post_release[1:]):
        if current[0] != previous[0] + 1:
            return insufficient(
                "Post-release 3D observations contain frame gaps."
            )

    times = np.asarray([
        (frame - release_frame) / frame_rate
        for frame, _, _ in post_release
    ])
    positions = np.asarray([position for _, _, position in post_release])
    if len(times) < 3:
        return insufficient("A three-frame trajectory segment is required.")

    design = np.vstack((np.ones(len(times)), times)).T
    coefficients = np.linalg.lstsq(design, positions, rcond=None)[0]
    release_position = coefficients[0]
    velocity = coefficients[1]
    speed = float(np.linalg.norm(velocity))
    if speed <= 0 or not math.isfinite(speed):
        return insufficient("The trajectory fit does not establish a non-zero velocity.")

    horizontal = float(np.linalg.norm(velocity[:2]))
    elevation = math.degrees(
        math.atan2(velocity[2], horizontal)
    ) if horizontal > 0 else 90.0
    horizontal_direction = math.degrees(
        math.atan2(velocity[1], velocity[0])
    )
    return {
        "schema_version": 1,
        "status": "estimate",
        "attempt_id": attempt_id,
        "coordinate_frame": coordinate_frame,
        "release_frame": release_frame,
        "release_position_m": release_position.tolist(),
        "velocity_m_s": velocity.tolist(),
        "speed_m_s": speed,
        "elevation_angle_deg": elevation,
        "horizontal_direction_deg": horizontal_direction,
        "fit": {
            "method": "ordinary_least_squares_linear_trajectory",
            "post_release_sample_count": len(post_release),
            "assumption": (
                "Short post-release segment is approximately linear; this is not "
                "a ballistic drag model."
            ),
        },
        "uncertainty": {
            "status": "not_quantified",
            "reason": "Calibration, tracking, and timing uncertainty must be propagated before use.",
        },
        "not_reported": ["official_distance", "physical_landing_point"],
    }


def insufficient(reason: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "insufficient_evidence",
        "release_position_m": None,
        "velocity_m_s": None,
        "speed_m_s": None,
        "elevation_angle_deg": None,
        "horizontal_direction_deg": None,
        "uncertainty": {
            "status": "insufficient_evidence",
            "reason": reason,
        },
        "reason": reason,
    }
