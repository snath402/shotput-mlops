from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from shotput_mlops.throwing_area_geometry import (
    load_throwing_area_geometry,
    validate_throwing_area_geometry,
)


def geometry_record() -> dict:
    return {
        "schema_version": 1,
        "recording_id": "recording_001",
        "geometry_status": "confirmed",
        "world_frame": {
            "coordinate_frame_id": "attempt_local",
            "origin_description": "circle center at ground level",
            "units": "m",
            "handedness": "right_handed",
            "x_axis_description": "across the circle",
            "y_axis_description": "toward the landing sector",
            "z_axis_description": "upward",
        },
        "circle_boundary": {
            "status": "confirmed",
            "center_xy_m": [0.0, 0.0],
            "radius_m": 1.06,
        },
        "stopboard_regions": {
            "regions": [
                {
                    "region_id": "inner_face",
                    "status": "confirmed",
                    "vertices_xyz_m": [
                        [-0.1, 0.9, 0.0], [-0.1, 0.9, 0.2],
                        [-0.1, 1.1, 0.2], [-0.1, 1.1, 0.0],
                    ],
                },
                {
                    "region_id": "top_surface",
                    "status": "confirmed",
                    "vertices_xyz_m": [
                        [-0.1, 0.9, 0.2], [0.1, 0.9, 0.2],
                        [0.1, 1.1, 0.2], [-0.1, 1.1, 0.2],
                    ],
                },
                {
                    "region_id": "outer_face",
                    "status": "confirmed",
                    "vertices_xyz_m": [
                        [0.1, 0.9, 0.0], [0.1, 1.1, 0.0],
                        [0.1, 1.1, 0.2], [0.1, 0.9, 0.2],
                    ],
                },
            ],
        },
        "transverse_line": {
            "status": "confirmed",
            "endpoints_xy_m": [[-1.0, 0.0], [1.0, 0.0]],
        },
        "sector_boundaries": {
            "status": "confirmed",
            "rays": [
                {"start_xy_m": [0.0, 0.0], "end_xy_m": [-1.0, 3.0]},
                {"start_xy_m": [0.0, 0.0], "end_xy_m": [1.0, 3.0]},
            ],
        },
        "calibration": {
            "status": "validated",
            "method": "surveyed control points",
            "reference": "local-calibration-record",
            "calibrated_at": "2026-12-21T10:00:00Z",
        },
        "provenance": {
            "status": "confirmed",
            "source_type": "manual_field_survey",
            "source_reference": "field-record-001",
            "confirmed_by": "reviewer-1",
            "confirmed_at": "2026-12-21T10:05:00Z",
        },
        "uncertainty": {
            "boundary_position_m": 0.01,
            "calibration_m": 0.015,
        },
    }


