from __future__ import annotations

import unittest

import cv2
import numpy as np

from shotput_mlops.multiview import (
    CameraCalibration,
    LandmarkObservation,
    normalize_camera_view,
    reconstruct_landmark_3d,
    single_view_quality,
    camera_view_gate,
    validate_camera_view_record,
    release_event_quality,
    validate_multiview_manifest,
    validate_reconstruction_sequence,
)


INTRINSICS = (
    (1000.0, 0.0, 640.0),
    (0.0, 1000.0, 360.0),
    (0.0, 0.0, 1.0),
)
ROTATION = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
)


def calibration(camera_id: str, translation: tuple[float, float, float]):
    return CameraCalibration(
        camera_id=camera_id,
        image_width=1280,
        image_height=720,
        intrinsics=INTRINSICS,
        world_to_camera_rotation=ROTATION,
        world_to_camera_translation_m=translation,
        calibration_status="validated",
    )


def projection_observation(
    camera: CameraCalibration,
    position: np.ndarray,
    *,
    timestamp: float = 1.0,
    offset: float = 0.0,
    confidence: float = 0.99,
) -> LandmarkObservation:
    projected, _ = cv2.projectPoints(
        position.reshape(1, 1, 3),
        np.zeros(3),
        np.asarray(camera.world_to_camera_translation_m, dtype=float),
        np.asarray(camera.intrinsics, dtype=float),
        np.zeros(5),
    )
    return LandmarkObservation(
        camera_id=camera.camera_id,
        landmark_id="right_hip",
        frame_index=30,
        timestamp_seconds=timestamp,
        time_offset_seconds=offset,
        x_px=float(projected[0, 0, 0]),
        y_px=float(projected[0, 0, 1]),
        confidence=confidence,
        visible=True,
        occluded=False,
    )


class CameraViewQualityTests(unittest.TestCase):
    def test_keeps_unknown_and_oblique_views_explicit(self) -> None:
        self.assertEqual(normalize_camera_view(None), "unknown")
        self.assertEqual(normalize_camera_view("unknown"), "unknown")
        self.assertEqual(
            normalize_camera_view("User-confirmed rear-oblique view"),
            "oblique",
        )
        self.assertEqual(
            single_view_quality("throw_knee_angle_deg", "unknown")["status"],
            "insufficient_evidence",
        )
        self.assertIn(
            "not an anatomical",
            single_view_quality("throw_knee_angle_deg", None)["reason"],
        )

    def test_only_human_confirmed_orthogonal_views_are_qualified(self) -> None:
        for view in ("side", "front", "rear"):
            quality = single_view_quality(
                "throw_knee_angle_deg", view, camera_view_source="human_confirmed"
            )
            self.assertEqual(quality["status"], "qualified")
            self.assertIn("3D anatomical", quality["reason"])
        for view, source in (
            ("oblique", "human_confirmed"),
            ("unknown", "human_confirmed"),
            ("side", "visual_estimate"),
            ("side", None),
        ):
            quality = camera_view_gate(view, source)
            self.assertEqual(quality["status"], "insufficient_evidence", (view, source))
            self.assertIn("retained for review only", quality["reason"])

    def test_validates_ingestion_camera_view_record(self) -> None:
        validate_camera_view_record("side", "human_confirmed")
        validate_camera_view_record("oblique", "visual_estimate")
        validate_camera_view_record("unknown", "unknown")
        with self.assertRaisesRegex(ValueError, "has not been recorded"):
            validate_camera_view_record(None, None)
        with self.assertRaisesRegex(ValueError, "camera_view must be one of"):
            validate_camera_view_record("rear-left", "human_confirmed")
        with self.assertRaisesRegex(ValueError, "camera_view_source must be"):
            validate_camera_view_record("side", None)
        with self.assertRaisesRegex(ValueError, "record who assigned the view"):
            validate_camera_view_record("side", "unknown")

    def test_manual_exclusion_takes_precedence(self) -> None:
        quality = single_view_quality(
            "support_elbow_angle_deg", "side", "Landmark is occluded."
        )
        self.assertEqual(quality["status"], "insufficient_evidence")
        self.assertEqual(quality["reason"], "Landmark is occluded.")


