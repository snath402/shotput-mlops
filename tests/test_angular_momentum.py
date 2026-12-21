import unittest

from shotput_mlops.angular_momentum import (
    estimate_whole_body_angular_momentum,
)


def payload() -> dict:
    return {
        "schema_version": 1,
        "attempt_id": "throw_demo_001",
        "kinematics_status": "validated",
        "anthropometry_status": "validated",
        "coordinate_frame": "world_m",
        "reference_point_m": [0.0, 0.0, 0.0],
        "segments": [
            {
                "segment_id": "trunk",
                "mass_kg": 30.0,
                "centre_of_mass_m": [0.5, 0.0, 1.0],
                "centre_of_mass_velocity_m_s": [1.0, 0.0, 0.0],
                "inertia_tensor_kg_m2": [
                    [2.0, 0.0, 0.0],
                    [0.0, 3.0, 0.0],
                    [0.0, 0.0, 4.0],
                ],
                "angular_velocity_rad_s": [0.0, 1.0, 0.0],
            }
        ],
    }


class AngularMomentumTests(unittest.TestCase):
    def test_computes_rotational_and_translational_components(self) -> None:
        result = estimate_whole_body_angular_momentum(payload())
        self.assertEqual(result["status"], "estimate")
        self.assertEqual(
            result["components"]["segment_rotational"],
            [0.0, 3.0, 0.0],
        )
        translational = result["components"]["centre_of_mass_translational"]
        self.assertEqual(translational, [0.0, 30.0, 0.0])
        self.assertEqual(
            result["components"]["total"],
            [0.0, 33.0, 0.0],
        )
        self.assertIn("joint torque", result["not_reported"])

    def test_blocks_missing_validation_and_anthropometry(self) -> None:
        record = payload()
        record["kinematics_status"] = "insufficient_evidence"
        result = estimate_whole_body_angular_momentum(record)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIsNone(result["components"])

        record = payload()
        record["anthropometry_status"] = "unvalidated"
        result = estimate_whole_body_angular_momentum(record)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIn("anthropometry", result["reason"])

    def test_rejects_invalid_segment_values(self) -> None:
        record = payload()
        record["segments"][0]["inertia_tensor_kg_m2"] = [
            [2.0, 0.0, 0.0],
            [0.0, -3.0, 0.0],
            [0.0, 0.0, 4.0],
        ]
        with self.assertRaisesRegex(ValueError, "positive semidefinite"):
            estimate_whole_body_angular_momentum(record)


if __name__ == "__main__":
    unittest.main()