class ThrowingAreaGeometryTests(unittest.TestCase):
    def test_confirmed_geometry_is_ready_only_with_complete_evidence(self):
        readiness = validate_throwing_area_geometry(geometry_record())

        self.assertTrue(readiness["measurement_ready"])
        self.assertEqual(readiness["blockers"], [])

    def test_unknown_geometry_calibration_provenance_and_uncertainty_block(self):
        record = geometry_record()
        record["geometry_status"] = "uncertain"
        record["circle_boundary"] = {
            "status": "uncertain",
            "center_xy_m": None,
            "radius_m": None,
        }
        record["calibration"] = {
            "status": "unvalidated",
            "method": None,
            "reference": None,
            "calibrated_at": None,
        }
        record["provenance"] = {
            "status": "unknown",
            "source_type": None,
            "source_reference": None,
            "confirmed_by": None,
            "confirmed_at": None,
        }
        record["uncertainty"]["calibration_m"] = None

        readiness = validate_throwing_area_geometry(record)

        self.assertFalse(readiness["measurement_ready"])
        self.assertIn("geometry_status_uncertain", readiness["blockers"])
        self.assertIn("circle_boundary_uncertain", readiness["blockers"])
        self.assertIn("calibration_unvalidated", readiness["blockers"])
        self.assertIn("provenance_unknown", readiness["blockers"])
        self.assertIn("uncertainty_calibration_m_missing", readiness["blockers"])

    def test_uncertain_or_missing_stopboard_surface_blocks_readiness(self):
        record = geometry_record()
        record["stopboard_regions"]["regions"][1].update(
            status="uncertain",
            vertices_xyz_m=None,
        )
        record["stopboard_regions"]["regions"][2].update(
            status="missing",
            vertices_xyz_m=None,
        )

        readiness = validate_throwing_area_geometry(record)

        self.assertFalse(readiness["measurement_ready"])
        self.assertIn("stopboard_region_top_surface_uncertain", readiness["blockers"])
        self.assertIn("stopboard_region_outer_face_missing", readiness["blockers"])

    def test_rejects_bad_dimensions_nonfinite_values_and_unsupported_states(self):
        cases = []
        malformed_point = geometry_record()
        malformed_point["circle_boundary"]["center_xy_m"] = [0.0, 0.0, 1.0]
        cases.append((malformed_point, "two-coordinate"))

        nonfinite = geometry_record()
        nonfinite["circle_boundary"]["radius_m"] = float("nan")
        cases.append((nonfinite, "finite"))

        invalid_radius = geometry_record()
        invalid_radius["circle_boundary"]["radius_m"] = 0
        cases.append((invalid_radius, "positive"))

        unsupported = geometry_record()
        unsupported["sector_boundaries"]["status"] = "estimated"
        cases.append((unsupported, "unsupported"))

        invalid_line = geometry_record()
        invalid_line["transverse_line"]["endpoints_xy_m"] = [[0, 0]]
        cases.append((invalid_line, "exactly two"))

        for record, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, message):
                    validate_throwing_area_geometry(record)

    def test_rejects_malformed_or_self_intersecting_stopboard_shape(self):
        record = geometry_record()
        record["stopboard_regions"]["regions"][1]["vertices_xyz_m"] = [
            [0, 0, 0], [1, 1, 0], [0, 1, 0], [1, 0, 0]
        ]

        with self.assertRaisesRegex(ValueError, "self-intersect"):
            validate_throwing_area_geometry(record)

    def test_stopboard_requires_three_named_surfaces_and_planar_xyz_polygons(self):
        missing_region = geometry_record()
        missing_region["stopboard_regions"]["regions"].pop()
        with self.assertRaisesRegex(ValueError, "inner_face, top_surface, and outer_face"):
            validate_throwing_area_geometry(missing_region)

        image_like_xy = geometry_record()
        image_like_xy["stopboard_regions"]["regions"][0]["vertices_xyz_m"] = [
            [-0.1, 0.9], [-0.1, 1.1], [-0.1, 1.1]
        ]
        with self.assertRaisesRegex(ValueError, "three-coordinate"):
            validate_throwing_area_geometry(image_like_xy)

        nonplanar = geometry_record()
        nonplanar["stopboard_regions"]["regions"][1]["vertices_xyz_m"][2][2] = 0.25
        with self.assertRaisesRegex(ValueError, "one plane"):
            validate_throwing_area_geometry(nonplanar)

    def test_incomplete_component_must_be_explicitly_null(self):
        record = geometry_record()
        record["sector_boundaries"] = {
            "status": "missing",
            "rays": [{"start_xy_m": [0, 0], "end_xy_m": [1, 2]}],
        }

        with self.assertRaisesRegex(ValueError, "must be null"):
            validate_throwing_area_geometry(record)

    def test_load_rejects_absolute_traversal_and_symlink_escape_paths(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory) / "attempt"
            root.mkdir()
            with self.assertRaisesRegex(ValueError, "safe relative path"):
                load_throwing_area_geometry(root, "../outside.json")
            with self.assertRaisesRegex(ValueError, "safe relative path"):
                load_throwing_area_geometry(root, r"C:\outside.json")

            outside = Path(temporary_directory) / "outside.json"
            outside.write_text(json.dumps(geometry_record()), encoding="utf-8")
            escape = root / "processed"
            try:
                escape.symlink_to(outside.parent, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable")
            with self.assertRaisesRegex(ValueError, "resolve inside"):
                load_throwing_area_geometry(root)

    def test_loader_validates_local_record_without_transforming_coordinates(self):
        record = geometry_record()
        record["circle_boundary"]["center_xy_m"] = [12.5, -4.25]
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            processed = root / "processed"
            processed.mkdir()
            (processed / "throwing_area_geometry.json").write_text(
                json.dumps(record), encoding="utf-8"
            )

            result = load_throwing_area_geometry(root)

        self.assertEqual(result["recording_id"], "recording_001")
        self.assertTrue(result["measurement_ready"])


if __name__ == "__main__":
    unittest.main()
