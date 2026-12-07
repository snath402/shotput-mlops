from __future__ import annotations

import unittest

from scripts.compare_athlete_hip_proxies import validate_throw_protocols


class ThrowProtocolComparisonTests(unittest.TestCase):
    def test_accepts_matching_throw_protocols(self) -> None:
        validate_throw_protocols([
            {"athlete_id": "athlete_001", "throw_protocol": "standing_power_position"},
            {"athlete_id": "athlete_002", "throw_protocol": "standing_power_position"},
        ])

    def test_rejects_mixed_throw_protocols(self) -> None:
        with self.assertRaisesRegex(ValueError, "matching throw_protocol"):
            validate_throw_protocols([
                {"athlete_id": "athlete_001", "throw_protocol": "standing_power_position"},
                {"athlete_id": "athlete_004", "throw_protocol": "glide"},
            ])

    def test_requires_a_supported_throw_protocol(self) -> None:
        with self.assertRaisesRegex(ValueError, "throw_protocol must be one of"):
            validate_throw_protocols([{"athlete_id": "athlete_001"}])


if __name__ == "__main__":
    unittest.main()