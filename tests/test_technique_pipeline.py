import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from shotput_mlops.technique_pipeline import (
    NON_STANDING_PHASE_LABELS,
    build_technique_review_report,
)
from shotput_mlops.techniques import TECHNIQUE_PROTOCOLS
from scripts.run_technique_review_pipeline import initialize_review_config, run


def evidence(approach="linear_glide", attempt_id="attempt-1", **overrides):
    row = {
        "attempt_id": attempt_id,
        "reviewer_id": "reviewer-1",
        "context": "training",
        "approach": approach,
        "approach_source": "human_reviewer",
        "variant": None,
        "throwing_hand": "right",
        "recovery": "unknown",
        "camera": {"camera_id": "cam-1", "view": "side", "fps": 30.0},
        "frame_count": 120,
        "visible_phase_coverage": [
            {
                "phase": "glide",
                "outcome": "visible",
                "frame_start": 20,
                "frame_end": 40,
                "note": "",
            },
        ],
        "events": [
            {
                "order_index": 0,
                "event_name": "release",
                "phase": "delivery",
                "outcome": "ambiguous",
                "frame_start": 75,
                "frame_end": 77,
                "confidence": None,
                "note": "The release is partly occluded.",
            },
        ],
        "seated_setup": None,
        "holding_bar": None,
        "landmarks": [],
    }
    row.update(overrides)
    return row


def config(protocol_id="full_glide", event_evidence=None, **overrides):
    row = {
        "schema_version": 1,
        "attempt_id": "attempt-1",
        "protocol_id": protocol_id,
        "context": "training",
        "confirmation_provenance": "coach_confirmed",
        "video_path": "data/athletes/a/s/glide/raw/throw.mp4",
        "evidence": evidence() if event_evidence is None else event_evidence,
    }
    row.update(overrides)
    return row


def build(row=None, **kwargs):
    return build_technique_review_report(
        config() if row is None else row,
        video_name="throw.mp4",
        video_sha256="a" * 64,
        video_frame_count=120,
        video_fps=30.0,
        video_width=1920,
        video_height=1080,
        **kwargs,
    )


