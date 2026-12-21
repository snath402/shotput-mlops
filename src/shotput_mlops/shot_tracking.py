"""Conservative processing of manually reviewed shot-position evidence."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any


_OBSERVATION_SOURCES = {"human_confirmed", "model_candidate"}
_RELEASE_OUTCOMES = {"visible", "ambiguous", "not_visible", "not_observed"}
_TIME_BASES = {"constant_frame_rate", "variable_or_unknown"}
_CAMERA_MOTION_STATES = {"stable", "compensated", "unknown"}
_CAMERA_MOTION_SOURCES = {"human_confirmed", "unknown"}


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _finite_number(value: object) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _frame_index(value: object, field: str, frame_count: int) -> int:
    if not _is_int(value) or value < 0 or value >= frame_count:
        raise ValueError(f"{field} must be a zero-based frame within frame_count")
    return value


def _check_keys(value: Mapping[str, Any], required: set[str], field: str) -> None:
    missing = required - value.keys()
    extra = value.keys() - required
    if missing or extra:
        detail = []
        if missing:
            detail.append(f"missing {', '.join(sorted(missing))}")
        if extra:
            detail.append(f"unexpected {', '.join(sorted(extra))}")
        raise ValueError(f"{field} has {'; '.join(detail)}")


def analyze_shot_review(review: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a review record and derive only gated 2D shot-track evidence.

    This function does not detect or track a shot in video. Coordinates must be
    supplied by a reviewer; model candidates are retained but never promoted to
    qualified trajectory evidence.
    """
    if not isinstance(review, Mapping):
        raise ValueError("review must be an object")
    _check_keys(
        review,
        {
            "schema_version", "attempt_id", "frame_count", "frame_rate_hz",
            "time_base", "image_size_px", "camera_motion_status",
            "camera_motion_source", "observations", "release",
        },
        "review",
    )
    if review.get("schema_version") != 1 or type(review.get("schema_version")) is not int:
        raise ValueError("schema_version must be 1")
    attempt_id = review.get("attempt_id")
    if not isinstance(attempt_id, str) or not attempt_id.strip():
        raise ValueError("attempt_id must be a non-empty pseudonymous identifier")

    frame_count = review.get("frame_count")
    if not _is_int(frame_count) or frame_count <= 0:
        raise ValueError("frame_count must be a positive integer")

    fps = review.get("frame_rate_hz")
    if fps is not None and (not _finite_number(fps) or float(fps) <= 0):
        raise ValueError("frame_rate_hz must be positive and finite, or null")
    time_base = review.get("time_base")
    if not isinstance(time_base, str) or time_base not in _TIME_BASES:
        raise ValueError("time_base must be constant_frame_rate or variable_or_unknown")

    image_size = review.get("image_size_px")
    if image_size is not None:
        if (
            not isinstance(image_size, (list, tuple))
            or len(image_size) != 2
            or any(not _is_int(dimension) or dimension <= 0 for dimension in image_size)
        ):
            raise ValueError("image_size_px must be [width, height] of positive integers, or null")
        width, height = image_size
    else:
        width = height = None

    camera_motion = review.get("camera_motion_status")
    if not isinstance(camera_motion, str) or camera_motion not in _CAMERA_MOTION_STATES:
        raise ValueError("camera_motion_status must be stable, compensated, or unknown")
    camera_motion_source = review.get("camera_motion_source")
    if (
        not isinstance(camera_motion_source, str)
        or camera_motion_source not in _CAMERA_MOTION_SOURCES
    ):
        raise ValueError("camera_motion_source must be human_confirmed or unknown")

    raw_observations = review.get("observations")
    if not isinstance(raw_observations, list):
        raise ValueError("observations must be an array")
    observations: list[dict[str, Any]] = []
    seen_frames: set[int] = set()
    for row_number, raw in enumerate(raw_observations):
        field = f"observations[{row_number}]"
        if not isinstance(raw, Mapping):
            raise ValueError(f"{field} must be an object")
        _check_keys(
            raw,
            {
                "frame_index", "x_px", "y_px", "visibility", "source",
                "confidence",
            },
            field,
        )
        frame = _frame_index(raw.get("frame_index"), f"{field}.frame_index", frame_count)
        if frame in seen_frames:
            raise ValueError(f"duplicate observation for frame {frame}")
        seen_frames.add(frame)

        visibility = raw.get("visibility")
        if visibility not in ("visible", "not_visible"):
            raise ValueError(f"{field}.visibility must be visible or not_visible")
        source = raw.get("source")
        if not isinstance(source, str) or source not in _OBSERVATION_SOURCES:
            raise ValueError(f"{field}.source must be human_confirmed or model_candidate")
        x_px, y_px = raw.get("x_px"), raw.get("y_px")
        if visibility == "visible":
            if not _finite_number(x_px) or not _finite_number(y_px):
                raise ValueError(f"{field} visible coordinates must be finite numbers")
            if width is not None and not (0 <= x_px < width and 0 <= y_px < height):
                raise ValueError(f"{field} coordinates must be inside image_size_px")
            x_px, y_px = float(x_px), float(y_px)
        elif x_px is not None or y_px is not None:
            raise ValueError(f"{field} not_visible coordinates must both be null")

        confidence = raw.get("confidence")
        if confidence is not None and (
            not _finite_number(confidence) or not 0 <= float(confidence) <= 1
        ):
            raise ValueError(f"{field}.confidence must be between 0 and 1, or null")
        observations.append({
            "frame_index": frame,
            "x_px": x_px,
            "y_px": y_px,
            "visibility": visibility,
            "source": source,
            "confidence": None if confidence is None else float(confidence),
        })

    release = review.get("release")
    if not isinstance(release, Mapping):
        raise ValueError("release must be an object")
    _check_keys(
        release,
        {"outcome", "frame_index", "last_contact_frame", "source"},
        "release",
    )
    outcome = release.get("outcome")
    if not isinstance(outcome, str) or outcome not in _RELEASE_OUTCOMES:
        raise ValueError("release.outcome must be visible, ambiguous, not_visible, or not_observed")
    release_source = release.get("source")
    if release_source not in (*_OBSERVATION_SOURCES, None):
        raise ValueError("release.source must be human_confirmed, model_candidate, or null")
    release_frame = release.get("frame_index")
    last_contact_frame = release.get("last_contact_frame")
    if outcome == "visible":
        release_frame = _frame_index(release_frame, "release.frame_index", frame_count)
        if last_contact_frame is not None:
            last_contact_frame = _frame_index(
                last_contact_frame, "release.last_contact_frame", frame_count
            )
            if last_contact_frame >= release_frame:
                raise ValueError("last_contact_frame must precede release.frame_index")
    elif release_frame is not None or last_contact_frame is not None:
        raise ValueError("non-visible release outcomes must not contain candidate frame indices")

    if outcome == "visible" and release_source == "human_confirmed":
        release_status = "available"
        release_reason = "Human-confirmed first-separation frame; this is not a speed or angle estimate."
    else:
        release_status = "insufficient_evidence"
        if outcome != "visible":
            release_reason = f"Release outcome is {outcome}; no frame is asserted."
        elif release_source == "model_candidate":
            release_reason = "Model candidate requires human review; no release is confirmed."
        else:
            release_reason = "A human-confirmed visible release frame is required."

    visible_observations = sorted(
        (row for row in observations if row["visibility"] == "visible"),
        key=lambda row: row["frame_index"],
    )
    trajectory_reason: str | None = None
    if len(visible_observations) < 3:
        trajectory_reason = "At least three visible shot positions are required."
    elif any(row["source"] != "human_confirmed" for row in visible_observations):
        trajectory_reason = "Model candidate positions require human review."
    elif image_size is None:
        trajectory_reason = "Image dimensions are missing; coordinate bounds cannot be checked."
    elif time_base != "constant_frame_rate" or fps is None:
        trajectory_reason = "A known constant frame rate is required for image-space timing."
    elif camera_motion not in ("stable", "compensated"):
        trajectory_reason = "Camera motion is unknown; image-space displacement is not interpretable."
    elif camera_motion_source != "human_confirmed":
        trajectory_reason = "Camera-motion status is not human-confirmed."
    elif any(
        current["frame_index"] != previous["frame_index"] + 1
        for previous, current in zip(visible_observations, visible_observations[1:])
    ):
        trajectory_reason = "Shot observations contain frame gaps; continuity is not established."

    trajectory: dict[str, Any] = {
        "status": "insufficient_evidence",
        "reason": trajectory_reason,
        "coordinate_space": "image_px",
        "points": [
            {
                "frame_index": row["frame_index"],
                "timestamp_seconds": (
                    row["frame_index"] / float(fps)
                    if time_base == "constant_frame_rate" and fps is not None
                    else None
                ),
                "x_px": row["x_px"],
                "y_px": row["y_px"],
                "source": row["source"],
            }
            for row in observations
        ],
        "segments": [],
        "physical_speed_m_s": None,
        "physical_acceleration_m_s2": None,
    }
    if trajectory_reason is None:
        segments = []
        for previous, current in zip(visible_observations, visible_observations[1:]):
            dx = current["x_px"] - previous["x_px"]
            dy = current["y_px"] - previous["y_px"]
            dt = (current["frame_index"] - previous["frame_index"]) / float(fps)
            segments.append({
                "start_frame": previous["frame_index"],
                "end_frame": current["frame_index"],
                "displacement_px": math.hypot(dx, dy),
                "image_speed_px_s": math.hypot(dx, dy) / dt,
            })
        trajectory.update({
            "status": "qualified",
            "reason": (
                "Human-reviewed 2D image-space track with constant-frame-rate timing "
                "and stable or compensated camera motion; not a physical trajectory."
            ),
            "segments": segments,
        })

    visible_observations = [
        row for row in observations if row["visibility"] == "visible"
    ]
    missing_intervals: list[dict[str, int]] = []
    run_start: int | None = None
    for frame_index in range(frame_count):
        present = any(row["frame_index"] == frame_index for row in visible_observations)
        if not present and run_start is None:
            run_start = frame_index
        if present and run_start is not None:
            missing_intervals.append({
                "start_frame": run_start,
                "end_frame": frame_index - 1,
            })
            run_start = None
    if run_start is not None:
        missing_intervals.append({
            "start_frame": run_start,
            "end_frame": frame_count - 1,
        })

    confidence_values = [
        float(row["confidence"])
        for row in visible_observations
        if row["confidence"] is not None
    ]
    track_sources = {row["source"] for row in visible_observations}
    track_quality = {
        "track_status": (
            "human_reviewed"
            if visible_observations
            and track_sources == {"human_confirmed"}
            else "insufficient_evidence"
        ),
        "visible_frame_count": len(visible_observations),
        "missing_track_intervals": missing_intervals,
        "identity_status": (
            "single_reviewed_identity"
            if visible_observations and track_sources == {"human_confirmed"}
            else "identity_not_confirmed"
        ),
        "mean_confidence": (
            sum(confidence_values) / len(confidence_values)
            if confidence_values
            else None
        ),
        "confidence_source": (
            "review_observation_confidence"
            if confidence_values
            else "not_recorded"
        ),
        "reason": (
            "All supplied visible observations are human-confirmed as one track."
            if visible_observations and track_sources == {"human_confirmed"}
            else "Automatic/model points or missing observations prevent an identity-confirmed track."
        ),
    }

    return {
        "schema_version": 1,
        "attempt_id": attempt_id,
        "track_quality": track_quality,
        "release": {
            "status": release_status,
            "outcome": outcome,
            "frame_index": release_frame,
            "last_contact_frame": last_contact_frame,
            "source": release_source,
            "reason": release_reason,
        },
        "trajectory": trajectory,
    }
