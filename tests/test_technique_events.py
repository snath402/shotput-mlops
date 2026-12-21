from __future__ import annotations

import unittest

from shotput_mlops.technique_events import (
    CameraEvidence,
    EventFrameRange,
    HoldingBarMetadata,
    LandmarkEvidence,
    PhaseCoverage,
    SeatedSetup,
    TechniqueEventEvidence,
)


def base_record(**changes: object) -> TechniqueEventEvidence:
    fields: dict[str, object] = {
        "attempt_id": "attempt-001",
        "reviewer_id": "reviewer-01",
        "context": "training",
        "approach": "unknown",
        "approach_source": "unknown",
        "variant": None,
        "throwing_hand": "unknown",
        "recovery": "unknown",
        "camera": CameraEvidence("cam-side-1", "side", 60.0),
        "frame_count": 120,
    }
    fields.update(changes)
    return TechniqueEventEvidence(**fields)  # type: ignore[arg-type]


class TechniqueEventEvidenceTests(unittest.TestCase):
    def test_clipped_approach_stays_unknown_and_not_visible(self) -> None:
        record = base_record(
            visible_phase_coverage=(
                PhaseCoverage(
                    "approach", "not_visible", note="Clip begins at power position."
                ),
                PhaseCoverage("delivery", "visible", 0, 80),
                PhaseCoverage(
                    "follow_through",
                    "not_visible",
                    note="Clip ends at release.",
                ),
            ),
            events=(
                EventFrameRange(
                    0, "release", "delivery", "visible", 78, 78
                ),
            ),
        )

        self.assertEqual(record.approach, "unknown")
        self.assertEqual(record.recovery, "unknown")
        self.assertEqual(record.visible_phase_coverage[0].outcome, "not_visible")
        self.assertEqual(record.visible_phase_coverage[2].outcome, "not_visible")
        self.assertEqual([event.event_name for event in record.events], ["release"])

    def test_omitted_events_remain_unannotated(self) -> None:
        record = base_record(
            visible_phase_coverage=(PhaseCoverage("delivery", "visible", 0, 90),),
        )

        self.assertEqual(record.events, ())

    def test_not_observed_requires_visible_phase_coverage(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires visible coverage"):
            base_record(
                visible_phase_coverage=(
                    PhaseCoverage(
                        "approach", "not_visible", note="Outside the clip."
                    ),
                ),
                events=(
                    EventFrameRange(
                        0,
                        "glide_drive",
                        "approach",
                        "not_observed",
                        note="No event label.",
                    ),
                ),
            )

    def test_seated_setup_and_holding_bar_are_recorded(self) -> None:
        record = base_record(
            approach="seated_put",
            approach_source="coach_confirmed",
            seated_setup=SeatedSetup(
                seat_type="throwing frame",
                orientation="side",
                stationary_at_start="visible",
                seat_contact_through_landing="ambiguous",
                note="Seat edge partly hidden at landing.",
            ),
            holding_bar=HoldingBarMetadata(
                present=True,
                used_for_support=True,
                description="Horizontal fixed bar.",
                inspection_reference="local-inspection-01",
            ),
        )

        self.assertEqual(record.seated_setup.orientation, "side")
        self.assertTrue(record.holding_bar.used_for_support)

    def test_seated_attempt_requires_setup_and_bar_metadata(self) -> None:
        with self.assertRaisesRegex(ValueError, "require seated setup"):
            base_record(approach="seated_put", approach_source="human_reviewer")

    def test_rejects_out_of_clip_and_reversed_ranges(self) -> None:
        with self.assertRaisesRegex(ValueError, "within the clip"):
            base_record(
                events=(
                    EventFrameRange(
                        0, "release", "delivery", "visible", 118, 120
                    ),
                )
            )
        with self.assertRaisesRegex(ValueError, "within the clip"):
            base_record(
                events=(
                    EventFrameRange(
                        0, "release", "delivery", "visible", 20, 19
                    ),
                )
            )

    def test_ambiguous_event_requires_candidate_range_and_reason(self) -> None:
        with self.assertRaisesRegex(ValueError, "must have both frame bounds"):
            base_record(
                events=(
                    EventFrameRange(
                        0,
                        "hip_rotation_onset",
                        "delivery",
                        "ambiguous",
                        note="Pelvis is partly occluded.",
                    ),
                )
            )
        with self.assertRaisesRegex(ValueError, "require a reason"):
            base_record(
                events=(
                    EventFrameRange(
                        0, "hip_rotation_onset", "delivery", "ambiguous", 20, 23
                    ),
                )
            )

    def test_anatomical_unavailability_is_not_occlusion_or_tracking_error(self) -> None:
        record = base_record(
            landmarks=(
                LandmarkEvidence("left_wrist", "anatomical_unavailable"),
                LandmarkEvidence("right_wrist", "occluded"),
                LandmarkEvidence("left_elbow", "tracking_error"),
            ),
        )

        self.assertEqual(
            [landmark.status for landmark in record.landmarks],
            ["anatomical_unavailable", "occluded", "tracking_error"],
        )


if __name__ == "__main__":
    unittest.main()
