"""Quality-gated temporal kinematics for review of tracked pose data."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Sequence

import numpy as np


DEFAULT_FILTER_WINDOW = 5
DEFAULT_MIN_CONTIGUOUS_SAMPLES = 5


@dataclass(frozen=True)
class KinematicSeries:
    values_deg: tuple[float | None, ...]
    velocity_deg_s: tuple[float | None, ...]
    acceleration_deg_s2: tuple[float | None, ...]
    status: str
    reason: str
    peak_velocity_time_s: float | None
    peak_velocity_direction: str | None


def _finite_float(value: object) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _moving_average(values: np.ndarray, window: int) -> np.ndarray:
    if window < 3 or window % 2 == 0:
        raise ValueError("filter window must be an odd integer >= 3")
    radius = window // 2
    weights = np.ones(window, dtype=float)
    if window == 5:
        weights = np.asarray((1.0, 2.0, 3.0, 2.0, 1.0), dtype=float)
    weights /= weights.sum()
    filtered = np.full(values.shape, np.nan, dtype=float)
    for index in range(len(values)):
        start = max(0, index - radius)
        end = min(len(values), index + radius + 1)
        segment = values[start:end]
        actual_weights = weights[
            radius - (index - start):radius + (end - index)
        ]
        usable = np.isfinite(segment)
        if usable.any():
            weighted = segment[usable] * actual_weights[usable]
            denominator = actual_weights[usable].sum()
            if denominator > 0:
                filtered[index] = weighted.sum() / denominator
    return filtered


def compute_angular_kinematics(
    time_seconds: Sequence[object],
    angle_deg: Sequence[object],
    *,
    signal_name: str,
    filter_window: int = DEFAULT_FILTER_WINDOW,
    min_contiguous_samples: int = DEFAULT_MIN_CONTIGUOUS_SAMPLES,
) -> KinematicSeries:
    """Compute filtered angular velocity and acceleration from 2D or 3D angles.

    This function only estimates temporal changes. It does not infer torque,
    force, or anatomical validity from image-space angles.
    """
    if len(time_seconds) != len(angle_deg):
        raise ValueError("time_seconds and angle_deg must have equal lengths")
    if filter_window < 3 or filter_window % 2 == 0:
        raise ValueError("filter window must be an odd integer >= 3")
    if min_contiguous_samples < 3:
        raise ValueError("min_contiguous_samples must be at least 3")
    times = np.asarray([_finite_float(value) for value in time_seconds], dtype=float)
    angles = np.asarray([_finite_float(value) for value in angle_deg], dtype=float)
    if len(times) < min_contiguous_samples:
        return KinematicSeries(
            tuple(_optional(angle) for angle in angles),
            tuple(None for _ in times),
            tuple(None for _ in times),
            "insufficient_evidence",
            f"{signal_name} has fewer than {min_contiguous_samples} samples.",
            None,
            None,
        )
    finite_times = np.isfinite(times)
    if not finite_times.all():
        return KinematicSeries(
            tuple(_optional(angle) for angle in angles),
            tuple(None for _ in times),
            tuple(None for _ in times),
            "insufficient_evidence",
            f"{signal_name} contains non-finite timestamps.",
            None,
            None,
        )
    if np.any(np.diff(times) <= 0):
        raise ValueError("time_seconds must be strictly increasing")
    median_step = float(np.median(np.diff(times)))
    if median_step <= 0 or not math.isfinite(median_step):
        raise ValueError("Sampling interval must be positive")

    raw = np.asarray(angles, dtype=float)
    if np.isfinite(raw).any():
        raw = np.rad2deg(np.unwrap(np.deg2rad(raw), discont=np.pi))
    velocity = np.full(len(times), np.nan, dtype=float)
    acceleration = np.full(len(times), np.nan, dtype=float)

    usable = np.isfinite(raw)
    starts = np.flatnonzero(usable & ~np.r_[False, usable[:-1]])
    ends = np.flatnonzero(usable & ~np.r_[usable[1:], False])
    filtered_whole = np.full(len(times), np.nan, dtype=float)

    adequate_segment = False
    for start, end in zip(starts, ends):
        count = end - start + 1
        if count < min_contiguous_samples:
            continue
        adequate_segment = True
        segment_times = times[start:end + 1]
        segment_values = raw[start:end + 1]
        if np.max(np.diff(segment_times)) / median_step > 2.5:
            continue
        filtered = _moving_average(segment_values, filter_window)
        filtered_whole[start:end + 1] = filtered
        if count >= 3:
            segment_velocity = np.gradient(filtered, segment_times, edge_order=2)
            segment_acceleration = np.gradient(
                segment_velocity, segment_times, edge_order=2
            )
            velocity[start:end + 1] = segment_velocity
            acceleration[start:end + 1] = segment_acceleration

    if not adequate_segment:
        return KinematicSeries(
            tuple(_optional(angle) for angle in angles),
            tuple(None for _ in times),
            tuple(None for _ in times),
            "insufficient_evidence",
            f"{signal_name} has no contiguous segment with at least "
            f"{min_contiguous_samples} adequately sampled values.",
            None,
            None,
        )

    peak_index = int(np.nanargmax(np.abs(velocity))) if np.isfinite(velocity).any() else None
    peak_time = None
    peak_direction = None
    if peak_index is not None:
        peak_time = float(times[peak_index])
        peak_direction = "positive" if velocity[peak_index] >= 0 else "negative"

    return KinematicSeries(
        tuple(_optional(value) for value in filtered_whole),
        tuple(_optional(value) for value in velocity),
        tuple(_optional(value) for value in acceleration),
        "available",
        (
            f"{signal_name} derivatives use a {filter_window}-sample centered "
            f"moving average and frame-time gradients; image-space angles are "
            "not anatomical 3D measurements."
        ),
        peak_time,
        peak_direction,
    )


def kinematics_metadata(
    frame_rate_hz: float,
    *,
    filter_window: int = DEFAULT_FILTER_WINDOW,
    min_contiguous_samples: int = DEFAULT_MIN_CONTIGUOUS_SAMPLES,
) -> dict[str, object]:
    if not math.isfinite(frame_rate_hz) or frame_rate_hz <= 0:
        raise ValueError("frame_rate_hz must be positive and finite")
    return {
        "units": {
            "angle_deg": "degrees",
            "angular_velocity_deg_s": "degrees/second",
            "angular_acceleration_deg_s2": "degrees/second^2",
            "time_s": "seconds",
        },
        "coordinate_conventions": (
            "Temporal derivatives are for the available 2D or calibrated 3D angle "
            "series. 3D status must be documented separately."
        ),
        "frame_rate_hz": float(frame_rate_hz),
        "filter": {
            "type": "centered_weighted_moving_average",
            "window_samples": filter_window,
            "weights": [1, 2, 3, 2, 1] if filter_window == 5 else None,
        },
        "derivative_method": "numpy.gradient first/second derivative",
        "min_contiguous_samples": min_contiguous_samples,
        "quality_rule": (
            "Derivatives are withheld for segments with missing timestamps, "
            "irregular large gaps, low sample count, or insufficient quality."
        ),
        "not_reported": ["joint torque", "joint moment", "ground reaction force"],
    }


def coordination_timing(
    peak_times_s: dict[str, float | None],
    *,
    reference_segment: str = "release",
) -> dict[str, object]:
    """Summarize peak angular-velocity timing relative to release or a named reference."""
    known_peaks = {
        name: time
        for name, time in peak_times_s.items()
        if time is not None and math.isfinite(time)
    }
    reference_time = known_peaks.get(reference_segment)
    offsets = {
        name: float(time - reference_time)
        for name, time in known_peaks.items()
        if reference_time is not None and name != reference_segment
    }
    return {
        "status": (
            "available"
            if len(known_peaks) >= 2 and reference_time is not None
            else "insufficient_evidence"
        ),
        "reference_segment": reference_segment,
        "reference_time_s": reference_time,
        "peak_times_s": known_peaks,
        "offset_from_reference_s": offsets,
        "reason": (
            "Peak angular-velocity timing is relative to the named reference "
            "and is not a technique score."
            if known_peaks
            else "No adequate angular-velocity segment supplied a peak time."
        ),
    }


def _optional(value: float) -> float | None:
    return float(value) if math.isfinite(float(value)) else None