class TechniquePipelineTests(unittest.TestCase):
    def test_reviewed_event_timing_preserves_frame_uncertainty(self):
        events = [
            {"order_index": 0, "event_name": "drive", "phase": "drive", "outcome": "visible",
             "frame_start": 10, "frame_end": 12, "confidence": .8, "note": ""},
            {"order_index": 1, "event_name": "contact", "phase": "glide", "outcome": "visible",
             "frame_start": 20, "frame_end": 22, "confidence": .8, "note": ""},
            {"order_index": 2, "event_name": "release", "phase": "delivery", "outcome": "ambiguous",
             "frame_start": 30, "frame_end": 31, "confidence": None, "note": "occluded"},
        ]
        timing = build(config(event_evidence=evidence(events=events)))["reviewed_timing"]
        self.assertEqual(timing["intervals"][0]["frame_interval"], [8, 12])
        self.assertAlmostEqual(timing["intervals"][0]["nominal_seconds_interval"][0], 8 / 30)
        self.assertEqual(timing["intervals"][1]["quality_status"], "insufficient_evidence")
        self.assertIsNone(timing["intervals"][1]["frame_interval"])
        events[1]["frame_start"] = 11
        timing = build(config(event_evidence=evidence(events=events)))["reviewed_timing"]
        self.assertEqual(timing["intervals"][0]["quality_status"], "insufficient_evidence")

    def test_registry_non_standing_families_have_review_pipeline_profiles(self):
        non_standing = {
            protocol.family
            for protocol in TECHNIQUE_PROTOCOLS
            if protocol.family not in ("stationary", "unknown")
        }
        self.assertEqual(non_standing, set(NON_STANDING_PHASE_LABELS))

    def test_review_packet_preserves_evidence_and_does_not_infer_missing_phases(self):
        report = build()

        self.assertEqual(report["pipeline_status"], "review_only")
        self.assertEqual(report["protocol"]["id"], "full_glide")
        self.assertEqual(report["source"]["camera_fps_metadata_status"], "recorded")
        phases = {item["phase"]: item for item in report["phase_coverage"]}
        self.assertEqual(phases["glide"]["outcome"], "visible")
        self.assertEqual(phases["setup"]["outcome"], "unrecorded")
        self.assertEqual(len(report["human_reviewed_events"]), 1)
        self.assertTrue(any("No technique-quality score" in item for item in report["limitations"]))
        self.assertNotIn("technique_score", report)

    def test_pipeline_rejects_standing_unknown_and_family_mismatch(self):
        with self.assertRaisesRegex(ValueError, "not supported"):
            build(config("standing_power_position", evidence("stationary")))
        with self.assertRaisesRegex(ValueError, "not supported"):
            build(config(
                "unknown_unconfirmed",
                evidence("unknown", approach_source="unknown"),
                confirmation_provenance="unconfirmed",
            ))
        with self.assertRaisesRegex(ValueError, "does not match"):
            build(config("full_spin", evidence("linear_glide")))

    def test_pipeline_requires_matching_attempt_and_frame_count(self):
        with self.assertRaisesRegex(ValueError, "attempt_id"):
            build(config(event_evidence=evidence(attempt_id="different")))
        with self.assertRaisesRegex(ValueError, "frame_count"):
            build_technique_review_report(
                config(),
                video_name="throw.mp4",
                video_sha256="a" * 64,
                video_frame_count=121,
                video_fps=30.0,
                video_width=1920,
                video_height=1080,
            )

    def test_pipeline_rejects_non_integer_event_frame_bounds(self):
        row = config()
        row["evidence"]["visible_phase_coverage"][0]["frame_start"] = 20.5
        with self.assertRaisesRegex(ValueError, "frame bounds must be integers"):
            build(row)

    def test_unconfirmed_context_limits_and_seated_bar_variant_are_validated(self):
        with self.assertRaisesRegex(ValueError, "does not support"):
            build(config(
                "half_glide",
                evidence("linear_glide", context="competition"),
                context="competition",
            ))

        seated = evidence(
            approach="seated_put",
            visible_phase_coverage=[],
            events=[],
            seated_setup={
                "seat_type": "fixed",
                "orientation": "side",
                "stationary_at_start": "visible",
                "seat_contact_through_landing": "visible",
                "note": "",
            },
            holding_bar={
                "present": True,
                "used_for_support": True,
                "description": "Bar visible beside the seat.",
                "inspection_reference": None,
            },
        )
        report = build(config("seated_put_with_holding_bar", seated))
        self.assertEqual(report["protocol"]["family"], "seated_put")
        self.assertTrue(report["holding_bar"]["present"])

        seated["holding_bar"]["present"] = False
        with self.assertRaisesRegex(ValueError, "present=true"):
            build(config("seated_put_with_holding_bar", seated))

    def test_initializer_creates_explicit_review_config_without_observations(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            attempt = root / "data" / "athletes" / "a1" / "s1" / "glide"
            raw = attempt / "raw"
            annotations = attempt / "annotations"
            raw.mkdir(parents=True)
            video = raw / "throw.mp4"
            video.touch()
            config_path = annotations / "throw.json"
            metadata = {
                "sha256": "b" * 64,
                "fps": 30.0,
                "frame_count": 120,
                "width": 1920,
                "height": 1080,
            }
            with patch(
                "scripts.run_technique_review_pipeline._inspect_video",
                return_value=metadata,
            ):
                created = initialize_review_config(
                    config_path,
                    root=root,
                    protocol_id="full_glide",
                    context="training",
                    confirmation_provenance="coach_confirmed",
                    approach_source="coach_confirmed",
                    reviewer_id="reviewer-1",
                    camera_id="camera-1",
                    camera_view="side",
                )
            result = json.loads(created.read_text(encoding="utf-8"))
            self.assertEqual(result["evidence"]["approach"], "linear_glide")
            self.assertEqual(result["evidence"]["frame_count"], 120)
            self.assertEqual(result["evidence"]["throwing_hand"], "unknown")
            self.assertEqual(result["evidence"]["events"], [])
            self.assertIsNone(result["evidence"]["seated_setup"])
            with self.assertRaises(FileExistsError):
                initialize_review_config(
                    config_path,
                    root=root,
                    protocol_id="full_glide",
                    context="training",
                    confirmation_provenance="coach_confirmed",
                    approach_source="coach_confirmed",
                    reviewer_id="reviewer-1",
                    camera_id="camera-1",
                    camera_view="side",
                )

    def test_initializer_rejects_context_unsupported_by_selected_protocol(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            attempt = root / "data" / "athletes" / "a1" / "s1" / "glide"
            raw = attempt / "raw"
            raw.mkdir(parents=True)
            (raw / "throw.mp4").touch()
            with self.assertRaisesRegex(ValueError, "does not support"):
                initialize_review_config(
                    attempt / "annotations" / "throw.json",
                    root=root,
                    protocol_id="half_glide",
                    context="competition",
                    confirmation_provenance="coach_confirmed",
                    approach_source="coach_confirmed",
                    reviewer_id="reviewer-1",
                    camera_id="camera-1",
                    camera_view="side",
                )

    def test_initializer_can_target_clip_when_legacy_config_uses_its_stem(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            attempt = root / "data" / "athletes" / "a1" / "s1" / "rotational"
            raw = attempt / "raw"
            annotations = attempt / "annotations"
            raw.mkdir(parents=True)
            annotations.mkdir(parents=True)
            video = raw / "throw.mp4"
            video.touch()
            legacy_config = annotations / "throw.json"
            legacy_config.write_text('{"legacy": true}', encoding="utf-8")
            review_config = annotations / "throw_review.json"
            with patch(
                "scripts.run_technique_review_pipeline._inspect_video",
                return_value={
                    "sha256": "c" * 64,
                    "fps": 30.0,
                    "frame_count": 120,
                    "width": 1920,
                    "height": 1080,
                },
            ):
                initialize_review_config(
                    review_config,
                    root=root,
                    protocol_id="full_spin",
                    context="training",
                    confirmation_provenance="coach_confirmed",
                    approach_source="coach_confirmed",
                    reviewer_id="coach",
                    camera_id="camera_identity_unknown_a1",
                    camera_view="rear",
                    source_video=Path(
                        "data/athletes/a1/s1/rotational/raw/throw.mp4"
                    ),
                    attempt_id="throw",
                )
            self.assertEqual(
                legacy_config.read_text(encoding="utf-8"),
                '{"legacy": true}',
            )
            self.assertTrue(review_config.is_file())
            source_metadata = {
                "sha256": "c" * 64,
                "fps": 30.0,
                "frame_count": 120,
                "width": 1920,
                "height": 1080,
            }
            with patch(
                "scripts.run_technique_review_pipeline._inspect_video",
                return_value=source_metadata,
            ):
                output_path = run(review_config, root, run_id="coach-review-1")
            report = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(
                output_path.name,
                "throw_coach-review-1_technique_review.json",
            )
            self.assertEqual(report["review_run_id"], "coach-review-1")
            with self.assertRaisesRegex(ValueError, "run_id"):
                run(review_config, root, run_id="../unsafe")


if __name__ == "__main__":
    unittest.main()
