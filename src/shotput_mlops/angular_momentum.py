"""Conservative whole-body angular-momentum estimation from validated 3D inputs."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np


def _finite_vector(value: object, length: int = 3) -> np.ndarray:
    array = np.asarray(value, dtype=float)
    if array.shape != (length,) or not np.isfinite(array).all():
        raise ValueError(f"value must be a finite {length}-vector")
    return array


def estimate_whole_body_angular_momentum(
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Estimate whole-body angular momentum with explicit assumptions.

    This prototype requires validated 3D segment kinematics and anthropometry.
    It does not infer 3D quantities from 2D pose or hip-pivot proxies.
    """
    required = {
        "schema_version",
        "attempt_id",
        "kinematics_status",
        "anthropometry_status",
        "coordinate_frame",
        "reference_point_m",
        "segments",
    }
    if not isinstance(payload, Mapping):
        raise ValueError("payload must be an object")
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
    if not isinstance(payload["attempt_id"], str) or not payload["attempt_id"].strip():
        raise ValueError("attempt_id must be a non-empty pseudonymous identifier")
    if payload["kinematics_status"] != "validated":
        return insufficient("Validated 3D segment kinematics are required.")
    if payload["anthropometry_status"] != "validated":
        return insufficient("Validated segment anthropometry is required.")

    reference = _finite_vector(payload["reference_point_m"])
    coordinate_frame = payload["coordinate_frame"]
    if not isinstance(coordinate_frame, str) or not coordinate_frame.strip():
        raise ValueError("coordinate_frame must be a non-empty string")
    raw_segments = payload["segments"]
    if not isinstance(raw_segments, Sequence) or isinstance(raw_segments, (str, bytes)):
        raise ValueError("segments must be an array")
    if len(raw_segments) == 0:
        return insufficient("At least one segment is required.")

    total = np.zeros(3, dtype=float)
    rotational = np.zeros(3, dtype=float)
    translational = np.zeros(3, dtype=float)
    uncertainty_components: list[np.ndarray] = []
    segment_reports: list[dict[str, Any]] = []

    for index, segment in enumerate(raw_segments):
        if not isinstance(segment, Mapping):
            raise ValueError(f"segments[{index}] must be an object")
        required_segment = {
            "segment_id",
            "mass_kg",
            "centre_of_mass_m",
            "centre_of_mass_velocity_m_s",
            "inertia_tensor_kg_m2",
            "angular_velocity_rad_s",
        }
        missing_segment = required_segment - segment.keys()
        extra_segment = segment.keys() - required_segment
        if missing_segment or extra_segment:
            details = []
            if missing_segment:
                details.append(f"missing {', '.join(sorted(missing_segment))}")
            if extra_segment:
                details.append(f"unexpected {', '.join(sorted(extra_segment))}")
            raise ValueError(
                f"segments[{index}] has {'; '.join(details)}"
            )
        segment_id = segment["segment_id"]
        if not isinstance(segment_id, str) or not segment_id.strip():
            raise ValueError(f"segments[{index}].segment_id must be non-empty")

        mass = segment["mass_kg"]
        if (
            isinstance(mass, bool)
            or not isinstance(mass, (int, float))
            or not math.isfinite(float(mass))
            or float(mass) <= 0
        ):
            raise ValueError(f"segments[{index}].mass_kg must be positive and finite")
        mass = float(mass)
        com = _finite_vector(segment["centre_of_mass_m"])
        velocity = _finite_vector(segment["centre_of_mass_velocity_m_s"])
        omega = _finite_vector(segment["angular_velocity_rad_s"])
        inertia = np.asarray(segment["inertia_tensor_kg_m2"], dtype=float)
        if (
            inertia.shape != (3, 3)
            or not np.isfinite(inertia).all()
            or not np.allclose(inertia, inertia.T, atol=1e-9)
            or np.linalg.eigvalsh(inertia).min() < 0
        ):
            raise ValueError(
                f"segments[{index}].inertia_tensor_kg_m2 must be finite, "
                "symmetric, and positive semidefinite"
            )

        lever_arm = com - reference
        segment_rotational = inertia @ omega
        segment_translational = np.cross(lever_arm, mass * velocity)
        segment_total = segment_rotational + segment_translational
        rotational += segment_rotational
        translational += segment_translational
        total += segment_total
        segment_reports.append({
            "segment_id": segment_id,
            "rotational_kg_m2_s": segment_rotational.tolist(),
            "translational_kg_m2_s": segment_translational.tolist(),
            "total_kg_m2_s": segment_total.tolist(),
        })

        uncertainty = segment.get("uncertainty")
        if uncertainty is not None:
            if not isinstance(uncertainty, Mapping):
                raise ValueError(f"segments[{index}].uncertainty must be an object")
            unknown_keys = set(uncertainty) - {
                "com_position_m",
                "com_velocity_m_s",
                "inertia_tensor_kg_m2",
                "angular_velocity_rad_s",
            }
            if unknown_keys:
                raise ValueError(
                    f"segments[{index}].uncertainty has unexpected fields"
                )

    return {
        "schema_version": 1,
        "status": "estimate",
        "attempt_id": payload["attempt_id"],
        "coordinate_frame": coordinate_frame,
        "reference_point_m": reference.tolist(),
        "units": "kg*m^2/s",
        "components": {
            "segment_rotational": rotational.tolist(),
            "centre_of_mass_translational": translational.tolist(),
            "total": total.tolist(),
        },
        "segments": segment_reports,
        "assumptions": [
            "Angular velocity and inertia tensor are expressed in coordinate_frame.",
            "Centre-of-mass velocity and position are in coordinate_frame.",
            "Reference point and entire system boundary are explicitly declared.",
            "Population or measured anthropometric values determine the uncertainty.",
        ],
        "uncertainty": {
            "status": "not_quantified",
            "reason": (
                "No validated uncertainty propagation was supplied. Numeric values "
                "must remain estimates and cannot be treated as measured or force-linked."
            ),
        },
        "not_reported": ["joint torque", "joint moment", "external moment"],
    }


def insufficient(reason: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "insufficient_evidence",
        "components": None,
        "segments": [],
        "uncertainty": {
            "status": "insufficient_evidence",
            "reason": reason,
        },
        "not_reported": ["joint torque", "joint moment", "external moment"],
        "reason": reason,
    }
