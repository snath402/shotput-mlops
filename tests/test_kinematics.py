import math
import unittest

from shotput_mlops.kinematics import (
    compute_angular_kinematics,
    coordination_timing,
    kinematics_metadata,
)


class AngularKinematicsTests(unittest.TestCase):
    def test_constant_angle_has_zero_derivatives(self) -> None:
        times = [index / 100.0 for index in range(11)]
        result = compute_angular_kinematics(
            times,
            [90.0] * len(times),
            signal_name="test knee angle",
        )
        self.assertEqual(result.status, "available")
        self.assertTrue(all(
            value is not None and abs(value) < 1e-9
            for value in result.velocity_deg_s
        ))
        self.assertTrue(all(
            value is not None and abs(value) < 1e-9
            for value in result.acceleration_deg_s2
        ))

    def test_linear_angle_has_constant_velocity_and_zero_acceleration(self) -> None:
        times = [index / 100.0 for index in range(11)]
        result = compute_angular_kinematics(
            times,
            [2.0 * index for index in range(11)],
            signal_name="test elbow angle",
        )
        self.assertEqual(result.status, "available")
        non_null_velocity = [
            value for value in result.velocity_deg_s if value is not None
        ]
        non_null_acceleration = [
            value for value in result.acceleration_deg_s2 if value is not None
        ]
        interior_velocity = non_null_velocity[4:-4]
        interior_acceleration = non_null_acceleration[4:-4]
        self.assertTrue(all(abs(value - 200.0) < 1e-9 for value in interior_velocity))
        self.assertTrue(all(abs(value) < 1e-7 for value in interior_acceleration))

    def test_missing_segment_withholds_derivatives(self) -> None:
        times = [index / 100.0 for index in range(8)]
        result = compute_angular_kinematics(
            times,
            [10.0, None, 12.0, None, 14.0, None, 16.0, None],
            signal_name="test pelvis",
        )
        self.assertEqual(result.status, "insufficient_evidence")
        self.assertTrue(all(value is None for value in result.velocity_deg_s))

    def test_short_series_is_insufficient_and_metadata_is_complete(self) -> None:
        result = compute_angular_kinematics(
            [0.0, 0.01, 0.02],
            [10.0, 11.0, 12.0],
            signal_name="test knee",
        )
        self.assertEqual(result.status, "insufficient_evidence")
        metadata = kinematics_metadata(100.0)
        self.assertEqual(metadata["units"]["angular_velocity_deg_s"], "degrees/second")
        self.assertIn("joint torque", metadata["not_reported"])
        self.assertEqual(metadata["frame_rate_hz"], 100.0)

    def test_coordination_timing_is_relative_to_release(self) -> None:
        timing = coordination_timing({
            "release": 0.0,
            "pelvis": -0.12,
            "elbow": -0.03,
        })
        self.assertEqual(timing["status"], "available")
        self.assertAlmostEqual(
            timing["offset_from_reference_s"]["pelvis"], -0.12
        )
        self.assertAlmostEqual(
            timing["offset_from_reference_s"]["elbow"], -0.03
        )

    def test_invalid_sampling_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            compute_angular_kinematics(
                [0.0, 0.01, 0.01, 0.03, 0.04, 0.05],
                [10.0, 11.0, 12.0, 13.0, 14.0, 15.0],
                signal_name="test",
            )


if __name__ == "__main__":
    unittest.main()
