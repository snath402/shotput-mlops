"""Camera-view quality gates and calibrated multi-view pose utilities."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import PurePosixPath
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np


CAMERA_VIEWS = {"side", "front", "rear", "oblique", "unknown"}
_CAMERA_VIEW_CHOICES = "side, front, rear, oblique, unknown"
CAMERA_VIEW_SOURCES = {"human_confirmed", "visual_estimate", "unknown"}
CALIBRATION_STATES = {"validated", "unvalidated", "failed"}
SYNCHRONIZATION_STATES = {"validated", "unvalidated", "failed"}
VIEW_SENSITIVE_SIGNALS = {
    "throw_knee_angle_deg",
    "support_knee_angle_deg",
    "throw_foot_speed_torso_lengths_s",
    "support_foot_speed_torso_lengths_s",
    "pelvis_axis_angle_deg",
    "shoulder_pelvis_separation_signed_deg",
    "throw_elbow_angle_deg",
    "throw_wrist_speed_torso_lengths_s",
    "support_elbow_angle_deg",
    "support_shoulder_speed_torso_lengths_s",
}


def normalize_camera_view(value: str | None) -> str:
    """Normalize explicit view labels without guessing missing camera metadata."""
    if not value:
        return "unknown"
    normalized = value.strip().lower().replace("_", "-")
    if normalized in CAMERA_VIEWS:
        return normalized
    if "oblique" in normalized:
        return "oblique"
    return "unknown"


def validate_camera_view_record(camera_view: object, camera_view_source: object) -> None:
    """Reject missing or contradictory ingestion-time camera-view records."""
    if camera_view is None:
        raise ValueError(
            "camera_view has not been recorded. Review the sampled frames and set "
            f"camera_view to one of: {_CAMERA_VIEW_CHOICES} "
            "(use unknown when the view cannot be determined)."
        )
    if camera_view not in CAMERA_VIEWS:
        raise ValueError(f"camera_view must be one of: {_CAMERA_VIEW_CHOICES}")
    if camera_view_source not in CAMERA_VIEW_SOURCES:
        raise ValueError(
            "camera_view_source must be human_confirmed, visual_estimate, or unknown."
        )
    if camera_view != "unknown" and camera_view_source == "unknown":
        raise ValueError(
            f"camera_view is {camera_view} but camera_view_source is unknown; record "
            "who assigned the view (human_confirmed or visual_estimate)."
        )


def camera_view_gate(
    camera_view: str | None, camera_view_source: str | None = None,
) -> dict[str, str]:
    """Gate single-view measurements on a human-confirmed, interpretable view.

    Only a human-confirmed side, front, or rear view yields qualified 2D
    projections. Oblique, unknown, and unconfirmed views are preserved as
    recorded and reported as insufficient evidence; raw values may be retained.
    """
    view = normalize_camera_view(camera_view)
    if view == "unknown":
        return {
            "status": "insufficient_evidence",
            "reason": (
                "Camera view is unknown; raw 2D image-plane values are retained for "
                "review only and are not an anatomical or 3D measurement."
            ),
        }
    if view == "oblique":
        return {
            "status": "insufficient_evidence",
            "reason": (
                "Oblique camera projection; raw 2D image-plane values are retained "
                "for review only and are not an anatomical or 3D measurement."
            ),
        }
    if camera_view_source != "human_confirmed":
        source = (camera_view_source or "not recorded").replace("_", " ")
        return {
            "status": "insufficient_evidence",
            "reason": (
                f"Camera view {view} is not human-confirmed (source: {source}); "
                "raw 2D image-plane values are retained for review only."
            ),
        }
    return {
        "status": "qualified",
        "reason": (
            f"Camera view is human-confirmed as {view}; this remains a 2D "
            "image-plane projection, not a 3D anatomical measurement."
        ),
    }

def release_event_quality(
    manifest_frame: int | None, csv_frame: int | None,
) -> dict[str, str]:
    """Gate the release event on recorded human confirmation.

    Only the pipeline manifest proves confirmation, because the pipeline refuses
    to run without a human-entered release frame. A signal CSV stores the value
    without provenance, so it can corroborate a manifest but not replace it.
    """
    if manifest_frame is not None:
        if csv_frame is not None and csv_frame != manifest_frame:
            return {
                "status": "insufficient_evidence",
                "reason": (
                    f"Release frame differs between the pipeline manifest "
                    f"({manifest_frame}) and the signal CSV ({csv_frame}); "
                    "outputs may be stale or from a different run."
                ),
            }
        return {
            "status": "available",
            "reason": (
                "Human-confirmed release frame recorded by the pipeline. A release "
                "frame is not a release-speed or release-angle estimate."
            ),
        }
    if csv_frame is not None:
        return {
            "status": "insufficient_evidence",
            "reason": (
                "Release frame recovered from a legacy signal CSV; human "
                "confirmation is not recorded."
            ),
        }
    return {
        "status": "insufficient_evidence",
        "reason": "No release frame is recorded.",
    }

def single_view_quality(
    signal: str,
    camera_view: str | None,
    excluded_reason: str | None = None,
    camera_view_source: str | None = None,
) -> dict[str, str]:
    if signal not in VIEW_SENSITIVE_SIGNALS:
        raise ValueError(f"Unknown view-sensitive signal: {signal}")
    if excluded_reason:
        return {"status": "insufficient_evidence", "reason": excluded_reason}
    return camera_view_gate(camera_view, camera_view_source)


@dataclass(frozen=True)
class CameraCalibration:
    camera_id: str
    image_width: int
    image_height: int
    intrinsics: tuple[tuple[float, ...], ...]
    world_to_camera_rotation: tuple[tuple[float, ...], ...]
    world_to_camera_translation_m: tuple[float, ...]
    distortion_coefficients: tuple[float, ...] = ()
    calibration_status: str = "unvalidated"


@dataclass(frozen=True)
class LandmarkObservation:
    camera_id: str
    landmark_id: str
    frame_index: int
    timestamp_seconds: float
    time_offset_seconds: float
    x_px: float
    y_px: float
    confidence: float
    visible: bool
    occluded: bool


@dataclass(frozen=True)
class ReconstructionResult:
    status: str
    position_m: tuple[float, float, float] | None
    reprojection_rms_px: float | None
    reprojection_max_px: float | None
    camera_ids: tuple[str, ...]
    reason: str | None
    landmark_id: str | None = None


@dataclass(frozen=True)
class ReconstructionValidationRecord:
    frame_index: int
    landmark_id: str
    status: str
    reconstructed_position_m: tuple[float, float, float] | None
    reference_position_m: tuple[float, float, float] | None
    position_error_m: float | None
    reprojection_rms_px: float | None
    reprojection_max_px: float | None
    camera_ids: tuple[str, ...]
    reason: str | None


def _validate_calibration(calibration: CameraCalibration) -> None:
    if not calibration.camera_id.strip():
        raise ValueError("camera_id must not be empty")
    if calibration.image_width <= 0 or calibration.image_height <= 0:
        raise ValueError(f"Invalid image size for camera {calibration.camera_id}")
    if (
        not isinstance(calibration.calibration_status, str)
        or calibration.calibration_status not in CALIBRATION_STATES
    ):
        raise ValueError(
            f"Invalid calibration status for camera {calibration.camera_id}"
        )
    intrinsics = np.asarray(calibration.intrinsics, dtype=float)
    rotation = np.asarray(calibration.world_to_camera_rotation, dtype=float)
    translation = np.asarray(calibration.world_to_camera_translation_m, dtype=float)
    distortion = np.asarray(calibration.distortion_coefficients, dtype=float)
    if intrinsics.shape != (3, 3) or rotation.shape != (3, 3):
        raise ValueError(f"Invalid calibration matrix for camera {calibration.camera_id}")
    if translation.shape != (3,):
        raise ValueError(
            f"Invalid translation vector for camera {calibration.camera_id}"
        )
    if distortion.size not in (0, 4, 5, 8, 12, 14):
        raise ValueError(
            f"Invalid distortion coefficients for camera {calibration.camera_id}"
        )
    if not all(
        np.isfinite(values).all()
        for values in (intrinsics, rotation, translation, distortion)
    ):
        raise ValueError(f"Non-finite calibration value for {calibration.camera_id}")
    if intrinsics[0, 0] <= 0 or intrinsics[1, 1] <= 0:
        raise ValueError(f"Invalid focal length for camera {calibration.camera_id}")
    if not np.allclose(rotation @ rotation.T, np.eye(3), atol=1e-5):
        raise ValueError(f"Rotation matrix is not orthonormal for {calibration.camera_id}")
    if not math.isclose(float(np.linalg.det(rotation)), 1.0, abs_tol=1e-5):
        raise ValueError(f"Rotation matrix is not proper for {calibration.camera_id}")


def validate_multiview_manifest(manifest: dict[str, Any]) -> None:
    """Validate metadata needed to associate, calibrate, and synchronize cameras."""
    if (
        not isinstance(manifest, dict)
        or type(manifest.get("schema_version")) is not int
        or manifest["schema_version"] != 1
    ):
        raise ValueError("multiview manifest schema_version must be 1")
    attempt_id = manifest.get("attempt_id")
    if not isinstance(attempt_id, str) or not attempt_id.strip():
        raise ValueError("multiview manifest requires a non-empty attempt_id")
    reference = manifest.get("reference_camera_id")
    cameras = manifest.get("cameras")
    if not isinstance(cameras, list) or len(cameras) < 2:
        raise ValueError("multiview manifest requires at least two cameras")
    if not isinstance(reference, str) or not reference.strip():
        raise ValueError("multiview manifest requires reference_camera_id")
    max_skew = manifest.get("maximum_time_skew_seconds")
    if (
        isinstance(max_skew, bool)
        or not isinstance(max_skew, (int, float))
        or not math.isfinite(max_skew)
        or max_skew < 0
    ):
        raise ValueError("maximum_time_skew_seconds must be finite and non-negative")

    camera_ids: set[str] = set()
    for camera in cameras:
        if not isinstance(camera, dict):
            raise ValueError("Each camera entry must be an object")
        camera_id = camera.get("camera_id")
        if not isinstance(camera_id, str) or not camera_id.strip():
            raise ValueError("Each camera requires a non-empty camera_id")
        if camera_id in camera_ids:
            raise ValueError(f"Duplicate camera_id: {camera_id}")
        camera_ids.add(camera_id)

        video_path = camera.get("video_path")
        if not isinstance(video_path, str) or not video_path.strip():
            raise ValueError(f"Camera {camera_id} requires video_path")
        relative_video_path = PurePosixPath(video_path.replace("\\", "/"))
        if (
            relative_video_path.is_absolute()
            or ".." in relative_video_path.parts
            or ":" in video_path
        ):
            raise ValueError(
                f"Camera {camera_id} video_path must be relative and remain inside the attempt"
            )
        if relative_video_path.suffix.lower() not in {
            ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm",
        }:
            raise ValueError(f"Camera {camera_id} has an unsupported video_path")

        fps = camera.get("frame_rate_hz")
        if (
            isinstance(fps, bool)
            or not isinstance(fps, (int, float))
            or not math.isfinite(fps)
            or fps <= 0
        ):
            raise ValueError(f"Camera {camera_id} frame_rate_hz must be positive")
        view = camera.get("view")
        if not isinstance(view, str) or view not in CAMERA_VIEWS:
            raise ValueError(f"Camera {camera_id} has an invalid view")
        view_source = camera.get("view_source")
        if not isinstance(view_source, str) or view_source not in {
            "human_confirmed", "visual_estimate", "unknown",
        }:
            raise ValueError(f"Camera {camera_id} has an invalid view_source")
        timestamp_source = camera.get("timestamp_source")
        if not isinstance(timestamp_source, str) or timestamp_source not in {
            "per_frame", "container_timebase", "constant_frame_rate", "unknown",
        }:
            raise ValueError(f"Camera {camera_id} has an invalid timestamp_source")
        timestamps_path = camera.get("timestamps_path")
        if timestamp_source == "per_frame" and not timestamps_path:
            raise ValueError(
                f"Camera {camera_id} requires timestamps_path for per-frame timestamps"
            )
        if timestamps_path is not None:
            if not isinstance(timestamps_path, str) or not timestamps_path.strip():
                raise ValueError(f"Camera {camera_id} has an invalid timestamps_path")
            relative_timestamps_path = PurePosixPath(
                timestamps_path.replace("\\", "/")
            )
            if (
                relative_timestamps_path.is_absolute()
                or ".." in relative_timestamps_path.parts
                or ":" in timestamps_path
            ):
                raise ValueError(
                    f"Camera {camera_id} timestamps_path must remain inside the attempt"
                )

        synchronization = camera.get("synchronization")
        calibration = camera.get("calibration")
        if not isinstance(synchronization, dict):
            raise ValueError(f"Camera {camera_id} requires synchronization metadata")
        sync_status = synchronization.get("status")
        if (
            not isinstance(sync_status, str)
            or sync_status not in SYNCHRONIZATION_STATES
        ):
            raise ValueError(f"Camera {camera_id} has an invalid sync status")
        method = synchronization.get("method")
        if not isinstance(method, str) or method not in {
            "hardware", "timecode", "audio", "visual_event", "manual", "unknown",
        }:
            raise ValueError(f"Camera {camera_id} has an invalid sync method")
        sync_uncertainty = synchronization.get("uncertainty_seconds")
        for field in ("time_offset_seconds", "uncertainty_seconds"):
            value = synchronization.get(field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or (field == "uncertainty_seconds" and value < 0)
            ):
                raise ValueError(
                    f"Camera {camera_id} {field} must be a finite number"
                )
        if sync_status == "validated" and sync_uncertainty > max_skew:
            raise ValueError(
                f"Camera {camera_id} synchronization uncertainty exceeds the "
                "configured maximum_time_skew_seconds"
            )
        if not isinstance(calibration, dict):
            raise ValueError(f"Camera {camera_id} requires calibration metadata")
        image_size = calibration.get("image_size_px")
        if (
            not isinstance(image_size, list)
            or len(image_size) != 2
            or any(type(value) is not int or value <= 0 for value in image_size)
        ):
            raise ValueError(
                f"Camera {camera_id} image_size_px must contain positive width and height"
            )
        candidate = CameraCalibration(
            camera_id=camera_id,
            image_width=image_size[0],
            image_height=image_size[1],
            intrinsics=tuple(tuple(row) for row in calibration.get("intrinsics", ())),
            world_to_camera_rotation=tuple(
                tuple(row)
                for row in calibration.get("world_to_camera_rotation", ())
            ),
            world_to_camera_translation_m=tuple(
                calibration.get("world_to_camera_translation_m", ())
            ),
            distortion_coefficients=tuple(
                calibration.get("distortion_coefficients", ())
            ),
            calibration_status=calibration.get("status", ""),
        )
        _validate_calibration(candidate)
    if reference not in camera_ids:
        raise ValueError("reference_camera_id must identify one of the cameras")


def reconstruct_landmark_3d(
    observations: list[LandmarkObservation],
    calibrations: dict[str, CameraCalibration],
    *,
    synchronization_status: str,
    max_time_skew_seconds: float,
    max_reprojection_error_px: float,
    min_observation_confidence: float,
    min_triangulation_angle_degrees: float = 5.0,
) -> ReconstructionResult:
    """Triangulate one landmark, returning coordinates only when checks pass."""
    if synchronization_status not in SYNCHRONIZATION_STATES:
        raise ValueError("Invalid synchronization_status")
    if synchronization_status != "validated":
        return ReconstructionResult(
            "insufficient_evidence", None, None, None, (),
            "Camera synchronization has not been validated.",
        )
    if (
        isinstance(max_time_skew_seconds, bool)
        or not isinstance(max_time_skew_seconds, (int, float))
        or not math.isfinite(max_time_skew_seconds)
        or max_time_skew_seconds < 0
        or isinstance(max_reprojection_error_px, bool)
        or not isinstance(max_reprojection_error_px, (int, float))
        or not math.isfinite(max_reprojection_error_px)
        or max_reprojection_error_px <= 0
        or isinstance(min_observation_confidence, bool)
        or not isinstance(min_observation_confidence, (int, float))
        or not math.isfinite(min_observation_confidence)
        or not 0 <= min_observation_confidence <= 1
        or isinstance(min_triangulation_angle_degrees, bool)
        or not isinstance(min_triangulation_angle_degrees, (int, float))
        or not math.isfinite(min_triangulation_angle_degrees)
        or not 0 < min_triangulation_angle_degrees <= 90
    ):
        raise ValueError("Invalid reconstruction quality thresholds")
    if len(observations) < 2:
        return ReconstructionResult(
            "insufficient_evidence", None, None, None, (),
            "At least two synchronized camera observations are required.",
        )
    import cv2

    for observation in observations:
        if (
            not isinstance(observation.camera_id, str)
            or not observation.camera_id.strip()
            or not isinstance(observation.landmark_id, str)
            or not observation.landmark_id.strip()
        ):
            raise ValueError("Observations require camera_id and landmark_id")
    camera_ids = tuple(observation.camera_id for observation in observations)
    landmark_ids = {observation.landmark_id for observation in observations}
    if len(landmark_ids) != 1 or not next(iter(landmark_ids), "").strip():
        raise ValueError("Observations must correspond to the same named landmark")
    landmark_id = next(iter(landmark_ids))
    if len(set(camera_ids)) != len(camera_ids):
        raise ValueError("Only one landmark observation per camera is allowed")
    camera_calibrations: list[CameraCalibration] = []
    for observation in observations:
        calibration = calibrations.get(observation.camera_id)
        if calibration is None:
            raise ValueError(f"Missing calibration for camera {observation.camera_id}")
        _validate_calibration(calibration)
        if calibration.calibration_status != "validated":
            return ReconstructionResult(
                "insufficient_evidence", None, None, None, camera_ids,
                f"Calibration for camera {observation.camera_id} is not validated.",
            )
        if not all(math.isfinite(value) for value in (
            observation.timestamp_seconds, observation.time_offset_seconds,
            observation.x_px, observation.y_px, observation.confidence,
        )):
            raise ValueError("Observation contains a non-finite value")
        if not isinstance(observation.visible, bool) or not isinstance(
            observation.occluded, bool
        ):
            raise ValueError("Observation visibility and occlusion must be booleans")
        if not observation.visible or observation.occluded:
            return ReconstructionResult(
                "insufficient_evidence", None, None, None, camera_ids,
                f"Landmark {observation.landmark_id} is missing or occluded in "
                f"camera {observation.camera_id}.",
                landmark_id,
            )
        if not 0 <= observation.confidence <= 1:
            raise ValueError("Observation confidence must be in [0, 1]")
        if observation.confidence < min_observation_confidence:
            return ReconstructionResult(
                "insufficient_evidence", None, None, None, camera_ids,
                f"Observation confidence for camera {observation.camera_id} "
                "is below the configured threshold.",
                landmark_id,
            )
        if not (
            0 <= observation.x_px < calibration.image_width
            and 0 <= observation.y_px < calibration.image_height
        ):
            return ReconstructionResult(
                "insufficient_evidence", None, None, None, camera_ids,
                f"Observation for camera {observation.camera_id} is outside the image.",
                landmark_id,
            )
        camera_calibrations.append(calibration)

    aligned_times = [
        observation.timestamp_seconds + observation.time_offset_seconds
        for observation in observations
    ]
    if max(aligned_times) - min(aligned_times) > max_time_skew_seconds:
        return ReconstructionResult(
            "insufficient_evidence", None, None, None, camera_ids,
            "Aligned observation timestamps exceed the configured synchronization tolerance.",
            landmark_id,
        )

    equations: list[np.ndarray] = []
    world_rays: list[np.ndarray] = []
    for observation, calibration in zip(observations, camera_calibrations):
        intrinsics = np.asarray(calibration.intrinsics, dtype=float)
        distortion = np.asarray(calibration.distortion_coefficients, dtype=float)
        if distortion.size == 0:
            distortion = np.zeros(5, dtype=float)
        normalized = cv2.undistortPoints(
            np.asarray([[[observation.x_px, observation.y_px]]], dtype=float),
            intrinsics,
            distortion,
        )[0, 0]
        camera_ray = np.asarray((normalized[0], normalized[1], 1.0))
        world_ray = np.asarray(
            calibration.world_to_camera_rotation, dtype=float
        ).T @ camera_ray
        world_rays.append(world_ray / np.linalg.norm(world_ray))
        extrinsics = np.column_stack((
            np.asarray(calibration.world_to_camera_rotation, dtype=float),
            np.asarray(calibration.world_to_camera_translation_m, dtype=float),
        ))
        equations.extend((
            normalized[0] * extrinsics[2] - extrinsics[0],
            normalized[1] * extrinsics[2] - extrinsics[1],
        ))
    triangulation_angles = [
        math.degrees(math.acos(float(np.clip(np.dot(first, second), -1.0, 1.0))))
        for index, first in enumerate(world_rays)
        for second in world_rays[index + 1:]
    ]
    if not triangulation_angles or max(triangulation_angles) < min_triangulation_angle_degrees:
        return ReconstructionResult(
            "insufficient_evidence", None, None, None, camera_ids,
            "Camera rays do not meet the configured minimum triangulation angle.",
            landmark_id,
        )
    _, _, right_vectors = np.linalg.svd(np.asarray(equations, dtype=float))
    homogeneous = right_vectors[-1]
    if abs(homogeneous[3]) <= 1e-12:
        return ReconstructionResult(
            "insufficient_evidence", None, None, None, camera_ids,
            "Triangulation produced a point at infinity.",
            landmark_id,
        )
    position = homogeneous[:3] / homogeneous[3]
    if not np.isfinite(position).all():
        return ReconstructionResult(
            "insufficient_evidence", None, None, None, camera_ids,
            "Triangulation produced non-finite coordinates.",
            landmark_id,
        )

    residuals: list[float] = []
    for observation, calibration in zip(observations, camera_calibrations):
        rotation = np.asarray(calibration.world_to_camera_rotation, dtype=float)
        camera_position = (
            rotation @ position
            + np.asarray(
                calibration.world_to_camera_translation_m, dtype=float
            )
        )
        if camera_position[2] <= 0:
            return ReconstructionResult(
                "insufficient_evidence", None, None, None, camera_ids,
                f"Landmark {landmark_id} is behind camera {calibration.camera_id}.",
                landmark_id,
            )
        rotation_vector, _ = cv2.Rodrigues(rotation)
        distortion = np.asarray(calibration.distortion_coefficients, dtype=float)
        if distortion.size == 0:
            distortion = np.zeros(5, dtype=float)
        projected, _ = cv2.projectPoints(
            np.asarray(position, dtype=float).reshape(1, 1, 3),
            rotation_vector,
            np.asarray(
                calibration.world_to_camera_translation_m, dtype=float
            ).reshape(3, 1),
            np.asarray(calibration.intrinsics, dtype=float),
            distortion,
        )
        dx = float(projected[0, 0, 0] - observation.x_px)
        dy = float(projected[0, 0, 1] - observation.y_px)
        residuals.append(math.hypot(dx, dy))
    rms_error = math.sqrt(sum(error**2 for error in residuals) / len(residuals))
    max_error = max(residuals)
    if max_error > max_reprojection_error_px:
        return ReconstructionResult(
            "insufficient_evidence", None, rms_error, max_error, camera_ids,
            "Reprojection error exceeds the configured maximum.",
            landmark_id,
        )
    return ReconstructionResult(
        "available",
        tuple(float(value) for value in position),
        rms_error,
        max_error,
        camera_ids,
        None,
        landmark_id,
    )


def validate_reconstruction_sequence(
    frames: Sequence[Mapping[str, Any]],
    calibrations: dict[str, CameraCalibration],
    *,
    synchronization_status: str,
    max_time_skew_seconds: float,
    max_reprojection_error_px: float,
    min_observation_confidence: float,
    min_triangulation_angle_degrees: float = 5.0,
    validation_reference: str = "synthetic_projection",
) -> dict[str, Any]:
    """Create a per-frame/per-landmark 3D reconstruction validation report.

    Synthetic reference projections test software geometry only. They do not
    validate the accuracy of pose detection or biomechanical interpretation on
    shot-put movements. Athlete accuracy requires an independent reference.
    """
    if validation_reference not in {
        "synthetic_projection",
        "motion_capture",
        "optical_marker",
        "manual_measurement",
        "other_independent_reference",
    }:
        raise ValueError("validation_reference is not one of the supported types")

    records: list[ReconstructionValidationRecord] = []
    position_errors: list[float] = []
    rms_errors: list[float] = []
    max_errors: list[float] = []

    for row_number, frame in enumerate(frames):
        if not isinstance(frame, Mapping):
            raise ValueError(f"frames[{row_number}] must be an object")
        frame_index = frame.get("frame_index")
        if isinstance(frame_index, bool) or not isinstance(frame_index, int):
            raise ValueError(f"frames[{row_number}].frame_index must be an integer")
        landmark_id = frame.get("landmark_id")
        observations = frame.get("observations")
        if not isinstance(landmark_id, str) or not landmark_id.strip():
            raise ValueError(f"frames[{row_number}].landmark_id must be non-empty")
        if not isinstance(observations, list):
            raise ValueError(f"frames[{row_number}].observations must be an array")

        typed_observations: list[LandmarkObservation] = []
        for observation in observations:
            if not isinstance(observation, LandmarkObservation):
                raise ValueError(
                    f"frames[{row_number}].observations must contain "
                    "LandmarkObservation objects"
                )
            if observation.landmark_id != landmark_id:
                raise ValueError(
                    f"frames[{row_number}].landmark_id must match every observation"
                )
            typed_observations.append(observation)

        result = reconstruct_landmark_3d(
            typed_observations,
            calibrations,
            synchronization_status=synchronization_status,
            max_time_skew_seconds=max_time_skew_seconds,
            max_reprojection_error_px=max_reprojection_error_px,
            min_observation_confidence=min_observation_confidence,
            min_triangulation_angle_degrees=min_triangulation_angle_degrees,
        )
        reference = frame.get("reference_position_m")
        if reference is None:
            reference_position = None
        else:
            reference_array = np.asarray(reference, dtype=float)
            if reference_array.shape != (3,) or not np.isfinite(reference_array).all():
                raise ValueError(
                    f"frames[{row_number}].reference_position_m must be a finite 3-vector"
                )
            reference_position = tuple(float(value) for value in reference_array)

        position_error = None
        if (
            result.status == "available"
            and result.position_m is not None
            and reference_position is not None
        ):
            position_error = float(np.linalg.norm(
                np.asarray(result.position_m, dtype=float)
                - np.asarray(reference_position, dtype=float)
            ))
            position_errors.append(position_error)
        if result.reprojection_rms_px is not None:
            rms_errors.append(result.reprojection_rms_px)
        if result.reprojection_max_px is not None:
            max_errors.append(result.reprojection_max_px)

        records.append(ReconstructionValidationRecord(
            frame_index=frame_index,
            landmark_id=result.landmark_id or landmark_id,
            status=result.status,
            reconstructed_position_m=result.position_m,
            reference_position_m=reference_position,
            position_error_m=position_error,
            reprojection_rms_px=result.reprojection_rms_px,
            reprojection_max_px=result.reprojection_max_px,
            camera_ids=result.camera_ids,
            reason=result.reason,
        ))

    available = sum(record.status == "available" for record in records)
    summary = {
        "frame_count": len(records),
        "available_count": available,
        "insufficient_evidence_count": len(records) - available,
        "available_fraction": (
            available / len(records) if records else 0.0
        ),
        "mean_position_error_m": (
            float(np.mean(position_errors)) if position_errors else None
        ),
        "max_position_error_m": (
            float(np.max(position_errors)) if position_errors else None
        ),
        "mean_reprojection_rms_px": (
            float(np.mean(rms_errors)) if rms_errors else None
        ),
        "mean_reprojection_max_px": (
            float(np.mean(max_errors)) if max_errors else None
        ),
    }
    return {
        "schema_version": 1,
        "validation_reference": validation_reference,
        # An independent reference is necessary but its label alone does not
        # establish representative coverage, reference quality, or acceptance.
        "athlete_accuracy_validated": False,
        "scope": (
            "Synthetic or independent-reference validation only; shot-put athlete "
            "measurement accuracy is not established without representative "
            "calibrated motion and an independent reference."
        ),
        "quality_thresholds": {
            "max_time_skew_seconds": max_time_skew_seconds,
            "max_reprojection_error_px": max_reprojection_error_px,
            "min_observation_confidence": min_observation_confidence,
            "min_triangulation_angle_degrees": min_triangulation_angle_degrees,
        },
        "summary": summary,
        "records": [vars(record) for record in records],
    }