class MultiViewManifestTests(unittest.TestCase):
    def manifest(self):
        cameras = []
        for camera_id, translation in (
            ("left", [0.0, 0.0, 0.0]),
            ("right", [-1.0, 0.0, 0.0]),
        ):
            cameras.append({
                "camera_id": camera_id,
                "video_path": f"{camera_id}.mp4",
                "view": "side",
                "view_source": "human_confirmed",
                "frame_rate_hz": 60.0,
                "timestamp_source": "per_frame",
                "timestamps_path": f"{camera_id}_timestamps.csv",
                "synchronization": {
                    "status": "validated",
                    "method": "hardware",
                    "time_offset_seconds": 0.0,
                    "uncertainty_seconds": 0.001,
                },
                "calibration": {
                    "status": "validated",
                    "image_size_px": [1280, 720],
                    "intrinsics": [list(row) for row in INTRINSICS],
                    "distortion_coefficients": [],
                    "world_to_camera_rotation": [list(row) for row in ROTATION],
                    "world_to_camera_translation_m": translation,
                },
            })
        return {
            "schema_version": 1,
            "attempt_id": "throw_001",
            "reference_camera_id": "left",
            "maximum_time_skew_seconds": 0.002,
            "cameras": cameras,
        }

    def test_accepts_two_camera_manifest(self) -> None:
        validate_multiview_manifest(self.manifest())

    def test_rejects_single_camera_or_path_escape(self) -> None:
        manifest = self.manifest()
        manifest["cameras"] = manifest["cameras"][:1]
        with self.assertRaisesRegex(ValueError, "at least two cameras"):
            validate_multiview_manifest(manifest)

        manifest = self.manifest()
        manifest["cameras"][0]["video_path"] = "..\\outside.mp4"
        with self.assertRaisesRegex(ValueError, "relative and remain inside"):
            validate_multiview_manifest(manifest)

class ReleaseEventQualityTests(unittest.TestCase):
    def test_manifest_release_is_available(self) -> None:
        quality = release_event_quality(407, 407)
        self.assertEqual(quality["status"], "available")
        self.assertIn("not a release-speed", quality["reason"])

    def test_manifest_without_csv_is_available(self) -> None:
        self.assertEqual(release_event_quality(407, None)["status"], "available")

    def test_mismatch_between_manifest_and_csv_is_flagged(self) -> None:
        quality = release_event_quality(407, 410)
        self.assertEqual(quality["status"], "insufficient_evidence")
        self.assertIn("407", quality["reason"])
        self.assertIn("410", quality["reason"])

    def test_legacy_csv_release_is_not_treated_as_confirmed(self) -> None:
        quality = release_event_quality(None, 407)
        self.assertEqual(quality["status"], "insufficient_evidence")
        self.assertIn("legacy", quality["reason"])

    def test_missing_release_is_insufficient(self) -> None:
        quality = release_event_quality(None, None)
        self.assertEqual(quality["status"], "insufficient_evidence")
        self.assertEqual(quality["reason"], "No release frame is recorded.")
class TriangulationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cameras = {
            "left": calibration("left", (0.0, 0.0, 0.0)),
            "right": calibration("right", (-1.0, 0.0, 0.0)),
            "upper": calibration("upper", (0.0, -1.0, 0.0)),
        }
        self.position = np.asarray((0.2, 0.1, 5.0), dtype=float)
        self.observations = [
            projection_observation(camera, self.position)
            for camera in self.cameras.values()
        ]

    def reconstruct(self, observations=None, calibrations=None, **options):
        return reconstruct_landmark_3d(
            observations or self.observations,
            calibrations or self.cameras,
            synchronization_status=options.get("synchronization_status", "validated"),
            max_time_skew_seconds=options.get("max_time_skew_seconds", 0.01),
            max_reprojection_error_px=options.get(
                "max_reprojection_error_px", 0.5
            ),
            min_observation_confidence=options.get(
                "min_observation_confidence", 0.5
            ),
        )

    def test_reconstructs_known_point_with_three_cameras(self) -> None:
        result = self.reconstruct()
        self.assertEqual(result.status, "available")
        self.assertIsNotNone(result.position_m)
        np.testing.assert_allclose(result.position_m, self.position, atol=1e-8)
        self.assertLessEqual(result.reprojection_max_px, 0.5)
        self.assertEqual(len(result.camera_ids), 3)

    def test_blocks_unvalidated_sync_and_camera_time_skew(self) -> None:
        result = self.reconstruct(synchronization_status="unvalidated")
        self.assertEqual(result.status, "insufficient_evidence")
        self.assertIsNone(result.position_m)

        observations = list(self.observations)
        observations[-1] = projection_observation(
            self.cameras["upper"], self.position, timestamp=1.1
        )
        result = self.reconstruct(
            observations, max_time_skew_seconds=0.01
        )
        self.assertEqual(result.status, "insufficient_evidence")
        self.assertIn("timestamps", result.reason)

    def test_blocks_unvalidated_calibration_low_confidence_and_poor_fit(self) -> None:
        unvalidated = dict(self.cameras)
        unvalidated["right"] = calibration("right", (-1.0, 0.0, 0.0))
        unvalidated["right"] = CameraCalibration(
            **{
                **unvalidated["right"].__dict__,
                "calibration_status": "unvalidated",
            }
        )
        result = self.reconstruct(calibrations=unvalidated)
        self.assertEqual(result.status, "insufficient_evidence")
        self.assertIn("Calibration", result.reason)

        low_confidence = list(self.observations)
        low_confidence[0] = projection_observation(
            self.cameras["left"], self.position, confidence=0.1
        )
        result = self.reconstruct(
            low_confidence, min_observation_confidence=0.5
        )
        self.assertEqual(result.status, "insufficient_evidence")

        inconsistent = list(self.observations)
        point = inconsistent[0]
        inconsistent[0] = LandmarkObservation(
            **{
                **point.__dict__,
                "x_px": point.x_px + 40.0,
            }
        )
        result = self.reconstruct(
            inconsistent, max_reprojection_error_px=1.0
        )
        self.assertEqual(result.status, "insufficient_evidence")
        self.assertIsNone(result.position_m)
        self.assertGreater(result.reprojection_max_px, 1.0)

    def test_blocks_mismatched_landmark_identity_and_occlusion(self) -> None:
        mismatched = list(self.observations)
        observation = mismatched[1]
        mismatched[1] = LandmarkObservation(
            **{**observation.__dict__, "landmark_id": "left_hip"}
        )
        with self.assertRaisesRegex(ValueError, "same named landmark"):
            self.reconstruct(mismatched)

        occluded = list(self.observations)
        observation = occluded[1]
        occluded[1] = LandmarkObservation(
            **{**observation.__dict__, "visible": False, "occluded": True}
        )
        result = self.reconstruct(occluded)
        self.assertEqual(result.status, "insufficient_evidence")
        self.assertIn("occluded", result.reason)


