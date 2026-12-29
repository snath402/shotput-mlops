from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from shotput_mlops.progress_api import ProjectProgress, create_app


class ProgressApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        docs = self.root / "docs"
        docs.mkdir()
        with (docs / "project_progress_log.csv").open(
            "w", newline="", encoding="utf-8"
        ) as output:
            writer = csv.DictWriter(
                output,
                fieldnames=[
                    "entry_id", "date_or_period", "phase", "task",
                    "what_was_done", "status", "next_action",
                ],
            )
            writer.writeheader()
            writer.writerow({
                "entry_id": "LOG-001",
                "date_or_period": "today",
                "phase": "setup",
                "task": "Add dashboard",
                "what_was_done": "Connected API",
                "status": "Done",
                "next_action": "Review dashboard",
            })
        with (docs / "jira_backlog_import.csv").open(
            "w", newline="", encoding="utf-8"
        ) as output:
            writer = csv.DictWriter(
                output,
                fieldnames=[
                    "Issue Type", "Summary", "Description",
                    "Priority", "Status", "Labels",
                ],
            )
            writer.writeheader()
            writer.writerow({
                "Issue Type": "Task",
                "Summary": "Add dashboard",
                "Description": "Show progress",
                "Priority": "High",
                "Status": "Done",
                "Labels": "dashboard",
            })

        annotations = self.root / "data" / "annotations"
        annotations.mkdir(parents=True)
        with (annotations / "phase_event_review.csv").open(
            "w", newline="", encoding="utf-8"
        ) as output:
            writer = csv.DictWriter(
                output,
                fieldnames=[
                    "attempt_id", "athlete_id", "session_id", "video_path",
                    "frame_count", "event_name", "outcome",
                    "candidate_start_frame", "candidate_end_frame", "visibility",
                    "confidence", "source", "review_status", "note",
                ],
            )
            writer.writeheader()
            writer.writerows([
                {
                    "attempt_id": "throw_001",
                    "athlete_id": "athlete_001",
                    "session_id": "session_001",
                    "video_path": (
                        "athlete_001/session_001/standing_power_position/"
                        "raw/throw_001.mp4"
                    ),
                    "frame_count": "526",
                    "event_name": "lower_body_movement_initiation",
                    "outcome": "ambiguous",
                    "candidate_start_frame": "344",
                    "candidate_end_frame": "350",
                    "visibility": "visible",
                    "confidence": "0.65",
                    "source": "visual_candidate",
                    "review_status": "needs_human_confirmation",
                    "note": "Candidate range from source frames.",
                },
                {
                    "attempt_id": "throw_001",
                    "athlete_id": "athlete_001",
                    "session_id": "session_001",
                    "video_path": (
                        "athlete_001/session_001/standing_power_position/"
                        "raw/throw_001.mp4"
                    ),
                    "frame_count": "526",
                    "event_name": "release",
                    "outcome": "visible",
                    "candidate_start_frame": "407",
                    "candidate_end_frame": "407",
                    "visibility": "visible",
                    "source": "existing_human",
                    "review_status": "existing_human_confirmed",
                    "note": "Existing confirmed release.",
                },
                {
                    "attempt_id": "another_throw",
                    "athlete_id": "athlete_002",
                    "session_id": "session_001",
                    "video_path": (
                        "athlete_002/session_001/standing_power_position/"
                        "raw/throw_001.mp4"
                    ),
                    "frame_count": "251",
                    "event_name": "release",
                    "outcome": "visible",
                    "candidate_start_frame": "192",
                    "candidate_end_frame": "192",
                    "visibility": "visible",
                    "source": "existing_human",
                    "review_status": "existing_human_confirmed",
                },
            ])
        with (annotations / "pose_reliability_audit.csv").open(
            "w", newline="", encoding="utf-8"
        ) as output:
            writer = csv.DictWriter(
                output,
                fieldnames=[
                    "athlete_id", "video_path", "camera_view",
                    "camera_view_status", "signal", "analysis_window",
                    "visibility_evidence", "availability", "usability",
                    "reason_or_note",
                ],
            )
            writer.writeheader()
            writer.writerow({
                "athlete_id": "athlete_001",
                "video_path": (
                    "athlete_001/session_001/standing_power_position/"
                    "raw/throw_001.mp4"
                ),
                "camera_view": "oblique",
                "camera_view_status": "visual estimate",
                "signal": "pelvis_axis",
                "analysis_window": "330-420",
                "visibility_evidence": "quality gate passes 61/91 frames",
                "availability": "variable",
                "usability": "quality_gated_proxy_only",
                "reason_or_note": "Do not interpret anatomically.",
            })

        self.processed = (
            self.root / "data" / "athletes" / "athlete_001" / "session_001"
            / "standing_power_position" / "processed"
        )
        self.processed.mkdir(parents=True)
        (self.processed / "throw_001_athlete_review.html").write_text(
            "<html></html>", encoding="utf-8"
        )
        manifest = {
            "attempt_id": "throw_001",
            "release_frame": 407,
        }
        (self.processed / "throw_001_pipeline_manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        (self.processed / "throw_001_knee_angles_release_aligned.png").write_bytes(
            b"test-image"
        )
        with (self.processed / "throw_001_kinetic_chain_signals_v3.csv").open(
            "w", newline="", encoding="utf-8"
        ) as output:
            writer = csv.DictWriter(
                output,
                fieldnames=[
                    "athlete_id", "throwing_hand", "release_frame", "frame_index",
                    "seconds_from_release", "throw_knee_angle_deg",
                    "support_knee_angle_deg", "throw_foot_speed_torso_lengths_s",
                    "support_foot_speed_torso_lengths_s", "pelvis_axis_angle_deg",
                    "shoulder_pelvis_separation_signed_deg",
                    "shoulder_pelvis_separation_abs_deg", "throw_elbow_angle_deg",
                    "throw_wrist_speed_torso_lengths_s", "support_elbow_angle_deg",
                    "support_shoulder_speed_torso_lengths_s",
                ],
            )
            writer.writeheader()
            writer.writerows([
                {
                    "athlete_id": "athlete_001",
                    "throwing_hand": "right",
                    "release_frame": "407",
                    "frame_index": "406",
                    "seconds_from_release": "-0.1",
                    "throw_knee_angle_deg": "150",
                    "support_knee_angle_deg": "160",
                    "shoulder_pelvis_separation_signed_deg": "20",
                    "shoulder_pelvis_separation_abs_deg": "20",
                    "support_elbow_angle_deg": "110",
                },
                {
                    "athlete_id": "athlete_001",
                    "throwing_hand": "right",
                    "release_frame": "407",
                    "frame_index": "407",
                    "seconds_from_release": "0.0",
                    "throw_knee_angle_deg": "155",
                    "support_knee_angle_deg": "165",
                    "throw_foot_speed_torso_lengths_s": "2.5",
                    "shoulder_pelvis_separation_signed_deg": "-25",
                    "shoulder_pelvis_separation_abs_deg": "25",
                    "support_elbow_angle_deg": "125",
                },
            ])
        with (self.processed / "throw_001_hip_proxy_quality.csv").open(
            "w", newline="", encoding="utf-8"
        ) as output:
            writer = csv.DictWriter(
                output,
                fieldnames=["frame_index", "angle_usable", "angle_quality"],
            )
            writer.writeheader()
            writer.writerow({
                "frame_index": "406",
                "angle_usable": "True",
                "angle_quality": "ok",
            })
            writer.writerow({
                "frame_index": "407",
                "angle_usable": "False",
                "angle_quality": "hip_span_small",
            })
        app = create_app(self.root)
        app.state.auth.create_user(
            "admin",
            "test-password",
            "admin",
            display_name="Test Admin",
        )
        app.state.auth.create_user(
            "athlete001",
            "test-password",
            "athlete",
            athlete_id="athlete_001",
            display_name="Athlete 001",
        )
        app.state.auth.create_user(
            "athlete002",
            "test-password",
            "athlete",
            athlete_id="athlete_002",
            display_name="Athlete 002",
        )
        self.client = TestClient(app)
        login = self.client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "test-password"},
        )
        self.assertEqual(login.status_code, 200)

    def tearDown(self) -> None:
        self.client.close()
        self.temporary_directory.cleanup()

    def test_overview_combines_backlog_progress_and_attempts(self) -> None:
        response = self.client.get("/api/overview")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["backlog_total"], 1)
        self.assertEqual(response.json()["progress_entries"], 1)
        self.assertEqual(response.json()["attempts_total"], 1)
        self.assertEqual(response.json()["attempts_complete"], 0)

    def test_measurement_capability_matrix_separates_availability_and_quality(self) -> None:
        unknown = self.client.get("/api/measurement-capabilities").json()
        knee = next(
            item for item in unknown["measurements"]
            if item["field"] == "throw_knee_angle_deg"
        )
        self.assertEqual(unknown["camera_view_category"], "unknown")
        self.assertEqual(knee["availability_status"], "available")
        self.assertEqual(knee["quality_status"], "insufficient_evidence")
        self.assertIn("not an anatomical", knee["quality_reason"])
        self.assertIn("2D projection", knee["label"])

        side = self.client.get(
            "/api/measurement-capabilities",
            params={
                "camera_view": "side",
                "camera_view_source": "human_confirmed",
            },
        ).json()
        knee = next(
            item for item in side["measurements"]
            if item["field"] == "throw_knee_angle_deg"
        )
        self.assertEqual(knee["quality_status"], "qualified")
        self.assertIn("2D image-plane projection", knee["quality_reason"])

        oblique = self.client.get(
            "/api/measurement-capabilities",
            params={
                "camera_view": "oblique",
                "camera_view_source": "human_confirmed",
            },
        ).json()
        self.assertTrue(all(
            item["quality_status"] == "insufficient_evidence"
            for item in oblique["measurements"]
        ))
        self.assertEqual(
            self.client.get(
                "/api/measurement-capabilities",
                params={"camera_view": "rear-left"},
            ).status_code,
            422,
        )

    def test_attempt_review_exposes_data_availability_separately(self) -> None:
        review = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/review"
        ).json()
        knee = review["knee_angles"][0]
        self.assertEqual(knee["availability_status"], "available")
        self.assertEqual(knee["quality_status"], "insufficient_evidence")
        self.assertEqual(
            review["measurement_capabilities"]["camera_view_category"], "unknown"
        )
        release = next(
            item for item in review["measurement_capabilities"]["measurements"]
            if item["field"] == "release_frame"
        )
        self.assertEqual(release["availability_status"], "available")
        self.assertEqual(release["quality_status"], "available")
        wrist = next(
            item for item in review["kinetic_chain"]
            if item["field"] == "throw_wrist_speed_torso_lengths_s"
        )
        self.assertEqual(wrist["availability_status"], "unavailable")

    def test_rule_review_contract_endpoint_is_provenance_and_claim_limited(self) -> None:
        response = self.client.get("/api/rule-review/contract")
        self.assertEqual(response.status_code, 200)
        contract = response.json()
        self.assertEqual(contract["contract_version"], "2.0.0")
        self.assertEqual(
            [item["value"] for item in contract["statuses"]],
            [
                "no_issue_observed",
                "review_required",
                "insufficient_evidence",
                "not_applicable",
            ],
        )
        self.assertIn("specification_version", contract["rule_source_fields"])
        self.assertIn("start_frame", contract["frame_evidence_fields"])
        self.assertIn("reviewer_id", contract["adjudication_fields"])
        self.assertEqual(
            contract["adjudication_statuses"],
            ["not_requested", "pending", "completed"],
        )
        self.assertIn("official_result", contract["official_result_fields"])
        self.assertTrue(contract["not_applicable_reason_required"])
        self.assertIn("not an official judge decision", contract["official_judging_prohibition"])

    def test_attempt_asset_endpoint_only_serves_available_allowlisted_images(self) -> None:
        base = (
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/assets/"
        )
        response = self.client.get(base + "knee_angles")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"test-image")
        self.assertEqual(self.client.get(base + "report.html").status_code, 404)
        self.assertEqual(self.client.get(base + "landmark_frames").status_code, 404)

    def test_missing_progress_files_are_reported_as_unavailable(self) -> None:
        (self.root / "docs" / "jira_backlog_import.csv").unlink()
        response = self.client.get("/api/backlog")
        self.assertEqual(response.status_code, 503)
        self.assertIn("Progress data file not found", response.json()["detail"])

    def test_legacy_attempt_recovers_release_and_exposes_evidence_summary(self) -> None:
        (self.processed / "throw_001_pipeline_manifest.json").unlink()
        attempt = self.client.get("/api/attempts").json()[0]
        self.assertEqual(attempt["manifest_status"], "legacy run (no manifest)")
        self.assertEqual(attempt["release_frame"], 407)
        self.assertEqual(
            attempt["release_frame_source"], "kinetic-chain signal CSV"
        )

        review = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/review"
        )
        self.assertEqual(review.status_code, 200)
        summary = review.json()
        self.assertEqual(summary["knee_angles"][0]["release_value"], 155)
        self.assertIsNone(
            summary["hip_shoulder_separation"]["release_value"]
        )
        self.assertEqual(summary["camera_view_category"], "unknown")
        self.assertEqual(
            summary["knee_angles"][0]["quality_status"], "insufficient_evidence"
        )
        self.assertEqual(summary["knee_angles"][0]["release_value"], 155)
        self.assertIn(
            "not an anatomical",
            summary["knee_angles"][0]["quality_reason"],
        )
        self.assertFalse(
            summary["hip_shoulder_separation"]["hip_proxy_quality"]["usable_at_release"]
        )
        separation = summary["hip_shoulder_separation"]
        self.assertEqual(separation["quality_status"], "insufficient_evidence")
        self.assertEqual(separation["samples"], 1)
        self.assertEqual(separation["range_min"], 20)
        self.assertEqual(separation["range_max"], 20)
        self.assertEqual(separation["valid_hip_proxy_samples"], 1)
        self.assertEqual(separation["quality_coverage_percent"], 50)
        self.assertIsNone(summary["series"][1][
            "shoulder_pelvis_separation_signed_deg"
        ])
        self.assertEqual(len(summary["series"]), 2)
        self.assertEqual(summary["series"][0]["frame_index"], 406)
        self.assertEqual(summary["series"][1]["frame_index"], 407)

    def test_review_profile_excludes_unreliable_support_elbow_signal(self) -> None:
        reason = "Not assessed: block-side elbow is not reliably visible in this view."
        profile_path = self.processed / "throw_001_review_profile.json"
        profile_path.write_text(json.dumps({
            "camera_view": "User-confirmed rear-oblique view.",
            "excluded_signals": {"support_elbow_angle_deg": reason},
        }), encoding="utf-8")

        review = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/review"
        ).json()
        elbow = next(
            metric for metric in review["kinetic_chain"]
            if metric["field"] == "support_elbow_angle_deg"
        )
        self.assertIsNone(elbow["release_value"])
        self.assertEqual(elbow["not_assessed_reason"], reason)
        self.assertEqual(elbow["quality_status"], "insufficient_evidence")
        self.assertEqual(elbow["quality_reason"], reason)
        self.assertEqual(review["camera_view"], "User-confirmed rear-oblique view.")
        self.assertEqual(review["camera_view_category"], "oblique")
        capability = next(
            item for item in review["measurement_capabilities"]["measurements"]
            if item["field"] == "support_elbow_angle_deg"
        )
        self.assertEqual(capability["availability_status"], "unavailable")
        self.assertEqual(capability["quality_reason"], reason)
        self.assertTrue(all(
            point["support_elbow_angle_deg"] is None
            for point in review["series"]
        ))

    def test_reads_recording_view_from_attempt_annotation_config(self) -> None:
        annotations = self.processed.parent / "annotations"
        annotations.mkdir()
        (annotations / "throw_001.json").write_text(json.dumps({
            "camera_view": "side",
            "camera_view_source": "human_confirmed",
        }), encoding="utf-8")

        review = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/review"
        ).json()
        self.assertEqual(review["camera_view"], "side")
        self.assertEqual(review["camera_view_source"], "human_confirmed")
        self.assertEqual(review["camera_view_category"], "side")
        self.assertEqual(review["knee_angles"][0]["quality_status"], "qualified")
        separation = review["hip_shoulder_separation"]
        self.assertIn("2D projection", separation["label"])
        self.assertEqual(separation["quality_status"], "insufficient_evidence")
        self.assertIn(
            "release-frame visibility/span quality check",
            separation["quality_reason"],
        )


    def test_flags_attempts_with_unsupported_technique(self) -> None:
        annotations = self.processed.parent / "annotations"
        annotations.mkdir()
        (annotations / "throw_001.json").write_text(
            json.dumps({"throw_style": "rotational"}), encoding="utf-8"
        )
        attempt = self.client.get("/api/attempts").json()[0]
        self.assertEqual(attempt["throw_style"], "rotational")
        self.assertFalse(attempt["technique_supported"])

    def test_attempt_without_throw_style_stays_supported(self) -> None:
        attempt = self.client.get("/api/attempts").json()[0]
        self.assertIsNone(attempt["throw_style"])
        self.assertTrue(attempt["technique_supported"])

    def test_unconfirmed_view_is_not_qualified(self) -> None:
        annotations = self.processed.parent / "annotations"
        annotations.mkdir()
        (annotations / "throw_001.json").write_text(json.dumps({
            "camera_view": "side",
            "camera_view_source": "visual_estimate",
        }), encoding="utf-8")

        review = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/review"
        ).json()
        knee = review["knee_angles"][0]
        self.assertEqual(knee["quality_status"], "insufficient_evidence")
        self.assertIn("not human-confirmed", knee["quality_reason"])
        self.assertEqual(knee["release_value"], 155)

    def test_review_profile_excludes_view_sensitive_angle_series(self) -> None:
        reason = "Not assessed: rear-oblique camera projection."
        profile_path = self.processed / "throw_001_review_profile.json"
        profile_path.write_text(json.dumps({
            "camera_view": "User-confirmed rear-oblique view.",
            "excluded_signals": {
                "throw_knee_angle_deg": reason,
                "shoulder_pelvis_separation_signed_deg": reason,
            },
        }), encoding="utf-8")

        review = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/review"
        ).json()
        knee = next(
            metric for metric in review["knee_angles"]
            if metric["field"] == "throw_knee_angle_deg"
        )
        separation = review["hip_shoulder_separation"]
        self.assertIsNone(knee["release_value"])
        self.assertEqual(knee["not_assessed_reason"], reason)
        self.assertIsNone(separation["release_value"])
        self.assertIsNone(separation["absolute_release_value"])
        self.assertEqual(separation["valid_hip_proxy_samples"], 0)
        self.assertEqual(separation["not_assessed_reason"], reason)
        self.assertTrue(all(
            point["throw_knee_angle_deg"] is None
            and point["shoulder_pelvis_separation_signed_deg"] is None
            for point in review["series"]
        ))

    def test_manifest_selects_hip_proxy_instead_of_newer_named_duplicate(self) -> None:
        manifest_path = self.processed / "throw_001_pipeline_manifest.json"
        manifest = {
            "attempt_id": "throw_001",
            "release_frame": 407,
            "outputs": [
                (
                    self.processed / "throw_001_hip_proxy_330_420.csv"
                ).relative_to(self.root).as_posix(),
            ],
        }
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        for filename, usable, quality in (
            ("throw_001_hip_proxy_330_420.csv", "False", "hip_span_small"),
            ("throw_001_hip_proxy_000_250_quality_final.csv", "True", "ok"),
        ):
            with (self.processed / filename).open(
                "w", newline="", encoding="utf-8"
            ) as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=["frame_index", "angle_usable", "angle_quality"],
                )
                writer.writeheader()
                writer.writerow({
                    "frame_index": "407",
                    "angle_usable": usable,
                    "angle_quality": quality,
                })

        review = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/review"
        ).json()
        self.assertFalse(
            review["hip_shoulder_separation"]["hip_proxy_quality"]["usable_at_release"]
        )
        self.assertEqual(
            review["hip_shoulder_separation"]["hip_proxy_quality"]["quality_at_release"],
            "hip_span_small",
        )

    def test_asset_lookup_uses_artifact_stem_when_manifest_attempt_id_differs(self) -> None:
        manifest_path = self.processed / "throw_001_pipeline_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["attempt_id"] = "attempt_alias"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        response = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/attempt_alias/assets/knee_angles"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"test-image")

    def test_attempt_without_signal_csv_reports_findings_unavailable(self) -> None:
        (self.processed / "throw_001_kinetic_chain_signals_v3.csv").unlink()
        response = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/review"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("not available", response.json()["unavailable_reason"])

    def test_attempt_insights_returns_only_selected_attempt_visualization_data(self) -> None:
        response = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/insights"
        )
        self.assertEqual(response.status_code, 200)
        insights = response.json()
        self.assertTrue(insights["available"])
        self.assertEqual(insights["frame_count"], 526)
        self.assertEqual(
            [event["event_name"] for event in insights["events"]],
            ["lower_body_movement_initiation", "release"],
        )
        self.assertEqual(
            insights["events"][0]["candidate_start_frame"], 344
        )
        self.assertEqual(
            insights["events"][1]["source"], "existing_human"
        )
        self.assertEqual(len(insights["reliability"]), 1)
        self.assertEqual(
            insights["reliability"][0]["usability"],
            "quality_gated_proxy_only",
        )
        self.assertNotIn("another_throw", response.text)

    def test_attempt_insights_rejects_out_of_range_candidate_frames(self) -> None:
        path = self.root / "data" / "annotations" / "phase_event_review.csv"
        with path.open("r", newline="", encoding="utf-8") as source:
            rows = list(csv.DictReader(source))
        rows[0]["candidate_end_frame"] = "526"
        with path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

        with self.assertRaises(ValueError):
            self.client.get(
                "/api/attempts/athlete_001/session_001/standing_power_position"
                "/throw_001/insights"
            )

    def test_advanced_outputs_require_manifest_listing_and_hide_raw_fields(self) -> None:
        base = (
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/advanced-outputs"
        )
        release_path = self.processed / "throw_001_release_parameters.json"
        momentum_path = self.processed / "throw_001_angular_momentum.json"
        release_path.write_text(json.dumps({
            "schema_version": 1,
            "status": "estimate",
            "attempt_id": "throw_001",
            "release_frame": 407,
            "coordinate_frame": "world_m",
            "speed_m_s": 12.3,
            "elevation_angle_deg": 38.0,
            "horizontal_direction_deg": -4.0,
            "release_position_m": [1.0, 2.0, 3.0],
            "velocity_m_s": [4.0, 5.0, 6.0],
            "uncertainty": {
                "status": "not_quantified",
                "reason": "Calibration uncertainty has not been propagated.",
            },
        }), encoding="utf-8")
        momentum_path.write_text(json.dumps({
            "schema_version": 1,
            "status": "estimate",
            "attempt_id": "throw_001",
            "coordinate_frame": "world_m",
            "units": "kg*m^2/s",
            "components": {
                "segment_rotational": [1.0, 2.0, 3.0],
                "centre_of_mass_translational": [4.0, 5.0, 6.0],
                "total": [5.0, 7.0, 9.0],
            },
            "segments": [{"segment_id": "private-detail"}],
            "uncertainty": {
                "status": "not_quantified",
                "reason": "Uncertainty has not been propagated.",
            },
        }), encoding="utf-8")

        unavailable = self.client.get(base).json()
        self.assertEqual(
            unavailable["release_parameters"]["availability_status"],
            "unavailable",
        )
        self.assertIn(
            "No manifest-listed",
            unavailable["release_parameters"]["reason"],
        )

        manifest_path = self.processed / "throw_001_pipeline_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["outputs"] = [
            release_path.relative_to(self.root).as_posix(),
            momentum_path.relative_to(self.root).as_posix(),
        ]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        response = self.client.get(base)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["release_parameters"]["quality_status"], "estimate")
        self.assertEqual(
            result["release_parameters"]["values"]["speed_m_s"], 12.3
        )
        self.assertEqual(
            result["release_parameters"]["uncertainty_status"], "not_quantified"
        )
        self.assertEqual(
            result["angular_momentum"]["values"]["total"], [5.0, 7.0, 9.0]
        )
        self.assertNotIn("release_position_m", response.text)
        self.assertNotIn("velocity_m_s", response.text)
        self.assertNotIn("private-detail", response.text)
        self.assertNotIn(str(self.processed), response.text)

    def test_validation_summary_requires_manifest_and_reviewed_coverage(self) -> None:
        base = ("/api/attempts/athlete_001/session_001/standing_power_position"
                "/throw_001/advanced-outputs")
        path = self.processed / "throw_001_event_validation.json"
        data = {"attempt_id": "throw_001", "event_type": "region_motion", "frame_count": 100,
                "tolerance_frames": 0, "coverage_human_reviewed": True, "reviewed_ranges": [[0, 49]],
                "reference_events": [[10, 12]], "predicted_events": [[10, 11], [60, 61]],
                "source_video_sha256": "a" * 64, "reference_provenance": "independent reviewer",
                "private_reference": "do-not-expose"}
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.client.get(base).json()["event_validation"]["availability_status"], "unavailable")
        manifest_path = self.processed / "throw_001_pipeline_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["video_sha256"] = "a" * 64
        manifest["outputs"] = [path.relative_to(self.root).as_posix()]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        response = self.client.get(base)
        self.assertEqual(response.json()["event_validation"]["values"]["excluded_predictions"], 1)
        self.assertNotIn("do-not-expose", response.text)
        data["coverage_human_reviewed"] = False
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.client.get(base).json()["event_validation"]["quality_status"], "insufficient_evidence")

    def test_rule_review_requires_manifest_and_hides_video_reference(self) -> None:
        from shotput_mlops.attempt_rule_review import assemble_attempt_review
        from shotput_mlops.rule_review import FrameEvidence, RuleReview, RuleReviewOutcome, RuleSpecification

        base = ("/api/attempts/athlete_001/session_001/standing_power_position"
                "/throw_001/advanced-outputs")
        spec = RuleSpecification("rule", "v1", "source", "edition", "reference", "criterion", ("foot",))
        evidence = FrameEvidence("private-video", "camera", 3, 5, "event", "visible")
        review = RuleReview("throw_001", "check", "rule", "v1", RuleReviewOutcome.REVIEW_REQUIRED,
                            "visible", (evidence,), source_name="source", source_edition="edition",
                            source_rule_reference="reference")
        path = self.processed / "throw_001_rule_review.json"
        path.write_text(json.dumps(assemble_attempt_review("throw_001", [review], [spec])), encoding="utf-8")
        self.assertEqual(self.client.get(base).json()["rule_review"]["availability_status"], "unavailable")
        manifest_path = self.processed / "throw_001_pipeline_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["outputs"] = [path.relative_to(self.root).as_posix()]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        response = self.client.get(base)
        self.assertEqual(response.json()["rule_review"]["checks"][0]["outcome"], "review_required")
        self.assertNotIn("private-video", response.text)

    def test_trajectory_requires_manifest_and_valid_reviewed_evidence(self) -> None:
        from shotput_mlops.shot_trajectory import estimate_shot_trajectory

        base = ("/api/attempts/athlete_001/session_001/standing_power_position"
                "/throw_001/advanced-outputs")
        path = self.processed / "throw_001_shot_trajectory.json"
        data = {
            "schema_version": 1, "attempt_id": "throw_001", "coordinate_frame": "field",
            "frame_rate_hz": 100, "calibration_status": "validated",
            "geometry_status": "validated", "track_status": "human_reviewed",
            "first_contact_status": "human_confirmed", "circle_center_xy_m": [0, 0],
            "circle_radius_m": 1, "geometry_horizontal_error_bound_m": .02,
            "landing_horizontal_error_bound_m": .08, "first_contact_frame": 10,
            "contact_evidence_frames": [9, 10], "first_contact_xy_m": [3, 4],
            "observations": [
                {"frame_index": 5, "position_m": [1, 1, 2], "confidence": .9, "visible": True},
                {"frame_index": 7, "position_m": [2, 2, 1], "confidence": .9, "visible": True},
            ],
        }
        record = estimate_shot_trajectory(data)
        path.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(self.client.get(base).json()["shot_trajectory"]["availability_status"], "unavailable")
        manifest_path = self.processed / "throw_001_pipeline_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["outputs"] = [path.relative_to(self.root).as_posix()]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        response = self.client.get(base)
        self.assertEqual(response.json()["shot_trajectory"]["values"]["estimated_distance_m"], 4)
        self.assertNotIn("landing_xy_m", response.text)
        record["first_contact_status"] = "unknown"
        path.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(self.client.get(base).json()["shot_trajectory"]["quality_status"], "insufficient_evidence")

    def test_advanced_output_quality_and_auth_states(self) -> None:
        base = (
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/advanced-outputs"
        )
        anonymous = TestClient(self.client.app)
        try:
            self.assertEqual(anonymous.get(base).status_code, 401)
            login = anonymous.post(
                "/api/auth/login",
                json={"username": "athlete002", "password": "test-password"},
            )
            self.assertEqual(login.status_code, 200)
            self.assertEqual(anonymous.get(base).status_code, 403)
        finally:
            anonymous.close()

        release_path = self.processed / "throw_001_release_parameters.json"
        release_path.write_text(json.dumps({
            "schema_version": 1,
            "status": "insufficient_evidence",
            "reason": "Validated calibration is required.",
        }), encoding="utf-8")
        manifest_path = self.processed / "throw_001_pipeline_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["outputs"] = [
            release_path.relative_to(self.root).as_posix(),
        ]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        result = self.client.get(base).json()
        release = result["release_parameters"]
        self.assertEqual(release["quality_status"], "insufficient_evidence")
        self.assertIsNone(release["values"])
        self.assertIn("insufficient", release["reason"])
        self.assertEqual(
            result["angular_momentum"]["availability_status"], "unavailable"
        )

        release_path.write_text(json.dumps({
            "schema_version": 1,
            "status": "estimate",
            "attempt_id": "throw_001",
            "speed_m_s": 12.3,
            "elevation_angle_deg": 38.0,
            "horizontal_direction_deg": -4.0,
            "uncertainty": {
                "status": "insufficient_evidence",
                "reason": "Calibration uncertainty is invalid.",
            },
        }), encoding="utf-8")
        result = self.client.get(base).json()["release_parameters"]
        self.assertEqual(result["quality_status"], "insufficient_evidence")
        self.assertIsNone(result["values"])
        self.assertIn("uncertainty", result["reason"])

    def test_advanced_outputs_reject_processed_directory_outside_attempt(self) -> None:
        progress = ProjectProgress(self.root)
        attempt = {
            "athlete_id": "athlete_001",
            "session_id": "session_001",
            "technique": "standing_power_position",
            "attempt_id": "throw_001",
            "artifact_stem": "throw_001",
        }
        original_resolve = Path.resolve
        with tempfile.TemporaryDirectory() as external_directory:
            external = Path(external_directory)
            listed_output = self.processed / "throw_001_release_parameters.json"
            (external / listed_output.name).write_text(json.dumps({
                "schema_version": 1,
                "status": "estimate",
                "attempt_id": "throw_001",
                "speed_m_s": 12.3,
                "elevation_angle_deg": 38.0,
                "horizontal_direction_deg": -4.0,
                "uncertainty": {"status": "not_quantified"},
            }), encoding="utf-8")
            (external / "throw_001_pipeline_manifest.json").write_text(
                json.dumps({
                    "attempt_id": "throw_001",
                    "outputs": [listed_output.relative_to(self.root).as_posix()],
                }),
                encoding="utf-8",
            )

            def resolve_path(path: Path, *args, **kwargs) -> Path:
                if path == self.processed:
                    return external
                return original_resolve(path, *args, **kwargs)

            with patch.object(progress, "attempts", return_value=[attempt]):
                with patch.object(
                    Path,
                    "resolve",
                    autospec=True,
                    side_effect=resolve_path,
                ):
                    result = progress.attempt_advanced_outputs(
                        "athlete_001",
                        "session_001",
                        "standing_power_position",
                        "throw_001",
                    )

        self.assertEqual(
            result["release_parameters"]["availability_status"],
            "unavailable",
        )
        self.assertIsNone(result["release_parameters"]["values"])
        self.assertIn("outside the project or attempt", result["release_parameters"]["reason"])

    def test_athlete_cannot_view_another_athletes_attempt(self) -> None:
        login = self.client.post(
            "/api/auth/login",
            json={"username": "athlete002", "password": "test-password"},
        )
        self.assertEqual(login.status_code, 200)

        attempts = self.client.get("/api/attempts")
        self.assertEqual(attempts.status_code, 200)
        self.assertEqual(attempts.json(), [])

        denied = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/review"
        )
        self.assertEqual(denied.status_code, 403)

        denied_asset = self.client.get(
            "/api/attempts/athlete_001/session_001/standing_power_position"
            "/throw_001/assets/knee_angles"
        )
        self.assertEqual(denied_asset.status_code, 403)

    def test_athlete001_only_sees_own_attempts(self) -> None:
        login = self.client.post(
            "/api/auth/login",
            json={"username": "athlete001", "password": "test-password"},
        )
        self.assertEqual(login.status_code, 200)

        attempts = self.client.get("/api/attempts")
        self.assertEqual(attempts.status_code, 200)
        self.assertEqual(len(attempts.json()), 1)
        self.assertEqual(attempts.json()[0]["athlete_id"], "athlete_001")


if __name__ == "__main__":
    unittest.main()
