from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
from fastapi.testclient import TestClient

from shotput_mlops.progress_api import create_app


class DashboardWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        docs = self.root / "docs"
        docs.mkdir()
        (docs / "project_progress_log.csv").write_text(
            "entry_id,date_or_period,phase,task,what_was_done,status,next_action\n",
            encoding="utf-8",
        )
        (docs / "jira_backlog_import.csv").write_text(
            "Issue Type,Summary,Description,Priority,Status,Labels\n",
            encoding="utf-8",
        )
        app = create_app(self.root)
        self.admin = app.state.auth.create_user(
            "admin", "TestPassword123!", "admin", display_name="Admin",
        )
        self.coach = app.state.auth.create_user(
            "coach", "TestPassword123!", "coach", display_name="Coach",
        )
        app.state.auth.create_user(
            "athlete1", "TestPassword123!", "athlete",
            athlete_id="athlete_001", display_name="Athlete One",
        )
        app.state.auth.create_user(
            "athlete2", "TestPassword123!", "athlete",
            athlete_id="athlete_002", display_name="Athlete Two",
        )
        self.client = TestClient(app)
        self.app = app

    def tearDown(self) -> None:
        self.client.close()
        self.temporary_directory.cleanup()

    def login(self, username: str) -> None:
        response = self.client.post(
            "/api/auth/login",
            json={"username": username, "password": "TestPassword123!"},
        )
        self.assertEqual(response.status_code, 200)

    @staticmethod
    def video_capture_mock(frame_count: int = 12) -> Mock:
        capture = Mock()
        capture.isOpened.return_value = True
        capture.read.return_value = (True, object())
        capture.get.return_value = frame_count
        return capture

    def upload(
        self,
        throw_style: str = "standing",
        attempt_context: str = "unknown",
    ) -> dict[str, object]:
        self.login("athlete1")
        with patch(
            "shotput_mlops.progress_api.cv2.VideoCapture",
            return_value=self.video_capture_mock(),
        ):
            response = self.client.post(
                "/api/uploads",
                data={
                    "entry_date": "2026-12-17",
                    "throw_style": throw_style,
                    "attempt_context": attempt_context,
                    "throwing_hand": "right",
                    "camera_view": "side",
                    "notes": "Test notes",
                },
                files={"file": ("private-name.mp4", b"video-data", "video/mp4")},
            )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_upload_creates_safe_starter_config_and_review_queue_entry(self) -> None:
        uploaded = self.upload()
        self.assertEqual(uploaded["status"], "awaiting_review")
        self.assertEqual(uploaded["frame_count"], 12)
        entry = self.app.state.workflows.get_entry(str(uploaded["entry_id"]))
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertNotIn("private-name", entry["video_relpath"])
        config_path = self.root / entry["config_relpath"]
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(config["camera_view_source"], "visual_estimate")
        self.assertIsNone(config["release_frame"])
        self.assertEqual(config["protocol"], "standing_power_position")
        self.assertEqual(
            config["technique_selection"]["protocol"]["id"],
            "standing_power_position",
        )
        self.assertIsNone(config["attempt_context"])
        self.assertEqual(
            config["competition_profile"]["sport_class"]["status"],
            "unknown",
        )

        self.login("coach")
        queue = self.client.get("/api/review-queue")
        self.assertEqual(queue.status_code, 200)
        self.assertEqual(queue.json()[0]["entry_id"], uploaded["entry_id"])
        self.assertEqual(queue.json()[0]["technique_label"], "Power Position")

    def test_coach_upload_creates_and_lists_new_athlete(self) -> None:
        self.login("coach")
        with patch(
            "shotput_mlops.progress_api.cv2.VideoCapture",
            return_value=self.video_capture_mock(),
        ):
            response = self.client.post(
                "/api/uploads",
                data={
                    "athlete_id": "athlete_new",
                    "entry_date": "2026-12-17",
                    "throw_style": "standing",
                    "attempt_context": "unknown",
                    "throwing_hand": "right",
                    "camera_view": "side",
                },
                files={"file": ("throw.mp4", b"video-data", "video/mp4")},
            )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["athlete_id"], "athlete_new")
        self.assertTrue((self.root / "data" / "athletes" / "athlete_new").is_dir())
        athletes = self.client.get("/api/athletes")
        self.assertEqual(athletes.status_code, 200)
        self.assertIn("athlete_new", athletes.json())

    def test_technique_endpoint_and_upload_store_explicit_context(self) -> None:
        self.login("athlete1")
        techniques = self.client.get("/api/techniques")
        self.assertEqual(techniques.status_code, 200)
        protocol = next(
            item for item in techniques.json() if item["id"] == "full_glide"
        )
        self.assertEqual(protocol["supported_contexts"], ["competition", "training"])

        uploaded = self.upload("full_glide", "training")
        entry = self.app.state.workflows.get_entry(str(uploaded["entry_id"]))
        assert entry is not None
        config_path = self.root / entry["config_relpath"]
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(config["technique_selection"]["protocol"]["id"], "full_glide")
        self.assertEqual(config["technique_selection"]["context"], "training")
        self.assertEqual(config["attempt_context"], "training")

    def test_upload_rejects_context_unsupported_by_selected_technique(self) -> None:
        self.login("athlete1")
        with patch(
            "shotput_mlops.progress_api.cv2.VideoCapture",
            return_value=self.video_capture_mock(),
        ):
            response = self.client.post(
                "/api/uploads",
                data={
                    "entry_date": "2026-12-17",
                    "throw_style": "half_glide",
                    "attempt_context": "competition",
                    "throwing_hand": "right",
                    "camera_view": "side",
                },
                files={"file": ("private-name.mp4", b"video-data", "video/mp4")},
            )
        self.assertEqual(response.status_code, 422)
        self.assertIn("does not support the competition context", response.json()["detail"])

    def test_coach_review_gates_release_frame_and_pipeline_start(self) -> None:
        uploaded = self.upload()
        self.login("coach")
        review_path = f'/api/uploads/{uploaded["entry_id"]}/review'
        invalid = self.client.put(
            review_path,
            json={"camera_view": "side", "release_frame": 12},
        )
        self.assertEqual(invalid.status_code, 422)

        reviewed = self.client.put(
            review_path,
            json={"camera_view": "side", "release_frame": 11},
        )
        self.assertEqual(reviewed.status_code, 200)
        self.assertEqual(reviewed.json()["status"], "ready_for_analysis")

        model_path = self.root / "models" / "pose_landmarker_lite.task"
        model_path.parent.mkdir(parents=True)
        model_path.write_bytes(b"test model placeholder")
        with patch("shotput_mlops.progress_api.subprocess.run") as run:
            run.return_value = Mock(returncode=0)
            started = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/run')
        self.assertEqual(started.status_code, 202)
        run.assert_called_once()
        entry = self.app.state.workflows.get_entry(str(uploaded["entry_id"]))
        self.assertEqual(entry["status"], "complete")

    def test_coach_can_preview_an_exact_video_frame(self) -> None:
        uploaded = self.upload()
        self.login("coach")
        capture = self.video_capture_mock()
        encoded_image = Mock()
        encoded_image.tobytes.return_value = b"jpeg-frame"
        with (
            patch(
                "shotput_mlops.progress_api.cv2.VideoCapture",
                return_value=capture,
            ),
            patch(
                "shotput_mlops.progress_api.cv2.imencode",
                return_value=(True, encoded_image),
            ) as encode,
        ):
            response = self.client.get(
                f'/api/uploads/{uploaded["entry_id"]}/frame?frame_index=4'
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/jpeg")
        self.assertEqual(response.content, b"jpeg-frame")
        capture.set.assert_called_once_with(cv2.CAP_PROP_POS_FRAMES, 4)
        encode.assert_called_once()

    def test_frame_preview_rejects_out_of_range_and_athlete_requests(self) -> None:
        uploaded = self.upload()
        entry_id = str(uploaded["entry_id"])
        self.assertEqual(
            self.client.get(f"/api/uploads/{entry_id}/frame?frame_index=0").status_code,
            403,
        )

        self.login("coach")
        invalid = self.client.get(
            f"/api/uploads/{entry_id}/frame?frame_index={uploaded['frame_count']}"
        )
        self.assertEqual(invalid.status_code, 422)

    def test_analysis_requires_the_pose_model(self) -> None:
        uploaded = self.upload()
        self.login("coach")
        self.client.put(
            f'/api/uploads/{uploaded["entry_id"]}/review',
            json={"camera_view": "side", "release_frame": 11},
        )
        response = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/run')
        self.assertEqual(response.status_code, 503)
        self.assertIn("pose model is not installed", response.json()["detail"])

    def test_athlete_scope_applies_to_uploaded_video_and_log(self) -> None:
        uploaded = self.upload()
        self.login("athlete2")
        log = self.client.get("/api/log")
        self.assertEqual(log.status_code, 200)
        self.assertEqual(log.json(), [])
        denied = self.client.get(f'/api/log/{uploaded["entry_id"]}/video')
        self.assertEqual(denied.status_code, 403)

    def test_non_standing_upload_is_kept_but_not_analysed(self) -> None:
        uploaded = self.upload("half_glide")
        self.app.state.workflows.update_status(
            str(uploaded["entry_id"]), "not_supported",
        )
        self.login("coach")
        queued = self.client.get("/api/review-queue")
        self.assertEqual(queued.status_code, 200)
        self.assertEqual(queued.json()[0]["status"], "not_supported")
        response = self.client.put(
            f'/api/uploads/{uploaded["entry_id"]}/review',
            json={"camera_view": "unknown", "release_frame": None},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "awaiting_annotation")
        run = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/run')
        self.assertEqual(run.status_code, 409)

    def test_coach_creates_and_retrieves_seated_review_packet(self) -> None:
        uploaded = self.upload("seated_put_without_holding_bar", "training")
        self.login("coach")
        reviewed = self.client.put(
            f'/api/uploads/{uploaded["entry_id"]}/review',
            json={"camera_view": "side", "release_frame": None},
        )
        self.assertEqual(reviewed.status_code, 200)
        self.assertEqual(reviewed.json()["status"], "awaiting_annotation")

        with patch(
            "shotput_mlops.progress_api.cv2.VideoCapture",
            return_value=self.video_capture_mock(),
        ):
            packet = self.client.post(
                f'/api/uploads/{uploaded["entry_id"]}/technique-review',
                json={
                    "protocol_id": "seated_put_without_holding_bar",
                    "context": "training",
                    "camera_id": "tripod-1",
                    "recovery": "unknown",
                    "variant": None,
                    "visible_phase_coverage": [],
                    "events": [],
                    "seated_setup": {
                        "seat_type": "fixed",
                        "orientation": "side",
                        "stationary_at_start": "visible",
                        "seat_contact_through_landing": "visible",
                        "note": "",
                    },
                    "holding_bar": {
                        "present": False,
                        "used_for_support": False,
                        "description": "",
                        "inspection_reference": None,
                    },
                    "landmarks": [],
                },
            )
        self.assertEqual(packet.status_code, 201, packet.text)
        report = packet.json()["report"]
        self.assertEqual(report["pipeline_status"], "review_only")
        self.assertEqual(report["protocol"]["id"], "seated_put_without_holding_bar")
        self.assertEqual(report["holding_bar"]["present"], False)
        self.assertNotIn("technique_score", report)

        queue = self.client.get("/api/review-queue")
        self.assertEqual(queue.status_code, 200)
        self.assertEqual(queue.json()[0]["status"], "review_packet_created")
        self.assertTrue(queue.json()[0]["technique_review_available"])
        saved = self.client.get(
            f'/api/uploads/{uploaded["entry_id"]}/technique-review'
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["review_run_id"], packet.json()["review_run_id"])

        model = self.root / "models" / "pose_landmarker_lite.task"
        model.parent.mkdir(parents=True, exist_ok=True)
        model.write_bytes(b"test model")

        stored_entry = self.app.state.workflows.get_entry(str(uploaded["entry_id"]))
        processed = (self.root / stored_entry["config_relpath"]).parent.parent / "processed"
        legacy_summary = processed / f'{report["review_run_id"]}_pose_summary.json'
        legacy_summary.write_text(json.dumps({"schema_version": 1,
            "attempt_id": report["attempt_id"], "review_run_id": report["review_run_id"],
            "video_sha256": report["source"]["sha256"], "status": "unvalidated_model_candidates",
            "frame_count": report["source"]["frame_count"], "pose_detected_frames": 8,
            "projected_knee_angles": {"left": {"status": "unvalidated_candidates", "sample_count": 5,
                "range_deg": [50, 120], "minimum_frame": 1, "maximum_frame": 5, "longest_contiguous_frames": 3}},
        }), encoding="utf-8")
        legacy = self.client.get(f'/api/uploads/{uploaded["entry_id"]}/pose-candidates')
        self.assertEqual(legacy.status_code, 200, legacy.text)
        self.assertFalse(legacy.json()["csv_integrity_verified"])
        self.assertIsNone(legacy.json()["projected_knee_angles"]["left"]["minimum_frame"])

        pose_paths = []
        def fake_pose(video, model_path, review, csv_path, summary_path, root):
            csv_path.write_text("test pose candidates", encoding="utf-8")
            pose_paths.append(csv_path)
            summary_path.write_text(json.dumps({
                "schema_version": 1,
                "attempt_id": review["attempt_id"], "review_run_id": review["review_run_id"],
                "video_sha256": review["source"]["sha256"], "status": "unvalidated_model_candidates",
                "pose_csv_sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
                "reason": "Human review required", "frame_count": review["source"]["frame_count"],
                "pose_detected_frames": 8,
                "projected_knee_angles": {"left": {"status": "unvalidated_candidates", "sample_count": 5,
                    "range_deg": [50, 120], "minimum_frame": 1, "maximum_frame": 5, "longest_contiguous_frames": 3}},
            }), encoding="utf-8")

        with patch("shotput_mlops.nonstanding_pose.run_pose_candidates", side_effect=fake_pose):
            started = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/pose-candidates')
        self.assertEqual(started.status_code, 202, started.text)
        summary = self.client.get(f'/api/uploads/{uploaded["entry_id"]}/pose-candidates')
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertEqual(summary.json()["pose_detected_frames"], 8)
        self.assertTrue(summary.json()["csv_integrity_verified"])
        self.assertNotIn("video_sha256", summary.json())
        self.assertEqual(summary.json()["projected_knee_angles"]["left"]["minimum_frame"], 1)
        pose_paths[0].write_text("changed", encoding="utf-8")
        self.assertEqual(self.client.get(f'/api/uploads/{uploaded["entry_id"]}/pose-candidates').status_code, 409)
        pose_paths[0].write_text("test pose candidates", encoding="utf-8")

        motion_payload = {"region_label": "stopboard", "left": 0.1, "top": 0.1,
                          "right": 0.9, "bottom": 0.9, "camera_static_confirmed": False}
        denied = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/rule-motion', json=motion_payload)
        self.assertEqual(denied.status_code, 422)
        motion_payload["camera_static_confirmed"] = True

        def fake_motion(video, review, region, label, output):
            output.write_text(json.dumps({"schema_version": 1, "attempt_id": review["attempt_id"],
                "review_run_id": review["review_run_id"], "video_sha256": review["source"]["sha256"],
                "status": "unvalidated_motion_candidates", "region_label": label,
                "frame_count": review["source"]["frame_count"], "candidate_ranges": [[0, 1]],
                "candidate_details": [{"peak_frame": 1, "peak_changed_fraction": .2}],
                "truncated": False}), encoding="utf-8")

        with patch("shotput_mlops.rule_video_candidates.detect_region_motion", side_effect=fake_motion):
            started = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/rule-motion', json=motion_payload)
        self.assertEqual(started.status_code, 202, started.text)
        result = self.client.get(f'/api/uploads/{uploaded["entry_id"]}/rule-motion')
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["candidate_ranges"], [[0, 1]])
        self.assertEqual(result.json()["candidate_details"][0]["peak_frame"], 1)
        self.assertNotIn("video_sha256", result.json())

        review_payload = {"first_exit_start": 1, "first_exit_end": 2,
                          "ground_contact_start": 5, "ground_contact_end": 6,
                          "events_human_confirmed": True, "uninterrupted_trial_confirmed": True,
                          "applicable_2024_confirmed": False}
        reviewed = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/exit-timing-review', json=review_payload)
        self.assertEqual(reviewed.status_code, 201, reviewed.text)
        self.assertEqual(reviewed.json()["checks"][0]["outcome"], "insufficient_evidence")
        self.assertNotIn("reviewer", reviewed.text)
        retrieved = self.client.get(f'/api/uploads/{uploaded["entry_id"]}/exit-timing-review')
        self.assertEqual(retrieved.status_code, 200, retrieved.text)
        self.assertEqual(retrieved.json()["checks"][0]["frames"][0]["start_frame"], 1)
        duplicate = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/exit-timing-review', json=review_payload)
        self.assertEqual(duplicate.status_code, 409)

    def test_seated_review_packet_rejects_bar_evidence_conflicting_with_protocol(self) -> None:
        uploaded = self.upload("seated_put_without_holding_bar", "training")
        self.login("coach")
        self.client.put(
            f'/api/uploads/{uploaded["entry_id"]}/review',
            json={"camera_view": "side", "release_frame": None},
        )
        with patch(
            "shotput_mlops.progress_api.cv2.VideoCapture",
            return_value=self.video_capture_mock(),
        ):
            response = self.client.post(
                f'/api/uploads/{uploaded["entry_id"]}/technique-review',
                json={
                    "protocol_id": "seated_put_without_holding_bar",
                    "context": "training",
                    "camera_id": "tripod-1",
                    "recovery": "unknown",
                    "seated_setup": {
                        "seat_type": None,
                        "orientation": "unknown",
                        "stationary_at_start": "visible",
                        "seat_contact_through_landing": "visible",
                        "note": "",
                    },
                    "holding_bar": {
                        "present": True,
                        "used_for_support": True,
                        "description": "Bar observed",
                        "inspection_reference": None,
                    },
                },
            )
        self.assertEqual(response.status_code, 422)
        self.assertIn("requires holding_bar.present=false", response.json()["detail"])

    def test_admin_can_create_users_and_assign_coaches(self) -> None:
        self.login("admin")
        created = self.client.post(
            "/api/admin/users",
            json={
                "username": "new-athlete",
                "password": "AnotherPassword123!",
                "role": "athlete",
                "athlete_id": "athlete_003",
                "display_name": "New Athlete",
            },
        )
        self.assertEqual(created.status_code, 201)
        assignment = self.client.post(
            "/api/admin/coach-assignments",
            json={"coach_user_id": self.coach.id, "athlete_id": "athlete_003"},
        )
        self.assertEqual(assignment.status_code, 201)
        self.assertEqual(
            self.client.get("/api/admin/coach-assignments").json()[0]["athlete_id"],
            "athlete_003",
        )

    def test_athlete_cannot_manage_accounts_or_review_queue(self) -> None:
        self.login("athlete1")
        self.assertEqual(self.client.get("/api/admin/users").status_code, 403)
        self.assertEqual(self.client.get("/api/review-queue").status_code, 403)

    def test_demo_mode_seeds_synthetic_attempts_and_accounts(self) -> None:
        demo_root = self.root / "demo"
        environment = {
            "SHOTPUT_DEMO_MODE": "true",
            "SHOTPUT_DEMO_ADMIN_PASSWORD": "DemoAdminPassword123!",
            "SHOTPUT_DEMO_COACH_PASSWORD": "DemoCoachPassword123!",
            "SHOTPUT_DEMO_ATHLETE_PASSWORD": "DemoAthletePassword123!",
        }
        with patch.dict(os.environ, environment):
            demo_app = create_app(demo_root)

        users = demo_app.state.auth.list_users()
        self.assertEqual(
            {user["username"] for user in users},
            {"demo-admin", "demo-coach", "demo-athlete"},
        )
        attempts = demo_app.state.progress.attempts()
        self.assertEqual(len(attempts), 2)
        self.assertTrue(all(attempt["status"] == "complete" for attempt in attempts))
        self.assertTrue(all(
            (demo_root / "data" / "athletes" / attempt["athlete_id"]
             / attempt["session_id"] / attempt["technique"] / "raw"
             / f'{attempt["attempt_id"]}.mp4').is_file()
            for attempt in attempts
        ))

        with TestClient(demo_app) as demo_client:
            login = demo_client.post(
                "/api/auth/login",
                json={
                    "username": "demo-athlete",
                    "password": environment["SHOTPUT_DEMO_ATHLETE_PASSWORD"],
                },
            )
            self.assertEqual(login.status_code, 200)
            demo_attempts = demo_client.get("/api/attempts").json()
            demo_log = demo_client.get("/api/log").json()
            self.assertEqual(len(demo_attempts), 2)
            self.assertEqual(len(demo_log), 2)
            video = demo_client.get(f'/api/log/{demo_log[0]["entry_id"]}/video')
            self.assertEqual(video.status_code, 200)
            self.assertTrue(video.headers["content-type"].startswith("video/mp4"))
            attempt = demo_attempts[0]
            insights = demo_client.get(
                "/api/attempts/"
                f'{attempt["athlete_id"]}/{attempt["session_id"]}/'
                f'{attempt["technique"]}/{attempt["attempt_id"]}/insights'
            )
            self.assertEqual(insights.status_code, 200)
            self.assertEqual(len(insights.json()["events"]), 2)
            asset = demo_client.get(
                "/api/attempts/"
                f'{attempt["athlete_id"]}/{attempt["session_id"]}/'
                f'{attempt["technique"]}/{attempt["attempt_id"]}/assets/knee_angles'
            )
            self.assertEqual(asset.status_code, 200)

    def test_frontend_serving_keeps_unknown_api_routes_as_404(self) -> None:
        frontend = self.root / "frontend"
        assets = frontend / "assets"
        assets.mkdir(parents=True)
        (frontend / "index.html").write_text(
            "<html>dashboard shell</html>", encoding="utf-8",
        )
        (assets / "app.js").write_text("console.log('dashboard')", encoding="utf-8")
        with patch.dict(os.environ, {"SHOTPUT_FRONTEND_DIST": str(frontend)}):
            app = create_app(self.root)

        with TestClient(app) as client:
            page = client.get("/attempts")
            self.assertEqual(page.status_code, 200)
            self.assertIn("dashboard shell", page.text)
            asset = client.get("/assets/app.js")
            self.assertEqual(asset.status_code, 200)
            self.assertIn("console.log", asset.text)
            missing_api = client.get("/api/not-a-route")
            self.assertEqual(missing_api.status_code, 404)


if __name__ == "__main__":
    unittest.main()