class ReconstructionSequenceValidationTests(TriangulationTests):
    def test_reports_per_frame_reference_error_and_synthetic_scope(self) -> None:
        frames = []
        for frame_index, position in (
            (30, self.position),
            (31, np.asarray((0.21, 0.12, 5.02), dtype=float)),
        ):
            observations = [
                projection_observation(
                    camera,
                    position,
                    timestamp=1.0,
                )
                for camera in self.cameras.values()
            ]
            frames.append({
                "frame_index": frame_index,
                "landmark_id": "right_hip",
                "observations": observations,
                "reference_position_m": tuple(float(value) for value in position),
            })

        report = validate_reconstruction_sequence(
            frames,
            self.cameras,
            synchronization_status="validated",
            max_time_skew_seconds=0.01,
            max_reprojection_error_px=0.5,
            min_observation_confidence=0.5,
        )

        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["validation_reference"], "synthetic_projection")
        self.assertFalse(report["athlete_accuracy_validated"])
        self.assertEqual(report["summary"]["frame_count"], 2)
        self.assertEqual(report["summary"]["available_count"], 2)
        self.assertLess(report["summary"]["max_position_error_m"], 1e-6)
        self.assertEqual(len(report["records"]), 2)
        self.assertIn("not established", report["scope"])

    def test_rejects_row_landmark_different_from_observations(self) -> None:
        frames = [{
            "frame_index": 30,
            "landmark_id": "left_hip",
            "observations": self.observations,
        }]
        with self.assertRaisesRegex(ValueError, "must match every observation"):
            validate_reconstruction_sequence(
                frames, self.cameras, synchronization_status="validated",
                max_time_skew_seconds=0.01, max_reprojection_error_px=0.5,
                min_observation_confidence=0.5,
            )

    def test_independent_reference_label_does_not_establish_validation(self) -> None:
        frames = [{
            "frame_index": 30,
            "landmark_id": "right_hip",
            "observations": self.observations,
            "reference_position_m": tuple(self.position),
        }]
        report = validate_reconstruction_sequence(
            frames, self.cameras, synchronization_status="validated",
            max_time_skew_seconds=0.01, max_reprojection_error_px=0.5,
            min_observation_confidence=0.5, validation_reference="motion_capture",
        )
        self.assertEqual(report["summary"]["available_count"], 1)
        self.assertFalse(report["athlete_accuracy_validated"])

    def test_independent_reference_is_explicit_and_occlusion_is_recorded(self) -> None:
        frames = [
            {
                "frame_index": 30,
                "landmark_id": "right_hip",
                "observations": [],
                "reference_position_m": (0.2, 0.1, 5.0),
            }
        ]
        report = validate_reconstruction_sequence(
            frames,
            self.cameras,
            synchronization_status="validated",
            max_time_skew_seconds=0.01,
            max_reprojection_error_px=0.5,
            min_observation_confidence=0.5,
            validation_reference="motion_capture",
        )
        self.assertFalse(report["athlete_accuracy_validated"])
        self.assertEqual(report["records"][0]["status"], "insufficient_evidence")
        self.assertIn("At least two", report["records"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
